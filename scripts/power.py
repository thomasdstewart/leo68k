"""Revision E sizing assumptions. See docs/power.md for sources and release gates."""
from collections import Counter
from xml.etree import ElementTree

from sim.routed import loads

# mA per package at the larger static corner. TI page references in power.md.
STATIC = {
    "AS00DR": 17.4, "AS02DR": 20.1, "AS08DR": 24, "AS10DR": 13,
    "AS27D": 17.1, "AS32DR": 26.6, "F08DR": 12.9, "F112DR": 19,
    "F161ADR": 55, "F21DR": 7.3, "F260DR": 9.5, "F30DR": 4,
    "F521DWR": 32, "F74DR": 16, "F86DR": 28, "LS07DR": 45,
    "HCT221M96": .16, "ABT273PWR": 30, "ACT244PWR": .08,
}


def clock(mhz, ppm, duty_min, jitter_ns=.10, distortion_ns=.50):
    """Symmetric duty specification. Check both phases at the receivers."""
    short = 1000 / mhz / (1 + ppm * 1e-6) - jitter_ns
    long = 1000 / mhz / (1 - ppm * 1e-6) + jitter_ns
    return short, long, short * duty_min - distortion_ns, long * (1-duty_min) + distortion_ns


def budget(netlist, routing, mhz=25, slew=None):
    """mA, uF, MHz, V/ms. Include local regulator caps in 3V3 startup."""
    tree = ElementTree.parse(netlist)
    parts = {p.get("ref"): p.findtext("value") for p in tree.findall(".//comp")}
    caps = Counter()
    logic = Counter()
    inputs = 0
    for net in tree.findall(".//net"):
        name = net.get("name")
        for node in net:
            ref = node.get("ref")
            part = parts[ref]
            if ref.startswith("C") and name in ("VCC", "AUX", "3V3", "/IO/AVREG", "/IO/1V1"):
                value = part.split()[0]
                rail = "3V3" if name.startswith("/IO/") else name
                caps[rail] += float(value[:-1]) * {"u": 1, "n": .001}[value[-1]]
            if name == "VCC" and node.get("pintype") == "power_in" and part.startswith(("SN74", "CD74")):
                logic[part[4:]] += 1
            if (part.startswith(("SN74AHCT", "SN74ACT", "SN74ABT", "CD74HCT"))
                    and name not in ("GND", "VCC") and "unconnected" not in name
                    and node.get("pintype") in ("input", "bidirectional")):
                inputs += 1
    static = sum(n * (.04 if p.startswith("AHCT") else STATIC[p]) for p, n in logic.items())
    pf = sum(row[3] for row in loads(routing))
    led = sum(5.25 / .99 / float(parts[f"R{i}"].split("k")[0]) for i in (33, 34, *range(51, 56)))
    # Limit mA, effective capacitance allowance off board, running mA.
    for rail, limit, extra, run in (
        ("VCC", 5300, 20, 1631 + static + inputs * 1.5 + led + 50
         + pf * 5.25 * mhz / 1000 + 5 * sum(logic.values())),
        ("AUX", 200, 0, 100),
        ("3V3", 2200, 100, 600 + 6 * 25 + 600 + 250 + 10 + 50 + 40),
    ):
        ramp = {"VCC": .026, "3V3": .8, "AUX": 1}[rail] if slew is None else slew
        start = (1.5 * caps[rail] + extra) * ramp
        yield rail, round(caps[rail], 3), round(run, 3), round(start, 3), limit, round(limit-run-start, 3)


def supply_floor(source, tolerance, contact_a):
    """25 milliohms per leg, shared return and board/ripple allocation."""
    return source - tolerance - .025 * (contact_a + 1.75) - .030


def screen_lot(*, cin_min, cin_esr, cout_min, cout_max, cout_esr, cout_esl,
               hot_isat, hot_dcr, top_ppm, bottom_ppm):
    """Require guaranteed worst corners including bias, stress, ageing and uncertainty."""
    return (cin_min >= 4.7 and 0 <= cin_esr <= 50
            and 3.76 <= cout_min <= cout_max <= 5.64
            and 0 <= cout_esr <= 250 and 0 <= cout_esl <= 6
            and hot_isat >= 1.5 and 0 <= hot_dcr <= 250
            and max(abs(top_ppm), abs(bottom_ppm)) <= 1000)
