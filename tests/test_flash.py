"""Protected service window, physical write beats and end-to-end software checks."""
from copy import deepcopy
import struct
import subprocess
import unittest
from pathlib import Path
from unittest.mock import Mock
from zlib import crc32

from unicorn.m68k_const import UC_M68K_REG_A7

from scripts.bus import Bus
from scripts.flash import install, validate, SIZE
from scripts.local import LocalBus, response
from sim.run import Bench, BYTE, FAULT, edges, at
from test_monitor import symbols, OUT, IO
from test_rom import Machine, ROM, TOP, LATCH

CONTROL = 0xd0000000


class ProgrammingTests(unittest.TestCase):
    def test_interlocks(self):
        board = LocalBus()
        board.boot()
        for addr, value in [(CONTROL, 5), (CONTROL, 5), (ROM, 0xaa)]:
            beat = board.beat(addr, write=value)
            self.assertTrue(all(n["FLASH_WE#"] and not n["FLASH_ARM"] for n in beat))
        self.assertEqual(response(beat[-1]), FAULT)
        board.update({"SUP_OK": 0, "ISP_LOCK": 0})
        board.update({"SUP_OK": 1})
        board.boot()
        model = Bus(jp4=True)
        for addr, value, fc, size, allowed in [
            (0, 0, 5, 1, False), (CONTROL, 5, 5, 1, False),
            (ROM, 0xaa, 5, 1, False), (CONTROL, 5, 5, 1, False),
            (ROM, 0x55, 1, 1, False), (ROM, 0xaa, 6, 1, False),
            (ROM, 0x55, 5, 2, False), (ROM + SIZE, 0, 5, 1, False),
            (0x5555, 0xaa, 5, 1, False), (ROM, 0x90, 5, 1, True),
            (ROM+SIZE-1, 0, 5, 1, True), (CONTROL, 1, 5, 1, False),
            (ROM, 0x55, 5, 1, False),
        ]:
            beat = board.beat(addr, write=value, fc=fc, size=size)
            oracle = model.cycle(addr, write=value, fc=fc, size=size)
            self.assertEqual(response(beat[-1])[0], oracle.dsack)
            self.assertEqual(sum(not n["FLASH_WE#"] for n in beat), 2 if allowed else 0)
            for n in beat:
                if not n["FLASH_WE#"]:
                    self.assertTrue(n["FLASH_OE#"] and n["FLASH_ARM"])
                    self.assertFalse(n["FLASH#"] or n["FBUS#"] or n["LDIR"] or n["CIIN#"])
        board.beat(CONTROL, write=5)
        board.start(ROM, write=0x55)
        self.assertTrue(any(not board.tick()["FLASH_WE#"] for _ in range(16)))
        reset = board.update({"SUP_OK": 0})
        self.assertTrue(reset["FLASH_WE#"] and not reset["FLASH_ARM"])

    def test_power_loss_at_each_write_phase(self):
        original = LocalBus()
        original.update({"SUP_OK": 0, "ISP_LOCK": 0})
        original.update({"SUP_OK": 1})
        original.boot()
        original.beat(CONTROL, write=1)  # Remove the reset overlay before arming.
        original.beat(CONTROL, write=5)
        original.start(ROM, write=0x55)
        interrupted = 0
        for phase in range(16):
            board = deepcopy(original)
            interrupted += not original.tick()["FLASH_WE#"]
            state = board.update({"SUP_OK": 0})
            for _ in range(8):
                self.assertTrue(state["FLASH_WE#"] and not state["FLASH_ARM"])
                state = board.tick()
        self.assertEqual(interrupted, 2)

    def test_pulse_and_turnaround(self):
        for period in (40, 62.5):
            for slow in (False, True):
                b = Bench(period, slow, slow)
                s = b.s
                s.drive(1, ISP_LOCK=0)
                b.start()
                b.beat("off", CONTROL, BYTE, write=1)
                b.beat("arm", CONTROL, BYTE, write=5)
                b.beat("read", ROM, BYTE)
                b.clocks(1)
                start = b.now
                b.beat("program", ROM+0x5555, BYTE, write=0xaa)
                b.beat("poll", ROM, BYTE)
                b.clocks(3)
                log = s.log
                def edge(net, level):
                    return edges(log[net], level, start)[0]
                self.assertEqual(len(edges(log["FLASH_WE#"], 0)), 1)
                low, high = edge("FLASH_WE#", 0), edge("FLASH_WE#", 1)
                self.assertGreaterEqual(high-low, 40)
                self.assertLess(edge("FLASH#", 0), low)
                self.assertLess(high, edge("ROM_ACK", 1))
                self.assertLess(high, edge("FLASH#", 1))
                self.assertLess(edge("LDIR", 0), edge("FBUS#", 0))
                self.assertGreaterEqual(high-edge("FBUS#", 0)-16-3, 40)
                self.assertGreaterEqual(edge("FLASH_OE#", 0)-high, 10)
                self.assertTrue(at(log["FLASH_OE#"], low))
                self.assertGreater(edge("LDIR", 1), edge("FBUS#", 1)+16.5)

    def test_fault_injection(self):
        subprocess.run(["cc", "-Wall", "-Werror", "-O2", "-Ibuild/include", "tests/flash_fixture.c",
                        "-o", "build/flash_fixture"], check=True)
        subprocess.run(["build/flash_fixture"], check=True, timeout=10)

    def test_host(self):
        image = (OUT / "monitor.bin").read_bytes()
        for bad in (image[:-1], bytes(SIZE), image[:7]+b"\x09"+image[8:]):
            with self.assertRaises(ValueError):
                validate(bad)
        send, expect = Mock(), Mock()
        install(image, send, expect)
        data = [call.args[0] for call in send.call_args_list]
        self.assertEqual(data[:2], [b"FLASH 68030\n", b"\nflash\n"])
        self.assertEqual(b"".join(data[3:-1]), image)
        self.assertEqual(data[-1], b"BURN" + struct.pack(">I", crc32(image)))
        send.reset_mock()
        expect.side_effect = [None, None, None, TimeoutError()]
        with self.assertRaises(TimeoutError):
            install(image, send, expect)
        self.assertEqual(send.call_count, 4)

    def test_monitor_receives_host_upload(self):
        self.monitor_upload(False)

    def test_monitor_rejects_damaged_upload_before_arming(self):
        self.monitor_upload(True)

    def monitor_upload(self, damage):
        image = (OUT / "monitor.bin").read_bytes()
        wire = bytearray()
        replies = []
        install(image, wire.extend, lambda token, **kw: replies.append(token))
        self.assertEqual(replies[0], b"FLASH LINK\r\n")
        if damage:
            wire[-9] ^= 1  # final image byte, just before BURN and its CRC
        incoming = iter(wire.removeprefix(b"FLASH 68030\n"))
        output = bytearray()
        names = symbols("monitor.elf")
        machine = Machine(image, names)
        machine.run_to("monitor_start")
        cpu = machine.cpu

        def read(cpu, addr, size, _):
            if addr == 0x10:
                return next(incoming)
            return {0: 0x4c, 1: 1, 0x11: 0x17}.get(addr, 0)

        def write(cpu, addr, size, value, _):
            if addr == 0x10:
                output.append(value)
                if damage and output.endswith(b"+E"):
                    cpu.emu_stop()

        cpu.mmio_map(IO, 4096, read, None, write, None)
        cpu.emu_start(names["monitor_start"], names["flash_run"], timeout=45_000_000)
        if damage:
            self.assertTrue(output.endswith(b"+E"), output[-40:])
            self.assertEqual(bytes(incoming), wire[-8:])
            self.assertEqual(machine.writes, [1, 3])
            return
        self.assertTrue(output.endswith(b"".join(replies[1:-1])), output[-40:])
        self.assertEqual(cpu.mem_read(0x10000, SIZE), image)
        self.assertEqual(machine.writes, [1, 3])
        self.assertIsNone(next(incoming, None))

    def test_linked_ram_flasher(self):
        image = (OUT / "monitor.bin").read_bytes()
        names = symbols("monitor.elf")
        machine = Machine(image, names)
        machine.run_to("monitor_start")
        cpu = machine.cpu
        # The ROM becomes device registers, with no executable mapping.
        cpu.mem_unmap(ROM, SIZE)
        cpu.mem_unmap(LATCH, 4096)
        chip = bytearray(image)
        chip[0] ^= 1
        commands, latch, result = [], [], []
        ident = False

        def read(cpu, addr, size, _):
            self.assertEqual(size, 1)
            return (0xbf, 0xb7)[addr] if ident else chip[addr]

        def write(cpu, addr, size, value, _):
            nonlocal ident
            self.assertEqual((size, latch[-1]), (1, 5))
            commands.append((addr, value))
            if ident:
                self.assertEqual(commands, [(0, 0xf0)])
                ident = False
            elif len(commands) < 3:
                return
            elif commands[2] == (0x5555, 0x90):
                ident = True
            elif commands[2] == (0x5555, 0x80):
                if len(commands) < 6:
                    return
                self.assertEqual(commands[-1], (0, 0x30))
                chip[:4096] = b"\xff" * 4096
            else:
                if len(commands) < 4:
                    return
                self.assertEqual(commands[2], (0x5555, 0xa0))
                self.assertEqual(chip[addr], 255)
                chip[addr] = value
            commands.clear()

        def report(cpu, addr, size, value, _):
            self.assertEqual(addr, 0x10)
            result.append(value)
            cpu.emu_stop()

        cpu.mmio_map(ROM, SIZE, read, None, write, None)
        cpu.mmio_map(LATCH, 4096, None, None, lambda c, a, s, v, _: latch.append(v), None)
        cpu.mmio_map(IO, 4096, lambda *_: 0x16, None, report, None)
        cpu.mem_write(0x10000, image)
        cpu.mem_write(TOP-12, struct.pack(">III", ROM, 0x10000, crc32(image)))
        cpu.reg_write(UC_M68K_REG_A7, TOP-12)
        cpu.emu_start(names["flash_run"], 0, timeout=30_000_000)
        self.assertEqual(latch, [5, 3])
        self.assertEqual(result, [ord("K")])
        self.assertEqual(chip, image)
