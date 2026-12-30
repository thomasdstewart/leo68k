"""Receiver-level clock sensitivity for the routed D artwork. Units ns, pF, nH."""
from xml.etree import ElementTree

from scripts.clock_integrity import DRIVER, branches
from scripts.jlcpcb import REVIEW, routing
from scripts.local import LocalBus
from sim.parts import loads

# Manual reduction of the four trees. Each edge is (parent, approximate
# electrical length in mm including barrels, child). Merge short pad stubs.
# Use the actual routed totals for L and C. Check lengths, via counts and load totals.
TREES = {
    "CLK.0": (17.733, 1, (("Y", .7, "TP21"), ("TP21", 6.4, "CPU"), ("TP21", 3.4, "R317"),
                          ("Y", 3.4, "U188.1"), ("U188.1", 5.2, "U188.13"))),
    "CLK.1": (20.968, 2, (("Y", 3.8, "via"), ("via", 2.45, "U102.11"), ("via", 7.2, "TP22"),
                          ("TP22", 2.4, "U129.2"), ("U129.2", 2.4, "U101.11"),
                          ("U129.2", 6, "U130.2"))),
    "CLK.2": (22.312, 2, (("Y", 7.7, "U134.11"), ("U134.11", 2.3, "via"),
                          ("via", 1.6, "U135.11"), ("U135.11", 1.9, "TP23"),
                          ("via", 2.4, "U136.11"), ("U136.11", 8.1, "U144.11"))),
    "CLK.3": (30.976, 4, (("Y", 10.9, "TP24"), ("TP24", 2.6, "tap"), ("tap", 3.4, "U171.11"),
                          ("tap", 5.9, "U177.11"), ("U177.11", 3.4, "U172.2"),
                          ("U172.2", 7, "U179.11"), ("U179.11", 3, "U173.2"))),
}


def networks():
    traces = routing()
    pins = dict(loads(LocalBus.packages)["CLK"])
    xml = ElementTree.parse(REVIEW / "netlist.xml")
    for index, driver_pin in enumerate((3, 5, 7, 8)):
        name = f"CLK.{index}"
        net = xml.find(f".//net[@name='{name}']")
        connected = {f"{node.get('ref')}.{node.get('pin')}" for node in net}
        expected = {f"U2.{driver_pin}", f"TP{21+index}.1"}
        for _, _, end in TREES[name][2]:
            if end in pins:
                expected.add("U1.E1" if end == "CPU" else end)
            elif end == "R317":
                expected.add("R317.1")
        if connected != expected:
            raise ValueError(f"Recheck {name} connections: {connected ^ expected}")
    for name, flight, pf, tap in sorted(branches()):
        mm, vias, edges = TREES[name]
        row = traces[name]
        if (float(row["track_mm"]), int(row["vias"])) != (mm, vias):
            raise ValueError(f"Review {name} tree after rerouting")
        inputs = {end: pins[end] for _, _, end in edges if end in pins}
        wire = pf - sum(inputs.values())
        if abs(wire - (.12 * mm + .3 * vias)) > .001:
            raise ValueError(f"Recheck {name} receivers")
        yield name, edges, inputs, flight, wire, tap


def receivers(network, driver, rise, series, step):
    """LC sections with half the distributed C at each end.

    Integrate the linear state equations using the matrix exponential
    with a piecewise constant ramp sampled at each interval midpoint.
    """
    import numpy as np
    from scipy.linalg import expm

    _, edges, inputs, flight, wire, tap = network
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
        line_l = .05 * flight * fraction
        line_r = .006 * mm
        caps[i] += wire * fraction / 2
        caps[j] += wire * fraction / 2
        a[n+j, i], a[n+j, j], a[n+j, n+j] = 1/line_l, -1/line_l, -line_r/line_l
        a[i, n+j], a[j, n+j] = -1, 1
    if tap:
        k = names.index("R317")
        a[k, k], a[k, -2] = -1/220, 1/220
        a[-2, k], a[-2, -2] = 1000/tap/220, -1000/tap/220
    a[:n] *= 1000/caps[:, None]
    advance = expm(a * step)
    state = np.zeros(len(a))
    wave = np.empty((round(12/step), n))
    for tick in range(len(wave)):
        state[-1] = min(1, (tick+.5)*step/ramp)
        state = advance @ state
        wave[tick] = state[:n]
    return {pin: wave[:, names.index(pin)] for pin in inputs}


def sweep(series=0, step=.005, *, branch=None):
    """Return spread plus the same 100 ps allowance used in the lumped model."""
    import numpy as np

    trees = [tree for tree in networks() if branch is None or tree[0] == branch]
    if not trees:
        raise ValueError(f"Unknown clock branch {branch}")
    for driver in DRIVER:
        for rise in (True, False):
            waves = {pin: wave for tree in trees
                     for pin, wave in receivers(tree, driver, rise, series, step).items()}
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


def damping():
    """Can different resistances on the four outputs fix the CPU branch alone?"""
    for half_ohms in range(21):
        resistance = half_ohms / 2
        cases = list(sweep(resistance, branch="CLK.0"))
        yield resistance, max(row[7] for row in cases), max(row[10] for row in cases)


if __name__ == "__main__":
    for resistance in (0, 4.7, 10):
        for row in sweep(resistance):
            print(*row)
    print("CLK.0 added ohms, maximum edge ns, maximum crossings")
    for row in damping():
        print(*row)
