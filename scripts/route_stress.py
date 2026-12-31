"""Apply the field/land model to the routed timing suite. Never overwrite the control."""
from scripts.coupling import TARGETS
from scripts.field import usb_cases
from scripts.input_limits import inspection
from scripts.jlcpcb import read, routing, write
from scripts.nonlinear_clock import DEST, parasitics
from scripts.local import LocalBus
from sim.parts import load_table, wire_budget
from sim.routed import sweep


def estimate(traces, geometry):
    base = {name: (prior - wire_budget(name), limit)
            for name, _, prior, limit, _ in load_table(LocalBus.packages)}
    if {row['net'] for row in geometry} != TARGETS or len(geometry) != len(TARGETS):
        raise ValueError('Repeat the 32-net coupling extraction')
    for row in geometry:
        name = row['net']
        pins, limit = base[name]
        mm, vias = traces[name]['track_mm'], traces[name]['vias']
        if abs(float(mm)-float(row['mm'])) > .001:
            raise ValueError(f'Stale geometry on {name}')
        if name.startswith('CLK.'):
            limit = 45  # Retain the tighter receiver screen before the detector tap.
        worst = max(parasitics(row, int(vias), mode)[0] for mode in ('quiet', 'even', 'odd'))
        yield name, pins, worst, pins+worst, limit, limit-worst, limit-pins-worst


def main():
    dest = DEST / 'stress'
    dest.mkdir(parents=True, exist_ok=True)
    traces = routing()
    rows = list(estimate(traces, read(DEST/'coupling.csv')))
    write(dest/'loads.csv', ['net', 'pin_pF', 'layout_pF', 'total_pF', 'limit_pF',
                             'pin_budget_pF', 'margin_pF'], rows)
    selected = list(inspection(rows))
    write(dest/'incoming.csv', ['net', 'control_margin_pF', 'selected_pins_pF', 'layout_pF',
                               'selected_total_pF', 'limit_pF', 'selected_margin_pF'], selected)
    pairs = [(*r, mesh) for mesh in (.005, .0025) for r in usb_cases(mesh)]
    write(dest/'usb.csv', ['width_mm', 'height_mm', 'er', 'ohms', 'ps_per_mm', 'mesh_mm'], pairs)
    failures = [row[0] for row in rows if row[-1] < 0]
    if any(row[-1] < 0 for row in selected):
        failures.append('incoming limits insufficient')
    if not all(81 <= r[3] <= 99 for r in pairs):
        failures.append('USB')
    failures.extend(sweep(traces, dest, load_floor={r[0]: r[3] for r in rows}, skew_ns=1.))
    if failures:
        raise SystemExit('HOLD: ' + ', '.join(failures))


if __name__ == '__main__':
    main()
