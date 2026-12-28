"""Step 15D. Cold boot the linked ROMs and exercise real firmware registers."""
from hashlib import sha256
from pathlib import Path
import struct
import unittest

from sim.board import Board, IO, LOCAL, ROM, TOP, symbols
from sim.m68030 import A0, D0, PC, SP
from sim.pmmu import DATA, TC, Unsupported

OUT = Path("build/review/board")
MON = OUT.parent / "monitor"
DIAG = OUT.parent / "rom/leo68k"
COMMANDS = b"load\rgo\r"
PROMPT = b"leo68k\r\n> load\r\nentry 00010000\r\n> go\r\n"


def save(name, board, card=None):
    log = [f"ROM SHA256 {sha256(board.image).hexdigest()}",
           f"JP2 {'open' if board.rp else 'fitted'}",
           "reset " + bytes(row[4] for row in board.reset_reads).hex(" ", 4),
           f"CACR {board.cache_commands[0]:08x} latch {board.bus.latch}",
           f"PC {board.core.reg_read(PC):08x} SP {board.core.reg_read(SP):08x}",
           f"TC {board.mmu.tc:08x} VBR {board.vbr:08x}"]
    if card is not None:
        log.extend([f"SD SHA256 {sha256(card).hexdigest()}", f"CMD17 {board.rp.reads}"])
        (OUT / f"{name}.log").write_bytes(board.rp.console)
    for pos, size, value, beat in board.cycles:
        if beat.target != "io":
            log.append(f"{beat.target} {pos:08x} size={size} write={value} waits={beat.clocks}")
    log.extend(f"frame {frame.hex(' ', 2)}" for frame in board.frames)
    (OUT / f"{name}.txt").write_text("\n".join(log) + "\n")


class BoardTests(unittest.TestCase):
    def boot(self, rom=MON / "monitor", card=None):
        board = Board(rom, jp2=card is None, card=card)
        if card is not None:
            board.rp.receive(0, COMMANDS)
        self.assertEqual(board.bus.cycle(0).target, "rom")
        board.sweep()
        self.assertEqual(board.cache_commands, [0x808])
        self.assertEqual(board.bus.cycle(0).target, "dram")
        self.assertEqual(board.bus.latch, 1)
        for pos in (0, TOP//2-4, TOP//2, TOP-4):
            self.assertEqual(struct.unpack_from(">I", board.ram, pos)[0], pos ^ 0xaa55aa55)
        board.run(board.core.reg_read(PC), board.sym["passed"])
        self.assertEqual(board.core.reg_read(SP), TOP)
        self.assertEqual(board.bus.latch, 3)
        self.assertEqual([(a, n, v) for a, n, v, _ in board.cycles], [(LOCAL, 1, 1), (LOCAL, 1, 3)])
        return board

    def test_overlay_transition(self):
        b = Board(DIAG)
        # Read through the alias, drop it, then try to restore it with zero.
        # The same address must now read RAM, even with a cached host page.
        start = 0x90000
        code = bytes.fromhex("2010 12bc 0001 12bc 0000 2210")
        b.ram[start:start+len(code)] = code
        b.ram[:4] = bytes.fromhex("12345678")
        b.core.reg_write(A0, 0)
        b.core.reg_write(A0 + 1, LOCAL)
        b.run(start, start+len(code))
        self.assertEqual(b.core.reg_read(D0), TOP)
        self.assertEqual(b.core.reg_read(D0 + 1), 0x12345678)
        self.assertEqual(b.bus.latch, 1)

    def test_jp2_independent(self):
        b = self.boot(DIAG)
        self.assertIsNone(b.rp)
        self.assertFalse(b.frames)
        self.assertEqual(b.ram[0x2000:0x2004], bytes.fromhex("68c030a5"))
        save("diagnostic", b)

    def test_jp2_monitor_timeout(self):
        b = self.boot()
        b.run(b.sym["passed"], b.sym["offline_wait"])
        self.assertEqual(len(b.cycles), 3)
        pos, size, value, beat = b.cycles[-1]
        self.assertEqual((pos, size, value, beat.target, beat.clocks), (IO, 1, None, "berr", 64))
        frame, = b.frames
        sr, pc, fmt, ssw, addr = struct.unpack_from(">HIH2xH4xI", frame)
        self.assertEqual((sr & 0x2700, fmt, ssw, addr), (0x2700, 0xb008, 0x155, IO))
        self.assertEqual(b.image[pc-ROM:pc-ROM+6], bytes.fromhex("1039 e0000000"))
        self.assertEqual(b.bus.latch, 3)
        save("offline", b)

    def test_sd_payload(self):
        card = (MON / "sd.img").read_bytes()
        b = self.boot(card=card)
        sym = symbols(MON / "payload.elf")
        b.run(b.sym["passed"], sym["finished"], 200000)
        self.assertEqual(b.rp.console, PROMPT + b"payload OK\r\n")
        self.assertEqual(b.rp.reads, [0, 1, 1, 2, 3])
        self.assertFalse(b.frames)
        self.assertEqual(b.ram[sym["zero_area"]:sym["zero_area"]+1024], bytes(1024))
        for pos, size, _, beat in b.cycles[2:]:
            self.assertEqual((beat.target, beat.inhibit, beat.dsack, size), ("io", True, 2, 1))
        save("console", b, card)

    def test_sd_crc_rejects_handoff(self):
        b = self.boot(card=(MON / "sd.img").read_bytes())
        b.rp.dev.media(3)  # corrupt the wire CRC on CMD17
        with self.assertRaises(TimeoutError):
            b.run(b.sym["passed"], b.sym["launch"], 20000)
        self.assertEqual(b.rp.reads, [0])
        self.assertEqual(b.rp.console, b"leo68k\r\n> load\r\nSD error\r\n> go\r\nload first\r\n> ")
        self.assertFalse(b.frames)

    def test_mapped_devices_and_interrupt(self):
        elf = OUT / "board.elf"
        sym = symbols(elf)
        card = (OUT / "sd.img").read_bytes()
        b = self.boot(card=card)
        b.rp.receive(1, b"Z")
        dev = b.rp.dev
        dev.rtc_online(1)
        for i, value in enumerate([0, 0, 0, 5, 0x29, 2, 0x24]):  # 2024-02-29 UTC
            dev.rtc_reg(i, value)
        b.run(b.sym["passed"], sym["armed"], 400000)
        self.assertEqual(b.rp.console, PROMPT)
        self.assertEqual(b.rp.network, b"Z")
        self.assertEqual((b.mmu.tc, b.vbr, b.flat), (TC, 0x12000, False))
        self.assertTrue(b.mmu.atc[DATA, sym["port"]].inhibit)
        for _ in range(7):
            dev.sample(2)
            self.assertEqual(dev.irq(), 0)
        dev.sample(2)
        self.assertEqual(dev.irq(), 4)
        b.run(sym["armed"], sym["bad_width"])
        self.assertEqual(dev.irq(), 0)
        self.assertEqual(b.core.reg_read(SP), 0x18000)
        self.assertFalse(b.pending)
        self.assertEqual(b.frames, [struct.pack(">HIH", 0x2015, sym["resume"], 0x68)])
        acks = [(a, beat.vector) for a, _, _, beat in b.cycles if beat.target == "iack"]
        self.assertEqual(acks, [(0xfffffff5, 26)])
        self.assertEqual(struct.unpack_from(">HHB", b.ram, sym["saved_sr"]), (0x2215, 0x2015, 4))
        result = b.ram[sym["results"]:sym["results"]+20]
        self.assertEqual(result[:8], bytes.fromhex("4c 5a 07 5a 00 01 00 a5"))
        self.assertEqual(result[8:14], struct.pack(">BBI", 1, 2, 1709164800))
        self.assertEqual(result[14:], bytes.fromhex("03 01 01 04 00 00"))
        # A word access must fault before either byte can drain the FIFO.
        b.rp.receive(1, b"Q")
        b.run(sym["bad_width"], sym["faulted"])
        self.assertEqual(b.rp.transfer(0x20, None), ord("Q"))
        self.assertEqual(b.cycles[-1][0:2], (IO + 0x20, 2))
        self.assertEqual(struct.unpack_from(">IH2xH4xI", b.frames[-1], 2),
                         (sym["bad_width"], 0xb008, 0x165, sym["port"] + 0x20))
        save("devices", b, card)

    def test_bus_boundaries(self):
        b = self.boot(card=b"")
        # A minimal supervisor harness in RAM with a local vector 2 handler.
        start, handler = 0x4000, 0x4100
        struct.pack_into(">I", b.ram, 8, handler)
        b.ram[start:start+6] = bytes.fromhex("1080 1010 1080")  # store/load/store
        b.core.reg_write(A0, IO + 3)
        b.core.reg_write(D0, 0xa5)
        b.ready = 63
        b.run(start, start+2)
        b.core.reg_write(D0, 0)
        b.run(start+2, start+4)
        self.assertEqual(b.core.reg_read(D0), 0xa5)
        b.ready = 64
        b.core.reg_write(D0, 0x5a)
        b.run(start+4, handler)
        self.assertEqual(b.cycles[-1][-1].clocks, 64)
        self.assertEqual(b.rp.transfer(3, None), 0xa5)
        self.assertEqual(struct.unpack_from(">IH2xH4xI4xI", b.frames[-1], 2),
                         (start+6, 0xa008, 0x115, IO+3, 0x5a))

        # On RTE, retry the buffered byte, even after D0 changes.
        b.ram[handler:handler+2] = bytes.fromhex("4e73")
        b.core.reg_write(D0, 0)
        b.ready = 0
        b.run(handler, start+6)
        self.assertEqual(b.rp.transfer(3, None), 0x5a)
        self.assertEqual(b.core.reg_read(SP), TOP)
        self.assertFalse(b.pending)

    def test_monitor_frame_destination(self):
        b = self.boot(card=b"")
        start = 0x4000
        # MOVE.B NETWORK_DATA,-4(A6). Only the source can touch I/O.
        struct.pack_into(">HIh", b.ram, start, 0x1d79, IO+0x20, -4)
        b.rp.receive(1, b"Z")
        b.core.reg_write(PC, start)
        b.core.reg_write(A0+6, IO+4)
        with self.assertRaisesRegex(Unsupported, "device operand"):
            b._resolve(IO, IO+0x20, 1, None, DATA)
        b.core.reg_write(A0+6, TOP-4)
        b.run(start, start+8)
        self.assertEqual(b.ram[TOP-8], ord("Z"))

    def test_rejected_cycles(self):
        b = self.boot()
        struct.pack_into(">I", b.ram, 8, 0x4100)
        for i, (address, op) in enumerate(((LOCAL, 0x1010), (IO+0xc0, 0x1010),
                                          (TOP, 0x1010), (ROM, 0x1080))):
            start = 0x4000 + 2*i
            struct.pack_into(">H", b.ram, start, op)
            b.core.reg_write(A0, address)
            b.run(start, 0x4100)
            self.assertEqual((b.cycles[-1][0], b.cycles[-1][-1].target), (address, "berr"))
            self.assertEqual(struct.unpack_from(">I", b.frames[-1], 16)[0], address)
        self.assertEqual(b.bus.latch, 3)
        self.assertEqual(b.core.mem_read(ROM, 8), b.image[:8])

    def test_cache_control(self):
        b = self.boot()
        b.ram[0x4000:0x4008] = bytes.fromhex("4e7a 0002 4e7b 0002")
        b.run(0x4000, 0x4004)
        self.assertEqual(b.core.reg_read(D0), 0)
        b.core.reg_write(D0, 0x101)
        with self.assertRaisesRegex(Unsupported, "CACR"):
            b.run(0x4004, 0x4008)
