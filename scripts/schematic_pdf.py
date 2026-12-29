"""Check the KiCad 9 plot and remove its build timestamp for Git and Pages."""
from pathlib import Path
import re
import subprocess
import sys


def check_pages(text):
    # KiCad can plot the drawing frames even if it failed to load a child sheet.
    markers = ("leo68k", "U187", "MC68030RC25", "MT16D832M-6", "SST39SF040-70-4C-PHE", "RP2354B", "STUSB4500QTR")
    pages = text.removesuffix("\f").split("\f")
    if len(pages) != len(markers):
        raise ValueError(f"Expected {len(markers)} schematic pages, found {len(pages)}")
    for number, (page, marker) in enumerate(zip(pages, markers), 1):
        if marker not in page:
            raise ValueError(f"Schematic page {number} is missing {marker}")


def without_timestamp(pdf):
    # Leave all object offsets intact, including the PDF cross-reference table.
    return re.sub(rb"(?m)^/CreationDate \(D:\d{14}\)$", lambda m: b" " * len(m[0]), pdf)


if __name__ == "__main__":
    path = Path(sys.argv[1])
    path.write_bytes(without_timestamp(path.read_bytes()))
    check_pages(subprocess.check_output(["pdftotext", str(path), "-"], encoding="utf-8"))
