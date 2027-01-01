"""Tests for the two-buffer option. No vendor files needed."""
from importlib.util import find_spec
import unittest


@unittest.skipUnless(find_spec('scipy'), 'Clock models require SciPy')
class PairTests(unittest.TestCase):
    def test_isolated_outputs(self):
        from scripts.clock_pairs import GROUPS, CAPS
        from sim.clock import PINS, SINKS, TAPS
        from scripts.schematic import build
        pins = {p: x[1] for p, x in build().ends.items()}
        self.assertCountEqual(CAPS.keys(), [p for group in GROUPS for p, *_ in group])
        self.assertEqual(len(SINKS), 16)
        self.assertEqual(sum(CAPS.values()), 140)
        start = 70
        for i, group in enumerate(GROUPS):
            source = 'U2' if i < 4 else 'U6'
            expected = {f'{source}.{PINS[i%4]}'}
            if i == 0:
                expected.add('R317.1')
            for pin, *_ in group:
                expected.add(f'R{start}.1')
                sink = 'U1.E1' if pin == 'CPU' else pin
                self.assertEqual(pins[sink], pins[f'R{start}.2'])
                start += 1
            self.assertEqual(expected, {p for p, net in pins.items() if net == f'CLK.{i}'})
        for ref in ('U2', 'U6'):
            self.assertEqual([pins[f'{ref}.{p}'] for p in [1, 2, 4, 6]], ['XO', 'AUX', 'GND', 'AUX'])
        for ref, net in TAPS.items():
            self.assertEqual(pins[ref+'.1'], net)
        self.assertEqual(pins['U304.2'], 'CLK_TAP')
        self.assertEqual({p for p, net in pins.items() if net == pins['U144.16']},
                         {'U144.16', 'U144.18'})

    def test_routed_trial(self):
        from scripts.clock_pairs import GROUPS, CAPS, Output, branch
        from scripts.pair_copper import segments, geometry, via_positions
        from scripts.jlcpcb import LAYOUT, read
        rows = list(segments())
        self.assertEqual(len(rows), len(set(rows)))
        for _, x, y, a, b, layer, width in rows:
            self.assertIn(layer, ('via', 'F.Cu', 'B.Cu', 'In2.Cu'))
            self.assertEqual(layer == 'via', (x, y) == (a, b))
            self.assertGreaterEqual(width, .1)
        routes = {r['net'].split('/')[-1]: r for r in read(LAYOUT/'routing.csv')}
        copper = geometry()
        for name, (mm, count) in copper.items():
            self.assertAlmostEqual(mm, float(routes[name]['track_mm']), delta=.001)
            self.assertEqual(count, int(routes[name]['vias']))
        positions = via_positions()
        self.assertEqual(len(positions), 16)
        self.assertEqual(copper['CK11'][1], 1)
        for name, vias in positions.items():
            mm, count = copper[name]
            self.assertGreater(mm, 0)
            self.assertEqual(count, len(vias))
            self.assertTrue(all(0 <= d <= mm for d in vias))
        for i, group in enumerate(GROUPS):
            caps = [CAPS[pin] for pin, *_ in group]
            net = branch(Output(i, None), i, caps, 1, [1]*4, 8, copper)
            self.assertLess(sum(net.caps.values())-net.caps.get('tap', 0), 45)

    def test_correlated_arrivals(self):
        from scripts.pair_timing import BANK, spread
        a, b, c = 'U101.11', 'U102.11', 'U171.11'
        rows = {BANK[a]: [{a: .1, b: .2}, {a: 2., b: 2.4}], BANK[c]: [{c: 1.3}]}
        self.assertAlmostEqual(spread(rows, a, b), .5)
        self.assertAlmostEqual(spread(rows, b, a), 0.)
        self.assertAlmostEqual(spread(rows, a, c), 1.8)

    def test_direct_paths(self):
        from scripts.pair_timing import BANK, direct
        paths = list(direct())
        self.assertEqual(len(paths), 11)
        self.assertIn(('U135.11', 'U144.11', 'CPU_OK', 1.), paths)
        self.assertIn(('U101.11', 'U102.11', 'Q7', 1.), paths)
        for a, b, _, _ in paths:
            self.assertEqual(BANK[a]//4, BANK[b]//4)

    def test_signed_schedule(self):
        from scripts.pair_timing import PinEngine
        from collections import defaultdict
        times = defaultdict(lambda: (0., 0.))
        times['U101'] = (-1.5, -.5)
        e = PinEngine(False, (), times, 62.5)
        for t in (100, 162.5, 225):
            e.clock(t, 30)
            e.run(t+62.499)
        self.assertEqual([t for t, level in e.log['CLK_U101'] if level],
                         [98500, 161000, 223500, 286000])

    def test_period_does_not_rescue_late_clear(self):
        from sim.engine import Engine, TimingError
        for period in (40, 62.5, 80):
            s = Engine(False, {'U130': 1.25})
            s.drive(12, SUP_OK=1)
            for i in range(3):
                s.clock(100+period*i, period/2)
            with self.assertRaisesRegex(TimingError, 'U130 RUN Clear recovery'):
                s.run(100+3*period)

    def test_clamp_independent_of_switch_weights(self):
        import numpy as np
        from scripts.clock_mesh import engine
        curves = np.zeros((8001, 3))
        curves[:, 2] = .01
        y = np.empty((2, 1))
        engine()(1, 0, 1, 2, .001, 0., np.ones(1), np.empty((0, 4)), curves,
                 np.zeros((2, 1, 2)), y, np.zeros(0))
        np.testing.assert_allclose(y[:, 0], [.01, .02])

    def test_ack_boundary_and_late_drain(self):
        from copy import deepcopy
        from scripts.pair_ack import Handshake, SweepBench, retry
        from scripts.pair_timing import CLOCK, configure
        from sim.engine import TimingError
        shifts = {ref: (0., 0.) for ref in [*CLOCK, 'U188']}
        b = configure('min-b', shifts, [], 27.52, SweepBench, Handshake)
        b.start()
        for log in b.s.log.values():
            log[1:-2] = []
        with self.assertRaisesRegex(TimingError, 'U144 IO_ACK Register setup'):
            retry(deepcopy(b), 61, -2.5, None)
        for policy, expect in [('old', False), ('new', True)]:
            won, margin, misses = retry(deepcopy(b), 61, -2.5, policy)
            self.assertEqual(won, expect)
            self.assertGreaterEqual(margin, 7)
            self.assertEqual(misses[0][1:], (1, -2.5, int(expect)))
        late = deepcopy(b)
        late.s.resolution_ns = 58
        with self.assertRaisesRegex(TimingError, 'U144 ACK1 Register setup'):
            retry(late, 61, -2.5, 'new')
        self.assertFalse(retry(b, 80, 0, 'new')[0])

    def test_current_pairing(self):
        from scripts.pair_current import summarize
        import math
        row = dict(rail=3.3, corner='fast', stress=1, sign0=1, rise=0, lead_mA=75,
                   over50_ns=.5, abs_pC=50, square_mA2_ns=2500, tail_mA=0, clamp_mA=0)
        up = dict(row, rise=1)
        for invalid in ([row], [row, row], [row, dict(up, sign0=-1)]):
            with self.assertRaises(ValueError):
                summarize(invalid)
        result = summarize([row, up])
        self.assertEqual(list(result), [75, .5, 1.6, math.sqrt(80), 0, 0])

    def test_lead_reconstruction(self):
        from types import SimpleNamespace
        from scripts.clock_pairs import pulse
        import numpy as np
        # R=2, L=0.5, dt=0.5 gives gain=0.5 and zero memory.
        net = SimpleNamespace(edges=[(0, 1, 2., .5)])
        waves = [np.array([.2, -.08, 0., 0.]), np.zeros(4)]
        np.testing.assert_allclose(pulse(net, waves, .5, .1), [.5, 70, 5800, 40])
        with self.assertRaises(ValueError):
            pulse(net, waves, .5, .09)

    def test_rearm_at_open(self):
        from scripts.pair_ack import rearm
        from scripts.pair_timing import CLOCK
        shifts = {ref: (0., 0.) for ref in [*CLOCK, 'U188']}
        rows = rearm(('aligned', shifts, 'min-b', 27.52, []))
        self.assertEqual(len(rows), 12)
        self.assertEqual([(r[4], r[5]) for r in rows if r[3] == 0],
                         [('old', 1), ('new', 0)])
        self.assertTrue(all(r[-1] > 0 for r in rows))

    def test_local_trial_stays_separate(self):
        from math import dist
        from scripts.clock_local import FRONT, BACK, VIA, TRIAL
        from scripts.pair_copper import segments, geometry
        from scripts.jlcpcb import PCB
        self.assertNotEqual((TRIAL/PCB).resolve(), PCB.resolve())
        self.assertEqual(FRONT[-1], VIA)
        self.assertEqual(BACK[0], VIA)
        via, = [(x, y) for name, x, y, _, _, layer, _ in segments()
                if name == 'CK10' and layer == 'via']
        self.assertEqual(via, VIA)
        length = sum(dist(a, b) for line in (FRONT, BACK) for a, b in zip(line, line[1:]))
        self.assertAlmostEqual(length, 16.945, places=3)
        self.assertAlmostEqual(geometry()['CK10'][0], 17.205, places=3)
