"""Compare selected receiver loads and the original 10 pF control on the tuned copper."""
from itertools import product
from pathlib import Path

import numpy as np

from scripts.clock_trial import DEST, VALUES, check_netlist
from scripts.clock_tree import networks
from scripts.input_limits import CLOCK_LIMITS, accept, inspection, required
from scripts.jlcpcb import read, routing, write
from scripts.route_stress import estimate
from sim.routed import sweep as timing
from scripts.nonlinear_clock import DRIVER, circuit, driver, metrics, passes, solve, tables

RESISTORS = {r: float(v.replace('R', '.')) for r, v in VALUES.items() if r.startswith('R')}
CAPS = {c: float(v.removesuffix('p')) for c, v in VALUES.items() if c.startswith('C')}
PARTS = {'CLK.0': ('R70', 'R71', 'R317'), 'CLK.1': ('R72', 'C70'),
         'CLK.2': ('R73', 'C71'), 'CLK.3': ('R74', 'R75')}
FIELDS = ['driver', 'rise', 'mode', 'rail', 'loads', 'first', 'last', 'skew_ns',
          'edge_ns', 'peak_pin', 'excursion_V', 'crossings', 'recrossing_pins',
          'peak_lead_mA', 'peak_net_clamp_mA']


def tuned(tree):
    name, edges, *rest = tree
    if name == 'CLK.1':
        # Tee 0.37*sqrt(2)+0.23 mm from R72, not at the land.
        edges = (*edges[:2], ('R72.2', .7533, 'tee'), ('tee', 1.3467, 'via'),
                 *edges[3:], ('tee', .5374, 'C70'))
    if name == 'CLK.2':
        # Tee 1.2+0.2*sqrt(2) mm from U135 on the way to TP23.
        edges = (*edges[:3], ('U135.11', 1.4828, 'tee'), ('tee', .4172, 'TP23'),
                 *edges[4:], ('tee', .78, 'C71'))
    if name == 'CLK.3':
        # Retain the branch weight convention of clock_tree. Split off the
        # actual length of the source stub from U2 pin 8 to the first land.
        edges = (('Y', 3.9043, 'R75.1'), ('R75.1', 0, 'R75.2'),
                 ('R75.2', edges[0][1]-3.9043, 'TP24'), *edges[1:])
    return name, edges, *rest


def cases(tree, selected):
    name, edges, loads, *rest = tree
    parts = PARTS[name]
    pins = [pin for pin in loads if selected and pin.endswith('.11')]
    if selected and set(pins) != CLOCK_LIMITS.get(name, {}).keys():
        raise ValueError(f'Review receiver set on {name}')
    for values in product(*(CLOCK_LIMITS[name][pin] for pin in pins)):
        inputs = {**loads, **dict(zip(pins, values))}
        for signs in product((-1, 1), repeat=len(parts)):
            factors = {r: 1+s*(.07 if r == 'R71' else .03) for r, s in zip(parts, signs)}
            shunts = {ref: (CAPS[ref]*factors[ref], .65, .2) for ref in parts if ref in CAPS}
            yield (name, edges, inputs, *rest), factors, shunts


def sweep(path, dt):
    data = tables(path)
    rows = {r['net']: r for r in read(DEST/'coupling.csv')}
    trees = [tuned(t) for t in networks()]
    # Each branch is independent within one shared supply/driver/mode case.
    # Pool extrema across its endpoint combinations to bound inter-branch skew.
    variants, blocks = [], {}
    count = 0
    for label in ('selected', 'budget', 'light'):
        start, first = len(variants), count
        for tree in trees:
            for case, factors, shunts in cases(tree, label == 'selected'):
                if label == 'light':
                    # Deliberately outside the requested lot, below typical.
                    pins = {pin: (6.5 if pin == 'U179.11' else 2.) if pin.endswith('.11')
                            else pf for pin, pf in case[2].items()}
                    case = (*case[:2], pins, *case[3:])
                variants.append((case, factors, shunts))
                count += len(case[2])
        blocks[label] = slice(start, len(variants)), slice(first, count)
    peaks = np.empty((2, len(variants)))
    for corner, rise in product(DRIVER, (True, False)):
        drive = driver(data, corner, rise, dt)
        for mode in ('quiet', 'even', 'odd'):
            circuits = [circuit(tree, rows[tree[0]], mode, corner, drive[1], dt,
                                factors, pin_rlc=True, resistors=RESISTORS, shunts=shunts)
                        for tree, factors, shunts in variants]
            for rail in (3.135, 3.3, 3.465):
                pins, v = solve(circuits, drive, rail, rise, peaks=peaks)
                for label, (subset, block) in blocks.items():
                    yield (corner, rise, mode, rail, label,
                           *metrics(pins[block], v[:, block], rise, rail, dt),
                           *(1000*peaks[:, subset].max(axis=1)))


def loading():
    check_netlist()
    expected = {'CLK.0': 20.2261, 'CLK.1': 21.2404, 'CLK.2': 22.4525, 'CLK.3': 30.0303}
    geometry = read(DEST/'coupling.csv')
    traces = routing()
    for row in geometry:
        net = row['net']
        if net in PARTS:
            mm = float(row['mm'])
            if abs(mm-expected[net]) > .0001:
                raise ValueError(f'Re-extract the trial copper for {net}')
            trace = traces[net]
            trace.update(track_mm=mm, barrel_and_track_ps=6*(mm+1.6*int(trace['vias'])))
    base = list(estimate(traces, geometry))
    selected = {row[0]: row[2] for row in inspection(base)}
    for name, _, pins, *_ in networks():
        selected[name] = sum(CLOCK_LIMITS.get(name, {}).get(pin, (pf, pf))[1]
                             for pin, pf in pins.items())
    results = []
    for name, pins, layout, _, limit, *_ in base:
        extra = sum(CAPS.get(ref, 0)*1.03 for ref in PARTS.get(name, ()))
        high = pins + extra + layout
        total = selected.get(name, pins) + extra + layout
        results.append((name, layout, extra, high, limit-high, total, limit, limit-total))
    write(DEST/'loads.csv', ['net', 'layout_pF', 'shunt_max_pF', 'budget_total_pF',
                            'budget_margin_pF', 'selected_total_pF', 'limit_pF',
                            'selected_margin_pF'], results)
    write(DEST/'requirements.csv', ['net', 'item', 'min_pF', 'max_pF'],
          ((*key, *bounds) for key, bounds in required().items()))
    failures = timing(traces, DEST, load_floor={r[0]: r[5] for r in results}, skew_ns=1.)
    for kind, i in [('budget', 4), ('selected', 7)]:
        failures.extend(f'{kind} {r[0]}' for r in results if r[i] < 0)
    return failures


def within_limits(row):
    return passes(row) and float(row['peak_net_clamp_mA']) < 50


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('ibis', type=Path)
    parser.add_argument('--dt', type=float, choices=(.005, .0025), default=.005)
    parser.add_argument('--samples', type=Path, help='Lot intervals with the requirements.csv header')
    args = parser.parse_args()
    failures = loading()
    if args.samples:
        samples = read(args.samples)
        observed = {(r['net'], r['item']): (float(r['min_pF']), float(r['max_pF']))
                    for r in samples}
        if len(observed) != len(samples) or not accept(observed):
            failures.append('invalid or out-of-range capacitance evidence')
    else:
        failures.append('missing capacitance evidence')
    output = DEST/f'sweep-{args.dt*1000:g}ps.csv'
    write(output, FIELDS, sweep(args.ibis, args.dt))
    rows = read(output)
    for label in ('selected', 'budget', 'light'):
        group = [r for r in rows if r['loads'] == label]
        print(label, sum(map(within_limits, group)), 'of', len(group), 'pass',
              *(max(float(r[k]) for r in group) for k in FIELDS if k in
                ('skew_ns', 'edge_ns', 'excursion_V', 'crossings')))
    if not all(map(within_limits, rows)):
        failures.append('clock cases outside limits')
    if failures:
        raise SystemExit('HOLD: ' + ', '.join(failures))
