"""14T corner calculations. Retain the unscreened failure cases."""
import unittest

from scripts import electrical as e
from scripts.jlcpcb import REVIEW


class ElectricalTests(unittest.TestCase):
    def test_pdo_and_window(self):
        t = dict(e.thresholds(REVIEW / "netlist.xml"))
        self.assertGreater(t["EF_EN"][0], 15 * 1.05)
        for node in ("EF_EN", "PGTH"):
            self.assertLess(t[node][1], 17.8)
        self.assertGreater(t["EF_OV"][0], 21)
        self.assertLess(t["no clock"][1], 4.75)
        # Unscreened parts can inhibit startup or miss a falling rail.
        self.assertLess(t["VCC"][0], t["IO_EN"][1])
        self.assertGreater(t["VCC"][1], t["clock OK"][0])
        self.assertLess(t["3V3"][0], t["IO release"][1])
        self.assertGreater(t["3V3"][1], t["IO high"][0])
        self.assertLess(t["IO falling"][0], 3.25)
        self.assertGreater(t["IO high"][1], 3.465)

    def test_tolerance_and_bias(self):
        ideal = e.bounds(5.4, 1, (.775, .815), 0, error=0)
        self.assertAlmostEqual(ideal[0], 4.96)
        self.assertAlmostEqual(ideal[1], 5.216)
        wide = e.bounds(5.4, 1, (.775, .815), 5)
        self.assertLess(wide[0], ideal[0])
        self.assertGreater(wide[1], ideal[1])

    def test_retention_and_energy(self):
        self.assertGreater(e.startup(10)[0], .026)
        for cap in (15, 26):
            slope, ready = e.startup(cap)
            self.assertLess(slope, .026)
            self.assertLess(ready, 4.75)
        energy, decay = e.fault(88.047, 21, 1000, .8)
        self.assertAlmostEqual(energy, 19.414, places=3)
        self.assertAlmostEqual(decay, 287.71, places=2)

    def test_isolation_screen(self):
        # Even the highest predicted falling threshold cannot give 20 mV
        # of wiring allowance. A faster comparator alone will not suffice.
        t = dict(e.thresholds(REVIEW / "netlist.xml"))
        def screen(falling, delay):
            return e.screen((5.05, 5.13), (3.315, 3.365), falling, 3.30,
                            3.42, trip_delay_us=delay, effective_uf=100)
        self.assertFalse(screen(t['IO falling'][1], .1))
        self.assertTrue(screen(3.29, .5))
        self.assertFalse(screen(3.29, 1))
