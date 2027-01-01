"""Reproducible, review-only order snapshot. No release or ordering mode."""
import argparse
import csv
from hashlib import sha256
from itertools import combinations
import json
from math import dist
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
from zipfile import ZipFile

HW = Path("hardware")
DEST = HW / "jlcpcb"
BUILD = Path("build/jlcpcb")
DESIGN = [HW / name for name in (
    "leo68k.kicad_pcb", "leo68k.kicad_pro", "leo68k.kicad_dru", "leo68k.kicad_sch",
    "jlcpcb.csv", "sockets.csv", "build-list.csv", "footprints.csv", "mounting.svg", "fp-lib-table")]
DESIGN += sorted((HW / "supply/PD.pretty").glob("*.kicad_mod"))
INPUTS = DESIGN + [*sorted(HW.glob("[A-Z]*.kicad_sch")), HW / "leo68k.kicad_sym",
                   HW / "leo68k-assembly.pdf", HW / "leo68k-board.pdf",
                   DEST / "README.md", Path("scripts/order.py"), Path("scripts/jlcpcb.py"),
                   Path("scripts/clock_routes.py"), Path("scripts/layout.py"),
                   Path("scripts/mechanical.py"), Path("scripts/sourcing.py"), Path("Makefile")]
FILES = ("HOLD-Gerbers.zip", "HOLD-BOM.csv", "HOLD-CPL.csv", "HOLD-quote.csv",
         "purchasing.csv", "manual.csv", "pickups.csv", "origin-review.csv", "silk-review.csv", "U1-spacer.svg")
OUTPUTS = {"design-bom.csv", "HOLD/settings.json", "README.md",
           *("HOLD/" + name for name in FILES)}


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def review_inputs():
    paths = [p for p in INPUTS if p.suffix != ".pdf"]
    return {str(p): digest(p) for p in [*paths, Path("build/review/bom.csv")]}


def source_commit():
    # Ignore commits that only sync generated files. Hash generated inputs separately.
    def git(*args):
        return subprocess.check_output(["git", *args], text=True).strip()

    if git("rev-parse", "--is-shallow-repository") != "false":
        raise ValueError("Full history required to identify the design commit")
    if git("status", "--porcelain", "--", *DESIGN):
        raise ValueError("Commit changed design inputs before preparing a HOLD snapshot")
    return git("log", "-1", "--format=%H", "--", *DESIGN)


def checksums(root):
    return "".join(f"{digest(root / name)}  {name}\n" for name in sorted(OUTPUTS))


def verify(root):
    actual = {p.relative_to(root).as_posix() for p in root.rglob("*") if not p.is_dir()}
    if actual != OUTPUTS | {"SHA256SUMS"} or any(p.is_symlink() for p in root.rglob("*")):
        raise ValueError("Incomplete or unexpected order files")
    if (root / "SHA256SUMS").read_text() != checksums(root):
        raise ValueError("Order file hash mismatch")
    info = json.loads((root / "HOLD/settings.json").read_text())
    if (info["status"] != "HOLD" or info["source_commit"] != source_commit()
            or info["inputs"] != {str(p): digest(p) for p in INPUTS}):
        raise ValueError("Stale design, drawing or exporter")


def spacing(cpl):
    with cpl.open(newline="") as stream:
        points = [(row["Designator"], row["Layer"],
                   tuple(float(row["Mid " + axis].removesuffix("mm")) for axis in "XY"))
                  for row in csv.DictReader(stream)]
    closest = float("inf")
    opposite = []
    for (a, face, p), (b, other, q) in combinations(points, 2):
        gap = dist(p, q)
        if face == other:
            closest = min(gap, closest)
            if gap < .2:
                raise ValueError(f"Check placement spacing {a} and {b}")
        elif gap < .2:
            opposite.append([a, b, round(gap, 6)])
    return dict(min_same_face_mm=round(closest, 6), opposite_below_0_2_mm=sorted(opposite))


def generate(root):
    for record in (BUILD / "SHA256SUMS").read_text().splitlines():
        expected, name = record.split("  ", 1)
        if digest(BUILD / name) != expected:
            raise ValueError(f"Corrupt review file {name}")
    report = json.loads((BUILD / "HOLD.json").read_text())
    if report["review_inputs"] != review_inputs():
        raise ValueError("Stale review inputs")
    for pdf, source in [("assembly", "layout/placement"), ("board", "board")]:
        if digest(HW / f"leo68k-{pdf}.pdf") != digest(Path(f"build/review/{source}.pdf")):
            raise ValueError("Refresh drawings with make snapshot")
    if (report["board_sha256"] != digest(DESIGN[0]) or report["screen_markers"]
            or report["short_legends"] != 891 or report["checked_pickups"] != 475 or report["assembly"]["sides"] !=
            {"Top": 289, "Bottom": 186} or report["assembly"]["quote"] != 55):
        raise ValueError("Review board, supplier rules and assembly worksheet before refresh")
    hold = root / "HOLD"
    hold.mkdir()
    for name in FILES:
        shutil.copyfile(BUILD / name, hold / name)
    shutil.copyfile(Path("build/review/bom.csv"), root / "design-bom.csv")
    shutil.copyfile(DEST / "README.md", root / "README.md")
    with ZipFile(hold / "HOLD-Gerbers.zip") as z:
        if len(set(z.namelist())) != 13 or z.testzip():
            raise ValueError("Incomplete Gerber archive")
    settings = dict(status="HOLD", revision="E", source_commit=source_commit(),
                    inputs={str(p): digest(p) for p in INPUTS}, kicad=report["kicad"],
                    order=dict(service="Standard PCBA", boards=5, faces="Both", designs=1,
                               delivery="Single PCB", size_mm=[204, 155], material="FR-4",
                               thickness_mm=1.6, copper_um=[35, 35, 35, 35], finish="ENIG",
                               mask="green", silk="white", via_mm=[.15, .30],
                               via_treatment="two-sided tenting pending CAM approval",
                               rails_fiducials="required on supplier panel",
                               confirm_production_file=True),
                    assembly=report["assembly"], spacing=spacing(hold / "HOLD-CPL.csv"))
    (hold / "settings.json").write_text(json.dumps(settings, indent=2, sort_keys=True) + "\n")
    (root / "SHA256SUMS").write_text(checksums(root))
    verify(root)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("snapshot", "compare", "verify"))
    args = parser.parse_args()
    if args.action == "verify":
        verify(DEST)
        return
    with TemporaryDirectory() as tmp:
        fresh = Path(tmp)
        generate(fresh)
        if args.action == "snapshot":
            shutil.copytree(fresh, DEST, dirs_exist_ok=True)
        verify(DEST)
        if checksums(fresh) != checksums(DEST):
            raise ValueError("Snapshot differs from clean export")


if __name__ == "__main__":
    main()
