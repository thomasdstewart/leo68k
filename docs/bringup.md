# Core bring-up

**Simulation complete.** The [test ROM](rom.md) boots on the
MC68030 model with the RP2354B held in reset. [Board qualification](layout.md)
and all physical validation remain open.

## Key findings

- The 74-series pin model reads the initial stack pointer `02000000`
  and PC `F0000008` from the low flash alias. The first high fetch
  returns `4E714E71`. The ROM writes `01` to `D0000000`, removing
  the overlay before its first DRAM write.
- Both complementary passes cover all 32 MiB. Execution reaches
  `00001000` in DRAM, writes `68C030A5` to `00002000`, sets the latch
  to `03` and reaches the steady LED loop at `00001026`.
- Eight inhibited byte lanes and two address faults give ten distinct
  diagnostic codes. No southbridge firmware, console or I/O reply is needed.
- Refresh continues during a separate unanswered I/O read. The 64-clock
  fault decision can leave **zero spare setup time** at the first sample.
  Allow a later recognition edge as in the [timing analysis](timing.md).

## Reproduce the run

Use the [hardware toolchain](../hardware/README.md#local-checks) and run
`make bringup`. The same experiment runs under `make check` and the
Hardware workflow retains the results in the review artifact. Inspect
`build/review/bringup/` after a successful run.

| File | Evidence |
| --- | --- |
| `assertions.json` | Completion flag, image SHA-256, Unicorn version, PC, latch writes, pulse counts, timed margins and refresh times |
| `none.csv` | Fault-free reset reads, lane accesses, bank endpoints, readback checkpoints and execution milestones. Addresses and values are hex. |
| `bank0-cas3.csv` through `bank1-cas0.csv`, `alias.csv`, `upper-page.csv` | Requested and physical byte addresses, inhibited writes, LED transitions and return to the start of the blink loop |
| `16MHz.csv`, `25MHz.csv` | Selected accesses and capture windows in ns. Data comes from the functional trace. The timeout is added separately. |
| `16MHz.vcd`, `25MHz.vcd` | Timed control pins from startup through the stall, 1 ps units. Active-low names end in `_n`. |

## Calculations

Two banks × 2,048 rows × 2,048 columns × 4 bytes give 33,554,432 bytes.
Each pass writes and compares 8,388,608 longwords. Each address is XORed
with `55AA55AA`, then with its complement `AA55AA55`. A host-side scan
also checks every physical longword after each fill.

The module needs 2,048 refreshes per bank in 32 ms, giving 15.625 µs
per slot on average. At the nominal clocks, 128 periods take 8.000 µs
and 5.120 µs respectively. The [rolling deadline proof](refresh.md#deadline-proof)
covers intervals longer than this short replay.

## Simulation

The reset adapter clocks the [local logic](local.md) through initialization
and the twelve flash byte reads using the built image. It checks the
[functional decoder](bus.md) and passes the pin-derived vectors to Unicorn
in supervisor mode with interrupts masked. Unicorn executes the high ROM.
Each local write runs through both the decoder and the pin model. Their
latch states must agree. The [interface](southbridge.md) samples READY,
ACK and IRQ low. I/O is unmapped in the CPU run so an unexpected access fails.

The first latch write replaces the read-only flash alias with RAM.
The first and last 4 KiB of each bank use [SIMM transfers](simm.md) with
explicit RAS, row, column and CAS selection. For speed the interior shares
the physical byte array directly with Unicorn. The adapter checks all row
and column indices separately before enabling that mapping. The CPU run
omits pre-release access to RAM outside the alias, individual interior
strobes, cache and MMU behaviour, DRAM decay and gate delays.

| Injected fault | Observed LED1 result |
| --- | --- |
| Inhibit writes to CAS3#, CAS2#, CAS1# or CAS0# in the bank 0 test page | 1, 2, 3 or 4 pulses |
| Repeat in bank 1 | 5, 6, 7 or 8 pulses |
| Give both banks the same physical storage | 9 pulses, first mismatch at `00000000` |
| Force A12 low in the last row of bank 1 | 10 pulses, first mismatch at `01FFE000` |

Each fault run checks an entire group of alternating latch writes and
the branch back to repeat it. The separate [ROM tests](rom.md#simulation)
also cover codes 11–14.

The timed model separately replays 35 transactions at each rate using
the [slow-delay case](timing.md#test-conditions) with 19 ns high time. It includes a DRAM
write delayed by refresh, byte writes and reads in both banks, the last
longword, program fetch, LED write and a synthetic stalled I/O read.
The model checks control signals and timing budgets. It does not execute
instructions or simulate a complete data bus. Replay timestamps are
relative to model startup and do not predict boot duration.

| Replay result | 16 MHz | 25 MHz |
| --- | ---: | ---: |
| Margin checks passed | 54 | 54 |
| Flash valid before acknowledgement, spare ns | 165.3 | 75.3 |
| RAM write setup, spare ns | 182 | 114.5 |
| RAM read setup, spare ns | 193 | 103 |
| Refresh during stalled read, ns from startup | 312183 | 199840.5 |
| Minimum termination setup margin, ns | 0 | 0 |

Keep the tighter [six-corner margins](timing.md#results) for design
decisions. In particular, CIIN# setup has just 0.5 ns spare at 25 MHz.
Post-route extraction and signal quality remain open. The
[indicators](board-review.md#verification) have their own checks. The independent pass still requires the DRAM fetch, scratch
readback and steady LED1 with no peripheral access.

## Bench checks — open

No measurements exist. Start at **16 MHz** on a qualified board with
expendable RAM. Fit JP2, leave JP1, JP3 and JP4 open, disconnect external drivers and
verify all 524,288 programmed U3 bytes. Power the board from J9 once the
[supply checks](usb-power.md#bench-checks--open) pass. Use deskewed active probes and a logic analyser. Record board, parts,
ROM checksum, actual clock, rail extrema, temperature, probe loads and
capture references. Stop on any failed limit.

| Procedure and probe points | Pass limits |
| --- | --- |
| Hold MR# at TP7 low. Follow the [power sequence](schematic.md#power-and-clock). Watch TP2/3/4 against TP1, U4.61, TP104 and TP106. | VCC 5.00–5.25 V at startup and 4.75–5.25 V running, 3V3 3.25–3.465 V, AUX 3.135–3.465 V, AVREG 3.135–3.63 V, DVDD 1.05–1.16 V, RUN ≤0.8 V. No back-power. |
| Scope TP21–24 and the [clock receivers](timing.md#bench-checks--open). Trigger on TP8, watch RESET# TP10 and HALT# TP11. | Stable clock by VCC 4.75 V, period 40–80 ns, both phases 19–61 ns, edges ≤4 ns and positive [signed clock margins](clock-pairs.md#short-paths). Reset ≥100 µs after valid power and ≥520 clocks. HALT# releases first. |
| Capture TP40–48 and TP65/66 before reset release and through ≥100 ms of traffic. | Wait ≥100 µs before strobes, then eight CAS-before-RAS cycles per bank with WE# high. One refresh per 128 clocks, ≥2,048 per bank in every 32 ms. Meet [refresh setup and hold](refresh.md#bench-checks--open). |
| Trigger on AS# TP30. Capture TP31–35, TP93, U3 address pins and D31–24. Watch TP95, D24–25 and TP92. | Vector bytes `02 00 00 00 F0 00 00 08`, then high fetch `4E 71 4E 71`. DSACK1:0 = 10 for flash and latch. Latch `01` clears overlay before the first RAM write. No BERR#. |
| Scope TP40 WE#, TP41–44 RAS#, TP45–48 CAS#, MA and DQ at J2. Compare both bank bases, byte offsets 0–3 and last longwords against the trace. | RAS0/2 then RAS1/3 for the respective banks. Byte writes select CAS3 through CAS0. RAS low 60–10,000 ns, CAS low 15–10,000 ns, RAS-to-CAS ≥20 ns. WE low ≥10 ns on writes, WE and data setup/hold ≥0/10 ns. DSACK1:0 = 00, skew ≤7 ns. Meet [all turnaround limits](dram.md#bench-checks--open). |
| Capture program cycles using FC2–0, AS#, address and data. Watch TP91 LED_K and TP95. Repeat after external reset and with U4 absent. | Zero RAM errors, execution at `00001000`, matching scratch read, latch `03` and steady LED1. No I/O cycles. External reset restores the alias and turns LED1 off. |
| On an isolated fixture repeat each injected fault and separately issue a stalled read at `E0000000`. Probe TP99/100, TP35, TP33/34, TP65/66 and LED1. | Two successive groups match the indicated pulse count. During the stall refresh continues, the timeout decision occurs at clock 64 and BERR# never overlaps DSACK. |

Only attempt the **25 MHz target** after routing, extraction, clock
qualification and all 16 MHz checks pass. Include tolerance and jitter
in the 40 ns minimum period. Repeat the full procedure at the upper rate.

## Sources

- [Motorola MC68030 User’s Manual](rom.md#sources-and-assumptions)
  pp. 8-2, 8-5 and 6-20–21 for reset and caches. [Bus and electrical
  references](parts.md#evidence) include UM pp. 7-7 and 7-103–105 and
  MC68030EC/D Rev. 1 pp. 5–10 for clock, strobes and termination.
- [Microchip DS20005022C](parts.md#evidence) pp. 5–6, 11–14 and the
  Micron MT16D832M-6 32 MB diagram and unpaginated [refresh and AC
  tables](refresh.md#sources). See the schematic for the board-specific [probe
  assignments and supervisor references](schematic.md#sources).
