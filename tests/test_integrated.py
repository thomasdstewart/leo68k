"""14P/Q design checks. These are not measurements or converter models."""

import csv
from collections import Counter
import unittest

from scripts.integrated import Board, Supply, SOURCE


class Integrated(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        b = Board()
        for draw in (b.power, b.cpu, b.dram, b.control, b.io):
            draw()
        b.page("Supply", "A0", "test")
        supply = Supply(b)
        for draw in (supply.input, supply.rails, supply.controller, supply.logic):
            draw()
        cls.parts = {i[0]: (i[1], [p.net for p in i[5]]) for i in b.items["Supply"]
                     if isinstance(i, tuple)}
        cls.shared = {n for n, sheets in b.nets.items() if "Supply" in sheets and len(sheets)>1}

    def test_supply_boundary_and_inlet(self):
        self.assertEqual(self.shared, {"GND", "VCC", "3V3", "AUX", "MR#", "CLK.0",
                                       "CPU_RESET#", "BUS_OE#", "READ_OE#", "1V1"})
        self.assertEqual(Counter(self.parts["J9"][1]), dict(GND=5, PD20=4, CC1=1, CC2=1, NC=6))
        self.assertEqual({r for r, (_, nets) in self.parts.items() if "PD20" in nets},
                         {"J9", "U300", "C305"})
        self.assertEqual(self.parts["U300"][1][19:25], ["PPHV"]*3+["PD20"]*3)
        self.assertEqual(self.parts["U300"][1][31:33], ["PD20"]*2)
        self.assertEqual(self.parts["U300"][1][-2:], ["GND", "DRAIN"])

    def test_controller_and_clamp(self):
        pins = self.parts["U315"][1]
        for numbers, expected in (
                ((14,15,16,17,20,21,22,23), "REQ_PRE REQ_BYP REQ_V REQ_A REQ_HI REQ_I RELEASE HEART"),
                ((8,9,10,11,24,25), "SENSE0 SENSE1 SENSE2 SENSE3 SENSE4 SENSE5"),
                ((33,34,35,36,61,62), "SAFE TICKING ISOLATED GRANTED PSCL PSDA")):
            self.assertEqual([pins[n-1] for n in numbers], expected.split())
        self.assertIn(("10k", ["VCC", "HOLD_GATE"]), self.parts.values())
        self.assertIn(("BSS138", ["HOLD_GATE", "GND", "MR#"]), self.parts.values())
        self.assertIn(("2N7002", ["UNHOLD", "GND", "HOLD_GATE"]), self.parts.values())

    def test_storage_and_current(self):
        bank = sum(v == ("10000u 35V", ["STORE", "GND"]) for v in self.parts.values())
        self.assertEqual(bank, 10)
        watts = ((5.25*5.3 + 3.465*2.4) + 4)/.8 + 3
        self.assertLess(watts/16.5, 3.4)
        self.assertGreater(.5 * bank * .008 * (16**2 - 10**2), watts * .1)
        for net, value, count in (("PRE_OUT", "160", 16), ("BYP_OUT", "720m", 4)):
            self.assertEqual(sum(v == (value, [net, "STORE"]) for v in self.parts.values()), count)

    def test_injection_and_unresolved_tolerance(self):
        self.assertEqual([self.parts[r][0] for r in ("R347", "R348", "R386")],
                         ["4k10", "806", "12k"])
        gain = 1 + 4100/806 + 4100/12000
        self.assertAlmostEqual(.795*gain, 5.111, places=3)
        self.assertAlmostEqual(.795*gain - 3.3*4100/12000, 3.983, places=3)
        self.assertGreater(.815*gain, 5.22)  # Cannot release unscreened converters.

    def test_placement_inventory(self):
        with (SOURCE/"placement.csv").open() as stream:
            rows = list(csv.DictReader(stream))
        self.assertEqual(len(rows), len(self.parts))
        self.assertEqual({r["ref"]: r["value"] for r in rows},
                         {r: v for r, (v, _) in self.parts.items()})
        for row in rows:
            self.assertTrue(0 < float(row["x"]) < 220 and 0 < float(row["y"]) < 110)
