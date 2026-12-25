"""Build the Step 11 placement study. Never write to the production board."""
import csv
import math
import os
import xml.etree.ElementTree as ET
from functools import cache
from pathlib import Path

import pcbnew as k

OUT = Path("build/review/layout")
LIB = Path(os.getenv("KICAD9_FOOTPRINT_DIR", "/usr/share/kicad/footprints"))
TRIAL = OUT / "Trial.pretty"
ORIGIN = (60, 50)


def point(x, y):
    return k.VECTOR2I(k.FromMM(x), k.FromMM(y))


def box(fp, layer, w, h):
    shape = k.PCB_SHAPE(fp)
    shape.SetShape(k.SHAPE_T_RECT)
    shape.SetStart(point(-w / 2, -h / 2))
    shape.SetEnd(point(w / 2, h / 2))
    shape.SetLayer(layer)
    shape.SetWidth(k.FromMM(0.05))
    fp.Add(shape)


def socket(name, w, h, holes):
    """Envelope and assumed drill centres only. Replace from socket drawings."""
    fp = k.FOOTPRINT(None)
    fp.SetFPID(k.LIB_ID("Trial", name))
    fp.SetAttributes(k.FP_THROUGH_HOLE)
    box(fp, k.F_Fab, w, h)
    box(fp, k.F_CrtYd, w + 1, h + 1)
    for number, x, y in holes:
        pad = k.PAD(fp)
        pad.SetNumber(str(number))
        pad.SetAttribute(k.PAD_ATTRIB_PTH)
        pad.SetLayerSet(k.PAD.PTHMask())
        pad.SetShape(k.PAD_SHAPE_RECT if number in (1, "A1") else k.PAD_SHAPE_CIRCLE)
        pad.SetDrillSize(point(0.9, 0.9))
        pad.SetSize(point(1.6, 1.6))
        pad.SetPosition(point(x, y))
        fp.Add(pad)
    k.PCB_IO_KICAD_SEXPR().FootprintSave(str(TRIAL), fp)


def sockets():
    TRIAL.mkdir(parents=True, exist_ok=True)
    # Motorola RC bottom view mirrored left to right. Retain physical NC pins.
    socket("RC128", 38, 38, (
        (row + str(col), (7 - col) * 2.54, (i - 6) * 2.54)
        for i, row in enumerate("NMLKJHGFEDCBA")
        for col in range(1, 14)
        if i < 3 or i > 9 or col <= 3 or col >= 11
        or (row in "KFD" and col in (4, 10)) or (row in "KD" and col == 5)
    ))
    socket("SIMM72", 122, 12, (
        (n, (n - 36.5) * 1.27, 1.27 if n % 2 else -1.27) for n in range(1, 73)
    ))
    # A removable WH carrier with two rows of 16 pins, DIP ordering.
    socket("Carrier32", 21, 43, (
        (n, -7.62 if n <= 16 else 7.62, ((n if n <= 16 else 33 - n) - 8.5) * 2.54)
        for n in range(1, 33)
    ))


def circuit():
    tree = ET.parse(OUT.parent / "netlist.xml")
    parts = {c.get("ref"): c for c in tree.findall("components/comp")}
    nets = {(p.get("ref"), p.get("pin")): n.get("name")
            for n in tree.findall("nets/net") for p in n.findall("node")}
    return parts, nets


@cache
def pattern(path, name):
    return k.FootprintLoad(str(path), name)


def load(ref, part, trial):
    if bool(part.findtext("footprint")) == bool(trial):
        raise ValueError(f"{ref}: specify exactly one schematic or trial footprint")
    source = part.findtext("footprint") or trial
    lib, name = source.split(":")
    path = TRIAL if lib == "Trial" else LIB / (lib + ".pretty")
    fp = pattern(path, name)
    if not fp:
        raise ValueError(f"{ref}: cannot load {source} from {path}")
    fp = fp.Duplicate()
    fp.SetFPID(k.LIB_ID(lib, name))
    fp.SetReference(ref)
    fp.SetValue(part.findtext("value"))
    fp.SetPath(k.KIID_PATH(part.find("sheetpath").get("tstamps") + part.findtext("tstamps")))
    return fp


def annotate(board, layer, x, y, text, size):
    label = k.PCB_TEXT(board)
    label.SetLayer(layer)
    label.SetText(text)
    label.SetPosition(point(x, y))
    label.SetTextSize(point(size, size))
    label.SetTextThickness(k.FromMM(size * 0.15))
    label.SetMirrored(layer == k.B_Fab)
    board.Add(label)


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
    print("Open connections in placement study:", board.GetConnectivity().GetUnconnectedCount(False))


def build():
    sockets()
    (OUT / "fp-lib-table").write_text(
        '(fp_lib_table (version 7)\n'
        ' (lib (name "Trial")(type "KiCad")(uri "${KIPRJMOD}/Trial.pretty")(options "")(descr "Study only")))\n'
    )
    parts, nets = circuit()
    board = k.LoadBoard("hardware/leo68k.kicad_pcb")
    if list(board.GetFootprints()):
        raise ValueError("Retire the placement study when the main board is populated")
    for name in sorted(set(nets.values())):
        board.Add(k.NETINFO_ITEM(board, name))
    with open("hardware/placement.csv") as f:
        for row in csv.DictReader(f):
            ref = row["ref"]
            fp = load(ref, parts.pop(ref), row["trial_footprint"])
            # Library patterns already carry a reference on the assembly layer.
            fp.Value().SetVisible(False)
            if row["trial_footprint"].startswith("Trial:"):
                fp.Reference().SetLayer(k.F_Fab)
                fp.Reference().SetPosition(point(0, 0))
            else:
                fp.Reference().SetVisible(False)
            if ref.startswith("TP"):
                for item in fp.GraphicalItems():
                    if isinstance(item, k.PCB_TEXT) and item.GetText() == "${REFERENCE}":
                        item.SetPosition(point(0, 0))
                        item.SetTextSize(point(0.35, 0.35))
                        item.SetTextThickness(k.FromMM(0.06))
            board.Add(fp)
            fp.SetPosition(point(ORIGIN[0] + float(row["x_mm"]), ORIGIN[1] + float(row["y_mm"])))
            if row["side"] not in ("F", "B"):
                raise ValueError(f"{ref}: side must be F or B")
            if row["side"] == "B":
                fp.Flip(fp.GetPosition(), k.FLIP_DIRECTION_TOP_BOTTOM)
            fp.SetOrientationDegrees(float(row["degrees"]))
            for pad in fp.Pads():
                if pad.GetNumber():
                    pad.SetNet(board.FindNet(nets[ref, pad.GetNumber()]))
    if parts:
        raise ValueError(f"Missing placements: {sorted(parts)}")
    for layer, side in [(k.F_Fab, "FRONT"), (k.B_Fab, "BACK")]:
        annotate(board, layer, 140, 42, "leo68k    /    " + side + "    /    PLACEMENT STUDY", 2.2)
        annotate(board, layer, 140, 159, "160 x 100 mm    /    UNROUTED    /    DO NOT FABRICATE", 1.6)
    for ref, title in [("U1", "RC128"), ("J2", "SIMM72"), ("U3", "FLASH")]:
        x, y = location(board.FindFootprintByReference(ref))
        annotate(board, k.F_Fab, x, y - 3, title, 1.2)
    annotate(board, k.F_Fab, 135.24, 117.4, "A1", 0.9)
    annotate(board, k.F_Fab, 66.38, 91.3, "1", 0.9)
    annotate(board, k.F_Fab, 82.915, 61.6, "1", 0.9)
    annotate(board, k.F_Fab, 234, 82, "J6  ANTENNA  ->", 1.2)
    path = str(OUT / "study.kicad_pcb")
    k.SaveBoard(path, board)
    board.BuildConnectivity()
    reports(board)


if __name__ == "__main__":
    build()
