"""14T corner calculations for Revision E. See docs/usb-power.md for sources and exclusions."""
from itertools import product
from math import log
from xml.etree import ElementTree

from scripts import jlcpcb
from scripts.power import budget


def bounds(top, bottom, limits, bias_na, error=.001, shunt=None):
    """Output at threshold in volts. Resistances in kΩ. Optional Q302 leg."""
    values = []
    for factor, other, reference, sign in product((1-error, 1+error), (1-error, 1+error),
                                                   limits, (-1, 1)):
        ratio = top*factor / (bottom*other)
        if shunt:
            ratio += top*factor / (shunt*other)
        values.append(reference*(1+ratio) + sign*bias_na*top*factor*1e-6)
    return min(values), max(values)


def thresholds(netlist, error=.001):
    tree = ElementTree.parse(netlist)
    values = {p.get("ref"): p.findtext("value") for p in tree.findall(".//comp")}

    def resistance(i):
        s = values[f"R{i}"]
        return float(s.replace("k", ".")) if "k" in s else float(s)/1000

    # TPS7A20 DBV, SBVS338H p. 6. VIN >= 3.6 V, 1 to 300 mA in regulation.
    # Budget the full 20 mV DC loop loss at minimum output, zero at maximum.
    if values["U303"] != "TPS7A2033PDBVR":
        raise ValueError("Review AUX tolerance")
    yield "AUX at load", (3.3 * .985 - .020, 3.3 * 1.015)

    # REF3425 allocation includes drift and assembly. Add 3 mV for
    # comparator offset and common-mode error, plus 25 nA at each tap.
    trip = (2.5 * .9985 - .003, 2.5 * 1.0015 + .003)
    # Biases are swept in both directions. The 5 nA U302 term is typical.
    for name, first, limits, bias in [
        ("EF_EN", 306, (1.183, 1.223), 100), ("EF_OV", 308, (1.183, 1.223), 100),
        ("PGTH", 310, (1.183, 1.223), 300), ("VCC", 315, (.775, .815), 5),
        ("3V3", 326, (.788, .8128), 100), ("IO_EN", 320, (.396, .404), 25),
        ("no clock", 323, (.396, .404), 15), ("clock OK", 323, (.396, .404), 15),
        ("VCC selected", 315, (.793, .797), 5),
        ("3V3 selected", 326, (.8035, .8055), 100),
        ("3V3 PWM", 326, (.7856, .8144), 100),
        ("3V3 PSM", 326, (.7816, .8224), 100),
        ("IO falling", 328, trip, 25), ("IO high", 330, trip, 25),
        ("VCC falling", 332, trip, 25),
        ("PG falling", 310, (1.076, 1.116), 300),
    ]:
        low, high = bounds(resistance(first), resistance(first+1), limits, bias, error,
                           resistance(325) if name == "clock OK" else None)
        dynamic = {"VCC selected": .009, "3V3 selected": .010}.get(name, 0)
        yield name, (low - dynamic, high + dynamic)


def startup(css_uf):
    """Upper bound V/ms for screened resistors and 60 µA, then clock-ready V."""
    slope = (1 + 5.4*1.001/.999)*.060/css_uf
    return slope, 3.6 + slope*(1.15+10)


def fault(cap_uf, voltage, discharge_ohm, target):
    """Energy in mJ and passive decay time in ms. Source disconnected."""
    return cap_uf * voltage**2 / 2000, cap_uf * discharge_ohm * log(voltage/target) / 1000


def input_reserve(pg, cap_uf=30, watts=42.5, end=10):
    """Microseconds before IN20 reaches end, assuming constant power after detach."""
    return cap_uf * (pg**2 - end**2) / (2 * watts)


def direct_caps(netlist):
    """Nominal µF directly between 3V3 and GND, including fitted bypasses."""
    tree = ElementTree.parse(netlist)
    values = {p.get('ref'): p.findtext('value').split()[0] for p in tree.findall('.//comp')}
    sides = [{p.get('ref') for p in tree.findall(f'.//net[@name="{name}"]/node')}
             for name in ('3V3', 'GND')]
    return {ref: float(values[ref][:-1]) * {'n': .001, 'u': 1}[values[ref][-1]]
            for ref in sorted(set.intersection(*sides)) if ref.startswith('C')}


def isolation(rail, threshold, delay_us, effective_uf, *, load_a=None):
    """Volts left above minimum at high-Z. Excludes fast shorts and reverse loads."""
    # A 5 mV comparator overdrive is referred back through the worst divider.
    load, floor, path, gain = {
        "3V3": (2.2, 3.25, .020, 1.325),
        "VCC": (7.25, 4.75, .080, 1.978),
    }[rail]
    if load_a is not None:
        load = load_a
    if min(load, threshold, delay_us, effective_uf) <= 0:
        raise ValueError("Invalid isolation corner")
    return threshold - .005 * gain - path - load * delay_us / effective_uf - floor


def screen(t, vcc, io, *, delay_us, vcc_uf, io_uf):
    """Require inclusive measured ranges with uncertainty over the operating envelope."""
    return (5.05 <= vcc[0] <= vcc[1] <= 5.12 and
            3.33 <= io[0] <= io[1] <= 3.38 and
            vcc[0] > max(4.9763, t["IO_EN"][1], t["VCC falling"][1]) and
            vcc[1] < t["clock OK"][0] and
            t["IO falling"][1] < io[0] and io[1] < t["IO high"][0] and
            t["IO high"][1] + .020 < 3.465 and
            0 < delay_us <= 1 and vcc_uf >= 750 and 110 <= io_uf <= 200 and
            isolation("3V3", t["IO falling"][0], delay_us, io_uf) > 0 and
            isolation("VCC", t["VCC falling"][0], delay_us, vcc_uf) > 0)


def heat(air=40, efficiency=.90, aux_a=.1186):
    """Simultaneous allocation. Return W lost and estimated junction °C."""
    buck = 3.465 * 2.2
    # Retain the original 200 mA input reservation even at lower LDO load.
    module = 5.25 * (5.3 + .2) + buck / efficiency
    for part, watts, theta in (
        ("U302", module * (1 / efficiency - 1), 17),
        ("U303", (5.25 - 3.135) * aux_a + 5.25 * .001, 187.1),
        ("U306", buck * (1 / efficiency - 1), 45),
    ):
        yield part, watts, air + watts * theta


def thermal_boundary():
    """Where the common efficiency or local air reaches the 115 °C design stop."""
    lo, hi = .8, 1.
    for _ in range(40):
        mid = (lo + hi)/2
        if max(j for _, _, j in heat(efficiency=mid)) >= 115:
            lo = mid
        else:
            hi = mid
    return hi, 115 - max(j for _, _, j in heat(air=0))


def inductor(mhz, uh):
    """Peak-to-peak ripple and peak current at 5.25 V to 3.25 V in CCM."""
    ripple = (5.25 - 3.25) * 3.25 / (5.25 * mhz * uh)
    return ripple, 2.2 + ripple / 2


def inlet(j9_min, efficiency, peak_extra, trip_min):
    """A at the breaker and spare A. Include both conversion stages at full allocation."""
    if not .2 < j9_min <= 21 or not 0 < efficiency <= 1 or peak_extra < 0:
        raise ValueError("Invalid input profile")
    output_w = 5.25 * (5.3 + .2) + 3.465 * 2.2 / efficiency
    # Round up to the original 42.5 W allocation even for more efficient grades.
    demand = max(42.5, output_w / efficiency + 1) / (j9_min - .2) + peak_extra
    return demand, trip_min - demand


def protected_source(*, j9_min, j9_max, pin_peak, peak_extra, efficiency, trip, backfeed):
    """Necessary prototype input conditions, not a claim of TVS or charger compliance."""
    return (19 <= j9_min <= j9_max <= 21 and j9_max <= pin_peak <= 26 and
            .90 <= efficiency <= 1 and 0 <= peak_extra <= .10 and
            2.42 <= trip[0] <= trip[1] <= 2.96 and not backfeed and
            inlet(j9_min, efficiency, peak_extra, trip[0])[1] > 0)


def main():
    xml = jlcpcb.REVIEW / "netlist.xml"
    t = dict(thresholds(xml))
    for name, (low, high) in t.items():
        print(f"{name:12} {low:.5f} to {high:.5f} V")
    vcc, io = t["VCC selected"], t["3V3 selected"]
    print("Protected source peak and spare A", inlet(19, .90, .10, 2.42))
    print("IN20 reserve us", input_reserve(t["PG falling"][0]))
    print("Screen", screen(t, vcc, io, delay_us=1, vcc_uf=750, io_uf=110))
    for rail, detector, cap in (("3V3", "IO falling", 110), ("VCC", "VCC falling", 750)):
        print(rail, "isolation spare mV", isolation(rail, t[detector][0], 1, cap) * 1000)
    direct = sum(direct_caps(xml).values())
    print("3V3 directly attached uF, required retention, nominal expansion uF",
          direct, 110/direct, 200-direct)
    run = next(row[2] for row in budget(xml, jlcpcb.routing(), 16) if row[0] == "3V3")/1000
    for load in (run, 2.2):
        v = isolation("3V3", t["IO falling"][0], 1, 110, load_a=load)
        print("3V3 A, spare mV, zero-margin delay us", load, v*1000, 1+110*v/load)
    print("Thermal boundary efficiency and air C", thermal_boundary())
    print("Thermal", list(heat()), "L300", inductor(2, .8))
    for cap in (10, 15, 26):
        slope, ready = startup(cap)
        print(f"C305 {cap} uF, {slope:.6f} V/ms, clock at {ready:.4f} V")
    for mhz in (16, 25):
        print(mhz, list(budget(xml, jlcpcb.routing(), mhz)))
    for cap in (4.8, 88.047):
        print(cap, "uF, mJ and ms to 0.8 V", fault(cap, 21, 1000, .8))


if __name__ == "__main__":
    main()
