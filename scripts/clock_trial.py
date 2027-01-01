"""Isolated, routed 14T tuning build. Do not modify the order snapshot."""
from collections import Counter
from pathlib import Path
import shutil
import subprocess
from xml.etree import ElementTree

from scripts.kicad import HW
from scripts.jlcpcb import REVIEW, write
from scripts.schematic import LegacyBoard as Board
from scripts.integrated import draw_supply

DEST = Path('build/clock-trial')
VALUES = dict(R70='15', R71='33', R72='22', R73='27', R74='6R8', R75='16R5',
              C70='10p', C71='27p')


class Trial(Board):
    def part(self, ref, value, *args, **kwargs):
        if ref == 'U2':
            *parts, nets = args
            if nets.split()[-1] != 'CLK.3':
                raise ValueError('Check U2 pin order')
            args = (*parts, nets+'S')
        super().part(ref, VALUES.get(ref, value), *args, **kwargs)

    def cpu(self):
        super().cpu()
        self.part('R75', VALUES['R75'], 301, 173, '1 2', 'pp', 'CLK.3S CLK.3',
                  symbol='R', footprint='Resistor_SMD:R_0201_0603Metric')
        for ref, x, net in [('C70', 234, 'CLK.1'), ('C71', 267, 'CLK.2')]:
            self.part(ref, VALUES[ref], x, 190, '1 2', 'pp', [net, 'GND'],
                      symbol='C', footprint='Capacitor_SMD:C_0201_0603Metric')


def schematic():
    DEST.mkdir(parents=True, exist_ok=True)
    for ext in ('kicad_sch', 'kicad_pro', 'kicad_dru'):
        shutil.copyfile(HW/f'leo68k.{ext}', DEST/f'leo68k.{ext}')
    for table in ('fp-lib-table', 'sym-lib-table'):
        shutil.copyfile(HW/table, DEST/table)
    for library in ('Leo.pretty', 'supply/PD.pretty'):
        shutil.copytree(HW/library, DEST/library, dirs_exist_ok=True)
    project = Trial()
    for draw in (project.power, project.cpu, project.dram, project.control, project.io):
        draw()
    draw_supply(project)
    for path, text in project.files():
        (DEST/path.name).write_text(text)
    subprocess.run(['kicad-cli', 'sch', 'export', 'netlist', '--format', 'kicadxml',
                    '-o', DEST/'netlist.xml', DEST/'leo68k.kicad_sch'], check=True)


def route():
    import pcbnew as k
    pt = k.VECTOR2I_MM
    board = k.LoadBoard(str(HW/'leo68k.kicad_pcb'))
    root = ElementTree.parse(DEST/'netlist.xml')
    pins = {(p.get('ref'), p.get('pin')): net.get('name') for net in root.findall('nets/net') for p in net}
    parts = {p.get('ref'): p for p in root.findall('components/comp')}
    name = pins['R75', '1']
    board.Add(k.NETINFO_ITEM(board, name))
    board.FindFootprintByReference('U2').FindPadByNumber('8').SetNet(board.FindNet(name))
    for ref in ('R70', 'R71', 'R72', 'R73', 'R74'):
        board.FindFootprintByReference(ref).SetValue(VALUES[ref])

    def mount(ref, x, y, angle, lx, ly, back=False):
        comp = parts[ref]
        lib, part = comp.findtext('footprint').split(':')
        fp = k.FootprintLoad('/usr/share/kicad/footprints/'+lib+'.pretty', part)
        fp.SetFPID(k.LIB_ID(lib, part))
        fp.SetReference(ref)
        fp.SetValue(VALUES[ref])
        fp.SetPath(k.KIID_PATH(comp.find('sheetpath').get('tstamps') + comp.findtext('tstamps')))
        board.Add(fp)
        fp.SetPosition(pt(x, y))
        if back:
            fp.Flip(fp.GetPosition(), k.FLIP_DIRECTION_TOP_BOTTOM)
        fp.SetOrientationDegrees(angle)
        fp.Value().SetVisible(False)
        field = fp.Reference()
        field.SetTextSize(pt(.64, .8))
        field.SetTextThickness(150000)
        field.SetTextAngle(k.EDA_ANGLE(90, k.DEGREES_T))
        field.SetPosition(pt(lx, ly))
        for pad in fp.Pads():
            if pad.GetNumber():
                pad.SetNet(board.FindNet(pins[ref, pad.GetNumber()]))


    mount('R75', 164.60, 95.90, 90, 163.50, 97.1)
    mount('C70', 166.55, 100.12, 180, 165.36, 98.22)
    mount('C71', 168.20, 109.3, 180, 167.72, 110.85, True)
    track, = [t for t in board.GetTracks() if t.GetNetname() == 'CLK.3'
              and k.ToMM(t.GetStart()) == (164.9, 93.1) and k.ToMM(t.GetEnd()) == (164.9, 100.)]
    track.SetEnd(pt(164.9, 95.28))

    def connect(ref, pin, layer, *points):
        start = board.FindFootprintByReference(ref).FindPadByNumber(pin).GetPosition()
        for x, y in points:
            t = k.PCB_TRACK(board)
            t.SetLayer(layer)
            t.SetWidth(100000)
            t.SetNet(board.FindNet(pins[ref, pin]))
            t.SetStart(start)
            t.SetEnd(pt(x, y))
            board.Add(t)
            start = pt(x, y)

    connect('R75', '2', k.F_Cu, (164.9, 95.28))
    connect('R75', '1', k.F_Cu, (164.9, 96.52), (164.9, 100))
    connect('C70', '1', k.F_Cu, (167.25, 100.5))
    connect('C70', '2', k.F_Cu, (166., 100.35), (166., 100.7))
    connect('C71', '1', k.B_Cu, (169.30, 109.30))
    connect('C71', '2', k.B_Cu, (168.2, 109.62), (168.2, 110.))
    k.ZONE_FILLER(board).Fill(board.Zones())
    k.SaveBoard(str(DEST/'leo68k.kicad_pcb'), board)


def check_netlist():
    def read(path):
        root = ElementTree.parse(path)
        pins = {(p.get('ref'), p.get('pin')): n.get('name')
                for n in root.findall('nets/net') for p in n}
        values = {p.get('ref'): p.findtext('value') for p in root.findall('components/comp')}
        return pins, values

    pins, values = read(REVIEW/'netlist.xml')
    pins.update({('U2', '8'): '/CPU/CLK.3S', ('R75', '1'): '/CPU/CLK.3S',
                 ('R75', '2'): 'CLK.3', ('C70', '1'): 'CLK.1', ('C71', '1'): 'CLK.2',
                 ('C70', '2'): 'GND', ('C71', '2'): 'GND'})
    if read(DEST/'netlist.xml') != (pins, values | VALUES):
        raise ValueError('Unexpected trial schematic changes or stale component values')


def check_sections(board):
    import pcbnew as k
    from scripts.clock_tree import SECTIONS_MM_VIAS
    expected = SECTIONS_MM_VIAS | {'/CPU/CLK.3S': (3.9043, 0), 'CLK.3': (19.4833, 2),
                                   'CLK.1': (19.7875, 2), 'CLK.2': (21.1725, 2)}
    mm, vias = Counter(), Counter()
    for track in board.GetTracks():
        net = track.GetNetname()
        if net in expected:
            if isinstance(track, k.PCB_VIA):
                vias[net] += 1
            else:
                mm[net] += k.ToMM(track.GetLength())
    for net, (length, count) in expected.items():
        if abs(mm[net]-length) > .00051 or vias[net] != count:
            raise ValueError(f'Recheck trial topology on {net}')


def verify():
    import pcbnew
    from scripts.coupling import extract

    pcb, sch = DEST/'leo68k.kicad_pcb', DEST/'leo68k.kicad_sch'
    for kind, rule, path, options in [('sch', 'erc', sch, []),
                                      ('pcb', 'drc', pcb, ['--schematic-parity'])]:
        subprocess.run(['kicad-cli', kind, rule, *options, '--exit-code-violations',
                        '-o', DEST/f'{rule}.rpt', path], check=True)
    check_netlist()
    board = pcbnew.LoadBoard(str(pcb))
    check_sections(board)
    write(DEST/'coupling.csv', ['net', 'mm', 'min_width', 'max_width', 'land_mm2',
                                'parallel_mm', 'neighbour', 'longest_total_mm'],
          extract(board))
    subprocess.run(['kicad-cli', 'sch', 'export', 'pdf', '-o', DEST/'trial.pdf', sch], check=True)


if __name__ == '__main__':
    (DEST/'coupling.csv').unlink(missing_ok=True)
    schematic()
    route()
    verify()
