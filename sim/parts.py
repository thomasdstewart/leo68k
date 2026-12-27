"""Pin loads and switching envelopes for the populated northbridge, in ns and pF."""
from collections import defaultdict
from scripts.dram import read_packages

INTERFACE = list(read_packages("interface.csv"))
PARTS = {r: part for f in ("dram.csv", "refresh.csv", "local.csv")
         for r, part, _ in read_packages(f)}

# Min and max propagation. See docs/timing.md for sources and exceptions.
DELAY = {
    "AHCT00": (1, 9), "AHCT02": (1, 8.5), "AHCT04": (1, 8.5),
    "AHCT08": (1, 9), "AHCT14": (1, 9), "AHCT32": (1, 9),
    "AHCT157": (1, 12), "ACT244": (1.5, 10),
    "AS00": (1, 4.5), "AS02": (1, 4.5), "AS08": (1, 5.5),
    "AS10": (1, 4.5), "AS27": (1, 5.5), "AS32": (1, 5.8),
    "F21": (1, 5.5), "F260": (1, 6.5), "F30": (1, 5.5),
    "F521": (2.2, 11), "F86": (3, 8), "LS07": (0, 30),
}
# Clock to Q, clear to Q, setup, hold, recovery, min high, min low, min clear.
FF = {
    "AHCT273": ((1, 11), (1, 12.6), 5, 0, 2.5, 6.5, 6.5, 6),
    "ABT273": ((2.5, 7.3), (2.5, 7.4), 2.5, 1.2, 2, 3.3, 3.3, 3.3),
    "AHCT164": ((1, 14), (1, 13.5), 4.5, 0, 2.5, 5, 5, 5),
    "F161A": ((2.7, 11), (4.7, 13), 11.5, 0, 6, 4, 7, 5),
    "F74": ((3.6, 9.2), (2.4, 7.1), 0, 0, 2, 4, 5, 4),
    "AHCT74": ((1, 10), (1, 13), 5, 0, 3.5, 5, 5, 5),
    "F112": ((1.2, 7.5), (1.2, 7.5), 0, 0, 5, 5, 5, 5),
}
OUTPUT = {
    "00": (3, 6, 8, 11), "02": (1, 4, 10, 13), "04": (2, 4, 6, 8, 10, 12),
    "10": (12, 6, 8), "21": (6, 8, 3, 11), "30": (8, 9, 10, 13),
    "74": (5, 6, 8, 9), "112": (5, 6, 7, 9), "157": (4, 7, 9, 12),
    "161": (11, 12, 13, 14, 15), "164": (3, 4, 5, 6, 10, 11, 12, 13),
    "244": (3, 5, 7, 9, 12, 14, 16, 18), "245": (), "260": (5, 6),
    "273": (2, 5, 6, 9, 12, 15, 16, 19), "521": (19,),
}
OUTPUT["08"] = OUTPUT["32"] = OUTPUT["86"] = OUTPUT["00"]
OUTPUT["14"] = OUTPUT["07"] = OUTPUT["04"]
OUTPUT["27"] = OUTPUT["10"]


def family(ref):
    return PARTS[ref][4:].removesuffix("PWR").removesuffix("DWR").removesuffix("DR").removesuffix("D")


def loads(packages):
    """Count receiver pins once, including repeated inputs and module/CPU pads."""
    caps = defaultdict(list)
    for ref, part, p in packages:
        for i, net in enumerate(p[1:], 1):
            if net in ("GND", "VCC", "NC"):
                continue
            if part == "245" and i not in (1, 19):
                cap = 5  # either side can be receiving
            elif i in OUTPUT[part]:
                continue
            else:
                cap = 10 if family(ref).startswith(("AHCT", "ABT", "ACT")) else 5
            caps[net].append((f"{ref}.{i}", cap))
    for k in ("HALT#", "CPU_RESET#", "CIIN#", "DSACK0#", "DSACK1#", "AVEC#", "BERR#", "CLK"):
        caps[k].append(("CPU", 20))
    for i in range(32):
        caps[f"D{i}"].append(("CPU", 20))
        caps[f"DQ{i+1}"].append(("SIMM", 16))
    for i in range(19):
        caps[f"A{i}"].append(("flash", 6))
    for i in range(11):
        caps[f"MA{i}"].append(("SIMM", 95))
    for i in range(4):
        for k in ("RAS", "CAS"):
            caps[f"{k}{i}#"].append(("SIMM", 32))
    caps["WE#"].append(("SIMM", 127))
    for net, pin in (("FLASH#", "CE"), ("FLASH_OE#", "OE"), ("FLASH_WE#", "WE")):
        caps[net].append((pin, 6))
    for i in range(8):
        caps[f"FD{i}"].append(("flash", 12))
    # Step 8 loads on the existing bus. Only boundary inputs count here.
    receivers = {
        "U189": range(2, 10), "U191": (2, 4, 6, 8, 11, 13, 15, 17),
        "U192": (2, 8), "U193": (2, 3, 11), "U195": (1, 2, 3, 4),
        "U196": (1, 4), "U197": (9,), "U198": (4,),
    }
    for ref, part, p in INTERFACE:
        for i in receivers.get(ref, ()):
            cap = 6 if ref == "U189" else 10 if "AHCT" in part else 5
            caps[p[i]].append((f"{ref}.{i}", cap))
    return caps


def wire_budget(net):
    """Pre-layout allocation in pF for routing and probes."""
    return 4 if net in ("D24", "D25") else 5


def load_table(packages):
    """Allocate separate, matched clock outputs rather than a lumped CLK load."""
    caps = loads(packages)
    groups = (("CPU", "U188"), ("U101", "U102", "U129", "U130"),
              ("U134", "U135", "U136", "U144"), ("U171", "U172", "U173", "U177", "U179"))
    for pin, cap in caps.pop("CLK"):
        group, = (i for i, g in enumerate(groups) if pin.split(".")[0] in g)
        caps[f"CLK.{group}"].append((pin, cap))
    for net, pins in sorted(caps.items()):
        # Leave 4 pF for routes and probes on the two most loaded bits.
        total = sum(v for _, v in pins) + wire_budget(net)
        limit = 50
        if net.startswith("MA") and net[2:].isdigit():
            limit = 100
        if net == "WE#":
            limit = 132
        if (net.startswith("A") and net[1:].isdigit()) or net in ("AS#", "DS#", "RW"):
            limit = 130
        yield net, len(pins), total, limit, " ".join(pin for pin, _ in pins)


def loaded_delay(pf, current, base=10):
    # Sensitivity estimate, not a vendor guarantee beyond the 50 pF test load.
    return base + max(0, pf - 50) * (5.25 - 0.8) / current
