"""Time the actual handshake gates between conditioned F_ACK and the local bus."""
from scripts.pair_timing import PinEngine, configure, routed_base, profiles, read_cases, DEST
from scripts.southbridge import PINS, Interface
from sim.engine import TimingError
from sim.parts import OUTPUT, DELAY
from sim.run import Bench, BYTE, FAULT, edges
from sim.verify import require, check_bus


def check_crossings(netlist, routes):
    """The capture exceptions are only valid for these two isolated outputs."""
    import xml.etree.ElementTree as ET
    nets = ET.parse(netlist).find('nets')
    for name, expected in [('/Control/ACK1', {'U144.16', 'U144.18'}),
                           ('/IO/ARMED', {'U193.9', 'U196.5'})]:
        net = nets.find(f"net[@name='{name}']")
        require(net is not None and
                {node.get('ref')+'.'+node.get('pin') for node in net.findall('node')} == expected,
                name+' fanout changed')
        require(float(routes[name.split('/')[-1]]['barrel_and_track_ps']) <= 500, name+' exceeds wire budget')


class Handshake(PinEngine):
    resolution_ns = 50.
    capture = None  # strict by default, or 'old' / 'new' for a first-stage aperture

    def __init__(self, *args):
        super().__init__(*args)
        initial = Interface()
        initial.settle(self.n, ready=True)
        self.apertures = []
        self.choice = None
        for ref, part, pins in PINS:
            if ref not in ('U193', 'U194', 'U196', 'U197', 'U198', 'U199'):
                continue
            code = part[4:].removesuffix('PWR')
            kind = code.removeprefix('AHCT')
            for net in set(pins[1:]) - {'GND', 'VCC', 'NC'}:
                if net not in self.n:
                    self.n[net] = initial.n[net]
                    self.log[net].append((0, self.n[net]))
                if any(pin == net and i not in OUTPUT[kind] for i, pin in enumerate(pins)):
                    self.listeners[net].append((ref, kind, code, pins))

    def data_setup(self, ref, key, setup):
        if (ref, key) != ('U144', 'IO_ACK') or self.age(key) >= setup or self.capture is None:
            return super().data_setup(ref, key, setup)
        # Only the asynchronous D input may resolve either way. Leave the
        # other seven bits and every ACK1 -> ACK2 check strict.
        choices = self.capture.split('/')
        policy = choices[len(self.apertures)] if len(choices) > 1 else choices[0]
        require(policy in ('old', 'new'), 'Unknown capture policy')
        self.choice = self.log[key][-2 if policy == 'old' else -1][1]
        self.apertures.append((self.time/1000, self.n[key], self.age(key)-setup, self.choice))

    def output(self, net, value, delay):
        if net == 'ACK1' and self.choice is not None:
            value, self.choice = self.choice, None
            delay = (self.resolution_ns,)*2  # stress late resolution before the next 62.5 ns edge
        super().output(net, value, delay)
        if net == 'PENDING' and self.n[net] and not value and self.n['F_ACK']:
            # After PENDING clears allow U192, four SM clocks, U200 and wiring.
            # Schedule from the actual clear completion, never from CPU release.
            due = self.pending[net]
            if getattr(self, 'drain', None) != due:
                self.drain = due
                self.drive(due/1000 + 52, F_ACK=0)


class GatedBench(Bench):
    def reply(self, name, accepted, ack):
        if name in ('timeout', 'drain'):
            # Late response after withdrawal. Leave time to drain before retry.
            self.s.drive(accepted+65*self.t, F_ACK=1)
        elif ack is not None:
            # Sweep the conditioned reply pin. Account for the U196 AND delay.
            gate = DELAY['AHCT08'][self.s.slow]+self.s.wire
            self.s.drive(accepted+(ack-2)*self.t-10-gate, F_ACK=1)

    def withdraw(self, release, ack):
        pass  # U196 drives both transitions of IO_ACK


class SweepBench(GatedBench):
    """Issue real bus cycles back to back, with a controlled first reply."""
    def reply(self, name, accepted, ack):
        if name == 'probe':
            edge, delta = ack
            gate = DELAY['AHCT08'][self.s.slow]+self.s.wire
            self.s.drive(accepted+edge*self.t+self.s.offsets['U144'][0]+delta-gate,
                         F_ACK=1)
        else:
            super().reply(name, accepted, ack)


def check_sync(s):
    # The only consumer of ACK1 is the second U144 bit. Measure the
    # actual setup at its first sampling edge following each transition.
    from bisect import bisect_right
    rising = [t for t, v in s.log['CLK_U144'] if v]
    for t, value in s.log['ACK1'][1:]:
        edge = rising[bisect_right(rising, t)]
        s.check('ACK2 setup', (edge-t)/1000-5, 'U144')
    for net in ('IO_REQ', 'OFFER', 'PENDING', 'F_ACK', 'IO_ACK', 'ACK1', 'ACK2'):
        require(not s.n[net], 'Did not drain '+net)
    return s.margins['ACK2 setup']


def retry(b, edge, delta, policy, *, blocked=None):
    b.s.capture = policy
    # At most one transition in the aperture. An edge-61 miss can
    # postpone the decision to 64, when the timeout has priority.
    first = edge + int(delta > 0 or (-5 < delta <= 0 and (policy or '').split('/')[0] == 'old'))
    success = first <= 61
    if blocked is None:
        blocked = edge == 80
    b.beat('probe', 0xE0000000, BYTE if success else FAULT, ack=(edge, delta))
    b.beat('silent' if blocked else 'drain', 0xE0000000, FAULT)
    b.beat('fresh', 0xE0000000, BYTE, ack=12)
    b.clocks(5)
    check_bus(b)
    log = b.s.log
    for tx, decision, offered in zip(b.transactions, (first+2 if success else 64, 64, 12),
                                     (True, not blocked, True)):
        name, _, _, start, _, _, _, _, release, outcome, accepted = tx
        mark = 'IO_DONE' if outcome == BYTE else 'TC6'
        times = edges(log[mark], 1, start, release)
        require(len(times) == 1 and abs(times[0]-accepted-decision*b.t) < 20,
                f'{name} incorrect decision {times}, expected {decision}')
        require(len(edges(log['OFFER'], 1, start, release)) == int(offered),
                name+' stale or missing OFFER')
    return success, check_sync(b.s), b.s.apertures


def run(job):
    from copy import deepcopy
    from itertools import product
    label, shifts, case, phase, base = job
    b = configure(case, shifts, base, phase, SweepBench, Handshake)
    b.start()
    # Reuse the same power-on initial condition for each independent probe.
    for log in b.s.log.values():
        log[1:-2] = []
    rows = []
    prefix = label, case, phase

    def record(name, edge, delta, policy, fn):
        try:
            won, margin, apertures = fn()
        except TimingError as exc:
            rows.append((*prefix, name, edge, delta, policy, 'FAIL', '', '', '', '', str(exc)))
            print(rows[-1], flush=True)
        else:
            rows.append((*prefix, name, edge, delta, policy, 'PASS', won, margin,
                         sum(v for _, v, _, _ in apertures), sum(1-v for _, v, _, _ in apertures),
                         min((m for _, _, m, _ in apertures), default='')))

    for edge, delta in [*product((61, 62), (-7., -5., -2.5, -.1, 0., 2.)), (65, 0.), (80, 0.)]:
        for policy in ('old', 'new'):
            record('retry', edge, delta, policy, lambda: retry(deepcopy(b), edge, delta, policy))
            # Split the remaining captures independently, even when the first
            # outcome changes the number of subsequent asynchronous transitions.
            if rows[-1][7] == 'PASS':
                count = sum(rows[-1][10:12])
                for suffix in product(('old', 'new'), repeat=max(0, count-1)):
                    if any(item != policy for item in suffix):
                        path = '/'.join((policy, *suffix))
                        record('retry', edge, delta, path, lambda: retry(deepcopy(b), edge, delta, path))
    # Include the standard startup, DRAM, overlay, timeout and reset checks.
    for policy in ('old', 'new'):
        def full():
            board = configure(case, shifts, base, phase, GatedBench, Handshake)
            board.s.capture = policy
            board.exercise()
            return '', check_sync(board.s), board.s.apertures
        record('full', '', '', policy, full)
    print(prefix, 'done', flush=True)
    return rows


def sweep(worker, dest=DEST):
    from concurrent.futures import ProcessPoolExecutor
    from sim.report import CASES
    base = routed_base()
    jobs = [(name, shifts, case, phase, base) for name, shifts in profiles(read_cases(1.25, dest))
            for case in CASES for phase in (19., 27.52)]
    with ProcessPoolExecutor(max_workers=4) as pool:
        return [row for batch in pool.map(worker, jobs) for row in batch]


def main(dest=DEST):
    from scripts.jlcpcb import write
    rows = sweep(run, dest)
    write(dest/'handshake.csv', ['profile', 'case', 'phase_ns', 'test', 'edge', 'offset_ns',
                                'capture', 'result', 'ack_won', 'ack2_setup_ns', 'rise_misses',
                                'fall_misses', 'worst_miss_ns_or_error'], rows)
    if any(row[7] != 'PASS' for row in rows):
        raise SystemExit('HOLD: handshake failure')
    print(len(rows), 'passed, minimum ACK2 margin', min(row[9] for row in rows))


class Rearm(Handshake):
    """Separate experiment on U193.12 when IDLE_IO rises close to OPEN."""
    rearm_choice = None

    def data_setup(self, ref, key, setup):
        if (ref, key) == ('U193', 'IDLE_IO') and self.age(key) < setup:
            require(self.n[key] == 1 and self.rearm_choice is None, 'Unexpected rearm edge')
            self.rearm_choice = int(self.capture == 'new')
        else:
            super().data_setup(ref, key, setup)

    def output(self, net, value, delay):
        if net == 'ARMED' and self.rearm_choice is not None:
            value, self.rearm_choice = self.rearm_choice, None
            delay = (self.resolution_ns,)*2
        super().output(net, value, delay)


def rearm(job):
    from copy import deepcopy
    from itertools import product
    name, offsets, case, phase, base = job
    seed = configure(case, offsets, base, phase, SweepBench, Rearm)
    seed.start()
    for log in seed.s.log.values():
        log[1:-2] = []

    def offset(log):
        # Time from the retry OPEN to return to idle after the cancelled access.
        return round(edges(log['IDLE_IO'], 1)[0] - edges(log['OPEN'], 1)[1], 3)

    reference = deepcopy(seed)
    retry(reference, 80, 0, 'old')
    shift = offset(reference.s.log)
    rows = []
    for delta, policy in product((-7., -5., -2.5, -.1, 0., 2.), ('old', 'new')):
        b = deepcopy(seed)
        blocked = delta > 0 or (-5 < delta <= 0 and policy == 'old')
        retry(b, 80, delta-shift, policy, blocked=blocked)
        log = b.s.log
        require(offset(log) == delta, 'Rearm stimulus missed requested offset')
        # Include time to settle even if the selected Q state did not change.
        strobe = edges(log['IO_REQ'], 1)[1]
        margin = strobe-edges(log['OPEN'], 1)[1]-b.s.resolution_ns-b.s.wire
        require(margin > 0, 'IO_REQ before rearm settled')
        rows.append((name, case, phase, delta, policy, int(blocked), round(margin, 3)))
    return rows


def rearm_sweep(dest=DEST):
    from scripts.jlcpcb import write
    rows = sweep(rearm, dest)
    write(dest/'rearm.csv', ['profile', 'case', 'phase_ns', 'idle_from_open_ns',
                            'capture', 'blocked', 'settled_before_request_ns'], rows)
    print(len(rows), 'rearm runs passed, minimum time before request', min(r[-1] for r in rows))


if __name__ == '__main__':
    import sys
    from scripts.pair_copper import OUT
    directory = OUT if '--routed' in sys.argv else DEST
    if '--routed' in sys.argv:
        from scripts.pair_timing import routing
        check_crossings('build/review/netlist.xml', routing())
    (rearm_sweep if '--rearm' in sys.argv else main)(directory)
