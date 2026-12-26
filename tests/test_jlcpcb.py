"""Exercise the review exports against the actual KiCad BOM and placements."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from scripts import jlcpcb as j


class ReviewTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.dest = Path(temp.name)
        self.catalog = j.read(j.HW / "jlcpcb.csv")
        self.bom = j.read(j.REVIEW / "bom.csv")
        self.pos = j.read(j.LAYOUT / "positions.csv")

    def export(self):
        return j.assembly(self.dest, self.catalog, self.bom, self.pos)

    def test_population(self):
        counts = self.export()
        self.assertEqual(counts["probe_pads"], 98)
        self.assertEqual(counts["sides"], {"Top": 144, "Bottom": 163})
        manual = j.read(self.dest / "manual.csv")
        hand = [ref for row in manual for ref in row["refs"].split(", ")]
        self.assertEqual(len(hand), 28)
        self.assertTrue({"J2", "U1", "U3", "RN18", "J8"} <= set(hand))
        sockets = {r["ref"]: r for r in j.read(self.dest / "sockets.csv")}
        self.assertEqual(set(sockets), {"U1", "J2", "U3"})
        self.assertEqual(sockets["U3"]["lcsc"], "C72122")
        self.assertFalse(next(r for r in manual if r["refs"] == "U3")["lcsc"])
        bom = j.read(self.dest / "HOLD-BOM.csv")
        self.assertEqual(len(bom), len({row["Comment"] for row in bom}))
        self.assertTrue(all(len(row["Designator"].split(", ")) <= 200 for row in bom))
        cpl = j.read(self.dest / "HOLD-CPL.csv")
        placements = {p["Ref"]: p for p in self.pos}
        refs = [ref for row in bom for ref in row["Designator"].split(", ")]
        self.assertCountEqual(refs + hand, placements.keys())
        self.assertCountEqual(refs, [row["Designator"] for row in cpl])
        for row in cpl:
            pos = placements[row["Designator"]]
            self.assertEqual(row["Layer"].lower(), pos["Side"])
            for axis in "XY":
                self.assertEqual(row["Mid " + axis], pos["Pos" + axis] + "mm")
            self.assertEqual(float(row["Rotation"]), float(pos["Rot"]) % 360)

    def test_no_silent_substitutions(self):
        self.export()
        rows = j.read(self.dest / "sourcing.csv")
        ic = {p["value"]: p for p in rows if p["value"].startswith("SN74")}
        for value, p in ic.items():
            self.assertEqual(p["mpn"], value + ("R" if value.endswith("DBV") else ""))
        self.assertEqual(ic["SN74AHCT02PWR"]["lcsc"], "")
        self.assertEqual(ic["SN74AHCT273PWR"]["status"], "short")
        self.assertEqual(sum(int(p["qty"]) for p in rows if not p["lcsc"]), 23)
        for p in rows:
            self.assertTrue(p["url"].startswith("https://jlcpcb.com/"))

    def test_reject_population_drift(self):
        for edit in ({"Side": "unknown"}, {"Val": "other"}, {"PosX": "nan"}):
            with self.subTest(edit=edit), self.assertRaises((ValueError, KeyError)):
                j.assembly(self.dest, self.catalog, self.bom, [dict(self.pos[0], **edit), *self.pos[1:]])
        self.pos.append(self.pos[0])
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            self.export()
        self.pos = self.pos[:-2]
        with self.assertRaisesRegex(ValueError, "Unreconciled"):
            self.export()

    def test_routed_load_replaces_early_allowance(self):
        excess = j.routed_loads(self.dest)
        rows = {r["net"]: r for r in j.read(self.dest / "loads.csv")}
        self.assertEqual(excess, [])
        for net, pin_pf in (("CIIN#", 40), ("D25", 46), ("WE#", 127)):
            row = rows[net]
            estimate = pin_pf + float(row["mm"]) * .12 + .30 * int(row["vias"])
            self.assertAlmostEqual(float(row["estimated_pF"]), estimate, delta=.0006)
            self.assertGreater(float(row["margin_pF"]), 0)

    def test_sensitivity(self):
        from sim.routed import delay_increment
        self.assertEqual(delay_increment("CIIN#", 50, True), 0)
        self.assertAlmostEqual(delay_increment("CIIN#", 52, True), 2.4)
        self.assertAlmostEqual(delay_increment("CIIN#", 52, False), .12)
        self.assertAlmostEqual(delay_increment("Q0", 58, True), 4.45)
        # ACT244 has its own load-dependent gate model.
        self.assertEqual(delay_increment("WE#", 132, True), 0)
        traces = j.routing()
        self.assertEqual(j.sweep(traces, self.dest), [])
        results = j.read(self.dest / "routed-timing.csv")
        self.assertEqual(len(results), 12)
        self.assertEqual({row["MHz"] for row in results}, {"16", "25"})
        traces["CIIN#"]["trace_pF"] = "60"
        self.assertTrue(j.sweep(traces, self.dest))
