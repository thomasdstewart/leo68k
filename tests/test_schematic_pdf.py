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
        self.assertEqual(text.count("Rev: E"), 7)
        cover = subprocess.check_output(["pdftotext", "-raw", "-l", "1", str(pdf), "-"], text=True)
        self.assertIn("E SCHEMATIC REVIEW", " ".join(cover.split()))
        self.assertIn("16 MHz CLOCK DISTRIBUTION", " ".join(text.split()))
        pages = text.split("\f")
        for i in range(1, 7):
            with self.subTest(sheet=i):
                blank = pages.copy()
                blank[i] = "Empty drawing frame"
                with self.assertRaisesRegex(ValueError, f"page {i+1} "):
                    check_pages("\f".join(blank))
        with self.assertRaisesRegex(ValueError, "pages"):
            check_pages(pages[0])
        self.assertNotIn(b"/CreationDate (D:", pdf.read_bytes())

    def test_bussed_networks(self):
        library = Path("hardware/leo68k.kicad_sym").read_text()
        drawing = library.split('(symbol "Bus8_0_1"', 1)[1].split('(symbol "Bus8_1_1"', 1)[0]
        self.assertEqual(drawing.count("(rectangle "), 8)
        self.assertEqual(drawing.count("(circle "), 4)
        self.assertIn('(text "COM"', drawing)
        pdf = Path("build/review/schematic.pdf")
        pages = subprocess.check_output(["pdftotext", "-raw", pdf, "-"], text=True).split("\f")
        for page, first, last in ((2, 1, 9), (3, 10, 13), (4, 14, 14), (5, 15, 18)):
            words = pages[page].split()
            for n in range(first, last + 1):
                self.assertIn(f"RN{n}", words)
            self.assertGreaterEqual(words.count("COM"), last - first + 1)

    def test_only_the_timestamp_changes(self):
        old = b"before\n/CreationDate (D:20261225101213)\nafter"
        new = old.replace(b"101213", b"120000")
        stable = without_timestamp(old)
        self.assertEqual(stable, without_timestamp(new))
        self.assertEqual(len(old), len(stable))
        self.assertEqual(stable, without_timestamp(stable))
        self.assertNotEqual(stable, without_timestamp(new.replace(b"after", b"edit")))

    def test_indicator_and_usb_blocks_clear_probes_and_title(self):
        from xml.etree import ElementTree
        pdf = Path("build/review/schematic.pdf")
        xml = subprocess.check_output(["pdftotext", "-bbox", "-f", "5", "-l", "6", str(pdf), "-"])
        control, io = ElementTree.fromstring(xml).findall(".//{*}page")

        def locations(page, label):
            return [float(w.get("yMin")) for w in page.findall(".//{*}word") if w.text == label]

        # PDF points. The spare row on Control sits below C179–181 and above TP60–103.
        for label in ("Front", "LED2", "LED3", "LED4", "R51", "R52", "R53", "R54", "R55"):
            positions = locations(control, label)
            self.assertTrue(positions and all(1070 < y < 1240 for y in positions), label)
        # Keep the clamps above J4, out of the IO title block.
        clamps = locations(io, "TPD1E05U06DPYR")
        self.assertEqual(len(clamps), 3)
        self.assertTrue(all(730 < y < 792 for y in clamps))
