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

    def test_unbounded_or_unknown(self):
        for op, args in [('bx', 'r2'), ('b', '10000000'), ('b', f'{self.p+12:x}'),
                         ('udiv', 'r0, r1, r2'), ('ldr', 'pc, [r0]')]:
            self.code[self.p+12] = (self.p+14, op, args)
            with self.subTest(op=op, args=args), self.assertRaises(ValueError):
                analyze(self.names, self.code)
