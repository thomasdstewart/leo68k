"""External supply contract, in microseconds. No dependence on U4 firmware."""
from dataclasses import dataclass


@dataclass
class Sequencer:
    state: str = "off"
    since: int = 0
    clock_seen: bool = False

    def sample(self, us, vcc, aux, io, clock_ok, *, fault=False):
        """Check startup samples. Return True only for high-impedance MR#."""
        plateau = 3.9 <= vcc <= 4.1
        auxiliary = 3.135 <= aux <= 3.465
        full = 5 <= vcc <= 5.25
        ready = 3.25 <= io <= 3.465
        valid = full and auxiliary and ready and clock_ok
        state = self.state
        if fault or min(vcc, aux, io) < 0 or vcc > 5.25 or aux > 3.465 or io > 3.465:
            self.state = "trip"
        elif state == "off":
            if io or aux or vcc > 4.1:
                self.state = "trip"
            elif plateau:
                self.state = "start"
        elif state == "start":
            if not plateau or io:
                self.state = "trip"
            elif auxiliary:
                self.since, self.state = us, "settle"
        elif state == "settle":
            elapsed = us - self.since
            if clock_ok and elapsed <= 10000:
                self.clock_seen = True
            if not plateau or not auxiliary or io:
                self.state = "trip"
            elif elapsed >= 10000 and not (self.clock_seen and clock_ok):
                self.state = "trip"
            elif elapsed >= 12000:
                self.state = "rise"
        elif state == "rise":
            if not auxiliary or not clock_ok or io or vcc < 3.9:
                self.state = "trip"
            elif full:
                self.state = "io"
        elif state == "io":
            if not full or not auxiliary or not clock_ok:
                self.state = "trip"
            elif ready:
                self.since, self.state = us, "hold"
        elif state in ("hold", "run"):
            if not valid:
                self.state = "trip"
            elif us - self.since >= 100:
                self.state = "run"
        return self.state == "run"
