"""Step 6. Clock the local bus, grant logic and DRAM pin lists as one board."""
from math import ceil, floor

from scripts.bus import FC, TIMEOUT
from scripts.dram import FUNCTION, fields, number, read_packages
from scripts.refresh import Board

LOCAL = [(ref, FUNCTION[part], pins) for ref, part, pins in read_packages("local.csv")]
FLASH_BUFFER, = [pins for ref, _, pins in LOCAL if ref == "U182"]
# A synthetic image prefix. SSP, PC and a longword containing two NOPs.
IMAGE = bytes.fromhex("02 00 00 00 F0 00 00 08 4E 71 4E 71")


def flash_paths(n):
    p = FLASH_BUFFER
    if not n[p[1]] or n[p[19]]:
        return {}
    return {p[20-i]: p[i] for i in range(2, 10)}


def response(n):
    return number(n, "DSACK", 2, "#"), n["BERR#"], n["AVEC#"]


class LocalBus(Board):
    """SUP_OK models the supervisor output after its analog delay."""

    packages = Board.packages + LOCAL
    reset_net = "SUP_OK"

    def tick(self):
        self.update({"CLK": 0})
        return self.update({"CLK": 1})

    def boot(self):
        for edge in range(1, 4100):
            if self.tick()["CPU_RESET#"]:
                return edge
        raise RuntimeError("CPU held in reset")

    def start(self, address, *, fc=FC["supervisor_data"], size=1, write=None, ds=True):
        return self.update({**fields("A", address, 32), **fields("FC", fc, 3),
                            **fields("S", size % 4, 2), "AS#": 0, "DS#": int(not ds),
                            "RW": int(write is None), "D24": (write or 0) & 1,
                            "D25": ((write or 0) >> 1) & 1, "D26": ((write or 0) >> 2) & 1})

    def release(self):
        return self.update({"AS#": 1, "DS#": 1})

    def beat(self, address, **signals):
        """Script a CPU beat through the first settled decision, then release."""
        self.start(address, **signals)
        trace = []
        for _ in range(TIMEOUT + 3):
            n = self.tick()
            trace.append(n)
            if response(n) != (3, 1, 1):
                # Allow a second fall for recognition, then one for sampling.
                trace.extend([self.tick(), self.tick()])
                self.release()
                return trace
        raise RuntimeError("Missing bus termination")


def boot_trace(board, image=IMAGE):
    """Use the returned PC for the prefetch. Read through the flash buffer pins."""
    pc = 0
    for name in ("SSP", "PC", "Fetch"):
        base = pc if name == "Fetch" else (4 if name == "PC" else 0)
        value = 0
        for i in range(4):
            addr = base + i
            trace = board.beat(addr, fc=FC["supervisor_program"], size=4-i)
            n = trace[-1]
            if response(n) != (2, 1, 1) or n["FLASH#"] or n["CIIN#"]:
                raise RuntimeError(f"Bad flash response at {addr:08X}")
            offset = number(n, "A", 19)
            pins = fields("FD", image[offset], 8)
            paths = flash_paths(n)
            byte = sum(pins[paths[f"D{24+b}"]] << b for b in range(8))
            value = (value << 8) | byte
            accepted = next(i for i, state in enumerate(trace) if state["ACCEPT"])
            ack = next(i for i, state in enumerate(trace) if not state["DSACK0#"])
            yield name, addr, number(n, "S", 2), offset, byte, ack - accepted
        if name == "PC":
            pc = value


def supervisor_limits():
    """Rail thresholds in volts. Include total resistor error and sense bias."""
    top, bottom, error = 32_400, 10_000, 0.001
    bias = 100e-9 * top * (1 + error)
    low = 1.15 * 0.99 * (1 + top*(1-error) / (bottom*(1+error))) - bias
    high = 1.15 * 1.01 * 1.00825 * (1 + top*(1+error) / (bottom*(1-error))) + bias
    return low, high


def margins(period):
    """RC25 and TI timing allocations in ns, independent of settled simulation."""
    t = period
    # From the CLK edge raising OPEN through U178, U181, flash and U182.
    select = 11 + 7.3 + 5.5
    flash = max(select + 70 + 9.5, select + 5.8 + 35 + 9.5, select + 5.8 + 16) + 6
    return {
        "Cache inhibit setup": t - (20 + 5.5 + 4.5 + 5.5 + 2 + 2),
        "Flash data before ACK launch": 4*t - flash,
        "Flash data setup": 5*t + 19 - flash - 2,
        "Flash buffer release before write": 7 + 20 - (5.8 + 16.5 + 3),
        "Flash deselect before next AS": 30 - (5.5 + 7.5 + 7.4 + 5.5 + 3),
        "Byte ACK release": 40 - (5.5 + 7.5 + 7.4 + 5.5 + 6.6 + 4),
        "Timeout release from AS": 40 - (4.5 + 7.5 + 13 + 4.5 + 4),
        "RAM request register": t - (11 + 7.3 + 5.5 + 5 + 4),
        "Request to refresh arbiter": t - (11 + 27),
        "Counter stop": t - (11 + 6.5 + 5.5 + 11.5 + 4),
        "Counter cascade": t - (15 + 5.5 + 11.5 + 4),
        "Last chance IO decision": t - (11 + 5.5 + 4.5 + 4.5 + 5 + 4),
        "IO request cancellation": t - (11 + 5.5 + 5.8 + 5.5 + 5 + 4),
    }


if __name__ == "__main__":
    board = LocalBus()
    print(f"External RESET# released at edge {board.boot()} after SUP_OK")
    print("Read   Address   SIZ  Flash  D31:24  ACK edge from acceptance")
    for name, addr, siz, offset, byte, edge in boot_trace(board):
        print(f"{name:5}  {addr:08X}   {siz:02b}  {offset:05X}    {byte:02X}      {edge}")
    print("Latch  ROM_OFF LED  Low read DSACK")
    for value in (1, 2, 0):
        board.beat(0xD0000000, write=value)
        n = board.beat(0)[-1]
        print(f"  {value:02X}      {n['ROM_OFF']}    {n['LED']}        {response(n)[0]:02b}")
    board.update({"SUP_OK": 0})
    board.update({"SUP_OK": 1})
    board.boot()
    print(f"Low read after external reset: DSACK={response(board.beat(0)[-1])[0]:02b}")
    low, high = supervisor_limits()
    print(f"Supervisor thresholds: falling >= {floor(low*1e4)/1e4:.4f} V,"
          f" rising <= {ceil(high*1e4)/1e4:.4f} V")
    print("Calculated margins (ns)                 16 MHz   25 MHz")
    for key, slow in margins(62.5).items():
        print(f"{key:38} {slow:7.1f}  {margins(40)[key]:7.1f}")
