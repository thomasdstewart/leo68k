"""Drive the linked monitor through the Step 13 byte registers."""
import ctypes
import os
from pathlib import Path
import struct
import subprocess
import unittest

from unicorn import UC_HOOK_MEM_READ
from unicorn.m68k_const import UC_M68K_REG_A7, UC_M68K_REG_PC
from netbsd import reference
from netbsd.elf import problems
from rom.mkimage import pack
from rom.sdcard import LABEL, RECORDS, SLOTS, record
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
        for name in ("init_bridge", "connect_console", "disconnect_console", "complete_sector",
                     "seed_ticks", "advance_ms", "release_card"):
            getattr(cls.io, name).restype = None

    def setUp(self):
        self.io.seed_ticks.argtypes = [ctypes.c_uint32]
        self.io.init_bridge()
        self.timer_access = []
        self.roll_snapshot = False
        self.polls = 0
        self.card = self.disk
        self.busy_polls = None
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
        if 0x30 <= offset <= 0x37:
            self.assertEqual(self.delay_link, 0)
            self.timer_access.append(offset)
            if self.roll_snapshot and offset == 0x35:
                self.roll_snapshot = False
                self.io.advance_ms(1)
        if self.bad_id and offset == 0:
            return 0
        if offset == 0x11:
            # Stop on an idle status read. Stopping inside a FIFO write can
            # replay the write when Unicorn resumes at the same instruction.
            if len(self.output) > self.before and self.output.endswith(b"\r\n> ") and not self.input:
                cpu.emu_stop()
                return 0
            if self.polls:
                self.polls -= 1
                if not self.polls:
                    cpu.emu_stop()
                    return 0
            if self.delay_link:
                self.assertFalse(self.output)
                self.delay_link -= 1
                if not self.delay_link:
                    self.io.connect_console()
            if self.input and not (self.io.access_register(1 << 24 | offset) & 1):
                self.assertTrue(self.io.input_byte(self.input.pop(0)))
        if offset == 0x61 and self.awaiting and self.busy_polls is not None:
            self.busy_polls += 1
            if self.busy_polls > 2_000_000:
                cpu.emu_stop()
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
        if 0x30 <= offset <= 0x37:
            self.assertEqual(self.delay_link, 0)
            self.timer_access.append((offset, value))
        self.io.access_register(value << 8 | offset)
        if offset == 0x10:
            self.output.append(self.io.output_byte())
        if offset == 0x60:
            self.assertEqual(self.machine.writes[-1], 3)
            self.assertEqual(value, 1)
            self.awaiting = True

    def run_console(self, text, target=None, *, timeout_us=8_000_000):
        self.input.extend(text.encode("ascii"))
        self.before = len(self.output)
        cpu = self.cpu
        cpu.emu_start(cpu.reg_read(UC_M68K_REG_PC), target or 0, timeout=timeout_us)
        pc = cpu.reg_read(UC_M68K_REG_PC)
        result = self.output[self.before:].decode("ascii")
        if target:
            self.assertEqual(pc, target, result)
        else:
            self.assertTrue(result.endswith("\r\n> "), (hex(pc), result))
        self.assertFalse(self.input)
        return result

    def test_dual_slot_rom_and_recovery(self):
        class Sparse:
            def __getitem__(self, sector):
                return data.get(sector.start//512, bytes(512))

        data = {0: LABEL}
        for slot in (0, 1):
            data[RECORDS[slot]] = record(self.disk, slot, slot+1)
            for i in range(len(self.disk)//512):
                data[SLOTS[slot]+i] = self.disk[i*512:i*512+512]
        self.card = Sparse()
        self.assertIn("slot B entry 00010000", self.run_console("load\r"))
        self.assertEqual(self.cpu.mem_read(0x12000, 516), self.disk[1024:1540])
        data[SLOTS[1]+2] = bytes(512)
        self.assertIn("slot A entry 00010000", self.run_console("load\r"))
        self.assertEqual(self.cpu.mem_read(0x12000, 516), self.disk[1024:1540])
        data[RECORDS[0]] = data[RECORDS[0]][:30]+bytes(482)
        self.assertIn("invalid image", self.run_console("load\r"))
        self.assertIn("load first", self.run_console("go\r"))
        self.assertIn("memtest", self.run_console("help\r"))

    def test_monitor_ownership_invalidates_entry(self):
        self.assertIn("entry 00010000", self.run_console("load\r"))
        self.assertIn("SD parked", self.run_console("sd\r"))
        self.assertIn("SD busy", self.run_console("go\r"))
        self.io.release_card()
        self.assertIn("load first", self.run_console("go\r"))
        self.assertIn("entry 00010000", self.run_console("load\r"))
        self.io.release_card()
        self.assertIn("load first", self.run_console("go\r"))
        self.card = b""
        self.assertIn("SD error", self.run_console("load\r"))
        self.assertIn("OK", self.run_console("write 10000 55\r"))

    def test_payload(self):
        self.assertEqual(problems((OUT / "payload.elf").read_bytes()), [])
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

    def poll(self, ms=0, text=b""):
        self.before = len(self.output)
        self.input.extend(text)
        self.io.advance_ms(ms)
        # Always pause on a status read, never mid-instruction or FIFO write.
        self.polls = 16
        self.cpu.emu_start(self.cpu.reg_read(UC_M68K_REG_PC), 0, timeout=1_000_000)
        self.assertEqual(self.polls, 0)
        self.assertFalse(self.input)
        return self.machine.writes

    def test_heartbeat_wrap_and_input(self):
        # Wrap between the two edges of the first pulse.
        self.io.seed_ticks(2**32 - 950)
        self.run_console("")
        self.assertEqual(self.timer_access[:8],
                         [(0x32, 0), (0x30, 0), (0x31, 1), (0x32, 3), 52, 53, 54, 55])
        self.assertEqual(self.poll(899), [1, 3])
        self.assertEqual(self.poll(1, b"he"), [1, 3, 1])
        self.assertTrue(self.output.endswith(b"he"))
        self.assertEqual(self.poll(99), [1, 3, 1])
        self.assertEqual(self.poll(1), [1, 3] * 2)
        for i in range(3):
            self.assertEqual(self.poll(900), [1, 3] * (2+i) + [1])
            self.assertEqual(self.poll(100), [1, 3] * (3+i))
        self.assertIn("memtest", self.run_console("lp\r"))

    def test_disconnect_and_bus_fault_during_pulse(self):
        self.run_console("")
        self.assertEqual(self.poll(900), [1, 3, 1])
        self.io.disconnect_console()
        self.assertEqual(self.poll(), [1, 3] * 2)
        previous = len(self.timer_access)
        self.assertEqual(self.poll(1900), [1, 3] * 2)
        self.assertEqual(len(self.timer_access), previous)
        self.io.connect_console()
        self.poll()
        self.assertEqual(self.poll(900), [1, 3] * 2 + [1])
        # Inject dispatch via vector 2. Unicorn does not construct a BERR frame.
        handler, = struct.unpack(">I", self.cpu.mem_read(8, 4))
        self.cpu.mem_unmap(IO, 4096)
        self.cpu.emu_start(handler, self.names["offline_wait"], count=10)
        self.assertEqual(self.cpu.reg_read(UC_M68K_REG_PC), self.names["offline_wait"])
        self.cpu.emu_start(self.names["offline_wait"], 0, timeout=100_000, count=100)
        self.assertEqual(self.machine.writes, [1, 3] * 3)

    def test_command_and_handoff_during_pulse(self):
        self.run_console("")
        self.assertEqual(self.poll(900), [1, 3, 1])
        self.assertIn("entry", self.run_console("load\r"))
        self.assertEqual(self.machine.writes, [1, 3] * 2)
        self.assertEqual(self.poll(900), [1, 3] * 2 + [1])
        self.assertIn("payload OK", self.run_console("go\r", self.payload["finished"]))
        self.assertEqual(self.timer_access[-2:], [(0x32, 0), (0x33, 3)])
        self.assertEqual(self.io.access_register(1 << 24 | 0x32), 0)
        self.assertEqual(self.io.access_register(1 << 24 | 0x33), 0)
        self.io.advance_ms(2900)
        self.cpu.emu_start(self.payload["finished"], 0, timeout=100_000, count=100)
        self.assertEqual(self.machine.writes, [1, 3] * 3)

    def test_snapshot_at_rollover(self):
        self.io.seed_ticks(0xffffffff)
        self.roll_snapshot = True
        self.run_console("")
        self.assertFalse(self.roll_snapshot)
        self.assertEqual(self.poll(898), [1, 3])
        self.assertEqual(self.poll(1), [1, 3, 1])

    def test_bad_id_keeps_led(self):
        self.bad_id = True
        self.assertEqual(self.run_console("", self.names["offline"]), "")
        self.cpu.emu_start(self.names["offline"], self.names["offline_wait"], count=10)
        self.assertFalse(self.timer_access)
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
        # Run the same unpadded ELF mutations through the host checker and ROM.
        size = struct.unpack_from(">I", self.disk, 8)[0]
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
                self.assertTrue(problems(self.card[512:512 + size]))
                self.assertIn("invalid image", self.run_console("load\r"))
                self.assertEqual(self.cpu.mem_read(0x10000, 9), b"untouched")
        for address in (0, 8, 0xff00, 0x10000, 0x1fefe00, 0x1ff0000, 0x1fffffc, 0xffffff00):
            with self.subTest(address=address):
                self.card = bytearray(self.disk)
                struct.pack_into(">II", self.card, 512+84+8, address, address)
                self.assertTrue(problems(self.card[512:512 + size]))
                self.assertIn("invalid image", self.run_console("load\r"))
                self.assertEqual(self.cpu.mem_read(0x10000, 9), b"untouched")
        for pos, value in [(0, 0), (8, 51), (8, 115), (8, 1027), (8, 0xffffffff)]:
            self.card = bytearray(self.disk)
            struct.pack_into(">I", self.card, pos, value)
            self.assertIn("invalid image", self.run_console("load\r"))
        self.assertIn("load first", self.run_console("go\r"))

    def test_reserved_text(self):
        # Exercise the actual kernel on demand. CI moves the small test payload
        # to the same reserved address without downloading or building NetBSD.
        generic = os.environ.get("LEO_TEST_GENERIC") == "1"
        if generic:
            elf = reference.KERNEL.read_bytes()
        else:
            elf = bytearray((OUT / "payload.elf").read_bytes())
            struct.pack_into(">I", elf, 24, 0x2000)
            struct.pack_into(">II", elf, 52 + 8, 0x2000, 0x2000)
        self.assertEqual(struct.unpack_from(">I", elf, 24)[0], 0x2000)
        self.assertEqual(struct.unpack_from(">II", elf, 52 + 8), (0x2000, 0x2000))
        self.assertEqual(problems(elf), ["PH[0] outside the monitor load window"])
        self.card = pack(elf)
        self.run_console("")
        before = self.cpu.mem_read(0, 0x10000)
        self.assertIn("invalid image", self.run_console("load\r"))
        self.assertEqual(self.reads, [0, 1])
        self.assertEqual(self.cpu.mem_read(0, 0x10000), before)
        self.assertIn("load first", self.run_console("go\r"))
        if generic:
            (reference.OUT / "console.log").write_bytes(self.output)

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
        # Check the ROM's actual polling budget. Host time is only a
        # watchdog for a hung emulator, including on shared CI runners.
        self.busy_polls = 0
        reply = self.run_console("load\r", timeout_us=60_000_000)
        self.assertEqual(self.busy_polls, 2_000_000)
        self.assertIn("SD error", reply)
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
