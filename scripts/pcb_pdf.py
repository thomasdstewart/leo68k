"""Make the unencrypted PCB review PDFs from Poppler's pdfunite reproducible."""
from pathlib import Path
import re
import sys


def without_file_id(pdf):
    # pdfunite generates a fresh, optional /ID even for identical drawings.
    # Only edit its final trailer, after the cross-reference table. Literal
    # strings in the ID can contain binary data, escapes and newlines.
    body, marker, trailer = pdf.rpartition(b"\ntrailer")
    cleaned, count = re.subn(rb"/ID\s*\[.*\]\s*(?=/Root\b)", b"", trailer, flags=re.S)
    if not marker or count != 1:
        raise ValueError("Unexpected pdfunite trailer")
    return body + marker + cleaned


if __name__ == "__main__":
    path = Path(sys.argv[1])
    path.write_bytes(without_file_id(path.read_bytes()))
