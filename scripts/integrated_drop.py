"""Sheet-only DC sensitivity on the filled D inlet planes at 70 °C."""

import numpy as np
import pcbnew as k
from PIL import Image, ImageDraw
from scipy.ndimage import label
from scipy.sparse import coo_matrix
from scipy.sparse.linalg import spsolve

from scripts.distribution import INNER
from scripts.integrated import OUT
from scripts.jlcpcb import write


def plane(zone, scale):
    poly = zone.GetFilledPolysList(k.In2_Cu).CloneDropTriangulation()
    poly.Unfracture()
    image = Image.new("L", (150*scale*4, 20*scale*4))
    pen = ImageDraw.Draw(image)

    def paint(loop, level):
        points = [k.ToMM(loop.CPoint(i)) for i in range(loop.PointCount())]
        pen.polygon([((x-50)*4*scale, (y-20)*4*scale) for x, y in points], level)

    for i in range(poly.OutlineCount()):
        paint(poly.Outline(i), 255)
        for j in range(poly.HoleCount(i)):
            paint(poly.Hole(i, j), 0)
    cells = np.asarray(image.resize((150*scale, 20*scale), Image.Resampling.BOX)) >= 128
    regions, _ = label(cells)
    return regions == np.bincount(regions[cells]).argmax()


def resistance(mask, scale, feed, sink):
    # One square between neighbouring cell centres. Equipotential via banks.
    y, x = np.where(mask)
    index = np.full(mask.shape, -1)
    index[y, x] = np.arange(len(x))
    edges = []
    for a, b in ((index[:-1], index[1:]), (index[:, :-1], index[:, 1:])):
        live = (a >= 0) & (b >= 0)
        edges.append((a[live], b[live]))
    i, j = (np.concatenate(e) for e in zip(*edges))
    lap = coo_matrix((-np.ones(2*len(i)), (np.r_[i, j], np.r_[j, i])),
                     shape=(len(x), len(x))).tocsr()
    lap.setdiag(-lap.sum(axis=1).A1)

    def contacts(points):
        if not points:
            raise ValueError("Missing via bank")
        bank = np.zeros(len(x), dtype=bool)
        for u, v in points:
            at = (x+.5-u*scale)**2 + (y+.5-v*scale)**2 <= (.2*scale)**2
            if not at.any():
                raise ValueError(f"Contact outside live copper at {u}, {v}")
            bank |= at
        return bank

    source, load = contacts(feed), contacts(sink)
    free = ~(source | load)
    voltage = source.astype(float)
    voltage[free] = spsolve(lap[free][:, free], -(lap @ voltage)[free])
    current = lap @ voltage
    assert abs(current[source].sum() + current[load].sum()) < 1e-7
    return INNER / current[source].sum()


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    board = k.LoadBoard("hardware/leo68k.kicad_pcb")
    rows = []
    for name, left, right in (("PD20", (29, 35), (59, 60)), ("IN20", (60, 61), (138, 144))):
        net = "/Supply/" + name
        zone, = [z for z in board.Zones() if z.GetNetname() == net]
        sites = [k.ToMM(t.GetPosition()) for t in board.GetTracks()
                 if isinstance(t, k.PCB_VIA) and t.GetNetname() == net]
        banks = [[(x-50, y-20) for x, y in sites if lo < x-50 < hi] for lo, hi in (left, right)]
        for scale in (6, 10):
            r = resistance(plane(zone, scale), scale, *banks)
            rows.append([name, scale, len(banks[0]), len(banks[1]), round(r, 4),
                         round(r*2.39, 4), round(r*3, 4)])
    write(OUT/"inlet.csv", ["net", "cells_per_mm", "feed", "load", "mOhm",
                            "mV_at_2.39A", "mV_at_3A"], rows)
    print(rows)


if __name__ == "__main__":
    main()
