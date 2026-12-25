"""Verify citations offline. No network access during checks."""
from hashlib import sha256
from pathlib import Path
import re
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from io import BytesIO

from scripts.fetch_ti import fetch

LIB = Path("datasheets")


class DatasheetTests(unittest.TestCase):
    def test_references(self):
        archive = {name: digest for digest, name in
                   (row.split() for row in (LIB / "SHA256SUMS").read_text().splitlines())}
        self.assertEqual(set(archive), {p.relative_to(LIB).as_posix() for p in LIB.rglob("*")
                                        if p.suffix in {".pdf", ".htm", ".gif"}})
        self.assertEqual(len(archive), len(set(archive.values())))
        for name, digest in archive.items():
            data = (LIB / name).read_bytes()
            self.assertEqual(sha256(data).hexdigest(), digest, name)
            if name.endswith(".pdf"):
                self.assertTrue(data.startswith(b"%PDF-"), name)
                self.assertIn(name, (LIB / "README.md").read_text())
        simm = (LIB / "simm/mt16d832.htm").read_text()
        for image in re.findall(r'<img src="([^"]+)"', simm):
            self.assertIn("simm/" + image, archive)

    def test_ti_citations(self):
        files = (LIB / "ti.sha256").read_text().splitlines()
        for line in files:
            self.assertRegex(line, r"^[0-9a-f]{64}  [a-z0-9]+\.pdf$")
        names = {line.split()[1] for line in files}
        self.assertEqual(len(files), len(names))
        for page in Path("docs").glob("*.md"):
            for name in re.findall(r"ti\.com/lit/ds/symlink/([a-z0-9]+\.pdf)", page.read_text()):
                self.assertIn(name, names, page)

    def test_download_integrity(self):
        data = b"%PDF-1.4\n"
        digest = sha256(data).hexdigest()
        with TemporaryDirectory() as d, patch("scripts.fetch_ti.urlopen") as download:
            folder = Path(d)
            download.return_value = BytesIO(b"Not found")
            with self.assertRaises(ValueError):
                fetch("test.pdf", digest, folder)
            self.assertFalse((folder / "test.pdf").exists())
            download.return_value = BytesIO(data)
            fetch("test.pdf", digest, folder)
            fetch("test.pdf", digest, folder)
            self.assertEqual(download.call_count, 2)
            with self.assertRaises(ValueError):
                fetch("test.pdf", "0" * 64, folder)
            self.assertEqual((folder / "test.pdf").read_bytes(), data)
