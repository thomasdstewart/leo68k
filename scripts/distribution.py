"""DC sheet sensitivity on filled Revision E planes, in mm, A and mV."""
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


def aux_paths(board, source=("U303", "5")):
    """Trace the clock feed by actual segment endpoints. Charge both full vias."""
    from heapq import heappop, heappush

    graph = defaultdict(list)
    vias = [v.GetPosition() for v in board.GetTracks()
            if isinstance(v, k.PCB_VIA) and v.GetNetname() == "AUX"]
    for t in board.GetTracks():
        if t.GetNetname() != "AUX":
            continue
        if isinstance(t, k.PCB_VIA):
            a, b = [(layer, *t.GetPosition()) for layer in (k.F_Cu, k.B_Cu)]
            length, resistance = 0, BARREL
        else:
            # A via can land in the middle of a straight segment (U6).
            a, b = t.GetStart(), t.GetEnd()
            points = [a, b]
            for v in vias:
                if (v-a).Cross(b-a) == 0 and (v-a).Dot(v-b) < 0:
                    points.append(v)
            points.sort(key=lambda v: (v-a).EuclideanNorm())
            for x, y in zip(points, points[1:]):
                length = k.ToMM((y-x).EuclideanNorm())
                resistance = OUTER * length / k.ToMM(t.GetWidth())
                u, v = (t.GetLayer(), *x), (t.GetLayer(), *y)
                graph[u].append((v, resistance, length))
                graph[v].append((u, resistance, length))
            continue
        for start, end in ((a, b), (b, a)):
            graph[start].append((end, resistance, length))

    def contact(ref, pin):
        pad = board.FindFootprintByReference(ref).FindPadByNumber(pin)
        return [v for v in graph if v[0] == k.F_Cu and pad.HitTest(k.VECTOR2I(*v[1:]))]

    # J1.7 remains a test tap. The load path branches before J1.
    hole = board.FindFootprintByReference("J1").FindPadByNumber("7")
    for a in contact("J1", "7"):
        for b in list(graph):
            if b[0] == k.B_Cu and hole.HitTest(k.VECTOR2I(*b[1:])):
                graph[b].append((a, BARREL, 0))
    pending = [(0., 0., v) for v in contact(*source)]
    seen = {}
    while pending:
        r, length, v = heappop(pending)
        if v in seen:
            continue
        seen[v] = r, length
        for other, dr, dl in graph[v]:
            heappush(pending, (r + dr, length + dl, other))
    return {ref: min(seen[v] for v in contact(ref, pin) if v in seen)
            for ref, pin in (("X1", "4"), ("U2", "6"), ("U6", "6"))}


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
    for rail, fixed, total in (("VCC", {"U1": .548, "U3": .035, "J2": 1.048}, 5.3),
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
    # Use actual supply/return pads as sheet taps, with the separate
    # short trace and via allowance below. Moving the board moves the taps.
    for ref, pin, net, tag, amps in (
        ("U2", "4", "GND", "U2", .0593), ("U6", "4", "GND", "U6", .0593), ("X1", "2", "GND", "X1", 0),
        ("R328", "1", "3V3", "IO_UV", 0), ("R329", "2", "GND", "IO_UV", 0),
        ("R332", "1", "VCC", "UV5", 0), ("R333", "2", "GND", "UV5", 0),
        ("R35", "1", "3V3", "AVREG_IN", 0), ("C28", "2", "GND", "AVREG_IN", 0),
    ):
        pad = board.FindFootprintByReference(ref).FindPadByNumber(pin)
        if pad.GetNetname() != net:
            raise ValueError(f"Check sheet tap {ref}.{pin}")
        taps[net].append((tag, location(pad), amps))
    return taps


def mesh(zones, resolution):
    """Rasterise the *filled* plane with every clearance hole at 4x supersampling."""
    import numpy as np
    from PIL import Image, ImageDraw

    poly = k.SHAPE_POLY_SET()
    for zone in zones:
        piece = zone.GetFilledPolysList(zone.GetLayer()).CloneDropTriangulation()
        piece.Unfracture()
        poly.BooleanAdd(piece)
    if poly.OutlineCount() != 1:
        raise ValueError("Check isolated plane islands")
    scale = resolution * 4
    image = Image.new("L", (200 * scale, 155 * scale))
    draw = ImageDraw.Draw(image)

    def paint(line, value):
        pts = [k.ToMM(line.CPoint(i)) for i in range(line.PointCount())]
        draw.polygon([((x-60)*scale, (y-20)*scale) for x, y in pts], value)

    paint(poly.Outline(0), 255)
    for j in range(poly.HoleCount(0)):
        paint(poly.Hole(0, j), 0)
    return np.asarray(image.resize((200*resolution, 155*resolution), Image.Resampling.BOX)) >= 128


def bridge(board):
    """Extract the VCC bypass across the 3V3 strip. Reject changes to its topology."""
    vias = []
    feed = 0
    for t in board.GetTracks():
        if t.GetNetname() != "VCC":
            continue
        if isinstance(t, k.PCB_VIA):
            if 191 <= location(t)[0] <= 197 and location(t)[1] in (55, 66.8):
                vias.append(location(t))
        elif t.GetLayer() == k.B_Cu and k.ToMM(t.GetWidth()) >= 2.6:
            if k.ToMM(t.GetWidth()) == 7:
                start, end = k.ToMM(t.GetStart()), k.ToMM(t.GetEnd())
                if tuple(start) != (194, 44.4) or tuple(end) != (194, 66.8):
                    raise ValueError("Check VCC bridge endpoints")
                feed += (55 - start[1]) / 7
            else:
                feed += t.GetLength() / t.GetWidth()
    if sorted(vias) != [(x, y) for x in range(191, 198) for y in (55, 66.8)] or not 6 < feed < 7:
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
        return (np.asarray(pt) - [60, 20]) * resolution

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
        # 0.15 mm of barrel between B and In2. J1.1 is a tap, no longer a source.
        vias, feed, tap = strap
        n = len(x)
        laplace = block_diag((laplace, np.zeros((2, 2))), format="lil")
        for a, b, resistance in [(tree.query(grid(tap))[1], n, feed), (n, n+1, OUTER * 11.8 / 7)]:
            laplace[a, b] = laplace[b, a] = -INNER / resistance
        for pt in vias:
            a = tree.query(grid(pt))[1]
            b = n + (0 if pt[1] == 55 else 1)
            laplace[a, b] = laplace[b, a] = -INNER / (BARREL * .15 / 1.6)
        inlet = np.r_[inlet, False, False]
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
    # Approximate equipotential banks on the regulator outputs. This
    # sheet-only sensitivity omits the converter loops and surface losses.
    banks = {
        "VCC": [(x, y) for x in (189, 193.35) for y in (35.08, 35.715, 36.35)],
        "3V3": [(215.65, 30.2), (215.65, 30.95), (217.25, 32.7), (216.7, 32.15)],
        "GND": [(x, y) for x in (197, 199, 201, 203) for y in (24.8, 35.2)],
    }
    tap = location(board.FindFootprintByReference("J1").FindPadByNumber("1"))
    for resolution in (4, 6):
        for rail, contacts in banks.items():
            vias = {tuple(location(v)) for v in board.GetTracks()
                    if isinstance(v, k.PCB_VIA) and v.GetNetname() == rail}
            if not set(contacts) <= vias:
                raise ValueError(f"Check {rail} feed vias")
            zones = [z for z in board.Zones() if z.GetNetname() == rail and not z.GetIsRuleArea()]
            results, loss = solve(mesh(zones, resolution), resolution, contacts, taps[rail],
                                  (*bridge(board), tap) if rail == "VCC" else None)
            print(resolution, rail, "max mV", max(results, key=lambda row: row[-1]), "loss mW", loss, flush=True)
            rows.extend((resolution, rail, ref, x, y, round(a, 6), round(d, 4), round(v, 4), round(loss, 4))
                        for ref, x, y, a, d, v in results)
            if rail != "GND":
                continue
            for ref, (r, length) in paths.items():
                ground, = [v for name, *_, v in results if name == ref]
                # Both local return tracks are <=1 mm of 0.25 mm trace plus one via.
                for amps in (.100, .1168, .1186):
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
