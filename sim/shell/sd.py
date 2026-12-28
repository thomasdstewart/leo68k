"""Write the disposable SD root, terminate the guest and cold boot a second process."""
from hashlib import sha256
import re
import shutil
import subprocess

from netbsd.source import SOURCE
from rom.sdcard import ROOT, RECORDS, SLOTS, record
from scripts.sd import install
from sim.sd import Card
from sim.shell.boot import check, interact, ROM
from sim.shell.build import EMULATOR, PIN

OUT = SOURCE.parent / "sd"


def session(card, operation, slot):
    console, cpu = OUT/(operation+".log"), OUT/(operation+".cpu")
    command = f"persist {operation} && echo OK\r".encode()
    with console.open("wb", buffering=0) as log, cpu.open("wb") as err:
        with subprocess.Popen([EMULATOR, ROM, card, "--disposable"], stdin=subprocess.PIPE,
                              stdout=subprocess.PIPE, stderr=err, bufsize=0) as proc:
            try:
                interact(proc, log, [command])
            finally:
                if proc.poll() is None:
                    proc.kill()
    stats = cpu.read_text().splitlines()[-1]
    text = console.read_text()
    for expected in ("leo68k\n> load\nslot "+slot+" entry 00010000\n> go",
                     "(SDROOT) 68030 pre-MMU", "68030 post-MMU", "root on leosd0a",
                     "root file system type: ffs", "root read-only", "persistent data OK\nOK\n"):
        check(expected in text, f"missing {expected!r}, see {console}")
    counters = {k: int(v) for k, v in re.findall(r"(\w+)=(\d+)", stats)}
    if operation == "write":
        check("write fsync sync read-only OK" in text, "missing sync")
        check(counters["flushes"] > counters["writes"] > 0, "missing CMD24 or explicit flush")
    else:
        check(counters["writes"] == 0, "read-only boot wrote to SD")
    return f"{operation} slot {slot} {stats}"


def main():
    report = OUT/"boot.txt"
    report.unlink(missing_ok=True)
    subprocess.run(["sha256sum", "-c", "SHA256SUMS"], cwd=OUT, check=True)
    card = OUT/"disposable.img"
    card.unlink(missing_ok=True)
    shutil.copyfile(OUT/"sd.img", card)
    initial = card.read_bytes()
    split = ROOT*512
    lines = [f"Hatari {PIN}", f"{sha256(ROM.read_bytes()).hexdigest()}  monitor.bin",
             (OUT/"SHA256SUMS").read_text().strip(), session(card, "write", "A")]
    changed = card.read_bytes()
    check(initial[:split] == changed[:split], "root write touched boot area")
    check(initial[split:] != changed[split:], "no change on disk")
    # Cold restart into monitor maintenance. Send the actual kernel
    # through CDC 1 and boot the newly committed slot on the next reset.
    image = (OUT/"boot.img").read_bytes()
    blocks = len(image)//512
    medium = Card({})
    with card.open("r+b", buffering=0) as disk:
        def sector(op, lba, block):
            disk.seek(lba*512)
            if op == "read":
                return disk.read(512)
            return block if disk.write(block) == 512 else None

        medium.callback = sector
        medium.park()
        check(install(medium.exchange, image) == (2, 1), "CDC upload failed")
    check(medium.writes == [RECORDS[1], *range(SLOTS[1], SLOTS[1]+blocks), RECORDS[1]],
          "write outside inactive slot")
    updated = card.read_bytes()
    expected = bytearray(changed)
    start = SLOTS[1]*512
    expected[start:start+len(image)] = image
    offset = RECORDS[1]*512
    expected[offset:offset+512] = record(image, 1, 2)
    check(updated == expected, "upload content or guard region changed")
    del expected, changed, initial
    lines.append(f"CDC verified {blocks} sectors, slot B generation 2")
    lines.append(session(card, "read", "B"))
    check(updated == card.read_bytes(), "read-only boot changed media")
    report.write_text("\n".join(lines)+"\n")
    print(report.read_text(), end="")


if __name__ == "__main__":
    main()
