"""Extract Revision E clock copper and damper positions alongside the layout reports."""
from hashlib import sha256

from scripts.clock_routes import check_netlist
from scripts.jlcpcb import PCB, REVIEW, LAYOUT, write
from sim.clock import DAMPERS, SINKS, TAPS, PINS


def extract(board):
    import pcbnew as k
    nodes = check_netlist(REVIEW/'netlist.xml')
    for i in range(8):
        source = 'U2' if i < 4 else 'U6'
        if nodes[source, str(PINS[i % 4])] != f'CLK.{i}':
            raise ValueError(f'Unexpected clock output {source}')
    for pin, leg in SINKS.items():
        if nodes[tuple(pin.split('.'))] != leg:
            raise ValueError(f'Check {pin}')
    for tp, leg in TAPS.items():
        if nodes[tp, '1'] != leg:
            raise ValueError(f'Check {tp}')

    wanted = {'XO', *SINKS.values(), *(r[0] for r in DAMPERS.values())}
    tracks = []
    for t in board.GetTracks():
        name = t.GetNetname().split('/')[-1]
        if name not in wanted:
            continue
        if isinstance(t, k.PCB_ARC):
            raise ValueError(f'Check curved clock trace {name}')
        via = isinstance(t, k.PCB_VIA)
        tracks.append((name, *k.ToMM(t.GetStart()), *k.ToMM(t.GetEnd()),
                       'via' if via else t.GetLayerName(), k.ToMM(t.GetWidth(k.F_Cu) if via else t.GetWidth())))
    if {r[0] for r in tracks} != wanted:
        raise ValueError('Incomplete clock tree')
    pads = []
    for ref, (_, leg, value) in DAMPERS.items():
        fp = board.FindFootprintByReference(ref)
        pad = fp.FindPadByNumber('2')
        if pad.GetNetname().split('/')[-1] != leg or fp.GetValue() != str(value):
            raise ValueError(f'Check {ref} placement')
        pads.append((leg, *k.ToMM(pad.GetPosition())))
    write(LAYOUT/'clock-copper.csv', ['net', 'x', 'y', 'end_x', 'end_y', 'layer', 'width'], sorted(tracks))
    write(LAYOUT/'clock-pads.csv', ['net', 'x', 'y'], pads)
    (LAYOUT/'clock-board.sha256').write_text(sha256(PCB.read_bytes()).hexdigest()+'\n')
