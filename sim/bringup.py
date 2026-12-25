"""Step 12. Run the built diagnostic against the board's functional models."""
from copy import deepcopy
import ctypes
import hashlib
import json
import os
from pathlib import Path
import struct
import subprocess

import unicorn as uc
from unicorn.m68k_const import (
    UC_CPU_M68K_M68030, UC_M68K_REG_A0, UC_M68K_REG_A7, UC_M68K_REG_PC, UC_M68K_REG_SR,
)

from scripts.bus import Bus, FC, LATCH, REGIONS, bounds
from scripts.local import LocalBus, boot_trace, response
from scripts.simm import transfer
from scripts.southbridge import Interface
from sim.report import save_csv, vcd
from sim.run import Bench, BYTE, FAULT, RAM, at, edges
from sim.verify import require

OUT = Path("build/review/bringup")
BASE = OUT.parent / "rom/leo68k"
ROM, LAST = bounds(REGIONS["rom"])
LOCAL, _ = bounds(REGIONS["local"])
IO, _ = bounds(REGIONS["io"])
TOP = bounds(REGIONS["dram"])[1] + 1
BANK = TOP // 2
PAGE = 4096


def start_board(image):
    """Let the 74-series model release reset and fetch through U182."""
    board = LocalBus()
    board.boot()
    reads = list(boot_trace(board, image))
    require(len(reads) == 12, "Incomplete vector or high ROM fetch")
    return board, reads


def check_isolation(interface, pins):
    state = interface.settle(pins, ready=False, ack=False, irq=False)
    require(not any(state[k] for k in ("IO_ACK", "TO_CPU", "TO_RP", "RP_READY", "RP_IRQ")),
            "RP in reset drove bus or requested service")


def index(beat, alias):
    """Index physical storage by active RAS pair, row, column and byte."""
    bank = {0b1010: 0, 0b0101: 1}[beat.ras_n]
    return ((0 if alias else bank) * BANK + (beat.row * 2048 + beat.column) * 4
            + (beat.address & 3))


class Core:
    def __init__(self, image, symbols, boot, fault="none"):
        self.symbols = symbols
        self.fault = fault
        self.bus = Bus()
        self.board, reads = deepcopy(boot)
        self.interface = Interface()
        self.trace = []
        self.writes = []
        self.memory = bytearray(TOP)
        self.cpu = cpu = uc.Uc(uc.UC_ARCH_M68K, uc.UC_MODE_BIG_ENDIAN)
        cpu.ctl_set_cpu_model(UC_CPU_M68K_M68030)
        require(len(image) == LAST - ROM + 1, "Flash image size")
        cpu.mem_map(ROM, len(image), uc.UC_PROT_READ | uc.UC_PROT_EXEC)
        cpu.mem_write(ROM, image)
        cpu.mem_map(0, len(image), uc.UC_PROT_READ | uc.UC_PROT_EXEC)
        cpu.mem_write(0, image)
        cpu.mmio_map(LOCAL, PAGE, self.bad_read, None, self.latch, None)

        # Unicorn has no external reset bus. Seed it from the actual pin-model
        # reads, checking the functional decode independently on every byte.
        values = bytearray()
        for name, addr, siz, offset, byte, wait in reads:
            result = self.bus.cycle(addr, fc=FC["supervisor_program"], size=siz or 4)
            require((result.target, result.dsack, result.offset) == ("rom", 2, offset),
                    "Flash decode disagrees with gates")
            require(byte == image[offset], "Flash buffer data mismatch")
            self.record(name, addr, 1, byte, f"flash+{offset} wait={wait}")
            values.append(byte)
        sp, pc, prefetch = struct.unpack(">III", values)
        require((sp, pc, prefetch) == (TOP, ROM + 8, 0x4E714E71), "Bad reset state")
        require(cpu.mem_read(0, 8) == values[:8], "Low ROM alias")
        require(bytes(cpu.mem_read(pc, 4)) == values[8:], "High ROM mapping")
        cpu.reg_write(UC_M68K_REG_SR, 0x2700)
        cpu.reg_write(UC_M68K_REG_A7, sp)
        cpu.reg_write(UC_M68K_REG_PC, pc)
        check_isolation(self.interface, self.board.update({}))

    def record(self, event, address, size, value, detail=""):
        self.trace.append((event, f"{address:08X}", size, f"{value:0{size*2}X}", detail))

    def bad_read(self, cpu, offset, size, _):
        raise AssertionError("Write-only latch read")

    def latch(self, cpu, offset, size, value, _):
        result = self.bus.cycle(LOCAL + offset, size=size, write=value)
        require((result.target, result.dsack) == ("local", 2), "Invalid latch access")
        pins = self.board.beat(LOCAL, write=value)[-1]
        check_isolation(self.interface, pins)
        require(response(pins) == BYTE, "Gate latch termination")
        require((pins["LED"] << 1 | pins["ROM_OFF"]) == self.bus.latch, "Latch disagreement")
        self.record("latch", LOCAL, 1, value, f"ROM_OFF={pins['ROM_OFF']} LED={pins['LED']}")
        if not self.writes:
            require(value == LATCH["rom_off_mask"] and self.bus.cycle(0).target == "dram",
                    "First write failed to release overlay")
            cpu.mem_unmap(0, LAST - ROM + 1)
            self.map_simm()
        self.writes.append(self.bus.latch)
        if len(self.writes) > 31:
            cpu.emu_stop()

    def map_simm(self):
        # MMIO handles the first and last pages of each bank, including lane
        # tests. Share the interior with Unicorn for the two longword sweeps.
        # Check each row and column of the linear mapping before using it.
        alias = self.fault == "alias"
        ptr = ctypes.addressof(ctypes.c_ubyte.from_buffer(self.memory))
        for base in (0, BANK):
            physical = 0 if alias else base
            for stride in (8192, 4):
                for i in range(2048):
                    addr = base + i * stride
                    beat, = transfer(self.bus, addr, 4, write=True)
                    require(index(beat, alias) == physical + i * stride and beat.cas_n == 0,
                            "Nonlinear SIMM mapping")
            for page in (base, base + BANK - PAGE):
                self.cpu.mmio_map(page, PAGE, self.read, page, self.write, page)
            self.cpu.mem_map_ptr(base + PAGE, BANK - 2 * PAGE, uc.UC_PROT_ALL, ptr + physical + PAGE)

    def access(self, addr, size, value=None):
        writing = value is not None
        beat, = transfer(self.bus, addr, size, write=writing)
        start = index(beat, self.fault == "alias")
        if self.fault == "upper-page" and addr >= TOP - PAGE:
            start -= PAGE  # A12 low in the final row of bank 1.
        note = f"RAS#={beat.ras_n:X} CAS#={beat.cas_n:X} storage={start:08X}"
        if writing:
            for i, byte in enumerate(value.to_bytes(size, "big")):
                lane = 3 - ((addr + i) & 3)
                if not (beat.cas_n & (1 << lane)):
                    if self.fault == f"bank{beat.bank}-cas{lane}":
                        note += " write inhibited"
                    else:
                        self.memory[start+i] = byte
        else:
            value = int.from_bytes(self.memory[start:start+size], "big")
        if addr % BANK < 4 or addr % BANK == BANK - 4:
            self.record("write" if writing else "read", addr, size, value, note)
        return value

    def read(self, cpu, offset, size, page):
        return self.access(page + offset, size)

    def write(self, cpu, offset, size, value, page):
        self.access(page + offset, size, value)

    def run_to(self, label):
        cpu = self.cpu
        cpu.ctl_remove_cache(ROM, self.symbols["ram_limit"])
        cpu.ctl_remove_cache(self.symbols["ram_test"], self.symbols["passed"] + 4)
        cpu.emu_start(cpu.reg_read(UC_M68K_REG_PC), self.symbols[label], timeout=30_000_000)
        pc = cpu.reg_read(UC_M68K_REG_PC)
        require(pc == self.symbols[label], f"{self.fault}: missed {label}, PC={pc:08X}")
        require(cpu.reg_read(UC_M68K_REG_A7) == TOP, "Stack pointer changed")
        self.record(label, pc, 1, self.bus.latch, "PC and latch")

    def success(self, image):
        for mask, end in [(0x55AA55AA, "fill"), (0xAA55AA55, "copy")]:
            self.run_to("verify")
            for i, (word,) in enumerate(struct.iter_unpack(">I", self.memory)):
                if word != (i * 4) ^ mask:
                    raise AssertionError(f"Physical readback failed at {i*4:08X}")
            self.record("readback", 0, 4, mask, f"{TOP//4} longwords")
            self.run_to(end)
        self.run_to("ram_test")
        start = self.symbols["ram_test"]
        source, limit = (self.symbols[k] - ROM for k in ("ram_source", "ram_limit"))
        require(self.memory[start:start+limit-source] == image[source:limit], "RAM code differs")
        self.record("execute", start, 4, int.from_bytes(self.memory[start:start+4], "big"))
        require(self.writes == [1], "Premature success")
        self.run_to("passed")
        require(self.memory[0x2000:0x2004] == bytes.fromhex("68 c0 30 a5"), "Scratch mismatch")
        require(self.writes == [1, 3] and self.bus.latch == 3, "Missing steady LED")
        require(self.cpu.reg_read(UC_M68K_REG_PC) == 0x1026, "Success outside DRAM")

    def failure(self, pulses):
        self.run_to("repeat")
        require(self.writes == [1] + [3, 1] * pulses, f"{self.fault}: wrong LED group")
        if self.fault == "alias":
            require(self.cpu.reg_read(UC_M68K_REG_A0) == 0, "Expected first mismatch at zero")
        if self.fault == "upper-page":
            require(self.cpu.reg_read(UC_M68K_REG_A0) == TOP - 2 * PAGE, "Wrong bank 1 mismatch")
        self.run_to("fail")


def firmware():
    prefix = os.environ.get("CROSS_COMPILE", "m68k-linux-gnu-")
    listing = subprocess.check_output([prefix + "nm", str(BASE.with_suffix(".elf"))], text=True)
    symbols = {name: int(addr, 16) for addr, _, name in map(str.split, listing.splitlines())}
    return BASE.with_suffix(".bin").read_bytes(), symbols


def replay(mhz, trace, out):
    """Replay a subset of observed CPU accesses plus a separate stalled I/O probe."""
    bench = Bench(1000 / mhz, slow=True)
    bench.start()
    events = []

    def beat(name, event, expect, remaining=None):
        op, address, size, data, _ = event
        write = int(data, 16) if op in ("latch", "write") else None
        fc = 6 if op in ("SSP", "PC", "Fetch", "execute") else 5
        bench.beat(name, int(address, 16), expect, write=write, size=remaining or size, fc=fc)
        events.append((name, address, data, *bench.cases[name]))

    for i, event in enumerate(trace[:12]):
        beat(("alias" if i < 8 else "flash") + str(i), event, BYTE, 4 - i % 4)
    beat("overlay", trace[12], BYTE)
    bench.align(118)
    beat("write", trace[13], RAM)
    for event in trace:
        op, addr, size, _, _ = event
        if op in ("write", "read") and size == 1:
            beat(f"{op}_{addr}", event, RAM)
    for op in ("write", "read"):
        beat("last_" + op, next(e for e in trace if e[:2] == (op, "01FFFFFC")), RAM)
    beat("execute", next(e for e in trace if e[0] == "execute"), RAM)
    beat("led", trace[-2], BYTE)
    bench.align(88)
    bench.beat("timeout", IO, FAULT)
    start, end = bench.cases["timeout"]
    events.append(("timeout", f"{IO:08X}", "", start, end))
    bench.clocks(32)
    log = bench.s.log
    try:
        bench.verify()
        require(at(log["ROM_OFF"], end) and at(log["LED"], end), "Lost pass indication")
        interface = Interface()
        keys = ("OPEN", "RW", "IO_REQ", "IO_DONE", "XFER", "CPU_RESET#")
        for ts in edges(log["CLK"], 1, start, end):
            check_isolation(interface, {k: at(log[k], ts) for k in keys})
        refresh = edges(log["REF_R#"], 0, start, end)
        require(refresh and not edges(log["IO_ACK"], 1, start, end), "Stalled peer interference")
    finally:
        vcd(out / f"{mhz}MHz.vcd", bench, 0, bench.now - 0.001,
            extra=("S0", "S1", "FC0", "FC1", "FC2", "D24", "D25"))
        save_csv(out / f"{mhz}MHz.csv", [("case", "address", "data", "start_ns", "end_ns"), *events])
    return {"cycles": len(events), "stall_refresh_ns": refresh, "margins": bench.s.margins}


def suite(out=OUT):
    out.mkdir(parents=True, exist_ok=True)
    summary = out / "assertions.json"
    summary.write_text('{"complete": false}\n')
    image, symbols = firmware()
    boot = start_board(image)
    results = {"rom_sha256": hashlib.sha256(image).hexdigest(), "unicorn": uc.__version__,
               "faults": {}, "timing": {}}
    cases = [("none", 0), ("alias", 9), ("upper-page", 10)] + [
        (f"bank{bank}-cas{3-offset}", 1 + bank * 4 + offset)
        for bank in range(2) for offset in range(4)
    ]
    for fault, pulses in cases:
        core = Core(image, symbols, boot, fault)
        try:
            if pulses:
                core.failure(pulses)
                results["faults"][fault] = core.writes.count(3)
            else:
                core.success(image)
                results["boot"] = {"latch": core.writes, "pc": core.cpu.reg_read(UC_M68K_REG_PC),
                                   "bytes_per_pass": TOP, "passes": 2}
        finally:
            save_csv(out / f"{fault}.csv", [("event", "address", "bytes", "value", "detail"), *core.trace])
        if not pulses:
            for mhz in (16, 25):
                results["timing"][mhz] = replay(mhz, core.trace, out)
    results["complete"] = True
    summary.write_text(json.dumps(results, indent=2) + "\n")
    return results


if __name__ == "__main__":
    report = suite()
    print("Boot:", report["boot"])
    print("Fault pulse counts:", report["faults"])
    print(f"Timed checks at 16 and 25 MHz passed. Traces in {OUT}")
