"""Placement-only KiCad board for the two CDCV304s. No routing or fabrication output."""
from collections import Counter
from math import sqrt
import json
import shutil
import subprocess
from xml.etree import ElementTree

from scripts.jlcpcb import PCB, write
from scripts.pair_schematic import DEST, PINS, ROWS, STUB_MM

# x, y in mm. Keep the CPU, all receiver packages, U2 and C9 in place.
PLACEMENT = {
    'U6': (161.9, 95.88, 0), 'C70': (164, 98.4, 180),
    'X1': (157.8, 90.95, 0), 'C8': (157.35, 93.35, 0),
    'TP2': (161.25, 91.0, 0), 'TP22': (165., 90., 0),
    'TP23': (166.9, 91.95, 0), 'TP24': (167., 106.5, 0),
    'R70': (157.37, 101.32, 180),
    'R71': (166.575, 102.55, 0), 'R72': (166.575, 101.79, 0),
    'R73': (166.575, 101.03, 0), 'R74': (166.575, 100.27, 0),
    'R75': (166.575, 99.51, 0), 'R76': (166.575, 98.75, 0),
    'R77': (157.26, 95.8, 180), 'R78': (157.26, 96.56, 180),
    'R79': (166.575, 97.98, 0), 'R80': (166.575, 97.22, 0),
    'R81': (166.575, 96.46, 0), 'R82': (166.575, 95.70, 0),
    'R83': (166.575, 94.94, 0), 'R84': (165.36, 93.39, 90),
    'R85': (164.60, 93.39, 90),
}


def octile(a, b):
    dx, dy = sorted(abs(x-y) for x, y in zip(a, b))
    return dy+(sqrt(2)-1)*dx


def populate(board, root, *, placement_only):
    import pcbnew as k
    parts = {p.get('ref'): p for p in root.findall('components/comp')}
    pins = {(p.get('ref'), p.get('pin')): net.get('name')
            for net in root.findall('nets/net') for p in net}
    for ref, (x, y, angle) in PLACEMENT.items():
        fp = board.FindFootprintByReference(ref)
        comp = parts[ref]
        if not fp:
            lib, name = comp.findtext('footprint').split(':')
            fp = k.FootprintLoad('/usr/share/kicad/footprints/'+lib+'.pretty', name)
            fp.SetFPID(k.LIB_ID(lib, name))
            fp.SetReference(ref)
            board.Add(fp)
        fp.SetPath(k.KIID_PATH(comp.find('sheetpath').get('tstamps') + comp.findtext('tstamps')))
        fp.SetPosition(k.VECTOR2I_MM(x, y))
        if ref == "TP23" and fp.IsFlipped():
            fp.Flip(fp.GetPosition(), k.FLIP_DIRECTION_TOP_BOTTOM)
        fp.SetOrientationDegrees(angle)
    for fp in board.GetFootprints():
        ref = fp.GetReference()
        if placement_only or ref in PLACEMENT:
            fp.Reference().SetVisible(False)
            fp.Value().SetVisible(False)
        if ref in parts:
            fp.SetValue(parts[ref].findtext('value'))
        for pad in fp.Pads():
            name = pins.get((ref, pad.GetNumber()))
            if name and name != pad.GetNetname():
                if not board.FindNet(name):
                    board.Add(k.NETINFO_ITEM(board, name))
                pad.SetNet(board.FindNet(name))


def layout():
    import pcbnew as k
    board = k.LoadBoard(str(PCB))
    root = ElementTree.parse(DEST/'netlist.xml')
    # Remove all routed copper and artwork from this scratch copy. It is for
    # courtyard and pad clearance only. Retain mechanical cutouts and keepouts.
    for track in list(board.GetTracks()):
        board.Delete(track)
    for index in reversed(range(board.GetAreaCount())):
        zone = board.GetArea(index)
        if not zone.GetIsRuleArea():
            board.Delete(zone)
    for drawing in list(board.GetDrawings()):
        if drawing.GetLayer() != k.Edge_Cuts:
            board.Delete(drawing)
    populate(board, root, placement_only=True)
    title = board.GetTitleBlock()
    title.SetTitle('Clock placement study only - NO COPPER - DO NOT ORDER')
    board.SetTitleBlock(title)
    text = k.PCB_TEXT(board)
    board.Add(text)
    text.SetText('U2 + U6   /   PLACEMENT ONLY   /   DO NOT ORDER')
    text.SetPosition(k.VECTOR2I_MM(165, 68))
    text.SetLayer(k.Cmts_User)
    path = DEST/PCB.name
    shutil.copyfile(PCB.with_suffix('.kicad_dru'), path.with_suffix('.kicad_dru'))
    k.SaveBoard(str(path), board)

    def point(pin):
        ref, n = pin.split('.')
        pad = board.FindFootprintByReference(ref).FindPadByNumber(n)
        return k.ToMM(pad.GetPosition())

    distances = []
    for j, (i, pin, mm, *_rest) in enumerate(ROWS):
        source = ('U2' if i < 4 else 'U6')+'.'+str(PINS[i%4])
        ref = f'R{70+j}'
        a = octile(point(source), point(ref+'.1'))
        b = octile(point(ref+'.2'), point(pin))
        distances.append((source, ref, pin, round(a, 4), round(b, 4), mm, round(mm-b, 4)))
    write(DEST/'placement.csv', ['driver', 'damper', 'sink', 'min_stub_mm', 'min_trace_mm',
                                'trial_trace_mm', 'spare_mm'], distances)
    print(*distances, sep='\n')
    report = DEST/'placement-drc.json'
    subprocess.run(['kicad-cli', 'pcb', 'drc', '--format', 'json', '--schematic-parity',
                    '-o', report, path], check=True)
    results = json.loads(report.read_text())
    print(Counter(v['type'] for v in results['violations']))
    if any(r[3] > STUB_MM or r[-1] < 0 for r in distances):
        raise SystemExit('Clock target below geometric minimum')
    if results['violations'] or results['schematic_parity']:
        raise SystemExit('Check placement and netlist')


if __name__ == '__main__':
    layout()
