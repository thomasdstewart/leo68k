"""Pack a raw leo68k v1 SD boot image, independent of host endianness."""
import argparse
from pathlib import Path
import struct


def pack(elf):
    if not 52 <= len(elf) <= 32 * 1024 * 1024:
        raise ValueError("ELF size outside monitor limits")
    header = struct.pack(">8sI", b"LEO68K01", len(elf))
    return header.ljust(512, b"\0") + elf + bytes(-len(elf) % 512)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("elf", type=Path)
    parser.add_argument("image", type=Path)
    args = parser.parse_args()
    args.image.write_bytes(pack(args.elf.read_bytes()))
