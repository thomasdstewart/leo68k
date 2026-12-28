"""Diagnose Step 14 monitor rejection before packing an ELF into an SD image."""
import argparse
from pathlib import Path
import struct

from scripts.bus import REGIONS, bounds

BASE, LAST = bounds(REGIONS["dram"])
RESERVE = 0x10000  # Each end of DRAM, as in rom/monitor.c
HEADER = struct.Struct(">16sHHIIIIIHHHHHH")
PROGRAM = struct.Struct(">8I")


def problems(image):
    """Report all independent failures in the program table, ignoring section headers."""
    if not HEADER.size <= len(image) <= LAST + 1 - BASE:
        return ["ELF size outside monitor limits"]
    ident, kind, machine, version, entry, offset, _, _, size, stride, count, *_ = HEADER.unpack_from(image)
    if ident[:7] != b"\x7fELF\x01\x02\x01" or (kind, machine, version) != (2, 4, 1):
        return ["expected a big-endian ELF32 m68k executable"]
    if (offset, size, stride) != (HEADER.size, HEADER.size, PROGRAM.size):
        return ["unexpected ELF or program header layout"]
    if not count or offset + count * stride > min(512, len(image)):
        return ["program table must fit in the first sector of the ELF"]

    errors = []
    executable = False
    loaded = []
    for i in range(count):
        tag, pos, va, pa, filesz, memsz, flags, align = PROGRAM.unpack_from(image, offset + i * stride)
        name = f"PH[{i}]"
        if tag in (0, 4, 6, 0x6474e551):  # NULL, NOTE, PHDR, GNU_STACK
            continue
        if tag != 1:
            errors.append(f"{name} unsupported type {tag:#x}")
            continue
        if va != pa:
            errors.append(f"{name} different virtual and physical addresses")
        if not memsz or va < BASE + RESERVE or va + memsz > LAST + 1 - RESERVE:
            errors.append(f"{name} outside the monitor load window")
        if pos + filesz > len(image) or filesz > memsz:
            errors.append(f"{name} invalid file extent")
        if flags & ~7:
            errors.append(f"{name} unknown flag bits")
        if align > 1 and (align & (align - 1) or pos % align != va % align):
            errors.append(f"{name} invalid alignment")
        for other, start, end in loaded:
            if va < end and start < va + memsz:
                errors.append(f"{name} overlaps {other}")
        loaded.append((name, va, va + memsz))
        if flags & 1 and va <= entry and entry + 2 <= va + filesz:
            executable = True
    if entry & 1 or not executable:
        errors.append("entry must be even and name a file-backed executable word")
    return errors


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("elf", type=Path)
    errors = problems(parser.parse_args().elf.read_bytes())
    if errors:
        raise SystemExit("\n".join(errors))
    print("ELF fits the Step 14 loader")
