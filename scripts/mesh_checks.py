"""Mesh input slew, isolated-output control and DC sensitivity. See docs/clock-mesh.md."""
from itertools import product
from pathlib import Path

import numpy as np

from scripts.clock_mesh import (DEST, DRIVER, FEED, FIELDS, LEAVES, Model, Network, RAILS,
                                acceptable, engine, evaluate, mesh, read, write)
from scripts.mesh_endpoints import endpoints

INPUT_R, INPUT_C = 56, 6.8


def fixture_errors(model, dt=.00125):
    """Reconstruct the two switching fixtures from the initial rail without package loading."""
    for i, corner in enumerate(DRIVER):
        rail = (3.3, 3., 3.6)[i]
        for rise in (True, False):
            iv, cd, w = model.drive(corner, rise, rail, dt)
            # A large capacitor holds the reference voltage. Use 10 pH to
            # approximate a resistive fixture with the staggered integrator.
            caps = np.array([cd, 1e12])
            edges = np.array([[0., 1., float(model.fixture), .01]])
            out = np.empty((len(w), 2))
            engine()(2, 1, 1, len(w), dt, 0 if rise else rail,
                     caps, edges, iv, w.copy(), out, np.zeros(1))
            f = model.tables['Rising Waveform low' if rise else 'Falling Waveform high']
            sample = np.interp(f[0]*1e9, (1+np.arange(len(w)))*dt, out[:, 0])
            yield corner, rise, max(abs(sample-f[i+1]))


def input_cases(model, dt, package=False):
    loads = (.8876, 1.095, 1.267) if package else (0., 1.25, 2.5)
    for corner, rise, rail, load, sr, sc in product(
            DRIVER, (True, False), RAILS, loads, (-1, 1), (-1, 1)):
        net = Network(model)
        net.wire('4', 'in', 4, INPUT_R*(1+.03*sr), (.14, .27))
        if package:
            # SLLM088B CLKIN pin 1 and H_in_3p3 C_comp minimum through maximum.
            net.add('in', .60+.66088)
            net.edges.append(('in', 'die', .16770, 3.96810))
            net.add('die', load)
        else:
            net.add('in', load+.60)
        net.add('cap', INPUT_C*(1+.05*sc))
        net.edges.append(('in', 'cap', .2, .65))
        out, peak = net.solve(corner, rise, rail, dt)
        y = out['in'] if rise else rail-out['in']

        def slew(fraction):
            i, j = (np.argmax(y >= rail*f) for f in (fraction, 1-fraction))
            if j <= i:
                raise ValueError('Input failed to transition')
            return (1-2*fraction)*rail/((j-i)*dt)

        yield (corner, rise, rail, load, sr, sc, slew(.2), slew(.1),
               max(-y.min(), y.max()-rail), np.count_nonzero(np.diff(y >= rail/2)),
               peak[0]*1000)


def simultaneous(model):
    for mask, stress in product((0, 0xfdf4, 0xfdf0, 0xffff), (-1, 0, 1)):
        net = mesh(model, endpoints(mask), stress, sections=8)
        net.shifts = dict.fromkeys(model.pins, 0.)
        for corner, rise, rail in product(DRIVER, (True, False), RAILS):
            yield (f'{mask:04x}', stress, corner, rise, rail,
                   *evaluate(net, corner, rise, rail, .00125))


def isolated(model, dt):
    # One output per load. No shared node or added source resistance.
    for corner, rise, rail in product(DRIVER, (True, False), RAILS):
        times = []
        for cpu in (0, 20):
            net = Network(model)
            for pin, name, length, cap, unit in [(3, 'CPU', 15, cpu+.365*2.56, (.37, .11)),
                                                 (24, 'F', 10, 5+.365*1.17, (.215, .18))]:
                net.add(name, cap)
                for i in range(4):
                    net.wire(str(pin) if i == 0 else (name, i),
                             name if i == 3 else (name, i+1), length/4, 0., unit, int(i == 0))
            out, _ = net.solve(corner, rise, rail, dt)
            t = [dt*np.argmax(out[k] >= 1.5 if rise else out[k] <= 1.5) for k in ('CPU', 'F')]
            times.extend(t)
        yield corner, rise, rail, *times, max(abs(times[0]-times[1]), abs(times[2]-times[3]))+.1


def dc(model):
    # Low-state bipolar load at 0.5 V. Add 0.1 mA per other input.
    currents = [.0024 if pin.startswith('U188.') else .0006 if pf == 5 else .0001
                for pin, _, pf, _ in LEAVES]
    for corner, factor in product(DRIVER, (.97, 1.03)):
        _, pulldown = model.drive(corner, False, 3.3, .0025)[0].T
        sink = sum(currents)/len(model.pins)
        # Identical drive curves and a conservative upper bound for common copper.
        die = np.flatnonzero(-pulldown[2000:] >= sink)[0]/1000
        low = die + sink*(FEED*factor+.25) + sum(currents)*.05
        yield corner, factor, 1000*sink, low, max(
            low+amps*(r*factor+.1) for amps, (_, _, _, r) in zip(currents, LEAVES))


def outliers(model):
    # One output early or late. Include worst endpoint masks from 24 and 27 ohm studies.
    for mask, stress in product((0, 0xfdf4, 0xfdf0, 0xffff), (-1, 0, 1)):
        net = mesh(model, endpoints(mask), stress)
        for pin, lag, rise in product(model.pins, (False, True), (False, True)):
            net.shifts = {k: .05*int((k == pin) == lag) for k in model.pins}
            yield (pin, lag, f'{mask:04x}', stress, 'fast', rise, 3.465,
                   *evaluate(net, 'fast', rise, 3.465, .0025))


def main(folder):
    DEST.mkdir(parents=True, exist_ok=True)
    fanout = Model(folder/'cdclvc1112.ibs')
    schmitt = Model(folder/'sn74lvc1g17.ibs')
    errors = [(name, *row) for name, m in [('U2', fanout), ('U6', schmitt)]
              for row in fixture_errors(m)]
    write(DEST/'fixtures.csv', ['ref', 'corner', 'rise', 'max_error_V'], errors)
    if max(r[-1] for r in errors) > .002:
        raise ValueError('Review IBIS fixture reconstruction')
    inputs = []
    for package in (False, True):
        cases = list(input_cases(schmitt, .00125, package))
        name = 'slew-package.csv' if package else 'slew.csv'
        load = 'die_pF' if package else 'load_pF'
        write(DEST/name, ['corner', 'rise', 'rail', load, 'R_sign', 'C_sign',
                          'slew20_80', 'slew10_90', 'excursion_V', 'crossings', 'lead_mA'], cases)
        inputs.extend(cases)
    write(DEST/'simultaneous.csv', FIELDS, simultaneous(fanout))
    if not all(map(acceptable, read(DEST/'simultaneous.csv'))):
        raise SystemExit('HOLD: simultaneous launch')
    control = list(isolated(fanout, .0025))
    write(DEST/'isolated.csv', ['corner', 'rise', 'rail', 'cpu_light', 'F_light',
                                'cpu_heavy', 'F_heavy', 'worst_skew_ns'], control)
    lows = list(dc(fanout))
    write(DEST/'dc.csv', ['corner', 'R_factor', 'sink_mA', 'spine_V', 'worst_low_V'], lows)
    path = DEST/'outliers.csv'
    write(path, ['pin', 'late', *FIELDS], outliers(fanout))
    data = read(path)
    print('Outlier maxima', *(max(float(r[k]) for r in data) for k in ('skew_ns', 'lead_mA')))
    if not all(map(acceptable, data)):
        raise SystemExit('HOLD: single-output timing outlier')
    loads = [cap for _, _, cap, _ in LEAVES]
    total = sum(mesh(fanout, loads, 1).caps.values())
    print('External capacitance including tap and pin packages, pF', total)
    print('Input ranges', [(min(r[i] for r in inputs), max(r[i] for r in inputs)) for i in (6, 7, 8, 10)])
    print('Max DC low', max(r[-1] for r in lows))
    print('Isolated skew misses', sum(r[-1] > .5 for r in control), 'worst', max(r[-1] for r in control))
    if any(not (1 <= a <= 4 and 1 <= b <= 4 and peak < .5 and count == 1 and ma < 50)
           for *_, a, b, peak, count, ma in inputs) or max(r[-1] for r in lows) > .5:
        raise SystemExit('HOLD: input or DC screen failed')


if __name__ == '__main__':
    import sys
    main(Path(sys.argv[1]))
