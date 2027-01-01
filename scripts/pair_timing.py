"""Compare signed pin arrival times. A positive capture delay consumes hold margin."""
from collections import defaultdict
from itertools import permutations, product
from pathlib import Path

from scripts.clock_pairs import DEST, DRIVER, GROUPS, RAILS
from scripts.jlcpcb import read, routing, write
from scripts.local import LocalBus
from scripts.dram import D273
from sim.engine import Engine, TimingError
from sim.parts import FF, OUTPUT, family
from sim.report import CASES
from sim.routed import delay_increment, loads
from sim.run import Bench

BANK = {pin: i for i, group in enumerate(GROUPS) for pin, *_ in group}
CLOCK = {p.split('.')[0]: p for p in BANK if p not in ('CPU', 'U188.1', 'U188.13')}


def direct():
    """One rising-edge register straight into another, including clear release."""
    sources, sinks = {}, []
    for ref, kind, p in LocalBus.packages:
        if ref not in CLOCK:
            continue
        if kind not in ('273', '161'):
            raise ValueError(ref)
        for j in OUTPUT[kind]:
            if p[j] != 'NC':
                sources[p[j]] = (ref, 4.2 if kind == '161' and j == 15 else FF[family(ref)][0][0])
        for j in ([d for d, q in D273] if kind == '273' else [7, 10]):
            sinks.append((ref, p[j], FF[family(ref)][3]))
        sinks.append((ref, p[1], 0.))
    for sink, net, hold in sinks:
        if net in sources:
            source, minimum = sources[net]
            if source != sink:
                yield CLOCK[source], CLOCK[sink], net, minimum-hold


def waveform_ok(row):
    return (int(row['crossings']) == 1 and float(row['edge_ns']) <= 4
            and max(float(row[k]) for k in ('excursion_V', 'output_excursion_V')) < .5
            and float(row['reversal_V']) <= .001 and float(row['clamp_mA']) < 50)


def read_cases(dt, dest=DEST, *, failures=None):
    cases = defaultdict(lambda: defaultdict(list))
    all_rows = []
    for i, group in enumerate(GROUPS):
        rows = read(dest/f'{dt:g}ps-{i}.csv')
        count = (2**len(group)+3)*3*2**(len(group)+(i == 0))
        if len(rows) != count*18:
            raise ValueError('Incomplete sweep')
        for r in rows:
            key = r['corner'], int(r['rise']), float(r['rail'])
            cases[key][i].append({pin: float(r[pin]) for pin, *_ in group})
            all_rows.append(r)
    if set(cases) != set(product(DRIVER, (0, 1), RAILS)):
        raise ValueError('Check model columns and rails')
    bad = [r for r in all_rows if not waveform_ok(r)]
    if failures is not None:
        failures.extend(bad)
    elif bad:
        raise ValueError('Clock waveform screen failed')
    print(len(all_rows), 'branch trials, peak lead mA', max(float(r['lead_mA']) for r in all_rows))
    return cases


def reserve(i, j):
    # 100 ps general reserve even on the same pin. Between packages add
    # 400 ps part skew plus 100 ps for unequal oscillator arrivals.
    return .1 if i//4 == j//4 else .6


def spread(groups, a, b):
    i, j = BANK[a], BANK[b]
    if i == j:
        return max(row[b]-row[a] for row in groups[i]) + reserve(i, j)
    return (max(row[b] for row in groups[j])-min(row[a] for row in groups[i])
            + reserve(i, j))


def report(cases, dt, dest=DEST):
    paths = list(direct()) + [
        ('U177.11', 'U179.11', 'OPEN via U178', 1+2.5-1.2),
        ('U135.11', 'U101.11', 'GO via U105', 1+1),
        ('U102.11', 'U101.11', 'Q9 via U105', 1+1),
        ('U134.11', 'U135.11', 'DONE via U133', 1+1)]
    values = []
    for a, b, net, budget in paths:
        worst = max(spread(rows, a, b) for (_, rise, _), rows in cases.items() if rise)
        values.append((a, b, net, budget, worst, budget-worst))
    write(dest/f'{dt:g}ps-paths.csv', ['launch', 'capture', 'path', 'budget_ns',
                                      'capture_late_ns', 'margin_ns'], values)
    worst = []
    for key, groups in cases.items():
        delta, a, b = max((spread(groups, a, b), a, b) for a, b in permutations(BANK, 2))
        worst.append((*key, a, b, delta))
    write(dest/f'{dt:g}ps-skew.csv', ['corner', 'rising', 'rail', 'first', 'last', 'ns'], worst)
    print('Worst pair', min(values, key=lambda row: row[-1]), 'worst overall',
          max(worst, key=lambda row: row[-1]))
    if min(r[-1] for r in values) <= 0:
        raise ValueError('Short path failure')


class PinEngine(Engine):
    """Schedule negative offsets one cycle ahead of the CPU-relative bench."""
    def __init__(self, slow, fast, offsets, period):
        super().__init__(slow, {}, fast_pins=fast)
        self.offsets = offsets
        self.period = period
        self.started = False

    def clock(self, start, high):
        self.drive(start, CLK=1)
        self.drive(start+high, CLK=0)
        for name in self.clocks:
            up, down = self.offsets[name.removeprefix('CLK_')]
            if up < 0:
                if not self.started:
                    self.drive(start+up, **{name: 1})
                self.drive(start+up+self.period, **{name: 1})
            else:
                self.drive(start+up, **{name: 1})
            self.drive(start+high+down, **{name: 0})
        self.started = True


def profiles(cases):
    # Select whole branch vectors, not unrelated extremes on the same wire.
    # Exercise both package orders, then early RUN / CPU_OK and late captures.
    for label, late in [('early-U6', {0, 1, 2, 3}), ('late-U6', {4, 5, 6, 7}),
                        ('clear', {1, 3, 4, 6, 7}), ('local', {1, 2, 3, 5})]:
        offsets = defaultdict(list)
        for rise, rail in [(1, 3.135), (0, 3.465)]:
            groups = cases['slow', rise, rail]
            times = {}
            for i, rows in groups.items():
                target = GROUPS[i][-1 if i in late else 0][0]
                row = (max if i in late else min)(rows, key=lambda r: r[target])
                delay = .1*(i in late) + .5*((i >= 4) == (label != 'early-U6'))
                times.update({pin: value+delay for pin, value in row.items()})
            for ref, pin in CLOCK.items():
                offsets[ref].append(times[pin]-times['CPU'])
            # The bench combines U188's two channels. Test both early and late bounds.
            take = max if 1 in late else min
            offsets['U188'].append(take(times['U188.1'], times['U188.13'])-times['CPU'])
        yield label, offsets


def configure(case, offsets, base, phase, bench=Bench, engine=PinEngine):
    reverse = case.endswith('b')
    fast = ('Q7', 'ACK#', f'DSACK{int(reverse)}#') if case.startswith('mixed') else ()
    slow = not case.startswith('min')
    b = bench(62.5, slow, reverse, fast)
    b.high = b.t-phase if reverse else phase
    b.s = engine(slow, fast, offsets, b.t)
    b.s.drive(12, SUP_OK=1)
    for net, pf, flight in base:
        b.s.load[net] = pf
        for bit in (0, 1):
            b.s.extra_ns[net, bit] = max(0, flight-b.s.wire)+delay_increment(net, pf, bit)
    return b


def exercise(case, offsets, base, phase, drop_ns=10):
    b = configure(case, offsets, base, phase)
    b.ack_drop_ns = drop_ns
    b.exercise()
    return b.s


def routed_base():
    traces = routing()
    stress = {r['net']: float(r['total_pF']) for r in
              read(Path('build/verification/stress/loads.csv'))}
    return [(net, max(pf, stress.get(net, 0)), float(traces[net]['barrel_and_track_ps'])/1000)
            for net, _, _, pf, *_ in loads(traces) if not net.startswith('CLK.')]


def digital(cases, dest=DEST):
    base = routed_base()
    margins, failures, shifts = [], [], []
    for label, offsets in profiles(cases):
        shifts.extend((label, ref, *pair) for ref, pair in sorted(offsets.items()))
        for case, phase in product(CASES, (19., 27.52)):
            try:
                result = exercise(case, offsets, base, phase)
            except TimingError as e:
                failures.append((label, case, phase, str(e)))
                print(failures[-1], flush=True)
            else:
                margins.extend((label, case, phase, key, val, result.worst[key])
                               for key, val in result.margins.items() if not key.endswith('(pF)'))
        print(label, 'done', flush=True)
    write(dest/'offsets.csv', ['profile', 'device', 'rise_ns', 'fall_ns'], shifts)
    write(dest/'margins.csv', ['profile', 'case', 'phase_ns', 'check', 'ns', 'path'], margins)
    write(dest/'failures.csv', ['profile', 'case', 'phase_ns', 'reason'], failures)
    if failures:
        bracket(cases, failures, dest)
        raise SystemExit('HOLD: failed digital simulations')


def bracket(cases, failures, dest=DEST):
    # Keep every strict failure. Compare the two possible first-stage outcomes
    # using distinct stimuli and include a zero-skew, 50% duty control.
    zero = {k: (0., 0.) for k in [*CLOCK, 'U188']}
    profiles_by_name = dict(profiles(cases), aligned=zero)
    trials = [('aligned', 'min-b', 31.25, 10)]
    for label, case, phase, reason in failures:
        if 'U144 IO_ACK Register setup' in reason:
            trials.extend((label, case, float(phase), drop) for drop in (4, 12))
    base = routed_base()
    rows = []
    for label, case, phase, drop in trials:
        try:
            exercise(case, profiles_by_name[label], base, phase, drop)
        except TimingError as e:
            rows.append((label, case, phase, drop, str(e)))
        else:
            rows.append((label, case, phase, drop, 'PASS'))
    write(dest/'ack.csv', ['profile', 'case', 'phase_ns', 'drop_ns', 'result'], rows)


def compare_r80(ibs):
    """Repeat only CLK.5 with alternate R80 values. Preserve the routed controls."""
    from shutil import copyfile
    from scripts.clock_pairs import ROUTED_OHMS, sweep
    from scripts.pair_copper import OUT
    for resistance in (68, 75):
        dest = OUT / f'R80-{resistance}'
        dest.mkdir(exist_ok=True)
        for i in range(len(GROUPS)):
            if i != 5:
                name = f'2.5ps-{i}.csv'
                copyfile(OUT/name, dest/name)
        sweep((ibs, 5, .0025, 4, True), dest=dest,
              ohms_by_pin=ROUTED_OHMS | {'U135.11': resistance})
        report(read_cases(2.5, dest), 2.5, dest)


if __name__ == '__main__':
    import sys
    from scripts.pair_copper import OUT
    if '--r80' in sys.argv:
        compare_r80(Path(sys.argv[sys.argv.index('--r80') + 1]))
        sys.exit(0)
    routed = '--routed' in sys.argv
    directory = OUT if routed else DEST
    for step in (2.5, 1.25):
        cases = read_cases(step, directory)
        report(cases, step, directory)
    if not routed or '--digital' in sys.argv:
        digital(cases, directory)
