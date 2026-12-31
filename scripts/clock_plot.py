"""Draw the U171 threshold comparison from the two independent copper extracts."""
from pathlib import Path

import matplotlib as mpl
from matplotlib import pyplot as plt
import numpy as np

from scripts.clock_sweep import DEST, RESISTORS, tuned
from scripts.clock_tree import networks
from scripts.jlcpcb import read
from scripts.nonlinear_clock import DEST as CONTROL, circuit, driver, solve, tables


def plot(path):
    dt, rail = .0025, 3.3
    drive = driver(tables(path), 'fast', False, dt)
    tree = next(t for t in networks() if t[0] == 'CLK.3')
    mpl.rcParams.update({'svg.hashsalt': 'leo68k', 'svg.fonttype': 'none',
                         'axes.spines.top': False, 'axes.spines.right': False})
    fig, ax = plt.subplots(figsize=(8, 3.75), layout='constrained')
    ax.axhline(1.5, lw=1, ls='--', color='#495767')
    for project, label, colour in [(CONTROL, 'Revision D', '#b74821'),
                                   (DEST, 'Clock trial', '#006d77')]:
        row = next(r for r in read(project/'coupling.csv') if r['net'] == tree[0])
        trial = project == DEST
        branch = circuit(tuned(tree) if trial else tree, row, 'even', 'fast', drive[1], dt,
                         typical=True, pin_rlc=True, resistors=RESISTORS if trial else None)
        pins, v = solve([branch], drive, rail, False)
        y = v[:, pins.index('U171.11')]
        x = (np.arange(len(y))+1)*dt
        edges = np.flatnonzero(np.diff(y >= 1.5))
        crossing = x[edges]+dt*(1.5-y[edges])/(y[edges+1]-y[edges])
        ax.plot(x, y, color=colour, lw=2, label=f'{label}  ({len(edges)}×)')
        ax.scatter(crossing, [1.5]*len(edges), color=colour, edgecolor='white', s=40, zorder=4)
    ax.set(xlim=(0, 4), ylim=(-.4, 3.6), xlabel='Time from start of simulated edge (ns)',
           ylabel='U171 pin 11 (V)')
    ax.set_title('Falling clock at U171   /   1.5 V crossings', loc='left', pad=12, weight='bold')
    ax.legend(frameon=False)
    ax.grid(axis='y', alpha=.2)
    output = DEST/'clock-trial.svg'
    fig.savefig(output, metadata={'Date': None})
    output.write_text('\n'.join(line.rstrip() for line in output.read_text().splitlines())+'\n')


if __name__ == '__main__':
    import sys
    plot(Path(sys.argv[1]))
