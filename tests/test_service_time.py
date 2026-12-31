"""Check the path analysis independently of ARM cross-tool availability."""
import unittest

from scripts.service_time import analyze, check


class ServiceTests(unittest.TestCase):
    def setUp(self):
        self.p = p = 0x20001000
        self.names = {'bus_poll': p, 'bus_tx': p+10}
        self.code = {
            p: (p+2, 'ldr', 'r1, [r0]'),
            p+2: (p+4, 'cbz', f'r1, {p:x}'),
            p+4: (p+8, 'bl', f'{p+12:x}'),
            p+8: (p+10, 'str', 'r1, [r0]'),
            p+10: (p+12, 'b', f'{p:x}'),
            p+12: (p+14, 'mov', 'r1, r0'),
            p+14: (p+16, 'bx', 'lr'),
        }

    def test_bound(self):
        paths = analyze(self.names, self.code)
        self.assertEqual([paths[k][0] for k in ('idle', 'tail', 'request')], [7, 4, 16])
        self.assertEqual(check(paths, 23), 23)
        with self.assertRaises(ValueError):
            check(paths, 22)
        paths['tail'] = (11, ())
        self.assertEqual(check(paths, 27), 27)

    def test_post_indexed_stack_return_and_contention(self):
        p = self.p
        self.code[p+12] = (p+14, 'ldrsb', 'r1, [r0]')
        self.code[p+14] = (p+16, 'ldr', 'pc, [sp], #4')
        normal = analyze(self.names, self.code)
        slow = analyze(self.names, self.code, extra_wait=1)
        self.assertEqual(normal['request'][0], 20)
        self.assertEqual(slow['request'][0], 24)
        self.assertEqual(slow['idle'][0], 8)
        self.code[p+12] = (p+14, 'mul', 'r3, r1, r3')
        # Three cycles for multiply, with no additional memory wait.
        self.assertEqual(analyze(self.names, self.code, extra_wait=2)['request'][0], 26)

    def test_unbounded_or_unknown(self):
        for op, args in [('bx', 'r2'), ('b', '10000000'), ('b', f'{self.p+12:x}'),
                         ('udiv', 'r0, r1, r2'), ('ldr', 'pc, [r0]')]:
            self.code[self.p+12] = (self.p+14, op, args)
            with self.subTest(op=op, args=args), self.assertRaises(ValueError):
                analyze(self.names, self.code)

    def test_wait_per_transfer(self):
        p = self.p
        for op, args, beats in [('ldrd', 'r0, r1, [r2]', 2),
                                ('push', '{r0, r1, lr}', 3)]:
            self.code[p+12] = (p+14, op, args)
            base = analyze(self.names, self.code)['request'][0]
            slower = analyze(self.names, self.code, beat_wait=2)
            self.assertEqual(slower['request'][0], base + 2*(beats+2))

    def test_three_wait_gate(self):
        slow = analyze(self.names, self.code, extra_wait=3)
        self.assertEqual(check(slow, 32), 32)
        with self.assertRaises(ValueError):
            check(analyze(self.names, self.code, extra_wait=4), 32)
