"""SDHC fixture for real CDC frames, register conflicts and persistent media."""
from binascii import crc_hqx
import ctypes as c

from rom.sdcard import ROOT, BLOCKS
from sim.firmware import host_firmware

SECTOR = c.CFUNCTYPE(c.c_int, c.c_uint32, c.c_void_p)


class Card:
    def __init__(self, data, dev=None, capacity=ROOT+BLOCKS):
        self.dev = dev or host_firmware()
        self.data = data
        self.capacity = capacity
        self.reset()

    def reset(self):
        d = self.dev
        d.reset_fixture()
        self.reads, self.writes = [], []
        self.callback = None
        self.reader, self.writer = SECTOR(self.read), SECTOR(self.write)
        size = self.capacity//1024 - 1
        csd = b"\x40"+bytes(6)+size.to_bytes(3, "big")+bytes(6)
        d.mount_image(self.reader, csd, crc_hqx(csd, 0))
        d.mount_writer(self.writer)
        d.usb(3)
        d.media(1)
        self.poll()

    def read(self, lba, buf):
        self.reads.append(lba)
        block = self.data.get(lba, bytes(512))
        if self.callback:
            block = self.callback("read", lba, block)
        if block is None or len(block) != 512:
            return -1
        c.memmove(buf, block, 512)
        return crc_hqx(block, 0)

    def write(self, lba, buf):
        self.writes.append(lba)
        block = c.string_at(buf, 512)
        if self.callback:
            block = self.callback("write", lba, block)
        if block is None or len(block) != 512:
            return -1
        self.data[lba] = block
        return 0

    def poll(self):
        self.dev.devices()
        self.dev.poll_bus()

    def reg(self, addr, byte=None):
        value = (1 << 24) if byte is None else byte << 8
        return self.dev.exchange((1 << 25) | value | addr, 1)

    def exchange(self, frame):
        buf = c.create_string_buffer(64)
        n = self.dev.management_frame(frame, len(frame), buf)
        return buf.raw[:n]

    def park(self):
        self.reg(0x68, 1)
        self.reg(0x69, 1)
        self.poll()
        if self.reg(0x6a) != 1:
            raise RuntimeError("CPU failed to park")
