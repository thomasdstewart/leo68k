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


def clock_inputs():
    """Land and modal line sensitivity for X1 and the isolated watchdog."""
    import pcbnew
    from scripts.coupling import extract
    from scripts.nonlinear_clock import parasitics
    from scripts.clock_tree import watchdog
    from scripts.jlcpcb import routing
    traces = routing()
    board = pcbnew.LoadBoard(str(PCB))
    for name, mm, lo, hi, land, parallel, *_ in extract(board, {'XO', 'CLK_TAP'}):
        row = dict(mm=mm, min_width=lo, max_width=hi, land_mm2=land, parallel_mm=parallel)
        trace = traces[name]
        if abs(mm-float(trace['track_mm'])) > .002:
            raise ValueError('Stale clock length')
        pf = max(parasitics(row, int(trace['vias']), mode)[0] for mode in ('quiet', 'even', 'odd'))
        print(name, row, 'wiring pF', pf)
        if name == 'XO':
            print('Typical total pF', pf+6, 'input budget each with 1 pF probe', (15-pf-1)/2)
        else:
            print('Watchdog total pF', pf+3+2, 'RC, high and low ns', watchdog(27.52, pf+3))


def joined_gaps(rows):
    """Join adjacent uncovered spans around bends on one physical net and layer."""
    from scripts.clock_routes import branch
    edges = defaultdict(list)
    for row in rows:
        net = row['net'].split('/')[-1]
        if row['projection'] != 'gap' or not branch(net).startswith('CLK.'):
            continue
        a, b = [(float(row[f'x{i}_mm']), float(row[f'y{i}_mm'])) for i in (1, 2)]
        edges[net, row['layer']].append((a, b, float(row['track_mm'])))
    for (net, layer), sections in sorted(edges.items()):
        graph = defaultdict(set)
        for i, (a, b, _) in enumerate(sections):
            graph[a].add(i)
            graph[b].add(i)
        unseen = set(range(len(sections)))
        while unseen:
            pending = {next(iter(unseen))}
            length, points = 0., set()
            while pending:
                i = pending.pop()
                unseen.remove(i)
                a, b, mm = sections[i]
                points.update((a, b))
                length += mm
                pending.update((graph[a] | graph[b]) & unseen)
            yield net, layer, round(length, 5), min(points), max(points)


if __name__ == '__main__':
    from scripts.jlcpcb import OUT as review, write
    clock_inputs()
    OUT.mkdir(exist_ok=True)
    write(OUT/'joined-gaps.csv', ['net', 'layer', 'connected_mm', 'first_xy', 'last_xy'],
          joined_gaps(read(review/'all-plane-spans.csv')))
