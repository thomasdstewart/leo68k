"""Supervisor-mode 68030 execution with the NetBSD bootstrap PMMU profile."""
import ctypes
import struct

import unicorn as uc
from unicorn.m68k_const import (
    UC_CPU_M68K_M68030, UC_M68K_REG_A0 as A0, UC_M68K_REG_A7 as SP,
    UC_M68K_REG_D0 as D0, UC_M68K_REG_D7 as D7, UC_M68K_REG_PC as PC,
    UC_M68K_REG_SR as SR,
)

from sim.pmmu import DATA, PROGRAM, PAGE, MASK, PMMU, Fault, Unsupported


# Operand width -> MOVE opcode bits and special status word SIZE bits.
MOVE = {1: 0x1000, 2: 0x3000, 4: 0x2000}
SIZE = {1: 0x10, 2: 0x20, 4: 0}


class CPU:
    def __init__(self, ram_size=32 << 20):
        if ram_size <= 0 or ram_size % PAGE:
            raise ValueError("RAM must contain whole pages")
        # A fixed-length view pins the buffer for Unicorn's direct page pointers.
        self.ram = memoryview(bytearray(ram_size))
        self.base = ctypes.addressof(ctypes.c_ubyte.from_buffer(self.ram))
        self.core = u = uc.Uc(uc.UC_ARCH_M68K, uc.UC_MODE_BIG_ENDIAN)
        u.ctl_set_cpu_model(UC_CPU_M68K_M68030)
        u.reg_write(SR, 0x2700)
        self.vbr = self.level = self.sfc = self.dfc = 0
        self.cache_commands = []
        self.frames = []
        self.pending = []
        self.pages = {}
        self.evicted = set()
        self.in_miss = False
        self.mmu = PMMU(self.ram, self._invalidate)
        self.helper = False
        u.hook_add(uc.UC_HOOK_MEM_INVALID, self._miss)
        self.code_hook = u.hook_add(uc.UC_HOOK_CODE, self._instruction)

    def _invalidate(self, fc, page):
        # Dropping both host permissions is safe. A later refill consults
        # the remaining FC-specific ATC entry before looking at descriptors.
        if page in self.pages:
            if self.in_miss:
                self.evicted.add(page)
                return
            self.core.mem_unmap(page, PAGE)
            del self.pages[page]

    def _miss(self, u, access, addr, size, value, _):
        fetch = access in (uc.UC_MEM_FETCH_UNMAPPED, uc.UC_MEM_FETCH_PROT)
        write = access in (uc.UC_MEM_WRITE_UNMAPPED, uc.UC_MEM_WRITE_PROT)
        fc = PROGRAM if fetch else DATA
        page = addr & MASK
        try:
            # Unicorn cannot safely unmap a victim inside a memory
            # fault callback. Drain it at the next instruction boundary.
            self.in_miss = True
            try:
                pos = self.mmu.translate(addr, fc, write)
                # Unicorn 2.1 can return corrupt data on the first read
                # of an execute-only mapping. Refill both supervisor tags
                # for code and require the same backing before granting R.
                if fetch and self.mmu.translate(addr, DATA) != pos:
                    raise Unsupported("split code and data translation")
            finally:
                self.in_miss = False
            pointer = self._resolve(page, pos, size, value if write else None, fc)
            physical = pos & MASK
        except Fault:
            self.fault = (addr, size, value, fc, write)
            return False
        # Never grant a write on a read miss. The first store must check
        # protection and set M even if the CPU already has read permission.
        perm = uc.UC_PROT_READ | (uc.UC_PROT_EXEC if fetch else 0)
        if write:
            perm |= uc.UC_PROT_WRITE
        if page in self.pages:
            previous, old = self.pages[page]
            if previous != physical:
                raise Unsupported("conflicting host mappings, flush the ATC before remapping")
            perm |= old
            u.mem_protect(page, PAGE, perm)
        else:
            u.mem_map_ptr(page, PAGE, perm, pointer)
        self.pages[page] = physical, perm
        return True

    def _resolve(self, page, pos, size, value, fc):
        if pos + size > len(self.ram):
            raise Fault(pos, fc, value is not None)
        return self.base + (pos & MASK)

    def _unmap_all(self):
        for page in list(self.pages):
            self._invalidate(DATA, page)

    def _access(self, addr, size, value=None, fc=DATA):
        if (addr & (PAGE - 1)) + size > PAGE:
            raise Unsupported("split control or exception transfer")
        pos = self.mmu.translate(addr, fc, value is not None)
        return self._physical(pos, size, value, fc)

    def _physical(self, pos, size, value, fc):
        if pos + size > len(self.ram):
            raise Fault(pos, fc, value is not None)
        if value is None:
            return int.from_bytes(self.ram[pos:pos+size], "big")
        self.ram[pos:pos+size] = value.to_bytes(size, "big")

    def _instruction(self, u, pc, size, _):
        if self.helper:
            return
        if self.evicted:
            for page in self.evicted - {pc & MASK}:
                self._invalidate(DATA, page)
                self.evicted.remove(page)
        sr = u.reg_read(SR)
        if not sr & 0x2000:
            raise Unsupported("user mode")
        self.remaining -= 1
        if self.remaining < 0:
            raise TimeoutError(f"instruction budget at {pc:08x}")
        if self.level > (sr >> 8 & 7):
            self.control = "interrupt"
            u.emu_stop()
            return
        op = int.from_bytes(u.mem_read(pc, 2), "big")
        if op in (0x4e70, 0x4e72):
            raise Unsupported(f"RESET/STOP at {pc:08x}")
        if op >> 12 == 15 or op in (0x4e73, 0x4e7a, 0x4e7b):
            self.control = op
            u.emu_stop()

    def _status(self):
        # Unicorn 2.1 reg_read(SR) omits the lazy CCR. Materialise it using
        # MOVE SR,D7 in a temporary private page while the guest is stopped.
        u = self.core
        pc, saved = u.reg_read(PC), u.reg_read(D7)
        scratch = 0xfffff000
        self._invalidate(PROGRAM, scratch)
        u.mem_map(scratch, PAGE)
        self.helper = True
        try:
            u.mem_write(scratch, bytes.fromhex("40c7"))
            u.emu_start(scratch, scratch + 2)
            return u.reg_read(D7) & 0xffff
        finally:
            self.helper = False
            u.reg_write(PC, pc)
            u.reg_write(D7, saved)
            u.mem_unmap(scratch, PAGE)

    def _acknowledge(self, level):
        raise Unsupported(f"no interrupt controller for level {level}")

    def _interrupt(self, pc):
        sr = self._status()
        if sr & 0x1000:
            raise Unsupported("master-mode interrupt")
        offset = 4 * self._acknowledge(self.level)
        frame = struct.pack(">HIH", sr, pc, offset)
        u = self.core
        sp = u.reg_read(SP) - len(frame)
        self._access(sp, 2, sr)
        self._access(sp + 2, 4, pc)
        self._access(sp + 6, 2, offset)
        u.reg_write(SP, sp)
        u.reg_write(SR, (sr & ~0xc700) | self.level << 8)
        u.reg_write(PC, self._access(self.vbr + offset, 4))
        self.pending.append((sp, offset, pc, None, None))
        self.frames.append(frame)

    def _stack(self, pc, sr, addr, write, value, width):
        # MC68030UM table 8-6. Model a boundary store or in-progress load.
        size, fmt = (32, 0xa008) if write else (92, 0xb008)
        ssw = (0x105 if write else 0x145) | SIZE[width]
        u = self.core
        sp = u.reg_read(SP) - size
        frame = bytearray(size)
        struct.pack_into(">HIH2xH4xI", frame, 0, sr, pc, fmt, ssw, addr)
        if write:
            struct.pack_into(">I", frame, 24, value)
        for offset in range(0, size, 4):
            self._access(sp + offset, 4, struct.unpack_from(">I", frame, offset)[0])
        u.reg_write(SP, sp)
        u.reg_write(SR, sr & ~0xc000)
        u.reg_write(PC, self._access(self.vbr + 8, 4))
        self.pending.append((sp, fmt, pc, addr, width))
        self.frames.append(bytes(frame))

    def _bus_error(self, pc):
        addr, size, value, fc, write = self.fault
        if fc != DATA or size not in MOVE or addr % size:
            raise Unsupported(f"unmodelled cycle at {pc:08x}: {self.fault}")
        op = self._access(pc, 2, fc=PROGRAM)
        # Single-transfer MOVE forms with no address register updates.
        width = MOVE[size]
        direct = op & 0xf1f8 == width | (0x80 if write else 0x10)
        absolute = op & (0xfff8 if write else 0xf1ff) == width | (0x3c0 if write else 0x39)
        if not (direct or absolute):
            raise Unsupported(f"restart for {op:04x} at {pc:08x}")
        sr = self._status()
        if write:
            value &= (1 << (size * 8)) - 1
            sr = (sr & ~15) | (8 if value >> (size * 8 - 1) else 4 if not value else 0)
            pc += 6 if absolute else 2
        self._stack(pc, sr, addr, write, value, size)

    def _rte(self):
        u = self.core
        sp = u.reg_read(SP)
        sr, pc = self._access(sp, 2), self._access(sp + 2, 4)
        fmt = self._access(sp + 6, 2)
        if not self.pending or (sp, fmt) != self.pending[-1][:2] or not sr & 0x2000:
            raise Unsupported(f"RTE frame {fmt:04x} at {sp:08x}")
        if fmt < 0x1000:
            self.pending.pop()
            u.reg_write(SP, sp + 8)
            u.reg_write(SR, sr)
            u.reg_write(PC, pc)
            return
        ssw = self._access(sp + 10, 2)
        write = fmt == 0xa008
        _, _, saved_pc, saved_addr, width = self.pending[-1]
        if ssw != (0x105 if write else 0x145) | SIZE[width]:
            raise Unsupported(f"RTE SSW {ssw:04x}")
        addr = self._access(sp + 16, 4)
        if not write:
            op = self._access(pc, 2, fc=PROGRAM)
            if op & 0xf1f8 == MOVE[width] | 0x10:
                source = u.reg_read(A0 + (op & 7))
            elif op & 0xf1ff == MOVE[width] | 0x39:
                source = self._access(pc + 2, 4, fc=PROGRAM)
            else:
                raise Unsupported("changed restart opcode")
            if (pc, addr) != (saved_pc, saved_addr) or source != addr:
                raise Unsupported("changed restart context for MOVE load")
        else:
            value = self._access(sp + 28 - width, width)
        self.pending.pop()
        u.reg_write(SP, sp + (32 if write else 92))
        u.reg_write(SR, sr)
        u.reg_write(PC, pc)
        # Format B resumes the side-effect-free load at its saved PC.
        # Format A retries just the buffered store, never the next opcode.
        if write:
            try:
                self._access(addr, width, value)
            except Fault:
                self._stack(pc, sr, addr, True, value, width)

    def _control(self, pc, op):
        u = self.core
        if op == "interrupt":
            self._interrupt(pc)
            return
        if op == 0x4e73:
            self._rte()
            return
        ext = self._access(pc + 2, 2, fc=PROGRAM)
        if op in (0x4e7a, 0x4e7b) and ext & 0xfff in (0, 1, 2, 0x801):
            reg = (A0 if ext & 0x8000 else D0) + (ext >> 12 & 7)
            if ext & 0xfff in (0, 1):
                name = "dfc" if ext & 1 else "sfc"
                if op == 0x4e7b:
                    setattr(self, name, u.reg_read(reg) & 7)
                else:
                    u.reg_write(reg, getattr(self, name))
            elif ext & 0xfff == 2:
                # The ROM and diagnostic only clear caches. CI and CD always read as zero.
                if op == 0x4e7a:
                    u.reg_write(reg, 0)
                else:
                    value = u.reg_read(reg)
                    if value & ~0x808:
                        raise Unsupported(f"CACR {value:08x}")
                    self.cache_commands.append(value)
            elif op == 0x4e7b:
                self.vbr = u.reg_read(reg)
            else:
                u.reg_write(reg, self.vbr)
        elif (op, ext) == (0xf000, 0x2400):
            self.mmu.flush()
        elif (op == 0xf000 and ext & 0xff18 == 0x3010 or
              op & 0xfff8 == 0xf010 and ext & 0xff18 == 0x3810):
            # PFLUSH #fc,#mask[, (An)] compares the selected FC bits.
            addr = u.reg_read(A0 + (op & 7)) if op != 0xf000 else None
            self.mmu.flush(ext & 7, ext >> 5 & 7, addr)
        elif op & 0xfff8 in (0xf010, 0xf028):
            addr = u.reg_read(A0 + (op & 7))
            if op & 0x20:
                disp = self._access(pc + 4, 2, fc=PROGRAM)
                addr = (addr + (disp ^ 0x8000) - 0x8000) & 0xffffffff
                pc += 2
            regs = {0x4000: ("tc", 4), 0x4800: ("srp", 8), 0x6000: ("mmusr", 2),
                    0x4c00: ("crp", 8), 0x0800: ("tt0", 4), 0x0c00: ("tt1", 4)}
            if (ext & ~0x200) in regs:
                name, size = regs[ext & ~0x200]
                if ext & 0x200:
                    self._access(addr, size, getattr(self.mmu, name, 0))
                else:
                    value = self._access(addr, size)
                    self.mmu.load(name, value)
                    # Identity mappings made before TC was enabled have no ATC key.
                    self._unmap_all()
            elif ext & 0xe1e0 == 0x8000 and 8 <= (ext & 31) < 24:
                fc = ext & 7 if ext & 16 else u.reg_read(D0 + (ext & 7)) & 7
                self.mmu.test(addr, fc, ext >> 10 & 7)
            else:
                raise Unsupported(f"PMMU {op:04x} {ext:04x}")
        else:
            raise Unsupported(f"control {op:04x} {ext:04x} at {pc:08x}")
        u.reg_write(PC, pc + 4)

    def run(self, start, stop, budget=10000):
        u = self.core
        u.reg_write(PC, start)
        self.remaining = budget
        while u.reg_read(PC) != stop:
            self.control = self.fault = None
            try:
                u.emu_start(u.reg_read(PC), stop)
            except uc.UcError as error:
                if self.fault is None:
                    raise Unsupported(f"CPU at {u.reg_read(PC):08x}: {error}") from error
                self._bus_error(u.reg_read(PC))
            else:
                if self.control is not None:
                    self._control(u.reg_read(PC), self.control)
                elif u.reg_read(PC) != stop:
                    raise Unsupported(f"unexpected stop at {u.reg_read(PC):08x}")
