"""Stress the reference-plane assumption on routed clock legs, without changing copper."""
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from math import hypot
from pathlib import Path

from scripts.jlcpcb import LAYOUT, OUT as REVIEW, read
from scripts.pair_copper import geometry, OUT

# Alternative cross-section in pF/mm and nH/mm. See docs/clock-pairs.md.
DISTANT = (.038, .82)


TP_MM = hypot(1.5, 1.5)


def intervals(spans, start, name):
    """Walk successive spans from the series resistor. Keep real gap positions."""
    far = []
    offset = 0.
    remaining = []
    for row in spans:
        p, q = [(float(row[f'x{i}_mm']), float(row[f'y{i}_mm'])) for i in (1, 2)]
        remaining.append((p, q, row))
    root = start
    while remaining:
        distance, i, end = min((hypot(x-start[0], y-start[1]), i, b)
                               for i, (p, q, _) in enumerate(remaining)
                               for (x, y), b in ((p, q), (q, p)))
        # The TP24 fork meets the side of a CK09 track 0.30 mm from
        # the end. As in the routed control, charge the entire stub.
        limit = .15 if start == root else .301 if name == 'CK09' else .001
        if distance > limit:
            raise ValueError(f'Check {name} span join at {start}: {distance} mm')
        _, _, row = remaining.pop(i)
        length = float(row['track_mm'])
        if row['projection'] == 'gap' or row['layer'] == 'In2.Cu':
            far.append((offset, offset+length))
        start = end
        offset += length
    return offset, far


def exposure():
    pads = {r['net']: (float(r['x']), float(r['y'])) for r in read(LAYOUT/'clock-pads.csv')}
    grouped = defaultdict(list)
    for row in read(REVIEW/'all-plane-spans.csv'):
        grouped[row['net'].split('/')[-1]].append(row)
    result = {}
    for name, (mm, _) in geometry().items():
        if name.startswith('CK'):
            rows = grouped[name]
            if name == 'CK00':
                # The TP21 branch leaves from R70's load pad.
                stub = [r for r in rows if float(r['x1_mm']) >= 157]
                rows = [r for r in rows if r not in stub]
                stub_len, result['TP21'] = intervals(stub, pads[name], name)
                if abs(stub_len - TP_MM) > .001:
                    raise ValueError('Check TP21 stub')
            length, far = intervals(rows, pads[name], name)
            if name == 'CK00':
                length += stub_len
        elif name.startswith('CLK.'):
            # Common source escapes are lumped. Include the detector stub.
            length = sum(float(r['track_mm']) for r in grouped[name])
            gap = sum(float(r['track_mm']) for r in grouped[name]
                      if r['projection'] == 'gap' or r['layer'] == 'In2.Cu')
            far = [(0., gap)]
        else:
            continue
        if abs(mm-length) > .002:
            raise ValueError(f'Repeat layout and JLC exports on {name}')
        result[name] = far
    return result


def section(unit, far, mm, j, count):
    """Length-weighted partial section, leaving resistor and via models intact."""
    lo, hi = mm*j/count, mm*(j+1)/count
    f = sum(max(0., min(b, hi)-max(a, lo)) for a, b in far)/(hi-lo)
    if f > 1.00001:
        raise ValueError('Overlapping gap spans')
    return tuple((1-f)*local + f*other for local, other in zip(unit, DISTANT))


def launch(net, i, name, ohms, unit, far):
    """Place the 0201 series resistor and second land before the line."""
    point = ('pad', i)
    net.wire('start', point, 0., ohms, unit)
    net.add(point, .07)
    if name == 'CPU':
        net.add('TP21', .365)
        net.wire(point, 'TP21', TP_MM, 0., section(unit, far['TP21'], TP_MM, 0, 1), 1)
    return point


def refine(ibs, dest, far, ohms):
    """Replay the worst fine-grid reversal per output with smaller steps."""
    from scripts.clock_pairs import GROUPS, Output, branch, measure, tables
    from scripts.jlcpcb import write
    copper = geometry()
    data = tables(ibs)
    rows = []
    for i, group in enumerate(GROUPS):
        samples = read(dest/f'1.25ps-{i}.csv')
        worst = max(samples, key=lambda r: float(r['reversal_V']))
        if float(worst['reversal_V']) <= .001:
            continue
        caps = [float(worst[p+'_pF']) for p, *_ in group]
        signs = [int(worst[f'sign{j}']) for j in range(len(group)+(i == 0))]
        model = Output(i, data)
        for n in (8, 16, 32, 64):
            net = branch(model, i, caps, int(worst['stress']), signs, n, copper,
                         far=far, ohms_by_pin=ohms)
            rev = measure(net, i, worst['corner'], int(worst['rise']),
                          float(worst['rail']), .010/n)[5]
            if n == 8 and abs(rev-float(worst['reversal_V'])) > 1.e-6:
                raise ValueError('Stale transient results')
            rows.append((i, n, 10/n, rev))
    write(dest/'refine.csv', ['output', 'sections', 'step_ps', 'reversal_V'], rows)


def charge(dt, dest):
    """No cancellation credit. Sum absolute output lead charge in one 14 ns window."""
    return [sum(max(float(r['abs_pC']) for r in read(dest/f'{dt:g}ps-{i}.csv'))
                for i in range(first, first+4)) for first in (0, 4)]


def diagnose(dt, dest):
    from scripts.pair_current import report as current
    from scripts.pair_timing import read_cases, report
    from scripts.jlcpcb import write

    failures = []
    cases = read_cases(dt, dest, failures=failures)
    fields = sorted({k for row in failures for k in row})
    write(dest/f'{dt:g}ps-failures.csv', fields or ['reversal_V'],
          [[r.get(k, '') for k in fields] for r in failures])
    if failures:
        print('FAILED', len(failures), 'peak reversal V',
              max(float(r['reversal_V']) for r in failures),
              '1.5 V timing is diagnostic only')
    print('U2, U6 external pC', charge(dt, dest))
    current(dt, dest)
    report(cases, dt, dest)
    return len(failures)


def main():
    import argparse
    from scripts.clock_pairs import ROUTED_OHMS, sweep
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('ibs', type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--near', action='store_true')
    mode.add_argument('--retune', action='store_true', help='Nearby plane with four trial resistor changes')
    parser.add_argument('--one-pf', action='store_true')
    parser.add_argument('--report-only', action='store_true')
    args = parser.parse_args()
    floor = float(args.one_pf)
    name = 'near' if args.near else 'reference'
    ohms = None
    if args.retune:
        name = 'retune'
        # Separate experiment. Never replace the fitted values in sim.clock.
        ohms = ROUTED_OHMS | {'U172.2': 27, 'U179.11': 51, 'U102.11': 33, 'U134.11': 39}
    dest = OUT/(name if not floor else name+'-1pF')
    dest.mkdir(parents=True, exist_ok=True)
    far = exposure()
    if args.near or args.retune:
        far = {k: [] for k in far}
    for key, spans in far.items():
        print(key, round(sum(b-a for a, b in spans), 4), 'mm distant')
    if not args.report_only:
        with ProcessPoolExecutor(max_workers=4) as pool:
            jobs = [(args.ibs, i, dt, n, True) for dt, n in ((.0025, 4), (.00125, 8)) for i in range(8)]
            run = partial(sweep, dest=dest, far=far, floor=floor, ohms_by_pin=ohms)
            list(pool.map(run, jobs))
    refine(args.ibs, dest, far, ohms)
    if sum(diagnose(dt, dest) for dt in (2.5, 1.25)):
        raise SystemExit('Clock waveform screen failed')


if __name__ == '__main__':
    main()
