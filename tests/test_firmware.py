"""Exercise the actual C bus and worker implementations with simulated devices."""
import datetime
from pathlib import Path
import unittest

from sim.firmware import host_firmware
from scripts.southbridge import REGS, Registers

OFFER = 1 << 25
READ = 1 << 24


class FirmwareTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dev = host_firmware()

    def setUp(self):
        self.dev.reset_fixture()

    def access(self, offset, write=None):
        return self.dev.exchange(OFFER | offset | (READ if write is None else write << 8), 1)

    def set32(self, offset, word):
        for i, byte in enumerate(word.to_bytes(4, "big")):
            self.access(offset+i, byte)

    def get32(self, offset):
        return int.from_bytes(bytes(self.access(offset+i) for i in range(4)), "big")

    def finish(self):
        self.dev.devices()
        self.dev.poll_bus()

    def test_pio_and_gate_handshake(self):
        # Replace only the register handler in the Step 8 PIO peer.
        import test_southbridge as gates

        bench = gates.SouthbridgeTests()
        bench.base = gates.LocalBus()
        bench.base.boot()
        bench.setUp()
        bench.peer = gates.Peer(self.dev.exchange)
        for speed in (16, 25):
            self.assertEqual(bench.transfer(speed, 0)[2], 0x4c)
            for value in (0x55, 0xaa):
                self.assertEqual(bench.transfer(speed, 3, value)[0], gates.SUCCESS)
                result, clocks, reply = bench.transfer(speed, 3)
                self.assertEqual((result, reply), (gates.SUCCESS, value))
                self.assertLess(clocks, 64)
        bench.peer.stall = True
        self.assertEqual(bench.transfer(25, 3, 0xee)[:2], (gates.FAULT, 64))

        def drain_during_request(board, pins):
            if pins["IO_REQ"]:
                board.peer.stall = False

        self.assertEqual(bench.transfer(25, 0, hook=drain_during_request)[:2], (gates.FAULT, 64))
        self.assertEqual(bench.transfer(25, 3)[2], 0xaa)
        self.assertEqual(bench.transfer(25, 0xa0)[2], 8)

    def test_contract(self):
        for offset in range(192):
            with self.subTest(offset=hex(offset)):
                self.dev.reset_fixture()
                model = Registers()
                self.assertEqual(self.access(offset), model.access(offset))
                self.assertEqual(self.access(offset, 255), 0)
                if offset not in REGS or REGS[offset]["access"] in ("ro", "wo", "rw"):
                    model.access(offset, 255)
                    if offset == 0x32:  # No committed divisor, RUN stays off.
                        self.assertEqual(self.access(offset), 2)
                    else:
                        self.assertEqual(self.access(offset), model.access(offset))
        self.assertEqual(self.get32(0), 0x4c017f00)
        self.access(3, 0xa5)
        self.access(0xa1, 0x5a)
        self.assertEqual((self.access(3), self.access(0xa1)), (0xa5, 0x5a))

    def test_cancel_and_reset(self):
        for captured, current in ((0, 0), (OFFER, 0), (0, 1)):
            self.assertEqual(self.dev.exchange(captured | 0xff03, current), 0)
            self.assertEqual((self.access(3), self.access(0xa0)), (0, 8))
        self.access(0xa0, 8)
        self.assertEqual(self.access(0xa0), 0)
        self.access(0x41, 127)
        self.access(0x60, 1)
        self.access(0x50, 1)
        self.dev.receive_byte(0, 4)
        self.access(0x20, 45)
        self.dev.reset_fixture()
        self.finish()
        self.assertEqual([self.access(x) for x in (0x40, 0x41, 0x51, 0x61, 0xa0)], [0]*5)
        self.assertEqual(self.dev.transmit_byte(1), -1)
        self.assertEqual((self.access(0x11), self.access(0x21)), (2, 2))

    def test_serial_full_empty_and_wrap(self):
        for port, base in enumerate((0x10, 0x20)):
            self.dev.reset_fixture()
            self.dev.link_up(port)
            self.access(0x41, 1 << port)
            self.access(base+2, 1)
            for _ in range(3):
                for i in range(64):
                    self.assertTrue(self.dev.receive_byte(port, i))
                    self.access(base, 255-i)
                self.access(base, 99)
                self.assertFalse(self.dev.receive_byte(port, 64))
                self.dev.poll_bus()
                self.assertEqual(self.access(base+1), 13)
                self.assertEqual(self.dev.irq(), 1 << port)
                self.assertEqual([self.access(base) for i in range(64)], list(range(64)))
                self.assertEqual([self.dev.transmit_byte(port) for i in range(64)], list(range(255,191,-1)))
                self.assertEqual(self.dev.transmit_byte(port), -1)
                self.dev.poll_bus()  # Worker made space independently of the bus.
                self.assertTrue(self.dev.irq())  # Sticky RX overrun
                self.access(base+3, 1)
                self.assertFalse(self.dev.irq())
                self.assertEqual(self.access(base), 0)
                self.assertEqual(self.access(0xa0), 3)
            self.access(base+2, 2)
            self.assertEqual(self.dev.irq(), 1 << port)
            self.assertEqual(self.access(0x40), (1 << port) | 64)

    def send(self, data, port=2):
        for byte in data:
            self.dev.inject(port, byte)
            self.dev.pump_serial()

    def test_composite_roles(self):
        # Bind the host discovery instructions to the actual TinyUSB declarations.
        source = (Path("firmware/rp2354b") / "usb.c").read_text()
        self.assertIn('TUD_CDC_DESCRIPTOR(0, 3, 0x81, 8, 0x02, 0x82, 64)', source)
        self.assertIn('TUD_CDC_DESCRIPTOR(2, 4, 0x83, 8, 0x04, 0x84, 64)', source)
        self.assertIn('"Console", "Management"', source)
        self.assertIn('TUSB_DESC_CONFIG_ATT_SELF_POWERED', source)
        self.dev.usb(3)
        data = b"\x00\xff?\nRESET 68030\nFLASH 68030\nSD\n"
        for i, byte in enumerate(data):
            self.access(0x10, byte)
            self.dev.inject(0, byte)
            if i == 2:
                self.dev.inject(2, ord("?"))
            self.dev.pump_serial()
        self.assertEqual(bytes(self.access(0x10) for _ in data), data)
        self.assertEqual(bytes(self.dev.output_byte(0, i) for i in range(len(data))), data)
        self.assertEqual(bytes(self.dev.output_byte(2, i) for i in range(7)), b"leo68k ")
        self.send(b"RESET 68")
        self.dev.usb(1)
        self.send(b"ok", 0)
        self.assertEqual(bytes(self.access(0x10) for _ in range(2)), b"ok")
        self.dev.usb(3)
        self.send(b"030\n")
        self.assertEqual(self.dev.pulses(), 0)
        self.assertFalse(self.access(0x11) & 0x10)

    def test_flash_transport(self):
        self.dev.usb(3)
        self.send(b"FLASH 68030\n")  # active console
        self.assertEqual(self.dev.output_byte(2, 0), ord("b"))
        self.dev.usb(2)
        self.send(b"FLASH 68030\r\n")
        self.assertEqual(bytes(self.dev.output_byte(2, i) for i in range(6, 18)), b"FLASH LINK\r\n")
        self.dev.pump_serial()
        for _ in range(12):
            self.dev.poll_bus()
        self.assertEqual(self.access(0x11) & 0x14, 0x14)
        self.dev.usb(3)
        self.send(b"X", 0)
        data = b"RESET 68030\n\x00\xff"
        self.send(data)
        self.assertEqual(bytes(self.access(0x10) for _ in data), data)
        self.dev.usb(0)
        self.dev.pump_serial()
        self.dev.usb(2)
        self.send(b"RESET 68030\n")
        self.assertEqual(self.dev.pulses(), 0)

    def test_management_reset(self):
        self.dev.usb(3)
        key = b"RESET 68030"
        for port in (0, 1):
            self.send(key + b"\n", port)
        for bad in (b"reset 68030", key + b" ", key + b"\x00", key[:-1],
                    b"X" * 256 + key, key + b"\r\r", b"R?ESET 68030"):
            self.send(bad + b"\n")
        for state in ((0, 0, 0), (1, 1, 0), (1, 2, 0), (1, 0, 1)):
            self.dev.reset_conditions(*state)
            self.send(key + b"\n")
        self.dev.reset_conditions(1, 0, 0)
        self.send(key)
        self.dev.advance(1000000)
        self.send(b"\n")
        self.send(key)
        self.dev.usb(0)
        self.dev.pump_serial()
        self.dev.usb(3)
        self.send(b"\n")
        self.assertEqual(self.dev.pulses(), 0)
        self.send(key + b"\r\n")
        self.assertEqual(self.dev.pulses(), 0b101010)
        # Move the 32-bit microsecond clock to 100 us before wrap.
        self.dev.advance((1 << 32) - 1000000 - 100)
        self.send(key)
        self.dev.advance(500)
        self.send(b"\n")
        self.assertEqual(self.dev.pulses(), 0b101010101010)

    def test_ports_during_sd_timeout(self):
        self.dev.media(2)
        self.dev.usb(3)
        self.dev.inject(0, 0x41)
        self.dev.inject(1, 0x7e)
        self.dev.inject(2, ord("?"))
        self.access(0x10, 0x42)
        self.access(0x20, 0x7d)
        self.set32(0x64, 258)
        self.access(0x60, 1)
        self.finish()
        self.assertEqual(self.access(0x62), 4)
        self.assertEqual((self.access(0x10), self.access(0x20)), (0x41, 0x7e))
        self.assertEqual([self.dev.output_byte(i, 0) for i in (0, 1)], [0x42, 0x7d])
        message = b"leo68k ready=1 media=1 service=123\r\n"
        self.assertEqual(bytes(self.dev.output_byte(2, i) for i in range(len(message))), message)
        self.assertEqual(self.dev.output_byte(2, len(message)), -1)
        self.assertEqual((self.access(0x11), self.access(0x21)), (6, 6))
        self.dev.usb(0)
        self.dev.advance(30000000)
        self.dev.pump_serial()
        self.dev.poll_bus()
        self.assertEqual((self.access(0x11), self.access(0x21)), (2, 2))

    def test_bus_during_concurrent_sd_and_serial(self):
        # ctypes releases the GIL for the real C worker. Keep the token
        # pending through the bus burst so overlap is deterministic.
        import threading
        import time

        self.dev.usb(3)
        self.dev.media(1)
        self.dev.rtc_online(0)
        self.access(0x41, 0x7f)
        self.access(0x31, 1)
        self.access(0x32, 3)
        self.set32(0x64, 258)
        for port in (0x10, 0x20):
            self.access(port+2, 1)
        for block in range(64):
            self.dev.inject(0, block)
            self.dev.inject(1, 255-block)
            self.access(0x10, block)
            self.access(0x20, 255-block)
            self.access(0x50, 1)  # Absent RTC, still complete the request.
            self.access(0x60, 1)
            self.dev.block_token(1)
            worker = threading.Thread(target=self.dev.devices)
            worker.start()
            try:
                limit = time.monotonic() + 5
                while not self.dev.token_pending():
                    self.assertTrue(worker.is_alive() and time.monotonic() < limit)
                    time.sleep(.0001)
                for i in range(128):
                    self.dev.sample((i >> 3) & 3)
                    self.dev.poll_bus()
                    self.access(3, i ^ block)
                    self.assertEqual(self.access(3), i ^ block)
                    self.assertEqual(self.access(0x61) & 0x11, 1)
                    self.assertEqual(self.access(0x42), self.dev.irq())
                self.assertEqual(self.access(0x42) & 0x2f, 0x2f)
                self.assertEqual((self.access(0x10), self.access(0x20)), (block, 255-block))
            finally:
                self.dev.block_token(0)
                worker.join(5)
                self.assertFalse(worker.is_alive())
            self.dev.poll_bus()
            self.assertEqual(self.access(0x61), 26)
            self.assertEqual(bytes(self.access(0x63) for _ in range(512)), bytes(range(256))*2)
            self.assertEqual([self.dev.output_byte(i, block) for i in (0, 1)], [block, 255-block])
            self.assertEqual(self.access(0xa0), 0)

    def test_grounded_panel_switches(self):
        # J8 open, SW1 to ground, both grounded, then both open.
        for pins, pressed, changed in [(3, 0, 0), (1, 2, 2), (0, 3, 1), (3, 0, 3)]:
            for _ in range(8):
                self.dev.sample(pins)
            self.assertEqual(self.access(0x80), pressed)
            self.assertEqual(self.access(0x82), changed)
            self.access(0x82, 3)

    def test_interleaved_debounce(self):
        # Every eight-sample pattern on one input while the other settles.
        state = 0
        history = [0] * 8
        for pattern in range(256):
            for bit in range(8):
                pressed = ((pattern >> bit) & 1) | ((pattern & 1) << 1)
                history = history[1:] + [pressed]
                old = state
                for mask in (1, 2):
                    if all(sample & mask for sample in history):
                        state |= mask
                    if not any(sample & mask for sample in history):
                        state &= ~mask
                self.dev.sample(3 ^ pressed)
                self.assertEqual(self.access(0x80), state)
                self.assertEqual(self.access(0x82), old ^ state)
                self.access(0x82, 3)

    def test_tick_snapshot_and_panel(self):
        self.access(0x41, 0x24)
        self.access(0x31, 1)
        self.access(0x32, 3)
        self.dev.set_ticks(0xfffffffe)
        self.dev.sample(0b10)
        self.assertEqual(self.access(0x34), 255)
        self.dev.sample(0b11)
        self.assertEqual(self.access(0x37), 255)
        self.assertEqual(self.get32(0x34), 0)
        self.assertEqual(self.access(0x33), 3)
        self.access(0x30, 1)  # Shadow only
        for _ in range(7):
            self.dev.sample(0b10)
        self.assertEqual(self.access(0x80), 0)
        self.assertEqual(self.get32(0x34), 7)
        self.dev.sample(0b10)
        self.assertEqual(self.access(0x80), 1)
        self.assertEqual(self.dev.irq(), 0x24)
        self.access(0x33, 3)
        self.assertEqual(self.access(0x42), 0x20)
        self.access(0x82, 1)
        self.assertFalse(self.dev.irq())
        self.access(0x31, 0)
        self.access(0x32, 1)
        for _ in range(255):
            self.dev.sample(0b11)
        self.assertEqual(self.access(0x33), 0)
        self.assertEqual(self.access(0x82), 1)
        self.dev.sample(0b11)
        self.assertEqual((self.access(0x32), self.access(0x33)), (0, 1))

    def test_rtc(self):
        self.dev.rtc_online(1)
        self.dev.rtc_reg(15, 128)
        self.access(0x41, 8)
        for seconds in (946684800, 1709164800, 4102444799):
            self.set32(0x52, seconds)
            self.access(0x50, 2)
            self.access(0x52, 0)
            self.assertEqual(self.access(0x51), 1)
            self.assertEqual(self.access(0xa0), 4)
            self.finish()
            self.assertEqual(self.dev.irq(), 8)
            self.assertEqual(self.access(0x51), 2)
            self.access(0x51, 2)
            self.assertFalse(self.dev.irq())
            self.set32(0x52, 0)
            self.access(0x50, 1)
            self.finish()
            self.assertEqual(self.get32(0x52), seconds)
        self.dev.rtc_reg(2, 0x52)  # 12 AM
        self.access(0x50, 1)
        self.finish()
        expected = datetime.datetime(2099, 12, 31, 0, 59, 59, tzinfo=datetime.UTC)
        self.assertEqual(self.get32(0x52), int(expected.timestamp()))
        for reg, value in [(0, 0x6a), (5, 0), (15, 128)]:
            self.dev.rtc_reg(reg, value)
            self.access(0x50, 1)
            self.finish()
            self.assertEqual(self.access(0x51), 4)
            self.dev.rtc_reg(reg, 1)
        for seconds in (946684799, 4102444800):
            self.set32(0x52, seconds)
            self.access(0x50, 2)
            self.finish()
            self.assertEqual(self.access(0x51), 4)
        self.dev.rtc_online(0)
        self.access(0x50, 1)
        self.finish()
        self.assertEqual(self.access(0x51), 4)

    def test_sd_read_and_busy(self):
        self.dev.media(1)
        self.set32(0x64, 0x102)
        self.access(0x41, 16)
        self.access(0x60, 1)
        self.access(0x67, 8)
        self.access(0x68, 1)
        self.assertEqual(self.access(0x63), 0)
        self.assertEqual(self.access(0xa0), 4)
        self.assertEqual(self.access(0x61), 1)
        self.dev.devices()
        self.assertEqual(self.access(0x61), 1)
        self.dev.poll_bus()
        self.assertEqual(self.access(0x61), 26)
        self.assertEqual(self.dev.irq(), 16)
        self.access(0x61, 255)
        self.assertFalse(self.dev.irq())
        self.assertEqual(self.access(0x61), 24)
        self.assertEqual(bytes(self.access(0x63) for _ in range(512)), bytes(range(256))*2)
        self.assertEqual(self.access(0x61), 8)
        self.assertEqual(self.access(0x63), 0)
        self.assertEqual(self.access(0x62), 5)
        self.access(0x68, 1)
        self.assertEqual((self.access(0x61), self.access(0x62)), (8, 0))

    def test_event_interrupt_lifetime(self):
        self.access(0x41, 0x7f)
        self.access(0x31, 1)
        self.access(0x32, 3)
        for _ in range(8):
            self.dev.sample(0)
        self.access(0x50, 255)
        self.access(0x60, 2)
        self.assertEqual(self.access(0x40), 0x7c)
        self.access(0x33, 1)  # MISSED still set
        self.access(0x82, 1)  # Other switch still latched
        self.assertEqual(self.access(0x42), 0x7c)
        self.access(0x33, 2)
        self.access(0x82, 2)
        self.access(0x51, 2)  # ERROR still set
        self.assertEqual(self.dev.irq(), 0x58)
        self.access(0x50, 1)
        self.access(0x68, 1)
        self.access(0xa0, 0xff)
        self.assertEqual(self.dev.irq(), 0)

    def test_sd_requires_crc_and_compatible_ocr(self):
        for mode in range(8, 13):
            with self.subTest(mode=mode):
                self.dev.reset_fixture()
                self.dev.media(mode)
                self.set32(0x64, 258)
                self.access(0x60, 1)
                self.finish()
                self.assertEqual(self.access(0x61), 12)  # MEDIA | ERROR
                self.assertEqual(self.access(0x62), 5)   # SD_PROTOCOL

    def test_sd_errors(self):
        for mode, lba, error in [(0,0,1), (1,1024,2), (2,258,4), (3,258,3), (4,258,4)]:
            self.dev.reset_fixture()
            self.dev.media(mode)
            self.set32(0x64, lba)
            self.access(0x60, 1)
            self.finish()
            self.assertEqual(self.access(0x61), 4 | (8 if mode else 0))
            self.assertEqual(self.access(0x62), error)
        for cmd in (2, 255):
            self.access(0x60, cmd)
            self.assertEqual(self.access(0x62), 5)
