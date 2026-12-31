"""Post-layout sensitivity runs. Keep the original device model as a control."""
from pathlib import Path

from scripts.local import LocalBus
from sim.engine import TimingError
from sim.parts import load_table, wire_budget
from sim.report import CASES, save_csv
from sim.run import Bench

# Screening allowance, not an extracted via model.
VIA_PF = 0.30


def loads(traces):
    for net, _, prior, limit, pins in load_table(LocalBus.packages):
        trace = traces[net]
        total = prior - wire_budget(net) + float(trace["trace_pF"]) + VIA_PF * int(trace["vias"])
        yield net, trace["track_mm"], trace["vias"], round(total, 3), limit, round(limit-total, 3), pins


def delay_increment(net, pf, level):
    """Extra ns beyond a 50 pF test. ACT244 already uses loaded_delay."""
    excess = max(0, pf - 50)
    if net == "CIIN#":  # F21, TTL threshold band
        return excess * 1.2 / (1 if level else 20)
    if net in ("OPEN", "Q0", "IO_DONE"):  # AHCT273
        return excess * 4.45 / 8
    return 0


def sweep(traces, dest, *, load_floor=None, skew_ns=.5):
    rows = list(loads(traces))
    results, margins = [], []
    for mhz in (16, 25):
        for case in CASES:
            reverse = case.endswith("b")
            fast = ("Q7", "ACK#", f"DSACK{int(reverse)}#") if case.startswith("mixed") else ()
            b = Bench(1000/mhz, not case.startswith("min"), reverse, fast)
            for pin in b.s.clocks:
                if b.s.clocks[pin]:
                    b.s.clocks[pin] = skew_ns
            for net, _, _, pf, _, _, _ in rows:
                if load_floor:
                    pf = max(pf, load_floor.get(net, 0))
                b.s.load[net] = pf
                flight = float(traces[net]["barrel_and_track_ps"]) / 1000
                for level in (0, 1):
                    b.s.extra_ns[net, level] = (max(0, flight - b.s.wire)
                                                + delay_increment(net, pf, level))
            try:
                b.exercise()
            except TimingError as err:
                results.append((mhz, case, "FAIL", str(err)))
            else:
                results.append((mhz, case, "PASS", ""))
                for key, value in sorted(b.s.margins.items()):
                    margins.append((mhz, case, key, "pF" if key.endswith("(pF)") else "ns", value))
    save_csv(Path(dest) / "routed-margins.csv", [("MHz", "corner", "margin", "unit", "value"), *margins])
    save_csv(Path(dest) / "routed-timing.csv", [("MHz", "corner", "result", "first_failure"), *results])
    return [f"{mhz} {case}" for mhz, case, status, _ in results if status == "FAIL"]
