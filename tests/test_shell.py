"""Offline checks for Step 16. The live boot is an explicit Make target."""
import struct
import unittest

from sim.shell.boot import expected_reads, verify
from sim.shell.build import replace_once


OUTPUT = b"""leo68k
> load
entry 00010000
> go
NetBSD/leo68k 11.99.12 (SHELL) 68030 pre-MMU
NetBSD/leo68k 68030 post-MMU
MC68030 CPU+MMU, emulated FPU
total memory = 32768 KB
avail memory = 27804 KB
root on md0a
root file system type: ffs
leo# check && echo OK
clock 210 ms
fork pid=47 child=48 exit=37
FPU 1.5 * 2.25 + 0.125 = 3.5
OK
leo# echo $((6*7))
42
leo# exit
[   9.6700030] entropy: best effort
leo# echo $((20+3))
23
leo# """.replace(b"\n", b"\r\n")
STATS = ("iacks=971 timer=934 rx=51 user=841155 fline=28 faults=560 "
         "syscalls=561 sectors=8493 latch=3 new_fline=24")


class ShellTests(unittest.TestCase):
    def test_guest_output(self):
        self.assertIn("sleep=210 ms", verify(OUTPUT, STATS, 8493))
        for before, after in (
            (b"load", b"skip"), (b"post-MMU", b""), (b"emulated FPU", b"68881"),
            (b"27804", b"32768"), (b"md0a", b"sd0a"), (b"ffs", b"nfs"),
            (b"210 ms", b"199 ms"), (b"210 ms", b"1001 ms"),
            (b"child=48", b"child=47"), (b"exit=37", b"exit=0"),
            (b"3.5", b"3.6"), (b"\r\nOK", b""), (b"42", b"0"),
            (b"exit\r", b""), (b"23\r", b"panic:\r"),
        ):
            with self.subTest(before=before), self.assertRaises(ValueError):
                verify(OUTPUT.replace(before, after), STATS, 8493)

    def test_transcript_alone_cannot_pass(self):
        for key in ("iacks", "timer", "rx", "user", "faults", "syscalls",
                    "sectors", "latch", "new_fline"):
            with self.subTest(key=key), self.assertRaises(ValueError):
                verify(OUTPUT, STATS + f" {key}=0", 8493)

    def test_sector_count_includes_partial_sectors_but_excludes_bss(self):
        header = struct.pack(">16sHHIIIIIHHHHHH", b"\x7fELF\1\2\1", 2, 4, 1, 0x10000,
                             52, 0, 0, 52, 32, 1, 0, 0, 0)
        ph = struct.pack(">8I", 1, 510, 0x10000, 0x10000, 4, 4096, 5, 2)
        elf = (header + ph).ljust(514, b"\0")
        self.assertEqual(expected_reads(elf), 4)
        with self.assertRaises(ValueError):
            expected_reads(elf[:-1])

    def test_reject_ambiguous_cpu_hook(self):
        self.assertEqual(replace_once("abc", "b", "B"), "aBc")
        for text in ("ac", "abbc"):
            with self.assertRaises(ValueError):
                replace_once(text, "b", "B")
