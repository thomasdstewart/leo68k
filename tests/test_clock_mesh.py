"""Regression checks independent of redistribution-restricted IBIS data."""
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest


@unittest.skipUnless(find_spec('scipy'), 'Transient solver requires SciPy')
class MeshTests(unittest.TestCase):
    def test_spine(self):
        from scripts.clock_mesh import LEAVES, OUTPUTS
        from scripts.mesh_schematic import build, SINKS
        project = build()
        ends = {pin: entry[1] for pin, entry in project.ends.items()}
        self.assertEqual(len(SINKS), 16)
        self.assertEqual({pin for pin, net in ends.items() if net == 'CLK.0'},
                         {f'R{i}.2' for i in range(70, 82)}
                         | {f'R{i}.1' for i in range(82, 98)} | {'R317.1'})
        self.assertEqual([ends[f'U2.{p}'] for p in (5, 9, 13, 18, 22, 2)], ['AUX']*6)
        self.assertEqual([ends[f'U2.{p}'] for p in (4, 7, 11, 15, 20)], ['GND']*5)
        for i, pin in enumerate(OUTPUTS):
            self.assertEqual({p for p, net in ends.items() if net == f'CY{i}'},
                             {f'U2.{pin}', f'R{70+i}.1'})
        for i, (pin, net) in enumerate(SINKS.items()):
            self.assertEqual(ends[pin], net)
            self.assertEqual(ends[f'R{82+i}.2'], net)
        self.assertEqual([ends[p] for p in ['U6.2', 'U6.4', 'U6.5', 'U2.1', 'R98.1', 'R98.2',
                                             'C75.1', 'C75.2', 'U304.2']],
                         ['XO', 'XO_BUF', 'AUX', 'C_IN', 'XO_BUF', 'C_IN', 'C_IN', 'GND', 'CLK_TAP'])
        self.assertEqual(len(LEAVES), len(set(SINKS.values())))

    def test_unselected(self):
        from scripts.clock_mesh import patterns, LEAVES
        from scripts.mesh_endpoints import endpoints
        from scripts.clock_tree import networks
        caps = {k: v for t in networks() for k, v in t[2].items()}
        self.assertEqual({k: v for k, _, v, _ in LEAVES}, caps)
        self.assertEqual(sum(caps.values()), 140)
        rows = dict(patterns())
        self.assertEqual(len(rows), 97)
        self.assertEqual(rows['all-0'], [0]*16)
        self.assertEqual(rows['all-1'], endpoints(65535))
        for i, (pin, *_) in enumerate(LEAVES):
            self.assertEqual(rows[f'only-{pin}'], endpoints(1 << i))
            self.assertEqual(rows[f'except-{pin}'], endpoints(65535 ^ (1 << i)))

    def test_reject_source(self):
        from scripts.clock_mesh import Model
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/'cdclvc1112.ibs'
            path.write_text('wrong device')
            with self.assertRaisesRegex(ValueError, 'changed model'):
                Model(path)

    def test_solver_against_undamped_lc(self):
        # Inject an impulse into two equal 1 pF capacitors joined by a 1 nH trace.
        import numpy as np
        from scripts.clock_mesh import engine
        dt = .0001
        steps = 2000
        out = np.empty((steps, 2))
        iv = np.ones((8001, 2))
        drive = np.zeros((steps, 2))
        drive[0, 0] = 1/(dt*1000)
        engine()(2, 1, 1, steps, dt, 0, np.ones(2), np.array([[0., 1., 0., 1.]]),
                 iv, drive, out, np.zeros(1))
        np.testing.assert_allclose(out.sum(axis=1), 1., atol=1e-12)
        expected = np.cos(np.sqrt(2000)*(np.arange(steps)+.5)*dt)
        np.testing.assert_allclose(out[:, 0]-out[:, 1], expected, atol=1e-5)

    def test_bank_reach(self):
        from scripts.mesh_layout import fit, LEAVES
        # CPU (15.4) and U129 (9.4) in opposite banks with 4 mm of spine.
        # All other receivers can reach the midpoint. Split 2 mm excess equally.
        points = {pin: (16., 0.) for pin, *_ in LEAVES}
        points.update({'CPU': (0., 0.), 'U129.2': (30.8, 0.)})
        self.assertAlmostEqual(fit(points)[-1], 1.)
        self.assertLess(fit(points, ('U129.2',))[-1], 0.)

    def test_design_limits(self):
        from scripts.clock_mesh import acceptable
        r = dict(skew_ns=.5, edge_ns=4., excursion_V=.49, crossings=1,
                 source_excursion_V=.49, lead_mA=49.9)
        self.assertTrue(acceptable(r))
        for name, val in dict(skew_ns=.51, edge_ns=4.01, excursion_V=.5, crossings=2,
                              source_excursion_V=.5, lead_mA=50).items():
            self.assertFalse(acceptable(r | {name: val}), name)
