# ROM monitor and SD boot

**Step 14 · Design complete in simulation.** The monitor starts after
the independent 68030 diagnostic. The [Step 13 service model](firmware.md#calculations-and-timing-limits)
passes. Physical operation remains open. [Step 14E](../PLAN.md#before-fabrication)
adds a short dark pulse on STATUS once a second at the online prompt.

## Key findings

- The monitor completed both 32 MiB sweeps and lit LED1 before its first
  I/O access. A missing console leaves the LED visible. The standalone
  [diagnostic image](rom.md) is unchanged and never probes the RP2354B.
- The linked monitor loaded two ELF segments from a four-sector disk image.
  The payload checked its entry registers, data and 1,024 zeroed BSS bytes
  and printed `payload OK` on the simulated console.
- The loader checks every program header before writing any payload byte.
  A failed read during copying may leave a partial image in DRAM. The
  monitor rejects `go` until a new load succeeds.

## Reproduce the boot

Use the [local toolchain](../hardware/README.md#local-checks) and run
from the repository root.

```sh
make monitor-test
cd build/review/monitor
sha256sum -c SHA256SUMS
cat console.log
```

`make monitor` builds the 512 KiB `monitor.bin`, linked ELF, map,
disassembly, stack usage report, `payload.elf`, `sd.img` and checksums.
`make monitor-test` adds the serial transcript. CI runs these tests as
part of `make check` and saves the review directory. Use `make bringup`
for the separate Step 12 boot with the southbridge held in reset.

## Console

The `flash` command requires the [exclusive management link](management.md#rom-update). It replaces any staged payload. Use the host utility for framing and keep JP4 open outside service.

Open CDC 0 with DTR asserted. The 68030 checks ID and ABI, masks I/O
interrupts and polls the [byte registers](southbridge.md#register-contract).
It waits for a link before printing the prompt. Enter one command per
prompt, using spaces and one to eight hexadecimal digits without a prefix.
CR, LF and CRLF work. Backspace and delete remove a character. An overrun,
invalid control byte or line over 79 characters discards the command.

| Command | Effect |
| --- | --- |
| `help` | List commands and arguments. |
| `dump 10000 10` | Show 16 bytes. Limit each dump to 100 hex bytes. |
| `write 10000 AF` | Write one byte and check readback. |
| `memtest 10000 100` | Destructively fill and verify 256 bytes twice, using the low offset byte XOR 55 then AA. Report the first failing address. |
| `load` | Read the boot image from SD and report the validated entry address. |
| `sd` | Clear the entry and idle staging. Park for a [CDC 1 update](management.md#step-17-firmware-and-ownership). Commands return `SD busy` while parked or updating. |
| `go` | Jump to the most recently loaded entry. A write, destructive test, media generation change, maintenance grant or failed load invalidates it. |

Only `00010000–01FEFFFF` is available to the commands and loader.
The low 64 KiB holds vectors, the DRAM test and scratch. The top
64 KiB is for the descending supervisor stack. No arbitrary I/O,
ROM access or user-supplied jump address is allowed. These checks protect
the monitor while it is running. Use trusted payloads because launched
code has supervisor privileges.

## STATUS heartbeat

After the RAM diagnostic, LED1 stays lit through ID and ABI checks and
the wait for CDC 0. With LINK high the monitor sets a periodic 1 ms
[bridge timer](southbridge.md#register-contract) with interrupts masked.
It never waits for a tick. The prompt reads registers 34–37 in order
so that the first byte snapshots the 32-bit counter. The RP firmware
supplies milliseconds in `firmware/rp2354b/main.c` and commits the
divisor on the low-byte write in `io.c`.

For each second, STATUS is on for 900 ticks and off for 100. Unsigned
subtraction handles wrap at 2³² ms (about 49.7 days). Late polls skip
missed pulses. Input and echo continue. Only a change of state writes
the [local latch](bus.md) at D0000000, using supervisor byte 01 for
dark and 03 for lit. Both preserve ROM_OFF. A stalled transmitter,
lost link or command restores steady light. The next prompt or renewed
link starts a fresh period. A stopped clock can freeze the indication.

A byte at 00002000 in reserved diagnostic scratch records the dark
phase. The ROM exception handler uses it to relight STATUS once if
needed, without any further southbridge access. This assumes working
RAM and local decode. Before `go` the monitor stops the timer and
clears expired and missed flags. The payload owns the latch and timer
from entry and must initialise its own time base.

## Card layout and loader

The monitor accepts both legacy single-image cards and [dual-slot
cards](management.md#interrupted-uploads-and-rom-changes). For v2 it reads
both records, tries the newest valid generation first (A on a tie),
then falls back to the other slot. Each contains the following image,
with LBAs relative to its start. `load` reports the selected slot.
It hashes the same bytes it loads, including headers, unused file
sections and padding. A failed digest can leave partial writes in
DRAM. Only a fully validated image can set the entry. A missing card
or two bad slots return control to the prompt. After an update always
use `load` again before `go`. The standalone test ROM is unchanged.

Build an image with `python3 rom/mkimage.py input.elf output.img`.
Use a fresh output file. This raw format occupies the start of a card,
including any old partition table. Use expendable media only. It has
no filesystem, partition table or signature verification.

| Location | Contents |
| --- | --- |
| LBA 0, bytes 0–7 | ASCII `LEO68K01` |
| LBA 0, bytes 8–11 | Unsigned big-endian ELF length in bytes, 52 through 33,554,432 |
| Rest of LBA 0 | Reserved, written as zero |
| LBA 1 onward | Contiguous ELF, zero-padded to a 512-byte boundary |

Use big-endian ELF32 version 1, ET_EXEC, EM_68K. The program table starts
at file offset 52, immediately after the ELF header. Require 1–14 entries
of 32 bytes each. Ignore PT_NULL, PT_NOTE, PT_PHDR and PT_GNU_STACK.
Reject other types except PT_LOAD. No dynamic linking or relocations are
performed. Section headers are unnecessary.

For each PT_LOAD require equal virtual and physical addresses, a nonempty
memory range entirely inside the permitted DRAM window, no memory overlap,
file size at most memory size and all file bytes inside the declared length.
Only R, W and X flag bits are accepted. Alignment is 0, 1 or a power of
two with congruent address and file offset. The even entry must have at
least one complete instruction word in executable file-backed bytes.
Copy those segments and clear each memory tail, including pure BSS.

The monitor resets idle SD staging, writes the LBA most significant byte
first, submits command 01 and consumes 512 bytes on success. A busy
controller at submission or 2,000,000 unsuccessful status polls ends
the load. This is a poll count. Elapsed time depends on CPU clock,
flash waits and RP service. Console waits are intentionally unbounded.
A bus exception enters a ROM loop with no further I/O. Use external reset
to restart after a fault.

## Entry contract

`go` jumps without a return address. All numeric register values below
are hexadecimal. Other general registers are unspecified.

| State | Value |
| --- | --- |
| PC, A0 | ELF entry, `00010000` in the example |
| A1 | `E0000000`, southbridge base |
| D0 | `02000000`, DRAM size in bytes |
| ISP / A7 | `02000000`, first push descends into reserved RAM |
| SR | `2700`, supervisor, interrupt mask 7, trace off |
| VBR | Zero, reset words copied to RAM and vectors 2–255 point to the offline loop |
| MMU and caches | Translation and transparent translation disabled, both caches disabled, overlay removed |

Install new vectors and a stack before unmasking interrupts. The
payload owns the machine until external reset.

## Calculations

- The 512-byte header sector of the ELF fits at most
  floor((512 − 52) / 32) = 14 program headers. Validated segment
  descriptions stay on the stack while the sector buffer is reused.
- Subtracting two 64 KiB reservations from 32 MiB leaves 33,423,360
  bytes. Check lengths against the remaining bytes before adding, so
  wrapped end addresses cannot pass. GCC reports 1,628 bytes for the monitor function
  and 332 for the SHA-256 compression function. Allow additional
  space for calls and exception frames.
- The sample data segment contains 516 initialized bytes and 1,024
  BSS bytes. Its file data crosses a sector boundary.

## Simulation

Fourteen tests execute the cross-built monitor in Unicorn's M68030 model.
The fixture links the Step 13 C register engine and connects its FIFOs
to a simulated terminal. It supplies actual disk image sectors in place
of the SPI worker. The tests include dual-slot fallback, parking and entry invalidation. Tests
also check delayed console attachment, bad ID, RX overflow, injected
readback faults, protected boundaries, invalid headers, overlapping
segments, bad entries, absent or truncated media and stuck busy status.

The heartbeat fixture advances the real register engine at controlled
intervals. It checks 899/900 and 999/1,000 ms edges, rollover between
snapshot bytes and during a pulse, typing during darkness, link loss,
reconnection and command execution. With I/O unmapped, dispatch through
the installed vector 2 restores STATUS. The test payload runs with the
timer stopped and no subsequent latch writes. `make rom-test` separately
checks all standalone diagnostic codes.

The `make monitor-test` fixture starts from the image vectors with flat RAM enabled on
overlay removal. It omits physical reset sequencing, BERR stack frames,
MMU circuitry, instruction timing, USB enumeration and SPI signalling.
The tests check the installed vector addresses. The separate
[Step 15D board tests](netbsd.md#15d-board-and-peripherals) exercise
vector 2 dispatch, MMU translation and SPI commands in simulation.
The [LEO68K kernel test](netbsd.md#15e-leo68k-kernel) also checks the
entry registers, all loaded bytes and the zero-filled tail before the
first kernel instruction. It verifies both monitor reservations again
after the [MMU handoff and fault tests](netbsd.md#15f-mmu-handoff).
The [single-user boot](netbsd.md#16-single-user-shell) uses the same
monitor and raw image format. It loads a kernel with an embedded FFS
root, exercises the shell and rechecks both reservations. Use
`build/netbsd/shell/sd.img` for that test. The standalone `md.img`
contains only the RAM disk.
Physical boot and service measurements remain open.

## Bench checks — open

No measurements exist. Follow [core bring-up](bringup.md#bench-checks--open)
at 16 MHz first. Repeat at the upper target only after timing qualification.
Record board revision, image hashes, CPU clock, probe loading, bus captures
and both serial logs.

| Procedure and probes | Pass limits |
| --- | --- |
| Verify U3 against monitor.bin. Hold JP2 fitted. Capture TP106 RUN, TP91 LED_K, TP95 LOCAL_ACK, TP35 BERR#, address and data buses. | Latch 01 then 03 before any I/O. Steady LED. The absent peer faults by decision 64. Vector fetch at 00000008 followed by the offline ROM loop, with no repeated I/O. |
| Power off, remove JP2 and leave J4 unplugged through RAM test. Attach J4, assert DTR and run the console examples. Probe TP99/100, TP33–35 and TP91. | Steady LED before attachment. Prompt on CDC 0 only. Read back AF, memtest returns OK. Writes to 8 and 01FFFFFF return range with no write cycle to those addresses. |
| Probe TP91 LED_K, TP95 LOCAL_ACK, TP92 ROM_OFF and D31–24 with the online prompt idle for 10 s. Type during a dark pulse, run memtest, disconnect CDC and reconnect. | Dark for 80–120 ms every 0.9–1.1 s at idle. Only 01/03 at LED edges, alias stays off. No lost bytes. Steady during command and disconnect. |
| During a dark pulse assert U4 RUN low using the debug fixture. Capture TP35 BERR#, TP91 and TP95. Reset and repeat with a valid load and go instead. | Fault dispatch restores 03 once, then no I/O. Normal handoff enters with STATUS lit and no further monitor latch writes. |
| At J5 probe GP32–35/44. Use the sample image, issue load and go. Observe CPU address, FC and AS# during handoff. | Reads of LBAs 0, 1, 1, 2, 3 in order. Entry 00010000, supervisor program fetch there and exactly one payload OK. No BERR#. |
| Reset, try an empty socket and a damaged ELF, then remove the card during load. Probe GP44 and log CDC 0. | SD error or invalid image, prompt returns, go reports load first. No payload fetch. Reinsert valid media and repeat successfully. |

## References

- Motorola MC68030 User's Manual, [section 8][exceptions], pp. 8-2–8-3
  (Table 8-1), 8-5 (reset state) and 8-7–8-8 (bus error). See
  [cache and flash references](rom.md#sources-and-assumptions) for
  CACR pp. 6-20–6-21 and SST39SF040 pp. 5–6 and 11–14.
- System V ABI, [ELF header](https://gabi.xinuos.com/elf/02-eheader.html)
  and [program headers](https://gabi.xinuos.com/elf/07-pheader.html).
  The restricted format, raw envelope and entry convention are project choices.
- [RP2354B firmware](firmware.md) records SD assumptions and outstanding
  source checks. [Bus timeout](bus.md) and [interface timing](southbridge.md#time-budgets)
  apply unchanged.

[exceptions]: ../datasheets/mc68030um-10-section-08-exception-processing.pdf
