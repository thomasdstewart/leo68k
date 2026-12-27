"""Verify what KiCad actually exported, independently of the drawing code."""

from collections import Counter, defaultdict
import csv
from pathlib import Path
import unittest
from xml.etree import ElementTree

from test_parts import pin_rows, numbered_pins


class SchematicTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        xml = ElementTree.parse("build/review/netlist.xml")
        cls.parts = {p.get("ref"): p for p in xml.findall("./components/comp")}
        cls.pads = defaultdict(dict)
        cls.names = defaultdict(dict)
        cls.members = defaultdict(set)
        cls.nets = xml.findall("./nets/net")
        for group in cls.nets:
            net = group.get("name").split("/")[-1]
            for node in group:
                ref, pin = node.get("ref"), node.get("pin")
                cls.pads[ref][pin] = "NC" if net.startswith("unconnected-") else net
                cls.members[net].add((ref, pin))
                cls.names[ref][pin] = node.get("pinfunction")

    def check_pins(self, ref, expected):
        if isinstance(expected, str):
            expected = expected.split()
        if not isinstance(expected, dict):
            expected = dict(enumerate(expected, 1))
        self.assertEqual(self.pads[ref], {str(k): v for k, v in expected.items()}, ref)

    def test_population_and_isolation(self):
        with Path("build/review/bom.csv").open() as f:
            bom = list(csv.DictReader(f))
        self.assertEqual(len(bom), 444)
        self.assertCountEqual([row["Refs"] for row in bom], self.parts)
        self.assertEqual(set(self.parts), set(self.pads))
        for row in bom:
            self.assertEqual(row["Value"], self.parts[row["Refs"]].findtext("value"))
        self.assertEqual(len(self.nets), len(self.members), "duplicate local names can mask split nets")
        self.assertEqual(sum(map(len, self.nets)), sum(map(len, self.pads.values())))
        for group in self.nets:
            name = group.get("name")
            if name.startswith("unconnected-"):
                self.assertEqual(len(group), 1)
                self.assertIn("no_connect", group[0].get("pintype"))
            else:
                self.assertGreaterEqual(len(group), 2, name)
                self.assertFalse(any("no_connect" in n.get("pintype") for n in group), name)
                self.assertLessEqual(
                    sum(n.get("pintype") in ("output", "power_out") for n in group), 1, name
                )

    def test_gate_list_and_bypass(self):
        counted = Counter()
        for filename, sheet in (
            ("dram", "DRAM"),
            ("refresh", "Control"),
            ("local", "Control"),
            ("interface", "IO"),
        ):
            with Path(f"spec/{filename}.csv").open() as stream:
                rows = csv.reader(stream)
                next(rows)
                for ref, part, *pins in rows:
                    while not pins[-1]:
                        pins.pop()
                    counted[filename] += 1
                    self.assertEqual(self.parts[ref].findtext("value"), part)
                    self.assertEqual(self.parts[ref].find("sheetpath").get("names"), f"/{sheet}/")
                    # CLK is the one logical net split across four physical outputs.
                    actual = {p: ("CLK" if n.startswith("CLK.") else n) for p, n in self.pads[ref].items()}
                    self.assertEqual(actual, {str(i): n for i, n in enumerate(pins, 1)}, ref)
                    rail = "3V3" if "LVC" in part else "VCC"
                    self.assertEqual(pins[-1], rail)
                    cap = "C" + ref[1:]
                    self.check_pins(cap, [rail, "GND"])
                    self.assertEqual(self.parts[cap].findtext("value"), "100n")
        self.assertEqual(counted, dict(dram=28, refresh=14, local=45, interface=12))

    def test_clock_branches(self):
        self.check_pins("X1", "AUX GND XO AUX")
        self.check_pins("U2", "XO AUX CLK.0 GND CLK.1 AUX CLK.2 CLK.3")
        for i, loads in enumerate(
            (
                "U1.E1 U188.1 U188.13",
                "U101.11 U102.11 U129.2 U130.2",
                "U134.11 U135.11 U136.11 U144.11",
                "U171.11 U172.2 U173.2 U177.11 U179.11",
            )
        ):
            expected = {tuple(p.split(".")) for p in loads.split()}
            expected.update({("U2", "3578"[i]), (f"TP{21+i}", "1")})
            self.assertEqual(self.members[f"CLK.{i}"], expected)
        self.assertNotIn("CLK", self.members)

    def test_cpu_bottom_view(self):
        table = {
            row + str(i): s for row, *pins in pin_rows("RC") for i, s in enumerate(pins, 1) if s != "-"
        }
        self.assertEqual(self.names["U1"], table)
        mapping = {
            s: s + "#"
            for s in (
                "AS DS CIIN CIOUT DSACK0 DSACK1 HALT BERR AVEC BR BGACK "
                "STERM CDIS MMUDIS CBACK IPL0 IPL1 IPL2"
            ).split()
        }
        mapping.update(dict.fromkeys("DBEN ECS OCS RMC BG REFILL STATUS CBREQ IPEND".split(), "NC"))
        mapping.update({"R/W": "RW", "RESET": "CPU_RESET#", "CLK": "CLK.0", "SIZ0": "S0", "SIZ1": "S1"})
        self.check_pins("U1", {p: mapping.get(s, s) for p, s in table.items()})
        for i in range(10, 20):
            self.check_pins(f"C{i}", "VCC GND")
        for i, net in enumerate(
            "BR# BGACK# STERM# CBACK# CDIS# MMUDIS# IPL0# IPL2# IPL1# AS# DS# CIOUT#".split(), 10
        ):
            self.check_pins(f"R{i}", ["VCC", net])

    def test_module_and_socket(self):
        for ref, label, width in [("J2", "SIMM", 12), ("U3", "PH", 8)]:
            table = numbered_pins(label, width)
            self.assertEqual(self.names[ref], {str(k): v for k, v in table.items()})
            mapping = {"VSS": "GND", "VDD": "VCC"}
            if ref == "J2":
                mapping.update({f"A{i}": f"MA{i}" for i in range(11)})
                mapping.update({f"PRD{i}": "NC" for i in range(1, 5)})
            else:
                mapping.update({"CE#": "FLASH#", "OE#": "FLASH#", "WE#": "VCC"})
                mapping.update({f"DQ{i}": f"FD{i}" for i in range(8)})
            self.check_pins(ref, {pin: mapping.get(s, s) for pin, s in table.items()})
        for i in range(8):
            self.assertEqual(
                self.members[f"FD{i}"],
                {("U3", str(13 + i + (i >= 3))), ("U182", str(i + 2)), ("RN14", str(i + 2))}
                | ({("TP94", "1")} if i == 0 else set()),
            )

    def test_rp_and_supply_network(self):
        pins = {p: "3V3" for p in (5, 15, 24, 29, 41, 50, 59, 60, 64, 68, 69, 76)}
        pins.update({p: "1V1" for p in (10, 32, 51, 65)})
        pins.update(
            {
                30: "XIN",
                31: "XOUT",
                33: "SWCLK",
                34: "SWDIO",
                35: "RP_RUN",
                61: "AVREG",
                62: "GND",
                63: "LX",
                66: "DM",
                67: "DP",
                75: "BOOT#",
                81: "GND",
            }
        )
        pins.update(dict.fromkeys(range(70, 75), "NC"))
        with Path("spec/rp2354b.csv").open() as f:
            for row in csv.DictReader(f):
                pins[int(row["pin"])] = row["signal"]
                self.assertEqual(self.names["U4"][row["pin"]], "GP" + row["gpio"])
        self.assertEqual(len(pins), 81)
        self.check_pins("U4", pins)
        self.check_pins("R35", "3V3 AVREG")
        self.check_pins("L1", "LX 1V1")
        for i, net in enumerate(["1V1", "3V3", "AVREG"] + ["3V3"] * 11 + ["1V1"] * 3, 26):
            self.check_pins(f"C{i}", [net, "GND"])
        self.check_pins("J3", "3V3 SWCLK GND SWDIO RP_RUN GND")
        self.check_pins("J4", "VBUS USB_DM USB_DP NC GND GND")
        self.check_pins("U5", "NC VBUS GND USB_SENSE 3V3")
        self.assertEqual(self.members["VBUS"], {("J4", "1"), ("U5", "2"), ("R45", "2"), ("D3", "1")})
        self.assertFalse({"VCC", "AUX", "CPU_RESET#", "MR#", "CLK.0"} & set(pins.values()))
        self.check_pins("J5", "DAT2 SD_CS# SD_TX 3V3 SD_CLK GND SD_RX DAT1 SD_CD# GND GND")
        self.check_pins("J6", "3V3 GND ESP_RX ESP_TX ESP_EN GND")
        self.check_pins("J7", "3V3 GND RTC_SDA RTC_SCL RTC_INT# GND")
        self.check_pins("J8", "SWITCH0 SWITCH1 GND LAMP0 LAMP1 GND")

    def test_reset_separation_and_led(self):
        self.check_pins("J1", "VCC GND VCC GND 3V3 GND AUX GND MR# GND")
        self.check_pins("U187", "SENSE GND MR# VCC CT SUP_OK")
        self.check_pins("C187", "VCC GND")
        self.check_pins("JP1", "MR# GND")
        self.check_pins("JP2", "GND RP_RUN")
        self.check_pins("R37", "P_RESET# RP_RUN")
        self.assertEqual(
            self.members["CPU_RESET#"],
            {("U1", "F12"), ("U145", "2"), ("U197", "9"), ("R5", "2"), ("TP10", "1")},
        )
        self.assertEqual(
            self.members["RP_RUN"], {("U4", "35"), ("JP2", "2"), ("R37", "2"), ("J3", "5"), ("TP106", "1")}
        )
        self.check_pins("R49", "VCC BUS_OE#")
        self.check_pins("R50", "VCC READ_OE#")
        self.check_pins("R32", "GND IO_ACK")
        self.check_pins("LED1", "LED_K LED_A")
        self.check_pins("R33", "VCC LED_A")
        self.check_pins("R34", "LED_K VCC")
        for i, name in enumerate(("POWER", "RESET", "HALT")):
            cathode = name + "_LED_K" if i else "GND"
            self.check_pins(f"LED{i+2}", [cathode, name + "_LED_A"])
            self.check_pins(f"R{i+51}", ["VCC", name + "_LED_A"])
            if i:
                self.check_pins(f"R{i+53}", [cathode, "VCC"])
        for i, signal in enumerate(("USB_DM", "USB_DP", "VBUS"), 1):
            self.check_pins(f"D{i}", [signal, "GND"])
        for i, net in enumerate("RAW_ACK RP_READY RP_IRQ F_ACK F_READY F_IRQ".split(), 39):
            self.check_pins(f"R{i}", ["GND", net])
            self.assertEqual(self.parts[f"R{i}"].findtext("value"), "4.7k")

    def test_probe_coverage(self):
        # References used in the architecture drawing and continuity procedure.
        for ref, net in {"TP2": "VCC", "TP3": "3V3", "TP4": "AUX", "TP7": "MR#",
                         "TP8": "SUP_OK", "TP25": "GND", "TP104": "1V1"}.items():
            self.assertEqual(self.pads[ref]["1"], net, ref)
        probes = {nets["1"] for ref, nets in self.pads.items() if ref.startswith("TP")}
        for net in (
            "VCC GND AUX 3V3 1V1 CLK.0 CPU_RESET# HALT# MR# AS# DS# RW DSACK0# DSACK1# "
            "BERR# FLASH# FD0 LOCAL_ACK RAS0# RAS1# CAS0# CAS1# CAS2# CAS3# WE# GO "
            "LED_K RP_RUN IO_ACK OFFER PENDING F_ACK IPL1#"
        ).split():
            self.assertIn(net, probes)

    def test_supply_and_idle_bias_budgets(self):
        # Use the actual BOM, with 1% resistors and 5% bussed packs.
        def value(ref):
            return self.parts[ref].findtext("value")

        self.check_pins("R1", "VCC SENSE")
        self.check_pins("R2", "GND SENSE")
        self.check_pins("R5", "VCC CPU_RESET#")
        self.check_pins("C7", "CT GND")
        for ref, expected in {
            "R1": "32.4k 0.1%",
            "R2": "10k 0.1%",
            "R5": "680 1%",
            "C7": "10n 10%",
            "R37": "1k",
            "C26": "4.7u COUT",
            "C27": "10u CIN",
            "C28": "4.7u",
            "C41": "4.7u",
        }.items():
            self.assertEqual(value(ref), expected, ref)
        self.assertGreaterEqual(3.25 - float(value("R35")) * 1.01 * 0.003, 3.135)
        for i in range(8):
            pack = f"RN{i+1}"
            self.check_pins(pack, ["VCC"] + [f"{'AD'[i//4]}{8*(i%4)+j}" for j in range(8)])
            self.assertEqual(value(pack), "8x47k")
        # A28..31 already drive five F inputs, 0.6 mA per input.
        pull_kohms = float(value("RN4").removeprefix("8x").removesuffix("k"))
        self.assertLess(5 * 0.6 + 5.25 / (pull_kohms * 0.95), 3.2)
        for ref in ("R49", "R50"):
            self.assertEqual(value(ref), "10k")
            self.assertLess(5.25 / (float(value(ref)[:-1]) * 0.99), 0.54)

    def test_sip_common_and_harness_pin_one(self):
        for i in range(1, 19):
            ref = f"RN{i}"
            self.assertEqual(len(self.pads[ref]), 9)
            self.assertEqual(self.pads[ref]["1"], "VCC" if i <= 14 else "GND" if i <= 16 else "3V3")
            expected = "8x47k" if i <= 16 else "8x10k" if i == 17 else "8x4.7k"
            self.assertEqual(self.parts[ref].findtext("value"), expected)
        self.assertEqual(self.members["DQ1"], {("RN10", "2"), ("U121", "18"), ("TP54", "1"), ("J2", "2")})
        self.check_pins("J3", "3V3 SWCLK GND SWDIO RP_RUN GND")
        self.check_pins("J6", "3V3 GND ESP_RX ESP_TX ESP_EN GND")
        self.check_pins("J7", "3V3 GND RTC_SDA RTC_SCL RTC_INT# GND")
        self.check_pins("J8", "SWITCH0 SWITCH1 GND LAMP0 LAMP1 GND")
