"""Receiver-level clock sensitivity for the routed D artwork. Units ns, pF, nH."""
from itertools import product

from scripts.clock_routes import DAMPERS, PAD_PF, PACKAGE_NH, TAP_OHMS, branch, check_netlist

from scripts.clock_integrity import DRIVER, branches
from scripts.jlcpcb import LAYOUT, REVIEW, read, routing
from scripts.local import LocalBus
from sim.parts import loads

# Lock the lengths on each side of each resistor. Moving a resistor can
# alter the delay to a receiver while preserving total copper and via count.
SECTIONS_MM_VIAS = {
    "CLK.0": (7.721, 1), "/CPU/CLK.0C": (5.948, 0), "CLK.0F": (6.557, 0),
    "/CPU/CLK.1S": (1.453, 0), "CLK.1": (19.250, 2),
    "CLK.2": (20.392, 2), "CLK.2F": (1.280, 0),
    "CLK.3": (23.779, 2), "CLK.3F": (6.643, 2),
}

# Parent, length weight in mm including barrels, child. The two terminals
# of each damper are discrete nodes. A zero-length edge is the component.
# Merge short pad stubs and scale trace sections to the exported total.
TREES = {
    "CLK.0": (20.226, 1, (("Y", .68, "via"), ("via", .66, "R70.1"),
                          ("R70.1", 0, "R70.2"), ("R70.2", 5.948, "CPU"),
                          ("via", 2.02, "TP21"), ("TP21", 1.66, "R317"),
                          ("Y", 4.29, "R71.1"),
                          ("R71.1", 0, "R71.2"), ("R71.2", 1.36, "U188.1"),
                          ("U188.1", 5.2, "U188.13"))),
    "CLK.1": (20.703, 2, (("Y", 1.45, "R72.1"), ("R72.1", 0, "R72.2"),
                          ("R72.2", 2.1, "via"), ("via", 2.45, "U102.11"),
                          ("via", 7.2, "TP22"), ("TP22", 2.4, "U129.2"),
                          ("U129.2", 2.4, "U101.11"), ("U129.2", 6, "U130.2"))),
    "CLK.2": (21.672, 2, (("Y", 7.7, "U134.11"), ("U134.11", 2.3, "via"),
                          ("via", 1.6, "U135.11"), ("U135.11", 1.9, "TP23"),
                          ("via", 2.4, "U136.11"), ("U136.11", 6.18, "R73.1"),
                          ("R73.1", 0, "R73.2"), ("R73.2", 1.28, "U144.11"))),
    "CLK.3": (30.422, 4, (("Y", 10.9, "TP24"), ("TP24", 2.6, "tap"), ("tap", 3.4, "U171.11"),
                          ("tap", 5.9, "U177.11"), ("U177.11", 3.4, "U172.2"),
                          ("U172.2", .9, "R74.1"), ("R74.1", 0, "R74.2"),
                          ("R74.2", 5.5, "U179.11"), ("U179.11", 3, "U173.2"))),
}


def networks():
    sections = {r["net"]: (float(r["track_mm"]), int(r["vias"]))
                for r in read(LAYOUT / "routing.csv") if r["net"] in SECTIONS_MM_VIAS}
    if sections != SECTIONS_MM_VIAS:
        raise ValueError("Recheck section lengths and clock model after rerouting")
    traces = routing()
    pins = dict(loads(LocalBus.packages)["CLK"])
    nodes = check_netlist(REVIEW / "netlist.xml")
    for index, (name, flight, pf, tap) in enumerate(sorted(branches())):
        mm, vias, edges = TREES[name]
        row = traces[name]
        if abs(float(row["track_mm"]) - mm) > .001 or int(row["vias"]) != vias:
            raise ValueError(f"Review {name} tree after rerouting")
        inputs = {end: pins[end] for _, _, end in edges if end in pins}
        sections = {"Y": nodes["U2", "3578"[index]]}
        pads = 0
        for parent, length, end in edges:
            section = sections[parent]
            if not length:
                source, target, _ = DAMPERS[parent.split(".")[0]]
                if section != source:
                    raise ValueError(f"Check {parent}")
                section = target
                pads += 2
            sections[end] = section
            key = "U1.E1" if end == "CPU" else end + ".1" if end.startswith(("TP", "R317")) else end
            if "." in key and (nodes[tuple(key.split("."))] != section or branch(section) != name):
                raise ValueError(f"Check clock connection at {key}")
        wire = pf - sum(inputs.values()) - pads*PAD_PF
        if abs(wire - (.12 * mm + .3 * vias)) > .001:
            raise ValueError(f"Recheck {name} receivers")
        yield name, edges, inputs, flight, wire, tap


def receivers(network, driver, rise, series, step, *, scale=1., factors=None):
    """LC sections with half the distributed C at each end.

    Integrate the linear state equations using the matrix exponential
    with a piecewise constant ramp sampled at each interval midpoint.
    """
    import numpy as np
    from scipy.linalg import expm

    _, edges, inputs, flight, wire, tap = network
    factors = factors or {}
    r, inductance, c, up, down, tr, tf = DRIVER[driver]
    r += 1669.8 / (up if rise else down) + series
    ramp = (tr if rise else tf) / 600
    names = ["Y"] + [end for _, _, end in edges]
    n = len(names)
    length = sum(mm for _, mm, _ in edges)
    caps = np.array([inputs.get(pin, 0.) for pin in names])
    caps[0] = c
    # States are node voltages, incoming branch currents, tap and source.
    a = np.zeros((2*n+2, 2*n+2))
    a[n, n], a[n, 0], a[n, -1] = -r/inductance, -1/inductance, 1/inductance
    a[0, n] = 1
    for j, (parent, mm, _) in enumerate(edges, 1):
        i = names.index(parent)
        fraction = mm / length
        if mm:
            line_l = .05 * flight * fraction * scale
            line_r = .006 * mm
            cap = wire * fraction / 2
        else:
            ref = parent.split(".")[0]
            line_l = PACKAGE_NH
            line_r = DAMPERS[ref][2] * factors.get(ref, 1.)
            cap = PAD_PF
        caps[i] += cap
        caps[j] += cap
        a[n+j, i], a[n+j, j], a[n+j, n+j] = 1/line_l, -1/line_l, -line_r/line_l
        a[i, n+j], a[j, n+j] = -1, 1
    if tap:
        k = names.index("R317")
        tap_r = TAP_OHMS * factors.get("R317", 1.)
        a[k, k], a[k, -2] = -1/tap_r, 1/tap_r
        a[-2, k], a[-2, -2] = 1000/tap/tap_r, -1000/tap/tap_r
    a[:n] *= 1000/caps[:, None]
    advance = expm(a * step)
    state = np.zeros(len(a))
    wave = np.empty((round(12/step), n))
    for tick in range(len(wave)):
        state[-1] = min(1, (tick+.5)*step/ramp)
        state = advance @ state
        wave[tick] = state[:n]
    return {pin: wave[:, names.index(pin)] for pin in inputs}


def variants(name):
    """Independent resistor endpoints including ±2% drift and assembly allowance."""
    refs = [r for r, (source, _, _) in DAMPERS.items() if branch(source) == name]
    if name == "CLK.0":
        refs.append("R317")
    for signs in product((-1, 1), repeat=len(refs)):
        yield {ref: 1 + sign*(.07 if ref == "R71" else .03) for ref, sign in zip(refs, signs)}


def sweep(series=0, step=.005, *, scale=1., corners=False, shorted=False):
    """Compare all pins, including the 100 ps allowance used in the lumped screen.

    In corner mode combine the earliest and latest results across all independent
    resistor selections, even if they would require different parts on one branch.
    """
    import numpy as np

    cases = []
    for tree in networks():
        if shorted:
            choices = [{ref: 0 for ref in DAMPERS}]
        else:
            choices = variants(tree[0]) if corners else [{}]
        for factors in choices:
            tag = "".join("+" if v > 1 else "-" for v in factors.values()) if corners else ""
            cases.append((tree, factors, tag))
    for driver in DRIVER:
        for rise in (True, False):
            waves = {pin + tag: wave for tree, factors, tag in cases
                     for pin, wave in receivers(tree, driver, rise, series, step, scale=scale, factors=factors).items()}
            for supply in (3.135, 3.3, 3.465):
                times, widths, peaks, counts = {}, [], {}, {}
                trigger = 1.5 / supply if rise else 1 - 1.5 / supply
                for pin, wave in waves.items():
                    if not np.all(np.isfinite(wave)) or wave[-1] < .9:
                        raise ValueError(f"Unsettled clock at {pin}")
                    times[pin] = step * (1 + np.argmax(wave >= trigger))
                    widths.append(step * (np.argmax(wave >= .9) - np.argmax(wave >= .1)))
                    peaks[pin] = max(0, (wave.max()-1)*supply)
                    counts[pin] = int(np.count_nonzero(np.diff(wave >= trigger)))
                yield (supply, series, driver, "rise" if rise else "fall",
                       min(times, key=times.get), max(times, key=times.get),
                       max(times.values())-min(times.values())+.100, max(widths),
                       max(peaks, key=peaks.get), max(peaks.values()), max(counts.values()),
                       " ".join(pin for pin, count in counts.items() if count != 1))


def watchdog(phase_ns):
    """RC screen at U304.B. Allow 100 mV residual driver drop at each rail."""
    from math import log
    tap = next(tree[-1] for tree in networks() if tree[-1])
    # Conservative isolated transitions. Reserve 4 ns for the source edge.
    # 50 ohms extra source resistance and 2 pF extra input/stray allowance.
    tau = (TAP_OHMS*1.03 + 50) * (tap+2) / 1000
    high = -tau*log(1-2/(3.135-.1))
    low = -tau*log((.8-.1)/(3.465-.1))
    return tau, phase_ns-4-high, phase_ns-4-low


if __name__ == "__main__":
    for row in sweep():
        print(*row)
    for phase in (27.52, 19):
        print("Watchdog RC and valid high/low ns", phase, watchdog(phase))
