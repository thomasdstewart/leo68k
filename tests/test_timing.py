"""Reproduce the timing evidence and exercise failure detection."""
from copy import deepcopy
from pathlib import Path
import unittest

from scripts.local import LocalBus
from sim.engine import Engine, TimingError
from sim.parts import loaded_delay
from sim.report import OUT, suite
from sim.run import Bench


def rewire(ref, pin, net):
    packages = deepcopy(LocalBus.packages)
    pins = next(p for r, _, p in packages if r == ref)
    pins[pin] = net
    return packages


class TimingTests(unittest.TestCase):
    def test_all_corners(self):
        suite()
        for mhz in (16, 25):
            for ext in ("vcd", "csv"):
                name = f"{mhz}MHz.{ext}"
                with self.subTest(name=name):
                    self.assertEqual((OUT / name).read_bytes(),
                                     (Path("sim/results") / name).read_bytes(),
                                     f"Review and update sim/results/{name}")

    def test_direct_clear_misses_recovery(self):
        # Restore the original direct asynchronous release on one counter.
        b = Bench(40, False, reverse=True)
        b.s = Engine(False, {}, rewire("U172", 1, "ASLIVE"))
        b.s.drive(12, SUP_OK=1)
        b.start()
        b.s.drive(b.now+b.high+16, **{"AS#": 0})
        with self.assertRaisesRegex(TimingError, "U172 ASLIVE Clear recovery"):
            b.clocks(2)

    def test_late_counter_clock(self):
        # Exaggerate skew until the startup shift register releases RUN
        # just before the high counter sees its active edge.
        s = Engine(False, {"U130": 5})
        s.drive(12, SUP_OK=1)
        for i in range(3):
            s.clock(100+i*40, 19)
        with self.assertRaisesRegex(TimingError, "U130 RUN Clear recovery"):
            s.run(220)

    def test_excess_data_load(self):
        with self.assertRaisesRegex(TimingError, "D24 Load headroom"):
            Engine(False, {}, rewire("U180", 7, "D24"))

    def test_buffer_budgets(self):
        for load, limit in ((100, 25), (132, 30)):
            self.assertLess(loaded_delay(load, 24), limit)
            self.assertGreater(loaded_delay(load, 8, 9.5), limit)
