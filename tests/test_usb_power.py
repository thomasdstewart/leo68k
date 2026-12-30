"""External PD supply. Host code exercises the same policy as the F401."""
from pathlib import Path
import subprocess
import tempfile
import unittest
from xml.etree import ElementTree

from scripts import jlcpcb as j
from scripts.power import budget


class PD(unittest.TestCase):
    def test_controller(self):
        with tempfile.TemporaryDirectory() as d:
            exe = Path(d) / "policy"
            subprocess.run(["cc", "-std=c11", "-Wall", "-Wextra", "-Werror",
                            "-Ifirmware/power", "tests/pd.c", "-o", exe], check=True)
            subprocess.run([exe], check=True)

    def test_simultaneous_data_cable(self):
        # A live data host has no positive path to a rail or the PD controller.
        tree = ElementTree.parse(j.REVIEW / "netlist.xml")
        vbus = tree.find(".//net[@name='/IO/VBUS']")
        self.assertEqual({(p.get("ref"), p.get("pin")) for p in vbus},
                         {*(("J4", p) for p in ("A4", "A9", "B4", "B9")), ("D3","1"), ("R45","2"), ("U5","2")})

    def test_wiring(self):
        rows = j.read(j.HW / "pd-wiring.csv")
        pins = [r for r in rows if r["to"].startswith("J1.")]
        self.assertEqual([r["to"] for r in pins], [f"J1.{n}" for n in range(1,11)])
        self.assertEqual([r["net"] for r in pins], "VCC GND VCC GND 3V3 GND AUX GND MR# GND".split())
        self.assertEqual([r["from"] for r in rows if r["from"].startswith("CTRL.PA")],
                         [f"CTRL.PA{n}" for n in range(8)])
        self.assertEqual([r["to"] for r in rows if r["to"].startswith("CTRL.PC")],
                         [f"CTRL.PC{n}" for n in range(6)])
        self.assertTrue(all(r["requirement"] for r in rows))

    def test_active_probe_loads(self):
        from sim.routed import loads, VIA_PF

        traces = j.routing()
        taps = {"CLK.0", "CPU_RESET#"}
        found = set()
        for net, _, _, pf, limit, *_ in loads(traces):
            if net in taps:
                self.assertLess(pf + 1, limit)
                found.add(net)
        self.assertEqual(found, taps)
        for net in ("BUS_OE#", "READ_OE#"):
            trace = traces[net]
            # One LVC input, reserve 10 pF plus the active head.
            self.assertLess(float(trace["trace_pF"]) + VIA_PF*int(trace["vias"]) + 11, 50)

    def test_reserve(self):
        allocation = 5.25*5.3 + 3.465*2.4
        for mhz in (16, 25):
            rails = budget(j.REVIEW / "netlist.xml", j.routing(), mhz)
            watts = sum((run+extra)*(.00525 if rail == "VCC" else .003465)
                        for rail, _, run, extra, *_ in rails)
            self.assertLess(watts, allocation)
        demand = (allocation+4)/.80+3
        self.assertLess(demand/16.5, 3.4)
        self.assertGreater(demand, 15*3)
        self.assertLess(demand, 18*4)
        self.assertGreater(.5*.096*(16**2 - 10**2), demand*.100)
        self.assertLess(21/9.9, 3.4)
        self.assertLess(4.1/.775*60/5400, .08)
        self.assertLess(3.465/.775*60/540, 1)
        self.assertLess(1.25/22, .08)
        # Catalogue spread alone cannot close the VCC tolerance.
        self.assertGreater(5.19*.815/.795, 5.25)
