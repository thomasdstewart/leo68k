"""Bracket the digital outcomes of clear release at the U135 launch edge."""
from itertools import product

from scripts.dram import D273
from scripts.jlcpcb import write
from scripts.pair_copper import OUT
from scripts.pair_timing import PinEngine, configure, profiles, read_cases, routed_base
from sim.parts import FF
from sim.report import CASES
from sim.run import BYTE, RAM, edges
from sim.verify import require, check_bus


class Release(PinEngine):
    early = False

    def __init__(self, *args):
        super().__init__(*args)
        self.inputs = {}

    def register(self, ref, part, code, p, changed):
        super().register(ref, part, code, p, changed)
        if ref not in ('U101', 'U102', 'U144') or p[11] not in changed or not self.n[p[11]]:
            return
        # SYNC8 was high for the preceding half-cycle, so U135 is
        # releasing clear on this edge. Check the data at each sink.
        if not self.n[p[1]] and self.n['SYNC8'] and self.age('SYNC8') > self.period/2:
            require(ref not in self.inputs, ref+' duplicated launch')
            ones = [d for d, _ in D273 if self.n[p[d]]]
            require(ones == ([3] if ref == 'U144' else []), f'{ref} high inputs {ones}')
            self.inputs[ref] = self.time/1000
            if self.early and ones:
                # Inject the alternate settled result. Do not disable
                # recovery, setup or hold checks on any subsequent edge.
                require(p[2] == 'HALT#' and p[3] == 'VCC', 'Check U144 serial input')
                self.output(p[2], 1, FF[code][0])


def trial(case, offsets, base, phase, early):
    b = configure(case, offsets, base, phase, engine=Release)
    s = b.s
    s.early = early
    b.start()
    require(set(s.inputs) == {'U101', 'U102', 'U144'}, 'Missing launch sample')
    for ref, net in [('U101', 'RESET#'), ('U102', 'RESET#'), ('U144', 'CPU_OK')]:
        clear, = edges(s.log[net], 1)
        require(0 <= clear-s.inputs[ref] < b.t, 'Unexpected release on '+ref)
    require(not s.n['ROM_OFF'] and s.n['ENABLE'], 'Incorrect overlay or enable')
    b.beat('alias', 0, BYTE, fc=6)
    b.beat('overlay', 0xD0000000, BYTE, write=1)
    b.beat('read', 0x01246808, RAM, size=4)
    b.clocks(4)  # Let the final RAM response and drivers release.
    check_bus(b)
    return [edges(s.log[key], 1)[0] for key in ('HALT#', 'ENABLE', 'CPU_RESET#')]


def compare(case, offsets, base, phase):
    normal, early = [trial(case, offsets, base, phase, mode) for mode in (False, True)]
    require(all(abs(a-b-62.5) < .001 for a, b in zip(normal, early)), 'Expected one clock shift')
    return normal, early


if __name__ == '__main__':
    base = routed_base()
    rows = []
    for name, offsets in profiles(read_cases(1.25, OUT)):
        for case, phase in product(CASES, (19., 27.52)):
            for early, times in enumerate(compare(case, offsets, base, phase)):
                rows.append((name, case, phase, early, *times))
    write(OUT/'release.csv', ['profile', 'case', 'phase_ns', 'early',
                              'halt_ns', 'enable_ns', 'reset_ns'], rows)
    print(len(rows), 'startup and bus checks passed')
