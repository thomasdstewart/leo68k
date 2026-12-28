"""Step 8 byte interface, gate-level handshake and design budgets."""
import csv
import json
from pathlib import Path

from scripts.bus import MAP, TIMEOUT
from scripts.dram import combinational, read_packages

SPEC = Path(__file__).resolve().parents[1] / "spec"
CONTRACT = json.loads((SPEC / "southbridge.json").read_text())
PIO = CONTRACT["pio"]
IRQ = CONTRACT["irq"]
PINS = list(read_packages("interface.csv"))
CHIPS = {ref: pins for ref, _, pins in PINS}
GATE_TYPES = {"SN74AHCT08PWR": "08", "SN74AHCT32PWR": "32", "SN74AS10DR": "10",
              "SN74AHCT00PWR": "00", "SN74LVC14APWR": "14"}
GATES = [(GATE_TYPES[part], p) for ref, part, p in PINS if int(ref[1:]) >= 195]


def table(name):
    with (SPEC / name).open(newline="") as stream:
        return list(csv.DictReader(stream))


REGS = {int(row["offset"], 16): row for row in table("southbridge.csv")}
GPIO = table("rp2354b.csv")


def constants():
    for offset, row in REGS.items():
        yield "sb_" + row["name"], offset
        yield "sb_" + row["name"] + "_reset_value", int(row["reset"], 16)
        yield "sb_" + row["name"] + "_write_mask", int(row["write_mask"], 16)
    for name, value in CONTRACT["sd_layout"].items():
        yield "sd_" + name, value
    yield "sb_clock_mhz", PIO["clock_mhz"]
    yield "sb_irq_level", IRQ["level"]
    for bit, name in enumerate(IRQ["sources"]):
        yield "sb_irq_" + name, 1 << bit
    for name in ("fifo_bytes", "block_bytes"):
        yield "sb_" + name, CONTRACT[name]


class Registers:
    """Reset image, register permissions, storage and interrupt contract.

    Step 13 supplies device handlers, asynchronous completions and queues.
    A FIFO access here only exposes the reset image.
    """
    def __init__(self):
        self.data = {row["name"]: int(row["reset"], 16) for row in REGS.values()}

    @property
    def pending(self):
        def serial(port):
            status = self.data[port+"_status"]
            return self.data[port+"_control"] & (status | ((status >> 3) & 1))

        flags = {"console": serial("console"), "network": serial("network"),
                 "timer": self.data["timer_status"] & 3,
                 "rtc": self.data["rtc_status"] & 6, "sd": self.data["sd_status"] & 6,
                 "panel": self.data["panel_change"], "diag": self.data["diag_flags"]}
        return sum(1 << i for i, source in enumerate(IRQ["sources"]) if flags[source])

    @property
    def active(self):
        return self.pending & self.data["irq_mask"] & 0x7f

    def access(self, offset, write=None):
        if not 0 <= offset < MAP["io_blocks"]["reserved"][0]:
            raise ValueError("outside southbridge decode")
        if offset not in REGS:
            return 0
        row = REGS[offset]
        key, mode = row["name"], row["access"]
        if write is None:
            if key == "irq_active":
                return self.active
            if key == "irq_pending":
                return self.pending & 0x7f
            return self.data[key] if mode != "wo" else 0
        if not 0 <= write <= 255:
            raise ValueError("expected one byte")
        bits = write & int(row["write_mask"], 16)
        if mode == "rw":
            self.data[key] = bits
        elif mode == "w1c":
            self.data[key] &= ~bits
        elif key in ("console_clear", "network_clear") and bits:
            self.data[key.removesuffix("clear")+"status"] &= ~8
        return 0


class Interface:
    """Settle the discrete gate list between changes at CPU and RP pins."""
    def __init__(self):
        self.n = {"VCC": 1, "GND": 0, "RAW_ACK": 0, "RP_READY": 0, "RP_IRQ": 0,
                  "ARMED": 0, "PENDING": 0, "EMPTY": 1, "RD8": 0, "WR8": 1}
        for _, pins in GATES:
            for net in pins[1:]:
                self.n.setdefault(net, 0)
        self.reply = None
        self.clocks = {}

    def settle(self, local, *, ready, ack=False, data=0, irq=False):
        n = self.n
        for key in ("OPEN", "RW", "IO_REQ", "IO_DONE", "XFER", "CPU_RESET#"):
            n[key] = local[key]
        n.update(RAW_ACK=int(ack), RP_READY=int(ready), RP_IRQ=int(irq))
        # Resolve all combinational paths before clocking the two dual DFFs.
        for _ in range(8):
            for _ in range(12):
                changed = False
                for part, pins in GATES:
                    for net, value in combinational(part, pins, n):
                        if net != "NC" and n.get(net) != value:
                            n[net] = value
                            changed = True
                if not changed:
                    break
            else:
                raise ValueError("Unstable interface gates")
            clk = CHIPS["U190"][11]
            if n[clk] and not self.clocks.get("reply", 0):
                self.reply = data
            self.clocks["reply"] = n[clk]
            updates = {}
            for ref in ("U193", "U194"):
                p = CHIPS[ref]
                for clr, d, clk, pre, q, inv in ((1, 2, 3, 4, 5, 6), (13, 12, 11, 10, 9, 8)):
                    if p[q] == "NC":
                        continue
                    if not n[p[pre]]:
                        raise ValueError("Unexpected preset")
                    rising = n[p[clk]] and not self.clocks.get(p[q], 0)
                    self.clocks[p[q]] = n[p[clk]]
                    if rising or not n[p[clr]]:
                        bit = n[p[d]] & n[p[clr]]
                        updates[p[q]] = bit
                        if p[inv] != "NC":
                            updates[p[inv]] = 1 - bit
            if all(n[key] == value for key, value in updates.items()):
                break
            n.update(updates)
        else:
            raise ValueError("Unstable interface feedback")

        bus, latch = CHIPS["U189"], CHIPS["U190"]
        drive = not n[bus[19]]
        n["TO_RP"] = drive and n[bus[1]]
        n["TO_CPU"] = drive and not n[bus[1]]
        if n["TO_RP"] and not n[latch[1]]:
            raise ValueError("Conflicting write bus drivers")
        if n["TO_CPU"] and (n[latch[1]] or self.reply is None or not n["RW"]):
            raise ValueError("Unqualified CPU drive")
        return n.copy()


def level_margins():
    """High and low DC margins in volts, see electrical limits in the design record."""
    for path, high, low, vih, vil in (
        ("CPU or AS to LVC", 2.4, 0.5, 2, 0.8),
        ("LVC to TTL or RP", 2.2, 0.55, 2, 0.8),
        ("RP to LVC574", 2.62, 0.5, 2, 0.8),
        ("RP to LVC14", 2.62, 0.5, 2, 0.6),
        ("AHCT to LVC", 3.8, 0.44, 2, 0.8),
    ):
        yield path, round(high-vih, 3), round(vil-low, 3)


def margins(mhz):
    """Minimum ns spare at each interface deadline. See docs/southbridge.md."""
    t = 1000 / mhz
    sm = 1000 / PIO["clock_mhz"]
    # From edge 5 to U144's edge 61. ACK2 at 62 and IO_DONE at 63.
    external = 11 + 9 + 10 + 5.9 + 2*6.4 + 9 + 5 + 12
    drain = 28.6 + 9 + 9 + 9 + 13 + 5.9 + 4*sm + 12.8 + 9 + 9 + 15 + 5
    return {
        "Normal rearm": 30 + (t-18) + 19 + 3*t - drain,
        "ACK setup": (TIMEOUT-3-5)*t - external - (PIO["service_cycles"]+20)*sm,
        "Write sample": 7*sm - (9 + 9 + 4.5 + 8.5 + 6),
        "Reply setup": 4*sm - 2 - 6,
        "Read setup": t - (9 + 4.5 + 8.5 + 4 + 2),
        "Bus turnaround": 27 - (5.5 + 4.5 + 7.5 + 4),
        "Direction before request": 3*t - (11 + 10 + 4),
    }


if __name__ == "__main__":
    print(f"{len(REGS)} registers, {len(GPIO)} GPIOs, {len(PINS)} interface packages")
    for path, high, low in level_margins():
        print(f"  {path:26} high {high:.2f} V, low {low:.2f} V spare")
    for mhz in (16, 25):
        print(f"{mhz} MHz, margins in ns")
        for key, value in margins(mhz).items():
            print(f"  {key:26} {value:7.1f}")
