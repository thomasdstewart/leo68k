"""Board connectivity, placement, schematic parity and trace estimates."""
import csv
import json
from pathlib import Path
import unittest
import xml.etree.ElementTree as ET

import pcbnew as k

from scripts.layout import OUT, PCB, location, tree_length


class PlacementTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.board = k.LoadBoard(PCB)
        cls.parts = {fp.GetReference(): fp for fp in cls.board.GetFootprints()}
        cls.xml = ET.parse(OUT.parent / "netlist.xml")

    def test_all_pads_match_export(self):
        expected = {(p.get("ref"), p.get("pin")): net.get("name")
                    for net in self.xml.findall("nets/net") for p in net.findall("node")}
        components = self.xml.findall("components/comp")
        self.assertEqual(len(self.board.GetFootprints()), len(components))
        self.assertEqual(len(expected), 2635)
        self.assertEqual(len(set(expected.values())), 663)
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
        self.assertEqual({(z.GetLayer(), z.GetNetname()) for z in self.board.Zones()},
                         {(k.In1_Cu, "GND"), (k.In2_Cu, "VCC")})
        for z in self.board.Zones():
            self.assertTrue(z.IsFilled())
            if z.GetNetname() == "GND":
                self.assertEqual(z.GetFilledPolysList(k.In1_Cu).OutlineCount(), 1)
        layers = {t.GetLayer() for t in self.board.GetTracks() if not isinstance(t, k.PCB_VIA)}
        self.assertEqual(layers, {k.F_Cu, k.In2_Cu, k.B_Cu})

    def test_routed_lengths(self):
        with (OUT / "routing.csv").open() as f:
            routes = {r["net"]: r for r in csv.DictReader(f)}
        for name in ("CLK.0", "CLK.1", "CLK.2", "CLK.3", "D24", "D25"):
            row = routes[name]
            limit = 4 if name.startswith("D") else 5
            self.assertGreater(float(row["track_mm"]), 0)
            self.assertLess(float(row["trace_pF"]), limit, name)
            if name.startswith("CLK"):
                self.assertLess(float(row["barrel_and_track_ps"]), 500, name)
        for i in range(11):
            self.assertLess(float(routes[f"/DRAM/MA{i}"]["ACT_delay_ns"]), 25)
        self.assertLess(float(routes["/DRAM/WE#"]["ACT_delay_ns"]), 30)

    def test_socket_orientation_and_key(self):
        cpu = self.parts["U1"]
        self.assertFalse(cpu.IsFlipped())
        self.assertEqual(len(list(cpu.Pads())), 128)
        for pin in cpu.Pads():
            x, y = location(pin)
            row, col = pin.GetNumber()[0], int(pin.GetNumber()[1:])
            self.assertAlmostEqual(x, 120 + 2.54 * (7 - col))
            self.assertAlmostEqual(y, 100 + 2.54 * ("NMLKJHGFEDCBA".index(row) - 6))
        self.assertIsNone(cpu.FindPadByNumber("K9"))
        self.assertIn("unconnected", cpu.FindPadByNumber("K5").GetNetname())
        self.assertEqual(cpu.FindPadByNumber("E1").GetNetname(), "CLK.0")

    def test_access(self):
        # Dimensions in mm from upper left. Reserve the socket, straight lift,
        # header and plug envelopes independently of KiCad courtyard DRC.
        outline = k.SHAPE_POLY_SET()
        self.assertTrue(self.board.GetBoardPolygonOutlines(outline))
        box = outline.BBox()
        self.assertEqual((k.ToMM(box.GetWidth()), k.ToMM(box.GetHeight())), (160, 100))
        for ref, x, y in [
            ("U1", 60, 50), ("U3", 14, 58), ("J2", 68, 8), ("J6", 154, 26),
            ("J4", 132, 98.55), ("J5", 150, 90.5), ("J1", 145, 3),
            ("J3", 156, 58), ("J7", 96, 96), ("J8", 59, 96),
            ("JP1", 156, 5), ("JP2", 153, 77),
        ]:
            fp = self.parts[ref]
            self.assertFalse(fp.IsFlipped())
            self.assertEqual(location(fp), (60 + x, 50 + y))
            self.assertEqual(fp.GetOrientationDegrees(), 90 if ref in ("JP2", "J7", "J8") else 0)
        for owner, left, top, right, bottom in [
            ("J2", 4, 1, 132, 15), ("U1", 39, 29, 81, 71), ("U3", 2, 35, 26, 81),
            ("J6", 141, 19.35, 160, 45.35), ("J4", 126, 95, 138, 100),
            ("J5", 142, 82, 158, 100), ("J1", 142.25, 0.25, 150.3, 15.9),
            ("J3", 153.25, 55.25, 158.75, 73.45), ("J7", 93.25, 93.25, 111.45, 98.75),
            ("J8", 56.25, 93.25, 74.45, 98.75), ("JP1", 153.25, 2.25, 158.75, 10.29),
            ("JP2", 150.25, 74.25, 158.29, 79.75),
        ]:
            for ref, fp in self.parts.items():
                if ref == owner or (fp.IsFlipped() and owner != "J6"):
                    continue
                box = fp.GetBoundingBox(False, False)
                self.assertTrue(
                    k.ToMM(box.GetRight()) <= left + 60 or k.ToMM(box.GetLeft()) >= right + 60
                    or k.ToMM(box.GetBottom()) <= top + 50 or k.ToMM(box.GetTop()) >= bottom + 50,
                    f"{ref} enters {owner} access area",
                )

    def test_bypass(self):
        with (OUT / "bypass.csv").open() as f:
            pairs = list(csv.DictReader(f))
        self.assertEqual(len(pairs), 110)
        for row in pairs:
            limit = 4.5 if row["device"] == "U1" else 4
            self.assertLessEqual(float(row["centre_distance_mm"]), limit, row)

    def test_trace_screen(self):
        self.assertEqual(tree_length([(0, 0), (4, 3), (4, 0)]), 7)
        with (OUT / "spans.csv").open() as f:
            rows = list(csv.DictReader(f))
        self.assertEqual([r["net"] for r in rows], ["CLK.0", "CLK.1", "CLK.2", "CLK.3", "D24", "D25"])
        for row in rows:
            limit = 4 if row["net"].startswith("D") else 5
            self.assertLess(float(row["tree_mm"]) * 0.12, limit, row)

    def test_exports(self):
        with (OUT / "positions.csv").open() as f:
            rows = list(csv.DictReader(f))
        self.assertEqual({r["Ref"] for r in rows}, {r for r in self.parts if not r.startswith("TP")})
        for row in rows:
            fp = self.parts[row["Ref"]]
            x, y = location(fp)
            self.assertAlmostEqual(float(row["PosX"]), x)
            self.assertAlmostEqual(float(row["PosY"]), -y)
            self.assertEqual(row["Side"], "bottom" if fp.IsFlipped() else "top")
        self.assertTrue((OUT / "placement.pdf").read_bytes().startswith(b"%PDF"))
