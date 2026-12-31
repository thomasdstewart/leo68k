"""Necessary path lengths for the proposed clock spine against existing pad centres."""
from itertools import combinations
from math import sqrt

from scripts.clock_mesh import DEST, LEAVES, NORTH
from scripts.jlcpcb import PCB, write


def distances(points):
    for (i, (a, la, *_)), (j, (b, lb, *_)) in combinations(enumerate(LEAVES), 2):
        dx, dy = (abs(u-v) for u, v in zip(points[a], points[b]))
        lower = max(dx, dy)+(sqrt(2)-1)*min(dx, dy)
        spine = 4 if (i in NORTH) != (j in NORTH) else 0
        budget = la+lb+.8+spine
        yield a, b, round(lower, 4), budget, round(budget-lower, 4)


def fit(points, moves=()):
    """Minimise worst path overrun with two free bank centres at most 4 mm apart."""
    from scipy.optimize import linprog
    constraints, limits = [], []
    for a, b in ((1, sqrt(2)-1), (sqrt(2)-1, 1)):
        for x, y in ((a, b), (a, -b), (-a, b), (-a, -b)):
            constraints.append([x, y, -x, -y, 0])
            limits.append(4)
            for i, (pin, length, *_) in enumerate(LEAVES):
                if pin in moves:
                    continue
                u, v = points[pin]
                term = [x, y, 0, 0] if i in NORTH else [0, 0, x, y]
                constraints.append(term+[-1])
                limits.append(x*u+y*v+length+.4)
    sol = linprog([0, 0, 0, 0, 1], constraints, limits, bounds=(None, None))
    if not sol.success:
        raise ValueError(sol.message)
    return sol.x


def trials(points):
    pair = ('U173.2', 'U179.11')
    shifted = dict(points)
    for pin in (*pair, 'U172.2'):
        x, y = points[pin]
        shifted[pin] = (x-3, y+3)
    for case, coords, omit in [('existing', points, ()), ('omit-pair', points, pair),
                               ('shift-three', shifted, ())]:
        yield case, *(round(float(v), 5) for v in fit(coords, omit))


def main():
    import pcbnew as k
    board = k.LoadBoard(str(PCB))
    points = {}
    for name, *_ in LEAVES:
        ref, pad = ('U1.E1' if name == 'CPU' else name).split('.')
        fp = board.FindFootprintByReference(ref)
        points[name] = k.ToMM(fp.FindPadByNumber(pad).GetPosition())
    rows = list(distances(points))
    DEST.mkdir(exist_ok=True, parents=True)
    write(DEST/'placement.csv', ['from', 'to', 'minimum_mm', 'target_max_mm', 'margin_mm'], rows)
    misses = [r for r in rows if r[-1] < 0]
    cases = list(trials(points))
    write(DEST/'banks.csv', ['case', 'north_x', 'north_y', 'south_x', 'south_y', 'overrun_mm'], cases)
    print('Bank lower bounds (mm)', cases)
    if misses or cases[0][-1] > 0:
        raise SystemExit(f'HOLD: review existing placements {misses}')


if __name__ == '__main__':
    main()
