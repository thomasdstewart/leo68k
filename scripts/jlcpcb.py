"""Build a local JLCPCB engineering review pack. No ordering or release mode."""
import argparse
from collections import Counter, defaultdict
import csv
from hashlib import sha256
import json
from math import ceil, cos, hypot, isfinite, radians, sin
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

from scripts.clock_routes import aggregate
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


LOT = 5


def parts_links(markdown, parts):
    """Refresh the supplier column without changing data sheets or references."""
    catalog = {row["value"]: row for row in parts}
    start, body = markdown.split("| Qty | Part | Name | Function | Schematic references", 1)
    table, end = body.split("\n\n", 1)
    lines = ["| Qty | Part | Name | Function | Schematic references | JLCPCB |",
             "| ---: | --- | --- | --- | --- | --- |"]
    for line in table.splitlines()[2:]:
        cells = line.split(" | ")
        part = catalog[re.search(r"\[(.*?)\]", cells[1])[1]]
        code = part["lcsc"]
        label = f"[{code}]({part['url']})" if code else "Customer supply"
        if part["value"] == "RP2354B":
            label += " (lot hold)"
        lines.append(" | ".join(cells[:4] + [cells[4].removesuffix(" |"), label]) + " |")
    return start + "\n".join(lines) + "\n\n" + end


def centre(p, through):
    """KiCad marks pin 1 on these THT parts. Rotate the local pin-grid centre."""
    x, y, angle = (float(p[k]) for k in ("PosX", "PosY", "Rot"))
    if not all(map(isfinite, (x, y, angle))):
        raise ValueError(f"Invalid placement {p['Ref']}")
    if through:
        dx, dy = {"PinHeader_1x02_P2.54mm_Vertical": (0, -1.27),
                  "PinHeader_1x06_P2.54mm_Vertical": (0, -6.35),
                  "FH_A09": (10.16, 0), "DS1009-32AT1WX-0A2": (7.62, -19.05)}[p["Package"]]
        a = radians(angle)
        x, y = x + dx*cos(a) - dy*sin(a), y + dx*sin(a) + dy*cos(a)
    return x, y, angle % 360


def purchase(part, refs):
    """One conservative, unreserved planning quantity per orderable MPN."""
    n = len(refs) * LOT
    code = part["lcsc"]
    if code:
        if (not re.fullmatch(r"C[0-9]+", code)
                or part["url"] != "https://jlcpcb.com/partdetail/" + code
                or part["mode"] != {"tht": "manualWeld", "smt": "smtWeld"}[part["fit"]]
                or not part["catalogue_package"] or not part["manufacturer"]):
            raise ValueError(f"Invalid catalogue entry {refs}")
        loss = int(part["loss"]) + ceil(n * float(part["loss_rate"]))
        target = max(n + loss, int(part["least_patch"]))
        status = "stock" if int(part["snapshot_qty"]) >= target else "preorder"
        if status == "preorder":
            target = max(target, int(part["preorder_min"]))
    else:
        if part["mode"] or part["snapshot_qty"] or part["fit"] != "smt":
            raise ValueError(f"Missing catalogue code {refs}")
        status, loss, target = "customer supply", 2, n + 2
    if "U4" in refs:
        if refs != ["U4"] or part["mpn"] != "RP2354B" or code != "C39843328":
            raise ValueError("U4 requires stacked flash and an approved RP2354B lot")
        status = "HOLD for A3+ stepping evidence"
    return status, n, loss, target


def assembly(dest, parts, bom, positions):
    from scripts.sourcing import BARE, index
    catalog = index(parts)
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
    sockets = unique(read(HW / "sockets.csv"), lambda row: row["ref"])
    groups, materials = defaultdict(list), defaultdict(list)
    codes, by_mpn, cpl = {}, {}, []
    for ref, p in pos.items():
        key = p["Val"], p["Package"]
        if key != (items[ref]["Value"], items[ref]["Footprint"].split(":")[-1]):
            raise ValueError(f"Part mismatch {ref}")
        if ref in BARE:
            if (items[ref]["Value"], items[ref]["Footprint"]) != BARE[ref]:
                raise ValueError(f"Check bare interface {ref}")
            continue
        part = catalog[ref]
        if key != (part["value"], part["package"]):
            raise ValueError(f"Review grade or package at {ref}")
        groups[part["refs"]].append(ref)
        if (part["fit"] == "socket") != (ref in sockets):
            raise ValueError(f"Missing sourcing disposition {ref}")
        if not part["mpn"]:
            if part["lcsc"] or part["fit"] != "smt" or part["manufacturer"]:
                raise ValueError(f"Incomplete selection {ref}")
        elif not part["url"].startswith("https://jlcpcb.com/"):
            raise ValueError(f"Invalid supplier link {ref}")
        if ref in sockets:
            socket = sockets[ref]
            if (part["lcsc"] or not socket["socket_mpn"] or socket["package"] != key[1]
                    or int(socket["qty"]) != (128 if ref == "U1" else 1)):
                raise ValueError(f"Check socket parts for {ref}")
            if ref != "U3":
                continue
            part = dict(socket, fit="tht", mpn=socket["socket_mpn"])
        mpn, code = part["mpn"] or (part["value"] + " " + part["package"]), part["lcsc"]
        if code and codes.setdefault(code, mpn) != mpn:
            raise ValueError(f"Shared code mismatch {code}")
        prior = by_mpn.setdefault(mpn, part)
        if part["fit"] not in ("tht", "smt") or any(
                prior[k] != part[k] for k in part if k not in ("value", "refs")):
            raise ValueError(f"Inconsistent catalogue rows {mpn}")
        materials[mpn].append(ref)
        layer = {"top": "Top", "bottom": "Bottom"}[p["Side"]]
        x, y, angle = centre(p, part["fit"] == "tht")
        cpl.append([ref, f"{x:.6f}mm", f"{y:.6f}mm", layer, f"{angle:g}"])
    if set(catalog) != set(pos) - BARE.keys() or sockets.keys() != {"J2", "U1", "U3"}:
        raise ValueError("Stale catalogue or socket rows")

    purchase_rows, quote, supplier, status = [], [], [], {}
    counts, modes = Counter(), Counter()
    for mpn, refs in sorted(materials.items()):
        p = by_mpn[mpn]
        refs.sort()
        flag, n, loss, target = purchase(p, refs)
        if not p["mpn"]:
            flag, loss, target = "select and quote", "", ""
        status[mpn] = flag
        counts[flag] += len(refs)
        modes[p["fit"]] += len(refs)
        code = p["lcsc"]
        family = ti_part(p) or {"TLV9024PWR": "TLV9024", "REF3425IDBVR": "REF3425"}.get(mpn)
        url = (f"https://www.ti.com/product/{family}/part-details/{mpn}"
               if not code and family else p["url"])
        row = [", ".join(refs), len(refs), p["mpn"], p["package"], code, flag, url,
               LOT, n, loss, target, p["snapshot_qty"], p["preorder_min"], p["presale"],
               p["pack"], p["manufacturer"], p["catalogue_package"], p["fit"], p["checked_utc"]]
        purchase_rows.append(row)
        if flag != "stock":
            quote.append(row)
        comment = mpn if p["mpn"] else "HOLD select " + p["value"]
        if refs == ["U4"]:
            comment, code = "RP2354B A3+ lot approval required", ""
        for i in range(0, len(refs), 200):
            batch = refs[i:i+200]
            supplier.append([comment, ", ".join(batch), p["package"], code,
                             len(batch), p["manufacturer"], "" if refs == ["U4"] else p["mpn"], p["fit"].upper()])

    sourcing, hand = [], []
    for p in parts:
        key = p["refs"]
        refs = sorted(groups[key])
        row = [", ".join(refs), len(refs), status.get(p["mpn"] or (p["value"] + " " + p["package"]), "manual"),
               *(v for k, v in p.items() if k != "refs")]
        sourcing.append(row)
        if p["fit"] in ("hand", "socket"):
            hand.append(row)
    shutil.copy(HW / "sockets.csv", dest)
    shutil.copy(HW / "build-list.csv", dest)
    fields = ["refs", "qty", "mpn", "package", "lcsc", "status", "quote_url", "boards",
              "installed", "loss", "target", "stock", "preorder_min", "presale", "pack",
              "manufacturer", "catalogue_package", "fit", "checked_utc"]
    write(dest / "purchasing.csv", fields, purchase_rows)
    write(dest / "HOLD-quote.csv", fields, quote)
    fields = ["refs", "qty", "status", *(k for k in parts[0] if k != "refs")]
    write(dest / "sourcing.csv", fields, sourcing)
    write(dest / "manual.csv", fields, hand)
    write(dest / "HOLD-BOM.csv", ["Comment", "Designator", "Footprint", "LCSC Part #",
                                  "Quantity", "Manufacturer", "MPN", "Type"], supplier)
    write(dest / "HOLD-CPL.csv", ["Designator", "Mid X", "Mid Y", "Layer", "Rotation"], cpl)
    return dict(probe_pads=len(probes), manual=len(pos)-len(cpl)-len(BARE), bare=len(BARE), smt=modes["smt"],
                tht=modes["tht"], dnp=0, sourcing=dict(counts), matched_codes=len(codes),
                quote=sum(row[1] for row in quote), sides=dict(Counter(r[3] for r in cpl)))


def check_probe_plot(data, function, probes):
    """Cross-check KiCad X2 component tags on each finished mask, paste and legend."""
    layer, face = function.split(",")
    side = {"Top": "front", "Bot": "back"}[face]
    expected = {p["ref"] for p in probes if p["side"] == side} if layer != "Paste" else set()
    actual = set(re.findall(r"%TO\.C,(TP[0-9]+)\*%", data))
    if actual != expected:
        raise ValueError(f"{function} probe mismatch: {sorted(actual ^ expected)}")


def store_plot(archive, name, data):
    """Omit only optional timestamps. Never rewrite coordinates or apertures."""
    headers = (b"; #@! TF.CreationDate,", b"; DRILL file {KiCad ") if name.endswith(".drl") else (
        b"%TF.CreationDate,", b"G04 Created by KiCad (PCBNEW ")
    lines = data.splitlines(keepends=True)
    for header in headers:
        matches = [line for line in lines if line.startswith(header)]
        if len(matches) != 1:
            raise ValueError(f"Unexpected export headers in {name}")
        lines.remove(matches[0])
    entry = ZipInfo(name)  # fixed ZIP epoch, independent of file mtimes
    entry.create_system = 3
    entry.external_attr = 0o100644 << 16
    archive.writestr(entry, b"".join(lines), compress_type=ZIP_DEFLATED, compresslevel=9)


def check_profile(data):
    outline = [line for line in data.splitlines() if line.startswith(b"X")]
    if outline != [b"X60000000Y-20000000D02*", b"X264000000Y-20000000D01*",
                   b"X264000000Y-175000000D01*", b"X60000000Y-175000000D01*",
                   b"X60000000Y-20000000D01*"]:
        raise ValueError("Check the single closed 204 x 155 mm profile")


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
            if b"%FSLAX46Y46*%" not in data or b"%TF.SameCoordinates,Original*%" not in data:
                raise ValueError(f"Check Gerber origin or precision {path}")
            if suffix == "gm1":
                check_profile(data)
            elif not re.search(rb"^X-?\d+Y-?\d+D0[13]\*", data, re.M):
                raise ValueError(f"No drawn or flashed features {path}")
            if function.startswith(("Soldermask,", "Legend,", "Paste,")):
                check_probe_plot(data.decode(), function, read(LAYOUT / "test-points.csv"))
            store_plot(archive, path.name, data)
        for kind in ("PTH", "NPTH"):
            path = tmp / f"leo68k-{kind}.drl"
            data = path.read_bytes()
            if b"METRIC" not in data or not data.rstrip().endswith(b"M30"):
                raise ValueError(f"Incomplete drill file {path}")
            check_drills(kind, data)
            if kind == "PTH":
                for xs, slots in (
                    (("77.68", "86.32"), (("23.0", "22.2"), ("27.33", "26.23"))),
                    (("227.48", "236.12"), (("172.0", "172.8"), ("167.67", "168.77"))),
                ):
                    for x in xs:
                        for start, end in slots:
                            if b"T6C0.600" not in data or f"X{x}Y-{start}G85X{x}Y-{end}".encode() not in data:
                                raise ValueError("Check J4 and J9 shield slots")
            store_plot(archive, path.name, data)


def screen(dest, tmp):
    # Check a disposable copy. The project's rules stay intact.
    for name in [PCB.name, "fp-lib-table", PCB.with_suffix(".kicad_dru").name]:
        shutil.copy(HW / name, tmp)
    shutil.copytree(HW / "Leo.pretty", tmp / "Leo.pretty")
    shutil.copytree(HW / "supply/PD.pretty", tmp / "supply/PD.pretty")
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


def geometry(dest, board=None):
    import pcbnew as k
    board = board if board is not None else k.LoadBoard(str(PCB))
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
    return aggregate(unique(read(LAYOUT / "routing.csv"), lambda r: r["net"].split("/")[-1]))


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


def check_materials(dest):
    """Check the final upload columns against the aggregated order quantities."""
    by_ref = {}
    for part in read(dest / "purchasing.csv"):
        refs = part["refs"].split(", ")
        if int(part["qty"]) != len(refs) or int(part["installed"]) != LOT * len(refs):
            raise ValueError(f"Check purchasing quantity {refs}")
        for ref in refs:
            if ref in by_ref:
                raise ValueError(f"Duplicate order line {ref}")
            by_ref[ref] = part
    for part in read(dest / "HOLD-BOM.csv"):
        refs = part["Designator"].split(", ")
        if len(refs) != int(part["Quantity"]) or not 1 <= len(refs) <= 200:
            raise ValueError(f"Check BOM quantity {refs}")
        for ref in refs:
            expected = by_ref.pop(ref, None)
            if not expected or not re.fullmatch("[A-Z]+[0-9]+", ref):
                raise ValueError(f"Unexpected BOM designator {ref}")
            code, mpn = expected["lcsc"], expected["mpn"]
            if ref == "U4":
                code = mpn = ""
            if (part["LCSC Part #"] != code or part["MPN"] != mpn
                    or part["Manufacturer"] != expected["manufacturer"]
                    or part["Footprint"] != expected["package"]
                    or part["Type"] != expected["fit"].upper()):
                raise ValueError(f"Check allocation {ref}")
    if by_ref:
        raise ValueError(f"Missing assembly parts {sorted(by_ref)}")


def check_pickups(board, dest):
    """Compare every CPL placement independently to the board, Y up, no vendor offsets."""
    import pcbnew as k
    check_materials(dest)
    cpl = unique(read(dest / "HOLD-CPL.csv"), lambda row: row["Designator"])
    bom = [ref for row in read(dest / "HOLD-BOM.csv") for ref in row["Designator"].split(", ")]
    if Counter(bom) != Counter(cpl.keys()):
        raise ValueError("Duplicate or missing assembly reference")
    rows = []
    for ref, row in sorted(cpl.items()):
        fp = board.FindFootprintByReference(ref)
        x, y = k.ToMM(fp.GetPosition())
        if fp.GetAttributes() & k.FP_THROUGH_HOLE:
            pads = [k.ToMM(p.GetPosition()) for p in fp.Pads() if p.GetNumber()]
            x, y = (sum(axis)/len(axis) for axis in zip(*pads))
        side = "Bottom" if fp.IsFlipped() else "Top"
        angle = fp.GetOrientationDegrees() % 360
        if (row["Layer"] != side or float(row["Rotation"]) != angle
                or abs(float(row["Mid X"].removesuffix("mm")) - x) > 1e-5
                or abs(float(row["Mid Y"].removesuffix("mm")) + y) > 1e-5):
            raise ValueError(f"Check CPL transform for {ref}")
        pin = {"L1": "2", "J4": "A1", "J9": "A1"}.get(ref, "1")
        mark = fp.FindPadByNumber(pin)
        dx, dy = k.ToMM(mark.GetPosition())
        dx, dy = dx - x, dy - y
        rows.append((ref, side, x, -y, angle, pin, dx, -dy))
    write(dest / "pickups.csv", ["ref", "side", "x_mm", "y_up_mm", "deg", "check_pad",
                                 "pad_dx_mm", "pad_dy_up_mm"], rows)
    return len(rows)


def check_legends(board, dest):
    """Report nominal visible text below the supplier's height or stroke guidance."""
    import pcbnew as k
    items = list(board.GetDrawings())
    for fp in board.GetFootprints():
        items.extend(fp.GraphicalItems())
        items.extend(fp.GetFields())
    flags = []
    for item in items:
        if (item.GetLayer() not in (k.F_SilkS, k.B_SilkS)
                or not isinstance(item, k.PCB_TEXT) or not item.IsVisible()):
            continue
        height, stroke = k.ToMM(item.GetTextHeight()), k.ToMM(item.GetTextThickness())
        if height < 1 or stroke < .15:
            x, y = k.ToMM(item.GetPosition())
            flags.append([item.GetLayerName(), x, y, item.GetShownText(False), height, stroke])
    write(dest / "silk-review.csv", ["layer", "x_mm", "y_down_mm", "text", "height_mm",
                                     "stroke_mm"], sorted(flags))
    return len(flags)


def review_copper(dest):
    import pcbnew as k
    from scripts.layout import plane_coverage, supply_paths, transitions, usb_pair
    board = k.LoadBoard(str(PCB))
    plane_coverage(board, dest)
    transitions(board, dest)
    return dict(usb_pair=usb_pair(board), reachable_vias=supply_paths(board, dest),
                checked_pickups=check_pickups(board, dest), short_legends=check_legends(board, dest))


def main():
    from scripts.order import review_inputs
    OUT.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=OUT) as work:
        tmp = Path(work)
        dest = tmp / "review"
        dest.mkdir()
        report = dict(status=HOLD, review_inputs=review_inputs(), board_sha256=sha256(PCB.read_bytes()).hexdigest(),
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
                     HW / "mounting.svg", Path("docs/sourcing.md"), Path("docs/usb-power.md"), Path("docs/power.md"), Path("docs/management.md"),
                     Path("docs/layout.md"), Path("docs/fabrication.md"), Path("docs/mechanical.md"), Path("docs/qualification.md")]:
            shutil.copy(path, dest)
        archive = tmp / "leo68k-HOLD-review.zip"
        bundle(dest, archive)
        for path in [*dest.iterdir(), archive]:
            path.replace(OUT / path.name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--links", action="store_true", help="refresh README supplier links only")
    if parser.parse_args().links:
        readme = Path("README.md")
        readme.write_text(parts_links(readme.read_text(), read(HW / "jlcpcb.csv")))
    else:
        main()
