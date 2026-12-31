"""Exhaust every binary receiver load vector at the largest sampled skew corner."""
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from scripts.clock_mesh import DEST, FIELDS, LEAVES, Model, acceptable, evaluate, mesh, read, write


def endpoints(mask):
    return [cap if mask & (1 << i) else 0 for i, (_, _, cap, _) in enumerate(LEAVES)]


def batch(args):
    path, start = args
    model = Model(path)
    rows = []
    for mask in range(start, start+1024):
        net = mesh(model, endpoints(mask), 0)
        result = evaluate(net, 'fast', False, 3.465, .0025)
        rows.append((f'{mask:04x}', 0, 'fast', False, 3.465, *result))
    return rows


def main(folder):
    path = DEST/'endpoints.csv'
    DEST.mkdir(parents=True, exist_ok=True)
    jobs = [(folder/'cdclvc1112.ibs', i) for i in range(0, 2**len(LEAVES), 1024)]
    with ProcessPoolExecutor(max_workers=4) as pool:
        write(path, FIELDS, (r for rows in pool.map(batch, jobs) for r in rows))
    rows = read(path)
    bad = [r for r in rows if not acceptable(r)]
    print(len(rows), 'cases', len(bad), 'fail')
    for key in ('skew_ns', 'edge_ns', 'excursion_V', 'lead_mA'):
        worst = max(rows, key=lambda r: float(r[key]))
        print(key, worst[key], worst['pattern'])
    if bad:
        raise SystemExit('HOLD: endpoint failures')


if __name__ == '__main__':
    import sys
    main(Path(sys.argv[1]))
