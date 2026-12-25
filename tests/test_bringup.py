"""Rebuild Step 12 evidence in CI and check the recorded CPU and timing traces."""
import csv
import hashlib
import json
import unittest

from sim.bringup import BASE, OUT, suite


def rows(name):
    with (OUT / f"{name}.csv").open() as f:
        return list(csv.DictReader(f))


class BringupTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        suite()
        cls.results = json.loads((OUT / "assertions.json").read_text())
        cls.boot = rows("none")

    def test_boot_path(self):
        self.assertTrue(self.results["complete"])
        digest = hashlib.sha256(BASE.with_suffix(".bin").read_bytes()).hexdigest()
        self.assertEqual(self.results["rom_sha256"], digest)
        self.assertEqual(self.results["boot"], {
            "pc": 0x1026, "latch": [1, 3], "bytes_per_pass": 32 * 1024**2, "passes": 2,
        })
        fetch = self.boot[:12]
        self.assertEqual([int(r["address"], 16) for r in fetch],
                         list(range(8)) + list(range(0xF0000008, 0xF000000C)))
        self.assertEqual("".join(r["value"] for r in fetch), "02000000F00000084E714E71")
        self.assertEqual([r["event"] for r in self.boot[12:14]], ["latch", "write"])
        self.assertEqual([r["value"] for r in self.boot if r["event"] == "readback"],
                         ["55AA55AA", "AA55AA55"])
        self.assertEqual([r["event"] for r in self.boot[-4:]],
                         ["ram_test", "execute", "latch", "passed"])
        self.assertEqual(self.boot[-3]["address"], "00001000")
        self.assertEqual(self.boot[-2]["detail"], "ROM_OFF=1 LED=1")

    def test_physical_lanes(self):
        writes = [r for r in self.boot if r["event"] == "write" and r["bytes"] == "1"]
        self.assertEqual(len(writes), 8)
        for i, row in enumerate(writes):
            bank, offset = divmod(i, 4)
            self.assertEqual(int(row["address"], 16), (bank << 24) + offset)
            self.assertEqual(row["value"], ("12", "34", "56", "78")[offset])
            self.assertIn(f"RAS#={'A5'[bank]} CAS#={'7BDE'[offset]}", row["detail"])

    def test_fault_groups(self):
        names = ["bank0-cas3", "bank0-cas2", "bank0-cas1", "bank0-cas0",
                 "bank1-cas3", "bank1-cas2", "bank1-cas1", "bank1-cas0", "alias", "upper-page"]
        for count, name in enumerate(names, 1):
            with self.subTest(fault=name):
                trace = rows(name)
                self.assertEqual(self.results["faults"][name], count)
                self.assertEqual([r["value"] for r in trace if r["event"] == "latch"],
                                 ["01"] + ["03", "01"] * count)
                self.assertEqual([r["event"] for r in trace[-2:]], ["repeat", "fail"])
                self.assertFalse(any(r["event"] == "ram_test" for r in trace))

    def test_timed_stall(self):
        for speed in ("16", "25"):
            with self.subTest(mhz=speed):
                result = self.results["timing"][speed]
                cycles = rows(speed + "MHz")
                self.assertEqual(len(cycles), 35)
                self.assertEqual(result["cycles"], len(cycles))
                self.assertEqual([r["case"] for r in cycles[-3:]], ["execute", "led", "timeout"])
                stall = cycles[-1]
                self.assertEqual(stall["address"], "E0000000")
                refresh, = result["stall_refresh_ns"]
                self.assertLess(float(stall["start_ns"]), refresh)
                self.assertLess(refresh, float(stall["end_ns"]))
                self.assertTrue(all(v >= 0 for v in result["margins"].values()))
                self.assertEqual(result["margins"]["Refresh interval"], 15625 - 128000 / int(speed))
                wave = (OUT / f"{speed}MHz.vcd").read_text()
                for pin in ("REF_R_n", "IO_REQ", "DSACK0_n", "BERR_n", "LED"):
                    self.assertIn(f" {pin} $end", wave)
