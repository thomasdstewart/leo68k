"""Independent-output clock study. Export to build only and check against Revision D."""
from xml.etree import ElementTree

from scripts.clock_pairs import CAPS, DEST, GROUPS, PROBES, STUB_MM
from scripts.integrated import draw_supply
from scripts.jlcpcb import REVIEW, write
from scripts.mesh_schematic import RES, export_study
from scripts.schematic import Board

PINS = (3, 5, 7, 8)
ROWS = [(i, 'U1.E1' if p == 'CPU' else p, mm, r, CAPS[p])
        for i, group in enumerate(GROUPS) for p, mm, r in group]
SINKS = {p: f'CK{n:02}' for n, (_, p, *_) in enumerate(ROWS)}
TAPS = {f'TP{21+j}': SINKS[next(p for k, p, *_ in ROWS if k == i)]
        for j, i in enumerate(PROBES)}


class Paired(Board):
    def note(self, x, y, text, size=1.4):
        if text.startswith('X1   /'):
            text = 'X1   /   16 MHz   /   U2 and U6 always enabled'
        super().note(x, y, text, size)

    def part(self, ref, value, x, y, names, kinds, nets, **kwargs):
        if ref in ('R70', 'R71', 'R72', 'R73', 'R74'):
            return
        if ref in TAPS:
            value = nets = TAPS[ref]
        if ref == 'U2':
            nets = 'XO AUX CLK.0 GND CLK.1 AUX CLK.2 CLK.3'
            super().part('U6', value, 332, y, names, kinds,
                         'XO AUX CLK.4 GND CLK.5 AUX CLK.6 CLK.7', **kwargs)
            self.cap(70, 332, 53, 'AUX')
        nets = nets.split() if isinstance(nets, str) else list(nets)
        for j, pin in enumerate(kwargs.get('numbers') or range(1, len(nets)+1)):
            key = f'{ref}.{pin}'
            if key in SINKS:
                if not nets[j].startswith('CLK.'):
                    raise ValueError(key)
                nets[j] = SINKS[key]
        super().part(ref, value, x, y, names, kinds, nets, **kwargs)

    def cpu(self):
        super().cpu()
        self.pages['CPU'] = 'A2'
        self.note(20, 225, '16 MHz CLOCK STUDY    /    Placement only    /    Do not order', 2)
        self.note(20, 235, 'Each output feeds its own series resistors.   R317 taps CLK.0 before R70.')
        for n, (i, pin, mm, r, _) in enumerate(ROWS):
            x, y = 44+90*(n//4), 251+14*(n%4)
            super().part(f'R{70+n}', str(r), x, y, '1 2', 'pp', [f'CLK.{i}', SINKS[pin]],
                         symbol='R', footprint=RES)
            self.note(x+13, y, f'{pin}   /   {mm} mm', 1.3)
        self.note(20, 313, f'Lengths are targets after the damper.   Allow {STUB_MM} mm from output to fanout.')


def build():
    b = Paired()
    for draw in (b.power, b.cpu, b.dram, b.control, b.io):
        draw()
    draw_supply(b)
    return b


def check():
    def pins(path):
        root = ElementTree.parse(path)
        return {p.get('ref')+'.'+p.get('pin'): n.get('name').split('/')[-1]
                for n in root.findall('nets/net') for p in n}

    expected = pins(REVIEW/'netlist.xml')
    expected.update(SINKS)
    expected.update({ref+'.1': net for ref, net in TAPS.items()})
    expected.update({'U6.1': 'XO', 'U6.2': 'AUX', 'U6.4': 'GND', 'U6.6': 'AUX',
                     'C70.1': 'AUX', 'C70.2': 'GND'})
    for n, (i, pin, *_) in enumerate(ROWS):
        source = 'U2' if i < 4 else 'U6'
        expected[f'{source}.{PINS[i%4]}'] = expected[f'R{70+n}.1'] = f'CLK.{i}'
        expected[f'R{70+n}.2'] = SINKS[pin]
    actual = pins(DEST/'netlist.xml')
    if actual != expected:
        raise ValueError(actual.items() ^ expected.items())


if __name__ == '__main__':
    export_study(build(), DEST)
    check()
    write(DEST/'branches.csv', ['source', 'output', 'ref', 'ohm', 'receiver', 'mm', 'pin_pF'],
          (('U2' if i < 4 else 'U6', PINS[i%4], f'R{70+n}', r, pin, mm, pf)
           for n, (i, pin, mm, r, pf) in enumerate(ROWS)))
