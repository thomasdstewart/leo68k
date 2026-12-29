"""Offline 14S checks. Synthetic dumps are never programming images."""
from collections import Counter
import unittest

from scripts.pd_readback import verify
from scripts.sourcing import SOURCE, index, read, review


class Sourcing(unittest.TestCase):
    def test_purchase(self):
        result = review()
        totals = Counter()
        for status, refs, qty in result.values():
            totals[status] += len(refs)
            if status == "select and quote":
                self.assertIsNone(qty)
        self.assertEqual(totals, {"stock": 408, "preorder": 22, "customer supply": 7,
                                  "HOLD for A3+ stepping evidence": 1, "select and quote": 13})
        self.assertEqual(set(result["2N7002"][1]), {"Q1", "Q300", "Q301", "Q302", "Q303"})
        self.assertEqual(result["DS1009-32AT1WX-0A2"][1], ["U3"])

    def test_footprint_and_grade(self):
        rows = read(SOURCE / "catalogue.csv")
        parts = index(rows)
        self.assertEqual(len(parts), 453)
        with self.assertRaises(ValueError):
            index(rows + rows[:1])
        for ref, code in {"J9": "C3020560", "D301": "C523793", "D302": "C3712135",
                          "D303": "C3712135", "R317": "C25091", "U300": "C2678061",
                          "U306": "C337502", "R307": "C95204", "R318": "C25804"}.items():
            self.assertEqual(parts[ref]["lcsc"], code)
        self.assertEqual(parts["D300"]["catalogue_package"], "SMB(DO-214AA)")
        self.assertEqual(parts["R317"]["catalogue_package"], "0402")

    def test_pd_readback(self):
        data = bytes(range(40))
        regs = bytes.fromhex("02 32 90 01 04 2c 41 06 00")
        verify(data, data, data, regs)
        for bad in (data[:-1], data[::-1], data + b"x"):
            with self.assertRaises(ValueError):
                verify(data, bad, data, regs)
            with self.assertRaises(ValueError):
                verify(data, data, bad, regs)
        for i in range(9):
            bad = bytearray(regs)
            bad[i] ^= 0x80 if i in (4, 8) else 1
            with self.assertRaises(ValueError):
                verify(data, data, data, bad)
