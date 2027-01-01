"""Characterise individual and simultaneous switching in the two-buffer study."""
from math import sqrt

import numpy as np
from scipy.optimize import brentq

from scripts.clock_pairs import DEST, GROUPS, Output, tables
from scripts.jlcpcb import read, write

PERIOD = 62.5  # ns
WINDOW = 14.  # ns per independently initialised transition


def summarize(rows):
    # Pair both edges of exactly the same physical case. Reserve the largest
    # last-ns magnitude for each unsimulated remainder of a clock cycle.
    edges = {}
    for row in rows:
        key = tuple(v for k, v in row.items() if k == 'corner' or k == 'rail' or
                    k == 'stress' or k.endswith('_pF') or k.startswith('sign'))
        edge = int(row['rise'])
        if edge in edges.setdefault(key, {}):
            raise ValueError('Duplicate edge')
        edges[key][edge] = row
    trials = []
    for pair in edges.values():
        if set(pair) != {0, 1}:
            raise ValueError('Incomplete edge pair')

        def field(name):
            return [float(r[name]) for r in pair.values()]

        rest = PERIOD - 2*WINDOW
        tail = max(field('tail_mA'))
        trials.append((max(field('lead_mA')), max(field('over50_ns')),
                       (sum(field('abs_pC'))+rest*tail)/PERIOD,
                       sqrt((sum(field('square_mA2_ns'))+rest*tail**2)/PERIOD),
                       max(field('clamp_mA')), tail))
    return np.max(trials, axis=0)


def report(dt, dest=DEST):
    rows = []
    for i in range(len(GROUPS)):
        rows.append((i, *summarize(read(dest/f'{dt:g}ps-{i}.csv'))))
    # Triangle bounds, no cancellation and no diversity credit between pins.
    for start, name in ((0, 'U2'), (4, 'U6')):
        bank = np.array([r[1:] for r in rows[start:start+4]])
        total = bank.sum(axis=0)
        total[1] = bank[:, 1].max()  # longest single-pin exceedance
        rows.append((name, *total))
    write(dest/f'{dt:g}ps-current.csv',
          ['output', 'peak_mA', 'longest_pin_over50_ns', 'abs_mean_mA',
           'rms_mA', 'clamp_mA', 'tail_mA'], rows)
    for row in rows:
        print(row[0], np.round(row[1:], 4))


def fixture_current(model, corner, rail, rise, dt):
    """SCAS643I Fig. 4. Two 140 ohm loads are equivalent to 70 ohm to VDD/2."""
    r, inductance, c = model.pins[0]
    c += 10
    iv, cd, weights = model.drive(corner, rise, rail, dt)

    def drive(v, up, down):
        z = 1000*(2+v)
        if not 0 <= z < 8000:
            raise ValueError('Fixture outside model')
        i = int(z)
        frac = z-i

        def interp(j):
            return iv[i, j]*(1-frac) + iv[i+1, j]*frac
        return up*interp(0) + down*interp(1) + interp(2)

    # Start from the loaded DC operating point. Advance the same package
    # inductance and two capacitances as in clock_step.cpp.
    die = brentq(lambda v: drive(v, 1-rise, rise)-(v-rail/2)/(70+r), 0, rail)
    amps = (die-rail/2)/(70+r)
    out = die-amps*r
    gain = dt/(inductance + dt*r/2)
    trace = []
    for up, down in weights:
        amps += gain*(die-out-r*amps)
        estimate = drive(die, up, down)-amps
        die += dt*1000/cd*(drive(die+dt*500/cd*estimate, up, down)-amps)
        out += dt*1000/c*(amps-(out-rail/2)/70)
        trace.append(amps*1000)
    return np.asarray(trace)


def fixture(model, corner, rail, rise, dt):
    trace = np.abs(fixture_current(model, corner, rail, rise, dt))
    return trace.max(), dt*np.count_nonzero(trace > 50)


def reference(path, dt, dest=DEST):
    from itertools import product
    from scripts.clock_pairs import RAILS, DRIVER
    data = tables(path)
    rows = []
    for i in range(4):
        model = Output(i, data)
        for corner, rail, rise in product(DRIVER, RAILS, (0, 1)):
            rows.append((i, corner, rail, rise, *fixture(model, corner, rail, rise, dt/1000)))
    write(dest/f'{dt:g}ps-reference.csv',
          ['output', 'corner', 'rail', 'rise', 'peak_mA', 'over50_ns'], rows)
    print('TI Fig. 4 maximum peak and duration', max(r[4] for r in rows), max(r[5] for r in rows))


def plot(path):
    """Compare the peak-current U6.3 case with the same output in the TI load."""
    import matplotlib as mpl
    from matplotlib import pyplot as plt
    from scripts.clock_pairs import branch, lead_current
    dt, rail = .00125, 3.465
    model = Output(4, tables(path))
    net = branch(model, 4, (10, 10), -1, (-1, -1), 8)
    v, peak = net.solve('fast', False, rail, dt)
    pin = lead_current(net, v, dt, peak[0])
    test = fixture_current(model, 'fast', rail, False, dt)
    mpl.rcParams.update({'svg.hashsalt': 'leo68k', 'svg.fonttype': 'none',
                         'axes.spines.top': False, 'axes.spines.right': False})
    fig, ax = plt.subplots(figsize=(8, 3.9), layout='constrained')
    for values, label, color in [(pin, 'U6.3 to U101 and U102', '#006d77'),
                                 (test, 'TI Figure 4 load', '#a34016')]:
        ax.plot(dt*(np.arange(len(values))+.5), -values, color=color, lw=2.2,
                label=f'{label}   {max(-values):.1f} mA')
    ax.axhline(50, lw=1, ls='--', color='#495767', label='Continuous rating')
    ax.set(xlim=(0, 5), ylim=(-30, 105), xlabel='Time from start of simulated fall (ns)',
           ylabel='Current into pin (mA)')
    ax.set_title('CDCV304 pin 3   /   Fast model at 3.465 V', loc='left', weight='bold', pad=12)
    ax.legend(frameon=False, loc='upper right', fontsize=9)
    ax.grid(axis='y', alpha=.2)
    output = DEST/'clock-current.svg'
    fig.savefig(output, metadata={'Date': None})
    output.write_text('\n'.join(line.rstrip() for line in output.read_text().splitlines())+'\n')


if __name__ == '__main__':
    from pathlib import Path
    import sys
    from scripts.pair_copper import OUT
    dest = OUT if '--routed' in sys.argv else DEST
    for grid in (2.5, 1.25):
        report(grid, dest)
        reference(Path(sys.argv[1]), grid, dest)
    if '--plot' in sys.argv:
        plot(Path(sys.argv[1]))
