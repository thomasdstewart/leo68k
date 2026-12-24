"""Bus contract checks against the board proposal and MC68030 UM tables."""
import os
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from scripts.bus import Bus, MAP, REGIONS, Response, TIMEOUT, alias_bounds, bounds
from scripts.gen_map import generate


class BusTests(unittest.TestCase):
    def setUp(self):
        self.bus = Bus()

    def test_map_geometry(self):
        previous = -1
        for region in sorted(REGIONS.values(), key=bounds):
            first, last = bounds(region)
            self.assertGreater(first, previous)
            self.assertLessEqual(first, last)
            self.assertLess(last, 2**32)
            previous = last
        self.assertEqual(alias_bounds(), (0, 0x7FFFF))
        self.assertEqual(bounds(REGIONS["rom"]), (0xF0000000, 0xF007FFFF))
        self.assertEqual(bounds(REGIONS["dram"]), (0, 0x01FFFFFF))
        self.assertEqual(bounds(REGIONS["io"]), (0xE0000000, 0xE00000FF))
        self.assertEqual(bounds(REGIONS["local"]), (0xD0000000, 0xD0000000))
        self.assertEqual(bounds(REGIONS["ram_reserve"]), (0x02000000, 0x03FFFFFF))
        self.assertEqual(bounds(REGIONS["expansion"]), (0x10000000, 0x1FFFFFFF))
        self.assertEqual(bounds(REGIONS["io_unused"]), (0xE0000100, 0xEFFFFFFF))
        self.assertEqual(bounds(REGIONS["rom_unused"]), (0xF0080000, 0xFFFFFFFF))

    def test_unassigned_and_reserved(self):
        for address in (0x02000000, 0x03FFFFFF, 0x04000000, 0x0FFFFFFF,
                        0x10000000, 0x1FFFFFFF, 0x20000000, 0xCFFFFFFF,
                        0xD0000001, 0xDFFFFFFF, 0xE00000C0, 0xE00000FF,
                        0xE0000100, 0xEFFFFFFF, 0xF0080000, 0xFFFFFFFF):
            for data in (None, 0xFF):
                with self.subTest(address=hex(address), write=data):
                    self.assertEqual(self.bus.cycle(address, write=data), Response("berr"))
        for address in (-1, 1 << 32):
            with self.assertRaises(ValueError):
                self.bus.cycle(address)

    def test_vectors_and_both_flash_windows(self):
        # UM 4-5, 7-7 and 7-9. Two FC6 longwords split into byte beats.
        for address in range(8):
            self.assertEqual(self.bus.cycle(address, fc=6, size=4-address % 4),
                             Response("rom", dsack=2, offset=address))
        for base in (0, 0xF0000000):
            for offset in (0, 0x7FFFF):
                for fc in (1, 2, 5, 6):
                    self.assertEqual(self.bus.cycle(base + offset, fc=fc),
                                     Response("rom", dsack=2, offset=offset))
                self.assertEqual(self.bus.cycle(base + offset, write=0), Response("berr"))
        self.assertEqual(self.bus.cycle(0x80000),
                         Response("dram", dsack=0, inhibit=False, offset=0x80000))

    def test_latch_and_reset(self):
        local = 0xD0000000
        self.assertEqual(self.bus.latch, 0)
        self.assertEqual(self.bus.cycle(local), Response("berr"))
        self.assertEqual(self.bus.cycle(local, write=0xFE),
                         Response("local", dsack=2, offset=0))
        self.assertEqual(self.bus.latch, 2)
        self.assertEqual(self.bus.cycle(0).target, "rom")
        self.bus.cycle(local, write=0xFF)
        self.assertEqual(self.bus.latch, 3)
        self.bus.cycle(local, write=0)
        self.assertEqual(self.bus.latch, 1)
        for address in (0, 0x7FFFF, 0x80000, 0x01FFFFFF):
            for data in (None, 0x55):
                self.assertEqual(self.bus.cycle(address, write=data),
                                 Response("dram", dsack=0, inhibit=False, offset=address))
        self.assertEqual(self.bus.cycle(0xF0000000).target, "rom")
        self.bus.reset()
        self.assertEqual(self.bus.latch, 0)
        self.assertEqual(self.bus.cycle(0).target, "rom")
        self.assertEqual(self.bus.cycle(0x7FFFF).target, "rom")

    def test_io_blocks_and_access_control(self):
        expected = ["config", "console", "network", "timer", "interrupt",
                    "rtc", "sd", "gpio", "diagnostics", "reserved"]
        starts = [0, 16, 32, 48, 64, 80, 96, 128, 160, 192, 256]
        self.assertEqual(MAP["io_blocks"], {
            name: [starts[i], starts[i+1]-1] for i, name in enumerate(expected)
        })
        for offset in range(256):
            for data in (None, 0x55):
                result = self.bus.cycle(0xE0000000 + offset, write=data)
                if offset < 192:
                    self.assertEqual(result, Response("io", dsack=2, offset=offset))
                else:
                    self.assertEqual(result, Response("berr"))
        for address in (0xD0000000, 0xE0000000):
            for fc in range(8):
                for size in (1, 2, 3, 4):
                    if (fc, size) != (5, 1):
                        self.assertEqual(self.bus.cycle(address, write=3, fc=fc, size=size),
                                         Response("berr"))
        self.assertEqual(self.bus.latch, 0)

    def test_cpu_space_and_autovectors(self):
        # UM 7-70 to 7-71. Only A3:A1 vary. All other address bits are high.
        for level in range(1, 8):
            addr = 0xFFFFFFF1 | level << 1
            self.assertEqual(self.bus.cycle(addr, fc=7, ready=None),
                             Response("iack", vector=24 + level))
            for invalid in (dict(fc=5), dict(fc=7, write=0), dict(fc=7, size=2)):
                self.assertEqual(self.bus.cycle(addr, **invalid), Response("berr"))
            for bit in (0, *range(4, 32)):
                self.assertEqual(self.bus.cycle(addr ^ (1 << bit), fc=7), Response("berr"))
        for addr in (0, 0x20000, 0x80000, 0xE0000000, 0xFFFFFFF1):
            self.assertEqual(self.bus.cycle(addr, fc=7), Response("berr"))
        for fc in (0, 3, 4):
            self.assertEqual(self.bus.cycle(0, fc=fc), Response("berr"))

    def test_register_bits_and_fault_isolation(self):
        for value in range(256):
            self.bus.reset()
            self.bus.cycle(0xD0000000, write=value)
            self.assertEqual(self.bus.latch, value & 3)
            self.assertEqual(self.bus.cycle(0).target, "dram" if value & 1 else "rom")
            self.bus.cycle(0xD0000000, write=0, ready=None)
            self.assertEqual(self.bus.latch, value & 3)

    def test_timeout_wins_tie(self):
        self.assertEqual(TIMEOUT, 64)
        for address in (0, 0x80000, 0xF0000000, 0xE0000010, 0xD0000000):
            data = 3 if address == 0xD0000000 else None
            for ready in (64, 65, None):
                self.assertEqual(self.bus.cycle(address, write=data, ready=ready),
                                 Response("berr", inhibit=address != 0x80000, clocks=64))
        self.assertEqual(self.bus.latch, 0)
        self.assertEqual(self.bus.cycle(0xE0000010, ready=63),
                         Response("io", dsack=2, offset=16, clocks=63))
        self.assertEqual(self.bus.cycle(0, fc=6), Response("rom", dsack=2, offset=0))


class FirmwareIncludes(unittest.TestCase):
    def test_c_and_gas(self):
        with TemporaryDirectory() as tmp:
            directory = Path(tmp)
            generate(directory)
            header = (directory / "leo68k_map.h").read_text()
            asm = (directory / "leo68k_map.inc").read_text()
            names = [line.split()[1] for line in header.splitlines()
                     if line.startswith("#define LEO_")]
            self.assertEqual(len(names), len(set(names)))
            # The C compiler and assembler must accept every value and agree.
            c = '#include "leo68k_map.h"\n'
            c += 'const unsigned int values[] = {' + ','.join(names) + '};\n'
            assembly = '.include "leo68k_map.inc"\n'
            assembly += ''.join(f'.long {name}\n' for name in names)
            for name, value in {"LEO_ROM_BASE": 0xF0000000, "LEO_ROM_SIZE": 0x80000,
                                "LEO_LATCH_ROM_OFF_MASK": 1, "LEO_LATCH_LED_MASK": 2,
                                "LEO_IO_CONSOLE_OFFSET": 16, "LEO_TIMEOUT_CLOCKS": 64,
                                "LEO_IACK_MASK": 0xFFFFFFF1}.items():
                self.assertIn(name, names)
                c += f'_Static_assert({name} == {value}u, "{name}");\n'
            self.assertEqual(asm.count(".equ "), len(names))
            # CI requires the real target. A host-only checkout can still test
            # matching constant values before installing the cross-toolchain.
            default = "m68k-linux-gnu-" if shutil.which("m68k-linux-gnu-gcc") else ""
            prefix = os.environ.get("CROSS_COMPILE", default)
            flags = ["-m68030"] if prefix else []
            subprocess.run([prefix + "gcc", *flags, "-ffreestanding", "-std=c11",
                            "-Werror", "-c", "-x", "c", "-o", "c.o", "-"],
                           cwd=tmp, input=c, text=True, check=True)
            subprocess.run([prefix + "as", *flags, "-o", "asm.o", "-"],
                           cwd=tmp, input=assembly, text=True, check=True)
            for obj, section in (("c", ".rodata"), ("asm", ".text")):
                subprocess.run([prefix + "objcopy", "-O", "binary", "-j", section, obj+".o", obj+".bin"],
                               cwd=tmp, check=True)
            actual = (directory / "asm.bin").read_bytes()
            self.assertEqual(len(actual), 4 * len(names))
            if prefix:
                start = 4 * names.index("LEO_DRAM_END")
                self.assertEqual(actual[start:start + 4], bytes.fromhex("01ffffff"))
            self.assertEqual(actual, (directory / "c.bin").read_bytes())
