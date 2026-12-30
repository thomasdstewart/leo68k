# Independent boot ROM

**Design complete.** The destructive diagnostic runs on the
MC68030 with the RP2354B held in reset. It needs no serial port, interrupt,
stack access or peripheral firmware. It replaces the entire contents of
both DRAM banks. Use it only on a cold start with expendable RAM contents.

The separate [monitor image](management.md#rom-update) supports protected in-system programming. This independent diagnostic has no uploader.

## Key findings

- The first 12 bytes match the [local boot trace](local.md). The initial
  ISP is `02000000`, PC is `F0000008` and the first two instructions are NOPs.
- The CPU checks all four byte lanes in each bank, then writes and reads
  every longword twice with complementary patterns. Only the routine
  copied to DRAM can light the steady success LED.
- The built image passed in Unicorn's M68030 CPU model. All 14 diagnostic
  codes produced the expected groups of LED writes. [Core bring-up](bringup.md)
  also passes with the board models. Physical operation remains open.

## Build and inspect

Install the [Debian tools](../hardware/README.md#local-checks). From the
repository root run the following commands.

```sh
make rom-test
cd build/review/rom
sha256sum -c leo68k.bin.sha256
```

`make rom` builds without executing the tests. The default GNU tool prefix
is `m68k-linux-gnu-`. Override it with `CROSS_COMPILE` if needed.
The Hardware workflow includes the same files in its review artifact.
Program **leo68k.bin** starting at flash offset zero, in file order.
For first use and recovery use the [off-board DIP programming procedure](schematic.md#programming-and-io).
Keep `leo68k.elf` for symbols, `leo68k.map` for section locations and
`leo68k.lst` for the vectors and disassembly. Leave build outputs under
`build/`.

## Reset and calculations

The 74-series controller initializes DRAM before it releases the CPU.
This ROM assumes an external reset with the low flash alias active,
supervisor mode, interrupt mask 7 and translation disabled. It leaves
A7 at the first address above RAM. A7 is never dereferenced. The two
reset longwords are the only vectors provided. Do not enter this image
as an ordinary subroutine or enable interrupts.

| Address or range | Action |
| --- | --- |
| `00000000–00000007` | Read `02 00 00 00 F0 00 00 08` through the 8-bit alias, most significant byte first. |
| `F0000008` | Begin in permanent high ROM. Write `00000808` to CACR with MOVEC. Bits 11 and 3 invalidate both caches. Both enable bits stay clear. |
| `D0000000` | Write supervisor byte `01` to drop the overlay and extinguish LED1. Every subsequent latch write keeps ROM_OFF set. |
| `00000000` and `01000000` | Zero the first longword of each bank, then write bytes `12 34 56 78` in order. Check the requested byte and the entire word after each write. |
| `00000000–01FFFFFF` | Fill both banks before comparing either. At aligned byte address A store A XOR `55AA55AA`. Verify, then repeat with mask `AA55AA55`. The unique addresses expose aliasing across A24 and within a bank. |
| `00001000` | Copy the linked routine from high ROM and compare every copied longword. Jump to the DRAM address. Check the PC-relative entry address, write and read `68C030A5` at `00002000`, light LED1 and loop in DRAM. |

The image spans `F0000000–F007FFFF`, or 2¹⁹ = 524,288 bytes. Unused
space after the aligned payload reads `FF`. The linker uses separate
flash load and RAM execution addresses. In this build the copy
starts at `F0000158`, spans 48 bytes including alignment, and the
success loop is at `00001026`.

Each 16 MiB bank contains 4,194,304 aligned longwords. Two complete
fills and two comparisons transfer 128 MiB of data, excluding fetches,
lane tests and relocation. The diagnostic exercises every data bit
in both states. It cannot certify retention, all coupling faults or
the electrical timing of a real SIMM.

## LED1 diagnostics

The [monitor heartbeat](board-review.md#monitor-heartbeat) applies only to
the online monitor prompt. Keep this standalone image independent of USB,
the RP timer and the other indicators.

Count flashes between long dark gaps. A pulse has one unit on and one
off. Each group adds five dark units. One unit is 65,536 iterations
of a decrement and branch. The count is independent of CPU speed.
Actual pulse width depends on clock, instruction fetches and bus waits.
No elapsed time has been measured.

| LED1 | Failed check |
| --- | --- |
| 1–4 pulses | Bank 0 byte offsets 0–3 respectively |
| 5–8 pulses | Bank 1 byte offsets 0–3 respectively |
| 9 or 10 pulses | First pattern in bank 0 or 1 respectively |
| 11 or 12 pulses | Complementary pattern in bank 0 or 1 respectively |
| 13 pulses | Copy from flash differs on DRAM readback |
| 14 pulses | DRAM routine detected an unexpected entry address or scratch mismatch |
| Steady on | All comparisons passed and the DRAM routine reached the success path |

Offsets 0–3 use CAS3# through CAS0# respectively. A code identifies
the failed comparison, which may involve an adjacent lane. A0 holds
the first mismatching aligned address on a sweep failure. A dark LED
can mean reset, test in progress or a fault before diagnostics could
run. The ROM cannot promise a blink after a bus exception, bad vector
or loss of instruction fetch. Confirm success with the DRAM fetch trace.

## Simulation

`tests/test_rom.py` checks the vectors, complete section bytes, erased
tail and disassembly. It starts the raw image at the vector PC with
ISP and SR initialized, flash read-only, no I/O mapping and no RAM
mapping until the first correct byte write to the local latch.
Unicorn 2.1.1 runs the M68030 instruction stream. A separate inspection
compares all 8,388,608 words after each fill. The uninterrupted run
reached the RAM loop with the latch sequence `01 03`.

Single-bit changes before each lane read, at the last byte of each
bank on each pattern, after copying and before scratch readback
produced codes 1–14. A separate neighbouring-byte change was also
caught. Tests count actual latch writes through a group and verify
the branch back to repeat it.

This model seeds reset state directly and uses flat memory. It does
not simulate reset-vector bus cycles, cache circuitry, MMU timing,
CAS wiring, refresh, BERR or waits. [Core bring-up](bringup.md) connects the CPU to the
board models and replays gate timing at 16 and 25 MHz. The CPU test
alone makes no clock-rate claim.

## Bench checks — open

No measurements exist. Record board and firmware revisions, image
checksum, supply, clock, probe loading and capture references.
Use the [power and clock procedures](schematic.md#bench-checks--open)
at 16 MHz first. Repeat at the upper target only after timing qualification.

| Procedure and probes | Pass limits |
| --- | --- |
| Verify the programmed U3 against the entire image. Fit JP2, release JP1, probe TP106, TP10, TP11, TP93, U3 address pins, D31–24 and TP33–34. | Zero byte mismatches, RUN ≤0.8 V. Eight vector bytes in order, then `4E 71 4E 71` at high ROM. DSACK1:0 = 10 on flash. |
| Trigger on TP95 LOCAL_ACK. Observe D24–25, TP92 OVERLAY, TP40 WE#, TP41–44 RAS# and TP45–48 CAS#. Capture both bank bases and final longwords. | First latch byte `01` removes the alias before RAM writes. Byte writes select only the expected CAS. Both banks complete both sweeps with no BERR# at TP35. |
| Capture FC2–0, AS#, A31–0, TP91 LED_K and TP95 after the copy. Hold JP2 throughout, then repeat after external reset. | Supervisor program fetches at `00001000` and the success loop, scratch matches, latch `03`, LED steady on, no I/O cycles. External reset restores the alias and extinguishes LED1. |
| On a diagnostic fixture inject one readback bit error at a time at the simulation checkpoints. Observe LED1, TP91 and TP95. | Two consecutive groups match the table for each injected error, without a steady pass. Leave open until a suitable fixture exists. |

## Sources and assumptions

- Motorola MC68030 User's Manual, [reset exception][reset] pp. 8-2
  and 8-5, [cache reset and CACR][cache] pp. 6-20–6-21, Fig. 6-14.
  The hardware reset also disables the caches and MMU. The explicit
  CACR write preserves the cache-off policy.
- [Core parts](parts.md#evidence) cites Motorola bus pp. 7-7 and
  7-103–105, Microchip SST39SF040 DS20005022C pp. 5–6 and 11–14,
  and the Micron 32 MB module diagram and pin assignments.
- [Latch contract](bus.md#reset-and-local-latch) and
  [SIMM mapping](simm.md#big-endian-data-wiring) define the board-specific
  addresses, lane order and polarity.

[reset]: ../datasheets/mc68030um-10-section-08-exception-processing.pdf
[cache]: ../datasheets/mc68030um-08-section-06-on-chip-cache-memories.pdf
