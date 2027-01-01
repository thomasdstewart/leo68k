"""Guard the engineering variant and keep its assumptions out of the control."""
from importlib.util import find_spec
import unittest

from scripts.clock_trial import Trial, VALUES
from scripts.coupling import key
from scripts.input_limits import accept, inspection, required
from scripts.schematic import LegacyBoard as Board


class TrialTests(unittest.TestCase):
    def test_clock_connections(self):
        trial, control = Trial(), Board()
        trial.cpu()
        control.cpu()
        self.assertEqual(control.ends['U2.8'][1], 'CLK.3')
        self.assertEqual(key('/CPU/CLK.3S'), 'CLK.3')
        self.assertEqual(key('/DRAM/CLK.3S'), 'CLK.3S')
        self.assertEqual(set(trial.ends)-set(control.ends),
                         {f'{r}.{i}' for r in ('C70', 'C71', 'R75') for i in (1, 2)})
        self.assertEqual({p for p in control.ends if trial.ends[p] != control.ends[p]}, {'U2.8'})
        for ref, nets in [('R75', ['CLK.3S', 'CLK.3']), ('C70', ['CLK.1', 'GND']),
                          ('C71', ['CLK.2', 'GND'])]:
            self.assertEqual([trial.ends[f'{ref}.{i}'][1] for i in (1, 2)], nets)
        self.assertEqual(trial.ends['U2.8'][1], 'CLK.3S')

    def test_incoming(self):
        samples = {k: (lo or .1, hi) for k, (lo, hi) in required().items()}
        self.assertTrue(accept(samples))
        for k, (lo, hi) in samples.items():
            self.assertFalse(accept({ref: v for ref, v in samples.items() if ref != k}))
            for bad in [(lo, hi+.01), (hi, lo), (float('nan'), hi), (0, hi)]:
                self.assertFalse(accept(samples | {k: bad}))
        self.assertFalse(accept(samples | {('CLK.1', 'U101.11'): (2.4, 3.)}))

    def test_load_reductions(self):
        expected = {'CIIN#': 2.5, 'CLK.3': 2.5, 'MA0': 2., 'WE#': 2.,
                    'D24': 2.25, 'D25': 2.25, 'D26': 2.25}
        rows = [(name, 40., 11., 51., 50., 39., -1.) for name in expected]
        self.assertEqual({r[0]: 40-r[2] for r in inspection(rows)}, expected)

    @unittest.skipUnless(find_spec('scipy'), 'Optional transient solver requires SciPy')
    def test_endpoint_coverage(self):
        from scripts.clock_sweep import cases, tuned
        from scripts.clock_tree import networks
        trees = [tuned(t) for t in networks()]
        self.assertEqual([len(list(cases(t, True))) for t in trees], [8, 16, 64, 32])
        self.assertEqual([len(list(cases(t, False))) for t in trees], [8, 4, 4, 4])
        for tree in trees:
            seen = {'Y'}
            for parent, length, end in tree[1]:
                self.assertIn(parent, seen)
                self.assertNotIn(end, seen)
                self.assertGreaterEqual(length, 0)
                seen.add(end)
            self.assertTrue(set(tree[2]) <= seen)
        self.assertEqual({k: VALUES[k] for k in ('C70', 'C71')}, {'C70': '10p', 'C71': '27p'})
        self.assertEqual({round(shunts['C71'][0], 2) for _, _, shunts in cases(trees[2], True)},
                         {26.19, 27.81})

    @unittest.skipUnless(find_spec('scipy'), 'Optional transient solver requires SciPy')
    def test_tuned_network(self):
        import numpy as np
        from scripts.clock_sweep import RESISTORS, cases, tuned
        from scripts.clock_tree import networks
        from scripts.nonlinear_clock import circuit, land_area
        tree = tuned(list(networks())[2])
        row = dict(mm=22.4525, min_width=.1, max_width=.1, parallel_mm=1.9336, land_mm2=4.502)
        case, factors, shunts = next(cases(tree, True))
        def matrix(data, caps):
            return circuit(case, data, 'even', 'typ', 2.8, .005, factors,
                           pin_rlc=True, resistors=RESISTORS, shunts=caps)[0]
        self.assertTrue(np.isfinite(matrix(row, shunts)).all())
        self.assertFalse(np.allclose(matrix(row, shunts), matrix(row, {})))
        with self.assertRaisesRegex(ValueError, 'land area'):
            matrix(row | {'land_mm2': row['land_mm2']-land_area('C71')}, shunts)
