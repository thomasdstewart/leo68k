"""Regression checks for driver-specific CL and isolated ACK paths."""
from io import StringIO
from unittest import TestCase, skipUnless
from importlib.util import find_spec


@skipUnless(find_spec('scipy'), 'Routed checks require SciPy')
class ReviewTests(TestCase):
    def test_external_load(self):
        from scripts.load_review import external
        from scripts.local import LocalBus
        from sim.parts import loads
        pins = loads(LocalBus.packages)
        for net in ('D24', 'D25', 'D26'):
            for driver, cap in [('CPU', 20), ('U124', 5), ('U182', 5), ('U189', 6)]:
                self.assertEqual(external(net, driver, pins[net], 6),
                                 6 + sum(c for _, c in pins[net]) - cap)
            with self.assertRaises(ValueError):
                external(net, 'U124', pins[net] + [('U124.99', 5)], 6)
        # U144 drives HALT# back into a different pin on the same package.
        self.assertEqual(external('HALT#', 'U144', pins['HALT#'], 6), 41)

    def test_load_and_delay_limits(self):
        from scripts.load_review import check_extra
        def row(net, pf, budget=None):
            return (net, 'test', 0, pf, 50, 50-pf, None, budget)
        check_extra([row('HALT#', 48), row('WE#', 133, 30)])
        with self.assertRaisesRegex(ValueError, 'external load'):
            check_extra([row('HALT#', 48.01)])
        with self.assertRaisesRegex(ValueError, 'delay'):
            check_extra([row('WE#', 160, 30)])

    def test_return_bends_stay_on_one_layer_and_net(self):
        from scripts.pair_copper import joined_gaps
        def span(net, layer, a, b):
            return dict(net=net, layer=layer, projection='gap', track_mm=1,
                        x1_mm=a[0], y1_mm=a[1], x2_mm=b[0], y2_mm=b[1])
        rows = [span('CK10', 'B.Cu', (0,0), (1,0)), span('CK10', 'B.Cu', (1,1), (1,0)),
                span('CK10', 'F.Cu', (1,1), (1,2)), span('CK09', 'B.Cu', (1,1), (1,2))]
        self.assertEqual(sorted(r[2] for r in joined_gaps(rows)), [1, 1, 2])

    def test_crossing_isolation(self):
        from scripts.pair_ack import check_crossings
        from sim.engine import TimingError
        xml = """<export><nets><net name="/Control/ACK1">
            <node ref="U144" pin="16"/><node ref="U144" pin="18"/>{}
            </net><net name="/IO/ARMED">
            <node ref="U193" pin="9"/><node ref="U196" pin="5"/></net></nets></export>"""
        routes = {n: dict(barrel_and_track_ps=500) for n in ['ACK1', 'ARMED']}
        check_crossings(StringIO(xml.format('')), routes)
        with self.assertRaisesRegex(TimingError, 'fanout'):
            check_crossings(StringIO(xml.format('<node ref="U174" pin="5"/>')), routes)
        routes['ARMED']['barrel_and_track_ps'] = 501
        with self.assertRaisesRegex(TimingError, 'wire budget'):
            check_crossings(StringIO(xml.format('')), routes)

    def test_return_intervals_and_partial_sections(self):
        from scripts.clock_return import intervals, section, DISTANT
        def span(a, b, layer='B.Cu', projection='gap'):
            return dict(x1_mm=a, x2_mm=b, y1_mm=0, y2_mm=0, layer=layer,
                        track_mm=abs(a-b), projection=projection)
        rows = [span(5, 4, 'In2.Cu', 'plane'), span(3, 1),
                span(4, 3, projection='plane'), span(0, 1, projection='plane')]
        length, far = intervals(rows, (0, 0), 'CK10')
        self.assertEqual((length, far), (5, [(1, 3), (4, 5)]))
        unit = (.15, .25)
        for j in (0, 1):
            result = section(unit, far, length, j, 2)
            for x, local, other in zip(result, unit, DISTANT):
                self.assertAlmostEqual(x, .4*local + .6*other)
        with self.assertRaisesRegex(ValueError, 'span join'):
            intervals(rows[:-1], (0, 0), 'CK10')
        with self.assertRaisesRegex(ValueError, 'Overlapping'):
            section(unit, [(0, 2), (1, 2)], 2, 0, 1)

    def test_single_crossing_is_insufficient(self):
        from scripts.pair_timing import waveform_ok
        row = dict(crossings=1, edge_ns=4, excursion_V=.49, output_excursion_V=.49,
                   reversal_V=.001, clamp_mA=49)
        self.assertTrue(waveform_ok(row))
        for field, bad in dict(crossings=2, edge_ns=4.01, excursion_V=.5, output_excursion_V=.5,
                               reversal_V=.00101, clamp_mA=50).items():
            self.assertFalse(waveform_ok(row | {field: bad}), field)

    def test_clear_boundary(self):
        from scripts.clock_release import compare
        from scripts.pair_timing import CLOCK
        offsets = {ref: (0., 0.) for ref in [*CLOCK, 'U188']}
        compare('min-a', offsets, [], 19.)

    def test_ack_settling_boundary(self):
        from copy import deepcopy
        from scripts.pair_ack import Handshake, SweepBench, retry
        from scripts.pair_timing import CLOCK, configure
        from sim.engine import TimingError
        offsets = {ref: (0., 0.) for ref in [*CLOCK, 'U188']}
        seed = configure('max-a', offsets, [], 19., SweepBench, Handshake)
        seed.start()
        for delay in (50, 56, 57, 57.001, 58):
            b = deepcopy(seed)
            b.s.resolution_ns = delay
            if delay <= 57:
                won, margin, captures = retry(b, 61, -.1, 'new')
                self.assertTrue(won and captures)
                self.assertAlmostEqual(margin, 57-delay)
            else:
                with self.assertRaisesRegex(TimingError, 'U144 ACK1'):
                    retry(b, 61, -.1, 'new')
