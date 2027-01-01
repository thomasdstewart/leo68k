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
        self.assertAlmostEqual(t["AUX at load"][0] - 3.135, .0955)
        self.assertAlmostEqual(3.465 - t["AUX at load"][1], .1155)
        # Unscreened parts can inhibit startup or miss a falling rail.
        self.assertLess(t["VCC"][0], t["IO_EN"][1])
        self.assertGreater(t["VCC"][1], t["clock OK"][0])
        self.assertLess(t["3V3"][0], t["IO falling"][1])
        self.assertGreater(t["3V3 PSM"][1], t["IO high"][0])
        self.assertGreater(t["IO falling"][0], 3.29)
        self.assertLess(t["IO high"][1], 3.445)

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
        t = dict(e.thresholds(REVIEW / "netlist.xml"))
        vcc = t["VCC selected"]
        io = t["3V3 selected"]
        good = dict(t=t, vcc=vcc, io=io, delay_us=1, vcc_uf=750, io_uf=110)
        self.assertTrue(e.screen(**good))
        for key, bad in dict(vcc=t["VCC"], io=t["3V3 PSM"], delay_us=1.1,
                             vcc_uf=749, io_uf=109).items():
            self.assertFalse(e.screen(**(good | {key: bad})), key)
        trip = t["IO falling"][0]
        self.assertGreater(e.isolation("3V3", trip, 1, 110), .002)
        self.assertLess(e.isolation("3V3", trip, 1.2, 110), 0)
        self.assertLess(e.isolation("3V3", 3.268, .01, 110), 0)
        self.assertGreater(e.isolation("VCC", t["VCC falling"][0], 1, 750), .07)
        self.assertGreater(e.input_reserve(t["PG falling"][0]), 45)

    def test_direct_rail_budget(self):
        caps = e.direct_caps(REVIEW / "netlist.xml")
        self.assertAlmostEqual(sum(caps.values()), 158)
        self.assertEqual(caps["C327"] + caps["C328"], 44)
        trip = dict(e.thresholds(REVIEW / "netlist.xml"))["IO falling"][0]
        for load, delay in ((1.7, 1.4716), (2.2, 1.1372)):
            self.assertGreater(e.isolation("3V3", trip, delay-.001, 110, load_a=load), 0)
            self.assertLess(e.isolation("3V3", trip, delay+.001, 110, load_a=load), 0)
        efficiency, air = e.thermal_boundary()
        self.assertAlmostEqual(efficiency, .89448, places=5)
        self.assertAlmostEqual(air, 44.46, places=2)

    def test_hot_load(self):
        self.assertTrue(all(j < 115 for _, _, j in e.heat()))
        for corner in (dict(air=45), dict(efficiency=.87), dict(aux_a=.2)):
            self.assertTrue(any(j > 115 for _, _, j in e.heat(**corner)))
        self.assertLess(e.inductor(2, .8)[1], 2.6)
        self.assertGreater(e.inductor(1.25, .8)[1], 2.6)

    def test_clock_corners(self):
        from scripts.clock_integrity import branches, edge, sweep
        tree = dict((net, args) for net, *args in branches())
        self.assertEqual(set(tree), {f"CLK.{i}" for i in range(8)})
        self.assertAlmostEqual(tree["CLK.0"][-1], 19.305, places=3)
        self.assertEqual(sum(args[-1] != 0 for args in tree.values()), 1)
        self.assertTrue(all(args[1] < 45 for args in tree.values()))
        # Lumped control only. See test_clock_pairs for the routed topology.
        undamped, damped = [], []
        for voltage in (3.135, 3.3, 3.465):
            undamped.extend(sweep(0, voltage))
            damped.extend(sweep(4.7, voltage))
        for _, _, skew, width, _, crossings in undamped + damped:
            self.assertLess(skew, .58)
            self.assertLess(width, 4.)
            self.assertEqual(crossings, 1)
        self.assertGreater(max(row[4] for row in undamped), .5)
        # These uniform-resistor controls fail the old half-ns / 0.5 V
        # limits. Neither models the sixteen individual leg resistors.
        for rows in (undamped, damped):
            self.assertGreater(max(row[2] for row in rows), .5)
            self.assertGreater(max(row[4] for row in rows), .5)
        self.assertAlmostEqual(max(row[4] for row in damped), .9911, places=4)
        # The 390 ohm tap speeds up this control relative to the old 220 ohm tap.
        self.assertAlmostEqual(edge("slow", True, *tree["CLK.0"], 10)[1], 2.645, places=3)
        self.assertAlmostEqual(edge("slow", True, *tree["CLK.0"], 20)[1], 3.97046, places=4)
        for args in tree.values():
            for a, b in zip(edge("fast", False, *args), edge("fast", False, *args, step=.0025)):
                self.assertAlmostEqual(a, b, places=4)
