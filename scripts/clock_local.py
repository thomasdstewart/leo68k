"""Rebuild the rejected one-via CK10 trial in an isolated KiCad project."""
from contextlib import chdir
from pathlib import Path
import shutil
import subprocess

from scripts.jlcpcb import LAYOUT, OUT, PCB, REVIEW
from scripts.pair_copper import geometry

TRIAL = Path('build/clock-local')
VIA = (171.6, 101.7)
FRONT = [(166.9, 97.2), (167.2, 97.2), (167.5, 96.9), (170.275, 96.9),
         (171.6, 98.225), VIA]
BACK = [VIA, (171.375, 101.925), (171.375, 104.7), (171.925, 105.25),
        (171.925, 105.75), (169.75, 107.925), (169.1, 107.925)]


def reroute(board):
    import pcbnew as k
    tracks = [t for t in board.GetTracks() if t.GetNetname() == 'CK10']
    via, = [t for t in tracks if isinstance(t, k.PCB_VIA)]
    if k.ToMM(via.GetPosition()) != VIA:
        raise ValueError('CK10 via moved')
    for t in tracks:
        if not isinstance(t, k.PCB_VIA):
            board.Delete(t)
    for layer, points in ((k.F_Cu, FRONT), (k.B_Cu, BACK)):
        for a, b in zip(points, points[1:]):
            track = k.PCB_TRACK(board)
            track.SetLayer(layer)
            track.SetWidth(k.FromMM(.1))
            track.SetStart(k.VECTOR2I_MM(*a))
            track.SetEnd(k.VECTOR2I_MM(*b))
            track.SetNet(board.FindNet('CK10'))
            board.Add(track)
    board.BuildConnectivity()
    k.ZONE_FILLER(board).Fill(board.Zones())


def main():
    import pcbnew as k
    from scripts import layout, pair_route
    from scripts.clock_return import exposure

    baseline = geometry()
    if round(baseline['CK10'][0], 3) != 17.205:
        raise ValueError('Use the original Revision E artwork')
    for path in [*PCB.parent.glob('*.kicad_sch'), PCB, PCB.with_suffix('.kicad_pro'),
                 PCB.with_suffix('.kicad_dru'), PCB.with_suffix('.kicad_sym'),
                 PCB.parent/'fp-lib-table', PCB.parent/'sym-lib-table', REVIEW/'netlist.xml']:
        (TRIAL/path).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, TRIAL/path)
    for lib in (PCB.parent/'Leo.pretty', PCB.parent/'supply/PD.pretty'):
        shutil.copytree(lib, TRIAL/lib, dirs_exist_ok=True)
    with chdir(TRIAL):
        board = k.LoadBoard(str(PCB))
        reroute(board)
        k.SaveBoard(str(PCB), board)
        subprocess.run(['kicad-cli', 'pcb', 'drc', '--schematic-parity', '--exit-code-violations',
                        '-o', 'drc.rpt', PCB], check=True)
        LAYOUT.mkdir(exist_ok=True, parents=True)
        OUT.mkdir(exist_ok=True, parents=True)
        pair_route.extract(board)
        trial = geometry()
        if trial != baseline | {'CK10': trial['CK10']} or trial['CK10'][1] != 1:
            raise ValueError('Unexpected changes outside CK10 or extra vias')
        layout.plane_coverage(board, OUT)
        gap = sum(b-a for a, b in exposure()['CK10'])
        print('CK10 length, vias, gap mm', *trial['CK10'], gap)
        if abs(trial['CK10'][0]-16.945) > .001 or abs(gap-7.126) > .001:
            raise ValueError('Check trial dimensions and zone fill')


if __name__ == '__main__':
    main()
