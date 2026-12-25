"""Audit the cross-built flash and execute it on a flat, post-reset M68030."""

import os
from pathlib import Path
import re
import struct
import subprocess
import unittest

from unicorn import Uc, UC_ARCH_M68K, UC_MODE_BIG_ENDIAN, UC_PROT_EXEC, UC_PROT_READ
from unicorn.m68k_const import (
    UC_CPU_M68K_M68030,
    UC_M68K_REG_A0,
    UC_M68K_REG_A7,
    UC_M68K_REG_PC,
    UC_M68K_REG_SR,
)

from scripts.local import IMAGE as RESET_TRACE

BASE = Path("build/review/rom/leo68k")
ROM = 0xF0000000
BANK = 16 * 1024 * 1024
TOP = BANK * 2
LATCH = 0xD0000000
PREFIX = os.environ.get("CROSS_COMPILE", "m68k-linux-gnu-")


class Machine:
    """Expose DRAM only after the overlay write. No southbridge is mapped."""

    def __init__(self, image, symbols):
        self.symbols = symbols
        self.writes = []
        self.cpu = cpu = Uc(UC_ARCH_M68K, UC_MODE_BIG_ENDIAN)
        cpu.ctl_set_cpu_model(UC_CPU_M68K_M68030)
        cpu.mem_map(ROM, len(image), UC_PROT_READ | UC_PROT_EXEC)
        cpu.mem_write(ROM, image)
        cpu.mmio_map(LATCH, 4096, self.read, None, self.write, None)
        sp, pc = struct.unpack_from(">II", image)
        cpu.reg_write(UC_M68K_REG_SR, 0x2700)
        cpu.reg_write(UC_M68K_REG_A7, sp)
        cpu.reg_write(UC_M68K_REG_PC, pc)

    def read(self, cpu, offset, size, data):
        raise AssertionError("Read of write-only latch")

    def write(self, cpu, offset, size, value, data):
        if offset or size != 1 or value not in (1, 3):
            raise AssertionError(f"Bad latch write {offset=} {size=} {value=}")
        if not self.writes:
            if value != 1:
                raise AssertionError("Expected overlay release first")
            cpu.mem_map(0, TOP)
        self.writes.append(value)
        if len(self.writes) > 31:
            cpu.emu_stop()  # A missed breakpoint must not blink forever.

    def run_to(self, label):
        cpu = self.cpu
        # The stop PC may lie inside a previously translated loop in Unicorn 2.1.
        cpu.ctl_remove_cache(ROM, self.symbols["ram_limit"])
        cpu.emu_start(cpu.reg_read(UC_M68K_REG_PC), self.symbols[label], timeout=10_000_000)
        pc = cpu.reg_read(UC_M68K_REG_PC)
        if pc != self.symbols[label] or cpu.reg_read(UC_M68K_REG_A7) != TOP:
            raise AssertionError(f"Expected {label} with untouched stack, got {pc=:08x}, {self.writes=}")

    def flip(self, address):
        self.cpu.mem_write(address, bytes([self.cpu.mem_read(address, 1)[0] ^ 1]))


class ROMTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.image = BASE.with_suffix(".bin").read_bytes()
        elf = BASE.with_suffix(".elf")
        listing = subprocess.check_output([PREFIX + "nm", str(elf)], text=True)
        cls.symbols = {name: int(addr, 16) for addr, _, name in map(str.split, listing.splitlines())}

    def test_vectors_sections_and_padding(self):
        self.assertEqual(len(self.image), 512 * 1024)
        self.assertEqual(self.image[:12], RESET_TRACE)
        self.assertEqual(struct.unpack_from(">II", self.image), (TOP, ROM + 8))
        self.assertEqual(self.symbols["reset"], ROM + 8)
        self.assertEqual(self.symbols["ram_test"], 0x1000)
        used = self.symbols["ram_limit"] - ROM
        self.assertEqual(self.image[used:], b"\xff" * (len(self.image) - used))
        # Cross-check physical bytes against the ELF sections at their load addresses.
        dump = subprocess.check_output([PREFIX + "objdump", "-h", str(BASE.with_suffix(".elf"))], text=True)
        sections = re.findall(r"^\s*\d+\s+(\.\w+)\s+([0-9a-f ]+)", dump, re.M)
        elf = BASE.with_suffix(".elf").read_bytes()
        end = 0
        for name, fields in sections:
            if name not in (".vectors", ".text", ".ramtest"):
                continue
            size, vma, lma, offset = [int(s, 16) for s in fields.split()[:4]]
            self.assertEqual(lma, ROM + end, name)
            self.assertEqual(vma, 0x1000 if name == ".ramtest" else lma)
            self.assertEqual(self.image[end : end + size], elf[offset : offset + size])
            end += size
        self.assertEqual(end, used)

    def test_disassembly(self):
        text = BASE.with_suffix(".lst").read_text()
        self.assertIn("file format elf32-m68k", text)
        self.assertNotRegex(text, r"%(?:sp|a7)\b|\b(?:bsr\w*|jsr|rts|rte|linkw|pea|trap|resetl|stop)\b")
        self.assertEqual(text.count("movec"), 1)
        self.assertIn("movec %d0,%cacr", text)
        # Two NOPs, CACR clear with caches off, latch address and supervisor byte write.
        self.assertEqual(
            self.image[8:32], bytes.fromhex("4e71 4e71 203c 0000 0808 4e7b 0002 2c7c d000 0000 1cbc 0001")
        )
        self.assertIn("jmp 1000", text)
        self.assertRegex(text, r"(?m)^00001000 <ram_test>:")
        self.assertRegex(text, r"(?m)60fe\s+bras [0-9a-f]+ <passed>")

    def test_uninterrupted_run(self):
        m = Machine(self.image, self.symbols)
        m.run_to("passed")
        self.assertEqual(m.writes, [1, 3])
        self.assertEqual(m.cpu.reg_read(UC_M68K_REG_PC), 0x1026)

    def test_full_image(self):
        m = Machine(self.image, self.symbols)
        for mask, next_stage in ((0x55AA55AA, "fill"), (0xAA55AA55, "copy")):
            m.run_to("verify")
            # Independent readback of every aligned word, bounded host memory.
            for start in range(0, TOP, 65536):
                block = m.cpu.mem_read(start, 65536)
                for i, (word,) in enumerate(struct.iter_unpack(">I", block)):
                    address = start + i * 4
                    if word != address ^ mask:
                        self.fail(f"Bad pattern at {address:08x}: {word:08x}")
            m.run_to(next_stage)
        self.assertEqual(m.writes, [1])
        m.run_to("ram_test")
        source, limit = (self.symbols[k] - ROM for k in ("ram_source", "ram_limit"))
        self.assertEqual(m.cpu.mem_read(0x1000, limit - source), self.image[source:limit])
        self.assertEqual(m.writes, [1])
        m.run_to("passed")
        self.assertEqual(m.cpu.mem_read(0x2000, 4), bytes.fromhex("68 c0 30 a5"))
        self.assertEqual(m.writes, [1, 3])

    def check_flashes(self, m, code):
        m.run_to("repeat")
        self.assertEqual(m.writes, [1] + [3, 1] * code)
        m.run_to("fail")  # The next group restarts without a reset.

    def test_lane_codes(self):
        for bank in range(2):
            for lane in range(4):
                with self.subTest(bank=bank, lane=lane):
                    m = Machine(self.image, self.symbols)
                    if bank:
                        m.run_to("lane_read_3")
                        m.run_to("lanes")
                    m.run_to(f"lane_read_{lane}")
                    self.assertEqual(m.cpu.reg_read(UC_M68K_REG_A0), bank * BANK)
                    m.flip(bank * BANK + lane)
                    self.check_flashes(m, 1 + bank * 4 + lane)

    def test_adjacent_lane_corruption(self):
        m = Machine(self.image, self.symbols)
        m.run_to("lane_read_1")
        m.flip(2)  # Requested byte still correct, adjacent byte changed.
        self.check_flashes(m, 2)

    def test_sweep_codes(self):
        for inverse in range(2):
            for bank in range(2):
                with self.subTest(inverse=inverse, bank=bank):
                    m = Machine(self.image, self.symbols)
                    m.run_to("verify")
                    if inverse:
                        m.run_to("fill")
                        m.run_to("verify")
                    address = (bank + 1) * BANK - 1
                    m.flip(address)
                    self.check_flashes(m, 9 + inverse * 2 + bank)
                    self.assertEqual(m.cpu.reg_read(UC_M68K_REG_A0), address - 3)

    def test_copy_and_execution_codes(self):
        for label, address, code in (("check_copy", 0x1000, 13), ("scratch_read", 0x2000, 14)):
            with self.subTest(label=label):
                m = Machine(self.image, self.symbols)
                m.run_to(label)
                m.flip(address)
                self.check_flashes(m, code)
