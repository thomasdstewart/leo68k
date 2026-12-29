"""Build a local JLCPCB engineering review pack. No ordering or release mode."""
from collections import Counter, defaultdict
import csv
from hashlib import sha256
import json
from math import hypot, isfinite
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZIP_DEFLATED

from scripts.mechanical import check_drills, spacer_svg
from scripts.power import budget
from scripts.qualification import screen as component_limits, ti_part
from sim.routed import loads, sweep

HW = Path("hardware")
PCB = HW / "leo68k.kicad_pcb"
REVIEW = Path("build/review")
LAYOUT = REVIEW / "layout"
OUT = Path("build/jlcpcb")
LAYERS = ("F.Cu,In1.Cu,In2.Cu,B.Cu,F.Mask,B.Mask,F.Paste,B.Paste,"
          "F.Silkscreen,B.Silkscreen,Edge.Cuts")
HOLD = "HOLD - engineering review only. Do not submit for manufacture."


def read(path):
    with path.open(newline="") as stream:
        return list(csv.DictReader(stream))


def write(path, fields, rows):
    with path.open("w", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(fields)
        writer.writerows(rows)


def unique(rows, key):
    index = {}
    for row in rows:
        k = key(row)
        if k in index:
            raise ValueError(f"Duplicate key {k}")
        index[k] = row
    return index


def assembly(dest, parts, bom, positions):
    catalog = unique(parts, lambda p: (p["value"], p["package"]))
    items = unique(bom, lambda b: b["Refs"])
    pos = unique(positions, lambda p: p["Ref"])
    probes = set()
    for ref, item in items.items():
        if item["DNP"] or item["Qty"] != "1":
            raise ValueError(f"Review population change for {ref}")
        if re.fullmatch("TP[0-9]+", ref) and item["Footprint"].startswith("TestPoint:"):
            probes.add(ref)
    if items.keys() - probes != pos.keys():
        raise ValueError(f"Unreconciled placements {(items.keys() - probes) ^ pos.keys()}")
    groups = defaultdict(list)
    usage = Counter()
    cpl = []
    for ref, p in pos.items():
        key = p["Val"], p["Package"]
        if key != (items[ref]["Value"], items[ref]["Footprint"].split(":")[-1]):
            raise ValueError(f"Part mismatch {ref}")
        part = catalog[key]
        fit, code = part["fit"], part["lcsc"]
        if fit not in ("hand", "socket", "smt") or not part["mpn"]:
            raise ValueError(f"Missing sourcing disposition {ref}")
        if ref == "J1":
            if (fit, code, part["mpn"], part["url"]) != (
                    "hand", "", "LEO-PD-01", "https://www.ti.com/tool/TPS25730EVM"):
                raise ValueError("J1 requires the captive external PD supply")
        elif not part["url"].startswith("https://jlcpcb.com/"):
            raise ValueError(f"Invalid supplier link {ref}")
        if code and (not re.fullmatch(r"C[0-9]+", code)
                     or part["url"] != "https://jlcpcb.com/partdetail/" + code):
            raise ValueError(f"Invalid catalogue entry {ref}")
        usage[code] += 1
        groups[key].append(ref)
        if fit == "smt":
            layer = {"top": "Top", "bottom": "Bottom"}[p["Side"]]
            x, y, angle = (float(p[k]) for k in ("PosX", "PosY", "Rot"))
            if not all(map(isfinite, (x, y, angle))):
                raise ValueError(f"Invalid placement {ref}")
            cpl.append([ref, f"{x:.6f}mm", f"{y:.6f}mm", layer, f"{angle % 360:g}"])
    if groups.keys() != catalog.keys():
        raise ValueError(f"Stale catalogue rows {catalog.keys() - groups.keys()}")
    sourcing, hand, smt, quote = [], [], [], []
    materials = defaultdict(list)
    for key, p in catalog.items():
        refs = ", ".join(sorted(groups[key]))
        code, fit = p["lcsc"], p["fit"]
        if not code:
            flag = "unmatched"
        elif not p["snapshot_qty"]:
            flag = "unverified"
        else:
            flag = "short" if usage[code] > int(p["snapshot_qty"]) else "candidate"
        # No catalogue code guarantees the Bank 0 leakage fix (RP2350-E9).
        if "U4" in groups[key]:
            if refs != "U4" or p["mpn"] != "RP2354B" or fit != "smt":
                raise ValueError("U4 requires stacked flash and an approved RP2354B lot")
            flag = "HOLD for A3+ stepping evidence"
        row = [refs, len(groups[key]), flag, *p.values()]
        sourcing.append(row)
        if fit == "smt":
            if refs == "U4":
                # Keep the lookup code in the quote only. Prevent automatic allocation.
                materials["RP2354B A3+ lot approval required", p["package"], ""].append("U4")
            else:
                materials[p["mpn"], p["package"], code].extend(groups[key])
            if flag != "candidate":
                family = ti_part(p)
                url = (f"https://www.ti.com/product/{family}/part-details/{p['mpn']}"
                       if family else p["url"])
                quote.append([refs, len(groups[key]), p["mpn"], p["package"], code, flag, url])
        else:
            hand.append(row)
    for (mpn, package, code), refs in materials.items():
        refs.sort()
        for i in range(0, len(refs), 200):
            smt.append([mpn, ", ".join(refs[i:i+200]), package, code])
    # A socket and its removable device have separate order codes and one
    # position. Never count the socket as the flash, CPU or memory module.
    sockets = unique(read(HW / "sockets.csv"), lambda row: row["ref"])
    if sockets.keys() != {ref for key, refs in groups.items()
                         if catalog[key]["fit"] == "socket" for ref in refs}:
        raise ValueError("Unreconciled socket list")
    for ref, row in sockets.items():
        if not row["socket_mpn"] or int(row["qty"]) != (128 if ref == "U1" else 1):
            raise ValueError(f"Check socket parts for {ref}")
        if row["package"] != pos[ref]["Package"]:
            raise ValueError(f"Socket footprint mismatch {ref}")
        if row["lcsc"] and row["url"] != "https://jlcpcb.com/partdetail/" + row["lcsc"]:
            raise ValueError(f"Invalid socket link {ref}")
    shutil.copy(HW / "sockets.csv", dest)
    shutil.copy(HW / "build-list.csv", dest)
    write(dest / "HOLD-quote.csv",
          ["refs", "qty", "mpn", "package", "lcsc", "status", "quote_url"], quote)
    fields = ["refs", "qty", "status", *parts[0]]
    write(dest / "sourcing.csv", fields, sourcing)
    write(dest / "manual.csv", fields, hand)
    write(dest / "HOLD-BOM.csv", ["Comment", "Designator", "Footprint", "LCSC Part #"], smt)
    write(dest / "HOLD-CPL.csv", ["Designator", "Mid X", "Mid Y", "Layer", "Rotation"], cpl)
    return dict(probe_pads=len(probes), manual=len(pos)-len(cpl), smt=len(cpl),
                smt_quote=sum(row[1] for row in quote),
                smt_unmatched=sum(row[1] for row in quote if not row[4]),
                sides=dict(Counter(r[3] for r in cpl)), unmatched=usage[""],
                matched_codes=len({code for code in usage if code}))


def check_probe_plot(data, function, probes):
    """Cross-check KiCad X2 component tags on each finished mask, paste and legend."""
    layer, face = function.split(",")
    side = {"Top": "front", "Bot": "back"}[face]
    expected = {p["ref"] for p in probes if p["side"] == side} if layer != "Paste" else set()
    actual = set(re.findall(r"%TO\.C,(TP[0-9]+)\*%", data))
    if actual != expected:
        raise ValueError(f"{function} probe mismatch: {sorted(actual ^ expected)}")


def plot(dest, tmp):
    base = ["kicad-cli", "pcb", "export"]
    args = ["-o", str(tmp) + "/", str(PCB)]
    subprocess.run(base + ["gerbers", "--subtract-soldermask", "--layers", LAYERS] + args, check=True)
    subprocess.run(base + ["drill", "--excellon-separate-th", "--excellon-oval-format",
                           "alternate", "--excellon-units", "mm",
                           "--excellon-zeros-format", "decimal"] + args, check=True)
    with ZipFile(dest / "HOLD-Gerbers.zip", "w", ZIP_DEFLATED) as archive:
        functions = {
            "gtl": "Copper,L1,Top", "g1": "Copper,L2,Inr", "g2": "Copper,L3,Inr",
            "gbl": "Copper,L4,Bot", "gts": "Soldermask,Top", "gbs": "Soldermask,Bot",
            "gtp": "Paste,Top", "gbp": "Paste,Bot", "gto": "Legend,Top",
            "gbo": "Legend,Bot", "gm1": "Profile,NP",
        }
        for suffix, function in functions.items():
            path, = tmp.glob(f"*.{suffix}")
            data = path.read_bytes()
            if (f"TF.FileFunction,{function}".encode() not in data
                    or b"%MOMM*%" not in data or not data.rstrip().endswith(b"M02*")):
                raise ValueError(f"Incomplete Gerber {path}")
            if function.startswith(("Soldermask,", "Legend,", "Paste,")):
                check_probe_plot(data.decode(), function, read(LAYOUT / "test-points.csv"))
            archive.write(path, path.name)
        for kind in ("PTH", "NPTH"):
            path = tmp / f"leo68k-{kind}.drl"
            data = path.read_bytes()
            if b"METRIC" not in data or not data.rstrip().endswith(b"M30"):
                raise ValueError(f"Incomplete drill file {path}")
            check_drills(kind, data)
            archive.write(path, path.name)


def screen(dest, tmp):
    # Check a disposable copy. The project's rules stay intact.
    for name in [PCB.name, "fp-lib-table", PCB.with_suffix(".kicad_dru").name]:
        shutil.copy(HW / name, tmp)
    shutil.copytree(HW / "Leo.pretty", tmp / "Leo.pretty")
    pro = PCB.with_suffix(".kicad_pro")
    project = json.loads(pro.read_text())
    rules = project["board"]["design_settings"]["rules"]
    minima = dict(min_track_width=0.09, min_clearance=0.09, min_hole_clearance=0.20,
                  solder_mask_to_copper_clearance=0.09, min_silk_clearance=0.15)
    for key, minimum in minima.items():
        rules[key] = max(rules[key], minimum)
    default, = [c for c in project["net_settings"]["classes"] if c["name"] == "Default"]
    default["clearance"] = max(default["clearance"], 0.09)
    (tmp / pro.name).write_text(json.dumps(project))
    report = dest / "screen.json"
    subprocess.run(["kicad-cli", "pcb", "drc", "--format", "json", "-o", str(report),
                    str(tmp / PCB.name)], check=True)
    return dict(Counter(v["type"] for v in json.loads(report.read_text())["violations"]))


def aperture_clearance(board, dest, mask=False):
    """Measure nominal through-hole and land edges against stencil or mask apertures."""
    import pcbnew as k

    # Every current aperture is an unscaled, axis-aligned pad.
    # Reject unsupported geometry so the reported gaps remain meaningful.
    layers = (k.F_Mask, k.B_Mask) if mask else (k.F_Paste, k.B_Paste)
    kind = "mask" if mask else "paste"
    graphics = list(board.GetDrawings())
    for fp in board.GetFootprints():
        graphics.extend(fp.GraphicalItems())
    if any(g.GetLayer() in layers for g in graphics):
        raise ValueError(f"Check non-pad {kind} geometry")
    grid = defaultdict(list)
    step = k.FromMM(2)
    for p in board.GetPads():
        for layer in layers:
            if not p.IsOnLayer(layer):
                continue
            margin = (p.GetSolderMaskExpansion(layer) if mask
                      else p.GetSolderPasteMargin(layer) != k.VECTOR2I())
            if p.GetOrientationDegrees() % 90 or margin or p.GetOffset() != k.VECTOR2I():
                raise ValueError(f"Unsupported {kind} transform")
            box = p.GetBoundingBox()
            if p.GetShape() in (k.PAD_SHAPE_OVAL, k.PAD_SHAPE_CIRCLE):
                radius = min(box.GetWidth(), box.GetHeight()) / 2
            elif p.GetShape() == k.PAD_SHAPE_ROUNDRECT:
                radius = p.GetRoundRectCornerRadius()
            elif p.GetShape() == k.PAD_SHAPE_RECT:
                radius = 0
            else:
                raise ValueError("Unsupported aperture shape")
            ref = p.GetParentFootprint().GetReference()
            for x in range(box.GetLeft() // step, box.GetRight() // step + 1):
                for y in range(box.GetTop() // step, box.GetBottom() // step + 1):
                    grid[x, y].append((layer, ref, p.GetNumber(), box, radius))

    rows = set()
    # Sensitivity only. Apply published PTH figures to vias pessimistically,
    # then assume 50 µm radial registration error for each separate process.
    registration = .050
    allowance = .075 + .130 / 2 + registration
    limit = k.FromMM(allowance)
    for via in board.GetTracks():
        if not isinstance(via, k.PCB_VIA):
            continue
        x, y = via.GetPosition()
        drill = via.GetDrillValue() / 2
        span = drill + limit
        for i in range(int((x - span) // step), int((x + span) // step) + 1):
            for j in range(int((y - span) // step), int((y + span) // step) + 1):
                for layer, ref, pin, box, radius in grid[i, j]:
                    # Signed distance to the rectangle inset by the corner
                    # radius, then expand it back by that radius.
                    dx = max(box.GetLeft() - x, x - box.GetRight()) + radius
                    dy = max(box.GetTop() - y, y - box.GetBottom()) + radius
                    distance = hypot(max(dx, 0), max(dy, 0)) + min(max(dx, dy), 0) - radius
                    if distance > span:
                        continue
                    copper = k.F_Cu if layer == layers[0] else k.B_Cu
                    rows.add((round((distance - drill) / 1e6, 6),
                              round((distance - via.GetWidth(copper) / 2) / 1e6, 6),
                              board.GetLayerName(layer), ref, pin, k.ToMM(box.Centre().x),
                              k.ToMM(box.Centre().y), via.GetNetname(), k.ToMM(x), k.ToMM(y)))
    rows = sorted(rows)
    write(dest / f"via-{kind}.csv",
          ["drill_gap_mm", "land_gap_mm", "layer", "ref", "pad", f"{kind}_x_mm", f"{kind}_y_mm",
           "via_net", "via_x_mm", "via_y_mm", "drill_reserve_mm", "land_reserve_mm"],
          ((*row, round(row[0] - allowance, 6), round(row[1] - registration, 6)) for row in rows))
    return dict(pairs=len(rows), drill_overlaps=sum(r[0] < 0 for r in rows),
                land_overlaps=sum(r[1] < 0 for r in rows), min_drill_mm=rows[0][0] if rows else None,
                drill_at_risk=sum(r[0] <= allowance for r in rows),
                land_at_risk=sum(r[1] <= registration for r in rows))


def geometry(dest):
    import pcbnew as k
    board = k.LoadBoard(str(PCB))
    (dest / "U1-spacer.svg").write_text(spacer_svg(board.FindFootprintByReference("U1")))
    # Index every grid square touched by the bounding box, including large pads.
    cells = defaultdict(list)
    step = k.FromMM(5)
    for pad in board.GetPads():
        if pad.GetAttribute() == k.PAD_ATTRIB_SMD:
            box = pad.GetBoundingBox()
            for x in range(box.GetLeft() // step, box.GetRight() // step + 1):
                for y in range(box.GetTop() // step, box.GetBottom() // step + 1):
                    cells[x, y].append(pad)
    # Overall footprint bounds can include actuator or card travel. Use this
    # discrepancy to request a pickup-centre check, never as an automatic offset.
    offsets = []
    for fp in board.GetFootprints():
        if fp.GetAttributes() & k.FP_SMD:
            dx, dy = k.ToMM(fp.GetCenter() - fp.GetPosition())
            if abs(dx) >= .05 or abs(dy) >= .05:
                offsets.append([fp.GetReference(), dx, -dy])
    write(dest / "origin-review.csv", ["ref", "bounds_minus_origin_x_mm",
                                       "bounds_minus_origin_y_up_mm"], sorted(offsets))
    hits, widths, vias = [], Counter(), []
    for t in board.GetTracks():
        if not isinstance(t, k.PCB_VIA):
            widths[k.ToMM(t.GetWidth())] += 1
            continue
        point = t.GetPosition()
        names = sorted(f"{p.GetParentFootprint().GetReference()}.{p.GetNumber()}"
                       for p in cells[point.x // step, point.y // step] if p.HitTest(point))
        vias.append([t.GetNetname(), k.ToMM(point.x), k.ToMM(point.y), " ".join(names)])
        if names:
            hits.append([t.GetNetname(), k.ToMM(point.x), k.ToMM(point.y), " ".join(names)])
    fields = ["net", "board_x_mm", "board_y_mm", "pads"]
    write(dest / "vias.csv", fields, sorted(vias))
    write(dest / "via-in-pad.csv", fields, sorted(hits))
    # Exclude the Edge.Cuts stroke width from the finished board size.
    outline = k.SHAPE_POLY_SET()
    if not board.GetBoardPolygonOutlines(outline):
        raise ValueError("Invalid board outline")
    box = outline.BBox()
    rails = {"GND", "VCC", "3V3", "AUX", "/IO/1V1"}
    counts = Counter(net if net in rails else "other" for net, *_ in vias)
    return dict(vias=dict(sorted(counts.items())), segment_widths_mm=dict(widths),
                via_centres_in_smd_pads=len(hits), paste=aperture_clearance(board, dest),
                mask=aperture_clearance(board, dest, mask=True),
                outline_mm=[k.ToMM(n) for n in (box.GetLeft(), box.GetTop(),
                                                box.GetWidth(), box.GetHeight())])


def dashboard(dest, report):
    data = dict(sources=read(dest / "sourcing.csv"), vias=read(dest / "vias.csv"),
                sockets=read(dest / "sockets.csv"),
                report=report, outline=report["outline_mm"])
    template = Path(__file__).with_suffix(".html").read_text()
    safe = json.dumps(data).replace("<", r"\u003c")
    (dest / "review.html").write_text(template.replace("__REVIEW_DATA__", safe))


def routing():
    return unique(read(LAYOUT / "routing.csv"), lambda r: r["net"].split("/")[-1])


def routed_loads(dest):
    rows = list(loads(routing()))
    write(dest / "loads.csv", ["net", "mm", "vias", "estimated_pF", "limit_pF",
                               "margin_pF", "modelled_inputs"], rows)
    return [r[0] for r in rows if r[5] < 0]


def bundle(dest, archive):
    (dest / "SHA256SUMS").write_text("".join(
        f"{sha256(p.read_bytes()).hexdigest()}  {p.name}\n" for p in sorted(dest.iterdir())))
    with ZipFile(archive, "w", ZIP_DEFLATED) as output:
        for path in sorted(dest.iterdir()):
            output.write(path, path.name)


def check_pickups(board, dest):
    """Compare every CPL placement independently to the board, Y up, no vendor offsets."""
    import pcbnew as k
    cpl = unique(read(dest / "HOLD-CPL.csv"), lambda row: row["Designator"])
    bom = [ref for row in read(dest / "HOLD-BOM.csv") for ref in row["Designator"].split(", ")]
    if Counter(bom) != Counter(cpl.keys()):
        raise ValueError("Duplicate or missing SMT reference")
    rows = []
    for ref, row in sorted(cpl.items()):
        fp = board.FindFootprintByReference(ref)
        x, y = k.ToMM(fp.GetPosition())
        side = "Bottom" if fp.IsFlipped() else "Top"
        angle = fp.GetOrientationDegrees() % 360
        if (row["Layer"] != side or float(row["Rotation"]) != angle
                or abs(float(row["Mid X"].removesuffix("mm")) - x) > 1e-5
                or abs(float(row["Mid Y"].removesuffix("mm")) + y) > 1e-5):
            raise ValueError(f"Check CPL transform for {ref}")
        pin = "2" if ref == "L1" else "1"
        mark = fp.FindPadByNumber(pin)
        dx, dy = k.ToMM(mark.GetPosition() - fp.GetPosition())
        rows.append((ref, side, x, -y, angle, pin, dx, -dy))
    write(dest / "pickups.csv", ["ref", "side", "x_mm", "y_up_mm", "deg", "check_pad",
                                 "pad_dx_mm", "pad_dy_up_mm"], rows)
    return len(rows)


def review_copper(dest):
    import pcbnew as k
    from scripts.layout import plane_coverage, supply_paths, transitions, usb_pair
    board = k.LoadBoard(str(PCB))
    plane_coverage(board, dest)
    transitions(board, dest)
    return dict(usb_pair=usb_pair(board), reachable_vias=supply_paths(board, dest),
                checked_pickups=check_pickups(board, dest))


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=OUT) as work:
        tmp = Path(work)
        dest = tmp / "review"
        dest.mkdir()
        report = dict(status=HOLD, board_sha256=sha256(PCB.read_bytes()).hexdigest(),
                      kicad=(REVIEW / "kicad-version.txt").read_text().strip())
        report["assembly"] = assembly(dest, read(HW / "jlcpcb.csv"), read(REVIEW / "bom.csv"),
                                      read(LAYOUT / "positions.csv"))
        write(dest / "component-limits.csv", ["refs", "quantity", "low", "high", "conditions"],
              ([ref, unit, round(lo, 6), round(hi, 6), condition]
               for ref, unit, lo, hi, condition in component_limits(routing()["XO"])))
        report["over_budget"] = routed_loads(dest)
        write(dest / "power-budget.csv",
              ["MHz", "rail", "local_uF", "run_mA", "startup_extra_mA", "limit_mA", "spare_mA"],
              ([mhz, *row] for mhz in (16, 25) for row in budget(REVIEW / "netlist.xml", routing(), mhz)))
        report["timing_failures"] = sweep(routing(), dest)
        report.update(geometry(dest))
        report.update(review_copper(dest))
        report["screen_markers"] = screen(dest, tmp)
        plot(dest, tmp)
        dashboard(dest, report)
        summary = json.dumps(report, indent=2)
        print(summary)
        (dest / "HOLD.json").write_text(summary + "\n")
        for path in [REVIEW / "schematic.pdf", REVIEW / "board.pdf", LAYOUT / "placement.pdf",
                     LAYOUT / "test-points.csv", LAYOUT / "planes.csv", LAYOUT / "plane-spans.csv",
                     REVIEW / "erc.rpt", LAYOUT / "drc.json", HW / "footprints.csv",
                     HW / "mounting.svg", HW / "J1-guide.scad", HW / "pd-wiring.csv", Path("docs/usb-power.md"), Path("docs/power.md"), Path("docs/management.md"),
                     Path("docs/layout.md"), Path("docs/fabrication.md"), Path("docs/mechanical.md"), Path("docs/qualification.md")]:
            shutil.copy(path, dest)
        archive = tmp / "leo68k-HOLD-review.zip"
        bundle(dest, archive)
        for path in [*dest.iterdir(), archive]:
            path.replace(OUT / path.name)


if __name__ == "__main__":
    main()
