"""Integrity checks that do not require a Git checkout or a supplier account."""
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from scripts import jlcpcb, order


class OrderTests(unittest.TestCase):
    def test_strip_only_plot_dates(self):
        def plot(date):
            out = io.BytesIO()
            with ZipFile(out, "w") as archive:
                jlcpcb.store_plot(archive, "part.gtl", b"%TF.CreationDate," + date +
                                  b"*%\nG04 Created by KiCad (PCBNEW 9) date " + date +
                                  b"*\nX1Y2D03*\nM02*\n")
                jlcpcb.store_plot(archive, "part.drl", b"M48\n; DRILL file {KiCad 9} date " +
                                  date + b"\n; #@! TF.CreationDate," + date + b"\nG05\nM30\n")
            return out.getvalue()

        a = plot(b"2026-01-01")
        self.assertEqual(a, plot(b"2026-12-29"))
        with ZipFile(io.BytesIO(a)) as archive:
            self.assertEqual(archive.read("part.gtl"), b"X1Y2D03*\nM02*\n")
            self.assertEqual(archive.read("part.drl"), b"M48\nG05\nM30\n")
        with self.assertRaises(ValueError):
            jlcpcb.check_profile(b"X1Y2D02*\nM02*")

    def test_spacing_on_both_faces(self):
        with TemporaryDirectory() as tmp:
            cpl = Path(tmp) / "CPL.csv"
            data = ("Designator,Layer,Mid X,Mid Y\nU1,Top,1mm,2mm\n"
                    "U2,Bottom,1mm,2mm\nU3,Top,1.3mm,2mm\n")
            cpl.write_text(data)
            self.assertEqual(order.spacing(cpl), {"min_same_face_mm": .3,
                             "opposite_below_0_2_mm": [["U1", "U2", 0.0]]})
            cpl.write_text(data.replace("1.3mm", "1.1mm"))
            with self.assertRaisesRegex(ValueError, "spacing"):
                order.spacing(cpl)

    def test_stale_commit_source_and_incomplete_output(self):
        with TemporaryDirectory() as tmp, patch.object(order, "source_commit", return_value="a"):
            root = Path(tmp) / "candidate"
            (root / "HOLD").mkdir(parents=True)
            source = Path(tmp) / "board"
            source.write_text("current")
            for name in order.OUTPUTS:
                (root / name).write_text("candidate")
            info = {"status": "HOLD", "source_commit": "a",
                    "inputs": {str(source): order.digest(source)}}
            (root / "HOLD/settings.json").write_text(json.dumps(info))
            (root / "SHA256SUMS").write_text(order.checksums(root))
            with patch.object(order, "INPUTS", [source]):
                order.verify(root)
                with patch.object(order, "source_commit", return_value="b"):
                    with self.assertRaisesRegex(ValueError, "Stale"):
                        order.verify(root)
                source.write_text("edited")
                with self.assertRaisesRegex(ValueError, "Stale"):
                    order.verify(root)
            bom = root / "HOLD/HOLD-BOM.csv"
            bom.write_text("out of date")
            with self.assertRaisesRegex(ValueError, "hash mismatch"):
                order.verify(root)
            bom.unlink()
            with self.assertRaisesRegex(ValueError, "Incomplete"):
                order.verify(root)
