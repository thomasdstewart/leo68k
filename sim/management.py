"""Ideal digital events for spec/reset.csv, in microseconds.

The two non-retriggerable timers have independent durations. The caller
supplies supervisor feedback. No analog propagation, rail ramps or noise.
"""
from dataclasses import dataclass


@dataclass
class ResetRequest:
    window_us: int = 700
    pulse_us: int = 700
    window_end: int = 0
    pulse_end: int = 0
    stages: int = 0
    level: bool = False
    enabled: bool = False
    last_us: int = -1

    def sample(self, us, pin, *, service=True, power_good=True, run=True, ready=True, por=True):
        """Apply each input change. True means Q1 sinks MR# through JP3."""
        if us <= self.last_us:
            raise ValueError("Events must be in time order")
        self.last_us = us
        high = bool(pin)  # R59 pulls an undriven pad low.
        if not por:
            self.pulse_end = us
        # U202.8 clears the first timer. RUN_N inhibits its A trigger.
        permit = por and power_good and ready and us >= self.pulse_end
        if not permit:
            self.window_end = us
        if us >= self.window_end:
            self.stages = 0
        # U204 can trigger on A falling or clear release while B is high.
        if permit and run and high and (not self.level or not self.enabled):
            if us >= self.window_end:
                self.window_end = us + self.window_us
            elif not self.level and self.stages == 3:
                self.pulse_end = us + self.pulse_us
                self.window_end = us
                self.stages = 0
        if self.level and not high and us < self.window_end:
            self.stages = ((self.stages << 1) | 1) & 3
        self.level, self.enabled = high, permit and run and us >= self.pulse_end
        # JP3 disconnects only the drain. RUN/READY loss cannot truncate Q.
        return service and us < self.pulse_end
