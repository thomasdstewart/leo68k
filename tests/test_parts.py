"""Consistency checks for the design record, not electrical simulations."""
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
PARTS = (ROOT / "docs/parts.md").read_text()
README = (ROOT / "README.md").read_text()


def pin_rows(label):
    """Read the three pin tables as printed, preserving empty PGA sites."""
    for block in re.findall(r"```text\n(.*?)\n```", PARTS, re.S):
        heading, *rows = block.splitlines()
        if heading.split()[0] == label:
            return [row.split() for row in rows]
    raise ValueError(f"No pin table for {label}")


def numbered_pins(label, width):
    pins = {}
    for first, *signals in pin_rows(label):
        if int(first) != len(pins) + 1 or len(signals) != width:
            raise ValueError(f"Bad {label} contact range starting at {first}")
        pins.update(enumerate(signals, int(first)))
    return pins


class PartInputs(unittest.TestCase):
    def test_cpu_grid(self):
        # Motorola UM 14-2, bottom view. Count holes separately from NC pins.
        rows = pin_rows("RC")
        self.assertEqual("".join(row[0] for row in rows), "NMLKJHGFEDCBA")
        pins = {}
        for row, *signals in rows:
            self.assertEqual(len(signals), 13)
            pins.update({f"{row}{i}": s for i, s in enumerate(signals, 1) if s != "-"})
        self.assertEqual(len(pins), 128)
        for signal, positions in {
            "VCC": "C6 D10 L6 K10 K4 D4 H3 F2 F11 H11",
            "GND": "C5 C7 C9 E11 J11 L9 L7 L5 J3 E3 L8 G3 F3 G11",
            "NC": "D5 E12 F4 F10 K5",
        }.items():
            self.assertEqual({p for p, s in pins.items() if s == signal},
                             set(positions.split()))
        for pin, name in {"E1": "CLK", "F12": "RESET", "H2": "HALT", "F13": "MMUDIS",
                          "J2": "AS", "K2": "DS", "F1": "DSACK0", "G2": "DSACK1",
                          "N1": "D31", "K13": "D0", "A2": "A0", "B3": "A31"}.items():
            self.assertEqual(pins[pin], name, pin)
        for bus in ("A", "D"):
            self.assertCountEqual([s for s in pins.values() if re.fullmatch(bus + r"\d+", s)],
                                  [f"{bus}{i}" for i in range(32)])

    def test_flash_pdip_and_windows(self):
        pins = numbered_pins("PH", 8)
        self.assertEqual(len(pins), 32)
        # SF Fig. 4, inverted to look up each address and data bit in order.
        for prefix, numbers in {
            "A": [12, 11, 10, 9, 8, 7, 6, 5, 27, 26, 23, 25, 4, 28, 29, 3, 2, 30, 1],
            "DQ": [13, 14, 15, 17, 18, 19, 20, 21],
        }.items():
            self.assertEqual([pins[i] for i in numbers],
                             [f"{prefix}{i}" for i in range(len(numbers))])
        self.assertEqual([pins[i] for i in (31, 32, 16, 22, 24)],
                         ["WE#", "VDD", "VSS", "CE#", "OE#"])
        size = 1 << sum(s.startswith("A") for s in pins.values())
        for start in (0, 0xF0000000):
            self.assertIn(f"`{start:08X}–{start + size - 1:08X}`", README)

    def test_simm_pinout(self):
        # Micron Pin Assignment, 32 MB front view. DQ numbering starts at 1.
        pins = numbered_pins("SIMM", 12)
        self.assertEqual(len(pins), 72)
        for prefix, first, contacts in [
            ("DQ", 1, [2, 4, 6, 8, 20, 22, 24, 26, 49, 51, 53, 55, 57, 61, 63, 65,
                       3, 5, 7, 9, 21, 23, 25, 27, 50, 52, 54, 56, 58, 60, 62, 64]),
            ("A", 0, [12, 13, 14, 15, 16, 17, 18, 28, 31, 32, 19]),
            ("PRD", 1, [67, 68, 69, 70]),
        ]:
            for i, pin in enumerate(contacts, first):
                self.assertEqual(pins[pin], f"{prefix}{i}", pin)
        for signal, positions in {
            "VDD": [10, 30, 59], "VSS": [1, 39, 72], "WE#": [47],
            "NC": [11, 29, 35, 36, 37, 38, 46, 48, 66, 71],
        }.items():
            self.assertEqual([p for p, s in pins.items() if s == signal], positions)
        self.assertEqual([pins[i] for i in (40, 43, 41, 42)],
                         [f"CAS{i}#" for i in range(4)])
        self.assertEqual([pins[i] for i in (44, 45, 34, 33)],
                         [f"RAS{i}#" for i in range(4)])
        ram_bytes = 2 * (1 << 11) ** 2 * 4
        self.assertIn(f"| `00000000` | `{ram_bytes - 1:08X}` |", README)

    def test_key_findings(self):
        summary = PARTS.split("## Key findings")[1].split("## Working selections")[0]
        rows = {name: (slow, fast) for name, slow, fast in re.findall(
            r"^\| ([^|]+) \| ([^|]+) \| ([^|]+) \|$", summary, re.M
        )}
        self.assertEqual(rows["Calculated limit or budget"], ("16 MHz", "25 MHz"))
        for i, freq in enumerate((16, 25)):
            period = 1000 / freq
            self.assertTrue(40 <= period <= 80)
            minimum = max(19, period - 61) * 100 / period
            self.assertEqual(rows["Allowed high duty (%)"][i],
                             f"{minimum:g}–{100 - minimum:g}")
            for name, expected in {
                "Clock period (ns)": period,
                "CPU reset minimum, 520 clocks (µs)": 520 / freq,
                "Flash startup minimum (µs)": 100,
                "Nominal clocks for flash startup": 100 * freq,
                "Two-period flash read margin (ns)": 2 * period - 20 - 70 - 2,
            }.items():
                self.assertEqual(float(rows[name][i]), expected, (name, freq))

    def test_simm_loading(self):
        # Micron Capacitance and DC tables, 32 MB column.
        for signal, pf, ua in (("A0–A10", 95, 32), ("WE#", 127, 32),
                               ("Each RAS# or CAS#", 32, 8), ("Each DQ, disabled", 16, 10)):
            self.assertIn(f"| {signal} | {pf} | {ua} |", PARTS)
        self.assertIn(f"**{548 + 25 + 1048} mA**", PARTS)

    def test_read_schedule(self):
        edges = re.findall(r"^\| (\d+) \| [^|]+ \| ([\d.]+) ns \| ([\d.]+) ns \|$",
                           README, re.M)
        self.assertEqual([int(e) for e, _, _ in edges], [0, 1, 2, 3, 5])
        for edge, slow, fast in edges:
            self.assertEqual((float(slow), float(fast)),
                             (int(edge) * 62.5, int(edge) * 40))
        timings = {int(e): (float(slow), float(fast)) for e, slow, fast in edges}
        count, window_ms = re.search(
            r"([\d,]+) refresh cycles per bank in (\d+) ms", README
        ).groups()
        interval_us = int(window_ms) * 1000 / int(count.replace(",", ""))
        self.assertEqual(interval_us, 15.625)
        rows = re.findall(r"^\| (16|25) \| (.+?) \|$",
                          PARTS.split("### Timing cross-checks")[1], re.M)
        self.assertEqual([mhz for mhz, _ in rows], ["16", "25"])
        for i, (mhz, cells) in enumerate(rows):
            freq = int(mhz)
            # Micron FPM -6. Use all three independent access paths.
            ras, column, cas, ack = (timings[e][i] for e in (1, 2, 3, 5))
            self.assertGreaterEqual(column - ras, 15)
            self.assertGreaterEqual(cas - ras, 20)
            valid = max(ras + 60, column + 30, cas + 15)
            self.assertLess(valid, ack)
            self.assertEqual([float(x) for x in cells.split(" | ")], [
                timings[3][i] - timings[1][i],
                timings[5][i] - timings[3][i],
                interval_us * freq,
                valid,
                ack - valid,
            ])
