"""Exercise the combined Step 4/5 pin lists, including both SIMM banks."""
from copy import deepcopy
from pathlib import Path
import unittest

from scripts.bus import Bus, TIMEOUT
from scripts.dram import data_paths, number
from scripts.refresh import Board, FRAME, QUALIFY, ROWS, TERMINATE, WAIT, bounds, margins


def strobes(n):
    return number(n, "CAS", 4, "#"), number(n, "RAS", 4, "#")


def phase(n):
    return number(n, "P", 7)


class RefreshTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        b = Board()
        cls.startup = []
        for edge in range(1, 3978):
            n = b.tick()
            cls.startup.append((n["RUN"], n["WARM"], strobes(n), n["WE#"],
                                n["BUSY"], n["INIT8"], n["CPU_OK"], n["RESET#"], n["ENABLED"]))
        cls.idle = {}
        for _ in range(FRAME):
            cls.idle[phase(b.nets)] = deepcopy(b)
            b.tick()

    def test_startup(self):
        for edge, observed in enumerate(self.startup, 1):
            # Count from the first CLK after PGOOD, including the release chain.
            elapsed = edge - 3072  # first allowed CAS assertion
            cas = elapsed >= 0 and elapsed % 128 < 4
            ras = elapsed >= 2 and (elapsed - 2) % 128 < 4
            ready = edge >= 3977
            self.assertEqual(observed, (edge >= 3, edge >= 2947,
                                        (0 if cas else 15, 0 if ras else 15),
                                        1, 0, edge >= 3975, ready, ready, ready), edge)

    def check_refresh(self, n):
        p = phase(n)
        cas, ras = p in (125, 126, 127, 0), p in (127, 0, 1, 2)
        self.assertEqual(n["REF"], p >= 124)
        self.assertEqual(n["DONE"], 4 <= p <= 7)
        self.assertEqual((n["REF_C#"], n["REF_R#"]), (not cas, not ras))
        if cas or ras:
            self.assertEqual(strobes(n), (0 if cas else 15, 0 if ras else 15))
            self.assertEqual((n["BUSY"], n["WE#"], n["ACK#"], data_paths(n)), (0, 1, 1, {}))
        else:
            self.assertNotEqual(strobes(n)[1], 0)  # never select both on a CPU beat

    def test_halt_and_repeating_state(self):
        b = deepcopy(self.idle[6])
        initial = b.nets.copy()
        for i in range(1, 257):
            n = b.tick()
            self.assertEqual(phase(n), (6 + i) % 128)
            self.check_refresh(n)
            self.assertEqual((n["GO"], n["BUSY"], n["WE#"], n["ACK#"]), (0, 0, 1, 1))
            if 3 <= phase(n) <= 124:
                self.assertEqual(strobes(n), (15, 15))
        self.assertEqual(b.nets, initial)  # includes the eighth divider bit

    def test_continuous_transfers(self):
        # Occupy every slot. Queue the next beat while the old one drains.
        for bank in (0, 1):
            b = deepcopy(self.idle[3])
            for i in range(16):
                write = (i // 4) % 2
                b.update({"AS#": 0, "DS#": 0, "A24": bank, "RW": 1 - write})
                for e in range(-3, 29):
                    if e == 10:
                        b.update({"AS#": 1, "DS#": 1})
                    if i < 15 and e == 14:
                        b.update({"AS#": 0, "DS#": 0, "RW": 1 - ((i + 1) // 4) % 2})
                    n = b.tick(request=(i == 0 and e == -3) or (i < 15 and e == 16))
                    self.check_refresh(n)
                    self.assertEqual(n["GO"], e == -1)
                    self.assertEqual(n["BUSY"], 0 <= e < 21)
                    self.assertEqual(n["WE#"], not (write and 1 <= e < 17))
                    self.assertEqual(number(n, "DSACK", 2, "#"), 0 if 7 <= e < 10 else 3)
                    if n["BUSY"]:
                        self.assertEqual(strobes(n), (0 if 5 <= e < 11 else 15,
                                                     (5 if bank else 10) if 1 <= e < 13 else 15))

    def test_every_request_phase(self):
        waits = set()
        for p, state in self.idle.items():
            b = deepcopy(state)
            b.update({"AS#": 0, "DS#": 0})
            n = b.tick(request=True)
            self.assertEqual(n["PEND"], 1)
            wait = 2 + (5 - phase(n)) % 32
            waits.add(wait)
            for i in range(1, wait + 23):
                if i == wait + 10:
                    b.update({"AS#": 1, "DS#": 1})
                n = b.tick()
                self.check_refresh(n)
                self.assertEqual(n["PEND"], i < wait - 1, p)
                self.assertEqual(n["GO"], i == wait - 1, p)
                self.assertEqual(n["Q0"], wait <= i < wait + 10, p)
                self.assertEqual(n["ACK#"], not wait + 7 <= i < wait + 10, p)
        self.assertEqual(waits, set(range(2, WAIT + 1)))

    def test_stalled_io_and_return_to_ram(self):
        for write in (None, 42):
            response = Bus().cycle(0xE0000000, ready=None, write=write)
            self.assertEqual((response.target, response.clocks), ("berr", TIMEOUT))
            b = deepcopy(self.idle[96])
            b.update({"AS#": 0, "DS#": 0, "RW": int(write is None)})
            for _ in range(response.clocks):
                n = b.tick()
                self.check_refresh(n)
                self.assertEqual((n["PEND"], n["GO"], number(n, "DSACK", 2, "#")), (0, 0, 3))
            b.update({"AS#": 1, "DS#": 1})
            b.tick()
            b.update({"AS#": 0, "DS#": 0, "RW": 1, "A24": 1})
            trace = [b.tick(request=i == 0) for i in range(WAIT + 8)]
            self.assertIn(5, [strobes(n)[1] for n in trace])
            self.assertIn(0, [n["ACK#"] for n in trace])

    def test_reject_refresh_gated_by_bus_idle(self):
        # Negative control. Replace a tied-high U137 input with AS#.
        # The 64-clock stall would swallow one request on both banks.
        for faulty in (False, True):
            b = deepcopy(self.idle[96])
            if faulty:
                b.packages = deepcopy(b.packages)
                pins = next(p for ref, _, p in b.packages if ref == "U137")
                pins[11] = "AS#"
            pulses = []
            for i in range(3 * FRAME):
                b.update({"AS#": int(not FRAME <= i < FRAME + TIMEOUT)})
                prev = strobes(b.nets)
                if strobes(b.tick()) == (0, 0) and prev == (0, 15):
                    pulses.append(i)
            self.assertEqual(pulses, [30, 286] if faulty else [30, 158, 286])
            self.assertEqual(max(y - x for x, y in zip(pulses, pulses[1:])) > FRAME, faulty)

    def test_power_loss(self):
        for state in self.idle.values():
            b = deepcopy(state)
            b.tick(request=True)
            n = b.update({"PGOOD": 0})
            self.assertEqual(strobes(n), (15, 15))
            for net in ("WARM", "RUN", "INIT8", "GO", "PEND", "CPU_OK", "RESET#"):
                self.assertEqual(n[net], 0)
            b.update({"PGOOD": 1})
            for _ in range(4):
                self.assertEqual(b.tick()["CPU_OK"], 0)

    def test_published_bounds(self):
        doc = (Path(__file__).resolve().parents[1] / "docs/refresh.md").read_text()
        for key in bounds(40):
            cells = " | ".join(f"{bounds(t)[key]:.1f}".removesuffix(".0")
                               for t in (62.5, 40, 80))
            self.assertIn(f"| {key} (ns) | {cells} |", doc)

    def test_deadlines(self):
        self.assertEqual((FRAME, ROWS), (128, 2048))
        for t in (40, 62.5, 80, 62.5 / 0.99995, 1e3 / (24.9 * 1.00005)):
            self.assertLess(bounds(t)["Between refreshes"], 15_625)
            self.assertLess(bounds(t)["Same row"], 32_000_000)
            for name, margin in margins(t).items():
                self.assertGreater(margin, 0, name)
        self.assertEqual(TIMEOUT - QUALIFY - WAIT - TERMINATE, 13)
        # A divide-by-256 design fails at the slow corner.
        self.assertGreater(ROWS * 256 * 80, 32_000_000)
        with self.assertRaises(ValueError):
            bounds(40 / 1.00005)
