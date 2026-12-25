"""Regression cases for blank or stale schematic downloads."""
from pathlib import Path
import subprocess
import unittest

from scripts.schematic_pdf import check_pages, without_timestamp


class SchematicPDFTests(unittest.TestCase):
    def test_plotted_sheets(self):
        pdf = Path("build/review/schematic.pdf")
        text = subprocess.check_output(["pdftotext", str(pdf), "-"], encoding="utf-8")
        check_pages(text)
        pages = text.split("\f")
        for i in range(1, 6):
            with self.subTest(sheet=i):
                blank = pages.copy()
                blank[i] = "Empty drawing frame"
                with self.assertRaisesRegex(ValueError, f"page {i+1} "):
                    check_pages("\f".join(blank))
        with self.assertRaisesRegex(ValueError, "pages"):
            check_pages(pages[0])
        self.assertNotIn(b"/CreationDate (D:", pdf.read_bytes())

    def test_only_the_timestamp_changes(self):
        old = b"before\n/CreationDate (D:20261225101213)\nafter"
        new = old.replace(b"101213", b"120000")
        stable = without_timestamp(old)
        self.assertEqual(stable, without_timestamp(new))
        self.assertEqual(len(old), len(stable))
        self.assertEqual(stable, without_timestamp(stable))
        self.assertNotEqual(stable, without_timestamp(new.replace(b"after", b"edit")))
