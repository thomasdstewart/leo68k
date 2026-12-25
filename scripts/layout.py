"""Extract placement and copper checks from the routed KiCad board."""
from collections import Counter
import csv
import math
import xml.etree.ElementTree as ET
from pathlib import Path

import pcbnew as k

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


def reports(board):
    footprints = {f.GetReference(): f for f in board.GetFootprints()}
    with (OUT / "spans.csv").open("w") as f:
        writer = csv.writer(f)
        writer.writerow(["net", "pads", "tree_mm", "trace_pF_at_0.12_per_mm", "budget_pF"])
        for name in ("CLK.0", "CLK.1", "CLK.2", "CLK.3", "D24", "D25"):
            points = [location(p) for p in board.GetPads() if p.GetNetname() == name]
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
        for number in [*range(10, 20), *range(101, 201)]:
            ref = "U1" if number < 20 else f"U{number}"
            pin = cpu[number - 10] if number < 20 else supplies[ref]
            source = footprints[ref].FindPadByNumber(pin)
            cap = footprints[f"C{number}"]
            pad = cap.FindPadByNumber("1")
            if source.GetNetname() != pad.GetNetname():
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
