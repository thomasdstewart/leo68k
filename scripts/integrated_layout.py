"""Place and route the D power section with KiCad 9. Do not write to the C project."""

import csv
from collections import Counter
import json
from pathlib import Path
import subprocess
import xml.etree.ElementTree as ET

import pcbnew as k

from scripts.integrated_copper import route
from scripts import supply_silk

OUT = Path("build/rev-d")
MM = k.VECTOR2I_MM
# The C outline runs from y=50 to y=185. Keep the new north edge at y=20.
STRIP = 20
HEIGHT = 135 + STRIP
DELTA = MM(0, 20 + STRIP - 50)

# Board-relative footprint anchors in mm. Positions follow the pin banks,
# especially VIN/OUT on the left of U302 and SW/PVIN on opposite sides of U306.
POSITIONS = {
    # Inlet, programming access and PD controller
    "J9": (32, 3.675), "J10": (20, 8), "U300": (41.8, 10.1),
    "C300": (32, 11.4), "C301": (44.6, 3.5), "C302": (40.4, 3.5),
    "R300": (38, 16.5), "R301": (29, 16.5),
    # Reverse side at J9. The left and right CC pads swap when flipped.
    "D301": (32, 10), "D302": (33.25, 4.1), "D303": (30.25, 4.1),
    # Contract interlocks
    "Q300": (49, 9.5), "Q301": (49, 15),
    "R302": (49, 3), "R303": (49, 5.6),
    "R304": (44.5, 14.6), "R305": (44.5, 17.7),
    # eFuse. Keep C304 on the inlet side and D300 on the protected side.
    "U301": (60, 9), "C304": (55.8, 9), "D300": (66.5, 9),
    "R306": (54, 3), "R307": (54, 5.6), "R308": (59, 3), "R309": (59, 5.6),
    "R310": (55, 12.5), "R311": (55, 15.1), "R312": (63.5, 3),
    "C303": (60, 12.5), "R313": (60, 15.1), "R314": (60, 17.7),
    # Clock veto and I/O enable
    "U305": (82, 9), "C319": (87, 9), "Q302": (87, 14),
    "R320": (77, 9), "R321": (77, 12), "R322": (77, 6),
    "R323": (82, 13), "R324": (82, 16), "R325": (87, 6),
    # Clock regulator and retriggerable detector, below the IN20 corridor
    "U303": (104, 7.6), "C315": (101, 3.9), "C316": (107, 3.9),
    "U304": (104, 14.5), "C317": (105.5, 11.2), "R317": (108.35, 83.15),
    "R318": (110, 10.4), "C318": (110, 13), "R319": (110, 16),
    # 5 V module. Put the small high-frequency bypasses closest to pins 1 and 11.
    "U302": (151, 10), "R315": (137, 8.5), "R316": (137, 11.2),
    "C305": (131.5, 10), "C310": (137, 4), "C314": (137, 16),
    "C306": (115.5, 3.25), "C307": (121.25, 3.25),
    "C308": (127, 3.25), "C309": (132.75, 3.25),
    "C311": (130.5, 16), "C312": (120.5, 16), "C313": (123, 10),
    # 3.3 V buck. Point the switch end of the inductor at U306.
    "U306": (173, 9), "L300": (167, 9), "C323": (167, 14),
    "C321": (179, 8), "C322": (174, 5), "C320": (179, 12),
    "R326": (173, 13), "R327": (173, 16),
    # Reset window
    "U307": (192, 9), "C324": (197, 9), "Q303": (197, 14),
    "R328": (187, 9), "R329": (187, 12), "R330": (192, 13),
    "R331": (192, 16), "R332": (202, 12), "R333": (202, 15),
}
BACK = {"D301", "D302", "D303", "R317"}
ROTATION = {"R317": -90, "D302": 90, "D303": 90, "J9": 180, "C310": -90, "C314": 90, "L300": 180,
            "C311": 180, "C312": 180, "C313": 180, "C322": 180, "C323": 180}


def routes(b):
    def point(p):
        return p.x, p.y
    return Counter((point(t.GetStart()), point(t.GetEnd()), t.GetLayer(), t.GetWidth(k.F_Cu) if isinstance(t, k.PCB_VIA) else t.GetWidth(),
                    t.GetNetname().split("/")[-1], t.GetDrillValue() if isinstance(t, k.PCB_VIA) else 0)
                   for t in b.GetTracks())


def extend(b):
    before = routes(b)
    for item in [*b.GetFootprints(), *b.GetTracks(), *b.GetDrawings(), *b.Zones()]:
        item.Move(DELTA)
    for d in b.GetDrawings():
        if d.GetLayer() == k.Edge_Cuts:
            d.SetStart(MM(50, 20))
        if isinstance(d, k.PCB_TEXT):
            if "ENGINEERING HOLD" in d.GetText() and d.GetLayer() in (k.F_Fab, k.B_Fab):
                d.SetPosition(MM(160, 15))
            d.SetText(d.GetText().replace("REV C", "REV D").replace("220 x 135", f"220 x {HEIGHT}")
                      .replace("J1 LOOM", "J1 TEST").replace("2026-12-26", "2026-12-29"))
    for ref, x in (("H1", 55), ("H2", 265)):
        b.FindFootprintByReference(ref).SetPosition(MM(x, 25))
    b.FindFootprintByReference("TP21").Reference().SetPosition(MM(157.45, 99.4))
    j = b.FindFootprintByReference("J1")
    j.SetValue("RAIL TEST")
    j.SetFPID(k.LIB_ID("PD", "Rail_Test_2x05"))
    b.FindNet("/Power/MR#").SetNetname("MR#")
    jx, jy = POSITIONS["J10"]
    for text, x, y in (("J9  PD 20V 3A", 24.2, 7.5),
                       ("J10  PD NVM", jx-3, jy-4), ("1 SCL", jx-5.5, jy),
                       ("2 SDA", jx-5.5, jy+2.54), ("3 GND", jx-5.5, jy+5.08)):
        label = k.PCB_TEXT(b)
        label.SetText(text)
        if text.startswith("J9"):
            label.SetTextAngle(k.EDA_ANGLE(90, k.DEGREES_T))
        label.SetLayer(k.F_SilkS)
        label.SetTextSize(MM(1, 1))
        label.SetTextThickness(k.FromMM(.16))
        label.SetPosition(MM(50+x, 20+y))
        b.Add(label)
    return before


def place(b):
    tree = ET.parse(OUT/"net.xml")
    pins = {(p.get("ref"), p.get("pin")): net.get("name")
            for net in tree.findall("nets/net") for p in net}
    parts = {p.get("ref"): p for p in tree.findall("components/comp")}
    nets = {str(n.GetNetname()): n for n in b.GetNetInfo().NetsByNetcode().values()}
    occupied = {"H1": (0, 0, 10, 10), "H2": (210, 0, 220, 10)}
    with (OUT/"supply.csv").open() as stream:
        rows = list(csv.DictReader(stream))
    assert {row["ref"] for row in rows} == POSITIONS.keys()
    for row in rows:
        ref = row["ref"]
        lib, name = row["footprint"].split(":")
        directory = OUT if lib == "PD" else Path("/usr/share/kicad/footprints")
        f = k.FootprintLoad(str(directory/(lib+".pretty")), name)
        assert f, name
        f.SetFPID(k.LIB_ID(lib, name))
        f.SetReference(ref)
        f.SetValue(row["value"])
        comp = parts[ref]
        f.SetPath(k.KIID_PATH(comp.find("sheetpath").get("tstamps")+comp.findtext("tstamps")))
        f.Reference().SetVisible(False)
        f.Value().SetVisible(False)
        b.Add(f)
        if ref in BACK:
            f.Flip(f.GetPosition(), k.FLIP_DIRECTION_TOP_BOTTOM)
        angle = ROTATION.get(ref, 0)
        f.SetOrientationDegrees(angle)
        if ref == "U301":
            f.Reference().SetLayer(k.F_Fab)
            f.Reference().SetTextSize(MM(0.55, 0.55))
            f.Reference().SetTextThickness(k.FromMM(.09))
            f.Reference().SetVisible(True)
        actual = {p.GetNumber() for p in f.Pads() if p.GetNumber()}
        expected = {pin for part, pin in pins if part == ref}
        assert actual == expected, (ref, actual ^ expected)
        for p in f.Pads():
            if not p.GetNumber():
                continue
            signal = pins[ref, p.GetNumber()]
            if signal not in nets:
                n = k.NETINFO_ITEM(b, signal)
                b.Add(n)
                nets[signal] = n
            p.SetNet(nets[signal])
        x, y = POSITIONS[ref]
        f.SetPosition(MM(50+x, 20+y))
        row.update(x=x, y=y, angle=angle, side="B" if ref in BACK else "F")
        if ref in BACK:
            continue  # Back placements checked by DRC against the populated board.
        # Reserve 1 mm between footprint boxes, including courtyards. Only
        # the USB-C shell may project beyond the north edge.
        box = f.GetBoundingBox(False, False)
        left, top = k.ToMM(box.GetLeft())-50, k.ToMM(box.GetTop())-20
        right, bottom = k.ToMM(box.GetRight())-50, k.ToMM(box.GetBottom())-20
        assert min(left, 220-right, STRIP-bottom) >= 1.5, (ref, left, right, bottom)
        assert top >= (-0.54 if ref == "J9" else 1.5), (ref, top)
        for other, (west, north, east, south) in occupied.items():
            gap = max(left-east, west-right, top-south, north-bottom)
            assert gap >= 1, (ref, other, gap)
        occupied[ref] = left, top, right, bottom
    with (OUT/"placement.csv").open("w") as stream:
        writer = csv.DictWriter(stream, fieldnames="ref value footprint group x y angle side".split(),
                                lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def main():
    b = k.LoadBoard("hardware/leo68k.kicad_pcb")
    before = extend(b)
    place(b)
    supply_silk.apply(b)
    route(b)
    # Reload before the fill so the layer and connectivity caches include
    # all new vias. A stale fill can bury vias in unrelated plane copper.
    pcb = OUT/"leo68k.kicad_pcb"
    k.SaveBoard(str(pcb), b)
    del b
    b = k.LoadBoard(str(pcb))
    b.BuildConnectivity()
    k.ZONE_FILLER(b).Fill(b.Zones())
    k.SaveBoard(str(pcb), b)
    pcb.write_text(pcb.read_text().replace('(paper "A4")', '(paper "A3")')
                   .replace('(rev "C")', '(rev "D")').replace('2026-12-26', '2026-12-29'))
    del b
    b = k.LoadBoard(str(OUT/"leo68k.kicad_pcb"))
    outline, = (d for d in b.GetDrawings() if d.GetLayer() == k.Edge_Cuts)
    assert outline.GetStart() == MM(50, 20) and outline.GetEnd() == MM(270, 20+HEIGHT)
    for ref, x, y in (("H1", 55, 25), ("H2", 265, 25),
                      ("H3", 55, 15+HEIGHT), ("H4", 265, 15+HEIGHT)):
        assert b.FindFootprintByReference(ref).GetPosition() == MM(x, y), ref
    print(f"Outline 220 x {HEIGHT} mm with four 5 mm corner offsets")
    after = routes(b)
    inherited = Counter({((x,y+DELTA.y), (u,v+DELTA.y), *etc): count
                    for ((x,y), (u,v), *etc), count in before.items()})
    assert not (inherited - after)
    print(len(b.GetFootprints()), "footprints,", sum(inherited.values()), "inherited tracks and vias")
    subprocess.run(["kicad-cli", "pcb", "drc", "--schematic-parity", "--format", "json",
                    "-o", "drc.json", "leo68k.kicad_pcb"], cwd=OUT, check=True)
    drc = json.loads((OUT/"drc.json").read_text())
    print(len(drc["unconnected_items"]), "open connections")
    print(Counter(v["type"] for v in drc["violations"]))
    assert not drc["schematic_parity"] and not drc["violations"] and not drc["unconnected_items"]


if __name__ == "__main__":
    main()
