"""Electrical allocations and external interlock, without physical measurements."""
import unittest

from scripts import jlcpcb as j
from scripts.power import budget, clock, screen_lot, supply_floor
from sim.sequencer import Sequencer


class Power(unittest.TestCase):
    def test_supply_and_inrush(self):
        for mhz in (16, 25):
            rows = list(budget(j.REVIEW / "netlist.xml", j.routing(), mhz))
            self.assertEqual([row[1] for row in rows], [1158.147, 12.4, 172.3])
            for rail, _, run, extra, limit, spare in rows:
                if mhz == 25 and rail == "VCC":
                    # 25 MHz remains disabled. Record the missed reserve.
                    self.assertAlmostEqual(spare, 75.279)
                    self.assertLess(spare, 80)
                else:
                    self.assertGreater(spare, {"VCC": 80, "3V3": 200, "AUX": 80}[rail], rail)
                self.assertAlmostEqual(run + extra + spare, limit, places=2)
        # The management qualifier consumes enough reserve to constrain VCC ramp.
        self.assertLess(next(budget(j.REVIEW / "netlist.xml", j.routing(), slew=.08))[-1], 0)
        full = next(budget(j.REVIEW / "netlist.xml", j.routing(), slew=1))
        self.assertLess(full[-1], 100)
        self.assertAlmostEqual(rows[0][3], full[3] * .026, places=3)
        self.assertLess(next(budget(j.REVIEW / "netlist.xml", j.routing(), slew=2))[-1], 0)
        self.assertLess(5.3 * .55, 3)
        self.assertGreater(5.3 * .57, 3)
        self.assertLess((5.3 + .2 + 2.2)/5, 1.75)
        self.assertGreater(supply_floor(5.19, .025, 5.3*.55), 5)
        self.assertGreater(supply_floor(3.35, .025, .2), 3.135)
        self.assertGreater(supply_floor(3.40, .015, 2.2), 3.25)

    def test_required_lot_corners(self):
        # Synthetic acceptance examples. No lot has been received.
        good = dict(cin_min=10*.9*.85*.65, cin_esr=50,
                    cout_min=4*.95, cout_max=5.35, cout_esr=250, cout_esl=6,
                    hot_isat=1.5, hot_dcr=250, top_ppm=1000, bottom_ppm=-1000)
        self.assertTrue(screen_lot(**good))
        for key, value in dict(cin_min=4.23, cin_esr=51, cout_min=3.5955, cout_max=5.9455,
                               cout_esr=251, cout_esl=6.1, hot_isat=1.49, hot_dcr=251,
                               top_ppm=2125, bottom_ppm=-2125).items():
            self.assertFalse(screen_lot(**{**good, key: value}), key)

    def test_clock_corners(self):
        for case in [(16, 30, .45), (24.9, 50, .49)]:
            low, high, short, long = clock(*case)
            self.assertTrue(40 <= low < high <= 80 and 19 <= short < long <= 61)
        self.assertLess(clock(25, 50, .49)[0], 40)
        self.assertLess(clock(24.9, 50, .45)[2], 19)

    def test_independent_start_and_fail_closed(self):
        startup = [(0, 0, 0, 0, False), (4000, 4, 0, 0, False),
                   (7500, 4, 3.3, 0, False), (17500, 4, 3.3, 0, True),
                   (19500, 4, 3.3, 0, True), (20700, 5.1, 3.3, 0, True),
                   (24200, 5.1, 3.3, 3.3, True), (24299, 5.1, 3.3, 3.3, True)]
        nominal = (5.1, 3.3, 3.3, True)
        for loss in [(4.99, 3.3, 3.3, True), (5.1, 3, 3.3, True),
                     (5.1, 3.3, 3, True), (5.1, 3.3, 3.3, False), nominal]:
            s = Sequencer()
            for row in startup:
                self.assertFalse(s.sample(*row))
            self.assertTrue(s.sample(24300, *nominal))
            self.assertFalse(s.sample(24301, *loss, fault=loss == nominal))
            self.assertFalse(s.sample(25000, *nominal))
        for index, field, value in [(1, 2, 3.3), (3, 4, False), (3, 0, 17501),
                                    (3, 1, 4.75), (5, 3, 3.3)]:
            s = Sequencer()
            for i, sample in enumerate(startup):
                row = list(sample)
                if i == index:
                    row[field] = value
                self.assertFalse(s.sample(*row))
            self.assertEqual(s.state, "trip")
