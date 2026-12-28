"""Cold-boot the monitor, drive the single-user TTY and verify guest results."""
from hashlib import sha256
import os
from pathlib import Path
import re
import select
import subprocess
import time

from netbsd.elf import HEADER, PROGRAM, problems
from netbsd.kernel import SHELL_OUT as OUT
from rom.mkimage import pack
from sim.shell.build import EMULATOR, PIN

ROM = Path("build/review/monitor/monitor.bin")
PROMPT = b"leo# "
COMMANDS = (b"check && echo OK\r", b"echo $((6*7))\r", b"exit\r", b"echo $((20+3))\r")
START = ("leo68k\n> load\nentry 00010000\n> go\n"
         "NetBSD/leo68k 11.99.12 (SHELL) 68030 pre-MMU\nNetBSD/leo68k 68030 post-MMU\n")


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def expected_reads(elf):
    errors = problems(elf)
    check(not errors, str(errors))
    count = 2  # LEO68K01 and the ELF program table
    for i in range(HEADER.unpack_from(elf)[10]):
        kind, offset, _, _, size, *_ = PROGRAM.unpack_from(elf, HEADER.size + i*PROGRAM.size)
        if kind == 1:
            count += (offset % 512 + size + 511) // 512
    return count


def verify(console, stats, sectors):
    text = console.decode("ascii").replace("\r\n", "\n")
    check(text.startswith(START), "bad monitor or MMU transition")
    check(not re.search(r"panic:|console session:|exec /bin/sh:|fatal trap", text), "guest failure")
    parts = text.split(PROMPT.decode())
    check(len(parts) == len(COMMANDS)+2 and not parts[-1], "missing prompt")
    boot, test, calc, _, again, _ = parts
    for line in ("MC68030 CPU+MMU, emulated FPU", "total memory = 32768 KB",
                 "root on md0a", "root file system type: ffs"):
        check(line in boot, line)
    available = re.search(r"avail memory = (\d+) KB", boot)
    check(available and 0 < int(available[1]) <= 32768-3072-128, "invalid available memory")
    for command, output in zip(COMMANDS, parts[1:]):
        check(output.startswith(command[:-1].decode()+"\n"), "bad TTY echo")
    clock = re.search(r"^clock (\d+) ms$", test, re.M)
    check(clock and 200 <= int(clock[1]) <= 1000, "monotonic sleep")
    fork = re.search(r"^fork pid=(\d+) child=(\d+) exit=37$", test, re.M)
    check(fork and int(fork[1]) > 1 and int(fork[2]) > 1 and fork[1] != fork[2], "fork/wait")
    check("FPU 1.5 * 2.25 + 0.125 = 3.5\nOK\n" in test, "guest floating point or exit status")
    check("42" in calc.splitlines() and "23" in again.splitlines(), "shell arithmetic or restart")
    counts = {k: int(v) for k, v in re.findall(r"(\w+)=(\d+)", stats)}
    check(counts["latch"] == 3 and counts["sectors"] == sectors, "overlay or SD reads")
    check(counts["iacks"] >= counts["timer"] >= 20, "timer interrupts")
    check(counts["rx"] == sum(map(len, COMMANDS)), "console input count")
    check(min(counts[k] for k in ("user", "faults", "syscalls")) > 0, "user execution")
    check(counts["fline"] >= counts["new_fline"] >= 2, "missing user F-line exceptions")
    return f"available={available[1]} KiB, sleep={clock[1]} ms, fork/wait, software FPU, shell restart OK"


def interact(proc, log, commands=COMMANDS):
    deadline = time.monotonic() + 600
    for command in (*commands, None):
        output = bytearray()
        while not output.endswith(PROMPT):
            remaining = deadline - time.monotonic()
            if remaining <= 0 or not select.select([proc.stdout], [], [], remaining)[0]:
                raise TimeoutError(f"waiting for shell before {command!r}, see {log.name}")
            data = os.read(proc.stdout.fileno(), 4096)
            if not data:
                raise RuntimeError(f"premature emulator exit, see {OUT}/cpu.log")
            output.extend(data)
            log.write(data)
            check(len(output) <= 1024*1024, "runaway console output")
        if command:
            proc.stdin.write(command)
    proc.stdin.close()
    check(proc.wait(timeout=15) == 0, f"CPU or memory check failed, see {OUT}/cpu.log")


def boot():
    report = OUT/"boot.txt"
    report.unlink(missing_ok=True)
    subprocess.run(["sha256sum", "-c", "SHA256SUMS"], cwd=OUT, check=True)
    elf = (OUT/"netbsd").read_bytes()
    disk = (OUT/"md.img").read_bytes()
    check(len(disk) == 3*1024*1024 and elf.count(disk) == 1, "wrong RAM disk")
    check(pack(elf) == (OUT/"sd.img").read_bytes(), "wrong boot image")
    sectors = expected_reads(elf)
    console, cpu = OUT/"console.log", OUT/"cpu.log"
    with console.open("wb", buffering=0) as log, cpu.open("wb") as err:
        with subprocess.Popen([EMULATOR, ROM, OUT/"sd.img"], stdin=subprocess.PIPE,
                              stdout=subprocess.PIPE, stderr=err, bufsize=0) as proc:
            try:
                interact(proc, log)
            finally:
                if proc.poll() is None:
                    proc.kill()
    stats = cpu.read_text().splitlines()[-1]
    result = verify(console.read_bytes(), stats, sectors)
    report.write_text(f"Hatari {PIN}\n{sha256(ROM.read_bytes()).hexdigest()}  monitor.bin\n"
                      + (OUT/"SHA256SUMS").read_text() + stats + "\n" + result + "\n")
    print(report.read_text(), end="")


if __name__ == "__main__":
    boot()
