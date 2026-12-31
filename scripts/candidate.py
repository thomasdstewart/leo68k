"""Generate engineering evidence for one build. No fabrication release mode."""
from collections import Counter, defaultdict
from hashlib import sha256
import json
from itertools import product
from math import cos, exp, pi, sin, sqrt
from pathlib import Path
import subprocess
from zipfile import ZipFile, ZIP_DEFLATED

from scripts import clock_integrity, clock_tree, electrical
from scripts.jlcpcb import HOLD, OUT, PCB, REVIEW, read, routing, write

DEST = REVIEW.parent / "verification"


def response(delay_ps, pf, resistance):
    """Unit step into lumped series L, R and shunt C. Return peak and first 10–90 rise."""
    # 50 ohms times line flight gives inductance in pH. Use ps and pF.
    inductance = 50 * delay_ps
    damping = .5 * resistance * sqrt(pf / inductance)
    peak = exp(-pi*damping/sqrt(1-damping**2)) if damping < 1 else 0

    def step(t):
        if damping < 1:
            w = sqrt(1-damping**2)
            return 1 - exp(-damping*t) * (cos(w*t) + damping/w*sin(w*t))
        if damping == 1:
            return 1 - (1+t)*exp(-t)
        d = sqrt(damping**2-1)
        return 1 - ((damping+d)*exp((-damping+d)*t) - (damping-d)*exp((-damping-d)*t))/(2*d)

    def crossing(level):
        low, high = 0, pi / sqrt(1-damping**2) if damping < 1 else 10*damping
        for _ in range(50):
            mid = (low+high)/2
            if step(mid) >= level:
                high = mid
            else:
                low = mid
        return high * sqrt(inductance*pf) / 1000

    return round(100*peak, 3), round(crossing(.9)-crossing(.1), 4)


def signals():
    spans = defaultdict(list)
    for row in read(OUT / "all-plane-spans.csv"):
        if row["net"] not in {"3V3", "VCC", "AUX", "GND", "/IO/1V1"}:
            spans[row["net"]].append(row)
    loads = {r["net"]: r for r in read(OUT / "loads.csv")}
    traces = routing()
    returns, steps = [], []
    covered = set()
    for net, rows in sorted(spans.items()):
        short = net.split("/")[-1]
        lengths = Counter()
        for r in rows:
            lengths[r["projection"]] += float(r["track_mm"])
        gaps = [r for r in rows if r["projection"] == "gap"]
        worst = max(gaps, key=lambda r: float(r["track_mm"]), default={})
        dual = bool(lengths["VCC"] and lengths["3V3"])
        returns.append([net, int(dual), *(round(lengths[s], 4) for s in ("GND", "VCC", "3V3", "gap")),
                        worst.get("track_mm", 0), *(worst.get(s, "") for s in
                                                    ("layer", "x1_mm", "y1_mm", "x2_mm", "y2_mm"))])
        if short not in loads:
            continue
        row = loads[short]
        flight = float(traces[short]["barrel_and_track_ps"])
        if flight <= 0:
            continue
        if short in covered:
            raise ValueError(f"Ambiguous load for {net}")
        covered.add(short)
        pf = float(row["estimated_pF"])
        for ohms in (25, 50, 75):
            steps.append((net, flight, pf, ohms, *response(flight, pf, ohms)))
    if covered != loads.keys():
        raise ValueError(f"Missing step response for {loads.keys() - covered}")
    write(DEST / "returns.csv", ["net", "both_supplies", "GND_mm", "VCC_mm", "3V3_mm", "gap_mm",
                                 "longest_single_gap_mm", "layer", "x1", "y1", "x2", "y2"], returns)
    write(DEST / "steps.csv", ["net", "flight_ps", "pF", "ohms", "overshoot_pct", "rise_ns"], steps)
    return sum(row[1] for row in returns)


def electrical_review():
    """Keep model failures in the HOLD report, even when digital timing passes."""
    trips = dict(electrical.thresholds(REVIEW / "netlist.xml"))
    corners = [(v, r, *row) for v in (3.135, 3.3, 3.465) for r in (0, 4.7, 10)
               for row in clock_integrity.sweep(r, v)]
    write(DEST / "clock.csv", ["V", "added_ohms", "driver", "edge", "skew_ns",
                               "edge_ns", "excursion_V", "crossings"], corners)
    failures = [f"{v} V {model} {edge}" for v, r, model, edge, skew, width, peak, n in corners
                if r == 0 and (skew > .5 or width > 4 or peak >= .5 or n != 1)]
    trees = list(clock_tree.sweep())
    write(DEST / "receivers.csv", ["V", "added_ohms", "driver", "edge", "first", "last",
                                   "skew_ns", "edge_ns", "peak_pin", "excursion_V",
                                   "crossings", "recrossing_pins"], trees)
    limits = [(scale, *row) for scale in (.95, 1, 1.05)
              for row in clock_tree.sweep(scale=scale, corners=True)]
    write(DEST / "clock-corners.csv", ["inductance_scale", "V", "added_ohms", "driver", "edge",
                                       "first", "last", "skew_ns", "edge_ns", "peak_pin", "excursion_V",
                                       "crossings", "recrossing_pins"], limits)
    fitted = trees + [row[1:] for row in limits]
    if any(r[6] > .5 or r[7] > 4 or r[9] >= .5 or r[10] != 1 for r in fitted):
        raise ValueError("Receiver clock screen failed")
    if min(clock_tree.watchdog(27.52)[1:]) < 3:
        raise ValueError("16 MHz watchdog pulse too short")
    return dict(advanced_review="HOLD: run separate coupled-load and nonlinear screens "
                                "in docs/electrical-review.md before freeze",
                receiver_max_skew_ns=max(row[6] for row in fitted),
                receiver_max_crossings=max(row[10] for row in fitted),
                receiver_max_edge_ns=max(row[7] for row in fitted),
                receiver_max_excursion_V=max(row[9] for row in fitted),
                watchdog_RC_high_low_ns={str(t): clock_tree.watchdog(t) for t in (27.52, 19)},
                calculated_V=trips, undamped_control_flags=failures,
                selected_example=electrical.screen(trips, trips["VCC selected"], trips["3V3 selected"],
                                                  delay_us=1, vcc_uf=750, io_uf=110),
                isolation_spare_V={rail: electrical.isolation(rail, trips[detector][0], 1, cap)
                                   for rail, detector, cap in (("3V3", "IO falling", 110),
                                                               ("VCC", "VCC falling", 750))},
                thermal_W_and_C=list(electrical.heat()), measurements="OPEN")


def summarize():
    report = json.loads((OUT / "HOLD.json").read_text())
    if report["board_sha256"] != sha256(PCB.read_bytes()).hexdigest():
        raise ValueError("Stale board review")
    for key in ("screen_markers", "over_budget", "timing_failures", "via_centres_in_smd_pads"):
        if report[key]:
            raise ValueError(f"Check {key}")
    risks = defaultdict(Counter)
    for kind in ("paste", "mask"):
        for r in read(OUT / f"via-{kind}.csv"):
            for part in ("drill", "land"):
                if float(r[f"{part}_reserve_mm"]) <= 0:
                    risks[r["via_net"], r["via_x_mm"], r["via_y_mm"]][kind, part] += 1
    write(DEST / "registration.csv", ["net", "x", "y", "paste_drill", "paste_land", "mask_drill", "mask_land"],
          [(*key, *(r[a, b] for a in ("paste", "mask") for b in ("drill", "land")))
           for key, r in sorted(risks.items())])
    contention = read(REVIEW / "firmware/contention.csv")
    cases = [(int(r["MHz"]), int(r["extra_wait_per_memory_instruction"])) for r in contention]
    if sorted(cases) != list(product((16, 25), range(4))):
        raise ValueError("Incomplete contention sweep")
    if any(float(row["spare_cycles"]) < 0 or float(row["ACK_spare_ns"]) <= 0
           for row in contention):
        raise ValueError("Service allocation exceeded within the three-wait sweep")
    arbitration = read(REVIEW / "firmware/arbitration.csv")
    if ([int(r['extra_wait_per_data_beat']) for r in arbitration] != list(range(5))
            or any(int(r['spare_cycles']) < 0 for r in arbitration[:3])):
        raise ValueError("Check data-beat contention sweep")
    aux = read(DEST / "aux.csv")
    samples = [(int(r["cells_per_mm"]), r["ref"], float(r["A"])) for r in aux]
    if sorted(samples) != list(product((4, 6), ("U2", "X1"), (.100, .1168, .11845))):
        raise ValueError("Incomplete AUX sweep")
    if not all(0 < float(row["loop_mV"]) <= 20 for row in aux):
        raise ValueError("Check AUX startup and steady voltage drop")
    return dict(status=HOLD, electrical=electrical_review(),
                board_sha256=report["board_sha256"], dual_supply_signals=signals(),
                vias_requiring_review=len(risks), checked_pickups=report["checked_pickups"],
                worst_aux_mV=max(float(row["loop_mV"]) for row in aux), service=contention, arbitration=arbitration)


def check_review_files(files, directory):
    """Reject stale files left in the review directory by a prior revision."""
    manifest = directory / "SHA256SUMS"
    expected = {name: digest for digest, name in
                (line.split("  ", 1) for line in manifest.read_text().splitlines())}
    for path in files:
        if path.parent == directory and path != manifest:
            if path.name not in expected or sha256(path.read_bytes()).hexdigest() != expected[path.name]:
                raise ValueError(f"Outside current review or stale: {path}")


def main():
    report = summarize()
    (DEST / "HOLD-summary.json").write_text(json.dumps(report, indent=2) + "\n")
    # Include evidence only. Keep the fabrication plots and order files separate.
    files = [PCB, OUT / "SHA256SUMS", OUT / "HOLD.json", REVIEW / "erc.rpt", REVIEW / "layout/drc.json"]
    # D uses the autonomous onboard sink. Old C controller files can linger
    # in an incremental build and must never enter the candidate archive.
    files.append(Path("hardware/rev-d/routes.csv"))
    files.extend(REVIEW / name for name in ("kicad-version.txt", "netlist.xml", "layout/routing.csv",
                                            "firmware/leo_io.dis"))
    files.extend(OUT / name for name in ("usb-power.md", "power.md", "sourcing.md", "power-budget.csv",
                                         "component-limits.csv", "routed-timing.csv", "routed-margins.csv", "loads.csv",
                                         "via-mask.csv", "via-paste.csv", "pickups.csv", "transitions.csv",
                                         "supply-paths.csv", "all-plane-spans.csv"))
    files.extend(REVIEW / name for name in ("rom/leo68k.bin", "monitor/monitor.bin", "monitor/sd.img",
                                            "monitor/console.log", "firmware/leo_io.bin", "firmware/service.csv",
                                            "firmware/contention.csv", "firmware/arbitration.csv", "firmware/instructions.csv"))
    for folder in ("bringup", "timing"):
        files.extend(p for p in (REVIEW / folder).iterdir() if p.suffix in (".json", ".csv", ".vcd"))
    files.extend(DEST / name for name in ("aux.csv", "plane-dc.csv", "clock.csv", "receivers.csv",
                                         "clock-corners.csv", "steps.csv", "returns.csv",
                                         "registration.csv", "HOLD-summary.json"))
    check_review_files(files, OUT)
    manifest = DEST / "SHA256SUMS"
    manifest.write_text("".join(f"{sha256(p.read_bytes()).hexdigest()}  {p}\n" for p in sorted(files)))
    subprocess.run(["sha256sum", "--quiet", "-c", manifest], check=True)
    with ZipFile(DEST / "HOLD-evidence.zip", "w", ZIP_DEFLATED) as out:
        for path in [*files, manifest]:
            out.write(path)
    print(report)


if __name__ == "__main__":
    main()
