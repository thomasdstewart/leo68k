"""Generate matching C and GNU assembler definitions from the board and southbridge specifications."""
from pathlib import Path

from scripts.southbridge import constants as southbridge_constants
from scripts.bus import FC, IACK, LATCH, MAP, REGIONS, TIMEOUT, alias_bounds, bounds


def constants():
    for name, region in REGIONS.items():
        first, last = bounds(region)
        yield name + "_base", first
        yield name + "_end", last
        yield name + "_size", last - first + 1
        if region["access"] != "none":
            yield name + "_width", region["width"]
            yield name + "_cacheable", int(region["cacheable"])

    first, last = alias_bounds()
    yield "reset_alias_base", first
    yield "reset_alias_end", last
    yield "reset_alias_size", last - first + 1
    for name, (start, end) in MAP["io_blocks"].items():
        yield f"io_{name}_offset", start
        yield f"io_{name}_size", end - start + 1
    for prefix, fields in (("latch", LATCH), ("fc", FC), ("iack", IACK),
                           ("dsack", MAP["dsack"])):
        for name, value in fields.items():
            yield f"{prefix}_{name}", int(value, 16) if isinstance(value, str) else value
    yield "timeout_clocks", TIMEOUT
    yield from southbridge_constants()


def generate(directory):
    directory.mkdir(parents=True, exist_ok=True)
    header = ["/* Generated from the board and southbridge specifications */", "#ifndef LEO68K_MAP_H",
              "#define LEO68K_MAP_H"]
    assembly = ["/* Generated from the board and southbridge specifications */"]
    for field, value in constants():
        name = "LEO_" + field.upper()
        header.append(f"#define {name} 0x{value:08X}u")
        assembly.append(f".equ {name}, 0x{value:08X}")
    header.append("#endif")
    (directory / "leo68k_map.h").write_text("\n".join(header) + "\n")
    (directory / "leo68k_map.inc").write_text("\n".join(assembly) + "\n")


if __name__ == "__main__":
    generate(Path("build/include"))
