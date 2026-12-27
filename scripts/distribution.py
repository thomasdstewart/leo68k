"""Step 14G. DC sheet sensitivity on filled revision C planes, in mm, A and mV."""
from collections import defaultdict
from math import pi
from xml.etree import ElementTree

import pcbnew as k

from scripts.jlcpcb import PCB, REVIEW, write
from scripts.layout import location

# mΩ per square at 70 C. Finished copper and barrel plating need vendor confirmation.
RHO = 1.72e-5 * (1 + .00393 * 50) * 1000
OUTER = RHO / .035
INNER = RHO / .035
BARREL = RHO * 1.6 / (pi * .15 * .020)


def aux_paths(board):
    """Trace the clock feed by actual segment endpoints. Charge both full vias."""
    from heapq import heappop, heappush

    graph = defaultdict(list)
    for t in board.GetTracks():
        if t.GetNetname() != "AUX":
            continue
        if isinstance(t, k.PCB_VIA):
            a, b = [(layer, *t.GetPosition()) for layer in (k.F_Cu, k.B_Cu)]
            length, resistance = 0, BARREL
        else:
            a = (t.GetLayer(), *t.GetStart())
            b = (t.GetLayer(), *t.GetEnd())
            length = k.ToMM(t.GetLength())
            resistance = OUTER * length / k.ToMM(t.GetWidth())
        for start, end in ((a, b), (b, a)):
            graph[start].append((end, resistance, length))

    def contact(ref, pin):
        pad = board.FindFootprintByReference(ref).FindPadByNumber(pin)
        return [v for v in graph if v[0] == k.F_Cu and pad.HitTest(k.VECTOR2I(*v[1:]))]

    pending = [(0., 0., v) for v in contact("J1", "7")]
    seen = {}
    while pending:
        r, length, v = heappop(pending)
        if v in seen:
            continue
        seen[v] = r, length
        for other, dr, dl in graph[v]:
            heappush(pending, (r + dr, length + dl, other))
    return {ref: min(seen[v] for v in contact(ref, pin) if v in seen)
            for ref, pin in (("X1", "4"), ("U2", "6"))}


def loads(board):
    """Stress the common return with simultaneous rail limits, in amperes."""
    pins = defaultdict(list)
    for net in ElementTree.parse(REVIEW / "netlist.xml").findall("nets/net"):
        for node in net.findall("node"):
            ref = node.get("ref")
            if node.get("pintype") == "power_in" or ref.startswith("J"):
                p = board.FindFootprintByReference(ref).FindPadByNumber(node.get("pin"))
                pins[net.get("name"), ref].append(location(p))
    taps = defaultdict(list)
    # Use equal sharing across each package's power pins. Separate flash VDD from WE#.
    pins["VCC", "U3"] = [location(board.FindFootprintByReference("U3").FindPadByNumber("32"))]
    for rail, fixed, total in (("VCC", {"U1": .548, "U3": .025, "J2": 1.048}, 5.3),
                               ("3V3", {"U4": .600, "J5": .250, "J6": .600, "J7": .010}, 2.2)):
        others = [r for s, r in pins if s == rail and r.startswith("U") and r not in fixed]
        # Put the 3V3 startup and reserve near U4. Share excess VCC over the logic.
        if rail == "3V3":
            fixed["U4"] += total - sum(fixed.values()) - .025 * len(others)
        share = (total - sum(fixed.values())) / len(others)
        for ref, amps in (fixed | dict.fromkeys(others, share)).items():
            for net in (rail, "GND"):
                points = pins[net, ref]
                if not points:
                    raise ValueError(f"No {net} terminal for {ref}")
                for point in points:
                    taps[net].append((ref, point, amps / len(points)))
    # Concentrate all AUX current at the far end. Include the X1 return as a probe.
    for ref, a in (("U2", .1168), ("X1", 0)):
        point = {"U2": (159.6, 112.4), "X1": (163, 106.8)}[ref]
        taps["GND"].append((ref, point, a))
    return taps


def mesh(zone, resolution):
    """Rasterise the *filled* plane with every clearance hole at 4x supersampling."""
    import numpy as np
    from PIL import Image, ImageDraw

    poly = zone.GetFilledPolysList(zone.GetLayer()).CloneDropTriangulation()
    poly.Unfracture()
    if poly.OutlineCount() != 1:
        raise ValueError("Check isolated plane islands")
    scale = resolution * 4
    image = Image.new("L", (200 * scale, 135 * scale))
    draw = ImageDraw.Draw(image)

    def paint(line, value):
        pts = [k.ToMM(line.CPoint(i)) for i in range(line.PointCount())]
        draw.polygon([((x-60)*scale, (y-50)*scale) for x, y in pts], value)

    paint(poly.Outline(0), 255)
    for j in range(poly.HoleCount(0)):
        paint(poly.Hole(0, j), 0)
    return np.asarray(image.resize((200*resolution, 135*resolution), Image.Resampling.BOX)) >= 128


def bridge(board):
    """Extract the VCC bypass across the 3V3 strip. Reject changes to its topology."""
    vias = []
    feed = 0
    for t in board.GetTracks():
        if t.GetNetname() != "VCC":
            continue
        if isinstance(t, k.PCB_VIA):
            if 191 <= location(t)[0] <= 197 and location(t)[1] in (65, 76.8):
                vias.append(location(t))
        elif t.GetLayer() == k.B_Cu and k.ToMM(t.GetWidth()) >= 2.6:
            if k.ToMM(t.GetWidth()) == 7:
                start, end = k.ToMM(t.GetStart()), k.ToMM(t.GetEnd())
                if tuple(start) != (194, 54.4) or tuple(end) != (194, 76.8):
                    raise ValueError("Check VCC bridge endpoints")
                feed += (65 - start[1]) / 7
            else:
                feed += t.GetLength() / t.GetWidth()
    if sorted(vias) != [(x, y) for x in range(191, 198) for y in (65, 76.8)] or not 6 < feed < 7:
        raise ValueError("Review VCC bridge before solving")
    return vias, OUTER * feed


def solve(mask, resolution, sources, taps, strap=None):
    """Four-neighbour resistor mesh. Ground all inlet contacts at the same potential."""
    import numpy as np
    from scipy.ndimage import label
    from scipy.sparse import coo_matrix
    from scipy.sparse.linalg import spsolve
    from scipy.spatial import cKDTree

    regions, _ = label(mask)
    region = np.bincount(regions[mask]).argmax()
    live = regions == region
    y, x = np.where(live)
    centres = np.column_stack((x, y)) + .5
    index = np.full(mask.shape, -1, dtype=int)
    index[live] = np.arange(len(x))
    tree = cKDTree(centres)

    def grid(pt):
        return (np.asarray(pt) - [60, 50]) * resolution

    inlet = np.zeros(len(x), dtype=bool)
    for p in sources:
        inlet[tree.query_ball_point(grid(p), .7*resolution)] = True
    pairs = []
    for a, b in ((index[1:], index[:-1]), (index[:, 1:], index[:, :-1])):
        connected = (a >= 0) & (b >= 0)
        pairs.append((a[connected], b[connected]))
    i, j = (np.concatenate(v) for v in zip(*pairs))
    # Discrete Laplacian, diagonal degree and one negative conductance per neighbour.
    laplace = coo_matrix((-np.ones(2*len(i)), (np.r_[i,j], np.r_[j,i])), shape=(len(x), len(x))).tocsr()
    if strap:
        from scipy.sparse import block_diag
        # Two equipotential rows linked by 7 mm wide back copper. Include
        # 0.15 mm of barrel between B and In2. Source from J1.1 at zero.
        vias, feed = strap
        n = len(x)
        laplace = block_diag((laplace, np.zeros((3, 3))), format="lil")
        for a, b, resistance in [(n, n+1, feed), (n+1, n+2, OUTER * 11.8 / 7)]:
            laplace[a, b] = laplace[b, a] = -INNER / resistance
        for pt in vias:
            a = tree.query(grid(pt))[1]
            b = n + (1 if pt[1] == 65 else 2)
            laplace[a, b] = laplace[b, a] = -INNER / (BARREL * .15 / 1.6)
        inlet = np.r_[inlet, True, False, False]
        laplace = laplace.tocsr()
    laplace.setdiag(-laplace.sum(axis=1).A1)
    amps = np.zeros(len(inlet))
    mapping = []
    for ref, pt, load in taps:
        delta, n = tree.query(grid(pt))
        amps[n] += load
        mapping.append((ref, pt, load, delta / resolution, n))
    mv = np.zeros(len(inlet))
    mv[~inlet] = spsolve(laplace[~inlet][:, ~inlet], amps[~inlet]*INNER)
    if not np.all(np.isfinite(mv)) or abs((laplace @ mv)[inlet].sum()/INNER + amps[~inlet].sum()) > 1e-6:
        raise ValueError("Plane current balance failed")
    return [(ref, *pt, a, d, mv[n]) for ref, pt, a, d, n in mapping], amps @ mv


def main():
    board = k.LoadBoard(str(PCB))
    directory = REVIEW.parent / "verification"
    directory.mkdir(exist_ok=True)
    paths = aux_paths(board)
    taps = loads(board)
    rows, loops = [], []
    for resolution in (4, 6):
        for zone in board.Zones():
            if zone.GetIsRuleArea():
                continue
            rail = zone.GetNetname()
            contacts = [location(p) for p in board.FindFootprintByReference("J1").Pads()
                        if p.GetNetname() == rail]
            results, loss = solve(mesh(zone, resolution), resolution, contacts, taps[rail],
                                  bridge(board) if rail == "VCC" else None)
            print(resolution, rail, "max mV", max(results, key=lambda row: row[-1]), "loss mW", loss, flush=True)
            rows.extend((resolution, rail, ref, x, y, round(a, 6), round(d, 4), round(v, 4), round(loss, 4))
                        for ref, x, y, a, d, v in results)
            if rail != "GND":
                continue
            for ref, (r, length) in paths.items():
                ground, = [v for name, *_, v in results if name == ref]
                # Both local return tracks are <=1 mm of 0.25 mm trace plus one via.
                for amps in (.100, .1168):
                    drop = amps * (r + OUTER * 4 + BARREL) + ground
                    loops.append((resolution, ref, amps, round(length, 4), round(r, 4),
                                  round(ground, 4), round(drop, 4), round(20-drop, 4)))
                    print("AUX", loops[-1], flush=True)
    write(directory / "plane-dc.csv", ["cells_per_mm", "rail", "ref", "x", "y", "A", "snap_mm",
                                       "plane_mV", "plane_loss_mW"], rows)
    write(directory / "aux.csv", ["cells_per_mm", "ref", "A", "track_mm", "feed_mohm", "ground_mV",
                                  "loop_mV", "spare_mV"], loops)


if __name__ == "__main__":
    main()
