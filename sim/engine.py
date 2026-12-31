"""Event-driven 74-series logic. Public times and margins are in nanoseconds."""
from collections import defaultdict
from heapq import heappop, heappush

from scripts.dram import D273, combinational
from scripts.local import LocalBus
from sim.parts import DELAY, FF, OUTPUT, family, load_table, loaded_delay


class TimingError(AssertionError):
    pass


def ps(ns):
    return round(ns * 1000)


class Engine:
    """One deterministic corner. Coalesce coincident inputs before sampling."""

    def __init__(self, slow, skew, packages=None, fast_pins=()):
        self.slow = slow
        self.fast_pins = fast_pins
        self.wire = 0.5 if slow else 0.1
        self.extra_ns = {}  # Optional routed slow-corner increments, keyed by net and level.
        self.time = 0
        self.queue = []
        self.pending = {}
        self.log = defaultdict(list)
        self.margins = {}
        self.worst = {}
        self.listeners = defaultdict(list)
        self.clocks = {}
        self.holds = {}
        self.counts = defaultdict(int)
        self.packages = packages or LocalBus.packages
        board = LocalBus()
        self.n = board.update({"SUP_OK": 0})
        self.n.update({"FLASH_OE": 0, **{f"EN{i}": 0 for i in range(4)}})
        self.load = {}
        for net, _, pf, limit, _ in load_table(self.packages):
            self.check("Load headroom (pF)", limit - pf, net)
            self.load[net] = pf
        for ref, part, pins in self.packages:
            code = family(ref)
            p = list(pins)
            watches = set()
            for i, net in enumerate(p[1:], 1):
                if net in ("GND", "VCC", "NC") or i in OUTPUT[part]:
                    continue
                if part == "245" and i not in (1, 19):
                    continue
                if net == "CLK":
                    net = p[i] = "CLK_" + ref
                    self.n[net] = 0
                    self.clocks[net] = skew.get(ref, 0)
                watches.add(net)
            for net in watches:
                self.listeners[net].append((ref, part, code, p))
        for net, value in self.n.items():
            self.log[net].append((0, value))

    def check(self, key, margin, where=""):
        margin = round(margin, 4)
        if margin < 0:
            raise TimingError(f"{self.time/1000:g} ns {where} {key}: {margin:g}")
        if margin < self.margins.get(key, float("inf")):
            self.margins[key] = margin
            self.worst[key] = where

    def drive(self, t, **pins):
        for net, value in pins.items():
            if ps(t) < self.time:
                raise ValueError(f"{net} event in the past")
            heappush(self.queue, (ps(t), net, value, False))

    def clock(self, start, high):
        for t, v in ((start, 1), (start + high, 0)):
            self.drive(t, CLK=v)
            for net, skew in self.clocks.items():
                self.drive(t + skew, **{net: v})

    def output(self, net, value, delay):
        if net == "NC":
            return
        # Inertial gates. Unrelated pin changes do not restart a pending edge.
        if self.n[net] == value:
            self.pending.pop(net, None)
        elif net not in self.pending:
            if net in self.fast_pins:
                due = self.time + ps(delay[0] + 0.1)
            else:
                extra = self.extra_ns.get((net, value), 0) if self.slow else 0
                due = self.time + ps(delay[self.slow] + self.wire + extra)
            self.pending[net] = due
            heappush(self.queue, (due, net, value, True))

    def age(self, net):
        return (self.time - self.log[net][-1][0]) / 1000

    def run(self, until):
        end = ps(until)
        if end < self.time:
            raise ValueError("Cannot run backwards")
        while self.queue and self.queue[0][0] <= end:
            self.time = t = self.queue[0][0]
            touched = {}
            changed = set()
            while self.queue and self.queue[0][0] == t:
                _, net, value, internal = heappop(self.queue)
                if internal:
                    if self.pending.get(net) != t:
                        continue
                    del self.pending[net]
                if value == self.n[net]:
                    continue
                self.n[net] = value
                self.log[net].append((t, value))
                changed.add(net)
                if net in self.holds:
                    for ref, (edge, hold, clear) in self.holds[net].items():
                        if self.n[clear]:
                            self.check("Register hold", (t-edge)/1000 - hold, ref + " " + net)
                for cell in self.listeners[net]:
                    touched[cell[0]] = cell
            for ref, part, code, p in touched.values():
                if code in FF:
                    self.register(ref, part, code, p, changed)
                elif part == "245":
                    # Effective driver enable, including output disable to high Z.
                    if ref != "U182":
                        self.output("EN" + str(int(ref[1:])-121), 1-self.n[p[19]],
                                    (1, 16.5 if self.n[p[19]] else 16))
                    else:
                        self.output("FLASH_OE", int(self.n[p[1]] and not self.n[p[19]]),
                                    (1, 16.5 if self.n[p[19]] else 16))
                else:
                    for net, bit in combinational(part, p, self.n):
                        self.output(net, bit, self.delay(code, net, bit))
        self.time = end

    def delay(self, code, net, bit):
        if code == "F08":
            return (2.2, 6.6) if bit else (1.7, 6.3)
        if code == "ACT244" and net != "NC":
            return 1.5, loaded_delay(self.load[net], 24)
        if code == "LS07" and bit:
            return 1, 30  # allocated release including pull-up
        return DELAY[code]

    def data_setup(self, ref, key, setup):
        self.check("Register setup", self.age(key)-setup, ref + " " + key)

    def register(self, ref, part, code, p, changed):
        n = self.n
        cq, reset, setup, hold, recovery, hi, lo, pulse = FF[code]

        def sample(clk, clr, data):
            clock, clear = p[clk], p[clr]
            if clear in changed and n[clear] and len(self.log[clear]) > 2:
                width = (self.time - self.log[clear][-2][0])/1000
                self.check("Clear pulse", width-pulse, ref)
            if clock in changed and len(self.log[clock]) > 2 and n[clear]:
                width = (self.time - self.log[clock][-2][0])/1000
                self.check("Clock pulse", width-(lo if n[clock] else hi), ref)
            if not n[clear]:
                return clear in changed
            if clock not in changed or n[clock] == (part == "112"):
                return False
            if clear != "VCC":
                self.check("Clear recovery", self.age(clear)-recovery, ref + " " + clear)
            for pin in data:
                key = p[pin]
                if key not in ("GND", "VCC"):
                    self.data_setup(ref, key, setup)
                    self.holds.setdefault(key, {})[ref] = (self.time, hold, clear)
            return True

        if part == "273":
            if sample(11, 1, (d for d, _ in D273)):
                for d, q in D273:
                    self.output(p[q], n[p[d]] & n[p[1]], cq if n[p[1]] else reset)
        elif part == "161":
            if sample(2, 1, (7, 10)):
                count = (self.counts[ref] + (n[p[7]] & n[p[10]])) % 16 if n[p[1]] else 0
                self.counts[ref] = count
                for i in range(4):
                    self.output(p[14-i], (count >> i) & 1, cq if n[p[1]] else reset)
                # The published CLK -> RCO time already includes counting.
                self.output(p[15], int(count == 15 and n[p[10]]),
                            (4.2, 15) if n[p[1]] else (3.7, 11.5))
            elif p[10] in changed:
                self.output(p[15], int(self.counts[ref] == 15 and n[p[10]]), (1.7, 8.5))
        elif part == "164":
            if sample(8, 9, (1, 2)):
                bit = n[p[1]] & n[p[2]]
                for i in (3, 4, 5, 6, 10, 11, 12, 13):
                    self.output(p[i], bit & n[p[9]], cq if n[p[9]] else reset)
                    bit = n[p[i]]
        elif part == "74":
            for clk, clr, d, q in ((3, 1, 2, 6), (11, 13, 12, 8)):
                if sample(clk, clr, [d]):
                    self.output(p[q], 1 - (n[p[d]] & n[p[clr]]), cq if n[p[clr]] else reset)
                    positive = 5 if q == 6 else 9
                    if p[positive] != "NC":
                        self.output(p[positive], n[p[d]] & n[p[clr]], cq if n[p[clr]] else reset)
        elif part == "112":
            for clk, clr, q in ((1, 15, 5), (13, 14, 9)):
                if sample(clk, clr, ()):
                    self.output(p[q], n[p[clr]], cq if n[p[clr]] else reset)
