"""Provision a new regular file, never a live device or an existing image."""
import argparse
from hashlib import sha256
from pathlib import Path
import struct
import zlib

from netbsd.elf import problems
from rom.mkimage import pack
from scripts.southbridge import CONTRACT

MAP = CONTRACT["sd_layout"]
RECORDS = MAP["record_a"], MAP["record_b"]
SLOTS = MAP["slot_a"], MAP["slot_b"]
ROOT = MAP["root"]
BLOCKS = MAP["root_blocks"]


def checked(data):
    data = data.ljust(508, b"\0")
    return data + struct.pack(">I", zlib.crc32(data))


LABEL = checked(struct.pack(">8sII", b"LEO68K02", ROOT, BLOCKS))


def validate(image):
    if len(image) < 1024 or len(image) > MAP["slot_blocks"] * 512:
        raise ValueError("Invalid image length")
    size, = struct.unpack_from(">I", image, 8)
    elf = image[512:512+size]
    errors = problems(elf)
    if errors or pack(elf) != image:
        raise ValueError(f"Bad LEO68K01 image or ELF: {errors}")


def record(image, slot, generation):
    validate(image)
    if slot not in (0, 1) or not 1 <= generation <= 0xffffffff:
        raise ValueError("Invalid slot or generation")
    return checked(struct.pack(">4sIII32s", b"LSD2", slot, generation, len(image)//512,
                               sha256(image).digest()))


def provision(path, image, root):
    first = record(image, 0, 1)
    if len(root) != BLOCKS*512:
        raise ValueError("Wrong root size")
    with path.open("xb") as f:
        for lba, data in ((0, LABEL), (SLOTS[0], image), (ROOT, root), (RECORDS[0], first)):
            f.seek(lba*512)
            f.write(data)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("image", "root", "output"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    provision(args.output, args.image.read_bytes(), args.root.read_bytes())
