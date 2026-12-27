"""Check whether the ROM emulator can execute the first 68030 PMMU operations."""
import unicorn
from unicorn.m68k_const import UC_CPU_M68K_M68030, UC_M68K_REG_A0, UC_M68K_REG_PC, UC_M68K_REG_SR

# GNU as -m68030. Same source and destination for both snippets.
CONTROL = bytes.fromhex("2150 0004")            # move.l (%a0),4(%a0)
PMOVE = bytes.fromhex("f010 4000 f028 4200 0004")  # pmove (%a0),%tc / pmove %tc,4(%a0)
# MMU51_TCR_BITS with translation disabled. 4 KiB pages, two 10-bit indices.
TC = bytes.fromhex("02c0aa00")
ENTRY = 0x10000
DATA = ENTRY + 0x1000


def run(code):
    cpu = unicorn.Uc(unicorn.UC_ARCH_M68K, unicorn.UC_MODE_BIG_ENDIAN)
    cpu.ctl_set_cpu_model(UC_CPU_M68K_M68030)
    cpu.mem_map(ENTRY, 0x2000)
    cpu.mem_write(ENTRY, code)
    cpu.mem_write(DATA, TC + bytes(4))
    cpu.reg_write(UC_M68K_REG_SR, 0x2700)
    cpu.reg_write(UC_M68K_REG_A0, DATA)
    try:
        cpu.emu_start(ENTRY, ENTRY + len(code), count=2)
    except unicorn.UcError as error:
        raise RuntimeError(f"PC={cpu.reg_read(UC_M68K_REG_PC):08x} {error}") from error
    if cpu.reg_read(UC_M68K_REG_PC) != ENTRY + len(code) or cpu.mem_read(DATA + 4, 4) != TC:
        raise RuntimeError("Instruction sequence did not complete with the expected readback")


if __name__ == "__main__":
    print(f"Unicorn {unicorn.__version__} M68030")
    run(CONTROL)
    print("MOVE.L passed")
    try:
        run(PMOVE)
    except RuntimeError as error:
        raise SystemExit(f"PMOVE failed at {error}") from error
    print("TC round trip passed. Translation remains untested.")
