"""Screen identical independent gates against the current placement."""
from collections import Counter, defaultdict
import csv
from itertools import combinations
from math import dist
from pathlib import Path

from scripts.dram import FUNCTION, combinational, read_packages
from scripts.southbridge import GATE_TYPES

POSITIONS = Path("build/review/layout/positions.csv")
# The simulation already knows which pins are outputs. Exclude parts with
# shared selects, direction, enables, clock or reset from simple gate packing.
SCALAR = {"00", "02", "04", "07", "08", "10", "14", "21", "27", "30", "32", "86", "260"}


def review():
    with POSITIONS.open() as stream:
        positions = {p["Ref"]: p for p in csv.DictReader(stream)}
    groups = defaultdict(dict)
    blocks = Counter()
    for block in ("dram", "refresh", "local", "interface", "reset"):
        for ref, part, pins in read_packages(block + ".csv"):
            pos = positions[ref]
            if pos["Val"] != part:
                raise ValueError(f"{ref}: placement disagrees with pin list")
            blocks[block] += 1
            kind = GATE_TYPES.get(part, FUNCTION.get(part))
            if kind not in SCALAR:
                continue
            # The actual logic values are immaterial to pin use.
            outputs = [net for net, _ in combinational(kind, pins, dict.fromkeys(pins, 0))]
            xy = (float(pos["PosX"]), float(pos["PosY"]))
            groups[part][ref] = (block, xy, pos["Side"], outputs)
    return positions, blocks, groups


def pairs(groups):
    for part, chips in groups.items():
        for a, b in combinations(chips, 2):
            block_a, xy_a, side_a, gates_a = chips[a]
            block_b, xy_b, side_b, gates_b = chips[b]
            if gates_a.count("NC") + gates_b.count("NC") >= len(gates_a):
                yield (part, a, b, block_a, block_b, round(dist(xy_a, xy_b), 2), side_a, side_b)


def main():
    positions, blocks, groups = review()
    print("U references:", sum(ref.startswith("U") for ref in positions))
    print("Pin lists:", dict(blocks))
    print("Part / used / available / spare output counts by package")
    for part, chips in sorted(groups.items()):
        spare = {ref: outputs.count("NC") for ref, (_, _, _, outputs) in chips.items()
                 if "NC" in outputs}
        total = sum(len(outputs) for _, _, _, outputs in chips.values())
        print(part, total - sum(spare.values()), total, spare)
    print("Pair fits by capacity only / blocks / separation (mm) / board faces")
    for row in pairs(groups):
        print(*row)


if __name__ == "__main__":
    main()
