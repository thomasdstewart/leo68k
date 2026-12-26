"""Normal-cycle electrical pin assignments and settled logic vs Steps 2 and 3."""
from itertools import product
from pathlib import Path
import unittest

from scripts.bus import Bus, TIMEOUT
from scripts.dram import (Controller, PACKAGES, WIRING, cycle, data_paths, fields,
                          margins, number, release_margins)
from scripts.local import LocalBus
from scripts.simm import transfer


class DramTests(unittest.TestCase):
    def test_pin_table(self):
        # Pin counts, supply positions, driven outputs and external inputs.
        outputs = {
            "00": [3, 6, 8, 11], "04": [2, 4, 6, 8, 10, 12],
            "02": [1, 4, 10, 13], "74": [5, 6, 8, 9], "157": [4, 7, 9, 12],
            "273": [2, 5, 6, 9, 12, 15, 16, 19],
            "21": [6, 8], "260": [5, 6], "521": [19], "541": [],
            "10": [6, 8, 12], "27": [6, 8, 12],
            "112": [5, 6, 7, 9], "161": [11, 12, 13, 14, 15], "30": [8],
            "164": [3, 4, 5, 6, 10, 11, 12, 13],
            "244": [3, 5, 7, 9, 12, 14, 16, 18], "245": [],
        }
        outputs["14"] = outputs["07"] = outputs["04"]
        outputs["86"] = outputs["32"] = outputs["08"] = outputs["00"]
        drivers = {"VCC", "GND", "CLK", "SUP_OK", "PERIPH_OK", "AS#", "DS#", "IO_ACK",
                   "D24", "D25", *fields("FC", 0, 3),
                   "RW", "CIOUT#", "S0", "S1", *fields("A", 0, 32)}
        self.assertEqual(len(set(ref for ref, _, _ in LocalBus.packages)), 87)
        inputs = set()
        for ref, part, p in LocalBus.packages:
            count = {"112": 16, "161": 16, "157": 16, "244": 20, "245": 20,
                     "273": 20, "521": 20, "541": 20}.get(part, 14)
            self.assertEqual(len(p), count + 1, ref)
            self.assertEqual((p[count], p[count // 2]), ("VCC", "GND"), ref)
            for i, net in enumerate(p[1:], 1):
                if (part == "30" and i in (9, 10, 13)) or (part == "21" and i in (3, 11)):
                    self.assertEqual(net, "NC")
                elif i in outputs[part]:
                    if net != "NC":
                        self.assertNotIn(net, drivers, ref)
                        drivers.add(net)
                elif part not in ("245", "541") or i in (1, 19):
                    inputs.add(net)
        self.assertEqual(inputs - drivers, set())

    def test_speed_grades_and_fanout(self):
        parts = {ref: part for ref, part, _ in WIRING}
        self.assertEqual(parts["U104"], "SN74F74DR")
        self.assertEqual(parts["U109"], "SN74F08DR")
        self.assertEqual(parts["U125"], "SN74AS32DR")
        for ref in ("U117", "U118"):
            self.assertEqual(parts[ref], "SN74ACT244PWR")
        self.assertEqual(sum(p.startswith("SN74AHCT") for p in parts.values()), 23)
        pins = {ref: p for ref, _, p in PACKAGES}
        # TI SCLS229L Fig. 5-1. The Type column in Table 5-1 is inconsistent.
        for ref, strobe in (("U119", "NRAS"), ("U120", "NCAS"),
                            ("U127", "RAS"), ("U128", "CAS")):
            self.assertEqual([pins[ref][i] for i in (3, 6, 8, 11)],
                             [f"{strobe}{i}#" for i in range(4)])
        self.assertEqual([pins[f"U{i}"][1] for i in range(114, 117)], ["MUX"]*3)
        self.assertEqual([pins[f"U{i}"][1] for i in range(121, 125)], ["W", "W", "W2", "W2"])
        # The duplicated register outputs are never wired together.
        for n in cycle(0x123456, 0, True):
            self.assertEqual(n["MUX"], n["Q3"])
            self.assertEqual(n["W2"], n["W"])

    def test_release_paths(self):
        original, revised = release_margins(original=True), release_margins()
        # At 50 pF the original AHCT-only choices miss four requirements.
        for check, before, after in (
            ("ACK assertion skew", -2, 1.4),
            ("ACK release", -2.5, 5.8),
            ("OFF before new AS", -2.5, 3.4),
            ("Read to CPU write", -0.5, 2.7),
        ):
            self.assertAlmostEqual(original[check], before)
            self.assertAlmostEqual(revised[check], after)
        self.assertAlmostEqual(revised["CPU bus release"], 40 - 24.3)
        self.assertAlmostEqual(revised["DS release"], 40 - 34.3)

    def test_control_traces(self):
        bus = Bus()
        bus.cycle(0xD0000000, write=1)
        for bank, offset, siz, write, inhibit, late in product(
                range(2), range(4), range(4), range(2), range(2), range(2)):
            address = (bank << 24) | 0x246808 | offset
            expected = next(transfer(bus, address, siz or 4, write=write,
                                     ciout_asserted=inhibit))
            end = 9 + late
            for edge, n in enumerate(cycle(address, siz, write, inhibit, late)):
                case = (hex(address), siz, write, inhibit, late, edge)
                self.assertEqual(number(n, "RAS", 4, "#"),
                                 expected.ras_n if 1 <= edge < 13 else 15, case)
                self.assertEqual(number(n, "CAS", 4, "#"),
                                 expected.cas_n if 5 <= edge < 11 else 15, case)
                self.assertEqual(number(n, "MA", 11),
                                 expected.column if 3 <= edge < 13 else expected.row, case)
                self.assertEqual(n["WE#"], not (write and 1 <= edge < 17), case)
                self.assertEqual(number(n, "DSACK", 2, "#"), 0 if 7 <= edge < end else 3, case)
                self.assertEqual(n["BUSY"], edge < 21, case)
                self.assertEqual(number(n, "OE", 4, "#"), 0 if 2 <= edge < end else 15, case)
                if edge == 5:
                    paths = {f"DQ{i+1}": f"D{i}" for i in range(32)}
                    if not write:
                        paths = {src: dst for dst, src in paths.items()}
                    self.assertEqual(data_paths(n), paths, case)

    def test_mux_wiring(self):
        for bit in range(2, 24):
            trace = list(cycle(1 << bit, 0, False))
            self.assertEqual(number(trace[1], "MA", 11), (1 << bit) >> 13)
            self.assertEqual(number(trace[5], "MA", 11), ((1 << bit) >> 2) & 2047)

    def test_no_grant_and_other_port(self):
        c = Controller()
        c.update({"AS#": 0, "DS#": 0, "RW": 0})
        for _ in range(TIMEOUT):
            self.assert_idle(c.tick())
        self.assertEqual(number(c.update({"ACK8#": 0}), "DSACK", 2, "#"), 2)

    def assert_idle(self, n):
        self.assertEqual(number(n, "RAS", 4, "#"), 15)
        self.assertEqual(number(n, "CAS", 4, "#"), 15)
        self.assertEqual(number(n, "DSACK", 2, "#"), 3)
        self.assertEqual((n["BUSY"], n["WE#"], data_paths(n)), (0, 1, {}))

    def test_release_and_reuse(self):
        for strobe in ("AS#", "DS#"):
            c = Controller()
            for write in (False, True, False):
                c.update({"AS#": 0, "DS#": 0, "RW": int(not write), "A24": int(write)})
                for edge in range(9):
                    n = c.tick(edge == 0)
                self.assertEqual(number(n, "DSACK", 2, "#"), 0)
                self.assertEqual(data_paths(n).get("DQ1" if write else "D0"),
                                 "D0" if write else "DQ1")
                old_cas = number(n, "CAS", 4, "#")
                released = c.update({strobe: 1})
                self.assertEqual(data_paths(released), {})
                self.assertEqual(number(released, "DSACK", 2, "#"), 3)
                # Subsequent CPU activity cannot change latched direction, bank
                # or mask, or re-enable the old response during precharge.
                c.update({"AS#": 1, "DS#": 1, "RW": int(write),
                          "A24": int(not write), "S0": 1, "A0": 1})
                for edge in range(9, 22):
                    if edge == 10:
                        c.update({"AS#": 0, "DS#": 0})
                    n = c.tick()
                    self.assertEqual(n["W"], write)
                    self.assertEqual(number(n, "CAS", 4, "#"), old_cas if edge < 11 else 15)
                    self.assertEqual(number(n, "RAS", 4, "#"),
                                     (5 if write else 10) if edge < 13 else 15)
                    self.assertEqual(number(n, "DSACK", 2, "#"), 3)
                    self.assertEqual(data_paths(n), {})
                self.assert_idle(n)

    def test_reset_at_every_phase(self):
        for phase in range(22):
            c = Controller()
            c.update({"AS#": 0, "DS#": 0, "RW": 0})
            for edge in range(phase + 1):
                c.tick(edge == 0)
            self.assert_idle(c.update({"RESET#": 0}))
            self.assert_idle(c.tick())
            self.assert_idle(c.update({"AS#": 1, "DS#": 1, "RESET#": 1}))
            self.assert_idle(c.tick())

    def test_static_budgets(self):
        doc = (Path(__file__).resolve().parents[1] / "docs/dram.md").read_text()
        slow, fast = margins(62.5), margins(40)
        self.assertEqual(fast["Baseline column setup"], -13)
        self.assertAlmostEqual(fast["Read to CPU write"], 2.7)
        self.assertEqual(fast["Write data setup"], 64)
        self.assertEqual(fast["Read data before ACK launch"], 1.5)
        self.assertEqual(fast["Read setup at earliest sample"], 58.5)
        for key in fast:
            if key != "Baseline column setup":
                self.assertGreater(min(slow[key], fast[key]), 0, key)
            if f"| {key} |" in doc:
                self.assertIn(f"| {key} | {slow[key]:g} | {fast[key]:g} |", doc)
        for key in ("Write data setup", "Read to CPU write", "Read setup at earliest sample"):
            self.assertIn(f"| {key} |", doc)
