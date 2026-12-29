"""14R offline review of the filled D board. No supplier or release outputs."""

from collections import Counter
from itertools import combinations
import json
from math import dist
from pathlib import Path

import pcbnew as k

from scripts.integrated import OUT
from scripts.jlcpcb import aperture_clearance, check_legends, read, write


def assembly(board):
    # Use the frozen C population decisions. Replace only the coordinates
    # from the new board, then add D components except the J10 probe holes.
    refs = {r["Designator"] for r in read(Path("hardware/jlcpcb/HOLD/HOLD-CPL.csv"))}
    refs.update(r["ref"] for r in read(OUT/"placement.csv") if r["ref"] != "J10")
    centres, offsets = [], []
    for f in board.GetFootprints():
        ref = f.GetReference()
        if f.GetAttributes() & k.FP_SMD:
            dx, dy = k.ToMM(f.GetCenter() - f.GetPosition())
            if max(abs(dx), abs(dy)) >= .05:
                offsets.append((ref, dx, -dy))
        if ref not in refs:
            continue
        point = k.ToMM(f.GetPosition())
        if f.GetAttributes() & k.FP_THROUGH_HOLE:
            pins = [k.ToMM(p.GetPosition()) for p in f.Pads() if p.GetNumber()]
            point = [sum(v)/len(v) for v in zip(*pins)]
        centres.append((ref, f.IsFlipped(), point))
    assert len(centres) == len(refs)
    close = []
    minimum = 220
    for (r, face, a), (s, other, b) in combinations(sorted(centres), 2):
        gap = dist(a, b)
        if face == other:
            minimum = min(minimum, gap)
        elif gap < .2:
            close.append((r, s, round(gap, 5)))
    write(OUT/"origin-review.csv", ["ref", "dx", "dy_up"], sorted(offsets))
    return dict(centres=len(centres), offsets=len(offsets), opposite=close,
                minimum_same_side=round(minimum, 5), legends=check_legends(board, OUT))


def apertures(board):
    all_sites = set()
    data = {}
    for kind in ("paste", "mask"):
        data[kind] = aperture_clearance(board, OUT, mask=kind == "mask")
        rows = read(OUT/f"via-{kind}.csv")
        sites = {(r["via_x_mm"], r["via_y_mm"]) for r in rows}
        all_sites.update(sites)
        data[kind]["sites"] = len(sites)
    data["union"] = len(all_sites)
    return data


def check_planes(board):
    """Check the saved fill itself, including drills inside unrelated copper."""
    clearance = board.GetDesignSettings().m_HoleClearance
    assert clearance >= k.FromMM(.2)
    vias = [t for t in board.GetTracks() if isinstance(t, k.PCB_VIA)]
    checked = 0
    for zone in board.Zones():
        if zone.GetIsRuleArea():
            continue
        layer = k.In1_Cu if zone.IsOnLayer(k.In1_Cu) else k.In2_Cu
        fill = zone.GetFilledPolysList(layer)
        assert fill.OutlineCount(), zone.GetNetname()
        for via in vias:
            if via.GetNetCode() == zone.GetNetCode():
                continue
            if fill.Collide(via.GetPosition(), via.GetDrillValue() // 2 + clearance):
                raise ValueError(f"{via.GetNetname()} via at {k.ToMM(via.GetPosition())}"
                                 f" too close to {zone.GetNetname()} fill")
            checked += 1
    return checked


def copper(board):
    vias, lengths = Counter(), Counter()
    refs = {layer: [z for z in board.Zones() if z.IsOnLayer(layer) and not z.GetIsRuleArea()]
            for layer in (k.In1_Cu, k.In2_Cu)}
    spans = []
    for item in board.GetTracks():
        name = item.GetNetname()
        if isinstance(item, k.PCB_VIA):
            vias[k.ToMM(item.GetWidth(k.F_Cu)), k.ToMM(item.GetDrillValue())] += 1
            continue
        if name not in ("CLK.0", "/Supply/CLK_TAP", "/Supply/BUCK_SW", "AUX"):
            continue
        layer = item.GetLayer()
        plane = k.In2_Cu if layer == k.B_Cu else k.In1_Cu
        length = k.ToMM(item.GetLength())
        samples = int(length/.05)+1
        a, b = item.GetStart(), item.GetEnd()
        for i in range(samples):
            t = (i+.5)/samples
            p = k.VECTOR2I(round(a.x+t*(b.x-a.x)), round(a.y+t*(b.y-a.y)))
            zone = next((z.GetNetname() for z in refs[plane] if z.HitTestFilledArea(plane, p)), "gap")
            lengths[name, item.GetLayerName(), zone] += length/samples
    for key, mm in sorted(lengths.items()):
        spans.append((*key, round(mm, 4)))
    write(OUT/"references.csv", ["net", "layer", "projection", "mm"], spans)
    return {f"{w}/{d}": count for (w, d), count in sorted(vias.items())}


def main():
    board = k.LoadBoard(str(OUT/"leo68k.kicad_pcb"))
    report = dict(assembly=assembly(board), apertures=apertures(board), vias=copper(board),
                  drill_plane_checks=check_planes(board))
    (OUT/"review.json").write_text(json.dumps(report, indent=2)+"\n")
    print(report)


if __name__ == "__main__":
    main()
