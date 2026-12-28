"""Integrated settled pin checks for external MC68030 bus cycles."""
from copy import deepcopy
from itertools import product
from pathlib import Path
import unittest

from scripts.bus import Bus, REGIONS, TIMEOUT, bounds
from scripts.dram import data_paths, number
from scripts.local import LocalBus, boot_trace, flash_paths, margins, response, supervisor_limits


IDLE = (3, 1, 1)
BYTE = (2, 1, 1)
RAM = (0, 1, 1)
FAULT = (3, 0, 1)
VECTOR = (3, 1, 0)


class LocalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        b = LocalBus()
        cls.startup = []
        for _ in range(3982):
            n = b.tick()
            cls.startup.append((n["HALT#"], n["CPU_RESET#"], n["FLASH#"],
                                n["IO_REQ"], n["LED_K"], response(n)))
        cls.ready = b

    def setUp(self):
        self.b = deepcopy(self.ready)

    def check_pins(self, n):
        self.assertIn(response(n), (IDLE, BYTE, RAM, FAULT, VECTOR))
        self.assertLessEqual(sum((bool(data_paths(n)), bool(flash_paths(n)), n["IO_READ"])), 1)
        self.assertLessEqual(sum(n[k] for k in ("FSEL", "RAMSEL", "IOSEL", "LSEL",
                                                "BAD", "AVSEL")), 1)
        if not n["BERR#"]:
            self.assertFalse(n["IO_REQ"] or flash_paths(n) or data_paths(n))

    def beat(self, addr, expected, **signals):
        trace = self.b.beat(addr, **signals)
        for n in trace:
            self.check_pins(n)
        self.assertTrue(all(response(n) == IDLE for n in trace[:-3]))
        self.assertEqual([response(n) for n in trace[-3:]], [expected]*3)
        self.assertEqual(response(self.b.nets), IDLE)
        return trace

    def test_reset_and_vector_fetch(self):
        for edge, observed in enumerate(self.startup, 1):
            self.assertEqual(observed, (edge >= 3978, edge >= 3982, 1, 0, 1, IDLE))
        rows = list(boot_trace(self.b))
        self.assertEqual([r[1] for r in rows], [*range(8), *range(0xF0000008, 0xF000000C)])
        self.assertEqual([r[2] for r in rows], [0, 3, 2, 1]*3)
        self.assertEqual([r[3] for r in rows], list(range(12)))
        self.assertEqual(bytes(r[4] for r in rows).hex(), "02000000f00000084e714e71")
        self.assertEqual([r[5] for r in rows], [6]*12)

    def test_open_jp4_rejects_flash_program_and_erase(self):
        # SST39SF040 DS20005022C p. 10. Exercise every command address
        # even though a real CPU would take a fault on the first beat.
        unlock = ((0x5555, 0xAA), (0x2AAA, 0x55))
        program = unlock + ((0x5555, 0xA0), (0x7FFFF, 0xA5))
        erase = unlock + ((0x5555, 0x80),) + unlock + ((0x3000, 0x30),)
        for base in (0, 0xF0000000):
            for offset, value in program + erase:
                trace = self.beat(base + offset, FAULT, write=value)
                self.assertTrue(all(n["FLASH#"] and not n["FSEL"] for n in trace))
        self.beat(0xD0000000, BYTE, write=1)
        self.beat(0x5555, RAM, write=0xAA)
        self.beat(0xF0005555, FAULT, write=0xAA)

    def test_overlay_led_and_cold_restart(self):
        for addr in (0, 0x7FFFF, 0xF0000000, 0xF007FFFF):
            self.beat(addr, BYTE)
            self.beat(addr, FAULT, write=0xFF)
        self.beat(0x80000, RAM)
        for value, off, led in ((2, 0, 1), (0xFD, 1, 0), (2, 1, 1), (0, 1, 0), (3, 1, 1)):
            trace = self.beat(0xD0000000, BYTE, write=value)
            self.assertEqual([(n["ROM_OFF"], n["LED"], n["LED_K"]) for n in trace[-3:]],
                             [(off, led, 1-led)]*3)
            self.beat(0, RAM if off else BYTE)
            self.beat(0xF0000000, BYTE)
        # Peripheral reset can pull F12 down but has no route into the controller.
        self.assertFalse(any("CPU_RESET#" in p for ref, _, p in self.b.packages if ref != "U145"))
        for _ in range(512):
            self.b.tick()
        self.assertEqual(self.b.nets["ROM_OFF"], 1)
        n = self.b.update({"SUP_OK": 0})
        self.assertEqual((n["ROM_OFF"], n["LED"], n["HALT#"], n["CPU_RESET#"]), (0, 0, 0, 0))
        self.b.update({"SUP_OK": 1})
        self.assertEqual(self.b.boot(), 3982)
        self.beat(0, BYTE)
        self.beat(0, FAULT, write=1)

    def test_decode_against_map(self):
        bus = Bus()
        addresses = {0, 0x7FFFF, 0x80000, 0xE00000BF, 0xE00000C0, 0xFFFFFFF1}
        for region in REGIONS.values():
            for endpoint in bounds(region):
                addresses.update((endpoint + i) % 2**32 for i in (-1, 0, 1))
        for base in (0, 0xD0000000, 0xE0000000, 0xF0000000, 0xFFFFFFFF):
            addresses.update(base ^ (1 << bit) for bit in range(32))
        targets = {"dram": "CIIN#", "local": "LOCALDEC", "rom": "FLASHDEC",
                   "io": "IODEC", "iack": "VECTOR", "berr": "INVALID"}
        for off in (False, True):
            if off:
                self.b.release()
                self.beat(0xD0000000, BYTE, write=1)
                bus.cycle(0xD0000000, write=1)
            for addr, fc, write in product(sorted(addresses), (5, 6, 7), (None, 0)):
                n = self.b.start(addr, fc=fc, write=write)
                expected = bus.cycle(addr, fc=fc, write=write).target
                self.assertEqual([k for k, net in targets.items() if n[net]], [expected],
                                 (hex(addr), fc, write, off))
        self.b.release()

    def test_absent_68881_for_software_fpu(self):
        # MC68030UM pp. 7-70, 7-74 and 8-10. An absent CpID 1 must
        # produce BERR alone so the CPU can raise vector 11.
        self.beat(0xD0000000, BYTE, write=3)
        for reg, write in product(range(0, 32, 2), (None, 0)):
            self.beat(0x22000 + reg, FAULT, fc=7, size=2, write=write)
        self.beat(0x22000, RAM, fc=1, size=4)
        self.beat(0xFFFFFFF5, VECTOR, fc=7)

    def test_space_size_direction_and_interrupts(self):
        bus = Bus()
        for addr, fc, size, write in product((0xD0000000, 0xE0000000, 0xFFFFFFFF,
                                               0xF0000000, 0x01000000),
                                              range(8), range(1, 5), (None, 0)):
            n = self.b.start(addr, fc=fc, size=size, write=write)
            expected = bus.cycle(addr, fc=fc, size=size, write=write)
            for key, net in (("local", "LOCALDEC"), ("io", "IODEC"), ("rom", "FLASHDEC"),
                             ("dram", "CIIN#"), ("iack", "VECTOR"), ("berr", "INVALID")):
                self.assertEqual(n[net], expected.target == key, (hex(addr), fc, size, write))
        self.b.release()
        for level in range(8):
            self.beat(0xFFFFFFF1 | (level << 1), VECTOR if level else FAULT, fc=7)
        for kwargs in ({"fc": 1}, {"size": 2}, {"size": 4}):
            self.beat(0xD0000000, FAULT, write=3, **kwargs)
        self.assertEqual((self.b.nets["ROM_OFF"], self.b.nets["LED"]), (0, 0))

    def test_timeout_arbitration(self):
        # Raw ACK before edge k-2 becomes eligible at k through U144.
        for k in range(8, 68):
            b = deepcopy(self.ready)
            b.start(0xE0000000, write=None if k % 2 else 1)
            for edge in range(-1, 69):
                b.update({"IO_ACK": int(edge >= k-2)})
                n = b.tick()
                self.check_pins(n)
                self.assertEqual(n["CIIN#"], 0)
                expected = BYTE if k < TIMEOUT else FAULT
                self.assertEqual(response(n), IDLE if edge < min(k, TIMEOUT) else expected,
                                 (k, edge))
                if edge >= 0:
                    self.assertEqual(number(n, "TC", 7), min(edge, k, TIMEOUT))
            self.assertEqual(response(b.release()), IDLE)

    def test_stale_ack_and_missing_ds(self):
        for stale in (0, 1):
            self.b.update({"IO_ACK": stale})
            trace = self.beat(0xE0000000, FAULT)
            self.assertEqual(trace[-1]["TC6"], 1)
            self.assertEqual(any(n["IO_REQ"] for n in trace), not stale)
            self.beat(0, BYTE)
        self.b.start(0xE0000000)
        for i in range(12):
            if i == 6:
                self.b.update({"IO_ACK": 0})
            self.assertEqual(response(self.b.tick()), IDLE)
        self.assertEqual(self.b.nets["IO_REQ"], 1)
        self.b.update({"IO_ACK": 1})
        for _ in range(3):
            self.b.tick()
        self.assertEqual(response(self.b.nets), BYTE)
        self.b.release()
        for address in (0xD0000000, 0x1000000, 0xF0000000):
            trace = self.beat(address, FAULT, ds=False, write=3)
            self.assertFalse(any(n["OPEN"] or n["REQ"] or n["LED"] for n in trace))

    def test_late_latch_write_cutoff(self):
        # DS1 and DS2 cost two clocks before OPEN. Last admission is at 16.
        for arrival in range(66):
            b = deepcopy(self.ready)
            b.start(0xD0000000, ds=False, write=3)
            for edge in range(-1, 68):
                if edge == arrival:
                    b.update({"DS#": 0})
                n = b.tick()
                self.check_pins(n)
                commit = arrival <= 14 and edge >= arrival + 6
                self.assertEqual((n["ROM_OFF"], n["LED"]), (commit, commit), (arrival, edge))
                if commit:
                    self.assertEqual(response(n), BYTE)
                    break
                self.assertEqual(response(n), FAULT if edge >= 64 else IDLE)

    def test_ram_grants_with_late_write_ds(self):
        waits = set()
        for delay in range(32):
            b = deepcopy(self.ready)
            for _ in range(delay):
                b.tick()
            b.start(0x1000000, write=0, ds=False)
            req = None
            for edge in range(-1, 52):
                if edge == 1:
                    b.update({"DS#": 0})
                old = b.nets.copy()
                n = b.tick()
                self.check_pins(n)
                if old["REQ"]:
                    self.assertIsNone(req)
                    req = edge
                    self.assertLessEqual(req, 8)
                if old["GO"]:
                    waits.add(edge - req)
                if response(n) == RAM:
                    self.assertEqual(n["WE#"], 0)
                    self.assertLessEqual(edge + 3, 51)
                    break
            else:
                self.fail("RAM never completed")
        self.assertEqual(waits, set(range(2, 34)))

    def test_release_and_reset_in_flight(self):
        for addr, write, clocks in ((0, None, 9), (0xD0000000, 3, 9), (0x1000000, 0, 14),
                                     (0xE0000000, None, 67)):
            b = deepcopy(self.ready)
            b.start(addr, write=write)
            for _ in range(clocks):
                b.tick()
                for pin in ("AS#", "DS#", "SUP_OK"):
                    c = deepcopy(b)
                    n = c.update({pin: 0 if pin == "SUP_OK" else 1})
                    self.assertFalse(flash_paths(n) or data_paths(n) or n["IO_REQ"])
                    # A missing-DS timeout persists until AS# is released.
                    expected = FAULT if pin == "DS#" and n["TC6"] else IDLE
                    self.assertEqual(response(n), expected)
                    if pin == "SUP_OK":
                        self.assertEqual((n["LED"], n["ROM_OFF"], n["REQ"], n["PEND"]),
                                         (0, 0, 0, 0))

    def test_budgets(self):
        low, high = supervisor_limits()
        self.assertGreater(low, 4.75)
        self.assertLess(high, 5.0)
        doc = (Path(__file__).resolve().parents[1] / "docs/local.md").read_text()
        for key, fast in margins(40).items():
            self.assertIn(f"| {key} | {margins(62.5)[key]:g} | {fast:g} |", doc)
        for t in (40, 62.5, 80):
            for key, value in margins(t).items():
                self.assertGreater(value, 0, key)
