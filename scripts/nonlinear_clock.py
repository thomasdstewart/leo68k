"""Receiver sensitivity using TI SCAC024 1.3. Supply the unmodified CDCV304 IBIS file."""
from hashlib import sha256
from pathlib import Path
import re

import numpy as np
from scipy.interpolate import PchipInterpolator
from scipy.linalg import expm

from scripts.clock_integrity import DRIVER
from scripts.clock_routes import DAMPERS, PACKAGE_NH, TAP_OHMS
from scripts.clock_tree import TREES, networks, variants
from scripts.field import line
from scripts.jlcpcb import read, write

DEST = Path('build/verification')
DIGEST = '514cdd1459993b2e5c5f3c7c43a0500d88a153c0435726dff9e09cee945eea63'


def tables(path):
    raw = path.read_bytes().replace(b'\r\n', b'\n')
    if sha256(raw).hexdigest() != DIGEST:
        raise ValueError('Check TI CDCV304 IBIS model and package revision')
    model = raw.decode('latin1').split('[Model]            CDCV304_OUT_3p3')[1].split('[Model]')[0]
    return parse_tables(model)


def parse_tables(model):
    result = {}
    for key, block in re.findall(r'^\[([^]]+)\]([^\[]+)', model, re.M):
        data = [list(map(float, row.split())) for row in block.splitlines()
                if re.match(r'^\s*-?\d', row) and len(row.split()) == 4]
        if data:
            label = key
            if 'Waveform' in key:
                label += ' low' if re.search(r'V_fixture\s*=\s*0(?:V|\s)', block) else ' high'
            result[label] = np.array(data).T
    return result


def driver(data, corner, rise, dt, *, die_pf=(2.8, 1.8, 3.8), fixture=50):
    """Infer two switching weights from the pair of resistive V/T fixtures."""
    idx = list(DRIVER).index(corner)
    supply = (3.3, 3., 3.6)[idx]
    cdie = die_pf[idx]

    def current(name, v):
        table = data[name]
        return -np.interp(v, table[0], table[idx+1])

    def iv(v, rail):
        return (current('Pullup', rail-v), current('Pulldown', v),
                current('GND Clamp', v)+current('POWER Clamp', rail-v))

    time = np.arange(0, 14, dt) + dt/2
    equations = []
    for suffix, load in [(' low', 0.), (' high', supply)]:
        table = data[('Rising' if rise else 'Falling')+' Waveform'+suffix]
        t = table[0]*1e9
        curve = PchipInterpolator(t, table[idx+1])
        x = np.minimum(time, t[-1])
        v = curve(x)
        up, down, clamp = iv(v, supply)
        equations.append((up, down, (v-load)/fixture + cdie*curve(x, 1)/1000 - clamp))
    a, b, c = equations[0]
    d, e, f = equations[1]
    weights = np.array([(c*e-b*f)/(a*e-b*d), (a*f-c*d)/(a*e-b*d)]).T
    if not np.isfinite(weights).all():
        raise ValueError('Singular IBIS fixtures')
    weights[time >= t[-1]] = (rise, not rise)
    return iv, cdie, weights


def parasitics(row, vias, mode):
    """C in pF, L in nH. Bound aggregate parallel exposure with modal lines."""
    length = float(row['mm'])
    coupled = min(length, float(row['parallel_mm']))
    if float(row['min_width']) != .1 or float(row['max_width']) != .1:
        raise ValueError('Review track width')
    def lc(gap, odd):
        z, ps, pf = line(.1, gap, odd)
        return np.array([pf, z*ps/1000])
    isolated = (lc(1., True)+lc(1., False))/2
    modal = isolated if mode == 'quiet' else lc(.1, mode == 'odd')
    cap, inductance = isolated*(length-coupled) + modal*coupled
    # Rectangular, single-face parallel plates. No overlap credit under tracks.
    pads = .0088541878128*4.1/.0994 * float(row['land_mm2'])
    return cap + .30*vias + pads, inductance + .48*vias


# SCAC024 v1.3 [Pin] 3, 5, 7, 8. Pin-specific values override package averages.
PIN_RLC = {
    'CLK.0': (.13711, 2.77393, .48053),
    'CLK.1': (.12638, 3.20754, .51379),
    'CLK.2': (.14173, 2.82266, .48353),
    'CLK.3': (.12849, 3.22359, .51572),
}


def land_area(pin):
    """Bounding rectangles in mm². Check the sum against the board extraction."""
    if pin == "CPU":
        return 1.6**2
    if pin.startswith("TP"):
        return 1.
    if pin == "R317":
        return .54*.64
    if pin.startswith(("R", "C7")):
        return .46*.40
    if pin.startswith(("U188.", "U129.", "U130.", "U172.", "U173.")):
        return 1.95*.6
    if pin.startswith("U") or pin == "Y":
        return 1.475*.4
    return 0.


def circuit(tree, row, mode, corner, cdie, dt, factors=None, typical=False,
            *, pin_rlc=False, resistors=None, shunts=None):
    """Assemble node-voltage and branch-current equations in ns, pF, nH, A."""
    name, edges, loads, _, _, tap = tree
    factors = factors or {}
    r, lpkg, cpkg, *_ = DRIVER[corner]
    if pin_rlc:
        r, lpkg, cpkg = PIN_RLC[name]
    shunts = shunts or {}
    cap, inductance = parasitics(row, TREES[name][1], mode)
    names = ['Y'] + [end for _, _, end in edges]
    n = len(names)
    caps = np.array([loads.get(pin, 0.) for pin in names])
    if typical:
        # TI AHCT273 and ABT273 input capacitance at their specified test points.
        for i, pin in enumerate(names):
            if pin.endswith('.11'):
                caps[i] = 7. if pin == 'U179.11' else 2.5
    areas = np.array([land_area(pin) for pin in names])
    if abs(areas.sum()-float(row['land_mm2'])) > 1e-4:
        raise ValueError(f'Check land area on {name}: {areas.sum()}')
    lands = areas * (.0088541878128*4.1/.0994)
    cap -= lands.sum()
    caps += lands
    for pin, (pf, _, _) in shunts.items():
        caps[names.index(pin)] += pf
    caps[0] += cpkg
    # Voltages, currents (including U2 lead), detector, die and current source.
    a = np.zeros((2*n+3, 2*n+3))
    a[n, n], a[n, 0], a[n, -2] = -r/lpkg, -1/lpkg, 1/lpkg
    a[0, n] = 1
    a[-2, n], a[-2, -1] = -1000/cdie, 1000/cdie
    length = sum(mm for _, mm, _ in edges)
    for j, (parent, mm, end) in enumerate(edges, 1):
        i = names.index(parent)
        if mm:
            l, resistance = inductance*mm/length, .006*mm
            if end in shunts:
                _, esl, esr = shunts[end]
                l += esl
                resistance += esr
            caps[i] += cap*mm/length/2
            caps[j] += cap*mm/length/2
        else:
            ref = parent.split('.')[0]
            ohms = DAMPERS[ref][2] if resistors is None else resistors[ref]
            l, resistance = PACKAGE_NH, ohms*factors.get(ref, 1.)
        a[n+j, i], a[n+j, j], a[n+j, n+j] = 1/l, -1/l, -resistance/l
        a[i, n+j], a[j, n+j] = -1, 1
    if tap:
        k = names.index("R317")
        g = 1/(TAP_OHMS*factors.get('R317', 1.))
        a[k, k], a[k, -3] = -g, g
        a[-3, k], a[-3, -3] = 1000*g/tap, -1000*g/tap
    a[:n] *= 1000/caps[:, None]
    return expm(a*dt), n, {pin: names.index(pin) for pin in loads}


def solve(circuits, drive, supply, rise, *, peaks=None):
    """Exact linear step plus predictor/corrector for nonlinear die currents."""
    iv, _, weights = drive
    size = max(len(matrix) for matrix, _, _ in circuits)
    mat = np.zeros((len(circuits), size, size))
    y = np.zeros((len(circuits), size))
    pins = []
    for j, (matrix, n, loads) in enumerate(circuits):
        offset = size-len(matrix)
        mat[j, offset:, offset:] = matrix
        y[j, offset:offset+n] = y[j, -3:-1] = 0 if rise else supply
        pins.extend((pin, j, offset+i) for pin, i in loads.items())
    trace = np.empty((len(weights), len(pins)))
    ix = tuple(np.array(x) for x in zip(*(p[1:] for p in pins)))
    gain = mat[:, :, -1]
    if peaks is not None:
        # The lead current sits immediately after the n node voltages.
        lead = (np.arange(len(circuits)), [size-len(m)+n for m, n, _ in circuits])
        peaks[:] = 0

    def source(v, u, d):
        up, down, clamp = iv(v, supply)
        return up*u + down*d + clamp

    for tick, (u, d) in enumerate(weights):
        old = y[:, -2]
        pred = np.einsum('ijk,ik->ij', mat, y)
        mid = (old + pred[:, -2] + gain[:, -2]*source(old, u, d))*.5
        y = pred + gain*source(mid, u, d)[:, None]
        y[:, -1] = 0
        trace[tick] = y[ix]
        if peaks is not None:
            peaks[0] = np.maximum(peaks[0], abs(y[lead]))
            peaks[1] = np.maximum(peaks[1], abs(iv(y[:, -2], supply)[2]))
    return [p[0] for p in pins], trace


def metrics(pins, volts, rise, supply, dt):
    signal = volts if rise else supply-volts
    threshold = 1.5 if rise else supply-1.5
    if not np.isfinite(signal).all() or np.min(signal[-1]) < .9*supply:
        raise ValueError('Clock failed to settle')
    def crossing(level):
        index = np.argmax(signal >= level, axis=0)
        col = np.arange(len(pins))
        start = signal[index-1, col]
        return dt*(index+(level-start)/(signal[index, col]-start))
    t = crossing(threshold)
    crossings = np.count_nonzero(np.diff(signal >= threshold, axis=0), axis=0)
    width = crossing(.9*supply)-crossing(.1*supply)
    peak = np.maximum(-signal.min(axis=0), signal.max(axis=0)-supply)
    return (pins[t.argmin()], pins[t.argmax()], np.ptp(t)+.1, width.max(),
            pins[peak.argmax()], peak.max(), crossings.max(),
            ' '.join(sorted({pin for pin, count in zip(pins, crossings) if count != 1})))


def sweep(path, dt=.005):
    data = tables(path)
    rows = {r['net']: r for r in read(DEST/'coupling.csv')}
    trees = list(networks())
    cases = [(tree, f) for tree in trees for f in variants(tree[0])]
    for corner in DRIVER:
        for rise in (True, False):
            drive = driver(data, corner, rise, dt)
            for mode in ('quiet', 'even', 'odd'):
                circuits = [circuit(tree, rows[tree[0]], mode, corner, drive[1], dt,
                                    factors, typical)
                            for typical in (False, True) for tree, factors in cases]
                for supply in (3.135, 3.3, 3.465):
                    pins, v = solve(circuits, drive, supply, rise)
                    half = len(pins)//2
                    for kind, block in [('budget', slice(half)), ('typical273', slice(half, None))]:
                        yield (corner, rise, mode, supply, kind,
                               *metrics(pins[block], v[:, block], rise, supply, dt))


def damping_trial(path, dt=.005):
    """Change only R73, with all other branches at nominal R, for two failing corners."""
    data = tables(path)
    rows = {r['net']: r for r in read(DEST/'coupling.csv')}
    trees = list(networks())
    for corner, mode in [('fast', 'even'), ('slow', 'odd')]:
        drive = driver(data, corner, False, dt)
        choices = (0, 10, 15, 22, 33, 47, 68, 100)
        circuits = [circuit(tree, rows[tree[0]], mode, corner, drive[1], dt,
                            {'R73': r/DAMPERS['R73'][2]}, True)
                    for r in choices for tree in trees]
        pins, v = solve(circuits, drive, 3.465, False)
        for r, subset in zip(choices, np.split(np.arange(len(pins)), len(choices))):
            yield (corner, mode, r, *metrics([pins[i] for i in subset], v[:, subset],
                                             False, 3.465, dt))


def passes(row):
    return (float(row['skew_ns']) <= .5 and float(row['edge_ns']) <= 4 and
            float(row['excursion_V']) < .5 and int(row['crossings']) == 1)


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('ibis', type=Path)
    parser.add_argument('--dt', type=float, choices=(.005, .0025), default=.005)
    args = parser.parse_args()
    fields = ['first', 'last', 'skew_ns', 'edge_ns', 'peak_pin', 'excursion_V',
              'crossings', 'recrossing_pins']
    write(DEST/'nonlinear.csv', ['driver', 'rise', 'mode', 'rail', 'loads', *fields],
          sweep(args.ibis, args.dt))
    write(DEST/'damping.csv', ['driver', 'mode', 'R73_ohm', *fields],
          damping_trial(args.ibis, args.dt))
    rows = read(DEST/'nonlinear.csv')
    failures = sum(not passes(row) for row in rows)
    if failures:
        raise SystemExit(f'HOLD: {failures} clock scenarios outside limits')
