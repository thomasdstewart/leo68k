"""Place the D power section with KiCad 9. Do not write to the C project."""

import csv
from collections import Counter
import json
from pathlib import Path
import subprocess
import xml.etree.ElementTree as ET

import pcbnew as k

OUT = Path("build/rev-d")
MM = k.VECTOR2I_MM
DELTA = MM(0, 15)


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
            d.SetText(d.GetText().replace("REV C", "REV D").replace("220 x 135", "220 x 180")
                      .replace("J1 LOOM", "J1 TEST").replace("2026-12-26", "2026-12-29"))
    for ref, x in (("H1", 55), ("H2", 265)):
        b.FindFootprintByReference(ref).SetPosition(MM(x, 25))
    j = b.FindFootprintByReference("J1")
    j.SetValue("RAIL TEST")
    j.SetFPID(k.LIB_ID("PD", "Rail_Test_2x05"))
    b.FindNet("/Power/MR#").SetNetname("MR#")
    for text, x, y in (("J9  PD 20V 3A", 130, 24), ("J10  PD NVM", 90, 29),
                       ("1 SCL", 95, 32), ("2 SDA", 95, 34.54), ("3 GND", 95, 37.08)):
        label = k.PCB_TEXT(b)
        label.SetText(text)
        label.SetLayer(k.F_SilkS)
        label.SetTextSize(MM(1, 1))
        label.SetTextThickness(k.FromMM(.16))
        label.SetPosition(MM(x, y))
        b.Add(label)
    return before


def place(b):
    tree = ET.parse(OUT/"net.xml")
    pins = {(p.get("ref"), p.get("pin")): net.get("name")
            for net in tree.findall("nets/net") for p in net}
    parts = {p.get("ref"): p for p in tree.findall("components/comp")}
    nets = {str(n.GetNetname()): n for n in b.GetNetInfo().NetsByNetcode().values()}
    occupied = [(0, 0, 9.5, 10), (209, 0, 220, 11)]
    with (OUT/"supply.csv").open() as stream:
        rows = list(csv.DictReader(stream))
    # Place the fixed inlet and converters before nearby support parts.
    offsets = sorted(((i, j) for i in range(-48, 49) for j in range(-48, 49)),
                     key=lambda p: p[0]**2 + p[1]**2)
    for row in sorted(rows, key=lambda r: (r["fixed"] == "0", r["ref"][0] in "RC")):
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
        if ref == "J9":
            f.SetOrientationDegrees(180)
        if ref == "U301":
            f.Reference().SetLayer(k.F_Fab)
            f.Reference().SetTextSize(MM(0.55, 0.55))
            f.Reference().SetTextThickness(k.FromMM(.09))
            f.Reference().SetVisible(True)
        b.Add(f)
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
        box = f.GetBoundingBox(False, False)
        left, top = k.ToMM(box.GetLeft()), k.ToMM(box.GetTop())
        right, bottom = k.ToMM(box.GetRight()), k.ToMM(box.GetBottom())
        for dx, dy in offsets:
            x, y = float(row["target_x"])+dx, float(row["target_y"])+dy
            a, c, e, g = x+left-.5, y+top-.5, x+right+.5, y+bottom+.5
            if (ref != "J9" and min(a, c, 220-e, 43-g) < 1 or
                    any(a < r and e > l and c < d and g > u for l, u, r, d in occupied)):
                continue
            assert not int(row["fixed"]) or not (dx or dy), (ref, dx, dy, a, c, e, g)
            f.SetPosition(MM(50+x, 20+y))
            occupied.append((a, c, e, g))
            row.update(x=x, y=y)
            break
        else:
            raise ValueError(f"No placement for {ref} {left,top,right,bottom}")
    with (OUT/"placement.csv").open("w") as stream:
        writer = csv.DictWriter(stream, fieldnames="ref value footprint group x y".split(),
                                extrasaction="ignore", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def main():
    b = k.LoadBoard("hardware/leo68k.kicad_pcb")
    before = extend(b)
    place(b)
    k.ZONE_FILLER(b).Fill(b.Zones())
    pcb = OUT/"leo68k.kicad_pcb"
    k.SaveBoard(str(pcb), b)
    pcb.write_text(pcb.read_text().replace('(paper "A4")', '(paper "A3")')
                   .replace('(rev "C")', '(rev "D")').replace('2026-12-26', '2026-12-29'))
    del b
    b = k.LoadBoard(str(OUT/"leo68k.kicad_pcb"))
    after = routes(b)
    assert Counter({((x,y+DELTA.y), (u,v+DELTA.y), *etc): count
                    for ((x,y), (u,v), *etc), count in before.items()}) == after
    print(len(b.GetFootprints()), "footprints,", sum(after.values()), "unchanged tracks and vias")
    for args in (["drc", "--schematic-parity", "--format", "json", "-o", "drc.json"],
                 ["export", "pdf", "--black-and-white", "--layers", "F.Fab,F.Silkscreen,Edge.Cuts",
                  "-o", "placement.pdf"]):
        subprocess.run(["kicad-cli", "pcb", *args, "leo68k.kicad_pcb"], cwd=OUT, check=True)
    drc = json.loads((OUT/"drc.json").read_text())
    with (OUT/"placement.csv").open() as stream:
        added = {row["ref"] for row in csv.DictReader(stream)}
    # During 14Q only the new circuit may have airwires.
    for gap in drc["unconnected_items"]:
        assert any(added.intersection(i["description"].split()) for i in gap["items"]), gap
    print(len(drc["unconnected_items"]), "open connections")
    print(Counter(v["type"] for v in drc["violations"]))
    assert not drc["schematic_parity"] and not drc["violations"]


if __name__ == "__main__":
    main()
