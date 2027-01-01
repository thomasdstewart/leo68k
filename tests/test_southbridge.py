"""Bus contract checks with the actual local and interface gate lists."""
from copy import deepcopy
from itertools import product
import unittest

from scripts.bus import Bus, FC, MAP, REGIONS, TIMEOUT, bounds
from scripts.local import LocalBus, boot_trace, response
from scripts.southbridge import (CHIPS, GPIO, IRQ, PINS, PIO, REGS, SPEC,
                                Interface, Registers, level_margins, margins, table)
from sim.parts import load_table

IO = bounds(REGIONS["io"])[0]
IDLE, SUCCESS, FAULT = (3, 1, 1), (2, 1, 1), (3, 0, 1)


class Peer:
    """Replay the eight-instruction PIO loop with two input sync stages.

    A test handler responds after the allocated service time. A stalled
    handler can resume after the processor has abandoned a transfer.
    """
    def __init__(self, handler=None):
        self.handler = handler
        self.regs = Registers()
        self.sync = [0, 0]
        self.pc = self.delay = self.ack = self.reply = self.calls = 0
        self.stall = False

    def step(self, pins):
        self.sync.append(pins)
        pins = self.sync.pop(0)
        if self.delay:
            self.delay -= 1
            return
        if self.pc == 0:
            if not pins & (1 << 26):
                return
            self.delay = 7
        elif self.pc == 1:
            self.word = pins & 0x3ffffff
        elif self.pc == 2:
            self.delay = PIO["service_cycles"]
        elif self.pc == 3:
            if self.stall:
                return
            self.calls += 1
            self.result = 0
            if self.handler is not None:
                self.result = self.handler(self.word, bool(pins & (1 << 25)))
            elif self.word & pins & (1 << 25):
                value = None if self.word & (1 << 24) else (self.word >> 8) & 255
                self.result = self.regs.access(self.word & 255, value)
            else:
                self.regs.data["diag_flags"] |= 8
        elif self.pc == 4:
            self.reply = self.result
            self.delay = 3
        elif self.pc == 5:
            self.ack = 1
            self.delay = 3
        elif self.pc == 6:
            if pins & (1 << 26):
                return
        else:
            self.ack = 0
        self.pc = (self.pc+1) % 8


class SouthbridgeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = LocalBus()
        cls.base.boot()

    def setUp(self):
        self.cpu = deepcopy(self.base)
        self.port = Interface()
        self.peer = Peer()
        self.ready = True
        self.irq = False

    def connect(self, n):
        out = self.port.settle(n, ready=self.ready, ack=self.peer.ack,
                               data=self.peer.reply, irq=self.irq)
        self.cpu.update({"IO_ACK": out["IO_ACK"]})
        if out["TO_CPU"]:
            self.assertTrue(n["IO_DONE"] and n["IO_READ"])
        if out["TO_RP"]:
            self.assertTrue(n["IO_REQ"] and not n["RW"])
        return out

    def transfer(self, mhz, offset, write=None, hook=None):
        n = self.cpu.start(IO+offset, write=write)
        accepted = decision = None
        sm_time = 0
        for edge in range(TIMEOUT+10):
            while sm_time < (edge+1)*1000/mhz:
                if hook:
                    hook(self, n)
                out = self.connect(n)
                pins = (out["PENDING"] << 26 | out["OFFER"] << 25 | n["RW"] << 24 |
                        ((write or 0) << 8 if out["TO_RP"] else 0) | offset)
                if self.ready:
                    self.peer.step(pins)
                sm_time += 1000/PIO["clock_mhz"]
            n = self.cpu.tick()
            out = self.connect(n)
            if accepted is None and n["ACCEPT"]:
                accepted = edge
            self.assertIn(response(n), (IDLE, SUCCESS, FAULT))
            if response(n) != IDLE:
                if decision is None:
                    decision = edge
                    kind = response(n)
                self.assertEqual(response(n), kind)
                self.assertEqual(bool(out["TO_CPU"]), kind == SUCCESS and write is None)
                if edge == decision+2:
                    idle = self.connect(self.cpu.release())
                    self.assertFalse(idle["TO_CPU"] or idle["TO_RP"] or idle["IO_ACK"])
                    return kind, decision-accepted, self.port.reply
        self.fail("unterminated transfer")

    def test_pio_and_pin_allocations(self):
        self.assertEqual(len(PINS), 12)
        for ref, part, p in PINS:
            self.assertEqual(p[len(p)//2], "GND", ref)
            self.assertEqual(p[-1], "3V3" if "LVC" in part else "VCC", ref)
        self.assertEqual([int(g["gpio"]) for g in GPIO], list(range(48)))
        self.assertEqual([int(g["pin"]) for g in GPIO],
                         [77,78,79,80,1,2,3,4,6,7,8,9,11,12,13,14,*range(16,24),
                          25,26,27,28,*range(36,41),*range(42,50),*range(52,59)])
        self.assertEqual([g["function"] for g in GPIO[32:40]],
                         ["SPI0","SIO","SPI0","SPI0","UART1","UART1","I2C1","I2C1"])
        self.assertEqual([g["signal"] for g in GPIO[24:31]],
                         ["P_RW","P_OFFER","P_PENDING","P_RESET#","RAW_ACK","RP_READY","RP_IRQ"])
        self.assertEqual([g["direction"] for g in GPIO[:31]],
                         ["in"]*16 + ["out"]*8 + ["in"]*4 + ["out"]*3)
        for i, pin in enumerate((2,4,6,8,11,13,15,17)):
            self.assertEqual(CHIPS["U191"][pin], f"A{i}")
            self.assertEqual(CHIPS["U191"][20-pin], GPIO[i]["signal"])
            self.assertEqual(CHIPS["U189"][2+i], f"D{24+i}")
            self.assertEqual(CHIPS["U189"][18-i], GPIO[i+8]["signal"])
            self.assertEqual(CHIPS["U190"][19-i], GPIO[i+8]["signal"])
            self.assertEqual(CHIPS["U190"][2+i], GPIO[i+16]["signal"])
        for i in range(4):
            self.assertEqual(CHIPS["U192"][18-i*2], GPIO[i+24]["signal"])
        self.assertEqual([PIO[k] for k in ("block","sm","gpio_base","in_base","in_count",
                                          "out_base","out_count","set_base","set_count")],
                         [0,0,0,0,26,16,8,28,1])
        self.assertFalse(PIO["sync_bypass"])
        program = [s.strip() for s in (SPEC/"southbridge.pio").read_text().splitlines()
                   if s.strip() and s.strip()[0] not in ";."]
        self.assertEqual(program, ["wait 1 gpio 26 [7]", "in pins, 26", "push block", "pull block",
                                   "out pins, 8 [3]", "set pins, 1 [3]", "wait 0 gpio 26", "set pins, 0"])

    def test_register_image_and_permissions(self):
        self.assertEqual(len(REGS), len(table("southbridge.csv")))
        regs = Registers()
        for addr in range(256):
            result = Bus().cycle(IO+addr)
            if addr >= 192:
                self.assertEqual(result.target, "berr")
                with self.assertRaises(ValueError):
                    regs.access(addr)
                continue
            self.assertEqual(result.target, "io")
            initial = {0:0x4c, 1:1, 2:127, 0x11:2, 0x21:2}.get(addr, 0)
            self.assertEqual(regs.access(addr), initial)
            regs.access(addr, 255)
            if addr not in REGS or REGS[addr]["access"] in ("ro","wo","fifo"):
                self.assertEqual(regs.access(addr), initial)
            regs = Registers()
        for offset, row in REGS.items():
            self.assertIn(row["access"], ("rw","ro","wo","fifo","w1c"))
            block = row["name"].split("_")[0]
            block = {"irq":"interrupt","diag":"diagnostics","panel":"gpio"}.get(block, block)
            start, end = MAP["io_blocks"][block if offset >= 16 else "config"]
            self.assertTrue(start <= offset <= end < 192)
        regs.data["sd_status"] = 31
        regs.access(0x61, 255)
        self.assertEqual(regs.access(0x61), 25)

    def test_mask_and_local_iack(self):
        regs = Registers()
        self.assertEqual(IRQ["level"], 2)
        # Enable TX space on the two empty UARTs. Other sources latch events.
        for i, (offset, bits) in enumerate(((0x12,2), (0x22,2), (0x33,1), (0x51,2),
                                              (0x61,4), (0x82,1), (0xa0,8))):
            regs.data[REGS[offset]["name"]] = bits
            self.assertEqual(regs.access(0x40), 1 << i)
            regs.access(0x41, 0)
            self.assertFalse(regs.access(0x42))
            regs.access(0x41, 255)
            self.irq = bool(regs.active)
            address = 0xfffffff1 | (IRQ["level"] << 1)
            for n in self.cpu.beat(address, fc=FC["cpu"]):
                out = self.connect(n)
                self.assertFalse(out["IPL1#"] or out["OFFER"] or out["TO_CPU"])
            self.assertEqual(response(n), (3, 1, 0))
            self.assertEqual(Bus().cycle(address, fc=7).vector, 26)
            self.assertEqual(regs.access(0x42), 1 << i)
            regs.access(offset, 0 if i < 2 else bits)
            self.assertEqual(regs.active, 0)
        regs.data["timer_status"] = 1
        regs.data["sd_status"] = 2
        self.assertEqual(regs.active, 0x14)
        regs.access(0x33, 1)
        self.assertEqual(regs.active, 0x10)
        self.ready = False
        self.assertTrue(self.connect(self.cpu.release())["IPL1#"])

    def test_both_clocks_and_all_data_bits(self):
        for mhz in (16, 25):
            for value in (0x00,0x55,0xaa,0xff):
                self.assertEqual(self.transfer(mhz, 3, value)[0], SUCCESS)
                kind, elapsed, reply = self.transfer(mhz, 3)
                self.assertEqual((kind, reply), (SUCCESS, value))
                self.assertLess(elapsed, TIMEOUT)
            self.assertEqual(self.transfer(mhz, 0)[2], 0x4c)
        self.assertEqual(self.peer.calls, 18)

    def test_absence_and_local_recovery(self):
        self.ready = False
        for mhz, write in product((16,25), (None, 0xff)):
            self.assertEqual(self.transfer(mhz, 0x10, write)[:2], (FAULT, TIMEOUT))
            self.assertFalse(self.port.n["PENDING"])
            self.assertEqual(response(self.cpu.beat(0x01000000, size=4)[-1]), (0,1,1))
        self.assertEqual(len(list(boot_trace(self.cpu))), 12)
        self.assertEqual(self.peer.calls, 0)

    def test_late_reply_cannot_complete_next_beat(self):
        self.peer.stall = True
        self.assertEqual(self.transfer(25, 3, 0x55)[:2], (FAULT, TIMEOUT))
        self.assertEqual(self.port.n["PENDING"], 1)
        def resume(board, n):
            if n["IO_REQ"]:
                board.peer.stall = False
        self.assertEqual(self.transfer(25, 0, hook=resume)[:2], (FAULT, TIMEOUT))
        self.assertEqual(self.peer.calls, 1)
        self.assertEqual(self.peer.regs.data["diag_flags"], 8)
        kind, _, reply = self.transfer(25, 3)
        self.assertEqual((kind, reply), (SUCCESS, 0))

    def test_rp_reset_during_handshake(self):
        def reset(board, n):
            if board.port.n["PENDING"]:
                board.ready = False
                board.peer = Peer()
        for mhz, write in product((16,25), (None, 0x5a)):
            self.ready = True
            self.assertEqual(self.transfer(mhz, 3, write, reset)[:2], (FAULT, TIMEOUT))
            self.assertFalse(self.port.n["PENDING"] or self.port.n["ARMED"])
            self.ready = True
            self.assertEqual(self.transfer(mhz, 3)[2], 0)

    def test_reply_survives_rp_reset_after_ack(self):
        def reset(board, n):
            if n["IO_DONE"]:
                board.ready = False
                board.peer = Peer()
        kind, _, reply = self.transfer(25, 0, hook=reset)
        self.assertEqual((kind, reply), (SUCCESS, 0x4c))
        self.assertFalse(self.ready)

    def test_stale_high_ack(self):
        self.peer.ack = 1
        self.assertEqual(self.transfer(25, 0)[:2], (FAULT, TIMEOUT))
        self.assertEqual(self.peer.calls, 0)
        self.peer.ack = 0
        self.assertEqual(self.transfer(25, 0)[2], 0x4c)

    def test_cpu_reset_instruction(self):
        self.cpu.beat(0xd0000000, write=3)
        self.connect(self.cpu.start(IO+3))
        for _ in range(8):
            out = self.connect(self.cpu.tick())
        self.assertTrue(out["PENDING"])
        # F12 is open collector. Pull only the sensed line low.
        out = self.connect(dict(self.cpu.nets, **{"CPU_RESET#": 0}))
        self.assertFalse(out["PERIPH_OK"] or out["OFFER"] or out["PENDING"])
        self.assertTrue(self.cpu.nets["ROM_OFF"] and self.cpu.nets["LED"])
        self.assertTrue(self.cpu.nets["CPU_OK"])

    def test_power_loss_without_another_clock(self):
        # Model the SUP_OK edge after MR# propagation. No RP cooperation,
        # CPU tick or PIO service is allowed between the fault and isolation.
        for write, ack, phase in product((None, 0x80), (False, True), range(13)):
            with self.subTest(write=write, ack=ack, phase=phase):
                self.setUp()
                self.connect(self.cpu.start(IO+3, write=write))
                for tick in range(phase):
                    self.peer.ack = ack and tick >= 8
                    self.connect(self.cpu.tick())
                out = self.connect(self.cpu.update({"SUP_OK": 0}))
                self.assertEqual(response(self.cpu.nets), IDLE)
                self.assertTrue(out["BUS_OE#"] and out["READ_OE#"])
                self.assertFalse(any(out[k] for k in ("PENDING", "OFFER", "IO_ACK", "TO_RP", "TO_CPU")))

    def test_reset_while_cancelled_reply_drains(self):
        # Force the previous PENDING across the next OPEN. With no further
        # clock, neither loss of READY nor CPU reset may pass a delayed ACK.
        for cause, write, phase in product(('RP_READY', 'CPU_RESET#', 'SUP_OK'),
                                           (None, 0x55), range(10)):
            with self.subTest(cause=cause, write=write, phase=phase):
                self.setUp()
                self.peer.stall = True
                self.assertEqual(self.transfer(16, 3, write)[:2], (FAULT, TIMEOUT))
                self.assertTrue(self.port.n['PENDING'])
                out = self.connect(self.cpu.start(IO+3, write=write))
                for _ in range(phase):
                    out = self.connect(self.cpu.tick())
                    self.assertFalse(out['OFFER'] or out['IO_ACK'])
                if cause == 'RP_READY':
                    self.ready = False
                elif cause == 'SUP_OK':
                    self.cpu.update({'SUP_OK': 0})
                n = self.cpu.nets.copy()
                if cause == 'CPU_RESET#':
                    n[cause] = 0
                for ack in (False, True, False):
                    self.peer.ack = ack
                    out = self.connect(n)
                    self.assertFalse(any(out[k] for k in
                                         ('PENDING', 'ARMED', 'OFFER', 'IO_ACK', 'TO_RP', 'TO_CPU')))
                    self.assertEqual(response(self.cpu.nets), IDLE)

    def test_external_reset_in_flight(self):
        for write, ack in product((None, 0x80), (False, True)):
            self.cpu = deepcopy(self.base)
            self.port = Interface()
            self.peer = Peer()
            self.connect(self.cpu.start(IO+3, write=write))
            for _ in range(8):
                out = self.connect(self.cpu.tick())
            self.assertTrue(out["PENDING"])
            self.peer.ack = ack
            for _ in range(4):
                out = self.connect(self.cpu.tick())
            self.assertEqual(bool(out["IO_DONE"]), ack)
            out = self.connect(self.cpu.update({"SUP_OK":0}))
            self.assertFalse(any(out[k] for k in ("PENDING","OFFER","TO_RP","TO_CPU","IO_ACK")))
            self.assertEqual(response(self.cpu.nets), IDLE)
            self.assertTrue(out["IPL1#"])
            self.assertEqual(self.cpu.nets["ROM_OFF"], 0)

    def test_loads_and_timing(self):
        for path, high, low in level_margins():
            self.assertGreaterEqual(min(high, low), 0.1, path)
        self.assertGreaterEqual(3.3*0.95, 3.135)
        self.assertLessEqual(3.3*1.05, 3.6)
        for mhz in (16,25):
            self.assertGreater(min(margins(mhz).values()), 0)
        for net, _, pf, limit, pins in load_table(LocalBus.packages):
            self.assertLessEqual(pf, limit, net)
            if net in ("D24","D25"):
                self.assertIn("U189.", pins)
                self.assertEqual(pf, 50)
