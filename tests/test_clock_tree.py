"""Receiver-specific 14T screen. SciPy is part of the local candidate toolchain."""
from importlib.util import find_spec
import unittest

from scripts.clock_tree import damping, networks, sweep


class ReceiverClock(unittest.TestCase):
    def test_networks(self):
        receivers = set()
        for name, edges, inputs, flight, wire, tap in networks():
            seen = {"Y"}
            for parent, length, end in edges:
                self.assertIn(parent, seen)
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
    def test_clock_warning_and_resolution(self):
        actual = list(sweep())
        self.assertEqual(len(actual), 18)
        for row, refined in zip(actual, sweep(step=.0025), strict=True):
            self.assertEqual(row[:4], refined[:4])
            for index in (6, 7):
                self.assertAlmostEqual(row[index], refined[index], delta=.006)
            self.assertAlmostEqual(row[9], refined[9], delta=.002)
            self.assertEqual(row[10:], refined[10:])
        self.assertGreater(max(row[6] for row in actual), .5)
        self.assertGreater(max(row[10] for row in actual), 1)
        self.assertGreater(max(row[7] for row in sweep(4.7)), 4)

    @unittest.skipUnless(find_spec("scipy"), "requires the local DC solver dependencies")
    def test_cpu_damping(self):
        corners = list(damping())
        self.assertEqual([r for r, _, _ in corners], [i / 2 for i in range(21)])
        self.assertTrue(any(width <= 4 for _, width, _ in corners))
        self.assertTrue(any(count == 1 for _, _, count in corners))
        self.assertFalse(any(width <= 4 and count == 1 for _, width, count in corners))
