"""Ideal edge tests for the remote reset circuit."""
from itertools import product
import unittest

from sim.management import ResetRequest


class ResetRequestTests(unittest.TestCase):
    def test_inhibited(self):
        for inhibit in ("power_good", "run", "ready", "por"):
            gate = ResetRequest()
            for i in range(40):
                self.assertFalse(gate.sample(i * 75, i % 2, **{inhibit: False}), inhibit)
            # Even a high input at clear release must not assert MR#.
            self.assertFalse(gate.sample(3000, True))
            self.assertFalse(gate.sample(4000, True))

    def test_stalled_or_truncated(self):
        for count, held in product(range(5), (None, False, True)):
            gate = ResetRequest()
            for i in range(count):
                self.assertFalse(gate.sample(i * 75, not i % 2))
            # A transition high after two complete pulses IS a valid key.
            if count == 4 and held:
                continue
            for us in (count * 75, 1000, 100000):
                self.assertFalse(gate.sample(us, held))

    def test_arm_expires_and_clears(self):
        for inhibit in ("ready", "por", "power_good", None):
            gate = ResetRequest()
            for i in range(4):
                self.assertFalse(gate.sample(i * 75, not i % 2))
            if inhibit:
                self.assertFalse(gate.sample(250, None, **{inhibit: False}))
            self.assertFalse(gate.sample(300 if inhibit else 701, True))

    def test_feedback_does_not_shorten_or_extend_pulse(self):
        for window, pulse, stuck in product((500, 1000), (500, 1000), (None, False, True)):
            gate = ResetRequest(window, pulse)
            for i in range(5):
                self.assertEqual(gate.sample(i * 75, not i % 2), i == 4)
            self.assertTrue(gate.sample(301, stuck, run=False, ready=False))
            self.assertTrue(gate.sample(300 + pulse - 1, stuck, run=False, ready=False))
            self.assertFalse(gate.sample(300 + pulse, stuck, run=False, ready=False))
            self.assertFalse(gate.sample(12000, stuck))

    def test_non_retriggerable(self):
        gate = ResetRequest(window_us=1000, pulse_us=500)
        for i in range(40):
            # U187 drops PGOOD on the first successful pulse.
            self.assertEqual(gate.sample(i * 75, not i % 2, power_good=i <= 4), 300 <= i * 75 < 800)
        self.assertFalse(gate.sample(3000, None, ready=False))
        for i in range(5):
            self.assertEqual(gate.sample(15000 + i * 75, not i % 2), i == 4)

    def test_jumper_disconnects_even_a_committed_pulse(self):
        gate = ResetRequest()
        for i in range(5):
            self.assertFalse(gate.sample(i * 75, not i % 2, service=False))
        self.assertEqual(gate.pulse_end, 1000)
        self.assertFalse(gate.sample(1001, None))

    def test_rp_reset_during_key(self):
        for count in range(5):
            gate = ResetRequest()
            for i in range(count):
                self.assertFalse(gate.sample(i * 75, not i % 2))
            self.assertFalse(gate.sample(count * 75, None, run=False, ready=False))
            self.assertFalse(gate.sample(9000, None, ready=False))
            self.assertFalse(gate.sample(10000, True))

    def test_timing_screen(self):
        # Screen effective timing capacitance including bias, ageing and temperature.
        self.assertGreater(595 * .99 * .85, 500)
        self.assertLess(805 * 1.01 * 1.15, 1000)
        self.assertLess(4 * 75, 500)
