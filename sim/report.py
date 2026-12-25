"""Generate VCD and per-clock pin timing tables. Run with python3 -m sim.report."""
import csv
from pathlib import Path

from scripts.local import LocalBus
from sim.engine import ps
from sim.parts import load_table
from sim.run import Bench, at

OUT = Path("build/review/timing")
CASES = ("min-a", "min-b", "max-a", "max-b", "mixed-a", "mixed-b")
SIGNALS = """CLK CLK_U177 CLK_U172 SUP_OK CPU_RESET# HALT# AS# DS# RW CIIN#
ASLIVE AS_OK DS_OK ACCEPT OPEN REQ PEND GO BUSY MUX REF_C# REF_R#
RAS0# RAS1# RAS2# RAS3# CAS0# CAS1# CAS2# CAS3# WE# W EN0 EN1 EN2 EN3
FLASH# FLASH_OE ROM_OFF LED IO_REQ IO_ACK ACK2 IO_DONE LAST# TC6
DSACK0# DSACK1# BERR# AVEC#""".split()


def save_csv(path, rows):
    with path.open("w", newline="") as out:
        csv.writer(out, lineterminator="\n").writerows(rows)


def vcd(path, bench, start, stop, extra=()):
    """Emit a standalone capture in picoseconds with a fresh time origin."""
    log = bench.s.log
    names = SIGNALS + list(extra) + [f"MA{i}" for i in range(11)] + [f"A{i}" for i in range(32)]
    ids = {k: chr(33+i) for i, k in enumerate(names[:90])}
    ids.update({k: "s"+str(i) for i, k in enumerate(names[90:])})
    with path.open("w") as out:
        out.write("$timescale 1ps $end\n$scope module leo68k $end\n")
        for key in names:
            out.write(f"$var wire 1 {ids[key]} {key.replace('#', '_n')} $end\n")
        out.write("$upscope $end\n$enddefinitions $end\n#0\n$dumpvars\n")
        for key in names:
            out.write(f"{at(log[key], start)}{ids[key]}\n")
        out.write("$end\n")
        events = sorted((ts-ps(start), key, bit) for key in names
                        for ts, bit in log[key] if ps(start) < ts <= ps(stop))
        previous = 0
        for ts, key, bit in events:
            if ts != previous:
                out.write(f"#{ts}\n")
                previous = ts
            out.write(f"{bit}{ids[key]}\n")


def suite(out=OUT):
    out.mkdir(exist_ok=True, parents=True)
    save_csv(out / "fanout.csv", [("net", "receivers", "pF", "limit_pF", "pins"),
                                  *load_table(LocalBus.packages)])
    for mhz in (16, 25):
        results = []
        for case in CASES:
            reverse = case.endswith("b")
            fast = ("Q7", "ACK#", f"DSACK{int(reverse)}#") if case.startswith("mixed") else ()
            b = Bench(1000/mhz, not case.startswith("min"), reverse, fast)
            try:
                b.exercise()
            finally:
                vcd(out / f"{mhz}MHz-{case}.vcd", b, 0, b.s.time/1000)
            results.append(b.s.margins)
            save_csv(out / f"{mhz}MHz-{case}-events.csv",
                     [("case", "start_ns", "end_ns"), *((key, *times) for key, times in b.cases.items())])
            if case == "mixed-a":
                # A compact review trace alongside full-run CI artifacts.
                vcd(out / f"{mhz}MHz.vcd", b, b.cases["write"][0]-b.t, b.cases["read"][1]+b.t)
        rows = [("margin", "unit", *CASES, "minimum")]
        for key in sorted(results[0]):
            values = [r[key] for r in results]
            rows.append((key, "pF" if key.endswith("(pF)") else "ns", *values, min(values)))
        save_csv(out / f"{mhz}MHz.csv", rows)
        print(f"{mhz} MHz: {len(CASES)} runs, {len(rows)-1} margin checks, {out}")


if __name__ == "__main__":
    suite()
