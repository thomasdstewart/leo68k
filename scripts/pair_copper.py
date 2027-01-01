"""Routed clock geometry, in millimetres relative to the KiCad origin."""
from collections import defaultdict
import csv
from math import hypot
from pathlib import Path

from hashlib import sha256
from scripts.jlcpcb import PCB, LAYOUT, read

OUT = Path('build/clock-routed')


def segments():
    if (LAYOUT/'clock-board.sha256').read_text().strip() != sha256(PCB.read_bytes()).hexdigest():
        raise ValueError('Board changed. Run make layout before simulation.')
    with (LAYOUT/'clock-copper.csv').open() as f:
        for row in csv.DictReader(f):
            yield (row['net'], *(float(row[k]) for k in ('x', 'y', 'end_x', 'end_y')),
                   row['layer'], float(row['width']))


def geometry():
    """Sum every XO, CLK.n and CKnn segment, including vias."""
    lengths = defaultdict(float)
    vias = defaultdict(int)
    for net, x, y, a, b, layer, _ in segments():
        key = net.split('/')[-1]
        lengths[key] += hypot(a-x, b-y)
        vias[key] += int(layer == 'via')
    keys = ['XO', *(f'CLK.{i}' for i in range(8)), *(f'CK{i:02}' for i in range(16))]
    return {k: (lengths[k], vias[k]) for k in keys}


def via_positions():
    """Distance from the series resistor along each CK trace, in mm."""
    from heapq import heappop, heappush
    pads = {r['net']: (float(r['x']), float(r['y'])) for r in read(LAYOUT/'clock-pads.csv')}
    graphs = defaultdict(lambda: defaultdict(dict))
    barrels = defaultdict(list)
    for net, x, y, a, b, layer, _ in segments():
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
        x, y = pads[name]
        start = min(graph, key=lambda p: hypot(p[0]-x, p[1]-y))
        if hypot(start[0]-x, start[1]-y) > .15:
            raise ValueError(f'Check launch pad on {name}')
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
