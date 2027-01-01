"""14P–R connectivity and DC bounds. No analogue or bench results."""

import csv
from collections import Counter
from math import dist
import unittest

from scripts.schematic import Board
from scripts.integrated import Supply, SOURCE


class Integrated(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        b = Board()
        for draw in (b.power, b.cpu, b.dram, b.control, b.io):
            draw()
        b.page("Supply", "A2", "test")
        supply = Supply(b)
        supply.input()
        supply.rails()
        with (SOURCE/"placement.csv").open() as stream:
            cls.rows = list(csv.DictReader(stream))
        cls.parts = {i[0]: (i[1], [p.net for p in i[5]]) for i in b.items["Supply"]
                     if isinstance(i, tuple)}
        cls.shared = {n for n, sheets in b.nets.items() if "Supply" in sheets and len(sheets) > 1}

    def test_supply_legends(self):
        with (SOURCE / "silk.csv").open() as stream:
            rows = list(csv.DictReader(stream))
        self.assertCountEqual([r["ref"] for r in rows], set(self.parts) - {"J9", "J10"})
        for row in rows:
            self.assertIn(row["angle"], ("0", "90"))
            ref = row["ref"]
            if ref.startswith("U"):
                self.assertTrue(row["legend"].startswith(ref + " PWR"))
            elif ref in {"C303", "C326", "R332", "D301", "D302", "D303"}:
                self.assertEqual(row["legend"], "ref")
            else:
                self.assertIn(row["legend"], ("stack", "line"))

    def resistance(self, ref, a, b="GND"):
        value, pins = self.parts[ref]
        self.assertEqual(pins, [a, b])
        return float(value.replace("k", ".")) * (1000 if "k" in value else 1)

    def gain(self, first, rail, tap, bottom="GND"):
        return 1 + self.resistance(f"R{first}", rail, tap) / self.resistance(f"R{first+1}", tap, bottom)

    def test_supply_boundary_and_inlet(self):
        self.assertEqual(self.shared, {"GND", "VCC", "3V3", "AUX", "MR#", "CLK.0"})
        self.assertEqual(Counter(self.parts["J9"][1]), dict(GND=5, PD20=4, CC1=1, CC2=1, NC=6))
        self.assertEqual(self.parts["J10"][1], ["PSCL", "PSDA", "GND"])
        self.assertEqual(self.parts["U300"][1],
                         ("CC1 CC1 NC CC2 CC2 GND PSCL PSDA DISCH GND NC GND GND NC NC SINK# "
                          "NC VMON NC OK2# PD_1V2 GND PD_2V7 PD20 GND").split())
        self.assertEqual({r for r, (_, nets) in self.parts.items() if "PD20" in nets},
                         {"J9", "U300", "U301", "R300", "R302", "R304", "R306", "R308", "C300", "C304", "D301"})

    def test_both_open_drains_must_sink(self):
        self.assertEqual(self.parts["U301"][1],
                         "EF_EN EF_OV V_EN PGTH PD20 IN20 SLEW GND ILIM NC".split())
        for i, net in enumerate(("SINK#", "OK2#")):
            self.assertEqual(self.parts[f"Q{300+i}"], ("2N7002", [net, "GND", "EF_EN"]))
            self.assertGreater(17.8 / self.gain(302+2*i, "PD20", net), 2.5)
        uv = self.gain(306, "PD20", "EF_EN")
        ov = self.gain(308, "PD20", "EF_OV")
        self.assertGreater(1.183 * uv, 15.75)
        self.assertLess(1.223 * uv, 17.8)
        self.assertGreater(1.183 * ov, 21)
        self.assertLess(1.223 * ov, 23)
        self.assertLess(1.223 * self.gain(310, "IN20", "PGTH"), 17.8)

    def test_cascaded_load_and_trip_budget(self):
        self.assertEqual(self.parts["U302"][1], "IN20 IN20 GND V_EN GND GND FB5 SS5 NC VCC VCC GND".split())
        self.assertEqual(self.parts["U303"][1], "VCC GND VCC NC AUX".split())
        self.assertEqual(self.parts["U306"], ("TPS62130ARGTR", (
            "BUCK_SW BUCK_SW BUCK_SW MR# FB3 GND GND GND SS3 VCC VCC VCC IO_EN "
            "3V3 GND GND GND").split()))
        self.assertEqual(self.parts["L300"], ("1uH", ["BUCK_SW", "3V3"]))
        io_watts = 3.465 * 2.2 / .90
        self.assertLess(5.5 + io_watts / 4.95, 7.25)
        watts = (5.25 * 5.5 + io_watts) / .90 + 1
        trip = 3334 / self.resistance("R312", "ILIM")
        self.assertLess(watts / 17.8, .90 * trip)
        self.assertLess(1.10 * trip, 3)  # Assumed ±10%, qualify actual lots.

    def test_early_clock_and_veto(self):
        self.assertEqual(self.parts["U304"][1], "GND CLK_TAP AUX GND CLOCK_OK CK_C CK_RC AUX".split())
        self.assertEqual(self.parts["R317"], ("390", ["CLK.0", "CLK_TAP"]))
        self.assertEqual(self.parts["Q302"][1], ["CLOCK_OK", "GND", "GUARD_LOW"])
        self.assertEqual(self.parts["U305"][1], "IO_EN GND SENSE5 GUARD VCC V_EN".split())
        slow = self.gain(323, "VCC", "GUARD")
        fast = slow + self.resistance("R323", "VCC", "GUARD") / self.resistance("R325", "GUARD", "GUARD_LOW")
        main = self.gain(315, "VCC", "FB5")
        self.assertEqual(self.parts["C305"], ("22u 10V", ["SS5", "GND"]))
        # 60 uA into at least 15 uF effective, LDO plus oscillator starts.
        self.assertLess(3.6 + (1.15 + 10) * 0.060 / 15 * 6.42, .396 * slow)
        self.assertLess(.404 * slow, 4.75)
        self.assertLess(.404 * self.gain(320, "VCC", "SENSE5"), .795 * main)
        self.assertLess(.795 * main, .396 * fast)
        self.assertGreater(.815 * main, .396 * fast)  # Unscreened overlap is still open.

    def test_reset_window_and_early_loss(self):
        self.assertEqual(self.parts["U307"], ("TLV9024PWR",
            "MR# MR# VCC VREF UV5 VREF V_EN VREF IO_UV IO_OV VREF GND MR# MR#".split()))
        self.assertEqual(self.parts["U308"], ("REF3425IDBVR", "GND GND VCC VCC VREF VREF".split()))
        for i, value, rail in ((324, "100n", "VCC"), (325, "100n", "VCC"),
                               (326, "1u", "VREF"), (327, "22u 10V", "3V3"),
                               (328, "22u 10V", "3V3")):
            self.assertEqual(self.parts[f"C{i}"], (value, [rail, "GND"]))
        self.assertAlmostEqual(2.5 * self.gain(328, "3V3", "IO_UV"), 3.31)
        self.assertAlmostEqual(2.5 * self.gain(330, "3V3", "IO_OV"), 3.4125)
        self.assertAlmostEqual(2.5 * self.gain(332, "VCC", "UV5"), 4.94)
        top = self.resistance("R313", "IN20", "V_EN")
        bottom = self.resistance("R314", "V_EN")
        # Require combined leakage from -10 to +30 uA including EN hysteresis.
        for supply, sign in ((17.8, -1), (22.2, 1)):
            a, b = top * (1 - sign*.001), bottom * (1 + sign*.001)
            voltage = (supply/a + (30e-6 if sign > 0 else -10e-6)) / (1/a + 1/b)
            self.assertTrue(2.51 < voltage < 5.0)

    def test_placement_inventory(self):
        rows = self.rows
        self.assertEqual(len(rows), len(self.parts))
        self.assertEqual({r["ref"]: r["value"] for r in rows},
                         {r: v for r, (v, _) in self.parts.items()})
        self.assertEqual(Counter(r["ref"][0] for r in rows),
                         dict(U=9, R=34, C=29, Q=3, D=4, L=1, J=2))
        for row in rows:
            ref = row["ref"]
            self.assertEqual(row["side"], "B" if ref in ("D301", "D302", "D303", "R317") else "F")
            x, y = float(row["x"]), float(row["y"])
            if ref == "R317":
                self.assertLess(dist((x, y), (108.5, 81)), 2.5)  # TP21
                self.assertIn("0402", row["footprint"])
            else:
                self.assertTrue(0 < x < 220 and 0 < y < 20)
            self.assertIn(int(row["angle"]), (-90, 0, 90, 180))

    def test_north_strip(self):
        xy = {r["ref"]: (float(r["x"]), float(r["y"])) for r in self.rows}
        angle = {r["ref"]: int(r["angle"]) for r in self.rows}
        self.assertEqual((xy["J9"][1], angle["J9"]), (3.675, 180))
        self.assertLess(xy["J10"][0], xy["J9"][0])
        self.assertLess(xy["J9"][0], 40)
        self.assertGreater(xy["U307"][0], 180)
        # Straight-line placement budgets only. KiCad checks the full boxes
        # and copper separately when the board is generated.
        x, y = xy["U302"]
        self.assertGreaterEqual(min(y, 20-y) - 7.81, 2)
        vin, vout = (x-9.5, y-6.35), (x-9.5, y+6.35)
        self.assertLess(dist(vout, (160, 23)), 20)  # J1.1
        self.assertLess(dist(vin, xy["C310"]), 5)
        self.assertLess(dist(vout, xy["C314"]), 5)
        self.assertEqual(angle["L300"], 180)
        x, y = xy["U306"]
        lx, ly = xy["L300"]
        self.assertLess(dist((x-1.4625, y), (lx+1.35, ly)), 3.5)  # SW2 to L300.1
        self.assertLess(dist(xy["C323"], xy["L300"]), 6)
        self.assertLess(dist(xy["C322"], xy["U306"]), 5)

    def test_inlet_clamps(self):
        self.assertEqual(self.parts["D301"],
                         ("TVS2200DRVR", ["GND"] * 3 + ["PD20"] * 3 + ["GND"]))
        for i in (1, 2):
            self.assertEqual(self.parts[f"D{301+i}"], ("TPD1E10B06DYAR", [f"CC{i}", "GND"]))
        xy = {r["ref"]: (float(r["x"]), float(r["y"])) for r in self.rows}
        for ref, x in (("D302", 33.25), ("D303", 30.25), ("D301", 34.4)):
            self.assertLess(dist(xy[ref], (x, 7.35)), 4)

    def test_copper_artwork(self):
        lengths, vias = Counter(), Counter()
        holes = set()
        with (SOURCE/"routes.csv").open() as stream:
            for net, layer, width, x, y, u, v in list(csv.reader(stream))[1:]:
                w, x, y, u, v = map(float, (width, x, y, u, v))
                self.assertIn(layer, ("F", "B", "I", "V"))
                for a, b in ((x, y), (u, v)):
                    self.assertTrue(10 < a < 214 and 0 < b < 155)
                if layer == "V":
                    self.assertEqual((x, y), (u, v))
                    self.assertNotIn((x, y), holes)
                    holes.add((x, y))
                    self.assertGreaterEqual(w/4, .075)  # half-diameter finished hole
                    vias[net] += 1
                else:
                    self.assertGreaterEqual(w, .1)
                    self.assertNotEqual((x, y), (u, v))
                    lengths[net] += dist((x, y), (u, v))
                if net == "BUCK_SW":
                    self.assertEqual(layer, "F")
        self.assertGreater(lengths["BUCK_SW"], 0)
        self.assertLess(lengths["BUCK_SW"], 5)
        self.assertTrue(2.98 < lengths["CLK.0"] < 3)
        self.assertTrue(100 < lengths["CLK_TAP"] < 102)
        self.assertEqual(vias["CLK_TAP"], 14)
        self.assertLess(.12 * lengths["CLK_TAP"] + .30 * vias["CLK_TAP"] + 3, 20)
        self.assertEqual([vias[n] for n in ("PD20", "IN20", "VCC", "3V3", "GND")],
                         [16, 22, 24, 9, 103])
