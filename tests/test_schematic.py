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
        self.assertEqual(len(bom), 577)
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

    def test_review_findings(self):
        self.assertEqual(self.pads["U1"]["J12"], "NC")
        for ref, first, nets in (("U180", 4, ["D25", "LED"]), ("U170", 5, ["LED", "LED#"]),
                                 ("U145", 3, ["LED#", "LED_K"])):
            self.assertEqual([self.pads[ref][str(p)] for p in (first, first+1)], nets)
        self.check_pins("R51", "VCC POWER_LED_A")
        self.check_pins("LED2", "GND POWER_LED_A")
        self.assertEqual(self.members["BOOT#"], {("R38", "1"), ("U4", "75")})
        self.check_pins("R38", "BOOT# BS")
        self.check_pins("SW2", "GND BS")
        for ref, bus in (("RN15", "REPLY"), ("RN16", "WD")):
            self.assertEqual(self.parts[ref].findtext("value"), "8x47k")
            self.check_pins(ref, ["GND"] + [bus+str(i) for i in range(8)])
        for n in range(101, 209):
            self.assertEqual(self.parts[f"C{n}"].findtext("value"), "100n")

    def test_gate_list_and_bypass(self):
        counted = Counter()
        for filename, sheet in (
            ("dram", "DRAM"),
            ("refresh", "Control"),
            ("local", "Control"),
            ("interface", "IO"),
            ("reset", "Power"),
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
                    # CLK is the one logical net split across eight physical outputs.
                    actual = {p: ("CLK" if n in {f"CK{i:02}" for i in range(16)} else n) for p, n in self.pads[ref].items()}
                    self.assertEqual(actual, {str(i): n for i, n in enumerate(pins, 1)}, ref)
                    rail = "3V3" if "LVC" in part else "VCC"
                    self.assertEqual(pins[-1], rail)
                    cap = "C" + ref[1:]
                    self.check_pins(cap, [rail, "GND"])
                    self.assertEqual(self.parts[cap].findtext("value"), "100n")
        self.assertEqual(counted, dict(dram=28, refresh=14, local=49, interface=12, reset=4))

    def test_clock_branches(self):
        self.check_pins("X1", "AUX GND XO AUX")
        self.check_pins("U2", "XO AUX CLK.0 GND CLK.1 AUX CLK.2 CLK.3")
        self.check_pins("U6", "XO AUX CLK.4 GND CLK.5 AUX CLK.6 CLK.7")
        for name, pins in {
            "XO": "X1.3 U2.1 U6.1 TP20.1",
            "CLK.0": "U2.3 R317.1 R70.1",
            "CLK.1": "U2.5 R71.1 R72.1",
            "CLK.2": "U2.7 R73.1 R74.1",
            "CLK.3": "U2.8 R75.1 R76.1",
            "CLK.4": "U6.3 R77.1 R78.1",
            "CLK.5": "U6.5 R79.1 R80.1",
            "CLK.6": "U6.7 R81.1 R82.1",
            "CLK.7": "U6.8 R83.1 R84.1 R85.1",
        }.items():
            self.assertEqual(self.members[name], {tuple(pin.split(".")) for pin in pins.split()})
        sinks = "U1.E1 U188.1 U188.13 U171.11 U172.2 U177.11 U179.11 U101.11 U102.11 " \
                "U136.11 U135.11 U134.11 U144.11 U129.2 U130.2 U173.2"
        for i, pin in enumerate(sinks.split()):
            members = {(f"R{70+i}", "2"), tuple(pin.split("."))}
            if i in (0, 3, 7, 9):
                members.add((f"TP{21 + (0, 3, 7, 9).index(i)}", "1"))
            self.assertEqual(self.members[f"CK{i:02}"], members)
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
        mapping.update({"R/W": "RW", "RESET": "CPU_RESET#", "CLK": "CK00", "SIZ0": "S0", "SIZ1": "S1"})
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
                mapping.update({"CE#": "FLASH#", "OE#": "FLASH_OE#", "WE#": "FLASH_WE#"})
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
        self.check_pins("J4", dict(zip(
            "A1 A4 A5 A6 A7 A8 A9 A12 B1 B4 B5 B6 B7 B8 B9 B12 S1".split(),
            ("GND VBUS DATA_CC1 USB_DP USB_DM NC VBUS GND "
             "GND VBUS DATA_CC2 USB_DP USB_DM NC VBUS GND GND").split(), strict=True)))
        for ref, pin, net in [("R65", "A5", "DATA_CC1"), ("R66", "B5", "DATA_CC2")]:
            self.check_pins(ref, ["GND", net])
            self.assertEqual(self.parts[ref].findtext("value"), "5.1k")
            self.assertEqual(self.members[net], {("J4", pin), (ref, "2")})
        self.check_pins("U5", "NC VBUS GND USB_SENSE 3V3")
        self.assertEqual(self.members["VBUS"], {*(("J4", p) for p in ("A4", "A9", "B4", "B9")), ("U5", "2"), ("R45", "2"), ("D3", "1")})
        self.assertFalse({"VCC", "AUX", "CPU_RESET#", "MR#", "CLK.0"} & set(pins.values()))
        self.check_pins("J5", "DAT2 SD_CS# SD_TX 3V3 SD_CLK GND SD_RX DAT1 SD_CD# GND GND")
        self.check_pins("J6", "3V3 GND ESP_RX ESP_TX ESP_EN GND")
        self.check_pins("J7", "3V3 GND RTC_SDA RTC_SCL RTC_INT# GND")
        self.check_pins("J8", "SWITCH0 SWITCH1 GND LAMP0 LAMP1 GND")

    def test_management_card_has_one_spi_master(self):
        # Check the complete net membership, including pull-ups and detect.
        for net, pad, contact, pull in (
            ("SD_CS#", 42, 2, 4), ("SD_TX", 44, 3, 7), ("SD_CLK", 43, 5, None),
            ("SD_RX", 40, 7, 6), ("SD_CD#", 55, 9, 5),
        ):
            pins = {("U4", str(pad)), ("J5", str(contact))}
            if pull:
                pins.add(("RN17", str(pull)))
            self.assertEqual(self.members[net], pins, net)
        self.assertEqual(self.pads["RN17"]["1"], "3V3")
        self.assertEqual(self.parts["RN17"].findtext("value"), "8x10k")
        for cap, value in (("C46", "100n"), ("C49", "10u")):
            self.check_pins(cap, "3V3 GND")
            self.assertEqual(self.parts[cap].findtext("value"), value)
        for pin, contact, line, resistor in ((66, "A7", "DM", "R46"), (67, "A6", "DP", "R47")):
            self.assertEqual(self.pads["U4"][str(pin)], line)
            self.check_pins(resistor, [line, "USB_" + line])
            self.assertEqual(self.pads["J4"][str(contact)], "USB_" + line)

    def test_management_reset_and_flash_are_isolated_on_revision_d(self):
        with Path("spec/rp2354b.csv").open() as stream:
            unused = [(r["gpio"], r["pin"]) for r in csv.DictReader(stream) if r["signal"] == "NC"]
        self.assertEqual(unused, [])
        self.assertEqual(self.pads["U4"]["39"], "RST_REQ")
        self.assertEqual(self.pads["U4"]["31"], "XOUT")
        self.assertEqual(self.members["MR#"], {
            ("U187", "3"), ("J1", "9"), ("R4", "2"), ("SW1", "1"), ("JP1", "1"), ("TP7", "1"), ("JP3", "2"), ("U306", "4"), ("U307", "1"), ("U307", "2"),
            ("U307", "13"), ("U307", "14")})
        self.assertEqual(self.members["P_RESET#"], {("U192", "12"), ("U4", "28"), ("R37", "1")})
        self.assertEqual(self.pads["U3"]["31"], "FLASH_WE#")
        self.assertEqual(self.members["FLASH#"], {
            ("U3", "22"), ("U206", "1"), ("U206", "4"), ("R31", "2"), ("TP93", "1"), ("U181", "8")})
        self.assertEqual(self.parts["U182"].findtext("value"), "SN74AHCT245PWR")
        self.check_pins("JP4", "ISP_LOCK GND")
        self.assertEqual(self.members["FLASH_WE#"], {("R64", "2"), ("U3", "31"), ("U207", "8")})
        self.assertEqual(self.members["FLASH_OE#"], {("U3", "24"), ("U206", "6")})

    def test_hardware_reset_qualifier(self):
        self.assertEqual(self.members["RST_REQ"], {("R58", "1"), ("U4", "39")})
        self.assertEqual(self.members["MR_SINK"], {("Q1", "3"), ("JP3", "1")})
        self.check_pins("R58", "RST_REQ KEY_IN")
        self.check_pins("R59", "GND KEY_IN")
        self.check_pins("R60", "GND SINK")
        self.check_pins("R61", "GND RP_RUN")
        self.check_pins("R62", "VCC POR_RC")
        self.check_pins("C53", "POR_RC GND")
        self.check_pins("Q1", "SINK GND MR_SINK")
        self.check_pins("JP3", "MR_SINK MR#")
        self.check_pins("U201", "KEY_IN KEY_N KEY_N KEY KEY FALL GND POR_N POR_RC POR_OK POR_N RUN_N RP_RUN VCC")
        self.check_pins("U202", "RP_READY PGOOD RP_UP RP_UP POR_OK KEY_ALLOW GND ARM_EN KEY_ALLOW PULSE_N SINK PULSE POR_OK VCC")
        self.check_pins("U203", "KEY_WIN VCC FALL VCC FIRST_KEY NC GND PRIMED_N NC VCC FALL FIRST_KEY KEY_WIN VCC")
        self.check_pins("U204", "RUN_N KEY ARM_EN NC PULSE TC_B TR_B GND PRIMED_N KEY POR_OK PULSE_N KEY_WIN TC_A TR_A VCC")
        for i, t in enumerate("AB"):
            self.check_pins(f"C{51+i}", f"TC_{t} TR_{t}")
            self.check_pins(f"R{56+i}", f"VCC TR_{t}")
        for i in range(56, 63):
            self.assertEqual(self.parts[f"R{i}"].findtext("value"), {58: "1k", 61: "47k"}.get(i, "10k"))
        for i in (51, 52, 53):
            self.assertEqual(self.parts[f"C{i}"].findtext("value"), "100n")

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
            self.members["RP_RUN"], {("U4", "35"), ("JP2", "2"), ("R37", "2"), ("J3", "5"), ("TP106", "1"),
                                     ("R61", "2"), ("U201", "13")}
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
            "VCC GND AUX 3V3 1V1 CK00 CPU_RESET# HALT# MR# AS# DS# RW DSACK0# DSACK1# "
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
