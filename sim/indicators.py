"""Step 14D. Evaluate the routed indicators with the production gate lists."""
import csv
from math import log

from scripts.local import LocalBus
from scripts.southbridge import Interface
from sim.parts import DELAY, FF, loads
from sim.routed import VIA_PF

# Revision B track and via counts, followed by Step 14A's maximum increments.
BASE = {"CPU_RESET#": (105.357, 11), "HALT#": (50.242, 5),
        "PERIPH_OK": (56.198, 5), "HALT_LED#": (0, 0)}
BRANCHES = {"CPU_RESET#": (0, 0), "PERIPH_OK": (25, 2),
            "HALT#": (32, 2), "HALT_LED#": (60, 4)}
RESERVE_PF = 2  # unmodelled pads, coupling and probe per net
LIMIT_PF = 50


class IndicatorBus(LocalBus):
    """Observe the CPU pin through the interface's existing U197 gate."""

    def __init__(self):
        super().__init__()
        self.interface = Interface()

    def lights(self, *, cpu_reset=False, ready=False):
        # A CPU RESET instruction can pull the open-collector net low even
        # while U145.2 is released. It cannot reset the local sequencer.
        sensed = dict(self.nets)
        if cpu_reset:
            sensed["CPU_RESET#"] = 0
        out = self.interface.settle(sensed, ready=ready)
        n = self.update({"PERIPH_OK": out["PERIPH_OK"]})
        return {"5V": True, "RESET": not n["RESET_LED_K"],
                "HALT": not n["HALT_LED_K"], "STATUS": not n["LED_K"]}


def capacitance(routes):
    """Actual track lengths with a reserve for pads, coupling and probe."""
    pins = loads(LocalBus.packages)
    traces = {net.split("/")[-1]: row for net, row in routes.items()}
    result = {}
    for net in BRANCHES:
        row = traces[net]
        total = sum(pf for _, pf in pins[net]) + float(row["trace_pF"]) + VIA_PF * int(row["vias"])
        result[net] = round(total + RESERVE_PF, 3)
    return result


def electrical():
    """Static corners and RC estimates. See docs/board-review.md for test conditions."""
    led_ma = (5.25 - 1.7) / .99
    sink_ma = led_ma + 5.25 / (4.7 * .99)
    pull_ma = 5.25 / (.680 * .99)
    # CPU in RESET input mode plus AHCT sense. Charge the full off-leakage
    # allowance against the CPU sink as a separate conservative case.
    reset_ma = pull_ma + .020 + .001
    r = 680 * 1.01
    high = 4.75 - r * .00030
    tau_ns = r * LIMIT_PF / 1000
    # Bound even the impossible combination of RESET, HALT and STATUS all on.
    power_mw = 5.25 * 45 + .4 * (reset_ma + 3 * sink_ma)
    return {
        "extra LED rail mA": led_ma + 2 * sink_ma,
        "U144 low mA": .020 + .001 + .5,  # CPU, AHCT feedback, AS32
        "U197 low mA": .010 + .001 + .2,  # LVC off, AHCT, LS07
        "U185 low mA": .2,
        "F12 leakage mA": .25 + .020 + .001,
        "LED sink mA": sink_ma,
        "off shunt V": .25 * 4.7 * 1.01,
        "U145 reset mA": reset_ma,
        "CPU reset mA": pull_ma + .30,
        "U145 mW": power_mw,
        "U145 junction C": 70 + power_mw * .0852,
        "F12 high V": high,
        "F12 to 2 V ns": -tau_ns * log(1 - 2 / high),
        "F12 ns/V at 2 V": tau_ns / (high - 2),
    }


def timing(period):
    """Startup margins in ns. LS07 release uses the 25 °C test plus the F12 RC."""
    cq, _, setup, hold, *_ = FF["AHCT273"]
    to_high = electrical()["F12 to 2 V ns"]
    # Allow 1 ns per net for flight, including branches. Both feedback
    # pins share one register package and the same clock input.
    return {
        "HALT feedback setup": period - cq[1] - 1 - setup,
        "HALT feedback hold": cq[0] - hold,
        "HALT lead": 4 * period - cq[1] - 1,
        "F12 release": 1.5 * period - (10 + to_high + 1),
        "HALT sense before RESET_ALLOW": 4 * period - cq[1] - 2 - DELAY["AS32"][1],
    }


def main():
    with open("build/review/layout/routing.csv") as f:
        caps = capacitance({row["net"]: row for row in csv.DictReader(f)})
    print("Revision C indicators | pF with reserves | spare pF")
    for net, pf in caps.items():
        print(f"{net:12} {pf:8.3f} {LIMIT_PF - pf:8.3f}")
    for name, value in electrical().items():
        print(f"{name}: {value:.3f}")
    for mhz in (16, 25):
        for name, margin in timing(1000 / mhz).items():
            print(f"{mhz} MHz {name}: {margin:.3f} ns spare")
            if margin <= 0:
                raise SystemExit(f"{name} misses the timing budget")
    if max(caps.values()) > LIMIT_PF:
        raise SystemExit("Indicator load exceeds budget")


if __name__ == "__main__":
    main()
