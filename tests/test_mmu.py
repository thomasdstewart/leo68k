"""Step 15C. Execute the linked program and inspect only guest-visible results."""
from hashlib import sha256
import os
from pathlib import Path
import struct
import subprocess
import unittest

from netbsd import elf, probe
from sim.m68030 import CPU, D0, PC, SP
from sim.pmmu import DATA, PROGRAM, Fault, PMMU, TC, Unsupported

OUT = Path("build/review/mmu")


class SupervisorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        kernel = OUT / "supervisor.elf"
        cls.image = kernel.read_bytes()
        prefix = os.environ.get("CROSS_COMPILE", "m68k-linux-gnu-")
        names = subprocess.check_output([prefix + "nm", kernel], text=True)
        cls.sym = {name: int(addr, 16) for addr, _, name in map(str.split, names.splitlines())}

    def load_guest(self):
        cpu = CPU()
        cpu.ram[0x13000:0x16000] = b"\xff" * 0x3000
        cpu.ram[0x806000:0x806002] = bytes.fromhex("4afc")  # illegal
        self.assertEqual(elf.problems(self.image), [])
        header = elf.HEADER.unpack_from(self.image)
        self.assertEqual(header[4], self.sym["start"])
        for i in range(header[10]):
            tag, pos, va, pa, size, mem, flags, align = elf.PROGRAM.unpack_from(self.image, 52 + i * 32)
            if tag == 1:
                cpu.ram[pa:pa + size] = self.image[pos:pos + size]
        return cpu

    def word(self, name, size=4):
        addr = self.sym[name] if isinstance(name, str) else name
        return int.from_bytes(self.cpu.ram[addr:addr+size], "big")

    def test_guest(self):
        self.cpu = cpu = self.load_guest()
        sym = self.sym
        cpu.run(sym["start"], sym["passed"])
        self.assertEqual(self.word("tc_out"), 0x82c0aa00)
        self.assertEqual(self.word("srp_out", 8), 0x8000000200013000)
        self.assertEqual(cpu.core.reg_read(D0 + 6), 43)  # second translated subroutine
        self.assertEqual(self.word("stale"), 0x12345678)
        self.assertEqual(self.word("fresh"), 0x87654321)
        self.assertEqual(self.word("read_result"), 0xabcdef01)
        self.assertEqual(self.word("write_result"), 0x89abcdef)
        self.assertEqual(self.word(0x23008), 0x89abcdef)
        self.assertEqual(cpu.core.reg_read(D0), 0)  # handler clobbered the store source
        self.assertEqual(self.word("restored", 2), 0x2718)
        self.assertEqual(cpu.core.reg_read(SP), sym["top"])
        self.assertFalse(cpu.pending)
        self.assertEqual((self.word("read_count"), self.word("write_count")), (1, 1))
        self.assertEqual(self.word("read_status", 2), 0x402)
        self.assertEqual(self.word("write_status", 2), 0x802)
        # Both descriptors used. Only the successful write set M.
        self.assertEqual(self.word(0x13008), 0x1500a)
        self.assertEqual(self.word(0x15010), 0x22009)
        self.assertEqual(self.word(0x15014), 0x23019)
        long, short = cpu.frames
        self.assertEqual((len(long), len(short)), (92, 32))
        self.assertEqual(struct.unpack_from(">HIH2xH4xI", long),
                         (0x2711, sym["read_fault"], 0xb008, 0x145, 0x804004))
        self.assertEqual(struct.unpack_from(">HIH2xH4xI4xI", short),
                         (0x2718, sym["write_done"], 0xa008, 0x105, 0x805008, 0x89abcdef))
        log = [f"supervisor.elf SHA256 {sha256(self.image).hexdigest()}",
               f"TC {cpu.mmu.tc:08x} SRP {cpu.mmu.srp:016x} VBR {cpu.vbr:08x}",
               f"stale {self.word('stale'):08x} fresh {self.word('fresh'):08x}",
               f"B {long.hex(' ', 2)}", f"A {short.hex(' ', 2)}",
               f"RTE read {self.word('read_result'):08x} write {self.word('write_result'):08x}",
               f"passed PC {cpu.core.reg_read(PC):08x} SP {cpu.core.reg_read(SP):08x}"]
        (OUT / "trace.txt").write_text("\n".join(log) + "\n")

    def test_vector_and_protection_before_repair(self):
        self.cpu = cpu = self.load_guest()
        sym = self.sym
        cpu.run(sym["start"], sym["handler"])
        self.assertEqual(cpu.vbr, 0x12000)
        self.assertEqual(self.word(cpu.vbr + 8), sym["handler"])
        self.assertEqual(self.word(8), 0)
        self.assertEqual(cpu.ram[0x19000-92:0x19000], cpu.frames[0])
        self.assertEqual(self.word(0x15010), 0)
        cpu.run(sym["handler"], sym["store"])
        self.assertEqual(cpu.ram[0x19000-32:0x19000], cpu.frames[1])
        self.assertEqual(self.word(0x23008), 0)
        self.assertEqual(self.word(0x15014), 0x2300d)  # WP, U, no M

    def test_translation_really_required(self):
        # Keep all 32 MiB present. With TC.E clear the CPU must fetch the
        # illegal instruction at the identity address instead of the alias.
        self.cpu = self.load_guest()
        self.cpu.ram[self.sym["tc"]] &= 0x7f
        with self.assertRaisesRegex(Unsupported, "CPU at 00806000"):
            self.cpu.run(self.sym["start"], self.sym["passed"])
        self.assertEqual(self.cpu.core.reg_read(PC), self.sym["code"])

    def test_missing_flush_refaults_without_leaking_stack(self):
        for label, fmt, size in (("flush_read", 0xb008, 92), ("flush_write", 0xa008, 32)):
            with self.subTest(label=label):
                self.cpu = cpu = self.load_guest()
                pos = self.sym[label]
                self.assertEqual(self.word(pos), 0xf0002400)
                cpu.ram[pos:pos+4] = bytes.fromhex("4e71 4e71")
                with self.assertRaises(TimeoutError):
                    cpu.run(self.sym["start"], self.sym["passed"], budget=180)
                self.assertGreater(len(cpu.frames), 3)
                for frame in cpu.frames[-3:]:
                    self.assertEqual(struct.unpack_from(">H", frame, 6)[0], fmt)
                self.assertEqual(cpu.core.reg_read(SP), 0x19000 - size)
                self.assertEqual(self.word(0x23008), 0)

    def test_unsupported_control_and_corrupt_frame(self):
        for code in ("f0002401", "f518", "4afc", "4e70"):
            with self.subTest(code=code):
                cpu = CPU(0x20000)
                cpu.ram[0x10000:0x10000+len(code)//2] = bytes.fromhex(code)
                with self.assertRaises(Unsupported):
                    cpu.run(0x10000, 0x10000 + len(code)//2)
        cpu = self.load_guest()
        cpu.run(self.sym["start"], self.sym["flush_read"])
        sp = cpu.core.reg_read(SP)
        cpu.ram[sp+6:sp+8] = bytes.fromhex("c008")
        with self.assertRaisesRegex(Unsupported, "RTE frame"):
            cpu.run(self.sym["flush_read"], self.sym["passed"])

    def test_kernel_control_registers(self):
        cpu = CPU(0x20000)
        code = bytes.fromhex(
            "7009 4e7b 0000 700e 4e7b 0001 "  # SFC=1, DFC=6
            "4e7a 1000 4e7a 2001 "            # read back into D1, D2
            "207c 00012000 f010 4c00 f028 4e00 0008")  # load and save CRP
        cpu.ram[0x10000:0x10000+len(code)] = code
        cpu.ram[0x12000:0x12008] = bytes.fromhex("80000002 00013000")
        cpu.run(0x10000, 0x10000+len(code))
        self.assertEqual((cpu.core.reg_read(D0+1), cpu.core.reg_read(D0+2)), (1, 6))
        self.assertEqual(cpu.mmu.crp, 0x8000000200013000)
        self.assertEqual(cpu.mmu.srp, 0)
        self.assertEqual(cpu.ram[0x12008:0x12010], cpu.ram[0x12000:0x12008])

    def test_selective_flush(self):
        cpu = self.load_guest()
        cpu.run(self.sym["start"], self.sym["translated"])
        for addr in (0x803000, 0x806000):
            for fc in (DATA, PROGRAM):
                cpu.mmu.translate(addr, fc)
        pos = self.sym["translated"]
        # Flush user entries only, then one supervisor page (both tags).
        code = bytes.fromhex("f000 3091 207c 00803034 f010 3895")
        cpu.ram[pos:pos+len(code)] = code
        cpu.run(pos, pos+4)
        for fc in (DATA, PROGRAM):
            self.assertIn((fc, 0x803000), cpu.mmu.atc)
        cpu.run(pos+4, pos+len(code))
        for fc in (DATA, PROGRAM):
            self.assertNotIn((fc, 0x803000), cpu.mmu.atc)
            self.assertIn((fc, 0x806000), cpu.mmu.atc)

    def test_execute_then_read_under_atc_pressure(self):
        cpu = CPU(0x30000)
        struct.pack_into(">I", cpu.ram, 0x1000, 0x2002)
        for i in range(32):
            struct.pack_into(">I", cpu.ram, 0x2000+4*i, 0x10001+i*4096)
        cpu.mmu.load("srp", 0x8000000200001000)
        cpu.mmu.load("tc", TC)
        # Move between more executable pages than fit. Read the longword
        # immediately following each jump from the same VA as the code.
        for i in range(1, 31):
            struct.pack_into(">HIHII", cpu.ram, 0x10000+i*4096,
                             0x2039, i*4096+12, 0x4ef9, (i+1)*4096, 0x12340000+i)
        cpu.run(4096, 31*4096)
        self.assertEqual(cpu.core.reg_read(D0), 0x1234001e)
        self.assertNotIn(4096, cpu.pages)
        self.assertLessEqual(len(cpu.mmu.atc), 22)

    def test_original_pmove_probe(self):
        probe.run(probe.PMOVE)


class WalkTests(unittest.TestCase):
    def setUp(self):
        self.ram = bytearray(0x20000)
        self.mmu = PMMU(self.ram)
        self.mmu.load("srp", 0x8000000200001000)
        self.mmu.load("tc", TC)
        self.put(0x1000, 0x2002)

    def put(self, pos, value):
        struct.pack_into(">I", self.ram, pos, value)

    def test_probe_is_non_mutating_and_tags_use_fc(self):
        self.put(0x2000, 0x8041)
        before = bytes(self.ram)
        self.mmu.test(0, DATA, 7)
        self.assertEqual(self.mmu.mmusr, 2)
        self.assertFalse(self.mmu.atc)
        self.assertEqual(self.ram, before)
        self.assertEqual(self.mmu.translate(0x456), 0x8456)
        self.assertTrue(self.mmu.atc[DATA, 0].inhibit)
        self.mmu.test(0, PROGRAM, 0)
        self.assertEqual(self.mmu.mmusr, 0x400)
        self.put(0x2000, 0x9001)
        self.assertEqual(self.mmu.translate(0x456, PROGRAM), 0x9456)
        self.assertEqual(self.mmu.translate(0x456, DATA), 0x8456)
        self.mmu.load("tc", TC)
        self.assertFalse(self.mmu.atc)
        self.assertEqual(self.mmu.translate(0x456), 0x9456)

    def test_parent_protection_and_invalid_entries(self):
        self.put(0x1000, 0x2006)
        self.put(0x2000, 0x8001)
        with self.assertRaises(Fault):
            self.mmu.translate(4, write=True)
        self.assertFalse(self.ram[0x2003] & 16)
        with self.assertRaises(Fault):
            self.mmu.translate(0x400000)
        self.mmu.test(0x400000, DATA, 7)
        self.assertEqual(self.mmu.mmusr, 0x401)
        self.mmu.test(0x400000, DATA, 0)
        self.assertEqual(self.mmu.mmusr, 0x8400)
        self.mmu.load("srp", 0x200001000)  # upper limit zero
        self.mmu.test(0x400000, DATA, 7)
        self.assertEqual(self.mmu.mmusr, 0x4400)

    def test_atc_bound_and_first_store(self):
        for i in range(23):
            self.put(0x2000 + i * 4, (i << 12) | 1)
            self.mmu.translate(i << 12)
        self.assertEqual(len(self.mmu.atc), 22)
        self.assertNotIn((DATA, 0), self.mmu.atc)
        self.mmu.translate(4096, write=True)
        self.assertEqual(self.ram[0x2007], 0x19)

    def test_unsupported_layout(self):
        with self.assertRaises(Unsupported):
            self.mmu.load("tc", 0x82d08b00)
        with self.assertRaises(Unsupported):
            self.mmu.load("srp", 0x8000020200001000)  # 68851 SG bit
        with self.assertRaises(Unsupported):
            self.mmu.load("tt0", 0x8000)
        self.put(0x1000, 0x2003)
        with self.assertRaises(Unsupported):
            self.mmu.translate(0)
