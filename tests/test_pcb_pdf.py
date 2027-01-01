"""Check the routed copper and assembly PDFs without opening KiCad."""
import csv
from pathlib import Path
import re
import subprocess
import unittest

from scripts.pcb_pdf import without_file_id


class BoardPDFTests(unittest.TestCase):
    def test_only_the_trailer_id_changes(self):
        drawing = b"stream\n/ID [(drawing)] /Root\nendstream\nxref\ntrailer\r\n<</Size 9 "
        end = b"/Root 1 0 R >>\r\nstartxref\r\n123\r\n%%EOF"
        for identifier in (b"[(abc) (abc) ]", b"[(a\\)\nb) (a\\)\nb) ]", b"[<1234><1234>]"):
            pdf = drawing + b"/ID " + identifier + b" " + end
            self.assertEqual(without_file_id(pdf), drawing + end)
        with self.assertRaises(ValueError):
            without_file_id(drawing + end)

    def test_copper_layers(self):
        board = Path("build/review/board.pdf")
        text = subprocess.check_output(["pdftotext", board, "-"])
        self.assertEqual(text.count(b"\f"), 4)
        # Copper is vector graphics without searchable text. Render each layer
        # and catch repeated pages or plots containing only the board outline.
        images = set()
        for page in range(1, 5):
            image = subprocess.check_output(["pdftoppm", "-gray", "-scale-to", "320",
                                             "-singlefile", "-f", str(page), board])
            pixels = image.split(b"\n", 3)[-1]
            self.assertGreater(sum(pixel < 240 for pixel in pixels), len(pixels) * .05)
            images.add(pixels)
        self.assertEqual(len(images), 4)

    def test_assembly_sides(self):
        pdf = Path("build/review/layout/placement.pdf")
        text = subprocess.check_output(["pdftotext", pdf, "-"], encoding="utf-8")
        front, back = text.removesuffix("\f").split("\f")
        self.assertIn("FRONT", front)
        self.assertIn("BACK", back)
        self.assertIn("U117", front + back)
        self.assertIn("U143 CTRL", front)
        self.assertIn("74AHCT14", front)
        self.assertIn("U101 DRAM", back)
        self.assertIn("74AHCT273", back)
        # One revision in the assembly header and one on the silkscreen.
        self.assertEqual(front.count("REV E"), 2)
        self.assertIn("REV E", back)
        self.assertNotIn("REV D", text)
        self.assertIn("U300 PWR", front)
        self.assertIn("R317 390", back)
        self.assertIn("2027-01-01", front)
        self.assertNotIn("2027-01-01", back)

    def test_probe_references_in_assembly_pdf(self):
        layout = Path("build/review/layout")
        with (layout / "test-points.csv").open() as f:
            points = list(csv.DictReader(f))
        raw = subprocess.check_output(["pdftotext", "-raw", layout / "placement.pdf", "-"], text=True)
        for side, page in zip(("front", "back"), raw.removesuffix("\f").split("\f"), strict=True):
            # One tiny Fab identifier inside each pad and one legible silk label beside it.
            expected = [p["ref"] for p in points if p["side"] == side]
            self.assertCountEqual(re.findall(r"TP[0-9]+", page), expected * 2)

    def test_passive_references_in_assembly_pdf(self):
        layout = Path("build/review/layout")
        with (layout / "positions.csv").open() as f:
            parts = list(csv.DictReader(f))
        raw = subprocess.check_output(["pdftotext", "-raw", layout / "placement.pdf", "-"], text=True)
        for side, page in zip(("top", "bottom"), raw.removesuffix("\f").split("\f"), strict=True):
            # The SIP has only a silk identifier. Discretes also have a Fab identifier.
            expected = [p["Ref"] for p in parts if p["Side"] == side and re.fullmatch(r"[RC]\d+", p["Ref"])]
            packs = [p["Ref"] for p in parts if p["Side"] == side and p["Ref"].startswith("RN")]
            if side == "top":
                self.assertIn("R83-79 76-71", " ".join(page.split()))
                page = re.sub(r"R83-79\s+76-71", "", page)
                expected_silk = [r for r in expected if r not in
                                 {f"R{i}" for i in (*range(71, 77), *range(79, 84))}]
            else:
                expected_silk = expected
            self.assertCountEqual(re.findall(r"(?<![A-Z])(?:RN|R|C)\d+", page),
                                  expected + expected_silk + packs)

    def test_schematic_logo_on_root_sheet(self):
        images = subprocess.check_output(
            ["pdfimages", "-f", "1", "-l", "1", "-list", "build/review/schematic.pdf"],
            encoding="utf-8")
        self.assertRegex(images, r"\bimage\s+1588\s+1588\s+rgb\b")
