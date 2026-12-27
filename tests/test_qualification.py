"""Reconcile purchased grades with the electrical screen and the orderable TI appendix."""
import unittest
from scripts import jlcpcb as j
from scripts.qualification import screen, ti_order, ti_part


class QualificationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = {r["value"]: r for r in j.read(j.HW / "jlcpcb.csv")}
        cls.parts = {p["Refs"]: cls.catalog[p["Value"]]["mpn"]
                     for p in j.read(j.REVIEW / "bom.csv") if not p["Refs"].startswith("TP")}
        cls.bounds = {(ref, unit, condition): (lo, hi)
                      for ref, unit, lo, hi, condition in screen(j.routing()["XO"])}

    def test_exact_ti_package(self):
        part = self.catalog["CDCV304PW"]
        self.assertEqual((ti_part(part), part["mpn"], part["lcsc"]),
                         ("CDCV304", "CDCV304PWR", "C105237"))
        entry = " CDCV304PWR   Active Production TSSOP (PW) | 8  2000 | LARGE T&R Yes"
        self.assertEqual(ti_order(part, ["", entry])[0], 2)
        for old, new in (("PWR", "PWRG4"), ("Active", "Obsolete"), ("(PW)", "(D)"), ("8", "14")):
            with self.subTest(new=new), self.assertRaises(ValueError):
                ti_order(part, [entry.replace(old, new)])
        self.assertEqual(sum(bool(ti_part(p)) for p in self.catalog.values()), 38)

    def test_clock_and_crystal(self):
        self.assertEqual(self.parts["X1"], "ASEDV-16.000MHZ-LR-T")
        self.assertEqual(self.parts["Y1"], "ABM8-272-T3")
        self.assertEqual({self.parts[r] for r in ("C43", "C44")}, {"CL10C150JB8NNNC"})
        for (ref, unit, _), (lo, hi) in self.bounds.items():
            if ref == "X1":
                low, high = {"phase ns": (19, 61), "period ns": (40, 80),
                             "estimated pF": (3, 15)}[unit]
                self.assertGreater(lo, low)
                self.assertLess(hi, high)
            elif ref == "Y1":
                self.assertEqual((lo, hi), (9.625, 10.375))

    def test_reject_unscreened_supply_parts(self):
        self.assertEqual((self.parts["R1"], self.parts["R2"]),
                         ("RT0603BRD0732K4L", "RT0603BRD0710KL"))
        falling, rising = self.bounds["R1 R2", "trip V", "+/-2125 ppm each"]
        self.assertAlmostEqual(falling, 4.80836, places=5)
        self.assertAlmostEqual(rising, 4.98480, places=5)
        self.assertEqual({self.parts[r] for r in ("C26", "C28", "C41")},
                         {"CC0805KKX7R8BB475"})
        self.assertEqual(self.parts["C27"], "CC0805KKX7R7BB106")
        self.assertGreater(self.bounds["C27", "temperature screen uF", "at least 4.7 uF"][0], 4.7)
        self.assertEqual({self.parts[r] for r in ("D1", "D2", "D3")}, {"TPD1E05U06DPYR"})
        lo, hi = self.bounds["C26", "temperature screen uF", "3.76 to 5.64 uF"]
        self.assertLess(lo, 3.76)
        self.assertGreater(hi, 5.64)
        self.assertEqual(self.parts["L1"], "AOTA-B201610S3R3-101-T")
        self.assertEqual(self.catalog["RP2354B"]["lcsc"], "C39843328")

    def test_indicator_rail_allowance(self):
        _, high = self.bounds["14D", "extra LED mA", "Vf and VOL zero"]
        self.assertGreater(high, 18.16)
        self.assertLess(high, 18.2)
