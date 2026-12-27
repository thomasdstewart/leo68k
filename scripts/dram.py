"""Zero-delay simulation of 74-series pin lists. Pin numbers are one-based."""
import csv
from pathlib import Path


# Keep the selected order codes in the wiring source. Pin-compatible families
# share Boolean functions, but only the listed parts have timing budgets.
FUNCTION = {f"SN74AHCT{part}PWR": part for part in
            ("00", "02", "04", "08", "14", "32", "157", "164", "244", "245", "273", "74")}
FUNCTION.update({"SN74ACT244PWR": "244", "SN74F112DR": "112", "SN74ABT273PWR": "273",
                 "SN74F161ADR": "161", "SN74F30DR": "30",
                 "SN74F74DR": "74", "SN74F08DR": "08", "SN74F521DWR": "521", "SN74LS07DR": "07",
                 "SN74AS27D": "27", "SN74F260DR": "260", "SN74F21DR": "21",
                 "SN74F86DR": "86"})
FUNCTION.update({f"SN74AS{part}DR": part for part in ("00", "02", "08", "10", "32")})


def read_packages(filename="dram.csv"):
    with (Path(__file__).resolve().parents[1] / "spec" / filename).open() as source:
        rows = csv.reader(source)
        next(rows)
        for ref, part, *pins in rows:
            while pins and not pins[-1]:
                pins.pop()
            yield ref, part, [None, *pins]


WIRING = list(read_packages())
PACKAGES = [(ref, FUNCTION[part], pins) for ref, part, pins in WIRING]
# D, Q pins in register order.
D273 = ((3, 2), (4, 5), (7, 6), (8, 9), (13, 12), (14, 15), (17, 16), (18, 19))
MUX = ((2, 3, 4), (5, 6, 7), (11, 10, 9), (14, 13, 12))
QUAD = ((1, 2, 3), (4, 5, 6), (9, 10, 8), (12, 13, 11))


def combinational(part, p, nets):
    """Yield driven scalar outputs. Payload buses are handled separately."""
    def value(i):
        return nets[p[i]]

    if part == "157":
        for a, b, y in MUX:
            yield p[y], 0 if value(15) else value(b if value(1) else a)
    elif part == "244":
        for a in (2, 4, 6, 8, 11, 13, 15, 17):
            if value(1 if a < 10 else 19):
                raise ValueError("Address and WE drivers must be enabled")
            yield p[20-a], value(a)
    elif part in ("04", "07", "14"):
        for a, y in ((1, 2), (3, 4), (5, 6), (9, 8), (11, 10), (13, 12)):
            # 07 high means the open collector is released to a pull-up.
            yield p[y], value(a) if part == "07" else 1 - value(a)
    elif part == "02":
        for a, b, y in ((2, 3, 1), (5, 6, 4), (8, 9, 10), (11, 12, 13)):
            yield p[y], 1 - (value(a) | value(b))
    elif part in ("00", "08", "32", "86"):
        for a, b, y in QUAD:
            x, z = value(a), value(b)
            yield p[y], {"00": 1 - (x & z), "08": x & z, "32": x | z, "86": x ^ z}[part]
    elif part in ("10", "27"):
        for a, b, c, y in ((1, 2, 13, 12), (3, 4, 5, 6), (9, 10, 11, 8)):
            x = (value(a), value(b), value(c))
            yield p[y], int(not (all(x) if part == "10" else any(x)))
    elif part == "21":
        for *inputs, y in ((1, 2, 4, 5, 6), (9, 10, 12, 13, 8)):
            yield p[y], int(all(map(value, inputs)))
    elif part == "260":
        for *inputs, y in ((1, 2, 3, 12, 13, 5), (4, 8, 9, 10, 11, 6)):
            yield p[y], int(not any(map(value, inputs)))
    elif part == "521":
        mismatch = any(value(i) != value(i+1) for i in (2, 4, 6, 8, 11, 13, 15, 17))
        yield p[19], int(value(1) or mismatch)
    elif part == "30":
        yield p[8], int(not all(value(i) for i in (1, 2, 3, 4, 5, 6, 11, 12)))
    elif part == "161":
        yield p[15], int(all(value(i) for i in (10, 11, 12, 13, 14)))
    elif part not in ("164", "245", "273", "74", "112"):
        raise ValueError(part)


def data_paths(nets):
    """Map each enabled 245 output to its source, including unused read lanes."""
    paths = {}
    for _, part, p in PACKAGES:
        if part == "245" and not nets[p[19]]:
            for i in range(2, 10):
                src, dst = p[i], p[20-i]
                if not nets[p[1]]:
                    src, dst = dst, src
                paths[dst] = src
    return paths


def fields(prefix, value, width):
    return {f"{prefix}{i}": value >> i & 1 for i in range(width)}


def number(nets, prefix, width, suffix=""):
    return sum(nets[f"{prefix}{i}{suffix}"] << i for i in range(width))


class Controller:
    """Settle between input events. Sample registers simultaneously per edge."""

    packages = PACKAGES
    reset_net = "RESET#"

    def __init__(self):
        # Reset the registers before issuing any cycle.
        self.nets = {"GND": 0, "VCC": 1, "CLK": 0, "RESET#": 0, "GO": 0,
                     "AS#": 1, "DS#": 1, "ACK8#": 1, "CIOUT#": 1, "RW": 1, "ISP_LOCK": 1,
                     **fields("A", 0, 25), **fields("S", 0, 2)}
        self.nets.update({"REF_R#": 1, "REF_C#": 1, self.reset_net: 0})
        for _, _, pins in self.packages:
            for net in pins[1:]:
                self.nets.setdefault(net, 0)
        self.update({})
        self.update({self.reset_net: 1})

    def update(self, inputs):
        n = self.nets
        old = n.copy()
        n.update(inputs)
        for _ in range(16):
            # Solve the combinational nets before sampling derived clocks.
            for _ in range(16):
                changed = False
                for _, part, p in self.packages:
                    for net, value in combinational(part, p, n):
                        if net != "NC" and n.get(net) != value:
                            n[net] = value
                            changed = True
                if not changed:
                    break
            else:
                raise ValueError("Combinational feedback did not settle")

            updates = {}
            for _, part, p in self.packages:
                if part == "273":
                    reset = not n[p[1]]
                    if reset or (n[p[11]] and not old.get(p[11])):
                        for d, q in D273:
                            if p[q] != "NC":
                                updates[p[q]] = 0 if reset else n[p[d]]
                elif part == "161":
                    if not n[p[1]] or (n[p[2]] and not old.get(p[2])):
                        value = 0
                        if n[p[1]]:
                            if not n[p[9]]:
                                raise ValueError("161 parallel load must be disabled")
                            value = sum(n[p[14-i]] << i for i in range(4))
                            value += n[p[7]] & n[p[10]]
                        for i in range(4):
                            updates[p[14-i]] = (value >> i) & 1
                elif part == "164":
                    if not n[p[9]] or (n[p[8]] and not old.get(p[8])):
                        bit = n[p[1]] & n[p[2]]
                        for i in (3, 4, 5, 6, 10, 11, 12, 13):
                            if p[i] != "NC":
                                updates[p[i]] = bit if n[p[9]] else 0
                                bit = n[p[i]]
                elif part == "112":
                    for clk, k, j, pre, clr, q in ((1, 2, 3, 4, 15, 5), (13, 12, 11, 10, 14, 9)):
                        if not n[p[pre]] or n[p[k]] or not n[p[j]]:
                            raise ValueError("F112 must be wired to set on each falling edge")
                        if not n[p[clr]] or (old[p[clk]] and not n[p[clk]]):
                            updates[p[q]] = n[p[clr]]
                elif part == "74":
                    for clr, d, clk, pre, qn in ((1, 2, 3, 4, 6), (13, 12, 11, 10, 8)):
                        if not n[p[pre]]:
                            raise ValueError("Preset must be inactive")
                        if not n[p[clr]]:
                            updates[p[qn]] = 1
                        elif n[p[clk]] and not old.get(p[clk]):
                            updates[p[qn]] = 1 - n[p[d]]
                        if p[qn] in updates:
                            q = 5 if qn == 6 else 9
                            if p[q] != "NC":
                                updates[p[q]] = 1 - updates[p[qn]]
            if all(n.get(k) == v for k, v in updates.items()):
                return n.copy()
            old = n.copy()
            n.update(updates)
        raise ValueError("Register feedback did not settle")

    def tick(self, go=False):
        self.update({"CLK": 0, "GO": int(go)})
        return self.update({"CLK": 1})


def cycle(address, siz, write, inhibited=False, late=False):
    """One already decoded and granted DRAM beat, plus the recovery interval."""
    controller = Controller()
    controller.update({**fields("A", address, 25), **fields("S", siz, 2),
                       "RW": int(not write), "CIOUT#": int(not inhibited),
                       "AS#": 0, "DS#": 0})
    for edge in range(23):
        if edge == 9 + int(late):
            # CPU released the strobes after sampling on the previous fall.
            controller.update({"AS#": 1, "DS#": 1})
        yield controller.tick(go=edge == 0)


def release_margins(*, original=False):
    """RC25 limits minus maximum pin delays and routing allowances, ns.

    Compare the original all-AHCT circuit at 50 pF with the selected parts.
    Each term is the transition actually seen on the pin in question.
    """
    # U104 CLR -> /Q rising, U109 AND rising, AND falling max/min,
    # U125 OR rising. See docs/dram.md for the TI tables.
    if original:
        clear, ack_up, ack_down, ack_min, oe = 13, 9, 9, 1, 9
    else:
        clear, ack_up, ack_down, ack_min, oe = 7.1, 6.6, 6.3, 1.7, 5.8
    stop, live, off, disable = 9, 8.5, 9, 16.5
    as_release = oe + disable + 2
    return {
        "ACK assertion skew": 7 - (ack_down - ack_min + 1),
        "ACK release": 40 - (stop + live + clear + ack_up + 3),
        "OFF before new AS": 30 - (live + clear + off + 2),
        "CPU bus release": 40 - as_release,
        "DS release": 40 - (off + oe + disable + 3),
        "Read to CPU write": 7 + 20 - as_release,
    }


# Worst-case clock to normal SIMM strobes (ns), including the U127/128
# merge gates and the combined routing and skew allowances.
RAS_DELAY = 11 + 9 + 9 + 9 + 5        # register, OR, NAND, AND
CAS_DELAY = 11 + 8.5 + 8.5 + 9 + 9 + 5  # register, inverter, NOR, NAND, AND


def margins(period):
    """Static allocations in ns, measured relative to local grant E0.

    For minimum separation assume zero delay on the trailing edge and
    maximum delay on the leading edge. These are budgets, not a timing sim.
    """
    t = period
    # Worst polarity at 50 pF except where the transition is known.
    q, inv, or_gate = 11, 8.5, 9
    ff_down, and_down, and_up, oe = 9.2, 6.3, 6.6, 5.8
    ras, cas = RAS_DELAY, CAS_DELAY
    ma = q + 12 + 25 + 5
    we = q + or_gate + and_up + inv + 30 + 6
    enable = q + ff_down + or_gate + oe + 16 + 5
    data = max(t + ras + 60, 3*t + ma + 30, 5*t + cas + 15) + 9.5 + 3
    ack = q + ff_down + and_down + 4
    return {
        "Mask setup": 2*t - (inv + 4*12 + 8 + 5),
        "Bank valid before row": t - (2*q + 4),
        "Baseline column setup": t - ma,
        "Row setup": 3*t - (9.8 + 25 + 5),
        "Row hold / tRAD": 2*t - ras - 15,
        "Column setup": 2*t - ma,
        "RAS to CAS": 4*t - ras - 20,
        "Column hold": 3*t + 19 - cas - 10,
        "Column hold from RAS": 7*t + 19 - ras - 45,
        "WE setup": 4*t - we,
        "Write data setup": 3*t - enable,
        "Write data hold": 3*t + 19 - cas - 10,
        "WE hold": 12*t - cas - 10,
        "WE hold from RAS": 16*t - ras - 45,
        "WE pulse": 16*t - we - 10,
        "WE to CAS release": 10*t - we - 15,
        "WE to RAS release": 12*t - we - 15,
        "Read data before ACK launch": 7*t - data,
        "Read setup at earliest sample": 8*t + 19 - data - 2,
        "ACK setup at second fall": t + 19 - ack - 2,
        **release_margins(),
        "CAS maximum": 10000 - (6*t + cas),
        "RAS maximum": 10000 - (12*t + ras),
        "CAS pulse": 6*t - cas - 15,
        "RAS pulse": 12*t - ras - 60,
        "CAS hold from RAS": 10*t - ras - 60,
        "RAS hold from CAS": 8*t - cas - 15,
        "RAS precharge": 10*t - ras - 40,
        "CAS precharge": 16*t - cas - 10,
        "CAS release to next RAS": 12*t - cas - 5,
        "Random cycle": 22*t - ras - 110,
        "SIMM high Z before next enable": 13*t - cas - 15,
        "Shift feedback": t - (q + 12 + 5 + 4),
    }


if __name__ == "__main__":
    for write in (False, True):
        print("Byte write" if write else "Cacheable byte read")
        print(" E  MA   RAS# CAS# WE# OE# ACK# BUSY")
        for edge, n in enumerate(cycle(0x246808, 1, write)):
            print(f"{edge:2}  {number(n, 'MA', 11):03x}  "
                  f"{number(n, 'RAS', 4, '#'):04b} {number(n, 'CAS', 4, '#'):04b}"
                  f"  {n['WE#']}   {n['OE0#']}   {number(n, 'DSACK', 2, '#'):02b}    {n['BUSY']}")
    print("Static margins (ns)                         16 MHz   25 MHz")
    fast = margins(40)
    for check, slow in margins(62.5).items():
        print(f"{check:42} {slow:7.1f}  {fast[check]:7.1f}")
