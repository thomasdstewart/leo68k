"""Step 15D. Functional board for the supervisor CPU, boot ROM and RP firmware."""
import binascii
import ctypes
from functools import lru_cache
import os
import struct
import subprocess

import unicorn as uc

from scripts.bus import Bus, FC, IACK, LATCH
from scripts.southbridge import CONTRACT, IRQ
from sim.bringup import IO, LOCAL, ROM, LAST, TOP, start_board
from sim.firmware import host_firmware
from sim.m68030 import A0, CPU, PC, SP, SR
from sim.pmmu import DATA, PROGRAM, MASK, PAGE, Fault, Unsupported


def symbols(elf):
    prefix = os.environ.get("CROSS_COMPILE", "m68k-linux-gnu-")
    output = subprocess.check_output([prefix + "nm", "--defined-only", elf], text=True)
    return {name: int(addr, 16) for addr, _, name in map(str.split, output.splitlines())}


@lru_cache(maxsize=2)
def reset_reads(image):
    # Reuse only immutable pin samples, never a live gate or CPU instance.
    _, reads = start_board(image)
    return tuple(reads)


class Bridge:
    def __init__(self, card):
        self.dev = dev = host_firmware()
        dev.reset_fixture()
        self.console, self.network = bytearray(), bytearray()
        self.reads = []
        if card is not None:
            block = CONTRACT["block_bytes"]
            if len(card) % block:
                raise ValueError("incomplete SD sector")

            @ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_uint32, ctypes.c_void_p)
            def sector(lba, buffer):
                self.reads.append(lba)
                data = card[lba*block:(lba+1)*block]
                if len(data) != block:
                    return -1
                ctypes.memmove(buffer, data, block)
                return binascii.crc_hqx(data, 0)

            self.reader = sector  # Pin the callback while the card is mounted.
            # CSD v2 advertises (C_SIZE + 1) groups of 1024 sectors.
            c_size = max(0, (len(card) - 1) // (block * 1024))
            if c_size >= 1 << 22:
                raise ValueError("card too large for SDHC/SDXC")
            csd = b"\x40" + bytes(6) + c_size.to_bytes(3, "big") + bytes(6)
            dev.mount_image.restype = None
            dev.mount_image.argtypes = [type(sector), ctypes.c_char_p, ctypes.c_uint16]
            dev.mount_image(sector, csd, binascii.crc_hqx(csd, 0))
            dev.media(1)
        dev.devices()
        dev.poll_bus()

    def receive(self, port, data):
        if port not in (0, 1):
            raise ValueError("expected console or network port")
        if port == 0:
            self.dev.usb(1)
        self.dev.link_up(port)
        for byte in data:
            if not self.dev.receive_byte(port, byte):
                raise BufferError("RX FIFO full")
        self.dev.poll_bus()

    def transfer(self, offset, value):
        request = (1 << 25) | offset | ((1 << 24) if value is None else value << 8)
        result = self.dev.exchange(request, 1)
        # Deterministic worker schedule. Expose BUSY for one bus access
        # before polling completion of any newly submitted job.
        for port, output in enumerate((self.console, self.network)):
            while (byte := self.dev.transmit_byte(port)) >= 0:
                output.append(byte)
        self.dev.poll_bus()
        self.dev.devices()
        return result


class Board(CPU):
    def __init__(self, rom, *, jp2=True, card=None):
        super().__init__(TOP)
        self.bus = Bus()
        self.rp = None if jp2 else Bridge(card)
        self.ready = None if jp2 else 0
        self.cycles = []
        self.flat = False
        self.device_page = None
        self.port = ctypes.create_string_buffer(PAGE)
        self.sym = symbols(rom.with_suffix(".elf"))
        self.image = rom.with_suffix(".bin").read_bytes()
        if len(self.image) != LAST - ROM + 1:
            raise ValueError("wrong ROM size")
        self.flash = ctypes.create_string_buffer(self.image)
        self.reset_reads = reset_reads(self.image)
        data = bytearray()
        for _, addr, siz, offset, byte, _ in self.reset_reads:
            beat = self.bus.cycle(addr, fc=PROGRAM, size=siz or 4)
            if (beat.target, beat.offset, self._access(addr, 1, fc=PROGRAM)) != ("rom", offset, byte):
                raise ValueError("reset decode disagrees with local gates")
            data.append(byte)
        sp, pc, prefetch = struct.unpack(">III", data)
        if (sp, pc, prefetch) != (TOP, ROM + 8, 0x4e714e71):
            raise ValueError("unexpected ROM vectors or prefetch")
        self.core.reg_write(SP, sp)
        self.core.reg_write(PC, pc)

    def _unmap_all(self):
        if self.flat:
            self.core.mem_unmap(0, TOP)
            self.core.mem_unmap(ROM, len(self.image))
            self.flat = False
        super()._unmap_all()

    def sweep(self):
        """Execute the two full DRAM sweeps without per-instruction Python calls."""
        u = self.core
        start, end = self.sym["fill"], self.sym["copy"]
        self.run(u.reg_read(PC), start)
        if self.bus.cycle(0).target != "dram" or self.mmu.tc or u.reg_read(SR) & 0x700 != 0x700:
            raise Unsupported("unexpected state before cold RAM test")
        self._unmap_all()
        u.mem_map_ptr(0, TOP, uc.UC_PROT_ALL, self.base)
        # The dual-slot loader spans multiple pages. Keep the fixed high
        # ROM resident and executable until translation starts. Unicorn
        # 2.1 can crash upgrading a page first read as data during MMIO.
        u.mem_map_ptr(ROM, len(self.image), uc.UC_PROT_READ | uc.UC_PROT_EXEC,
                      ctypes.addressof(self.flash))
        self.flat = True
        self._native(start, end, 10)

    def _native(self, start, end, seconds):
        """Bounded execution of masked, untranslated ROM loops."""
        u = self.core
        u.hook_del(self.code_hook)
        try:
            u.ctl_remove_cache(ROM, LAST)
            u.emu_start(start, end, timeout=seconds * 1_000_000)
            if u.reg_read(PC) != end:
                raise TimeoutError(f"ROM at {u.reg_read(PC):08x}")
        finally:
            self.code_hook = u.hook_add(uc.UC_HOOK_CODE, self._instruction)
            u.ctl_remove_cache(ROM, LAST)

    def load(self, entry):
        """Run the monitor's load/go path for large, validated images.

        Keep the CPU adapter for cold start and launch. Only the monitor
        command loop uses native MMIO callbacks to avoid creating a host
        mapping and a trace object for every byte of the image.
        """
        u = self.core
        self.run(u.reg_read(PC), self.sym["monitor_start"])
        if not self.flat or not self.rp or self.ready != 0 or self.mmu.tc or u.reg_read(SR) & 0x700 != 0x700:
            raise Unsupported("monitor needs a responsive peer and masked interrupts")

        def transfer(offset, size, value):
            beat = self.bus.cycle(IO + offset, size=size, write=value)
            if beat.target != "io" or not beat.inhibit:
                raise Unsupported(f"bad monitor transfer at {offset:02x}")
            return self.rp.transfer(beat.offset, value)

        def read(cpu, offset, size, _):
            return transfer(offset, size, None)

        def write(cpu, offset, size, value, _):
            transfer(offset, size, value)

        # Keep ROM resident throughout the native loop. Refilling the
        # executable mapping during MMIO can crash Unicorn 2.1.
        super()._unmap_all()
        u.mmio_map(IO, PAGE, read, None, write, None)
        try:
            self._native(self.sym["monitor_start"], self.sym["launch"], 180)
        finally:
            u.mem_unmap(IO, PAGE)
        self.run(self.sym["launch"], entry)

    def _physical(self, pos, size, value, fc):
        # Control operands, exception frames and RTE's buffered store.
        if pos & MASK in (LOCAL, IO):
            if size > 4:
                raise Unsupported("wide control operand on byte port")
            return self._device(pos, size, value, fc)
        beat = self.bus.cycle(pos, size=min(size, 4), fc=fc, write=value)
        if beat.target == "rom":
            return int.from_bytes(self.image[beat.offset:beat.offset+size], "big")
        if beat.target != "dram":
            raise Fault(pos, fc, value is not None)
        return super()._physical(pos, size, value, fc)

    def _device(self, pos, size, value, fc):
        ready = self.ready if pos & MASK == IO else 0
        overlay = not self.bus.latch & LATCH["rom_off_mask"]
        beat = self.bus.cycle(pos, size=size, fc=fc, write=value, ready=ready)
        self.cycles.append((pos, size, value, beat))
        if beat.target == "berr":
            raise Fault(pos, fc, value is not None)
        if beat.target == "local":
            if overlay and self.bus.latch & LATCH["rom_off_mask"]:
                for va, (pa, _) in list(self.pages.items()):
                    if pa < len(self.image):
                        self._invalidate(DATA, va)
        elif beat.target == "io" and self.rp:
            return self.rp.transfer(beat.offset, value)
        else:
            raise Unsupported(f"unexpected bus target {beat.target}")

    def _resolve(self, page, pos, size, value, fc):
        if pos & MASK not in (LOCAL, IO):
            beat = self.bus.cycle(pos, size=size, fc=fc, write=value)
            if beat.target == "dram":
                return super()._resolve(page, pos, size, value, fc)
            if beat.target == "rom":
                return ctypes.addressof(self.flash) + (beat.offset & MASK)
            self.cycles.append((pos, size, value, beat))
            raise Fault(pos, fc, value is not None)
        if fc == DATA and size == 1:
            # The transient mapping must service only one device operand.
            # Reject read/modify/write and device-to-device transfers.
            pc = self.core.reg_read(PC)
            op = int.from_bytes(self.core.mem_read(pc, 2), "big")
            if value is None:
                supported = op & 0xf1c0 == 0x1000 or op & 0xffc0 == 0x4a00
                if op == 0x1d79 and self.flat:
                    # MOVE.B abs.l,d16(A6) saves the media generation in
                    # the monitor frame. Verify the destination is RAM
                    # before allowing the device read to have side effects.
                    disp = int.from_bytes(self.core.mem_read(pc+6, 2), "big", signed=True)
                    dest = self.core.reg_read(A0+6) + disp
                    supported = 0 <= dest < TOP
            else:
                source = op & 0x3f
                supported = (op >> 12 == 1 and (source < 8 or source == 0x3c)
                             or op & 0xffc0 == 0x4200)
            if not supported:
                raise Unsupported(f"device operand {op:04x} at {pc:08x}")
        result = self._device(pos, size, value, fc)
        if value is None:
            self.port[pos & ~MASK] = result
        # Give Unicorn a byte for this instruction only. The next access
        # must recheck width and timeout before any firmware side effect.
        self.device_page = page
        return ctypes.addressof(self.port)

    def _instruction(self, u, pc, size, arg):
        if self.device_page is not None:
            self._invalidate(DATA, self.device_page)
            self.device_page = None
        self.level = IRQ["level"] if self.rp and self.rp.dev.irq() else 0
        super()._instruction(u, pc, size, arg)

    def _acknowledge(self, level):
        address = int(IACK["match"], 16) | level << IACK["level_shift"]
        beat = self.bus.cycle(address, fc=FC["cpu"])
        self.cycles.append((address, 1, None, beat))
        if beat.target != "iack":
            raise Unsupported("missing local autovector")
        return beat.vector
