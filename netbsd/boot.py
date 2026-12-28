"""Verify the Step 15E/F kernel via cold ROM boot, without injecting guest state."""
from hashlib import sha256
from pathlib import Path
import struct

import unicorn as uc

from netbsd.elf import HEADER, PROGRAM, RESERVE, problems
from netbsd.kernel import OUT, KERNEL, CARD
from rom.mkimage import pack
from sim.board import Board, IO, TOP, symbols
from sim.m68030 import A0, D0, PC, SP
from sim.pmmu import MASK, PAGE, CI, DATA, WP, TC

MONITOR = Path("build/review/monitor/monitor")
PROMPT = b"leo68k\r\n> load\r\nentry 00010000\r\n> go\r\n"
MESSAGE = b"NetBSD/leo68k 11.99.12 (LEO68K) 68030 pre-MMU\r\n"


def check(condition, message):
    if not condition:
        raise ValueError(message)


def segments(image):
    errors = problems(image)
    check(not errors, ", ".join(errors))
    header = HEADER.unpack_from(image)
    loads = [PROGRAM.unpack_from(image, HEADER.size + i * PROGRAM.size)
             for i in range(header[10])]
    check(header[4] == RESERVE, "LEO68K entry is not at 0x10000")
    check([(p[0], p[6]) for p in loads] == [(1, 5), (1, 6)], "expected RX and RW loads")
    check(loads[0][2] == RESERVE and loads[1][2] % PAGE == 0, "unaligned kernel")
    return loads


def handoff(b, image, loads):
    state = tuple(b.core.reg_read(reg) for reg in (PC, A0, A0+1, D0, SP))
    check(state == (RESERVE, RESERVE, IO, TOP, TOP), f"bad entry registers {state}")
    check(b._status() == 0x2700 and b.vbr == b.mmu.tc == 0, "bad supervisor state")
    check(b.cache_commands == [0x808] and b.bus.latch == 3, "cache or overlay state")
    check(b.ram[8:1024] == struct.pack(">I", b.sym["offline"]) * 254, "monitor vectors")
    check(b.rp.console == PROMPT, "unexpected monitor transcript")
    sectors = [0, 1]
    for _, offset, addr, _, filesz, memsz, _, _ in loads:
        check(b.ram[addr:addr+filesz] == image[offset:offset+filesz], "segment mismatch")
        check(not any(b.ram[addr+filesz:addr+memsz]), "uncleared segment tail")
        sectors.extend(range(1 + offset // 512, 1 + (offset + filesz + 511) // 512))
    check(b.rp.reads == sectors, "unexpected CMD17 order")


def leaf(ram, root, va):
    table = struct.unpack_from(">I", ram, root + 4*(va >> 22))[0]
    check(table & 3 == 2, "missing leaf table")
    return struct.unpack_from(">I", ram, (table & MASK) + 4*(va >> 12 & 1023))[0]


def allocations(ram, sym):
    """Check the tables made by shared pmap without enabling translation."""
    def word(addr):
        return struct.unpack_from(">I", ram, addr)[0]

    def value(name):
        return word(sym[name])

    first = (sym["end"] + PAGE - 1) & MASK
    root, limit = value("Sysseg_pa"), value("leo_nextpa")
    check(RESERVE <= first < root < limit <= TOP - RESERVE and not limit % PAGE,
          "bootstrap outside monitor window")
    check(value("lwp0upa") == value("lwp0uarea") == first and root == first + 2*PAGE,
          "LWP0 must occupy two pages after the kernel")
    check(value("null_segtab_pa") == root + PAGE, "missing null segment table")
    check(value("protorp") == 0x80000002 and not any(ram[sym["mmu_tt30"]:sym["mmu_tt30"]+8]),
          "reserved SRP bit or transparent translation")
    tables = []
    for addr in range(root, root + PAGE, 4):
        desc = word(addr)
        if desc:
            check(desc & 3 == 2, "not a short descriptor table")
            tables.append(desc & 0xfffffff0)
    check(sorted(tables) == list(range(root+2*PAGE, limit, PAGE)), "unexpected leaf pages")

    for va in range(RESERVE, root + PAGE, PAGE):
        entry = leaf(ram, root, va)
        check(entry & MASK == va and entry & 3 == 1, f"missing identity page {va:08x}")
        check(bool(entry & WP) == (va < sym["etext"]), f"write protection {va:08x}")
    port = value("leo_iova")
    check(leaf(ram, root, port) & (MASK | CI | WP | 3) == IO | CI | 1, "bad bridge mapping")
    return [f"LWP0 {first:08x} root {root:08x} leaf pages {len(tables)} next {limit:08x}",
            f"SRP prototype {value('protorp'):08x} I/O VA {port:08x} PA {IO:08x} CI"]


def console_cycles(cycles, expected):
    writes = bytearray()
    for addr, size, value, beat in cycles:
        check(beat.target == "io" and size == 1 and beat.inhibit and
              addr == IO + (0x11 if value is None else 0x10), "unexpected kernel bus access")
        if value is not None:
            writes.append(value)
    check(writes == expected, "missing polled kernel writes")


def budget(first, nextpa, start, end, msgbuf):
    """Check the single UVM segment against both reservations and the kernel."""
    check(RESERVE < first < nextpa == start < end == msgbuf == TOP - RESERVE - 2*PAGE
          and not (first | start) % PAGE, "bad UVM physical range")
    return (f"Pages: monitor {2*RESERVE//PAGE}, image {(first-RESERVE)//PAGE}, "
            f"bootstrap {(nextpa-first)//PAGE}, UVM {(end-start)//PAGE}, msgbuf 2",
            f"UVM physical [{start:08x}, {end:08x}) {end-start} bytes")


def mapped(b, sym):
    """Observe the guest before each repair, then check the actual RTE results."""
    def word(addr):
        return struct.unpack_from(">I", b.ram, addr)[0]

    def value(name):
        return word(sym[name])

    root = value("Sysseg_pa")

    def pte(va):
        return leaf(b.ram, root, va)

    before = len(b.cycles)
    slot, pages = value("leo_probe_va"), sym["leo_pages"]
    check(not (slot | pages) % PAGE and slot >= value("leo_nextpa") and not pte(slot)
          and RESERVE <= pages < pages+2*PAGE <= value("lwp0upa"), "unsafe probe mapping")
    b.run(sym["leo_handoff"], sym["leo_mapped"], budget=100000)
    sp = b.core.reg_read(SP) + 4  # return PC pushed by jbsr
    check(sp == root - 76 and word(sp-4) == sym["leo_wait"], "bad LWP0 trapframe")
    check(b.mmu.tc == TC and b.mmu.srp == 0x8000000200000000 | root and
          b.mmu.crp == 0x8000000200000000 | value("null_segtab_pa"), "wrong roots or TC")
    check(b.sfc == b.dfc == 1 and b.vbr == sym["vectab"] and
          word(b.vbr+8) == sym["buserr2030"], "bad function codes or vectors")
    trace = [f"TC {TC:08x} SRP {b.mmu.srp:016x} CRP {b.mmu.crp:016x} VBR {b.vbr:08x}"]
    expected = "NetBSD/leo68k 68030 post-MMU\r\n"
    for i, data in enumerate((0x12345678, 0x87654321)):
        expected += f"VA={slot:08x} PA={pages+i*PAGE:08x} code={42+i} data={data:08x}\r\n"

    fetches = []

    def observe_alias(cpu, addr, size, arg):
        fetches.append((b.pages[addr][0], pte(addr) & (MASK | WP | 3)))

    b.core.hook_add(uc.UC_HOOK_CODE, observe_alias, begin=slot, end=slot)
    pc = sym["leo_mapped"]
    for name, sr, label, fmt, ssw, offset, status, result in (
        ("read", 0x2711, "leo_read_fault", 0xb008, 0x145, 4, 0x402, 0xabcdef01),
        ("write", 0x2718, "leo_write_done", 0xa008, 0x105, 8, 0x802, 0x89abcdef),
    ):
        handler = sym["leo_buserr"]
        b.run(pc, handler, budget=100000)
        pc = handler
        frame_sp = b.core.reg_read(SP)
        addr, saved = slot + offset, sym[label]
        check(word(b.vbr+8) == handler and len(b.pending) == 1, "wrong fault handler")
        frame = b.frames[-1]
        check(value("lwp0upa") <= frame_sp <= sp-len(frame) and
              b.ram[frame_sp:frame_sp+len(frame)] == frame, "wrong exception stack")
        check(struct.unpack_from(">HIH2xH4xI", frame) == (sr, saved, fmt, ssw, addr),
              f"unexpected {name} frame")
        if name == "read":
            check(fetches == [(pa, pa | WP | 1) for pa in (pages, pages+PAGE)],
                  "wrong executable aliases")
            check(not pte(slot), "read page already mapped")
            pc = sym["leo_write_fault"]
            b.run(handler, pc, budget=100000)
        else:
            check(pte(slot) & (MASK | WP | 3) == (pages+PAGE) | WP | 1 and
                  word(pages+PAGE+8) == 0 and struct.unpack_from(">I", frame, 24)[0] == result,
                  "protected store or output buffer")
        trace.append(f"{name} frame {frame.hex(' ', 2)}")
        expected += (f"{name} SR={sr:04x} PC={saved:08x} FMT={fmt:04x} SSW={ssw:04x} "
                     f"VA={addr:08x} SP={frame_sp:08x} MMUSR={status:04x} result={result:08x}\r\n")

    b.run(pc, sym["leo_wait"], budget=100000)
    check(len(b.frames) == 2 and not b.pending and b.core.reg_read(SP) == sp and
          word(b.vbr+8) == sym["buserr2030"] and not pte(slot), "incomplete fault recovery")
    check(word(pages+PAGE+8) == 0x89abcdef, "store did not reach physical RAM")
    port = value("leo_io")
    tag = b.mmu.atc.get((DATA, port))
    check(tag and tag.inhibit and tag.base == IO, "missing cache-inhibited console translation")
    check(port == value("leo_iova") != IO and pte(port) & (MASK | CI | WP | 3) == IO | CI | 1,
          "console did not switch to the CI alias")
    check(b.mmu.tc == TC and b.cache_commands == [0x808]*3 and b._status() & 0xff00 == 0x2700,
          "unexpected final TC, caches or supervisor state")
    console_cycles(b.cycles[before:], expected.encode())
    check(b.rp.console == PROMPT + MESSAGE + expected.encode(), "wrong mapped transcript")
    trace.extend(budget(value("lwp0upa"), value("leo_nextpa"), value("leo_free_start"),
                        value("leo_free_end"), value("msgbufpa")))
    trace.append(f"PC {b.core.reg_read(PC):08x} LWP0 SP {sp:08x} TC {b.mmu.tc:08x}")
    return trace


def boot():
    options = (OUT / "opt_m68k_arch.h").read_text().splitlines()
    active = {line.split()[1] for line in options if line.startswith("#define")}
    check(active == {"M68030", "M68K_MMU_68030", "M68K_MMU_MOTOROLA"},
          f"unexpected CPU, MMU or FPU options {active}")
    image, card = KERNEL.read_bytes(), CARD.read_bytes()
    loads = segments(image)
    check(card == pack(image), "SD image differs from the kernel")
    sym = symbols(KERNEL)
    check(sym["kernel_text"] == sym["start"] == RESERVE, "kernel entry symbols")
    check(sym["etext"] == loads[1][2] and sym["end"] == loads[1][2] + loads[1][5],
          "ELF and bootstrap extents disagree")
    check("bootinfo_startup1" not in sym, "unexpected Linux bootinfo dependency")
    for name in ("main", "uvm_init", "pmap_bootstrap1", "pmap_bootstrap2"):
        check(RESERVE <= sym[name] < sym["etext"], f"missing kernel text for {name}")
    b = Board(MONITOR, jp2=False, card=card)
    b.rp.receive(0, b"load\rgo\r")
    b.sweep()
    b.load(sym["start"])
    handoff(b, image, loads)
    low, high = bytes(b.ram[:RESERVE]), bytes(b.ram[-RESERVE:])
    before = len(b.cycles)
    b.run(sym["start"], sym["pmap_bootstrap1"])
    check(b.core.reg_read(PC) == sym["pmap_bootstrap1"] and b.mmu.tc == 0,
          "did not enter shared pmap with translation disabled")
    b.run(sym["pmap_bootstrap1"], sym["leo_handoff"], budget=500000)
    check(not b.frames and b.mmu.tc == b.vbr == 0, "early exception or MMU transition")
    check(b.core.reg_read(SP) == sym["tmpstk"] == sym["cpu_info_primary"] + PAGE,
          "unexpected bootstrap stack")
    check(b.ram[:RESERVE] == low and b.ram[-RESERVE:] == high, "reserved RAM changed")
    for name, expected in (("leo_ram", TOP), ("leo_io", IO), ("physmem", TOP // PAGE),
                           ("cputype", 1), ("mmutype", 0xffffffff), ("fputype", 0)):
        check(struct.unpack_from(">I", b.ram, sym[name])[0] == expected, f"bad {name}")
    layout = allocations(b.ram, sym)
    console_cycles(b.cycles[before:], MESSAGE)
    check(b.rp.console == PROMPT + MESSAGE, "wrong kernel console bytes")
    trace = [f"{label} SHA256 {sha256(data).hexdigest()}"
             for label, data in (("ROM", b.image), ("ELF", image), ("SD", card))]
    trace += [f"CMD17 {len(b.rp.reads)} reads, highest LBA {max(b.rp.reads)}",
              f"PC=A0 {RESERVE:08x} A1 {IO:08x} D0=SP {TOP:08x} SR 2700 VBR=TC 0"]
    for _, offset, addr, _, filesz, memsz, flags, _ in loads:
        trace.append(f"PT_LOAD flags {flags} offset {offset:08x} address {addr:08x} "
                     f"file {filesz} memory {memsz} zero tail {memsz-filesz}")
    trace += layout + [f"PC {b.core.reg_read(PC):08x} SP {b.core.reg_read(SP):08x} TC 0"]
    trace.extend(mapped(b, sym))
    check(b.ram[:RESERVE] == low and b.ram[-RESERVE:] == high, "mapped boot changed reserved RAM")
    (OUT / "console.log").write_bytes(b.rp.console)
    (OUT / "boot.txt").write_text("\n".join(trace) + "\n")
    print(*trace, sep="\n")
    print(b.rp.console.decode("ascii"), end="")


if __name__ == "__main__":
    boot()
