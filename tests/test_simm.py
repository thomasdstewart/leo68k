"""Independent Motorola table checks and byte-level SIMM transfer examples."""
from pathlib import Path
import re
import unittest

from scripts.bus import Bus, LATCH, REGIONS, bounds
from scripts.simm import byte_enables, transfer


# MC68030 UM p. 7-23 Table 7-7. Keep only the L entries in each column.
# Rows use raw SIZ pins. Columns are A1:A0 = 00, 01, 10, 11.
MASKS = {
    0b01: (0x8, 0x4, 0x2, 0x1),
    0b10: (0xC, 0x6, 0x3, 0x1),
    0b11: (0xE, 0x7, 0x3, 0x1),
    0b00: (0xF, 0x7, 0x3, 0x1),
}

# UM p. 7-11 Table 7-5. Digits index OP0..OP3 on D31:24 through D7:0.
# Includes duplicated and unused bytes so a wrong CAS can corrupt a neighbour.
WRITE_BUS = {
    0b01: ("3333", "3333", "3333", "3333"),
    0b10: ("2323", "2232", "2323", "2232"),
    0b11: ("1230", "1123", "1212", "1121"),
    0b00: ("0123", "0012", "0101", "0010"),
}


class SimmTests(unittest.TestCase):
    def setUp(self):
        self.bus = Bus()
        self.bus.cycle(bounds(REGIONS["local"])[0], write=LATCH["rom_off_mask"])

    def test_all_pin_combinations(self):
        for siz, masks in MASKS.items():
            for a, expected in enumerate(masks):
                with self.subTest(siz=siz, a=a):
                    self.assertEqual(byte_enables(a, siz), expected)
                    for write in (False, True):
                        for inhibited in (False, True):
                            beats = list(transfer(self.bus, a, siz or 4, write=write,
                                                  ciout_asserted=inhibited))
                            first = beats[0]
                            self.assertEqual((first.siz, first.enables), (siz, expected))
                            self.assertEqual(first.cas_n, expected ^ 15 if write or inhibited else 0)
                            self.assertEqual(sum(b.enables.bit_count() for b in beats), siz or 4)

    def test_documented_contacts_and_masks(self):
        # Check the proposed CPU wiring against the Step 1 Micron contact table.
        docs = Path(__file__).resolve().parents[1] / "docs"
        parts = (docs / "parts.md").read_text()
        pins = {}
        for line in parts.split("```text\nSIMM\n")[1].split("```")[0].splitlines():
            first, *labels = line.split()
            pins.update(enumerate(labels, int(first)))

        guide = (docs / "simm.md").read_text()
        lanes = re.findall(r"^\| ([0-3]) \| (D[^|]+) \| (DQ[^|]+) \| ([0-9 ]+) \| "
                           r"(CAS[0-3]#) \| (\d+) \|$", guide, re.M)
        self.assertEqual([x[0] for x in lanes], list("0123"))
        for offset, cpu, dq, contacts, cas, pin in lanes:
            high = 31 - 8 * int(offset)
            self.assertEqual(cpu, f"D{high}–D{high-7}")
            self.assertEqual(dq, f"DQ{high+1}–DQ{high-6}")
            self.assertEqual([pins[int(p)] for p in contacts.split()],
                             [f"DQ{i+1}" for i in range(high, high-8, -1)])
            self.assertEqual(cas, f"CAS{3-int(offset)}#")
            self.assertEqual(pins[int(pin)], cas)

        for siz, masks in MASKS.items():
            cells = " | ".join(f"{mask:04b}" for mask in masks)
            self.assertIn(f"| {siz:02b} | {siz or 4} | {cells} |", guide)

    def test_one_hot_address_wiring(self):
        # Every address input changes exactly one bank, row, column or byte bit.
        for bit in range(25):
            with self.subTest(bit=bit):
                beat, = transfer(self.bus, 1 << bit, 1, write=True)
                self.assertEqual(beat.bank, int(bit == 24))
                self.assertEqual(beat.row, 1 << (bit-13) if 13 <= bit <= 23 else 0)
                self.assertEqual(beat.column, 1 << (bit-2) if 2 <= bit <= 12 else 0)
                self.assertEqual(beat.enables, {0: 4, 1: 2}.get(bit, 8))
                self.assertEqual(beat.ras_n, 0b0101 if bit == 24 else 0b1010)

    def test_big_endian_payload_and_neighbours(self):
        # UM p. 7-19 Table 7-6, first number in each port-size triplet.
        cycles = {1: (1, 1, 1, 1), 2: (1, 1, 1, 2), 4: (1, 2, 2, 2)}
        operand = bytes.fromhex("12 34 56 78")
        for size in (1, 2, 3, 4):
            for start in range(4):
                with self.subTest(size=size, start=start):
                    memory = bytearray([0xA5] * 8)
                    expected = memory.copy()
                    expected[start:start+size] = operand[-size:]
                    writes = list(transfer(self.bus, start, size, write=True))
                    if size in cycles:
                        self.assertEqual(len(writes), cycles[size][start])
                    for beat in writes:
                        sources = WRITE_BUS[beat.siz][beat.address % 4]
                        for lane, op in enumerate(sources):
                            if not beat.cas_n & (8 >> lane):
                                memory[beat.column * 4 + lane] = operand[int(op)]
                    self.assertEqual(memory, expected)

                    for ciout in (False, True):
                        data = bytearray()
                        reads = list(transfer(self.bus, start, size, write=False,
                                              ciout_asserted=ciout))
                        self.assertEqual(len(reads), len(writes))
                        for beat in reads:
                            # UM Table 7-4: cached fills include previous/next
                            # lanes, but only operand bytes advance the transfer.
                            self.assertEqual(beat.cas_n, beat.enables ^ 15 if ciout else 0)
                            for lane in range(4):
                                if beat.enables & (8 >> lane):
                                    data.append(memory[beat.column * 4 + lane])
                        self.assertEqual(data, operand[-size:])

    def test_row_and_bank_splits(self):
        for start, old, new in [
            (0x00001FFF, (0, 0, 2047), (0, 1, 0)),
            (0x00FFFFFF, (0, 2047, 2047), (1, 0, 0)),
        ]:
            with self.subTest(start=start):
                first, second = transfer(self.bus, start, 4, write=True)
                self.assertEqual((first.bank, first.row, first.column), old)
                self.assertEqual((second.bank, second.row, second.column), new)
                self.assertEqual((first.address, first.siz, first.cas_n), (start, 0, 0xE))
                self.assertEqual((second.address, second.siz, second.cas_n), (start+1, 3, 1))
                self.assertEqual(second.ras_n, 5 if new[0] else 10)

    def test_last_byte_does_not_wrap(self):
        beats = transfer(self.bus, 0x01FFFFFF, 2, write=True)
        last = next(beats)
        self.assertEqual((last.bank, last.row, last.column, last.cas_n), (1, 2047, 2047, 14))
        with self.assertRaisesRegex(ValueError, "0x02000000 selects berr"):
            next(beats)

    def test_overlay_blocks_simm(self):
        self.bus.reset()
        for write, target in [(False, "rom"), (True, "berr")]:
            with self.assertRaisesRegex(ValueError, f"selects {target}"):
                next(transfer(self.bus, 0x7FFFF, 1, write=write))
        above, = transfer(self.bus, 0x80000, 1, write=False)
        self.assertEqual((above.bank, above.row, above.column), (0, 64, 0))

    def test_invalid_inputs(self):
        for a, siz in ((4, 0), (0, -1), (-1, 1), (1, 4)):
            with self.assertRaises(ValueError):
                byte_enables(a, siz)
        for address, size in ((-1, 1), (0x02000000, 1), (0, 0), (0, 5)):
            with self.assertRaises(ValueError):
                next(transfer(self.bus, address, size, write=True))
