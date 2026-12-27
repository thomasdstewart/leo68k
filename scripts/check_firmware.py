"""Run the actual linked register handlers on a Cortex-M33 instruction model."""
import csv
from itertools import product
from pathlib import Path
from struct import unpack
import subprocess

import unicorn as uc
from unicorn.arm_const import (
    UC_CPU_ARM_CORTEX_M33, UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0,
    UC_ARM_REG_PRIMASK,
)

from scripts.southbridge import REGS

OUT = Path("build/review/firmware")
ELF = OUT / "leo_io.elf"
RETURN = 0x20070000
OFFER, READ = 1 << 25, 1 << 24


def listing(*args):
    return subprocess.check_output([*args, ELF], text=True).splitlines()


class Firmware:
    def __init__(self):
        self.symbols = {}
        for line in listing("arm-none-eabi-nm"):
            fields = line.split()
            if len(fields) == 3:
                self.symbols[fields[2]] = int(fields[0], 16)
        self.cpu = cpu = uc.Uc(uc.UC_ARCH_ARM, uc.UC_MODE_THUMB | uc.UC_MODE_MCLASS)
        cpu.ctl_set_cpu_model(UC_CPU_ARM_CORTEX_M33)
        cpu.mem_map(0x20000000, 520 * 1024)
        cpu.mem_map(0x10000000, 2 * 1024 * 1024)
        raw = ELF.read_bytes()
        for line in listing("arm-none-eabi-objdump", "-h"):
            fields = line.split()
            if len(fields) >= 6 and fields[1] in (".text", ".data", ".flashtext", ".rodata"):
                size, start, _, offset = (int(x, 16) for x in fields[2:6])
                if size:
                    cpu.mem_write(start, raw[offset:offset+size])
        cpu.hook_add(uc.UC_HOOK_CODE, self.instruction)
        self.count = 0

    def instruction(self, cpu, pc, size, data):
        if not 0x20000000 <= pc < 0x20082000:
            raise AssertionError(f"Register handler left SRAM at {pc:08X}")
        self.count += 1

    def call(self, name, *args):
        self.count = 0
        cpu = self.cpu
        cpu.reg_write(UC_ARM_REG_SP, 0x20080000)
        cpu.reg_write(UC_ARM_REG_LR, RETURN | 1)
        for i, value in enumerate([self.symbols["bridge"], *args]):
            cpu.reg_write(UC_ARM_REG_R0 + i, value)
        cpu.emu_start(self.symbols[name] | 1, RETURN, count=3000)
        if cpu.reg_read(UC_ARM_REG_PC) != RETURN:
            raise AssertionError(f"{name} did not return")
        return cpu.reg_read(UC_ARM_REG_R0)


def check_reset():
    """Run the linked key generator. Substitute only SIO and elapsed time."""
    fw = Firmware()
    sio = 0xd0000000
    fw.cpu.mem_map(sio, 4096)
    events = []

    def observe(cpu, pc, size, data):
        if pc == fw.symbols["busy_wait_us_32"]:
            events.append(("wait", cpu.reg_read(UC_ARM_REG_R0)))
            cpu.reg_write(UC_ARM_REG_PC, cpu.reg_read(UC_ARM_REG_LR))
        elif size == 4:
            # RP2350 SDK gpio_put uses MCRR p0, #4, Rt, Rt2, c0.
            # Unicorn lacks the RP2350 GPIO coprocessor.
            first, second = unpack("<HH", cpu.mem_read(pc, size))
            if first & 0xfff0 == 0xec40 and second & 0xfff == 0x40:
                pin = cpu.reg_read(UC_ARM_REG_R0 + (second >> 12))
                value = cpu.reg_read(UC_ARM_REG_R0 + (first & 15))
                events.append((pin, value, cpu.reg_read(UC_ARM_REG_PRIMASK)))
                cpu.reg_write(UC_ARM_REG_PC, (pc + 4) | 1)

    fw.cpu.hook_add(uc.UC_HOOK_CODE, observe)
    for released, ready, vbus in product((0, 1), repeat=3):
        events.clear()
        fw.cpu.mem_write(sio + 4, ((released << 27) | (ready << 29)).to_bytes(4, "little"))
        fw.cpu.mem_write(sio + 8, (vbus << 15).to_bytes(4, "little"))
        fw.call("management_reset")
        key = [(31, 1, 1), ("wait", 75), (31, 0, 1), ("wait", 75)] * 3
        expected = key if released and ready and vbus else []
        if events != expected or fw.cpu.reg_read(UC_ARM_REG_PRIMASK):
            raise AssertionError((released, ready, vbus, events))
    print("Cortex-M33 management reset passed all eight input combinations")


def main():
    check_reset()
    fw = Firmware()
    rows = []
    for offset in range(192):
        fw.call("bridge_reset")
        value = fw.call("bridge_access", OFFER | READ | offset, 1)
        expected = int(REGS[offset]["reset"], 16) if offset in REGS else 0
        if value != expected:
            raise AssertionError(f"Reset mismatch at {offset:02X}: {value} != {expected}")
        reads = fw.count
        fw.call("bridge_reset")
        fw.call("bridge_access", OFFER | 0xff00 | offset, 1)
        rows.append((f"{offset:02X}", reads, fw.count))
    with (OUT / "instructions.csv").open("w") as stream:
        csv.writer(stream).writerows([("offset", "read", "write_ff"), *rows])
    fw.call("bridge_reset")
    for byte in (0x55, 0xaa):
        fw.call("bridge_access", OFFER | (byte << 8) | 3, 1)
        fw.call("bridge_access", OFFER | 3, 0)
        if fw.call("bridge_access", OFFER | READ | 3, 1) != byte:
            raise AssertionError("Scratch or cancellation failed")
    print("Cortex-M33 reset reads and scratch passed. Maximum sampled handler instructions:",
          max(max(r, w) for _, r, w in rows))


if __name__ == "__main__":
    main()
