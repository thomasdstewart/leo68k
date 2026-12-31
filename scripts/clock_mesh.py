"""Engineering model of an isolated, resistively fed clock spine. No board release."""
import ctypes as ct
from functools import lru_cache
from hashlib import sha256
from itertools import product
from pathlib import Path
import random
import subprocess
import tempfile

import numpy as np

from scripts.clock_tree import networks
from scripts.jlcpcb import read, write
from scripts.nonlinear_clock import DRIVER, driver, land_area, metrics, parse_tables, passes

DEST = Path('build/clock-mesh')
MODELS = {
    'cdclvc1112': ('cb67f780134a1ce82c1819188a72688041f425a04f28ed564ebe357ad50fdb24',
                   'H_out_3p3', (.5042, .3035, .6288), 50),
    'sn74lvc1g17': ('8d3c0dd3acf817cad83b0d96e4b21e68e80139252ac926d028180e734064d75c',
                    'LVC1G17_OUT_33', (9.41, 5.86, 12.60), 500),
}
# CDCLVC1112PW in Y0..Y11 order. The table also drives the KiCad writer.
OUTPUTS = (3, 24, 21, 23, 6, 19, 8, 17, 16, 10, 14, 12)
FEED = 27
# Sink, target length mm, maximum input budget pF, branch resistor ohms.
LEAVES = (
    ('CPU', 15, 20, 10), ('U188.1', 10, 5, 30), ('U188.13', 12, 5, 30),
    ('U102.11', 9, 10, 22), ('U129.2', 9, 5, 30), ('U101.11', 11, 10, 22),
    ('U130.2', 12, 5, 30), ('U134.11', 10, 10, 22), ('U135.11', 11, 10, 22),
    ('U136.11', 9, 10, 22), ('U144.11', 13, 10, 22), ('U171.11', 12, 10, 22),
    ('U177.11', 10, 10, 22), ('U172.2', 10, 5, 30), ('U179.11', 13, 10, 22),
    ('U173.2', 14, 5, 30))
PROBES = (0, 4, 8, 11)
NORTH = (4, 5, 6, 11, 12, 13, 14, 15)
RAILS = (3.135, 3.3, 3.465)


@lru_cache(None)
def engine():
    with tempfile.TemporaryDirectory() as tmp:
        so = Path(tmp)/'step.so'
        subprocess.run(['g++', '-std=c++17', '-O3', '-shared', '-fPIC',
                        Path(__file__).with_name('clock_step.cpp'), '-o', so], check=True)
        advance = ct.CDLL(str(so)).advance
    array = np.ctypeslib.ndpointer(dtype=np.float64, flags='C_CONTIGUOUS')
    advance.argtypes = [ct.c_int]*4 + [ct.c_double]*2 + [array]*6 + [ct.c_int]
    advance.restype = None

    def run(nodes, edges, dies, steps, dt, initial, caps, lines, iv, weights, out, peak):
        if iv.shape not in ((8001, 2), (8001, 3)):
            raise ValueError('Expected pull-up and pull-down curves with optional net clamp')
        advance(nodes, edges, dies, steps, dt, initial, caps, lines, iv, weights, out, peak, iv.shape[1])
    return run


class Model:
    def __init__(self, path):
        digest, name, self.pf, self.fixture = MODELS[path.stem]
        text = path.read_text()
        if sha256(text.encode()).hexdigest() != digest:
            raise ValueError(f'Review changed model {path.name}')
        block = next(b for b in text.split('[Model]')[1:] if b.strip().startswith(name+'\n'))
        self.tables = parse_tables(block)
        # Both output files incorporate clamp regions in pullup/down curves.
        for key in ('GND Clamp', 'POWER Clamp'):
            if key in self.tables:
                raise ValueError('Recheck separate clamp curves')
            self.tables[key] = np.zeros((4, 2))
        self.pins = {}
        if name == 'H_out_3p3':
            for line in text.split('[Pin]')[1].split('[Pin Mapping]')[0].splitlines():
                if 'H_out' in line:
                    pin, signal, _, r, l, c = line.split()
                    if OUTPUTS[int(signal[1:])] != int(pin):
                        raise ValueError('Check PW pin order')
                    self.pins[int(pin)] = (float(r), float(l[:-2]), float(c[:-2]))
        else:
            self.pins[4] = (.026, 1.541, .15)  # SCEM299C DBV [Pin] 4

    @lru_cache(None)
    def drive(self, corner, rise, rail, dt):
        iv, cd, w = driver(self.tables, corner, rise, dt, die_pf=self.pf, fixture=self.fixture)
        currents = np.array(iv(np.arange(8001)*.001-2, rail)[:2]).T.copy()
        return currents, cd, w


class Network:
    def __init__(self, model):
        self.model = model
        self.caps = dict.fromkeys(model.pins, 0.)
        self.edges = []
        self.shifts = dict.fromkeys(model.pins, 0.)
        for pin, (r, l, c) in model.pins.items():
            self.add(str(pin), c+.32)  # output land and escape
            self.edges.append((pin, str(pin), r, l))

    def add(self, node, cap):
        self.caps[node] = self.caps.get(node, 0.) + cap

    def wire(self, start, end, mm, ohms, unit, vias=0):
        # Pi sections in pF/mm and nH/mm. Include each via and resistor once.
        for node in (start, end):
            self.add(node, (unit[0]*mm+.3*vias)/2)
        self.edges.append((start, end, ohms+.005*mm,
                           unit[1]*mm+.48*vias+(.23 if ohms else 0)))

    def solve(self, corner, rise, rail, dt):
        iv, cd, w = self.model.drive(corner, rise, rail, dt)
        count = len(self.shifts)
        ids = {name: i for i, name in enumerate(self.caps)}
        weights = np.empty((len(w), count, 2))
        for k, ns in enumerate(self.shifts.values()):
            lag = round(ns/dt)
            weights[:lag, k] = w[0]
            weights[lag:, k] = w[:len(w)-lag]
        cap = np.array(list(self.caps.values()), float)
        cap[:count] = cd
        edges = np.array([(ids[a], ids[b], r, l) for a, b, r, l in self.edges], float)
        if min(cap) <= 0 or min(edges[:, 3]) <= 0:
            raise ValueError('Invalid passive network')
        out = np.empty((len(w), len(ids)))
        peak = np.zeros(len(edges))
        engine()(len(ids), len(edges), count, len(w), dt, 0 if rise else rail,
                 cap, edges, iv, weights, out, peak)
        if not np.isfinite(out).all() or out.min() < -2 or out.max() > 5.999:
            raise ValueError('Transient outside interpolation grid')
        return {name: out[:, i] for name, i in ids.items()}, peak


def mesh(model, pf, stress, sections=4):
    if set(model.pins) != set(OUTPUTS) or len(pf) != len(LEAVES):
        raise ValueError('Incomplete mesh')
    net = Network(model)
    # Opposite ends of an output-skew window. Include both spatial orders.
    rng = random.Random(1112)

    def sign():
        return stress if stress else rng.choice((-1, 1))

    high = stress > 0
    for pin in model.pins:
        north = pin <= 6 or pin >= 19
        net.shifts[pin] = .05 if (north == high if stress else pin % 2) else 0
        net.wire(str(pin), 'N' if north else 'S', 3.2, FEED*(1+.03*sign()), (.12, .31))
    for zone in ('N', 'S'):
        net.wire(zone, 'hub', 2, 0, (.62, .065))
        net.add(zone, 5.)
    for i, (name, length, _, ohm) in enumerate(LEAVES):
        net.add(name, pf[i]+.365*(land_area(name)+(i in PROBES)))
        start = 'N' if i in NORTH else 'S'
        c, l = (.37, .11) if name == 'CPU' else (.215, .18)
        mode = sign()
        unit = (c*(1+.05*mode), l*(1-.10*mode))
        length += .4*sign()
        factor = 1+.03*sign()
        for j in range(sections):
            end = name if j == sections-1 else (name, j)
            net.wire(start, end, length/sections, ohm*factor if j == 0 else 0,
                     unit, int(j == 0))
            start = end
    net.wire('hub', 'tap', 10, 390*(1+.03*sign()), (.16, .23))
    net.add('tap', 18.)
    return net


def patterns():
    maximum = [v for _, _, v, _ in LEAVES]
    for fraction in (0, .25, .5, .75, 1):
        yield f'all-{fraction:g}', [fraction*v for v in maximum]
    for i, (pin, *_rest) in enumerate(LEAVES):
        for lone in (True, False):
            yield ('only-' if lone else 'except-')+pin, [
                v if (i == j) == lone else 0. for j, v in enumerate(maximum)]
    for value in (2., 2.5, 3., 7.5):
        yield f'logic-{value:g}', [(7 if k == 'U179.11' else value) if k.endswith('.11')
                                  else cap for k, _, cap, _ in LEAVES]
    for mask in (1, 2, 4, 8):
        for sense in (False, True):
            yield f'group-{mask}-{int(sense)}', [
                v if bool(j & mask) == sense else 0. for j, v in enumerate(maximum)]
    rng = random.Random(68030)
    for i in range(32):
        yield f'binary-{i}', [rng.choice((0, v)) for v in maximum]
    for i in range(16):
        yield f'mixed-{i}', [v*rng.random() for v in maximum]


def evaluate(net, corner, rise, rail, dt):
    out, peak = net.solve(corner, rise, rail, dt)
    names = [pin for pin, *_ in LEAVES]
    data = np.stack([out[k] for k in names], axis=1)
    first, last, spread, width, pin, peak_v, count, bad = metrics(names, data, rise, rail, dt)
    outputs = np.stack([out[str(k)] for k in net.model.pins])
    excursion = max(-outputs.min(), outputs.max()-rail)
    # metrics includes the historical 100 ps reserve. Keep it even after
    # explicitly offsetting the source transitions by 50 ps.
    return first, last, spread, width, pin, peak_v, count, bad, excursion, 1000*peak[:12].max()


def sweep(model, dt, sections):
    for name, pf in patterns():
        for stress in (-1, 0, 1):
            net = mesh(model, pf, stress, sections)
            for corner, rise, rail in product(DRIVER, (True, False), RAILS):
                yield name, stress, corner, rise, rail, *evaluate(net, corner, rise, rail, dt)


FIELDS = ['pattern', 'stress', 'corner', 'rise', 'rail', 'first', 'last', 'skew_ns',
          'edge_ns', 'peak_pin', 'excursion_V', 'crossings', 'recrossing_pins',
          'source_excursion_V', 'lead_mA']


def acceptable(row):
    return (passes(row) and float(row['source_excursion_V']) < .5
            and float(row['lead_mA']) < 50)


def main(folder, dt, sections):
    model = Model(folder/'cdclvc1112.ibs')
    baseline = {k: v for tree in networks() for k, v in tree[2].items()}
    if baseline != {k: v for k, _, v, _ in LEAVES}:
        raise ValueError('Check receiver budgets')
    DEST.mkdir(exist_ok=True, parents=True)
    path = DEST/f'mesh-{dt*1000:g}ps-{sections}.csv'
    write(path, FIELDS, sweep(model, dt, sections))
    rows = read(path)
    failed = [r for r in rows if not acceptable(r)]
    print(len(rows), 'cases', len(failed), 'fail', *(max(float(r[k]) for r in rows)
          for k in ('skew_ns', 'edge_ns', 'excursion_V', 'crossings', 'source_excursion_V', 'lead_mA')))
    if failed:
        raise SystemExit('HOLD: clock mesh outside limits')


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    parser.add_argument('--dt', type=float, choices=(.0025, .00125), default=.0025)
    parser.add_argument('--sections', type=int, choices=(4, 8), default=4)
    args = parser.parse_args()
    main(args.folder, args.dt, args.sections)
