"""Step 5. Synchronous grant and refresh logic attached to the normal controller."""
from scripts.bus import TIMEOUT
from scripts.dram import (CAS_DELAY, RAS_DELAY, Controller, FUNCTION, PACKAGES,
                          number, read_packages)

WIRING = list(read_packages("refresh.csv"))
REFRESH = [(ref, FUNCTION[part], pins) for ref, part, pins in WIRING]


class Board(Controller):
    """Clock the two pin lists together. REQ is a qualified one-clock CPU event."""

    packages = PACKAGES + REFRESH
    reset_net = "PGOOD"

    def tick(self, request=False):
        self.update({"CLK": 0, "REQ": int(request)})
        return self.update({"CLK": 1})


FRAME = 128
ROWS = 2048
# Clock to final SIMM pin, including the route and skew allocation (ns).
CBR = 11 + 8.5 + 9 + 5
QUALIFY, WAIT, TERMINATE = 8, 33, 10


def bounds(period):
    """Upper bounds in ns. Only the two endpoints contribute output skew."""
    if not 40 <= period <= 80:
        raise ValueError("Clock outside the RC25 period range")
    return {
        "REF sample to RAS#": 2*period + CBR,
        "Between refreshes": FRAME*period + CBR,
        "Same row": ROWS*FRAME*period + CBR,
        "REQ to E0": WAIT*period,
        "Acceptance through termination": (QUALIFY + WAIT + TERMINATE)*period,
    }


def margins(period):
    """Worst elapsed times minus required minima in ns, including slot boundaries."""
    t = period
    return {
        "Power-up wait": 2944*t - 100_000,
        "Row deadline": 32_000_000 - bounds(t)["Same row"],
        "Counter enable": t - (15 + 11.5 + 4),
        "Phase decode": t - (11 + 8.5 + 5.5 + 5 + 4),
        "Pending feedback": t - (11 + 9 + 9 + 5 + 4),
        "Grant capture": t - (11 + 8.5 + 9 + 5 + 4),
        "GO to sequencer": t - (11 + 4 + 22),
        "DONE to SYNC8": t - (11 + 14 + 5 + 4),
        "CBR CAS setup": 2*t - CBR - 5,
        "CBR CAS hold": 2*t - CBR - 10,
        "CBR RAS pulse": 4*t - CBR - 60,
        "CBR CAS pulse": 4*t - CBR - 15,
        "CBR pulse maximum": 10000 - (4*t + CBR),
        "Normal to CBR tRP": 11*t - RAS_DELAY - 40,
        "Normal to CBR tRC": 23*t - RAS_DELAY - 110,
        "Normal to CBR tCP": 11*t - CAS_DELAY - 10,
        "Normal to CBR tRPC": 9*t - RAS_DELAY,
        "DQ released before CBR": 11*t - CAS_DELAY - 15,
        "CBR WE setup": 7*t - 71.1 - 10,
        "CBR WE hold": 9*t - CBR - 10,
        "CBR to normal tRP": 5*t - CBR - 40,
        "CBR to normal tRC": 9*t - CBR - 110,
        "CBR to normal tCP": 11*t - CBR - 10,
        "CBR to normal tCRP": 7*t - CBR - 5,
    }


if __name__ == "__main__":
    board = Board()
    print("Startup and first runtime CBR (edges after PGOOD)")
    print("Edge    p   WARM CAS# RAS# WE# DONE INIT8 CPU_OK")
    previous = None
    for edge in range(1, 4110):
        n = board.tick()
        pins = (n["WARM"], number(n, "CAS", 4, "#"), number(n, "RAS", 4, "#"),
                n["WE#"], n["DONE"], n["INIT8"], n["CPU_OK"])
        if pins != previous:
            warm, cas, ras, we, done, init, ready = pins
            print(f"{edge:4}  {number(n, 'P', 7):3}   {warm}    {cas:X}    {ras:X}"
                  f"   {we}    {done}    {init}     {ready}")
            previous = pins
    print(f"Timeout reserve: {TIMEOUT - QUALIFY - WAIT - TERMINATE} clocks")
    for calculate in (bounds, margins):
        print(f"{calculate.__name__:28} (ns)   16 MHz       25 MHz     12.5 MHz")
        for key in calculate(40):
            print(f"{key:30}", *(f"{calculate(t)[key]:12.1f}" for t in (62.5, 40, 80)))
