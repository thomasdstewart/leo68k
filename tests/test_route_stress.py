"""Design limits, geometry and independent checks on the optional SI solver."""
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from scripts.coupling import parallel
from scripts.electrical import inlet, protected_source


class StressTests(unittest.TestCase):
    def test_overlap(self):
        a = (0, 0, 4, 0, .1)
        length, gap = parallel(a, (6, .3, 1, .3, .2))
        self.assertEqual(length, 3)
        self.assertAlmostEqual(gap, .15)
        self.assertEqual(parallel(a, (1, -1, 3, 1, .1))[0], 0)
        self.assertEqual(parallel(a, (5, .3, 7, .3, .1))[0], 0)

    def test_protected_input(self):
        spec = dict(j9_min=19, j9_max=21, pin_peak=26, efficiency=.90, peak_extra=.1,
                    trip=(2.42, 2.96), backfeed=False)
        self.assertTrue(protected_source(**spec))
        self.assertGreater(inlet(19, .9, .1, 2.42)[1], .059)
        self.assertLess(inlet(18, .9, .1, 2.42)[1], 0)
        for name, bad in dict(j9_min=18.9, pin_peak=28.35, peak_extra=.11, efficiency=.87,
                              trip=(2.40, 2.96), backfeed=True).items():
            self.assertFalse(protected_source(**(spec | {name: bad})), name)


@unittest.skipUnless(find_spec('scipy'), 'Optional field solver requires SciPy')
class SolverTests(unittest.TestCase):
    def test_incomplete_extraction(self):
        from scripts.route_stress import estimate
        with self.assertRaisesRegex(ValueError, 'coupling extraction'):
            list(estimate({}, []))

    def test_field(self):
        from scripts.field import line
        z, ps, pf = line(.17, .33, True)
        self.assertAlmostEqual(2*z, 90.39, places=1)
        self.assertAlmostEqual(ps, pf*z)
        self.assertLess(z, line(.17, .33, False)[0])
        self.assertLess(line(.17, .33, True, height=.0764)[0], z)

    def test_model_and_crossings(self):
        import numpy as np
        from scripts.nonlinear_clock import metrics, passes, tables
        with TemporaryDirectory() as folder:
            model = Path(folder) / 'model.ibs'
            model.write_bytes(b'wrong revision')
            with self.assertRaises(ValueError):
                tables(model)
        v = np.array([[0.], [2.], [1.], [2.], [3.3]])
        for rise in (True, False):
            result = metrics(['A'], v if rise else 3.3-v, rise, 3.3, .005)
            self.assertEqual(result[-2:], (3, 'A'))
        good = dict(skew_ns=.5, edge_ns=4, excursion_V=.49, crossings=1)
        self.assertTrue(passes(good))
        for key, bad in dict(skew_ns=.501, edge_ns=4.1, excursion_V=.5, crossings=3).items():
            self.assertFalse(passes(good | {key: bad}))
