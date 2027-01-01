"""Rebuild the full-board clock routing trial outside the release project."""
from collections import Counter
from hashlib import sha256
import shutil
import subprocess
from xml.etree import ElementTree

from scripts.jlcpcb import PCB, write
from scripts.pair_copper import DATA, OUT, additions, geometry
from scripts.pair_layout import populate
from scripts.pair_schematic import build, check, export_study


BASE = 'c6e02ab29867d4c55aec5a6738561bff8c10c7329f4a18514356bbe2e15a6188'


def verify(board):
    import pcbnew as k
    lengths, vias = Counter(), Counter()
    for track in board.GetTracks():
        name = track.GetNetname().split('/')[-1]
        if isinstance(track, k.PCB_VIA):
            vias[name] += 1
        else:
            lengths[name] += k.ToMM(track.GetLength())
    for net, (mm, count) in geometry().items():
        if abs(lengths[net]-mm) > .001 or vias[net] != count:
            raise ValueError(f'Clock copper mismatch on {net}')
    write(OUT/'routing.csv', ['net', 'track_mm', 'vias'],
          ((n, round(lengths[n], 4), vias[n]) for n in sorted(lengths.keys() | vias.keys())))
    print(f'{sum(vias.values())} vias on the complete board')


def route():
    import pcbnew as k
    path = OUT/PCB.name
    shutil.copyfile(PCB.with_suffix('.kicad_dru'), path.with_suffix('.kicad_dru'))
    if sha256(PCB.read_bytes()).hexdigest() != BASE:
        raise ValueError('Review copper edits against the changed Revision D board')
    board = k.LoadBoard(str(PCB))
    populate(board, ElementTree.parse(OUT/'netlist.xml'), placement_only=False)
    drop = set((DATA/'remove.txt').read_text().splitlines())
    for t in list(board.GetTracks()):
        key = t.m_Uuid.AsString()
        if key in drop:
            drop.remove(key)
            board.Delete(t)
    if drop:
        raise ValueError(f'{len(drop)} unknown copper UUIDs')
    for d in list(board.GetDrawings()):
        if isinstance(d, k.PCB_TEXT) and d.GetText() in ('U136 REF', 'U2 CLK', 'X1 16 MHz'):
            board.Delete(d)
    title = board.GetTitleBlock()
    title.SetTitle('Clock routing trial - DO NOT ORDER')
    board.SetTitleBlock(title)
    labels = {
        'TP2': (161.25, 89.7), 'TP22': (165, 88.72), 'TP23': (161.20, 92.38),
        'TP24': (166.9, 107.85), 'C171': (161.2, 93.56), 'C135': (154.5, 103.2),
        'C8': (155.3, 93.3), 'C70': (157.4, 98.65, 90),
        'R70': (155.1, 101.3), 'R77': (155.1, 95.8), 'R78': (155.1, 96.95),
        'U2 CLK': (154.45, 99.7), 'U6 CLK': (154.45, 98.3),
        'X1 16 MHz': (154.3, 89.95, 90), 'U136 REF': (153.25, 108.4, 90),
        'R85 R84': (153.4, 95.6, 90), 'R83-79 76-71': (154.7, 108.3, 90),
    }
    for name, (x, y, *angle) in labels.items():
        fp = board.FindFootprintByReference(name)
        if fp:
            field = fp.Reference()
            field.SetVisible(True)
            field.SetKeepUpright(False)
        else:
            field = k.PCB_TEXT(board)
            field.SetText(name)
            board.Add(field)
        field.SetLayer(k.F_SilkS)
        field.SetTextSize(k.VECTOR2I_MM(.64, .8))
        field.SetTextThickness(120000)
        field.SetTextAngle(k.EDA_ANGLE(angle[0] if angle else 0, k.DEGREES_T))
        field.SetPosition(k.VECTOR2I_MM(x, y))
    for net, x, y, a, b, layer, width in additions():
        if layer == 'via':
            t = k.PCB_VIA(board)
            t.SetPosition(k.VECTOR2I_MM(x, y))
            t.SetWidth(k.F_Cu, k.FromMM(width))
            t.SetDrill(150000)
            t.SetLayerPair(k.F_Cu, k.B_Cu)
        else:
            t = k.PCB_TRACK(board)
            t.SetLayer(board.GetLayerID(layer))
            t.SetWidth(k.FromMM(width))
            t.SetStart(k.VECTOR2I_MM(x, y))
            t.SetEnd(k.VECTOR2I_MM(a, b))
        t.SetNet(board.FindNet(net))
        board.Add(t)
    verify(board)
    board.BuildConnectivity()
    k.ZONE_FILLER(board).Fill(board.Zones())
    k.SaveBoard(str(path), board)
    subprocess.run(['kicad-cli', 'pcb', 'drc', '--format', 'json', '--schematic-parity',
                    '--exit-code-violations', '-o', OUT/'drc.json', path], check=True)


if __name__ == '__main__':
    export_study(build(routed=True), OUT)
    check(OUT)
    route()
