"""Drawing-based board checks. Physical gauge and retention tests remain open."""
from math import hypot, radians, sin, cos
import unittest
import board_fixture
from xml.etree import ElementTree

import pcbnew as k

from scripts import jlcpcb
from scripts.mechanical import MOUNTS, check_drills, spacer_svg


def offset(pad):
    return k.ToMM(pad.GetPosition() - pad.GetParentFootprint().GetPosition())


class Mechanical(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.board = board_fixture.board()
        cls.parts = {fp.GetReference(): fp for fp in cls.board.GetFootprints()}

    def test_drawings_cover_assignments(self):
        rows = jlcpcb.read(jlcpcb.HW / "footprints.csv")
        refs = {f"RN{i}" for i in range(1, 19)} | {f"J{i}" for i in range(1, 9)}
        refs.update("C1 C2 C3 C20 C24 C26 C27 C28 C41 C49 C50 JP1 JP2 JP3 JP4 Q1 SW1 SW2 "
                    "U1 U3 U4 U5 U187 X1 Y1 LED1 LED2 LED3 LED4 D1 D2 D3 L1".split())
        self.assertCountEqual([row["ref"] for row in rows], refs)
        for row in rows:
            self.assertEqual(self.parts[row["ref"]].GetFPIDAsString(), row["footprint"])
        sockets = {r["ref"]: r for r in jlcpcb.read(jlcpcb.HW / "sockets.csv")}
        for ref, mpn, qty in [("U1", "1001-0-15-15-32-14-04-0", 128),
                              ("J2", "5822021-4", 1), ("U3", "DS1009-32AT1WX-0A2", 1)]:
            self.assertEqual((sockets[ref]["socket_mpn"], int(sockets[ref]["qty"])), (mpn, qty))

    def test_individual_receptacles_and_spacer(self):
        cpu = self.parts["U1"]
        # UM 14-4. The F row has BOTH inner contacts, H has neither.
        inner = {"K": {4, 5, 10}, "F": {4, 10}, "D": {4, 5, 10}}
        pins = {f"{r}{i}" for r in "ABCDEFGHJKLMN" for i in range(1, 14)
                if r in "ABCLMN" or i <= 3 or i >= 11 or i in inner.get(r, set())}
        self.assertEqual({p.GetNumber() for p in cpu.Pads()}, pins)
        drawing = ElementTree.fromstring(spacer_svg(cpu))
        circles = {c.attrib["id"]: c for c in drawing.findall(".//{*}circle")}
        self.assertEqual(set(circles), pins)
        for p in cpu.Pads():
            self.assertEqual(k.ToMM(p.GetDrillSize()), (.61, .61))
            c = circles[p.GetNumber()]
            self.assertEqual(float(c.get("r")), .55)
            for axis, pos in zip(("cx", "cy"), offset(p)):
                self.assertAlmostEqual(float(c.get(axis)), 17.5 + pos)
        # Conditional on Mill-Max confirming the section on p. 1.
        self.assertGreater(4.32 - 1.70, 2.34 + .13)
        self.assertLess(4.95 - 1.60, 3.71 - .13)

    def test_te_socket_side_rotated_180(self):
        socket = self.parts["J2"]
        self.assertEqual(socket.GetValue(), "MT16D832M-6")
        posts = []
        pins = []
        for p in socket.Pads():
            x, y = offset(p)
            if not p.GetNumber():
                self.assertEqual(p.GetAttribute(), k.PAD_ATTRIB_NPTH)
                posts.append((x, y, k.ToMM(p.GetDrillSize().x)))
                continue
            n = int(p.GetNumber())
            pins.append(n)
            self.assertEqual(p.GetAttribute(), k.PAD_ATTRIB_PTH)
            self.assertEqual(k.ToMM(p.GetDrillSize()), (1.02, 1.02))
            self.assertAlmostEqual(x, -95.25/2 + (n-1)*1.27 + (5.08 if n > 36 else 0))
            self.assertAlmostEqual(y, -1.27 if n % 2 else 1.27)
        self.assertCountEqual(pins, range(1, 73))
        self.assertCountEqual(posts, [(-55.88, 0, 1.63), (0, 0, 1.63), (55.88, 0, 2.41)])
        # AMP 408-9413 p. 2, approximate 30° insertion from the open north.
        theta = radians(30)
        self.assertLess(25.65*sin(theta) + 8.98/2*cos(theta) + 1, 18)
        self.assertLess(108.20, 128)
        self.assertLess(8.98, 9.14)

    def test_reject_wrong_locator_drill(self):
        data = (b"T4C0.650\nT4\nX79.11Y-26.28\nX84.89Y-26.28\nX228.91Y-168.72\nX234.69Y-168.72\nT1C1.630\nT2C2.410\nT1\nX73.12Y-49.0\nX129.0Y-49.0\n"
                b"T2\nX184.88Y-49.0\nT3C3.400\nT3\nX64.6Y-37.65\nX259Y-37.65\nX64.6Y-170\nX259Y-170\n")
        check_drills("NPTH", data)
        for edit in (data.replace(b"3.400", b"3.200"), data.replace(b"X64.6Y-37.65", b"X56Y-25"),
                     data.replace(b"T2\n", b"T1\n"), data.replace(b"X129.0Y-49.0\n", b""),
                     data + b"X184.88Y-49.0\n"):
            with self.assertRaisesRegex(ValueError, "J2"):
                check_drills("NPTH", edit)

    def test_capacitor_lands(self):
        for refs, span, size in [
            ("C1", 5.1, (1.8, 5.4)), ("C2 C24 C50", 2.95, (1.15, 2.7)),
            ("C3 C20 C49", 2.95, (1.15, 1.8)), ("C26 C27 C28 C41", 1.9, (1, 1.45)),
        ]:
            for ref in refs.split():
                for p in self.parts[ref].Pads():
                    self.assertAlmostEqual(hypot(*offset(p)), span/2, places=5)
                    self.assertEqual(k.ToMM(p.GetSize()), size)

    def test_headers_switches_and_networks(self):
        for ref, cols, rows in [("J1", 2, 5), ("JP1", 1, 2), ("JP2", 1, 2), ("JP3", 1, 2), ("JP4", 1, 2),
                                *((r, 1, 6) for r in ("J3", "J6", "J7", "J8"))]:
            f = self.parts[ref]
            self.assertEqual(len(f.Pads()), cols*rows)
            for p in f.Pads():
                j, i = divmod(int(p.GetNumber()) - 1, cols)
                self.assertEqual(offset(p), (j*2.54, 0) if f.GetOrientationDegrees() == 90
                                 else (i*2.54, j*2.54))
                self.assertEqual(k.ToMM(p.GetDrillSize().x), 1)
        self.assertEqual([self.parts["J1"].FindPadByNumber(str(i)).GetNetname()
                          for i in range(1, 11)],
                         ["VCC", "GND", "VCC", "GND", "3V3", "GND", "AUX", "GND", "MR#", "GND"])
        for i in range(1, 19):
            f = self.parts[f"RN{i}"]
            self.assertEqual(len(f.Pads()), 9)
            for p in f.Pads():
                self.assertAlmostEqual(hypot(*offset(p)), (int(p.GetNumber())-1)*2.54)
                self.assertEqual(k.ToMM(p.GetDrillSize().x), .9)
        for ref in ("SW1", "SW2"):
            f = self.parts[ref]
            self.assertEqual({tuple(map(abs, offset(p))) for p in f.Pads()}, {(2.075, 1.075)})
            self.assertEqual(len({(offset(p)[1], p.GetNetname()) for p in f.Pads()}), 2)

    def test_smd_lands(self):
        for ref, pitch, size in [
            ("X1", (1.1, .8), (1.4, 1)), ("Y1", (1.1, .8), (1.4, 1.1)),
            ("LED1", (.7, 0), (.7, .7)), ("U5", (1.3, .95), (1.1, .6)),
            ("U187", (.6, .5), (.7, .25)),
        ]:
            for p in self.parts[ref].Pads():
                x, y = map(abs, offset(p))
                longer = ref == "U187" and p.GetNumber() == "1"
                self.assertAlmostEqual(x, .55 if longer else pitch[0])
                self.assertEqual(y, 0 if (ref, p.GetNumber()) in
                                 {("U5", "2"), ("U187", "2"), ("U187", "5")} else pitch[1])
                self.assertEqual(k.ToMM(p.GetSize()), (.8, .25) if longer else size)
        self.assertEqual(self.parts["LED1"].FindPadByNumber("1").GetNetname(), "/Control/LED_K")

    def test_card_and_usb(self):
        usb, card = self.parts["J4"], self.parts["J5"]
        slots = [p for p in usb.Pads() if p.GetAttribute() == k.PAD_ATTRIB_PTH]
        self.assertCountEqual([offset(p) for p in slots], [(x, y) for x in (-4.32, 4.32) for y in (-3.105, 1.075)])
        for p in slots:
            self.assertEqual(k.ToMM(p.GetDrillSize()), (.6, 1.7 if offset(p)[1] < 0 else 1.4))
            self.assertEqual(p.GetNetname(), "GND")
        for i in range(1, 9):
            x, y = offset(card.FindPadByNumber(str(i)))
            self.assertAlmostEqual(x, 2.775 - (i-1)*1.1)
            self.assertAlmostEqual(y, -7.725)
        for p in card.Pads():
            if int(p.GetNumber()) >= 9:
                self.assertEqual(p.GetNetname(), "/IO/SD_CD#" if p.GetNumber() == "9" else "GND")
        self.assertEqual(len(card.Zones()), 5)
        self.assertTrue(all(z.GetDoNotAllowTracks() and z.GetDoNotAllowVias() for z in card.Zones()))

    def test_standoff_clearance(self):
        self.assertEqual(MOUNTS, {"H1": (64.6, 37.65), "H2": (259, 37.65),
                                  "H3": (64.6, 170), "H4": (259, 170)})
        self.assertEqual({r for r in self.parts if r.startswith("H")}, set(MOUNTS))
        for ref, centre in MOUNTS.items():
            hole = self.parts[ref]
            pad, = hole.Pads()
            for actual, target in zip(k.ToMM(pad.GetPosition()), centre):
                self.assertAlmostEqual(actual, target, places=5)
            self.assertEqual(k.ToMM(pad.GetDrillSize()), (3.4, 3.4))
            self.assertEqual(pad.GetAttribute(), k.PAD_ATTRIB_NPTH)
            self.assertFalse(pad.GetNetname())
            self.assertEqual(k.ToMM(pad.GetLocalClearance()), 2.3)
            for flag in (k.FP_BOARD_ONLY, k.FP_EXCLUDE_FROM_POS_FILES, k.FP_EXCLUDE_FROM_BOM):
                self.assertTrue(hole.GetAttributes() & flag)
        # Check both faces and the copper envelope. The 8 mm
        # service cylinders and printed rings must fit with room to spare.
        for item in [*self.board.GetTracks(), *self.board.Zones(), *self.board.GetPads()]:
            if isinstance(item, k.PAD) and item.GetParentFootprint().GetReference() in MOUNTS:
                continue
            box = item.GetBoundingBox()
            self.assertGreaterEqual(k.ToMM(box.GetLeft()), 60)
            self.assertLessEqual(k.ToMM(box.GetRight()), 264)
        boxes = [fp.GetBoundingBox(False, False) for r, fp in self.parts.items() if r not in MOUNTS]
        boxes += [g.GetBoundingBox() for g in self.board.GetDrawings()
                  if g.GetLayer() in (k.F_SilkS, k.B_SilkS)]
        for x, y in MOUNTS.values():
            for box in boxes:
                dx = max(0, k.ToMM(box.GetLeft())-x, x-k.ToMM(box.GetRight()))
                dy = max(0, k.ToMM(box.GetTop())-y, y-k.ToMM(box.GetBottom()))
                self.assertGreater(hypot(dx, dy), 4.3)

    def test_button_access(self):
        for owner, x, y, w, h in [("SW1", 158, 12, 4, 4), ("SW2", 193, 83, 4, 4)]:
            for ref, f in self.parts.items():
                if ref == owner or (owner and f.IsFlipped()):
                    continue
                b = f.GetBoundingBox(False, False)
                self.assertTrue(k.ToMM(b.GetRight()) <= 60+x or k.ToMM(b.GetLeft()) >= 60+x+w
                                or k.ToMM(b.GetBottom()) <= 40+y or k.ToMM(b.GetTop()) >= 40+y+h,
                                (owner, ref))

    def test_front_stencil(self):
        from math import pi
        windows = []
        for ref in ("U4", "U187", "D1", "D2", "D3"):
            for p in self.parts[ref].Pads():
                if p.GetNumber() == "81":
                    self.assertFalse(p.IsOnLayer(k.F_Paste))
                    continue
                self.assertTrue(p.IsOnLayer(k.F_Paste))
                self.assertEqual(k.ToMM(p.GetSolderPasteMargin(k.F_Cu)), (0, 0))
                self.assertEqual(p.IsOnLayer(k.F_Mask), bool(p.GetNumber()))
                self.assertFalse(p.GetLocalSolderMaskMargin())
                a, b = k.ToMM(p.GetSize())
                r = k.ToMM(p.GetRoundRectCornerRadius())
                area = a*b - (4-pi)*r*r
                perimeter = 2*(a+b) - (8-2*pi)*r
                self.assertGreater(area / (perimeter * .10), .66)
                if not p.GetNumber():
                    windows.append(area)
        self.assertEqual(len(windows), 9)
        self.assertAlmostEqual(sum(windows)/3.4**2, .61, places=2)

    def test_switching_return_and_feedback(self):
        plane, = [z for z in self.board.Zones() if z.GetNetname() == "GND"]
        self.assertEqual(plane.GetLayer(), k.In1_Cu)
        for x, y in [(230, 167.6), (230, 169), (230, 172.5), (229.5, 173.2),
                     (228.5, 173.6), (230, 174.4), (231.5, 175.2)]:
            self.assertFalse(plane.HitTestFilledArea(k.In1_Cu, k.VECTOR2I_MM(x, y - 10)))
        tracks = list(self.board.GetTracks())
        lx = [t for t in tracks if t.GetNetname() == "/IO/LX"]
        self.assertTrue(lx and all(t.GetLayer() == k.F_Cu and not isinstance(t, k.PCB_VIA)
                                   for t in lx))
        self.assertLess(sum(k.ToMM(t.GetLength()) for t in lx), 7)
        # One unbranched sense path to C26. Distribution must leave at the capacitor.
        point = self.parts["U4"].FindPadByNumber("65").GetPosition()
        target = self.parts["C26"].FindPadByNumber("1")
        for _ in range(10):
            candidates = [t for t in tracks if t.GetNetname() == "/IO/1V1"
                          and point in (t.GetStart(), t.GetEnd())]
            self.assertEqual(len(candidates), 1)
            t = candidates[0]
            self.assertEqual(t.GetLayer(), k.F_Cu)
            self.assertNotIsInstance(t, k.PCB_VIA)
            tracks.remove(t)
            point = t.GetEnd() if point == t.GetStart() else t.GetStart()
            if target.HitTest(point):
                break
        self.assertTrue(target.HitTest(point))

    def test_usb_clamps(self):
        for ref, signal, pin in [("D1", "USB_DM", "B7"), ("D2", "USB_DP", "A6"), ("D3", "VBUS", "A4")]:
            io, gnd = (self.parts[ref].FindPadByNumber(n) for n in ("1", "2"))
            source = self.parts["J4"].FindPadByNumber(str(pin))
            self.assertEqual(io.GetNetname(), "/IO/" + signal)
            self.assertEqual(io.GetNetname(), source.GetNetname())
            self.assertEqual(gnd.GetNetname(), "GND")
            self.assertLess(hypot(*k.ToMM(io.GetPosition()-source.GetPosition())), 4)
            self.assertEqual(k.ToMM(io.GetSize()), (.3, .5))
