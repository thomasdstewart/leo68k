"""Board connectivity, placement, schematic parity and trace estimates."""
import csv
from importlib.util import find_spec
import json
import re
from math import hypot
from pathlib import Path
import unittest
import board_fixture
import xml.etree.ElementTree as ET

import pcbnew as k

from scripts.layout import OUT, PCB, location, tree_length
from scripts.qualification import ti_part


class PlacementTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.board = board_fixture.board()
        cls.parts = {fp.GetReference(): fp for fp in cls.board.GetFootprints()}
        cls.xml = ET.parse(OUT.parent / "netlist.xml")

    def test_all_pads_match_export(self):
        expected = {(p.get("ref"), p.get("pin")): net.get("name")
                    for net in self.xml.findall("nets/net") for p in net.findall("node")}
        components = self.xml.findall("components/comp")
        self.assertEqual(len(self.board.GetFootprints()), len(components) + 4)
        self.assertEqual(len(expected), 3148)
        self.assertEqual(len(set(expected.values())), 780)
        actual = {}
        for c in components:
            ref = c.get("ref")
            fp = self.parts[ref]
            self.assertEqual(fp.GetValue(), c.findtext("value"))
            self.assertEqual(fp.GetFPIDAsString(), c.findtext("footprint"))
            for p in fp.Pads():
                if p.GetNumber():
                    key = ref, p.GetNumber()
                    self.assertEqual(expected[key], p.GetNetname(), key)
                    actual[key] = p.GetNetname()
                else:
                    self.assertEqual(p.GetNetname(), "")
        self.assertEqual(expected, actual)

    def test_routed_board(self):
        report = json.loads((OUT / "drc.json").read_text())
        for section in ("violations", "unconnected_items", "schematic_parity"):
            self.assertEqual(report[section], [])
        self.assertEqual(self.board.GetConnectivity().GetUnconnectedCount(False), 0)
        self.assertEqual(self.board.GetCopperLayerCount(), 4)
        self.assertEqual({(z.GetLayer(), z.GetNetname()) for z in self.board.Zones() if not z.GetIsRuleArea()},
                         {(k.In1_Cu, "GND"), (k.In2_Cu, "VCC"), (k.In2_Cu, "3V3"),
                          (k.In2_Cu, "/Supply/PD20"), (k.In2_Cu, "/Supply/IN20")})
        for z in self.board.Zones():
            if z.GetIsRuleArea():
                continue
            self.assertTrue(z.IsFilled())
            self.assertEqual(z.GetFilledPolysList(z.GetLayer()).OutlineCount(),
                             4 if z.GetNetname() == "VCC" else 1)
        layers = {t.GetLayer() for t in self.board.GetTracks() if not isinstance(t, k.PCB_VIA)}
        self.assertEqual(layers, {k.F_Cu, k.In2_Cu, k.B_Cu})

    def test_supply_artwork(self):
        from scripts.integrated import SOURCE
        with (SOURCE / "placement.csv").open() as stream:
            for row in csv.DictReader(stream):
                fp = self.parts[row["ref"]]
                self.assertEqual(fp.IsFlipped(), row["side"] == "B")
                self.assertEqual(fp.GetOrientationDegrees() % 360, float(row["angle"]) % 360)
                self.assertEqual(fp.GetPosition(), k.VECTOR2I_MM(50+float(row["x"]), 20+float(row["y"])))
        copper = set()
        for t in self.board.GetTracks():
            via = isinstance(t, k.PCB_VIA)
            layer = "V" if via else {k.F_Cu: "F", k.B_Cu: "B", k.In2_Cu: "I"}[t.GetLayer()]
            width = t.GetWidth(k.F_Cu) if via else t.GetWidth()
            copper.add((t.GetNetname().removeprefix("/Supply/"), layer, width, *t.GetStart(), *t.GetEnd()))
        with (SOURCE / "routes.csv").open() as stream:
            for net, layer, width, x, y, u, v in list(csv.reader(stream))[1:]:
                # pcbnew's VECTOR2I_MM truncates e.g. 20 + 45.1 one nm low.
                coords = tuple(round(float(mm) * 1e6) + offset * 1_000_000
                               for mm, offset in zip((x, y, u, v), (50, 20, 50, 20)))
                key = net, layer, k.FromMM(float(width)), *coords
                self.assertTrue(key in copper, key)

    def test_via_placement(self):
        from scripts.jlcpcb import geometry
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as dest:
            report = geometry(Path(dest), self.board)
            with (Path(dest) / "via-paste.csv").open() as f:
                pairs = list(csv.DictReader(f))
            with (Path(dest) / "via-mask.csv").open() as f:
                masks = list(csv.DictReader(f))
        for kind, rows in (("mask", masks), ("paste", pairs)):
            with self.subTest(kind=kind):
                self.assertEqual(report[kind]["pairs"], len(rows))
                self.assertGreaterEqual(report[kind]["min_drill_mm"], .090)
                self.assertEqual(report[kind]["land_at_risk"],
                                 sum(float(r["land_reserve_mm"]) <= 0 for r in rows))
                for row in rows:
                    self.assertAlmostEqual(float(row["drill_reserve_mm"]), float(row["drill_gap_mm"]) - .190)
                    self.assertAlmostEqual(float(row["land_reserve_mm"]), float(row["land_gap_mm"]) - .050)
        self.assertEqual(report["paste"]["pairs"], len(pairs))
        self.assertEqual(report["paste"]["drill_overlaps"], 0)
        self.assertEqual(report["paste"]["land_overlaps"], 0)
        self.assertEqual({row["layer"] for row in pairs}, {"F.Paste", "B.Paste"})
        self.assertGreaterEqual(report["paste"]["min_drill_mm"], .090)
        for row in pairs:
            self.assertAlmostEqual(float(row["drill_gap_mm"]) - float(row["land_gap_mm"]), .075)
        self.assertEqual(report["via_centres_in_smd_pads"], 0)
        self.assertLess(sum(report["vias"].values()), 3000)
        self.assertGreaterEqual(min(report["segment_widths_mm"]), .1)

    def test_routed_lengths(self):
        from scripts.jlcpcb import routing
        routes = routing()
        for name in (*(f"CLK.{i}" for i in range(8)), "D24", "D25"):
            row = routes[name]
            limit = 4 if name.startswith("D") else 7.05
            self.assertGreater(float(row["track_mm"]), 0)
            self.assertLess(float(row["trace_pF"]) + .30 * int(row["vias"]), limit, name)
            if name.startswith("CLK"):
                self.assertLess(float(row["barrel_and_track_ps"]), 500, name)
        for i in range(11):
            self.assertLess(float(routes[f"MA{i}"]["ACT_delay_ns"]), 25)
        self.assertLess(float(routes["WE#"]["ACT_delay_ns"]), 30)

    def test_socket_orientation_and_key(self):
        cpu = self.parts["U1"]
        self.assertFalse(cpu.IsFlipped())
        self.assertEqual(len(list(cpu.Pads())), 128)
        for pin in cpu.Pads():
            x, y = location(pin)
            row, col = pin.GetNumber()[0], int(pin.GetNumber()[1:])
            self.assertAlmostEqual(x, 136 + 2.54 * (7 - col))
            self.assertAlmostEqual(y, 97 + 2.54 * ("NMLKJHGFEDCBA".index(row) - 6))
        self.assertIsNone(cpu.FindPadByNumber("K9"))
        self.assertIn("unconnected", cpu.FindPadByNumber("K5").GetNetname())
        self.assertEqual(cpu.FindPadByNumber("E1").GetNetname(), "/CPU/CK00")

    def test_supplier_lands(self):
        socket = self.parts["U3"]
        for pad in socket.Pads():
            i = int(pad.GetNumber())
            self.assertAlmostEqual(k.ToMM(pad.GetDrillSize().x), .85)
            x, y = location(pad)
            self.assertAlmostEqual(x, 72 if i <= 16 else 87.24, places=5)
            self.assertAlmostEqual(y, 88 + 2.54 * min(i - 1, 32 - i), places=5)
        for pin, x in [("1", 229), ("2", 231)]:
            pad = self.parts["L1"].FindPadByNumber(pin)
            self.assertEqual(k.ToMM(pad.GetSize()), (1, 1.6))
            self.assertAlmostEqual(location(pad)[0], x, places=5)
        rp = self.parts["U4"]
        for pad in rp.Pads():
            if pad.GetNumber() == "81":
                self.assertEqual(k.ToMM(pad.GetSize()), (3.4, 3.4))
            elif pad.GetNumber():
                self.assertEqual(sorted(k.ToMM(pad.GetSize())), [.22, .78])
                x, y = location(pad)
                self.assertAlmostEqual(max(abs(x - 233), abs(y - 153)), 4.8965, places=5)

    def test_access(self):
        # Coordinates on the original placement grid (20 mm from top). Reserve the socket, straight lift,
        # header and plug envelopes independently of KiCad courtyard DRC.
        outline = k.SHAPE_POLY_SET()
        self.assertTrue(self.board.GetBoardPolygonOutlines(outline))
        box = outline.BBox()
        self.assertEqual((k.ToMM(box.GetWidth()), k.ToMM(box.GetHeight())), (204, 155))
        for ref, x, y in [
            ("U1", 76, 57), ("U3", 12, 48), ("J2", 69, 9), ("J6", 194, 26),
            ("J4", 171.8, 131.325), ("J5", 186.5, 125.5), ("J1", 150, 3),
            ("J3", 196, 93), ("J7", 171, 4), ("J8", 176, 12),
            ("JP1", 161, 5), ("JP2", 193, 112), ("JP3", 158, 19.5), ("JP4", 138.9, 9.85),
        ]:
            fp = self.parts[ref]
            self.assertFalse(fp.IsFlipped())
            for actual, target in zip(location(fp), (60 + x, 40 + y)):
                self.assertAlmostEqual(actual, target, places=5)
            self.assertEqual(fp.GetOrientationDegrees(), 90 if ref in ("JP2", "J7", "J8") else 0)
        intrusions = set()
        for owner, left, top, right, bottom in [
            ("J2", 5, 2, 133, 16), ("U1", 55, 36, 97, 78), ("U3", 7.62, 44.05, 31.62, 90.05),
            ("J6", 181, 19.35, 200, 45.35), ("J4", 165.9, 126.7, 177.7, 135),
            ("J5", 178.65, 117, 194.5, 135), ("J1", 147.25, 0.25, 155.3, 15.9),
            ("J3", 193.25, 90.25, 198.75, 108.45), ("J7", 168.25, 1.25, 186.45, 6.75),
            ("J8", 173.25, 9.25, 191.45, 14.75), ("JP1", 158.25, 2.25, 163.75, 10.29),
            ("JP2", 190.25, 109.25, 198.29, 114.75), ("JP3", 155.65, 17.15, 160.35, 24.39),
        ]:
            for ref, fp in self.parts.items():
                if ref == owner or (fp.IsFlipped() and owner != "J6"):
                    continue
                box = fp.GetBoundingBox(False, False)
                if not (
                    k.ToMM(box.GetRight()) <= left + 60 or k.ToMM(box.GetLeft()) >= right + 60
                    or k.ToMM(box.GetBottom()) <= top + 40 or k.ToMM(box.GetTop()) >= bottom + 40
                ):
                    intrusions.add((owner, ref))
        # Check the printed outline in mm, centred on the actual package.
        drawing = ET.parse("docs/u1-clearance.svg").getroot()
        self.assertEqual((drawing.get("width"), drawing.get("height"), drawing.get("viewBox")),
                         ("104mm", "64mm", "0 0 104 64"))
        for key, w, h in [("cpu", 35.052, 35.052), ("tool", 37, 41), ("sweep", 38, 42)]:
            rect = drawing.find(f".//*[@id='{key}']")
            self.assertEqual(tuple(float(rect.get(k)) for k in ("x", "y", "width", "height")),
                             (-w/2, -h/2, w, h))
        self.assertAlmostEqual(k.ToMM(self.parts["X1"].GetBoundingBox(False, False).GetLeft())
                               - 155, .725, places=3)
        for ref, fp in self.parts.items():
            if ref == 'U1' or fp.IsFlipped():
                continue
            box = fp.GetBoundingBox(False, False)
            self.assertTrue(k.ToMM(box.GetRight()) <= 117 or k.ToMM(box.GetLeft()) >= 155
                            or k.ToMM(box.GetBottom()) <= 76 or k.ToMM(box.GetTop()) >= 118, ref)
        self.assertEqual(intrusions, {("U1", r) for r in ("C8", "X1", "R70", "R77", "R78")})

    def test_bypass(self):
        with (OUT / "bypass.csv").open() as f:
            pairs = list(csv.DictReader(f))
        self.assertEqual(len(pairs), 119)
        self.assertEqual({r["capacitor"] for r in pairs},
                         {f"C{i}" for i in [*range(10, 20), 25, *range(101, 209)]})
        flash, = [r for r in pairs if r["device"] == "U3"]
        self.assertEqual((flash["supply_pad"], flash["capacitor"]), ("32", "C25"))
        for row in pairs:
            limit = 4.5 if row["device"] == "U1" else 4
            self.assertLessEqual(float(row["centre_distance_mm"]), limit, row)

    def test_trace_screen(self):
        self.assertEqual(tree_length([(0, 0), (4, 3), (4, 0)]), 7)
        with (OUT / "spans.csv").open() as f:
            rows = list(csv.DictReader(f))
        self.assertEqual([r["net"] for r in rows], [*(f"CLK.{i}" for i in range(8)), "D24", "D25"])
        for row in rows:
            limit = 4 if row["net"].startswith("D") else 5
            self.assertLess(float(row["tree_mm"]) * 0.12, limit, row)

    def test_parts_table_matches_bom(self):
        with (OUT.parent / "bom.csv").open() as f:
            rows = list(csv.DictReader(f))
        expected = {}
        for row in rows:
            if row["Refs"].startswith("U"):
                expected.setdefault(row["Value"], []).append(row["Refs"])
        parts = Path("README.md").read_text().split("\n## Parts\n")[1].split("\n## ")[0]
        self.assertIn(f"**{sum(map(len, expected.values()))} ICs**", parts)
        self.assertIn(f"**{len(expected)} part numbers**", parts)
        placed = sum(int(row["Qty"]) for row in rows if not row["Refs"].startswith("TP"))
        self.assertIn(f"**{placed} component positions**", parts)
        for line in parts.split("\n### ")[0].splitlines():
            if not line.startswith("| ") or not line[2].isdigit():
                continue
            qty, link, name, role, refs, supplier = [cell.strip() for cell in line.strip("|").split("|")]
            value = link.split("]")[0].removeprefix("[")
            self.assertTrue(name and role and supplier)
            self.assertIn(value, expected)
            self.assertEqual(int(qty), len(expected[value]))
            self.assertCountEqual(refs.split(", "), expected.pop(value))
        self.assertFalse(expected)

    def test_probe_legends_and_map(self):
        points = {r: fp for r, fp in self.parts.items() if r.startswith("TP")}
        self.assertEqual(len(points), 98)
        self.assertEqual(sum(f.IsFlipped() for f in points.values()), 56)
        with (OUT / "test-points.csv").open() as f:
            rows = list(csv.DictReader(f))
        self.assertEqual([row["ref"] for row in rows], sorted(points, key=lambda r: int(r[2:])))
        for row in rows:
            ref = row["ref"]
            fp = points[ref]
            pad, = fp.Pads()
            back = fp.IsFlipped()
            label = fp.Reference()
            self.assertTrue(label.IsVisible(), ref)
            self.assertEqual(label.GetShownText(False), ref)
            self.assertEqual(label.GetLayer(), k.B_SilkS if back else k.F_SilkS, ref)
            self.assertEqual(label.IsMirrored(), back, ref)
            self.assertGreaterEqual(k.ToMM(label.GetTextHeight()), .8)
            self.assertGreaterEqual(k.ToMM(label.GetTextThickness()), .15)
            self.assertLessEqual(k.ToMM((label.GetPosition() - pad.GetPosition()).EuclideanNorm()), 3.5, ref)
            box = label.GetBoundingBox()

            def gap(other):
                x, y = other.GetPosition()
                return hypot(max(0, box.GetLeft() - x, x - box.GetRight()),
                             max(0, box.GetTop() - y, y - box.GetBottom()))

            # Compare the ink bounds, including rotated and mirrored references.
            self.assertLess(gap(pad), min(gap(other) for name, other in points.items()
                                          if name != ref and other.IsFlipped() == back), ref)
            # The fixed 204 x 155 outline spans (60, 20) to (264, 175).
            x, y = location(pad)
            self.assertEqual(row["side"], "back" if back else "front")
            self.assertAlmostEqual(float(row["from_left_mm"]), 264 - x if back else x - 60, places=3)
            self.assertAlmostEqual(float(row["from_top_mm"]), y - 20, places=3)
            self.assertEqual(row["signal"], fp.GetValue())
            self.assertEqual(row["net"], pad.GetNetname())

    def test_passive_legends(self):
        # Only these crowded positions lack room for the second field.
        short = set("R70 R77 R78 C70 C129 C135 C303 C326 R332 C6 C7 C23 R2 C8 C9 C32 C33 C39 C41 C101 C102 C106 C134 C172 C177 C183 C188 R1 R14 R17 R27 R39 R41 R44 R45".split())
        groups = {"R83-79 76-71": (*range(71, 77), *range(79, 84)), "R85 R84": (84, 85)}
        for label, ids in groups.items():
            text, = [d for d in self.board.GetDrawings() if d.GetLayer() == k.F_SilkS
                     and d.GetClass() == "PCB_TEXT" and d.GetText() == label]
            self.assertGreaterEqual(k.ToMM(text.GetTextThickness()), .15)
            self.assertGreaterEqual(k.ToMM(text.GetTextHeight()), .8)
            self.assertTrue(all(not self.parts[f"R{i}"].IsFlipped() for i in ids))
        for ref, fp in self.parts.items():
            if ref in {f"R{i}" for ids in groups.values() for i in ids}:
                continue
            if not re.fullmatch(r"(?:RN|R|C)\d+", ref):
                continue
            back = fp.IsFlipped()
            side = k.B_SilkS if back else k.F_SilkS
            bounds = fp.GetBoundingBox(False, False)
            bounds.Inflate(k.FromMM(5))
            fields = [fp.Reference()]
            if ref not in short or fp.Value().IsVisible():
                fields.append(fp.Value())
            for field in fields:
                self.assertTrue(field.IsVisible(), ref)
                self.assertEqual(field.GetLayer(), side, ref)
                self.assertEqual(field.IsMirrored(), back, ref)
                self.assertGreaterEqual(k.ToMM(field.GetTextHeight()), .8, ref)
                self.assertGreaterEqual(k.ToMM(field.GetTextThickness()), .15, ref)
                self.assertTrue(bounds.Intersects(field.GetBoundingBox()), ref)

    def test_network_common_marks(self):
        rails = {"VCC": "+5V", "GND": "GND", "3V3": "3V3"}
        silk = [t for t in self.board.GetDrawings() if t.GetLayer() == k.F_SilkS]
        dots = [t.GetCenter() for t in silk if t.GetClass() == "PCB_SHAPE"
                and t.GetShape() == k.SHAPE_T_CIRCLE and t.IsFilled() and k.ToMM(t.GetRadius()) >= .25]
        labels = [t for t in silk if t.GetClass() == "PCB_TEXT" and t.GetText() in rails.values()]
        for n in range(1, 19):
            ref = f"RN{n}"
            fp = self.parts[ref]
            common = fp.FindPadByNumber("1")
            # Printed dot outside the body by the square pad, rail beside the value.
            self.assertTrue(any(k.ToMM((dot - common.GetPosition()).EuclideanNorm()) < 2.4
                                for dot in dots), ref)
            nearby = [t.GetText() for t in labels
                      if k.ToMM((t.GetPosition() - fp.Value().GetPosition()).EuclideanNorm()) < 4]
            self.assertEqual(nearby, [rails[common.GetNetname()]], ref)

    def test_external_legends(self):
        silk = [t for t in self.board.GetDrawings()
                if t.GetClass() == "PCB_TEXT" and t.GetLayer() == k.F_SilkS]
        for ref, labels, nets in (
            ("J3", "VTREF SWCLK GND SWDIO RUN GND", "3V3 SWCLK GND SWDIO RP_RUN GND"),
            ("J6", "3V3 GND ESP_RX ESP_TX EN GND", "3V3 GND ESP_RX ESP_TX ESP_EN GND"),
            ("J7", "3V3 GND SDA SCL INT# GND", "3V3 GND RTC_SDA RTC_SCL RTC_INT# GND"),
            ("J8", "IN0 IN1 GND OUT0 OUT1 GND", "SWITCH0 SWITCH1 GND LAMP0 LAMP1 GND"),
        ):
            horizontal = ref in ("J7", "J8")
            for n, (legend, signal) in enumerate(zip(labels.split(), nets.split(), strict=True), 1):
                pad = self.parts[ref].FindPadByNumber(str(n))
                self.assertEqual(pad.GetNetname().split("/")[-1], signal)
                x, y = location(pad)
                matches = []
                for item in silk:
                    if item.GetText() != legend:
                        continue
                    u, v = location(item)
                    along, offset = (u-x, v-y) if horizontal else (v-y, x-u)
                    if abs(along) < .02 and 3 < offset < 5.5:
                        matches.append(item)
                self.assertEqual(len(matches), 1, (ref, n, legend))
                self.assertGreaterEqual(k.ToMM(matches[0].GetTextThickness()), .15)
                if n == 1:
                    self.assertTrue(any(t.GetText() == "1" and
                                        hypot(location(t)[0]-x, location(t)[1]-y) < 5 for t in silk))
        legends = {" ".join(t.GetText().split()) for t in silk}
        for phrase in ("Thomas Stewart", "REV E", "J4 DATA", "J5 SD", "SW1 RESET BOTH", "SW2 BOOTSEL HOLD AT RESET FOR RP USB BOOT",
                       "JP1 RESET BOTH", "JP2 RP HOLD FIT TO STOP", "JP3 REMOTE RST FIT TO ENABLE",
                       "JP4 ROM WRITE FIT TO ARM", "USB 0 CONSOLE 1 MANAGEMENT",
                       "TEST ROM JP2 ONLY RUN ALL OPEN", "POWER OFF BEFORE CHANGING JUMPERS"):
            self.assertIn(phrase, legends)

    def test_assembly_legends(self):
        blocks = {"U1": "CPU", "U2": "CLK", "U6": "CLK", "U3": "ROM", "U4": "I/O", "U5": "USB", "U187": "PWR"}
        for sheet, block in (("dram", "DRAM"), ("refresh", "REF"), ("local", "CTRL"), ("interface", "I/O"), ("reset", "RST")):
            with Path(f"spec/{sheet}.csv").open() as f:
                blocks.update({row["ref"]: block for row in csv.DictReader(f)})
        blocks.update({f"U{n}": "PWR" for n in range(300, 309)})
        self.assertEqual(set(blocks), {r for r in self.parts if r.startswith("U")})
        with Path("hardware/jlcpcb.csv").open() as f:
            families = {row["value"]: ti_part(row) for row in csv.DictReader(f)}
        short = {"U301", "U2", "U6", "U129", "U136", "U177"}
        special = {"U1": "MC68030", "U3": "SST39SF040", "U4": "RP2354B", "U187": "TPS389001", "U204": "74HCT221"}
        special.update(dict(U300="STUSB4500", U302="LMZ23610", U303="TPS7A20", U304="74LVC1G123",
                            U305="TPS3700", U306="TPS62130A", U307="TLV9024", U308="REF3425"))
        labels = {}
        for item in self.board.GetDrawings():
            if item.GetClass() != "PCB_TEXT" or item.GetLayer() not in (k.F_SilkS, k.B_SilkS):
                continue
            ref, *words = item.GetText().split()
            if not re.fullmatch(r"(?:U|JP?|SW|X|Y)\d+", ref):
                continue
            self.assertNotIn(ref, labels)
            labels[ref] = words
            fp = self.parts[ref]
            self.assertEqual(item.GetLayer() == k.B_SilkS, fp.IsFlipped(), ref)
            self.assertEqual(item.IsMirrored(), fp.IsFlipped(), ref)
            self.assertGreaterEqual(k.ToMM(item.GetTextHeight()), 0.8)
            self.assertGreaterEqual(k.ToMM(item.GetTextThickness()), 0.15)
            bounds = fp.GetBoundingBox(False, False)
            bounds.Inflate(k.FromMM(5))
            # Multi-line control legends can extend past the part. Keep the ink close.
            if ref.startswith(("JP", "SW")):
                self.assertTrue(bounds.Intersects(item.GetBoundingBox()), ref)
            else:
                self.assertTrue(bounds.Contains(item.GetPosition()), ref)
            if ref in blocks:
                self.assertEqual(words[0], blocks[ref], ref)
                if ref not in short:
                    family = special.get(ref) or families[fp.GetValue()].removeprefix("SN")
                    self.assertEqual(words[1], family, ref)
        self.assertEqual(set(labels), {r for r in self.parts if r.startswith(("U", "J", "SW", "X", "Y"))})
        self.assertEqual(labels["U101"], "DRAM 74AHCT273 OCTAL D FF".split())
        self.assertEqual(labels["U143"], "CTRL 74AHCT14 HEX ST INV".split())

    def test_plane_coverage(self):
        from scripts.clock_routes import branch
        from collections import Counter
        routes = Counter()
        with (OUT / "routing.csv").open() as f:
            for row in csv.DictReader(f):
                routes[branch(row["net"])] += float(row["track_mm"])
        totals = {}
        with (OUT / "planes.csv").open() as f:
            for row in csv.DictReader(f):
                net = row["net"]
                totals[net] = totals.get(net, 0) + float(row["track_mm"])
                if net.startswith("/IO/"):
                    self.assertEqual((row["layer"], row["projection"]), ("F.Cu", "GND"))
        self.assertEqual(set(totals), {*(f"CLK.{i}" for i in range(8)), "D24", "D25",
                                       "/IO/DM", "/IO/DP", "/IO/USB_DM", "/IO/USB_DP"})
        spans = {}
        with (OUT / "plane-spans.csv").open() as f:
            for row in csv.DictReader(f):
                length = float(row["track_mm"])
                dx = float(row["x2_mm"]) - float(row["x1_mm"])
                dy = float(row["y2_mm"]) - float(row["y1_mm"])
                self.assertAlmostEqual(length, hypot(dx, dy), delta=.0002)
                key = (row["net"], row["layer"], row["projection"])
                spans[key] = spans.get(key, 0) + length
        with (OUT / "planes.csv").open() as f:
            for row in csv.DictReader(f):
                if row["projection"] != "inner":
                    key = (row["net"], row["layer"], row["projection"])
                    self.assertAlmostEqual(spans.pop(key), float(row["track_mm"]), delta=.001)
        self.assertFalse(spans)
        for net, length in totals.items():
            self.assertAlmostEqual(length, routes[net], delta=0.001, msg=net)

    def test_hot_aux_and_vcc_bridge(self):
        from scripts.distribution import aux_paths, bridge, BARREL, OUTER, vcc_links, aux_drop
        # Keep the 20 mV requirement. Both buffers currently miss it
        # when charging the entire startup current to one path (14T).
        for source, current, limit in [(("J1", "7"), .1168, 100), (("U303", "5"), .1186, 134)]:
            paths = aux_paths(self.board, source)
            self.assertEqual(set(paths), {"U2", "U6", "X1"})
            over = set()
            for ref, (resistance, length) in paths.items():
                self.assertLess(length, limit, ref)
                if current * (resistance + 4*OUTER + BARREL) + 5 >= 20:
                    over.add(ref)
            self.assertEqual(over, {"U2", "U6"})
        self.assertEqual(len(bridge(self.board)[0]), 14)
        links = list(vcc_links(self.board))
        self.assertEqual(len(links), 3)
        self.assertTrue(all(0 < r < 20 for _, _, r in links))
        paths = aux_paths(self.board, branches=True)
        for ref in ('X1', 'U2', 'U6'):
            self.assertLess(aux_drop(paths, .100, ref), aux_drop(paths, .1186, ref))
            self.assertLess(aux_drop(paths, .1186, ref), 16)
        with self.assertRaises(ValueError):
            aux_drop({}, .1186, 'U2')
        board = Path(PCB).read_text()
        self.assertEqual(board.count('(type "copper")\n\t\t\t\t(thickness 0.035)'), 4)

    @unittest.skipUnless(find_spec('scipy'), 'Requires SciPy')
    def test_sheet_link_and_partial_cell(self):
        import numpy as np
        from scripts.distribution import INNER, solve
        # Four half-filled cells in two sheets, one 3 mΩ link in series.
        sheets = [np.array([[.5, .5, 0., 0.]]), np.array([[0., 0., .5, .5]])]
        args = sheets, 1, [(60.5, 20.5)], [('load', (63.5, 20.5), .5)]
        rows, loss = solve(*args, links=[((61.5, 20.5), (62.5, 20.5), 3)])
        self.assertAlmostEqual(rows[0][-1], .5 * (4 * INNER + 3))
        self.assertAlmostEqual(loss, .5 * rows[0][-1])
        with self.assertRaisesRegex(ValueError, 'Missing'):
            solve(*args)
        with self.assertRaisesRegex(ValueError, 'Disconnected'):
            solve(*args, links=[((60.5, 20.5), (61.5, 20.5), 3)])

    def test_return_paths(self):
        from scripts.layout import supply_paths, transitions
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as work:
            dest = Path(work)
            reach = supply_paths(self.board, dest)
            transitions(self.board, dest)
            with (dest / "transitions.csv").open() as stream:
                rows = list(csv.DictReader(stream))
            with (dest / "supply-paths.csv").open() as stream:
                taps = list(csv.DictReader(stream))
        self.assertEqual(len(taps), 2 * (584 + 372 + 52 + 22 + 16))
        for key, floor in {"GND_0.20mm": 584, "VCC_0.20mm": 341, "3V3_0.20mm": 51,
                           "GND_0.50mm": 549, "VCC_0.50mm": 270, "3V3_0.50mm": 46,
                           "/Supply/PD20_0.20mm": 16, "/Supply/PD20_0.50mm": 12,
                           "/Supply/IN20_0.20mm": 22, "/Supply/IN20_0.50mm": 22}.items():
            self.assertGreaterEqual(reach[key], floor, key)
        from scripts.clock_routes import branch
        self.assertEqual(len(rows), 1965)
        critical = [r for r in rows if branch(r["net"]).startswith("CLK.") or r["net"] in ("D24", "D25")]
        self.assertEqual(len(critical), 25)
        # Lock the observed exceptions to the original screen pending 14T.
        for key, limit, flags in [("gnd_via_mm", 3.1, [("CK04", 3.202)]),
                                  ("VCC_radius_mm", 5.4, [("CLK.0", 5.595)])]:
            self.assertEqual([(r["net"], float(r[key])) for r in critical if float(r[key]) >= limit], flags)
        with (OUT / "planes.csv").open() as stream:
            gaps = {(r["net"], r["layer"], r["projection"]): float(r["track_mm"])
                    for r in csv.DictReader(stream)}
        self.assertNotIn(("D25", "B.Cu", "3V3"), gaps)
        self.assertEqual({n: length for (n, layer, plane), length in gaps.items()
                          if layer == "B.Cu" and plane == "gap" and length >= 2},
                         {"CLK.2": 6.8341, "CLK.3": 13.719, "CLK.5": 8.0436, "CLK.7": 3.0971})
        with (OUT / "plane-spans.csv").open() as stream:
            for r in csv.DictReader(stream):
                if r["projection"] == "gap":
                    self.assertLessEqual(float(r["track_mm"]), .61 if r["net"] == "D25" else 1.98, r)

    def test_usb_geometry(self):
        from scripts.layout import usb_pair
        pair = usb_pair(self.board)
        self.assertAlmostEqual(pair["width_mm"], .17)
        self.assertAlmostEqual(pair["gap_mm"], .33)
        # The reversible connector breaks out near D1/D2, shortening
        # the straight section. Check each contact including its stub.
        self.assertAlmostEqual(pair["parallel_mm"], 1.435)
        for orientation in ("A", "B"):
            dm, dp = pair[orientation + "_mm"]
            self.assertLess(max(dm, dp), 14)
            self.assertLess(abs(dm - dp), 2)
        self.assertLess(pair["mismatch_mm"], 1)
        self.assertLess(max(pair["dm_mm"], pair["dp_mm"]), 14)
        self.assertLess(abs(pair["nominal_ohms"] - 90), 9)

    def test_exports(self):
        with (OUT / "positions.csv").open() as f:
            rows = list(csv.DictReader(f))
        self.assertEqual({r["Ref"] for r in rows}, {r for r in self.parts if not r.startswith("TP")} - {"H1", "H2", "H3", "H4"})
        for row in rows:
            fp = self.parts[row["Ref"]]
            x, y = location(fp)
            self.assertAlmostEqual(float(row["PosX"]), x)
            self.assertAlmostEqual(float(row["PosY"]), -y)
            self.assertEqual(row["Side"], "bottom" if fp.IsFlipped() else "top")
        self.assertTrue((OUT / "placement.pdf").read_bytes().startswith(b"%PDF"))
