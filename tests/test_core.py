"""Scripted external transfers for Steps 2–3. No CPU or gate timing."""
import unittest

from scripts.bus import Bus, Response
from scripts.simm import transfer
from scripts.local import IMAGE


class CoreTests(unittest.TestCase):
    def test_row_endpoints_across_io_timeout_and_reset(self):
        bus = Bus()

        def fetch(address, size):
            data = bytearray()
            for i in range(size):
                reply = bus.cycle(address + i, fc=6, size=size - i)
                self.assertEqual((reply.target, reply.dsack), ("rom", 0b10))
                data.append(IMAGE[reply.offset])
            return int.from_bytes(data, "big")

        self.assertEqual(fetch(0, 4), 0x02000000)
        pc = fetch(4, 4)
        self.assertEqual(pc, 0xF0000008)
        self.assertEqual(fetch(pc, 4), 0x4E714E71)
        self.assertEqual(bus.cycle(0xD0000000, write=1).target, "local")

        # Independently enumerate the first and last longwords of every row.
        # Key sparse storage by physical strobes and mux outputs. Write all
        # patterns before reading any back so aliases cannot pass unnoticed.
        memory = {}
        for write in (True, False):
            if not write:
                self.assertEqual(bus.cycle(0xE0000000, ready=None),
                                 Response("berr", clocks=64))
            for row in range(4096):
                for column in (0, 2047):
                    address = row * 8192 + column * 4
                    beat, = transfer(bus, address, 4, write=write)
                    key = (beat.ras_n, beat.row, beat.column)
                    self.assertEqual(key, (10 if row < 2048 else 5, row % 2048, column))
                    self.assertEqual(beat.cas_n, 0)
                    pattern = address ^ 0xA55A3CC3
                    if write:
                        memory[key] = pattern
                    else:
                        self.assertEqual(memory[key], pattern)

        bus.cycle(0xD0000000, write=2)
        self.assertEqual(bus.latch, 3)
        self.assertEqual(bus.cycle(0).target, "dram")
        self.assertEqual(fetch(pc, 4), 0x4E714E71)
        bus.reset()
        self.assertEqual(bus.latch, 0)
        self.assertEqual(fetch(4, 4), pc)
