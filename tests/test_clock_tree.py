"""Receiver-specific 14T screen. SciPy is part of the local candidate toolchain."""
from importlib.util import find_spec
import unittest
from unittest.mock import patch

from scripts.clock_tree import networks, sweep, watchdog


class ReceiverClock(unittest.TestCase):
    def test_damper_moves_without_changing_total_length(self):
        from scripts.jlcpcb import LAYOUT, read
        traces = read(LAYOUT / "routing.csv")
        for row in traces:
            delta = {"CLK.0": .1, "/CPU/CLK.0C": -.1}.get(row["net"], 0)
            row["track_mm"] = str(float(row["track_mm"]) + delta)
        with patch("scripts.clock_tree.read", return_value=traces):
            with self.assertRaisesRegex(ValueError, "section lengths"):
                list(networks())

    def test_networks(self):
        receivers = set()
        for name, edges, inputs, flight, wire, tap in networks():
            seen = {"Y"}
            for parent, length, end in edges:
                self.assertIn(parent, seen)
                if length == 0:
                    self.assertEqual(parent[:-1] + "2", end)
                else:
                    self.assertGreater(length, 0)
                self.assertNotIn(end, seen)
                seen.add(end)
            self.assertEqual(bool(tap), "R317" in seen)
            self.assertLess(wire, 5, name)
            self.assertGreater(flight, 0)
            self.assertTrue(receivers.isdisjoint(inputs))
            receivers.update(inputs)
        self.assertEqual(len(receivers), 16)
        self.assertIn("CPU", receivers)

    @unittest.skipUnless(find_spec("scipy"), "requires the local DC solver dependencies")
    def test_fitted_clock_and_resolution(self):
        actual = list(sweep())
        self.assertEqual(len(actual), 18)
        for row, refined in zip(actual, sweep(step=.0025), strict=True):
            self.assertEqual(row[:4], refined[:4])
            for index in (6, 7):
                self.assertAlmostEqual(row[index], refined[index], delta=.006)
            self.assertAlmostEqual(row[9], refined[9], delta=.002)
            self.assertEqual(row[10:], refined[10:])
        self.assertTrue(all(row[6] <= .5 and row[7] <= 4 and row[9] < .5
                            and row[10] == 1 for row in actual))
        control = list(sweep(shorted=True))
        self.assertGreater(max(row[6] for row in control), .5)
        self.assertGreater(max(row[10] for row in control), 1)

    @unittest.skipUnless(find_spec("scipy"), "requires the local DC solver dependencies")
    def test_component_corners(self):
        for scale in (.95, 1, 1.05):
            for row in sweep(scale=scale, corners=True):
                self.assertLessEqual(row[6], .5, row)
                self.assertLessEqual(row[7], 4, row)
                self.assertLess(row[9], .5, row)
                self.assertEqual(row[10], 1, row)

    def test_watchdog_limits(self):
        self.assertGreater(min(watchdog(27.52)[1:]), 3)
        self.assertLess(min(watchdog(19)[1:]), 3)
