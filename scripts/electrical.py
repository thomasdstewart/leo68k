"""14T corner calculations for D. See docs/electrical.md for sources and exclusions."""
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

    # Biases are swept in both directions. The 5 nA U302 term is typical.
    for name, first, limits, bias in [
        ("EF_EN", 306, (1.183, 1.223), 100), ("EF_OV", 308, (1.183, 1.223), 100),
        ("PGTH", 310, (1.183, 1.223), 300), ("VCC", 315, (.775, .815), 5),
        ("3V3", 326, (.788, .8128), 100), ("IO_EN", 320, (.396, .404), 25),
        ("no clock", 323, (.396, .404), 15), ("clock OK", 323, (.396, .404), 15),
        ("IO release", 328, (.396, .404), 25), ("IO falling", 328, (.387, .400), 25),
        ("IO high", 330, (.396, .404), 15),
    ]:
        yield name, bounds(resistance(first), resistance(first+1), limits, bias, error,
                           resistance(325) if name == "clock OK" else None)


def startup(css_uf):
    """Upper bound V/ms for screened resistors and 60 µA, then clock-ready V."""
    slope = (1 + 5.4*1.001/.999)*.060/css_uf
    return slope, 3.6 + slope*(1.15+10)


def fault(cap_uf, voltage, discharge_ohm, target):
    """Energy in mJ and passive decay time in ms. Source disconnected."""
    return cap_uf * voltage**2 / 2000, cap_uf * discharge_ohm * log(voltage/target) / 1000


def screen(vcc, io, falling, release, upper, *, trip_delay_us, effective_uf):
    """Proposed hot/cold lot limits in volts, including measurement errors.

    Reserve 20 mV between the detector and R35. Assume 2.2 A constant
    discharge. This is a necessary screen, not proof of short protection.
    """
    return (5.05 <= vcc[0] <= vcc[1] <= 5.13 and
            3.315 <= io[0] <= io[1] <= 3.365 and
            3.25 + .020 < falling <= release <= 3.30 and
            3.38 <= upper <= 3.45 and
            0 < trip_delay_us * 2.2 < effective_uf * (falling - .020 - 3.25))


def main():
    xml = jlcpcb.REVIEW / "netlist.xml"
    for name, (low, high) in thresholds(xml):
        print(f"{name:12} {low:.5f} to {high:.5f} V")
    for cap in (10, 15, 26):
        slope, ready = startup(cap)
        print(f"C305 {cap} uF, {slope:.6f} V/ms, clock at {ready:.4f} V")
    for mhz in (16, 25):
        print(mhz, list(budget(xml, jlcpcb.routing(), mhz)))
    for cap in (4.8, 88.047):
        print(cap, "uF, mJ and ms to 0.8 V", fault(cap, 21, 1000, .8))


if __name__ == "__main__":
    main()
