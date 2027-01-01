"""Step 14D installed indicators, pin-level simulation and mechanical reservations."""
import csv
from math import dist, radians, tan
import unittest
import board_fixture

import pcbnew as k

from scripts.layout import OUT, PCB, location
from scripts.local import LocalBus
from sim.indicators import BASE, BRANCHES, IndicatorBus, LIMIT_PF, capacitance, electrical, timing
from sim.parts import loads
from sim.routed import loads as routed_loads


class Indicators(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with (OUT / "routing.csv").open() as f:
            cls.routes = {row["net"]: row for row in csv.DictReader(f)}
        cls.board = board_fixture.board()
        cls.parts = {fp.GetReference(): fp for fp in cls.board.GetFootprints()}

    def test_isolation_and_rejected_direct_taps(self):
        self.assertIs(IndicatorBus.packages, LocalBus.packages)
        after = loads(LocalBus.packages)
        self.assertCountEqual(after["PERIPH_OK"], [("U145.5", 5), ("U192.8", 5), ("U196.1", 10)])
        self.assertEqual(after["HALT_LED#"], [("U145.9", 5)])
        self.assertIn(("U185.9", 5), after["HALT#"])
        # Use the routed baseline to show why the two direct branches fail.
        traces = {net.split("/")[-1]: row for net, row in self.routes.items()}
        base = {net: pf for net, _, _, pf, *_ in routed_loads(traces)}
        self.assertGreater(base["CPU_RESET#"] + 5, LIMIT_PF)
        direct = dist(self.pad("U144", 2), self.pad("U145", 9))
        self.assertGreater(base["HALT#"] - .12 * (72.064 - BASE["HALT#"][0]) - 1.20
                           + .12 * direct + .30 + 2, LIMIT_PF)
        # PERIPH_OK now crosses sheets.
        self.assertEqual({(p.GetParentFootprint().GetReference(), p.GetNumber())
                          for p in self.board.GetPads() if p.GetNetname() == "PERIPH_OK"},
                         {("U145", "5"), ("U197", "8"), ("U192", "8"), ("U196", "1")})

    def pad(self, ref, pin):
        return location(self.parts[ref].FindPadByNumber(str(pin)))

    def test_routed_branches(self):
        traces = {net.split("/")[-1]: row for net, row in self.routes.items()}
        for name, (mm, vias) in BRANCHES.items():
            row = traces[name]
            self.assertLessEqual(float(row["track_mm"]), BASE[name][0] + mm, name)
            if name == "HALT#":
                # Two extra vias from restoring displaced copper. Keep the
                # original indicator budget visible pending the 14T review.
                self.assertEqual(int(row["vias"]), BASE[name][1] + vias + 2)
            else:
                self.assertLessEqual(int(row["vias"]), BASE[name][1] + vias, name)
        self.assertEqual(capacitance(self.routes), {
            "CPU_RESET#": 47.943, "HALT#": 48.348, "PERIPH_OK": 31.821, "HALT_LED#": 12.876})
        self.assertLess(max(capacitance(self.routes).values()), LIMIT_PF)
        long = dict(traces, **{"HALT#": dict(traces["HALT#"], trace_pF=12)})
        self.assertGreater(capacitance(long)["HALT#"], LIMIT_PF)

    def test_supply_and_release(self):
        result = electrical()
        for key, limit in [("extra LED rail mA", 13.1), ("LED sink mA", 16),
                           ("U144 low mA", 8), ("U197 low mA", 8), ("U185 low mA", 20),
                           ("F12 leakage mA", .30), ("U145 reset mA", 16), ("CPU reset mA", 10.7),
                           ("off shunt V", 1.7), ("U145 junction C", 150),
                           ("F12 ns/V at 2 V", 20)]:
            self.assertLess(result[key], limit, key)
        self.assertGreater(result["F12 high V"], 4.54)
        for period in (62.5, 40):
            for name, margin in timing(period).items():
                self.assertGreater(margin, 0, name)
        self.assertLess(timing(16)["HALT feedback setup"], 0)

    def test_independent_startup_and_peripheral_reset(self):
        b = IndicatorBus()
        self.assertEqual(b.lights(), {"5V": True, "RESET": True, "HALT": True, "STATUS": False})
        for _ in range(3977):
            b.tick()
        self.assertEqual(b.lights(), {"5V": True, "RESET": True, "HALT": True, "STATUS": False})
        for _ in range(4):
            b.tick()
            self.assertEqual(b.lights(), {"5V": True, "RESET": True, "HALT": False, "STATUS": False})
        b.tick()
        self.assertFalse(b.lights()["RESET"])
        b.beat(0xd0000000, write=3)
        for ready in (False, True):
            for asserted in (False, True, False):
                self.assertEqual(b.lights(cpu_reset=asserted, ready=ready),
                                 {"5V": True, "RESET": asserted, "HALT": False, "STATUS": True})
                self.assertTrue(b.nets["ROM_OFF"])
        b.update({"SUP_OK": 0})
        self.assertEqual(b.lights(), {"5V": True, "RESET": True, "HALT": True, "STATUS": False})
        self.assertFalse(b.nets["ROM_OFF"])

    def test_top_window(self):
        # Board-relative coordinates in mm, matching docs/board-review.md.
        outline = k.SHAPE_POLY_SET()
        self.assertTrue(self.board.GetBoardPolygonOutlines(outline))
        box = outline.BBox()
        ox, oy = k.ToMM(box.GetOrigin())
        self.assertEqual((ox, oy), (60, 20))
        for i, x in enumerate((63, 45, 51, 57), 1):
            fp = self.parts[f"LED{i}"]
            self.assertFalse(fp.IsFlipped())
            self.assertEqual(location(fp), (ox+x, oy+151))
            self.assertLess(self.pad(f"LED{i}", 1)[0], self.pad(f"LED{i}", 2)[0])
        self.assertEqual(location(self.parts["J8"]), (ox+176, oy+32))
        left, top, right, bottom = 43, 149, 65, 153
        # Kento maximum body and 0.21 mm registration budget, aperture at most 2 mm above it, ±25° on both axes.
        spread = 2 * tan(radians(25))
        for x in (45, 51, 57, 63):
            self.assertGreater(min(x-left, right-x), .85 + .21 + spread)
            self.assertGreater(min(151-top, bottom-151), .45 + .21 + spread)
        for ref, fp in self.parts.items():
            if ref.startswith("LED") or fp.IsFlipped():
                continue
            box = fp.GetBoundingBox(False, False)
            self.assertTrue(k.ToMM(box.GetRight()) <= ox+left or k.ToMM(box.GetLeft()) >= ox+right
                            or k.ToMM(box.GetBottom()) <= oy+top or k.ToMM(box.GetTop()) >= oy+bottom, ref)
        j8 = self.parts["J8"].GetBoundingBox(False, False)
        # Allow a north exit and 1 mm around the header body.
        self.assertLess(right, k.ToMM(j8.GetLeft()) - ox - 1)
        self.assertLess(k.ToMM(j8.GetBottom()) - oy + 1, top)
