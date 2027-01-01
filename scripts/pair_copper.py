"""Clock trial copper edits, in millimetres relative to the KiCad origin."""
from collections import defaultdict
import csv
from math import hypot
from pathlib import Path

from scripts.jlcpcb import PCB

DATA = PCB.parent/'clock-trial'
OUT = Path('build/clock-routed')


def additions():
    with (DATA/'copper.csv').open() as f:
        for row in csv.DictReader(f):
            yield (row['net'], *(float(row[k]) for k in ('x', 'y', 'end_x', 'end_y')),
                   row['layer'], float(row['width']))


def geometry():
    """The patch replaces every XO, CLK.n and CKnn segment, including vias."""
    lengths = defaultdict(float)
    vias = defaultdict(int)
    for net, x, y, a, b, layer, _ in additions():
        key = net.split('/')[-1]
        lengths[key] += hypot(a-x, b-y)
        vias[key] += int(layer == 'via')
    keys = ['XO', *(f'CLK.{i}' for i in range(8)), *(f'CK{i:02}' for i in range(16))]
    return {k: (lengths[k], vias[k]) for k in keys}


def via_positions():
    """Distance from the series resistor along each CK trace, in mm."""
    from heapq import heappop, heappush
    from scripts.pair_layout import PLACEMENT
    graphs = defaultdict(lambda: defaultdict(dict))
    barrels = defaultdict(list)
    for net, x, y, a, b, layer, _ in additions():
        name = net.split('/')[-1]
        if not name.startswith('CK'):
            continue
        graph = graphs[name]
        if layer == 'via':
            barrels[name].append((x, y))
            continue
        # Endpoints of every through via join the signal layers here.
        p, q = (x, y), (a, b)
        graph[p][q] = graph[q][p] = hypot(a-x, b-y)
    result = {}
    for name, graph in graphs.items():
        x, y, angle = PLACEMENT[f'R{70+int(name[2:])}']
        dx, dy = {0: (.32, 0), 90: (0, -.32), 180: (-.32, 0)}[angle]
        start = min(graph, key=lambda p: hypot(p[0]-x-dx, p[1]-y-dy))
        pending = [(0., start)]
        distances = {}
        while pending:
            mm, point = heappop(pending)
            if point in distances:
                continue
            distances[point] = mm
            for end, length in graph[point].items():
                heappush(pending, (mm+length, end))
        result[name] = sorted(distances[p] for p in barrels[name])
    return result
