"""One external MC68030 bus beat at a time. No gate or CPU timing model."""
from dataclasses import dataclass
import json
from pathlib import Path

MAP = json.loads((Path(__file__).resolve().parents[1] / "spec/map.json").read_text())
REGIONS = MAP["regions"]
FC = MAP["function_codes"]
LATCH = MAP["latch"]
IACK = MAP["iack"]
ALIAS = MAP["reset_alias"]
TIMEOUT = MAP["timeout_clocks"]


def bounds(region):
    return int(region["base"], 16), int(region["end"], 16)


def alias_bounds():
    first = int(ALIAS["base"], 16)
    start, end = bounds(REGIONS[ALIAS["target"]])
    return first, first + end - start


@dataclass(frozen=True)
class Response:
    target: str
    dsack: int = MAP["dsack"]["inactive"]  # Physical DSACK1:0 levels
    inhibit: bool = True                  # True drives CIIN low
    vector: int | None = None             # AVEC asserted if present
    offset: int | None = None
    clocks: int = 0                       # Extra wait clocks, not total cycle time


class Bus:
    def __init__(self, *, jp4=False):
        self.jp4 = jp4
        self.reset()

    def reset(self):
        self.latch = LATCH["reset"]

    def cycle(self, address, *, fc=FC["supervisor_data"], size=1, write=None, ready=0):
        """size is bytes remaining. write is the port value. ready=None means no ACK."""
        if not 0 <= address < 1 << MAP["address_bits"] or size not in (1, 2, 3, 4):
            raise ValueError("Invalid address or transfer size")
        if ready is not None and ready < 0:
            raise ValueError("Negative wait")
        fault = Response(MAP["unmapped"])
        if fc == FC["cpu"]:
            level = (address >> IACK["level_shift"]) & 7
            if (address & int(IACK["mask"], 16) == int(IACK["match"], 16)
                    and level and size == 1 and write is None):
                return Response("iack", vector=IACK["vector_base"] + level)
            return fault
        if fc not in FC.values():
            return fault

        for name, region in REGIONS.items():
            first, last = bounds(region)
            if first <= address <= last:
                break
        else:
            return fault

        alias_start, alias_end = alias_bounds()
        if (name == ALIAS["shadows"] and alias_start <= address <= alias_end
                and not (self.latch & LATCH["rom_off_mask"])):
            name, first = ALIAS["target"], alias_start
            region = REGIONS[name]

        offset = address - first
        mode = "r" if write is None else "w"
        service = (name == "rom" and address >= bounds(REGIONS["rom"])[0] and self.jp4
                   and self.latch & LATCH["flash_arm_mask"] and fc == FC["supervisor_data"] and size == 1)
        if region["access"] not in (mode, "rw") and not service:
            return fault
        if region.get("supervisor_byte") and (fc != FC["supervisor_data"] or size != 1):
            return fault
        if name == "io":
            low, high = MAP["io_blocks"]["reserved"]
            if low <= offset <= high:
                return fault
        # Timeout changes termination only. CIIN must stay stable under AS.
        inhibit = not region["cacheable"]
        if ready is None or ready >= TIMEOUT:
            return Response(MAP["unmapped"], inhibit=inhibit, clocks=TIMEOUT)

        if name == "local":
            if LATCH["rom_off_sticky"]:
                write |= self.latch & LATCH["rom_off_mask"]
            mask = LATCH["rom_off_mask"] | LATCH["led_mask"]
            if self.jp4 and self.latch & LATCH["rom_off_mask"]:
                mask |= LATCH["flash_arm_mask"]
            self.latch = write & mask
        return Response(name, dsack=MAP["dsack"][str(region["width"])],
                        inhibit=inhibit, offset=offset, clocks=ready)
