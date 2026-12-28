"""MC68030 supervisor translation for NetBSD's two-level 4 KiB layout.

See MC68030UM pp. 9-15–26, 9-41–44 and 9-52–64. All table accesses
are physical. Status low bits count descriptors visited by PTEST #7.
"""
from collections import OrderedDict
from dataclasses import dataclass

PAGE = 4096
MASK = 0xfffff000
DATA, PROGRAM = 5, 6
TC = 0x82c0aa00  # E, SRE, PS=12, IS=0, TIA=TIB=10
WP, USED, MODIFIED, CI = 4, 8, 16, 64
BUS, LIMIT, PROTECTED, INVALID, DIRTY = 0x8000, 0x4000, 0x800, 0x400, 0x200


class Unsupported(RuntimeError):
    """Stop instead of silently approximating an unimplemented operation."""


class Fault(Exception):
    """A failed data cycle or fetch requires vector 2."""


@dataclass(frozen=True)
class Translation:
    base: int
    status: int = 0
    inhibit: bool = False


class PMMU:
    def __init__(self, ram, invalidate=lambda fc, va: None):
        self.ram = ram
        self.invalidate = invalidate
        self.tc = self.srp = self.crp = self.mmusr = 0
        self.atc = OrderedDict()
        self.walks = 0

    def flush(self, fc=0, mask=0, addr=None):
        for tag, page in list(self.atc):
            if (tag ^ fc) & mask or (addr is not None and page != addr & MASK):
                continue
            del self.atc[tag, page]
            self.invalidate(tag, page)

    def load(self, name, value):
        if name == "tc":
            if value & 0x80000000 and value != TC:
                raise Unsupported(f"TC {value:08x}, expected {TC:08x}")
            self.tc = value
        elif name in ("srp", "crp"):
            if (value >> 32) & 0xffff != 2:
                raise Unsupported(f"{name.upper()} descriptor {value:016x}")
            setattr(self, name, value & ~15)  # low address bits ignored, MC68030UM p. 9-53
        elif name not in ("tt0", "tt1") or value:
            raise Unsupported(f"PMOVE to {name} with {value:x}")
        self.flush()

    def _walk(self, va, write=False, probe=False):
        if not self.srp:
            raise Unsupported("supervisor translation without SRP")
        self.walks += 1
        table = self.srp & 0xfffffff0
        limit = self.srp >> 48
        root = va >> 22
        lower = bool(limit & 0x8000)
        if (lower and root < (limit & 0x7fff)) or (not lower and root > limit):
            return Translation(0, LIMIT | INVALID)
        status = 0
        for level, index in enumerate((root, va >> 12 & 1023), 1):
            addr = table + 4 * index
            if addr + 4 > len(self.ram):
                return Translation(0, BUS | INVALID | level)
            desc = int.from_bytes(self.ram[addr:addr+4], "big")
            if desc & 3 == 0:
                return Translation(0, INVALID | level)
            if desc & 3 != (2 if level == 1 else 1):
                raise Unsupported(f"level {level} descriptor {desc:08x} at {addr:08x}")
            if desc & WP:
                status |= PROTECTED
            if not probe:
                bits = USED
                if level == 2 and write and not status & PROTECTED:
                    bits |= MODIFIED
                if desc & bits != bits:
                    desc |= bits
                    self.ram[addr:addr+4] = desc.to_bytes(4, "big")
            table = desc & 0xfffffff0
        if desc & MODIFIED:
            status |= DIRTY
        return Translation(desc & MASK, status | 2, bool(desc & CI))

    def test(self, va, fc, level):
        if fc not in (DATA, PROGRAM):
            raise Unsupported(f"PTEST function code {fc}")
        if level == 0:
            entry = self.atc.get((fc, va & MASK))
            if entry is None:
                self.mmusr = INVALID
            elif entry.status & INVALID:
                self.mmusr = BUS | INVALID
            else:
                self.mmusr = entry.status & (PROTECTED | DIRTY)
        elif level == 7:
            self.mmusr = self._walk(va, probe=True).status
        else:
            raise Unsupported(f"PTEST level {level}")

    def translate(self, va, fc=DATA, write=False):
        if fc not in (DATA, PROGRAM):
            raise Unsupported(f"function code {fc}")
        if not 0 <= va <= 0xffffffff:
            raise Unsupported(f"address outside the 32-bit bus: {va}")
        if not self.tc & 0x80000000:
            return va
        key = fc, va & MASK
        entry = self.atc.get(key)
        # A first write to an unmodified page repeats the physical walk.
        if entry is None or (write and not entry.status & (INVALID | PROTECTED | DIRTY)):
            entry = self._walk(va, write)
            self.atc[key] = entry
            if len(self.atc) > 22:
                old, _ = self.atc.popitem(last=False)
                self.invalidate(*old)
        self.atc.move_to_end(key)
        if entry.status & INVALID or (write and entry.status & PROTECTED):
            raise Fault(va, fc, write)
        return entry.base | (va & ~MASK)
