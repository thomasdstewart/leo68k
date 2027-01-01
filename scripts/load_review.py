"""Revision E external loads by active driver. Keep the all-pin stress control."""
from pathlib import Path
from xml.etree import ElementTree

from scripts.coupling import extract
from scripts.jlcpcb import PCB, REVIEW, read, routing, write
from scripts.local import LocalBus
from scripts.nonlinear_clock import parasitics
from sim.parts import loads, loaded_delay
from sim.routed import sweep

DATA = ('D24', 'D25', 'D26')
DRIVERS = dict.fromkeys(DATA, ('CPU', 'U124', 'U182', 'U189'))
DRIVERS.update({'CIIN#': ('U149',), 'MA0': ('U117',), 'WE#': ('U118',), 'HALT#': ('U144',)})


def external(net, driver, pins, layout):
    """CL excludes the driving I/O terminal, never its land or disabled peers."""
    if driver not in DRIVERS[net]:
        raise ValueError('Unexpected driver')
    own = [cap for pin, cap in pins if net in DATA and pin.split('.')[0] == driver]
    if len(own) != int(net in DATA):
        raise ValueError(f'Check {net} driver allocation')
    return layout + sum(cap for _, cap in pins) - sum(own)


def review(geometry, traces, netlist):
    pins = loads(LocalBus.packages)
    nets = {n.get('name').split('/')[-1]: n for n in ElementTree.parse(netlist).findall('nets/net')}
    for row in geometry:
        net = row['net']
        trace = traces[net]
        if abs(float(row['mm']) - float(trace['track_mm'])) > .002:
            raise ValueError('Stale route '+net)
        layout = max(parasitics(row, int(trace['vias']), mode)[0] for mode in ('quiet', 'even', 'odd'))
        active = {node.get('ref') for node in nets[net].findall('node')
                  if node.get('ref').startswith(('J', 'U'))}
        expected = set(DRIVERS[net]) | {p.split('.')[0] for p, _ in pins[net]}
        if active != {dict(CPU='U1', SIMM='J2').get(p, p) for p in expected}:
            raise ValueError('Review receivers on '+net)
        for driver in DRIVERS[net]:
            pf = external(net, driver, pins[net], layout)
            test = 130 if driver == 'CPU' else 50
            budget = {'WE#': 30, 'MA0': 25}.get(net)
            delay = loaded_delay(pf, 24) if budget else None
            yield (net, driver, round(layout, 4), round(pf, 4), test, round(test-pf, 4),
                   round(delay, 4) if budget else '', budget or '')


def check_extra(rows, extra=2):
    """Gate direct CL and ACT delay separately. CIIN# is checked by sweep."""
    for net, driver, _, pf, test, _, _, budget in rows:
        if budget:
            if loaded_delay(pf + extra, 24) > budget:
                raise ValueError(f'{net} delay exceeds {budget} ns')
        elif net != 'CIIN#' and pf + extra > test:
            raise ValueError(f'{net} exceeds {driver} external load')


def main():
    import pcbnew
    board = pcbnew.LoadBoard(str(PCB))
    dest = Path('build/verification/stress')
    dest.mkdir(parents=True, exist_ok=True)
    columns = ('net', 'mm', 'min_width', 'max_width', 'land_mm2', 'parallel_mm', 'neighbour', 'longest_total_mm')
    path = dest/'review-geometry.csv'
    write(path, columns, extract(board, set(DRIVERS)))
    traces = routing()
    rows = list(review(read(path), traces, REVIEW/'netlist.xml'))
    write(dest/'external.csv', ['net', 'driver', 'layout_pF', 'external_pF', 'test_pF',
                                'test_spare_pF', 'ACT_estimate_ns', 'budget_ns'], rows)
    for row in rows:
        print(*row)
    check_extra(rows)
    # Reserve another 2 pF beyond pads and coupling. Retain the higher
    # all-pin floor for data, which the gate simulation does not time.
    floor = {r['net']: float(r['total_pF']) for r in read(dest/'loads.csv')}
    for net, _, _, pf, *_ in rows:
        floor[net] = max(floor.get(net, 0), pf)
    for net in DRIVERS:
        floor[net] += 2
    trial = dest/'extra'
    trial.mkdir(exist_ok=True)
    failed = sweep(traces, trial, load_floor=floor, skew_ns=1.)
    print('Failures with 2 pF extra:', failed)
    if any(case.startswith('16 ') for case in failed):
        raise SystemExit('HOLD: 16 MHz timing failed')


if __name__ == '__main__':
    main()
