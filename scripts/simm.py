"""MT16D832M-6 normal transfers on the 68030's 32-bit port, without timing."""
from dataclasses import dataclass

from scripts.bus import REGIONS, bounds


def byte_enables(a, siz):
    """Active-high enables in D31..D0 order. Both arguments are two-bit pins."""
    if a not in range(4) or siz not in range(4):
        raise ValueError("A1:A0 and SIZ1:SIZ0 must be two-bit values")
    a1, a0 = bool(a & 2), bool(a & 1)
    s1, s0 = bool(siz & 2), bool(siz & 1)
    two = s1 or not s0        # at least two bytes remain
    three = s1 == s0          # 11 or 00
    four = not (s1 or s0)     # 00
    e3 = not a1 and not a0
    e2 = not a1 and (a0 or two)
    e1 = (a1 and not a0) or (not a1 and (three or (a0 and two)))
    e0 = (a1 and a0) or (a1 and two) or (a0 and three) or four
    return (e3 << 3) | (e2 << 2) | (e1 << 1) | e0


@dataclass(frozen=True)
class Beat:
    address: int
    siz: int
    bank: int
    row: int
    column: int
    enables: int  # operand bytes, bit 3 = D31:D24
    cas_n: int    # physical CAS3#..CAS0# during the column strobe

    @property
    def ras_n(self):
        """Physical RAS3#..RAS0# during the row strobe."""
        return 0b0101 if self.bank else 0b1010


def transfer(bus, address, size, *, write, ciout_asserted=False):
    """Yield the DRAM beats for one operand. Stop at a fault without wrapping.

    size counts remaining bytes (1..4). The caller can also start with the
    three-byte suffix of a split longword. No payload or memory is stored.
    """
    base, end = bounds(REGIONS["dram"])
    if not base <= address <= end or size not in range(1, 5):
        raise ValueError("Expected a DRAM start address and 1..4 bytes")
    while size:
        # Only the direction matters for DRAM. The following region is reserved.
        response = bus.cycle(address, size=size, write=0 if write else None)
        if response.target != "dram":
            raise ValueError(f"{address:#010x} selects {response.target}, not DRAM")
        offset = response.offset
        siz = size & 3
        enables = byte_enables(offset & 3, siz)
        full_read = not (write or ciout_asserted or response.inhibit)
        yield Beat(address, siz, offset >> 24, (offset >> 13) & 0x7FF,
                   (offset >> 2) & 0x7FF, enables, 0 if full_read else enables ^ 0xF)
        consumed = enables.bit_count()
        address += consumed
        size -= consumed
