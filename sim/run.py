"""Reproducible CPU stimuli and pin timing checks for the local northbridge."""
from bisect import bisect_right
from scripts.dram import fields, number
from sim.engine import Engine, TimingError, ps

RAM, BYTE, FAULT, VECTOR = (0, 1, 1), (2, 1, 1), (3, 0, 1), (3, 1, 0)


def at(log, ns):
    return log[bisect_right(log, (ps(ns), 2))-1][1]


def edges(log, value, start=0, stop=float("inf")):
    return [t/1000 for t, v in log[1:] if v == value and start <= t/1000 < stop]


def status(n):
    return number(n, "DSACK", 2, "#"), n["BERR#"], n["AVEC#"]


class Bench:
    # Stimulus for the asynchronous interface, not a timing guarantee.
    ack_drop_ns = 10

    def __init__(self, period, slow, reverse=False, fast_pins=()):
        self.t = period
        self.high = period - 19 if reverse else 19
        # Opposite launch/capture orders, at most 500 ps differential.
        skew = {f"U{i}": 0.5 * ((i % 2) ^ reverse) for i in range(101, 189)}
        self.s = Engine(slow, skew, fast_pins=fast_pins)
        self.s.drive(12, SUP_OK=1)
        self.now = 100
        self.cases = {}
        self.transactions = []
        self.strobe = 18 if reverse else 3

    def clocks(self, count):
        for _ in range(count):
            self.s.clock(self.now, self.high)
            self.now += self.t
        self.s.run(self.now - 0.001)

    def start(self):
        self.clocks(3985)
        s = self.s
        if not s.n["CPU_RESET#"] or not s.n["HALT#"]:
            raise TimingError("Startup did not release CPU")
        reset, = edges(s.log["CPU_RESET#"], 1)
        halt, = edges(s.log["HALT#"], 1)
        s.check("HALT lead", reset-halt)
        s.check("Reset clocks", reset-100-520*self.t)
        s.check("Power-up wait", edges(s.log["CAS0#"], 0)[0]-12-100000)
        if len(edges(s.log["RAS0#"], 0)) != 8:
            raise TimingError("Expected eight initial CBR cycles")
        self.cases["startup"] = (reset-14*self.t, self.now)

    def align(self, phase):
        self.clocks((phase - number(self.s.n, "P", 7)) % 128)

    def reply(self, name, accepted, ack):
        if ack is not None:
            # Sample raw high two synchronizer clocks before the decision.
            self.s.drive(accepted+(ack-2)*self.t-10, IO_ACK=1)

    def withdraw(self, release, ack):
        if ack is not None:
            self.s.drive(release+self.ack_drop_ns, IO_ACK=0)

    def beat(self, name, addr, expect, write=None, ack=None, size=1, fc=5):
        s, t, high = self.s, self.t, self.high
        start = self.now
        fall = start + high
        wire = s.wire
        asserted = fall + self.strobe + wire
        data_strobe = asserted + (t if write is not None else 0)
        s.drive(start+20+wire, **fields("A", addr, 32), **fields("S", size % 4, 2),
                **fields("FC", fc, 3), RW=int(write is None))
        s.drive(asserted, **{"AS#": 0})
        if write is not None:
            s.drive(data_strobe-5, D24=write & 1, D25=(write >> 1) & 1, D26=(write >> 2) & 1)
        s.drive(data_strobe, **{"DS#": 0})
        accepted = None
        deferred = False
        for _ in range(75):
            fall = self.now + high
            s.clock(self.now, high)
            s.run(fall-2)
            if accepted is None and s.n["ACCEPT"] and s.log["ACCEPT"][-1][0] > ps(start):
                accepted = self.now
                self.reply(name, accepted, ack)
            decision = status(s.n)
            self.now += t
            s.run(self.now-0.001)
            # S1 launches strobes. The first possible recognition is at end S2.
            if fall == start + high or decision == (3, 1, 1):
                continue
            if name == "ack64" and decision == FAULT and not deferred:
                # Also exercise a master recognizing asynchronous BERR one fall later.
                s.check("BERR first opportunity", fall-s.log["BERR#"][-1][0]/1000-2)
                deferred = True
                continue
            if decision != expect or status(s.n) != expect:
                raise TimingError(f"{name} expected {expect}, saw {decision} at {fall}")
            sample = fall+t
            release = sample + (18 if self.strobe == 18 else 0) + wire
            s.drive(release, **{"AS#": 1, "DS#": 1})
            self.withdraw(release, ack)
            self.clocks(1)
            self.cases[name] = (start, release+40)
            self.transactions.append((name, addr, write, start, asserted, data_strobe,
                                      fall, sample, release, expect, accepted))
            return
        raise TimingError(f"{name} did not terminate")

    def exercise(self):
        self.start()
        self.beat("flash", 0xF0000008, BYTE, fc=6)
        self.beat("alias", 0x00000000, BYTE, fc=6)
        self.beat("alias_end", 0x00080000, RAM, size=4)
        self.beat("overlay", 0xD0000000, BYTE, write=1)
        self.align(118)
        self.beat("write", 0x01246808, RAM, write=0x5A, size=4)
        self.beat("read", 0x01246808, RAM, size=4)
        self.beat("byte", 0x00112403, RAM, write=0xA5)
        self.beat("read0", 0x00112403, RAM)
        self.align(88)
        self.beat("timeout", 0xE0000000, FAULT)
        self.beat("ack63", 0xE0000000, BYTE, ack=63)
        self.beat("ack64", 0xE0000000, FAULT, ack=64)
        self.beat("unmapped", 0x2000000, FAULT)
        self.beat("iack", 0xFFFFFFF7, VECTOR, fc=7)
        self.beat("recover", 0xF0000000, BYTE, fc=6)
        self.clocks(32)
        self.verify()
        self.reset_in_write()
        return self

    def verify(self):
        from sim.verify import check_bus, check_simm
        check_bus(self)
        check_simm(self)

    def reset_in_write(self):
        s = self.s
        start = self.now
        s.drive(start+20, **fields("A", 0x1123450, 32), S0=0, S1=0, RW=0)
        s.drive(start+self.high+7, **{"AS#": 0})
        s.drive(start+self.high+7+self.t, **{"DS#": 0})
        for _ in range(48):
            self.clocks(1)
            if not s.n["CAS0#"] and not s.n["WE#"]:
                break
        else:
            raise TimingError("Reset stimulus missed active write")
        cut = self.now+2
        s.drive(cut, SUP_OK=0)
        s.drive(cut+200, **{"AS#": 1, "DS#": 1})
        self.clocks(12)
        for key in ("CPU_RESET#", "HALT#", "ROM_OFF", "LED", "GO", "IO_REQ", "FLASH_OE",
                    "EN0", "EN1", "EN2", "EN3"):
            if s.n[key]:
                raise TimingError(f"Reset left {key} asserted or high")
        if status(s.n) != (3, 1, 1) or not all(s.n[f"{k}{i}#"]
                                              for i in range(4) for k in ("CAS", "RAS")):
            raise TimingError("Reset failed to idle memory or CPU responses")
        self.cases["reset"] = start, self.now
