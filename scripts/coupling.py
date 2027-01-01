"""Extract same-layer parallel exposure and signal land area from the board."""
from collections import Counter, defaultdict
from math import hypot
from scripts.clock_routes import branch
from scripts.jlcpcb import PCB, write


TARGETS = {"CIIN#", "DS#", "WE#", "FLASH_WE#", "FBUS#", "FLASH_OE#",
           *("D"+str(i) for i in range(24, 27)), *("FD"+str(i) for i in range(8)),
           *("MA"+str(i) for i in range(11)), *("CLK."+str(i) for i in range(8))}


def key(net):
    return 'CLK.3' if net == '/CPU/CLK.3S' else branch(net).split('/')[-1]


def parallel(a, b):
    """Projected overlap and copper-edge gap of parallel tracks, in mm."""
    x, y, u, v, w = a
    dx, dy = u-x, v-y
    h, k, m, n, t = b
    if abs(dx*(n-k)-dy*(m-h)) > 1e-6:
        return 0., 0.
    length = hypot(dx, dy)
    gap = abs((h-x)*dy-(k-y)*dx)/length-(w+t)/2
    ends = sorted(((px-x)*dx+(py-y)*dy)/length for px, py in ((h, k), (m, n)))
    return max(0., min(length, ends[1])-max(0., ends[0])), gap


def extract(board, targets=TARGETS):
    import pcbnew as k
    layers = defaultdict(list)
    lengths, area, widths = Counter(), Counter(), defaultdict(set)
    pairs = Counter()
    for t in board.GetTracks():
        if isinstance(t, k.PCB_VIA):
            continue
        name = key(t.GetNetname())
        width = k.ToMM(t.GetWidth())
        lines = layers[t.GetLayer()]
        lines.append((name, (*k.ToMM(t.GetStart()), *k.ToMM(t.GetEnd()), width)))
        if name in targets:
            lengths[name] += k.ToMM(t.GetLength())
            widths[name].add(width)
    for p in board.GetPads():
        if p.GetNumber():
            w, h = k.ToMM(p.GetSize())
            area[key(p.GetNetname())] += w*h
    for lines in layers.values():
        for net, line in lines:
            if net not in targets:
                continue
            for other, neighbour in lines:
                if net == other:
                    continue
                overlap, gap = parallel(line, neighbour)
                if overlap > 1e-6 and gap <= .300001:
                    pairs[net, other] += overlap
    if lengths.keys() != targets:
        raise ValueError(targets - lengths.keys())
    for net in sorted(targets):
        near = Counter({other: mm for (src, other), mm in pairs.items() if src == net})
        longest, run = near.most_common(1)[0] if near else ('', 0.)
        yield (net, round(lengths[net], 4), min(widths[net]), max(widths[net]),
               round(area[net], 5), round(sum(near.values()), 4), longest, round(run, 4))


if __name__ == "__main__":
    import pcbnew
    from pathlib import Path
    dest = Path("build/verification")
    dest.mkdir(parents=True, exist_ok=True)
    write(dest / "coupling.csv", ["net", "mm", "min_width", "max_width", "land_mm2",
                                  "parallel_mm", "neighbour", "longest_total_mm"],
          extract(pcbnew.LoadBoard(str(PCB))))
