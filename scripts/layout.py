"""Extract placement and copper checks from the routed KiCad board."""
from collections import Counter
import csv
from itertools import groupby
import math
import xml.etree.ElementTree as ET
from pathlib import Path

import pcbnew as k

from scripts.clock_routes import branch, SECTIONS

OUT = Path("build/review/layout")
PCB = "hardware/leo68k.kicad_pcb"


def location(pad):
    return k.ToMM(pad.GetX()), k.ToMM(pad.GetY())


def tree_length(points):
    """Length of a minimum spanning tree using rectilinear pad-centre distances."""
    connected = [points[0]]
    remaining = set(points[1:])
    length = 0
    while remaining:
        cost, point = min(
            (abs(x - u) + abs(y - v), (x, y))
            for x, y in remaining for u, v in connected
        )
        length += cost
        remaining.remove(point)
        connected.append(point)
    return length


def plane_coverage(board, review=None):
    """Sample critical nets for layout, or the whole board for a local DFM review."""
    dest = OUT if review is None else review
    prefix = "" if review is None else "all-"
    nets = {*SECTIONS, "D24", "D25",
            "/IO/DM", "/IO/DP", "/IO/USB_DM", "/IO/USB_DP"}
    reference = {k.F_Cu: k.In1_Cu, k.B_Cu: k.In2_Cu}
    if review is not None:
        reference[k.In2_Cu] = k.In1_Cu
    zones = {layer: [z for z in board.Zones() if z.IsOnLayer(layer)
                     and not z.GetIsRuleArea()] for layer in reference.values()}
    for layer, fills in zones.items():
        expected = {"GND"} if layer == k.In1_Cu else {"VCC", "3V3", "/Supply/PD20", "/Supply/IN20"}
        if {z.GetNetname() for z in fills if z.IsFilled()} != expected:
            raise ValueError(f"Check filled zones on {board.GetLayerName(layer)}")
    totals = Counter()
    spans = []
    for track in board.GetTracks():
        net, layer = track.GetNetname(), track.GetLayer()
        if review is None:
            net = branch(net)
        if isinstance(track, k.PCB_VIA) or (review is None and net not in nets):
            continue
        length = k.ToMM(track.GetLength())
        side = board.GetLayerName(layer)
        if layer not in reference:
            totals[net, side, "inner"] += length
            continue
        if isinstance(track, k.PCB_ARC):
            raise ValueError(f"Curved trace on {net} requires arc sampling")
        a, b = track.GetStart(), track.GetEnd()
        step = 0.1 if branch(net) in nets else 0.25
        bins = max(1, math.ceil(length / step))
        plane = reference[layer]
        samples = []
        for i in range(bins):
            t = (i + 0.5) / bins
            p = k.VECTOR2I(round(a.x + t * (b.x - a.x)), round(a.y + t * (b.y - a.y)))
            fill = next((z.GetNetname() for z in zones[plane] if z.HitTestFilledArea(plane, p)), "gap")
            samples.append(fill)
        # Keep individual spans for inspection. Never merge across a turn or branch.
        start = 0
        for fill, group in groupby(samples):
            count = len(list(group))
            mm = length * count / bins
            totals[net, side, fill] += mm
            ends = [round(k.ToMM(u) + k.ToMM(v - u) * i / bins, 4)
                    for i in (start, start + count) for u, v in ((a.x, b.x), (a.y, b.y))]
            spans.append([net, side, fill, round(mm, 6), *ends])
            start += count
    with (dest / f"{prefix}plane-spans.csv").open("w") as f:
        writer = csv.writer(f)
        writer.writerow(["net", "layer", "projection", "track_mm", "x1_mm", "y1_mm", "x2_mm", "y2_mm"])
        writer.writerows(sorted(spans))
    with (dest / f"{prefix}planes.csv").open("w") as f:
        writer = csv.writer(f)
        writer.writerow(["net", "layer", "projection", "track_mm"])
        for key, length in sorted(totals.items()):
            writer.writerow([*key, round(length, 4)])


def supply_paths(board, dest):
    """Reachability from actual supply via banks, ignoring surface bridges."""
    paths = []
    summary = {}
    # Absolute mm. The separate 3V3 zones form a single electrical net.
    banks = {"GND": [(78.8, 28.6), (85.2, 28.6)], "VCC": [(189, 35.08), (193.35, 35.08)],
             "3V3": [(215.65, 30.2)], "/Supply/IN20": [(110.35, 27.4)],
             "/Supply/PD20": [(79.6, 28.4), (84.4, 28.4)]}
    for net, bank in banks.items():
        zones = [z for z in board.Zones() if z.GetNetname() == net and not z.GetIsRuleArea()]
        pins = [k.VECTOR2I_MM(x, y) for x, y in bank]
        vias = [v.GetPosition() for v in board.GetTracks()
                if isinstance(v, k.PCB_VIA) and v.GetNetname() == net]
        if not zones or any(p not in vias for p in pins):
            raise ValueError(f"Check inlet and supply taps on {net}")
        for width in (.20, .50):
            # Undo KiCad's zero-width cuts joining clearance holes to the perimeter.
            shape = k.SHAPE_POLY_SET()
            for zone in zones:
                piece = zone.GetFilledPolysList(zone.GetLayer()).CloneDropTriangulation()
                piece.Unfracture()
                shape.BooleanAdd(piece)
            shape.Deflate(k.FromMM(width / 2), k.CORNER_STRATEGY_ROUND_ALL_CORNERS, 5000)
            shape.BuildBBoxCaches()
            sources = [i for i in range(shape.OutlineCount())
                       if any(shape.Contains(p, i, 0, True) for p in pins)]
            count = 0
            for via in vias:
                connected = any(shape.Contains(via, i, 0, True) for i in sources)
                paths.append((net, width, *k.ToMM(via), int(connected)))
                count += connected
            summary[f"{net}_{width:.2f}mm"] = count
    with (dest / "supply-paths.csv").open("w") as stream:
        writer = csv.writer(stream)
        writer.writerow(["rail", "width_mm", "via_x_mm", "via_y_mm", "to_source_bank"])
        writer.writerows(sorted(paths))
    return summary


def transitions(board, dest):
    """Geometric candidates only. A nearby ground via cannot bridge two rails."""
    vias = [v for v in board.GetTracks() if isinstance(v, k.PCB_VIA)]
    grounds = [location(v) for v in vias if v.GetNetname() == "GND"]
    caps = {"VCC": [], "3V3": []}
    for fp in board.GetFootprints():
        if not fp.GetReference().startswith("C"):
            continue
        pads = {p.GetNetname(): location(p) for p in fp.Pads()}
        for rail in caps:
            if rail in pads and "GND" in pads:
                caps[rail].append((fp.GetReference(), pads[rail], pads["GND"]))
    rows = []
    for via in vias:
        net = via.GetNetname()
        if net in ("VCC", "3V3", "AUX", "GND", "/IO/1V1"):
            continue
        point = location(via)
        ground = min(math.dist(point, g) for g in grounds)
        row = [net, *point, round(ground, 3)]
        for candidates in caps.values():
            # Minimise the distance to the farther of the capacitor's two pads.
            radius, ref = min((max(math.dist(point, a), math.dist(point, b)), ref)
                              for ref, a, b in candidates)
            row.extend((ref, round(radius, 3)))
        rows.append(row)
    with (dest / "transitions.csv").open("w") as stream:
        writer = csv.writer(stream)
        writer.writerow(["net", "x_mm", "y_mm", "gnd_via_mm", "VCC_cap", "VCC_radius_mm",
                         "3V3_cap", "3V3_radius_mm"])
        writer.writerows(sorted(rows))


def usb_pair(board):
    """Estimate the longest parallel vertical section past the series resistors."""
    lengths = Counter()
    runs = {"USB_DM": [], "USB_DP": []}
    widths = set()
    links = {}
    for track in board.GetTracks():
        signal = track.GetNetname().removeprefix("/IO/")
        if signal not in ("DM", "DP", "USB_DM", "USB_DP"):
            continue
        if isinstance(track, (k.PCB_VIA, k.PCB_ARC)) or track.GetLayer() != k.F_Cu:
            raise ValueError("Check USB routing layer and shape")
        widths.add(k.ToMM(track.GetWidth()))
        lengths[signal] += k.ToMM(track.GetLength())
        x, y = k.ToMM(track.GetStart())
        u, v = k.ToMM(track.GetEnd())
        if signal in runs:
            for a, b in (((x, y), (u, v)), ((u, v), (x, y))):
                links.setdefault((signal, a), []).append((b, k.ToMM(track.GetLength())))
        if signal in runs and x == u:
            runs[signal].append((x, min(y, v), max(y, v)))
    if len(widths) != 1 or len(lengths) != 4:
        raise ValueError("Check USB widths and series connections")
    width, = widths
    # Merge collinear segments split at D1 and D2.
    for net, segments in runs.items():
        merged = []
        for x, start, end in sorted(segments):
            if merged and (x, start) == (merged[-1][0], merged[-1][2]):
                start = merged.pop()[1]
            merged.append((x, start, end))
        runs[net] = merged
    parallel, gap = max((min(b, d) - max(a, c), abs(x - u) - width)
                        for x, a, b in runs["USB_DM"] for u, c, d in runs["USB_DP"])
    if parallel <= 0 or gap <= 0:
        raise ValueError("Check USB parallel section")
    # Bare microstrip approximation for the proposed 0.0994 mm outer dielectric. No mask, pads or etch bias.
    h, t, er = .0994, .035, 4.1
    z0 = 87 / math.sqrt(er + 1.41) * math.log(5.98 * h / (.8 * width + t))
    zdiff = 2 * z0 * (1 - .48 * math.exp(-.96 * gap / h))
    dm, dp = (lengths[s] + lengths["USB_" + s] for s in ("DM", "DP"))
    def path(line, resistor, pin):
        def centre(ref, number):
            return k.ToMM(board.FindFootprintByReference(ref).FindPadByNumber(number).GetPosition())

        target = centre("J4", pin)
        pending = [(centre(resistor, "2"), lengths[line])]
        seen = set()
        while pending:
            point, length = pending.pop()
            if point == target:
                return round(length, 4)
            if point in seen:
                continue
            seen.add(point)
            pending.extend((other, length + span) for other, span in links["USB_" + line, point])
        raise ValueError(f"No continuous {line} path to J4.{pin}")

    contacts = {side + "_mm": (path("DM", "R46", side + "7"), path("DP", "R47", side + "6"))
                for side in ("A", "B")}
    return dict(**contacts, dm_mm=round(dm, 4), dp_mm=round(dp, 4), mismatch_mm=round(abs(dm - dp), 4),
                parallel_mm=round(parallel, 4), gap_mm=round(gap, 4), width_mm=width,
                nominal_ohms=round(zdiff, 2))


def probe_map(board):
    """Report each pad from the side a technician sees, top edge up."""
    edges = k.SHAPE_POLY_SET()
    if not board.GetBoardPolygonOutlines(edges):
        raise ValueError("Invalid board outline")
    outline = edges.BBox()
    pads = [f for f in board.GetFootprints() if f.GetReference().startswith("TP")]
    with (OUT / "test-points.csv").open("w") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(["ref", "signal", "net", "side", "from_left_mm", "from_top_mm"])
        for fp in sorted(pads, key=lambda p: int(p.GetReference()[2:])):
            pad, = fp.Pads()
            x = outline.GetRight() - pad.GetX() if fp.IsFlipped() else pad.GetX() - outline.GetLeft()
            writer.writerow([fp.GetReference(), fp.GetValue(), pad.GetNetname(),
                             "back" if fp.IsFlipped() else "front",
                             round(k.ToMM(x), 3), round(k.ToMM(pad.GetY() - outline.GetTop()), 3)])


def reports(board):
    from scripts.pair_route import extract
    extract(board)
    probe_map(board)
    plane_coverage(board)
    footprints = {f.GetReference(): f for f in board.GetFootprints()}
    with (OUT / "spans.csv").open("w") as f:
        writer = csv.writer(f)
        writer.writerow(["net", "pads", "tree_mm", "trace_pF_at_0.12_per_mm", "budget_pF"])
        for name in (*SECTIONS, "D24", "D25"):
            points = [location(p) for p in board.GetPads() if branch(p.GetNetname()) == name]
            length = tree_length(points)
            writer.writerow([name, len(points), round(length, 3), round(length * 0.12, 3),
                             5 if name.startswith("CLK") else 4])

    # Identify supply *pins*, since many logic inputs are also tied to VCC.
    supplies = {p.get("ref"): p.get("pin")
                for p in ET.parse(OUT.parent / "netlist.xml").findall("nets/net/node")
                if p.get("pinfunction") in ("VCC", "VDD") and p.get("pintype") == "power_in"}
    with (OUT / "bypass.csv").open("w") as f:
        writer = csv.writer(f)
        writer.writerow(["device", "supply_pad", "capacitor", "centre_distance_mm", "cap_layer"])
        cpu = "C6 D4 D10 F2 F11 H3 H11 K4 K10 L6".split()
        pairs = [("U1", pin, number) for number, pin in enumerate(cpu, 10)]
        pairs.append(("U3", "32", 25))
        pairs.extend((f"U{n}", supplies[f"U{n}"], n) for n in range(101, 209))
        for ref, pin, number in pairs:
            source = footprints[ref].FindPadByNumber(pin)
            cap = footprints[f"C{number}"]
            pad = cap.FindPadByNumber("1")
            if source.GetNetname() != pad.GetNetname() or cap.FindPadByNumber("2").GetNetname() != "GND":
                raise ValueError(f"{ref}.{pin} and C{number}.1 disagree")
            distance = math.dist(location(source), location(pad))
            writer.writerow([ref, pin, cap.GetReference(), round(distance, 3), cap.GetLayerName()])
    length, vias = Counter(), Counter()
    for item in board.GetTracks():
        net = item.GetNetname()
        if isinstance(item, k.PCB_VIA):
            vias[net] += 1
        else:
            length[net] += k.ToMM(item.GetLength())
    with (OUT / "routing.csv").open("w") as f:
        writer = csv.writer(f)
        writer.writerow(["net", "track_mm", "vias", "trace_pF", "barrel_and_track_ps", "ACT_delay_ns"])
        for name in sorted(length.keys() | vias.keys()):
            mm = length[name]
            pf = mm * 0.12
            flight = (mm + 1.6 * vias[name]) * 6
            delay = ""
            if name.startswith("/DRAM/MA") or name == "/DRAM/WE#":
                load = 127 if name.endswith("WE#") else 95
                delay = round(10 + (load + pf - 50) * 4.45 / 24, 3)
            writer.writerow([name, round(mm, 3), vias[name], round(pf, 3), round(flight, 2), delay])
    opens = board.GetConnectivity().GetUnconnectedCount(False)
    print(f"Board connectivity: {sum(vias.values())} vias, {opens} unconnected")
    if opens:
        raise ValueError("Incomplete board connectivity")


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    reports(k.LoadBoard(PCB))
