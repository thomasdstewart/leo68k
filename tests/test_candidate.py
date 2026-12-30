"""A clean and an incremental build must select the same review files."""
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from scripts.candidate import check_review_files


class CandidateFiles(unittest.TestCase):
    def test_only_current_board_review(self):
        with TemporaryDirectory() as work:
            folder = Path(work)
            current = folder / 'power-budget.csv'
            retired = folder / 'pd-wiring.csv'
            manifest = folder / 'SHA256SUMS'
            current.write_bytes(b'D')
            retired.write_bytes(b'C')
            manifest.write_text(f"{sha256(b'D').hexdigest()}  {current.name}\n")
            check_review_files([manifest, current], folder)
            with self.assertRaisesRegex(ValueError, 'pd-wiring'):
                check_review_files([manifest, current, retired], folder)
            current.write_bytes(b'changed')
            with self.assertRaisesRegex(ValueError, 'power-budget'):
                check_review_files([current], folder)
