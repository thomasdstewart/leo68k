"""Exercise the review exports against the actual KiCad BOM and placements."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import board_fixture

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
        self.assertEqual(counts["sides"], {"Top": 289, "Bottom": 186})
        manual = j.read(self.dest / "manual.csv")
        hand = [ref for row in manual for ref in row["refs"].split(", ")]
        self.assertEqual(len(hand), 3)
        self.assertTrue({"J2", "U1", "U3"} == set(hand))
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
        self.assertCountEqual(refs + ["J1", "J10"] + sorted(set(hand) - {"U3"}), placements.keys())
        self.assertCountEqual(refs, [row["Designator"] for row in cpl])
        for row in cpl:
            pos = placements[row["Designator"]]
            self.assertEqual(row["Layer"].lower(), pos["Side"])
            if row["Designator"] not in {"U3", "J3", "J6", "J7", "J8"} and not row["Designator"].startswith(("JP", "RN")):
                for axis in "XY":
                    self.assertEqual(row["Mid " + axis], pos["Pos" + axis] + "mm")
            self.assertEqual(float(row["Rotation"]), float(pos["Rot"]) % 360)

    def test_pickup_check_rejects_rotated_part(self):
        import pcbnew
        self.export()
        board = board_fixture.board()
        self.assertEqual(j.check_pickups(board, self.dest), 475)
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
        self.assertEqual(ic["SN74AHCT02PWR"]["status"], "preorder")
        self.assertEqual(ic["SN74AHCT273PWR"]["status"], "stock")
        self.assertEqual(sum(int(p["qty"]) for p in rows if not p["lcsc"]), 27)
        for p in rows:
            if not p["mpn"]:
                self.assertEqual((p["status"], p["lcsc"], p["fit"]), ("select and quote", "", "smt"))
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
        self.assertEqual(counts["quote"], 55)
        self.assertEqual(counts["sourcing"], {"stock": 420, "preorder": 30, "select and quote": 15,
                         "customer supply": 9, "HOLD for A3+ stepping evidence": 1})
        self.assertEqual((counts["manual"], counts["tht"], counts["dnp"]), (2, 27, 0))
        quotes = j.read(self.dest / "HOLD-quote.csv")
        self.assertEqual({q["mpn"]: q["lcsc"] for q in quotes}, {
            "TLV9024PWR": "", "REF3425IDBVR": "",
            "CRCW020162R0FKED": "C2116017", "RC0201FR-0768RL": "C138127",
            "CRCW020175R0FKEE": "C2114195",
            "SN74AHCT02PWR": "C87964", "SN74AHCT164PWR": "", "SN74AHCT14PWR": "C7481",
            "SN74AS32DR": "C2865152", "SN74AS02DR": "C2878609", "SN74AS10DR": "C2871154",
            "SN74AHCT74PWR": "C141308", "": "",
            "IHLP1212BZER1R0M11": "C553992", "RT0603BRD07133KL": "C861111",
            "RT0603BRD071K24L": "C861194", "RP2354B": "C39843328",
            "SN74AS27D": "", "SN74LVC1G17DBVR": "C7836", "SN74F260DR": "C2869710"})
        for q in quotes:
            self.assertEqual(int(q["qty"]), len(q["refs"].split(", ")))
            if q["lcsc"]:
                self.assertEqual(q["quote_url"], "https://jlcpcb.com/partdetail/" + q["lcsc"])
            elif q["mpn"]:
                self.assertTrue(q["quote_url"].endswith("/part-details/" + q["mpn"]))
        self.assertEqual(quotes, [r for r in j.read(self.dest / "purchasing.csv")
                                  if r["status"] != "stock"])
        extra = j.read(self.dest / "build-list.csv")
        self.assertEqual({i for r in extra for i in r["interface"].split()},
                         {"PCB", "U1", "U3", "JP1", "JP2", "JP3", "JP4", "J9", "J10", "J3", "J4", "J5", "J6", "J7", "J8"})
        self.assertTrue(all(int(r["quantity"]) > 0 and r["acceptance"] for r in extra))

    def test_fitted_indicator_and_esd_totals(self):
        self.assertEqual(self.export()["smt"], 448)
        rows = j.read(self.dest / "HOLD-BOM.csv")
        counts = {r["LCSC Part #"]: len(r["Designator"].split(", ")) for r in rows}
        self.assertEqual([counts[c] for c in ("C2286", "C21190", "C23162", "C436349")],
                         [4, 8, 9, 3])

    def test_shortage_across_shared_order_code(self):
        for row in self.catalog:
            if row["lcsc"] == "C21190":
                row["snapshot_qty"] = "3"
        self.assertEqual(self.export()["quote"], 63)

    def test_parts_table_and_supply_identity(self):
        self.export()
        markdown = Path("README.md").read_text()
        self.assertEqual(j.parts_links(markdown, self.catalog), markdown)
        rows = j.read(self.dest / "purchasing.csv")
        self.assertEqual(sum(int(r["qty"]) for r in rows), 475)
        by_ref = {ref: r for r in rows for ref in r["refs"].split(", ")}
        self.assertEqual(by_ref["U117"]["refs"], "U117, U118")
        self.assertEqual(by_ref["U118"]["lcsc"], "C6930")
        self.assertEqual(by_ref["U204"]["lcsc"], "C2863859")
        self.assertEqual(by_ref["U147"]["refs"], "U147, U181, U183, U208")
        self.assertEqual(by_ref["U147"]["target"], "22")
        self.assertEqual(by_ref["U3"]["mpn"], "DS1009-32AT1WX-0A2")
        self.assertEqual(by_ref["U3"]["lcsc"], "C72122")
        for r in rows:
            self.assertEqual(int(r["installed"]), 5 * int(r["qty"]))
            if not r["mpn"]:
                self.assertEqual((r["status"], r["target"]), ("select and quote", ""))
                continue
            self.assertGreaterEqual(int(r["target"]), int(r["installed"]) + int(r["loss"]))
        for row in j.read(self.dest / "HOLD-BOM.csv"):
            for ref in row["Designator"].split(", "):
                expected = by_ref[ref]
                self.assertEqual(row["LCSC Part #"], "" if ref == "U4" else expected["lcsc"])
                self.assertTrue(row["Comment"].startswith(expected["mpn"]))
        for ref, x, y in (("RN1", 212, -123), ("J7", 237.35, -44), ("U3", 79.62, -107.05)):
            cpl = next(r for r in j.read(self.dest / "HOLD-CPL.csv") if r["Designator"] == ref)
            self.assertEqual((cpl["Mid X"], cpl["Mid Y"]), (f"{x:.6f}mm", f"{y:.6f}mm"))

    def test_reject_broken_catalogue(self):
        part = next(p for p in self.catalog if p["lcsc"] == "C6930")
        for key, value in (("lcsc", ""), ("url", "https://jlcpcb.com/partdetail/C1"),
                           ("mode", "manualWeld")):
            saved, part[key] = part[key], value
            with self.assertRaises(ValueError):
                self.export()
            part[key] = saved

    def test_supplier_columns(self):
        self.export()
        j.check_materials(self.dest)
        path = self.dest / "HOLD-BOM.csv"
        for field, value in (("Quantity", "2"), ("MPN", "RP2354B"),
                             ("LCSC Part #", "C39843328"), ("Type", "THT")):
            rows = j.read(path)
            item = next(row for row in rows if row["Designator"] == "U4")
            saved = dict(item)
            item[field] = value
            j.write(path, rows[0], (row.values() for row in rows))
            with self.assertRaises(ValueError):
                j.check_materials(self.dest)
            item.update(saved)
            j.write(path, rows[0], (row.values() for row in rows))
