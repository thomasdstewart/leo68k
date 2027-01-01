"""Generate an independent seven-page KiCad project for electrical review only."""
import shutil
import subprocess
from xml.etree import ElementTree

from scripts.clock_mesh import DEST, FEED, LEAVES, OUTPUTS, PROBES
from scripts.integrated import draw_supply
from scripts.jlcpcb import REVIEW, write
from scripts.kicad import HW
from scripts.schematic import LegacyBoard as Board
from scripts.mesh_checks import INPUT_R, INPUT_C

SINKS = {'U1.E1' if pin == 'CPU' else pin: f'CK{i:02}' for i, (pin, *_) in enumerate(LEAVES)}
PINS = 'CLKIN 1G Y0 GND VDD Y4 GND Y6 VDD Y9 GND Y11 VDD Y10 GND Y8 Y7 VDD Y5 GND Y2 VDD Y3 Y1'.split()
CAP = 'Capacitor_SMD:C_0402_1005Metric'
RES = 'Resistor_SMD:R_0201_0603Metric'


class Mesh(Board):
    def part(self, ref, value, x, y, names, kinds, nets, **kwargs):
        if ref == 'U2' or ref in {'R70', 'R71', 'R72', 'R73', 'R74'}:
            return
        if ref == 'C9':
            kwargs['footprint'] = CAP
        if ref in ('TP21', 'TP22', 'TP23', 'TP24'):
            value = nets = f'CK{PROBES[int(ref[-1])-1]:02}'
        nets = nets.split() if isinstance(nets, str) else list(nets)
        numbers = kwargs.get('numbers') or range(1, len(nets)+1)
        for i, number in enumerate(numbers):
            if (key := f'{ref}.{number}') in SINKS:
                if not nets[i].startswith('CLK.'):
                    raise ValueError(f'Review existing clock pin {key}')
                nets[i] = SINKS[key]
        super().part(ref, value, x, y, names, kinds, nets, **kwargs)

    def note(self, x, y, text, size=1.4):
        if text.startswith('X1   /'):
            text = 'X1   /   16 MHz    /    CLK.0 spine study below'
        super().note(x, y, text, size)

    def cpu(self):
        super().cpu()
        self.pages['CPU'] = 'A2'
        self.note(17, 222, 'CLOCK STUDY ONLY    /    No PCB    /    Confirm output sharing with TI before routing', 2.)
        self.note(148, 36, 'U6 and U2 below')
        self.note(283, 110, 'CLK.0 is the spine')
        self.note(283, 116, 'See feeds below')
        self.note(17, 234, 'Input conditioning   /   AUX stays independent of U4')
        self.part('U6', 'SN74LVC1G17DBV', 37, 247, 'NC A GND Y VCC', 'nivov',
                  'NC XO GND XO_BUF AUX', footprint='Leo:DBV0005A')
        self.part('R98', str(INPUT_R), 80, 248, '1 2', 'pp', 'XO_BUF C_IN', symbol='R', footprint=RES)
        self.part('C75', str(INPUT_C).replace('.', 'p'), 80, 260, '1 2', 'pp', 'C_IN GND', symbol='C', footprint=CAP)
        self.note(17, 271, 'C9 and C70-73 at U2 supply pins   /   C74 at U6')
        for i in range(5):
            self.part(f'C{70+i}', '100n', 28+34*(i % 3), 282+i//3*12,
                      '1 2', 'pp', 'AUX GND', symbol='C', footprint=CAP)
        self.note(112, 234, 'Free-running   /   1G high')
        nets = {'CLKIN': 'C_IN', '1G': 'AUX', 'VDD': 'AUX', 'GND': 'GND'}
        super().part('U2', 'CDCLVC1112PW', 136, 247, PINS,
                     ''.join('o' if p.startswith('Y') else 'i' if p in ('CLKIN', '1G')
                             else 'v' for p in PINS), [nets.get(p, 'CY'+p[1:]) for p in PINS],
                     footprint='Package_SO:TSSOP-24_4.4x7.8mm_P0.65mm')
        self.note(175, 234, 'One resistor per output   /   Do not bridge')
        for i in range(12):
            super().part(f'R{70+i}', str(FEED), 189+42*(i//6), 245+11*(i % 6),
                         '1 2', 'pp', [f'CY{i}', 'CLK.0'], symbol='R', footprint=RES)
        self.note(265, 234, 'Point-to-point branches   /   CK00 to CK15')
        for i, (pin, _, _, r) in enumerate(LEAVES):
            x, y = 281+46*(i//4), 245+11*(i % 4)
            self.part(f'R{82+i}', str(r), x, y, '1 2', 'pp', ['CLK.0', f'CK{i:02}'],
                      symbol='R', footprint=RES)
            self.note(x+11, y, 'U1.E1' if pin == 'CPU' else pin, 1.1)


def build():
    project = Mesh()
    for draw in (project.power, project.cpu, project.dram, project.control, project.io):
        draw()
    draw_supply(project)
    return project


def check():
    def pins(path):
        root = ElementTree.parse(path)
        return {(p.get('ref'), p.get('pin')): n.get('name').split('/')[-1]
                for n in root.findall('nets/net') for p in n}
    base, actual = pins(REVIEW/'netlist.xml'), pins(DEST/'netlist.xml')
    for pair, net in base.items():
        ref, pin = pair
        if ref in ('U2', 'R70', 'R71', 'R72', 'R73', 'R74', 'TP21', 'TP22', 'TP23', 'TP24'):
            continue
        if actual.get(pair) != SINKS.get(f'{ref}.{pin}', net):
            raise ValueError(f'Unintended change at {ref}.{pin}')
    for i, leaf in enumerate(PROBES):
        if actual[f'TP{21+i}', '1'] != f'CK{leaf:02}':
            raise ValueError('Check clock probes')
    for i, pin in enumerate(OUTPUTS):
        if (actual['U2', str(pin)], actual[f'R{70+i}', '1'], actual[f'R{70+i}', '2']) != (
                f'CY{i}', f'CY{i}', 'CLK.0'):
            raise ValueError(f'Check Y{i} isolation')
    for i, name in enumerate(SINKS.values()):
        if (actual[f'R{82+i}', '1'], actual[f'R{82+i}', '2']) != ('CLK.0', name):
            raise ValueError(f'Check branch {i}')


def export_study(project, dest):
    dest.mkdir(parents=True, exist_ok=True)
    for name in ('leo68k.kicad_pro', 'leo68k.kicad_sch', 'sym-lib-table', 'fp-lib-table'):
        shutil.copyfile(HW/name, dest/name)
    for lib in ('Leo.pretty', 'supply/PD.pretty'):
        shutil.copytree(HW/lib, dest/lib, dirs_exist_ok=True)
    for path, text in project.files():
        (dest/path.name).write_text(text)
    for output, cmd in [('erc.rpt', ['erc', '--exit-code-violations']),
                        ('netlist.xml', ['export', 'netlist', '--format', 'kicadxml']),
                        ('study.pdf', ['export', 'pdf'])]:
        subprocess.run(['kicad-cli', 'sch', *cmd, '-o', dest/output,
                        dest/'leo68k.kicad_sch'], check=True)


def main():
    export_study(build(), DEST)
    check()
    write(DEST/'branches.csv', ['net', 'receiver', 'reference', 'ohm', 'target_mm', 'input_pF'],
          ((net, pin, f'R{82+i}', r, mm, pf)
           for i, ((pin, net), (_, mm, pf, r)) in enumerate(zip(SINKS.items(), LEAVES))))


if __name__ == '__main__':
    main()
