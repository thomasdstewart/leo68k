"""Exercise the review exports against the actual KiCad BOM and placements."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from scripts import jlcpcb as j
from scripts.candidate import response


class StepResponseTests(unittest.TestCase):
    def test_damping(self):
        # L = 10 nH, C = 25 pF, critical resistance = 40 ohms.
        under, critical, over = (response(200, 25, r) for r in (20, 40, 80))
        self.assertAlmostEqual(under[0], 16.303, places=3)
        self.assertEqual(critical[0], 0)
        self.assertAlmostEqual(critical[1], 1.679, places=3)
        self.assertEqual(over[0], 0)
        self.assertLess(under[1], critical[1])
        self.assertLess(critical[1], over[1])
        self.assertLess(over[1], response(200, 50, 80)[1])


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

    def test_probe_plot(self):
        points = [{"ref": "TP22", "side": "front"}, {"ref": "TP104", "side": "back"}]
        plot = "%TO.C,TP104*%\nX231208000Y-163756000D03*\n%TD*%"
        j.check_probe_plot(plot, "Soldermask,Bot", points)
        j.check_probe_plot(plot, "Legend,Bot", points)
        for layer in ("Soldermask,Top", "Paste,Bot", "Legend,Top"):
            with self.assertRaises(ValueError):
                j.check_probe_plot(plot, layer, points)

    def test_population(self):
        counts = self.export()
        self.assertEqual(counts["probe_pads"], 98)
        self.assertEqual(counts["sides"], {"Top": 167, "Bottom": 180})
        manual = j.read(self.dest / "manual.csv")
        hand = [ref for row in manual for ref in row["refs"].split(", ")]
        self.assertEqual(len(hand), 30)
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

    def test_pickup_check_rejects_rotated_part(self):
        import pcbnew
        self.export()
        board = pcbnew.LoadBoard(str(j.PCB))
        self.assertEqual(j.check_pickups(board, self.dest), 347)
        path = self.dest / "HOLD-CPL.csv"
        rows = j.read(path)
        row = next(r for r in rows if r["Designator"] == "U101")
        row["Rotation"] = "180"
        j.write(path, rows[0].keys(), (r.values() for r in rows))
        with self.assertRaisesRegex(ValueError, "U101"):
            j.check_pickups(board, self.dest)

    def test_no_silent_substitutions(self):
        self.export()
        rows = j.read(self.dest / "sourcing.csv")
        ic = {p["value"]: p for p in rows if p["value"].startswith("SN74")}
        for value, p in ic.items():
            self.assertEqual(p["mpn"], value + ("R" if value.endswith("DBV") else ""))
        self.assertEqual(ic["SN74AHCT02PWR"]["lcsc"], "C87964")
        self.assertEqual(ic["SN74AHCT02PWR"]["status"], "unverified")
        self.assertEqual(ic["SN74AHCT273PWR"]["status"], "short")
        self.assertEqual(sum(int(p["qty"]) for p in rows if not p["lcsc"]), 12)
        for p in rows:
            if p["refs"] == "J1":
                self.assertEqual((p["mpn"], p["lcsc"], p["fit"]), ("LEO-PD-01", "", "hand"))
            else:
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

    def test_lot_and_inductor_controls(self):
        self.export()
        bom = {r["Designator"]: r for r in j.read(self.dest / "HOLD-BOM.csv")}
        self.assertIn("A3+", bom["U4"]["Comment"])
        self.assertEqual(bom["U4"]["LCSC Part #"], "")
        self.assertEqual(bom["L1"]["Comment"], "AOTA-B201610S3R3-101-T")
        self.assertEqual(bom["L1"]["LCSC Part #"], "C42411119")
        next(p for p in self.catalog if p["value"] == "RP2354B")["mpn"] = "RP2350B"
        with self.assertRaisesRegex(ValueError, "stacked flash"):
            self.export()

    def test_exact_quote_and_accessories(self):
        counts = self.export()
        self.assertEqual(counts["smt_quote"], 38)
        self.assertEqual(counts["smt_unmatched"], 8)
        quotes = j.read(self.dest / "HOLD-quote.csv")
        self.assertEqual({q["mpn"]: q["lcsc"] for q in quotes}, {
            "SN74AHCT02PWR": "C87964", "SN74AHCT164PWR": "", "SN74AHCT32PWR": "C129435",
            "SN74AHCT273PWR": "C7625", "SN74AS02DR": "C2878609", "SN74AS10DR": "C2871154",
            "SN74AHCT74PWR": "C141308", "CD74HCT221M96": "", "2N7002": "C8545", "RP2354B": "C39843328",
            "SN74AS27D": "", "SN74F08DR": "C2878688", "SN74F260DR": "C2869710"})
        for q in quotes:
            self.assertEqual(int(q["qty"]), len(q["refs"].split(", ")))
            if q["mpn"] == "RP2354B":
                self.assertEqual(q["refs"], "U4")
                self.assertIn("A3+", q["status"])
                continue
            if q["mpn"] == "2N7002":
                self.assertEqual(q["quote_url"], "https://jlcpcb.com/partdetail/C8545")
                continue
            self.assertTrue(q["quote_url"].endswith("/part-details/" + q["mpn"]))
        self.assertCountEqual([ref for q in quotes for ref in q["refs"].split(", ")],
                              [ref for row in j.read(self.dest / "sourcing.csv")
                               if row["fit"] == "smt" and row["status"] != "candidate"
                               for ref in row["refs"].split(", ")])
        extra = j.read(self.dest / "build-list.csv")
        self.assertEqual({i for r in extra for i in r["interface"].split()},
                         {"PCB", "U1", "U3", "JP1", "JP2", "JP3", "JP4", "J1", "J3", "J4", "J5", "J6", "J7", "J8"})
        self.assertTrue(all(int(r["quantity"]) > 0 and r["acceptance"] for r in extra))

    def test_fitted_indicator_and_esd_totals(self):
        self.assertEqual(self.export()["smt"], 347)
        rows = j.read(self.dest / "HOLD-BOM.csv")
        counts = {r["LCSC Part #"]: len(r["Designator"].split(", ")) for r in rows}
        self.assertEqual([counts[c] for c in ("C2286", "C21190", "C23162", "C436349")],
                         [4, 8, 9, 3])

    def test_shortage_across_shared_order_code(self):
        for row in self.catalog:
            if row["lcsc"] == "C21190":
                row["snapshot_qty"] = "3"
        self.assertEqual(self.export()["smt_quote"], 46)
