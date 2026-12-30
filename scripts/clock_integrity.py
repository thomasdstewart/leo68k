"""14T routed clock sensitivity. Linearized CDCV304, not full IBIS waveforms."""
from xml.etree import ElementTree

from scripts.jlcpcb import REVIEW, read, routing
from sim.routed import loads

# TI SCAC024 rev 1.3, CDCV304_OUT_3p3. Package R (ohm), L (nH), C (pF),
# pullup/down mA at |Vdrop|=1.6698 V and 20-80 ramp times into 50 ohms (ps).
DRIVER = {
    "typ": (.040, 2.625, .304, 67.9574, 87.6619, 193.407, 201.833),
    "slow": (.034, 2.419, .286, 52.8953, 68.692, 351.519, 345.663),
    "fast": (.046, 2.861, .321, 84.2668, 102.604, 125.538, 127.266),
}


def edge(driver, rise, flight_ps, load_pf, tap_pf, series=0, step=.005, supply=3.3):
    """Solve a normalized rising excursion in ns, nH, pF and A per volt.

    Falling excursion uses pulldown and complementary crossing voltage.
    The isolated watchdog is a separate RC load at the receiving end.
    """
    r, l, c, up, down, tr, tf = DRIVER[driver]
    r += 1669.8 / (up if rise else down) + series
    l += .05 * flight_ps
    c += load_pf
    ramp = (tr if rise else tf) / 600

    def rates(t, i, v, w):
        branch = (v-w)/220 if tap_pf else 0
        return ((min(1, t/ramp) - v - r*i)/l, 1000*(i-branch)/c,
                1000*branch/tap_pf if tap_pf else 0)

    y = (0., 0., 0.)
    trigger = 1.5 / supply if rise else 1 - 1.5 / supply
    crossings = {}
    peak = changes = 0
    for tick in range(round(12 / step)):
        t = tick * step
        previous = y[1]
        a = rates(t, *y)
        b = rates(t+step/2, *(u+step*z/2 for u, z in zip(y, a)))
        d = rates(t+step/2, *(u+step*z/2 for u, z in zip(y, b)))
        e = rates(t+step, *(u+step*z for u, z in zip(y, d)))
        y = tuple(u + step/6*(f+2*g+2*h+j) for u, f, g, h, j in zip(y, a, b, d, e))
        v = y[1]
        peak = max(peak, v)
        changes += (previous >= trigger) != (v >= trigger)
        for level in (.1, trigger, .9):
            if previous < level <= v:
                crossings.setdefault(level, t + step*(level-previous)/(v-previous))
    return crossings[trigger], crossings[.9]-crossings[.1], max(0, peak-1)*supply, changes


def branches():
    xml = ElementTree.parse(REVIEW / "netlist.xml")
    if xml.findtext(".//comp[@ref='R317']/value") != "220":
        raise ValueError("Check clock tap")
    traces = {r["net"]: r for r in read(REVIEW / "layout/routing.csv")}
    tap = traces["/Supply/CLK_TAP"]
    cap = float(tap["trace_pF"]) + .30 * int(tap["vias"]) + 3
    for name, _, _, pf, *_ in loads(routing()):
        if name.startswith("CLK."):
            yield name, float(traces[name]["barrel_and_track_ps"]), pf, cap if name == "CLK.0" else 0


def sweep(series=0, supply=3.3):
    clocks = list(branches())
    for driver in DRIVER:
        for rise in (True, False):
            results = [edge(driver, rise, *args, series, supply=supply) for _, *args in clocks]
            times, widths, volts, changes = zip(*results)
            yield (driver, "rise" if rise else "fall", max(times)-min(times)+.100,
                   max(widths), max(volts), max(changes))


if __name__ == "__main__":
    print("supply, added ohms, model, edge, skew+100ps ns, 10–90 ns, excursion V, crossings")
    for supply in (3.135, 3.3, 3.465):
        for resistor in (0, 4.7, 10):
            for model, side, skew, width, volts, count in sweep(resistor, supply):
                print(supply, resistor, model, side, f"{skew:.4f} {width:.4f} {volts:.4f}", count)
