# Physical bus and reset

**Bus contract and decode tests complete.** The 68030 must boot with the RP2354B
held in reset. A 5 V, standard 74-series northbridge owns address decoding,
the overlay and LED, memory sequencing, refresh and all CPU responses.
Only an access to the I/O block may wait for the southbridge.

## Address selection

[spec/map.json][map] defines the physical byte ranges, including both
endpoints. The [README](../README.md) shows the windows and I/O offsets.
The following rules apply to **one external bus cycle**. Qualify selections
with AS# and use DS# for data transfer. Never commit a write on the early
cycle indication alone. A trailing # means active low.

1. External reset overrides selection. Disable drivers, clear the latch
   and timeout counter, and release all responses.
2. Decode FC2:0 before mapping memory. FC 7 goes exclusively to CPU space.
   Accept user data/program (1/2) and supervisor data/program (5/6) for
   ordinary memory. Reject FC 0, 3 and 4. Only FC 5 byte transfers may
   reach the local latch or I/O.
3. While the overlay is enabled, the low 512 KiB selects the same flash
   offsets as high ROM. Block writes to both views. Do not write through
   the overlay. DRAM above the alias remains decoded.
4. Otherwise use the selected region below. No target may respond to a
   partially decoded mirror. Fault all other addresses, unused window tails,
   reserved RAM, expansion and illegal directions or sizes with BERR#.

| Selected port | Transfers | CPU data lines | DSACK1:0 levels | CIIN# |
| --- | --- | --- | --- | --- |
| DRAM | Read/write, 32-bit port | D31–D0 | 00 | High |
| Flash, either view | Read, 8-bit port | D31–D24 | 10 | Low |
| High flash, armed with [JP4](management.md#rom-update) after overlay removal | FC 5 byte write | D31–D24 | 10 | Low |
| Local latch | Write one byte | D31–D24 | 10 | Low |
| I/O | Read/write one byte on synchronized ACK | D31–D24 | 10 | Low |

DSACK levels are physical pin states, so 10 asserts DSACK0# only. Leave
both high (11) while waiting, on errors and during autovectors. Keep
STERM# and CBACK# inactive. Do not request a retry with HALT#.
Select one termination and hold it through the cycle, then release it
before the next one. Register the decision so a late ACK cannot overlap
BERR# or start a second transfer.

The CPU signals bytes remaining with SIZ1:0 (01 byte, 10 word, 11 three,
00 long). Flash reads permit dynamic sizing, including four byte cycles per
aligned longword. For the latch and I/O require 01 at the pins and use
byte instructions in firmware. This checks individual beats only.
An unaligned or split operand can have earlier side effects before a
later beat faults. See the [SIMM byte enables](simm.md#deriving-the-enables).

## Reset and local latch

The supervisor must satisfy the [clock and power-up limits](parts.md).
Keep caches disabled and invalidate them before later enabling them.
Start with the southbridge bus buffers disabled by hardware and IPL2:0
pulled inactive. Count refresh and DRAM initialization independently
of instruction execution. Wait for [CPU_OK](refresh.md#power-up-and-clock)
before releasing the CPU. Keep the refresh divider running through
peripheral reset and HALT.

| Byte at D0000000 | CPU pin | Effect on successful supervisor byte write |
| --- | --- | --- |
| Bit 0, ROM_OFF | D24 | Writing 1 permanently selects low DRAM until external reset. Writing 0 preserves this bit. |
| Bit 1, LED | D25 | 1 lights the local LED, 0 extinguishes it. |
| Bit 2, FLASH_ARM | D26 | Enable service writes only with JP4 fitted and ROM_OFF already set. Cleared on reset or any latch write with bit 2 low. |
| Bits 7–3 | D31–D27 | Ignored. Write zero. |

Reset value is 00. The latch is write-only. Clock it once on a successful
transfer, after sampling valid data. Apply the new selection to the **next**
cycle. [U180 and U167](local.md#flash-and-local-outputs) implement the
sticky bit. The local startup sequence clears this state. A CPU-issued RESET instruction resets peripherals without
restarting the CPU, so it must not unexpectedly restore ROM over live RAM.

1. Read the initial stack pointer at 0–3 and PC at 4–7 in supervisor
   program space, most significant byte first. Flash supplies offsets 0–7.
2. Fetch the first instruction from the permanent high mapping. The PC must
   be even and point into that image. Avoid stack use and exceptions until
   DRAM and the vector table are usable.
3. After DRAM initialization, write 01 to D0000000 from high ROM. The next
   access to zero selects DRAM. High ROM stays readable. Writes of 02 and
   00 can now blink the LED without restoring the overlay. External reset
   always returns to step 1.

The [monitor heartbeat](board-review.md#monitor-heartbeat) uses
01 and 03 with ROM_OFF set. The other three indicators use
hardware signals and require no new latch bits or I/O registers.

## Cache policy

Only DRAM is eligible for caching. For a cacheable DRAM read, return
the **entire aligned longword** even on a byte request. The [SIMM decoder](simm.md) must
distinguish this case from byte writes. Keep CIIN# low on flash and
device cycles. Map device pages cache-inhibited in the MMU too. CIIN#
cannot invalidate a prior cache hit or undo a write. Do not confuse
the CPU's CIOUT# indication with the board's CIIN# input.

Drive CIIN# from the selected port and keep it stable through wait states,
including timeout. For asynchronous reads it is sampled at the beginning
of S4. Meet RC25 synchronous input setup ≥2 ns and hold ≥8 ns at every
rising clock edge while AS# is asserted. Do not wait for I/O ACK to decode it.

## Interrupts and faults

Use local autovectors for levels 1–7. Match a CPU-space byte read with
`(address & 0xFFFFFFF1) == 0xFFFFFFF1` and nonzero A3:1. The level is
`(address >> 1) & 7`. Assert only AVEC# and leave the data bus undriven.
The CPU generates vector 24 + level (25–31). No southbridge ACK or vector
byte is required. Firmware must identify and clear the requesting source.
The same physical addresses with normal FC codes are unused ROM space.
Level zero, malformed IACK, breakpoint and absent coprocessor accesses
receive BERR#. A fault on a real IACK would produce spurious vector 24.

I/O offsets 00–BF select the implemented blocks. C0–FF and everything else
in the E window fault locally. The [register contract](southbridge.md#register-contract) defines individual register behavior.
Synchronize the external ACK and accept only a fresh response for the
current request. On timeout, remove the request, isolate the data bus
and require ACK to return inactive before rearming. A timed-out I/O write
may already have reached the device. Do not blindly retry it.

**Timeout.** The [local timeout circuit](local.md#timeout-and-response-exclusion)
starts its six elapsed bits at edge 0, the synchronized acceptance of AS#. A legal response can win
through edge 63. At edge 64 force BERR# if the cycle still waits, even
if ACK arrives on that edge. Stop counting on termination. Illegal decodes
can fail immediately without waiting for the counter. Abort and clear
pending state on external reset. Refresh must keep running through a
stalled request. The counter limits the decision time, excluding output
propagation and CPU sampling. It does not set memory access times.

## Calculations

| Quantity | 16 MHz | 25 MHz |
| --- | ---: | ---: |
| 64 clocks from acceptance to timeout decision | 4 µs | 2.56 µs |
| [DRAM grant to DSACK launch](dram.md#grant-and-recovery) at edge 7, excluding prior waits and propagation | 437.5 ns | 280 ns |

The timeout is a design choice allowing more than the normal memory
sequence while bounding an absent device. The [RAM arbiter](refresh.md#cpu-arbitration)
allows 51 clocks including qualification and termination. See the
[PIO service budget](southbridge.md#time-budgets) for the I/O deadline. Slow
operations such as SD reads need asynchronous commands and status.
The timeout alone cannot guarantee the 32 ms refresh deadline.

## Firmware and functional tests

Run `make map` from the repository root. Edit the map and [register sources](southbridge.md#register-contract) and regenerate.
The outputs stay under ignored `build/include/`. Use the same names
in C and GNU assembler. For example, after DRAM initialization in high ROM,
either write below removes the overlay and leaves the LED off. Use the
inline assembly sequence before setting up a stack. Only call the C
function with a valid stack outside the overlay, since its return
address must survive the mapping change.

```c
#include "leo68k_map.h"
void remove_overlay(void) {
    *(volatile unsigned char *)LEO_LOCAL_BASE = LEO_LATCH_ROM_OFF_MASK;
}
```

```asm
.include "leo68k_map.inc"
move.b #LEO_LATCH_ROM_OFF_MASK,LEO_LOCAL_BASE
```

Region constants include BASE, END and SIZE in bytes. WIDTH is in bits.
Add each I/O OFFSET to LEO_IO_BASE. Use `make check` to run the bus tests
alongside the KiCad checks. CI sets `CROSS_COMPILE=m68k-linux-gnu-` to
compare the C and assembly output on the target. Without cross tools
the tests can compare host GCC and GNU assembler values locally.

## Simulation

`scripts/bus.py` is a functional reference for single beats. Call
`Bus.cycle` with a physical address, function code, remaining byte count,
optional write value and ready edge. The write value is the port payload,
so a latch write passes the byte on D31–D24. Ready defaults to immediate
for unit tests. Use `ready=None` for no response. A returned offset is
relative to the device, including when reading the reset alias.
The model does not execute instructions or store memory. See
[timing](timing.md) for the separate timed gate simulation.

## Bench checks — open

Use a logic analyzer and scope at the CPU pins and target enables.
Start at 16 MHz. Repeat at the upper target only after timing review.
Keep the RP2354B in reset except when injecting I/O responses. Use the
[part pin tables](parts.md) and record actual captures and board revision.

| Probe points and procedure | Pass limits |
| --- | --- |
| Capture RESET#, AS#, FC, address, D31–D24, flash CE#, RAS# and DSACK during cold boot. Write 01 from high ROM, read low and high memory, toggle LED and reset externally. | Vector bytes 0–7 from flash with DSACK 10. First instruction in high ROM. Low RAM then responds with 00, high ROM with 10. No simultaneous DRAM and flash drive. LED toggles independently. Reset restores overlay and LED off. |
| With a working RAM stack and exception handlers, probe CIIN#, CLK, AS#, DSACK and the data bus on uncached device reads and cacheable RAM reads. | Port levels match the table. CIIN# meets 2 ns setup and 8 ns hold. Cacheable RAM reads supply all 32 aligned bits. |
| Inject each interrupt level through the isolated IPL inputs. Capture FC, A3:1, AVEC#, DSACK, BERR# and vector fetch with caches off. | Levels 1–7 select vectors 25–31. Only AVEC# terminates IACK. No memory select or I/O ACK required. |
| Probe AS#, CLK, request, ACK, BERR#, DSACK and RAS#. Try an unmapped read, withhold I/O ACK, then inject synchronized ready at edges 63 and 64. | Unmapped read faults. Edge 63 succeeds. Missing or edge 64 ready faults at the 64th elapsed clock. No simultaneous BERR# and DSACK. Next valid read succeeds. Each bank still completes ≥2048 refreshes in every 32 ms. |

## References

- Motorola MC68030 User’s Manual, [p. 4-5, Table 4-1][fc] for function
  codes and reset space, [pp. 5-7–5-9][sig] for cache and exception pins.
- [Bus operation][bus], pp. 7-6–7-9 for sizing, 7-26–7-30 and 7-36 for
  caching, 7-69–7-74 for CPU space and autovectors, 7-75–7-79 for
  exception control and 7-103–7-105 for reset.
- [MC68030EC/D Rev. 1][rw], pp. 7–9, specs 27, 47A/B, 60 and 61,
  note 13. See [core parts](parts.md) for flash and DRAM limits.

[map]: https://github.com/thomasdstewart/leo68k/blob/main/spec/map.json
[fc]: ../datasheets/mc68030um-06-section-04-processing-states.pdf
[sig]: ../datasheets/mc68030um-07-section-05-signal-description.pdf
[bus]: ../datasheets/mc68030um-09-section-07-bus-operation.pdf
[rw]: ../datasheets/mc68030ec-05-ac-electrical-specifications-read-write.pdf
