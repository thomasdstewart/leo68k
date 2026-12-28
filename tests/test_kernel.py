"""Offline regressions for the Step 15E/F build and large-image boot path."""
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
import unittest

from netbsd.boot import MONITOR, PROMPT, budget, handoff, segments
from netbsd.elf import HEADER, PROGRAM
from netbsd.kernel import view
from rom.mkimage import pack
from sim.board import Board, symbols


class KernelTests(unittest.TestCase):
    def test_private_source_view(self):
        with TemporaryDirectory() as work:
            base = Path(work)
            source = base / "upstream"
            tree = base / "view"
            port = base / "port"
            conf = Path("sys/arch/m68k/conf/files.m68k")
            (source / conf.parent).mkdir(parents=True)
            flags = "M68030: M68K_MMU_68030, M68K_FPCOPROC\n"
            (source / conf).write_text(flags)
            shared = source / "sys/arch/virt68k/include"
            shared.mkdir(parents=True)
            (shared / "param.h").write_text("virt68k")
            (shared / "asm.h").write_text("shared")
            (port / "include").mkdir(parents=True)
            (port / "include/param.h").write_text("leo68k")
            registers = base / "regs"
            registers.write_text("generated")
            view(tree, source, port, registers)
            inc = tree / "sys/arch/leo68k/include"
            self.assertEqual((inc / "asm.h").read_text(), "shared")
            self.assertEqual((inc / "param.h").read_text(), "leo68k")
            self.assertEqual((inc / "leo68k_map.h").read_text(), "generated")
            self.assertEqual((tree / conf).read_text(), "M68030: M68K_MMU_68030\n")
            self.assertEqual((source / conf).read_text(), flags)
            self.assertEqual((shared / "param.h").read_text(), "virt68k")
            (source / conf).write_text("unexpected change")
            with self.assertRaisesRegex(ValueError, "m68k options"):
                view(base / "other", source, port, registers)

    def test_uvm_reservations(self):
        first, limit, buf = 0x124000, 0x133000, 0x1fee000
        self.assertIn("UVM 7867", budget(first, limit, limit, buf, buf)[0])
        for start, end in ((0, buf), (limit-4096, buf), (limit+1, buf),
                           (limit, buf+4096), (limit, 0x2000000)):
            with self.subTest(start=start, end=end), self.assertRaisesRegex(ValueError, "UVM"):
                budget(first, limit, start, end, buf)

    def test_kernel_permissions(self):
        image = bytearray((MONITOR.parent / "payload.elf").read_bytes())
        segments(image)
        for i in range(2):
            bad = image.copy()
            struct.pack_into(">I", bad, HEADER.size + i * PROGRAM.size + 24, 7)
            with self.assertRaisesRegex(ValueError, "RX and RW"):
                segments(bad)

    def test_large_offset_and_bss(self):
        # Move the RW bytes beyond the original CSD limit. The existing
        # Step 14 payload still checks its marker and first KiB of BSS.
        elf = MONITOR.parent / "payload.elf"
        image = bytearray(elf.read_bytes())
        pos = HEADER.size + PROGRAM.size
        data = list(PROGRAM.unpack_from(image, pos))
        offset, filesz = data[1], data[4]
        data[1] = 1024 * 512
        data[5] = filesz + 0x40004
        image.extend(bytes(data[1] - len(image)))
        image.extend(image[offset:offset+filesz])
        image[offset:offset+filesz] = b"\xff" * filesz
        PROGRAM.pack_into(image, pos, *data)
        loads = segments(image)
        board = Board(MONITOR, jp2=False, card=pack(image))
        board.rp.receive(0, b"load\rgo\r")
        board.sweep()
        board.load(0x10000)
        handoff(board, image, loads)
        self.assertEqual(board.rp.reads[-2:], [1025, 1026])
        last = data[2]+data[5]-1
        board.ram[last] = 1
        with self.assertRaisesRegex(ValueError, "uncleared"):
            handoff(board, image, loads)
        board.ram[last] = 0
        board.run(0x10000, symbols(elf)["finished"])
        self.assertEqual(board.rp.console, PROMPT + b"payload OK\r\n")
