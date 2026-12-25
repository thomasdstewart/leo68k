"""Drive the linked monitor through the Step 13 byte registers."""
import ctypes
from pathlib import Path
import struct
import subprocess
import unittest

from unicorn import UC_HOOK_MEM_READ
from unicorn.m68k_const import UC_M68K_REG_A7, UC_M68K_REG_PC
from test_rom import Machine, PREFIX, TOP

OUT = Path("build/review/monitor")
IO = 0xe0000000


def symbols(elf):
    output = subprocess.check_output([PREFIX + "nm", OUT / elf], text=True)
    return {name: int(addr, 16) for addr, _, name in map(str.split, output.splitlines())}


class MonitorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rom = (OUT / "monitor.bin").read_bytes()
        cls.disk = (OUT / "sd.img").read_bytes()
        cls.names = symbols("monitor.elf")
        cls.payload = symbols("payload.elf")
        library = Path("build/monitor_io.so")
        subprocess.run(["cc", "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror",
                        "-fPIC", "-shared", "-Ibuild/include", "-Ifirmware/rp2354b",
                        "tests/monitor_io.c", "firmware/rp2354b/io.c", "-o", library], check=True)
        cls.io = ctypes.CDLL(str(library))
        cls.io.requested_sector.restype = ctypes.c_uint
        cls.io.complete_sector.argtypes = [ctypes.c_char_p]
        for name in ("init_bridge", "connect_console", "complete_sector"):
            getattr(cls.io, name).restype = None

    def setUp(self):
        self.io.init_bridge()
        self.card = self.disk
        self.stuck = False
        self.bad_id = False
        self.reads = []
        self.output = bytearray()
        self.input = bytearray()
        self.delay_link = 16
        self.awaiting = False
        self.machine = Machine(self.rom, self.names)
        self.cpu = self.machine.cpu
        # Run the full cold diagnostic with no southbridge mapped.
        self.machine.run_to("monitor_start")
        self.assertEqual(self.machine.writes, [1, 3])
        self.cpu.mmio_map(IO, 4096, self.read, None, self.write, None)

    def read(self, cpu, offset, size, _):
        self.assertEqual(size, 1)
        if self.bad_id and offset == 0:
            return 0
        if offset == 0x11:
            # Stop on an idle status read. Stopping inside a FIFO write can
            # replay the write when Unicorn resumes at the same instruction.
            if len(self.output) > self.before and self.output.endswith(b"\r\n> ") and not self.input:
                cpu.emu_stop()
                return 0
            if self.delay_link:
                self.assertFalse(self.output)
                self.delay_link -= 1
                if not self.delay_link:
                    self.io.connect_console()
            if self.input and not (self.io.access_register(1 << 24 | offset) & 1):
                self.assertTrue(self.io.input_byte(self.input.pop(0)))
        if offset == 0x61 and self.awaiting and self.stuck:
            return 1
        status = self.io.access_register(1 << 24 | offset)
        if offset == 0x61 and self.awaiting:
            self.assertTrue(status & 1)
            sector = self.io.requested_sector()
            self.reads.append(sector)
            data = self.card[512*sector:512*(sector+1)]
            self.io.complete_sector(bytes(data) if len(data) == 512 else None)
            self.awaiting = False
        return status

    def write(self, cpu, offset, size, value, _):
        self.assertEqual(size, 1)
        self.io.access_register(value << 8 | offset)
        if offset == 0x10:
            self.output.append(self.io.output_byte())
        if offset == 0x60:
            self.assertEqual(value, 1)
            self.awaiting = True

    def run_console(self, text, target=None):
        self.input.extend(text.encode("ascii"))
        self.before = len(self.output)
        cpu = self.cpu
        cpu.emu_start(cpu.reg_read(UC_M68K_REG_PC), target or 0, timeout=8_000_000)
        pc = cpu.reg_read(UC_M68K_REG_PC)
        result = self.output[self.before:].decode("ascii")
        if target:
            self.assertEqual(pc, target, result)
        else:
            self.assertTrue(result.endswith("\r\n> "), (hex(pc), result))
        self.assertFalse(self.input)
        return result

    def test_payload(self):
        self.assertEqual(len(self.rom), 524288)
        self.assertEqual(self.run_console(""), "leo68k\r\n> ")
        self.assertEqual(self.cpu.mem_read(0, 8), self.rom[:8])
        self.assertEqual(self.cpu.mem_read(8, 1016), struct.pack(">I", self.names["offline"]) * 254)
        self.assertIn("memtest", self.run_console("help\r"))
        self.assertIn("OK", self.run_console("write 10000 AF\r"))
        self.assertIn("00010000 AF", self.run_console("dump 10000 1\r"))
        self.assertIn("OK", self.run_console("memtest 10000 11\r"))
        self.assertEqual(self.cpu.mem_read(0x10000, 17), bytes(i ^ 0xaa for i in range(17)))
        zero = self.payload["zero_area"]
        self.cpu.mem_write(zero, b"\xee" * 1024)
        self.assertIn("entry 00010000", self.run_console("load\r"))
        self.assertEqual(self.reads, [0, 1, 1, 2, 3])
        self.assertEqual(self.cpu.mem_read(zero, 1024), bytes(1024))
        self.assertEqual(self.cpu.mem_read(0x12000, 516), self.disk[1024:1540])
        self.assertIn("payload OK", self.run_console("go\r", self.payload["finished"]))
        self.assertEqual(self.cpu.reg_read(UC_M68K_REG_A7), TOP)
        self.assertEqual(self.machine.writes, [1, 3])
        (OUT / "console.log").write_bytes(self.output)

    def test_bad_id_keeps_led(self):
        self.bad_id = True
        self.assertEqual(self.run_console("", self.names["offline"]), "")
        self.assertEqual(self.machine.writes, [1, 3])

    def test_commands_and_protection(self):
        self.run_console("")
        vectors = self.cpu.mem_read(0, 1024)
        guard = TOP - 65536
        self.cpu.mem_write(guard, b"guard")
        for command in ("write 8 0", "write ffff 01", "write 1ff0000 2", "write 1ffffff 1",
                        "write 10000 100", "dump 10000 101", "dump e0000000 1",
                        "memtest 1feffff 2", "memtest 10000 0", "memtest 10000 ffffffff",
                        "dump 10000 ffffffff", "write ffffffff ff", "dump 0 4"):
            with self.subTest(command=command):
                self.assertIn("range", self.run_console(command + "\r"))
        for command in ("help ?", "go 10000", "write 10000", "memtest -1 8",
                        "write 10000 ff ff", "write 10000 100000000", "write 10000 gg"):
            self.assertIn("syntax", self.run_console(command + "\r"))
        self.assertIn("bad line", self.run_console("write 10000 01" + " " * 80 + "\r"))
        self.assertIn("bad line", self.run_console("go\x00\r"))
        self.assertIn("OK", self.run_console("write 1feffff 1\b2\r\n"))
        self.assertEqual(self.cpu.mem_read(guard-1, 6), b"\x02guard")
        self.assertEqual(self.cpu.mem_read(0, 1024), vectors)
        self.assertIn("load first", self.run_console("go\n"))

    def test_invalid_images_do_not_modify_ram(self):
        self.run_console("")
        self.assertIn("entry", self.run_console("load\r"))
        self.cpu.mem_write(0x10000, b"untouched")
        # File-relative field offsets, including both program headers.
        for offset, value in [
            (0, 0), (4, 0x01010100), (16, 0x00020003), (16, 0x00030004),
            (20, 2), (24, 0x10001), (24, 0x12000), (24, 0x10070), (24, 0xfffffff0),
            (28, 0xfffffff0), (40, 0x00340040), (44, 0x000f0028),
            (52, 2), (56, 0xfffffff0), (64, 0x20000), (72, 1), (76, 4),
            (80, 3), (80, 0x200), (84, 3), (88, len(self.disk)), (100, 0xffffffff),
            (104, 0xffffffff), (104, 0), (108, 0x80)
        ]:
            with self.subTest(offset=offset, value=value):
                self.card = bytearray(self.disk)
                struct.pack_into(">I", self.card, 512 + offset, value)
                self.assertIn("invalid image", self.run_console("load\r"))
                self.assertEqual(self.cpu.mem_read(0x10000, 9), b"untouched")
        for address in (0, 8, 0xff00, 0x10000, 0x1fefe00, 0x1ff0000, 0x1fffffc, 0xffffff00):
            with self.subTest(address=address):
                self.card = bytearray(self.disk)
                struct.pack_into(">II", self.card, 512+84+8, address, address)
                self.assertIn("invalid image", self.run_console("load\r"))
                self.assertEqual(self.cpu.mem_read(0x10000, 9), b"untouched")
        for pos, value in [(0, 0), (8, 51), (8, 115), (8, 1027), (8, 0xffffffff)]:
            self.card = bytearray(self.disk)
            struct.pack_into(">I", self.card, pos, value)
            self.assertIn("invalid image", self.run_console("load\r"))
        self.assertIn("load first", self.run_console("go\r"))

    def test_removed_card_and_entry_invalidation(self):
        self.run_console("")
        for change in ("write 10000 e0", "memtest 12000 8"):
            self.assertIn("entry", self.run_console("load\r"))
            self.assertIn("OK", self.run_console(change + "\r"))
            self.assertIn("load first", self.run_console("go\r"))
        for damaged in (b"", self.disk[:512], self.disk[:1536]):
            self.card = self.disk
            self.assertIn("entry", self.run_console("load\r"))
            self.card = damaged
            self.assertIn("SD error", self.run_console("load\r"))
            self.assertIn("load first", self.run_console("go\r"))
        self.assertIn("dump", self.run_console("help\r"))

    def test_busy_timeout(self):
        self.run_console("")
        self.stuck = True
        self.assertIn("SD error", self.run_console("load\r"))
        self.assertIn("load first", self.run_console("go\r"))

    def test_readback_failure_and_console_overrun(self):
        self.run_console("")

        def corrupt(cpu, access, address, size, value, data):
            cpu.mem_write(address, b"\xff")

        hook = self.cpu.hook_add(UC_HOOK_MEM_READ, corrupt, begin=0x10007, end=0x10007)
        self.assertIn("fail 00010007", self.run_console("memtest 10000 10\r"))
        self.assertIn("verify failed", self.run_console("write 10007 12\r"))
        self.cpu.hook_del(hook)
        self.assertIn("OK", self.run_console("memtest 10000 10\r"))
        # Losing trailing bytes must not turn a truncated line into a valid write.
        for c in b"write 10000 00".ljust(64):
            self.assertTrue(self.io.input_byte(c))
        self.assertFalse(self.io.input_byte(13))
        self.assertIn("bad line", self.run_console("\r"))
        self.assertEqual(self.cpu.mem_read(0x10000, 1), b"\xaa")
