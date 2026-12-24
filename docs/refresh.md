# DRAM refresh and arbitration

**Step 5 · Design complete.** The [normal controller](dram.md) and
refresh logic share the continuous local CPU clock. The RP2354B can
remain in reset. No interrupt, software service or external bus grant
is needed.

## Key findings

- Reserve one CAS-before-RAS (CBR) cycle every **128 clocks**. Refresh
  both banks together, even during HALT or a stalled peripheral access.
  At the slowest allowed clock, the same row returns within **20.972 ms**
  against the 32 ms limit.
- Finish eight CBR cycles before permitting CPU startup. From the first
  valid clock after power good, the model raises CPU_OK on edge **3977**.
- A qualified RAM beat waits **2–33 clocks** for a grant. Including the
  proposed local decode and termination budgets leaves **13 clocks**
  before timeout. Fixed slots limit throughput to one beat per 32 clocks.
- Add 16 standard logic packages. The two final AND packages leave
  [1.5 ns before ACK launch at 25 MHz](dram.md#data-and-release-checks).
  This and the 2 ns pending-register margin need loaded timing checks.

## Power-up and clock

Use the [RC25 clock limits](parts.md#calculations) at both speeds.
PGOOD is a **local** active-high supervisor output. Keep it low until
5 V and CLK are valid. Assert it low again on cold reset or brownout.
Require at least one full valid clock period of clear before release.
Keep memory selects inactive during the rail ramp. Step 6 must provide
that interface and hold CPU RESET# and HALT# for the required startup
sequence, including ≥520 valid clocks and ≥100 µs, until CPU_OK.
The RESET# net in the DRAM pin list clears the normal sequencer only.
Do not feed the bidirectional CPU reset pin, a peripheral RESET
instruction, HALT or I/O wait back into PGOOD.

The [refresh pin list][pins] extends the [normal pin list][normal].
Use the same 5 V rails, bypassing, pin numbers and active-low notation.
F30 pins 9, 10 and 13 are package NCs. All unused outputs stay open.

1. PGOOD clears U136 asynchronously. CLK shifts ones through RS1,
   RS2 and the separate RUN and RUN_S outputs. RUN releases U129–130
   and U134–135. RUN_S releases U131–133. Count from the next rise.
   Only RS1 should change on the first rising edge. Allow an extra
   clock for uncertain sampling at release. Verify recovery, skew
   and synchronizer reliability in the physical design.
2. U129–130 are synchronous binary counters. Both see CLK on pin 2.
   Keep LOAD# and ENT high. U129 ENP is high and its carry at pin 15
   enables U130 pin 7. Never clock a register with carry. Let p be
   P6…P0, the count modulo 128. P7 rises at count 128 and every 256
   clocks thereafter.
3. U131–132 shift ones on rising P7. The twelfth one reaches WARM
   (U132.6) at 128 + 11 × 256 = **2944 clocks** after RUN. Even at
   40 ns this waits 117.76 µs, exceeding Micron's 100 µs. WARM stays
   high. Its transition at p = 0 leaves 124 clocks before use.
4. U133 shifts a one on each rising DONE after the strobes release.
   INIT8 at pin 13 then passes through SYNC8 and separate registered
   outputs CPU_OK, ENABLED and RESET# on U135. Never tie these outputs
   together. CPU_OK is permission for the local boot sequence. It
   does not itself drive a CPU pin.

| Event | Clocks after RUN | 16 MHz (µs) | 25 MHz (µs) |
| --- | ---: | ---: | ---: |
| WARM | 2944 | 184 | 117.76 |
| First CBR RAS# falls | 3071 | 191.9375 | 122.84 |
| Eighth DONE rises | 3972 | 248.25 | 158.88 |
| CPU_OK rises | 3974 | 248.375 | 158.96 |

These are clock-edge times. A reset can truncate a write or refresh.
Discard pending work and invalidate RAM on loss of power or clock,
or any missed deadline. Require a full cold restart in those cases.
There is no retention guarantee or automatic clock-fault detector here.

## CAS-before-RAS sequence

U137 and U139 decode the four counts 124–127. U134 samples the level
on CLK rising. Only registered signals feed the strobe inverters and
the initialization counter. A prime means the value after the next rise.

```text
REF# = !(WARM & P6 & P5 & P4 & P3 & P2)   U137.8
REF = !REF#                               U139.10
C0' = REF, Ci' = C(i-1) for i = 1..6      U134.2,5,6,9,12,15,16
DONE' = C6                                U134.19
REF_C# = !C0, REF_R# = !C2                U140.2,4
CASi# = NCASi# & REF_C#                   U128.3,6,8,11
RASi# = NRASi# & REF_R#                   U127.3,6,8,11

Settled levels after CLK rises, all four strobes per group
p        124 125 126 127   0   1   2   3   4   5   6   7   8
CAS#       F   0   0   0   0   F   F   F   F   F   F   F   F
RAS#       F   F   F   0   0   0   0   F   F   F   F   F   F
WE#        1   1   1   1   1   1   1   1   1   1   1   1   1
DONE       0   0   0   0   0   0   0   0   1   1   1   1   0
```

The drawing assumes no following CPU cycle. All four CAS# pins fall
before **both** RAS# pairs. Each chip advances its own 2048-row
counter. Addresses are immaterial. Require the previous CAS# high
for tCP and the previous DQ outputs released before starting CBR
(Micron note 13). Keep the 245s disabled, WE# high and RAM ACK#
inactive. A separate 8-bit response can still use the CPU bus.
Simultaneous CBR assumes the [reference module wiring][block] and
sufficient supply capacity. Check equivalents individually.

## CPU arbitration

The Step 6 interface supplies one synchronous, one-clock REQ per
legal, initialized DRAM beat, including each split transfer. Allow
up to eight clocks from [bus acceptance](bus.md#interrupts-and-faults)
through sampling REQ. Qualify address, function code, overlay, SIZ,
R/W, CIOUT#, AS# and the potentially later write DS# on CLK. Wait for
stable controls and hold them through termination. Meet 2T stability
before E0. Rearm on a new beat, accounting for the short AS# high
time. Never convert a held AS# into repeated requests. No REQ for
I/O, a fault, an alias hit or a competing termination.

```text
NP0, NP1, NP3, NP4 = !P0, !P1, !P3, !P4     U139.2,4,6,8
SLOT# = !(ENABLED & NP4 & NP3 & P2 & NP1 & NP0) U138.8
WINDOW#' = SLOT#                            U135.2
WINDOW = !WINDOW#                           U139.12
ADMIT = REQ & ENABLED                       U141.8
KEEP = PEND & WINDOW#                       U141.3
PEND' = ADMIT | KEEP                        U142.3 -> U135.5
GO' = PEND & WINDOW                         U141.6 -> U135.6
```

SLOT# falls at p mod 32 = 4. WINDOW opens at 5. At 6, PEND transfers
to registered GO. The [sequencer](dram.md#grant-and-recovery) consumes
GO at 7. Thus E0 can occur only at p = 7, 39, 71 or 103. Every grant
finishes BUSY by E21. The last possible beat before CBR releases CAS#
at 114, RAS# at 116, WE# at 120 and BUSY at 124. The next normal
RAS# cannot fall until p = 8. This separation holds even when every
slot is occupied.

A request sampled at 5 reaches E0 two clocks later. One sampled at
6 misses the transfer and reaches E0 in 33 clocks. PEND holds until
transfer, including during old precharge and CBR. New admission wins
over clearing. A single 68030 has one outstanding beat. A second
unacknowledged beat would exceed this one-entry queue and is forbidden
by the interface. Complete any active beat on HALT. With no further
CPU requests the divider continues unchanged.

Allow 8 + 33 + 10 = **51 clocks** through the later termination,
below the 64-clock timeout. Step 6 must enforce the eight-clock input
budget and exclude BERR# once a grant is committed.

## Calculations

### Deadline proof

The divider is exact in CLK cycles. Its only time uncertainty is the
input clock and pin delay. Include frequency tolerance, drift and
jitter in **every** 40–80 ns period, with high and low each 19–61 ns.
At 16 MHz −50 ppm the period is about 62.5031 ns before jitter.
A nominal 25 MHz +50 ppm fails the 40 ns limit. The Step 1 example
of 24.9 MHz ±50 ppm allows about 0.159 ns of period shortening.

After warm-up the low seven bits visit each phase exactly once per
128 clocks. No bus input can stop the counter, mask REF or pause U134.
Each contiguous four-clock REF level therefore produces exactly one
CAS# fall, one RAS# fall and one DONE rise per frame on both banks.
There is no pending refresh flag to overwrite or clear. From sampling
the first high REF to the last RAS# falling pin allow 2T + 33.5 ns.
The CPU adds zero wait to this path.

For any row, sum 2048 × 128 actual periods between successive CBR
visits. Intermediate pin delays cancel. Add at most **33.5 ns once**
for the difference between the two endpoints. Even at 80 ns this is
20,971,553.5 ns, leaving 11,028,446.5 ns. Thus every rolling 32 ms
after initialization covers every row of each bank, regardless of the
starting row. This proof gives no credit for startup or CPU accesses.

| Calculated upper bound | 16 MHz | 25 MHz | 12.5 MHz limit |
| --- | ---: | ---: | ---: |
| REF sample to RAS# (ns) | 158.5 | 113.5 | 193.5 |
| Between refreshes (ns) | 8033.5 | 5153.5 | 10273.5 |
| Same row (ns) | 16384033.5 | 10485793.5 | 20971553.5 |
| REQ to E0 (ns) | 2062.5 | 1320 | 2640 |
| Acceptance through termination (ns) | 3187.5 | 2040 | 4080 |

Divide-by-256 would take 41.94304 ms at the slow limit. Reject it.
Also reject gating the request with bus idle or waiting for the end
of an external cycle. Even a single lost slot breaks the guarantee
of one refresh per frame.

### Pin timing and load budgets

Use [Step 4's allocation method](dram.md#calculations). All values
below are ns at 4.75–5.25 V and 0–70 °C. For CBR budget U134, U140,
U127/128 and routing at 11 + 8.5 + 9 + 5 = **33.5**. For normal
RAS#, CAS# and WE# use 43, 51 and 71.1. At each boundary subtract
the entire leading path from the minimum ideal separation. For a
maximum width add the trailing delay instead.

| Check | Available interval | Limit | Margin at 16 MHz | Margin at 25 MHz |
| --- | --- | ---: | ---: | ---: |
| CAS# setup to RAS# | 2T − 33.5 | ≥5 | 86.5 | 41.5 |
| CAS# hold from RAS# | 2T − 33.5 | ≥10 | 81.5 | 36.5 |
| RAS# low | 4T − 33.5 | ≥60 | 156.5 | 66.5 |
| CAS# low | 4T − 33.5 | ≥15 | 201.5 | 111.5 |
| WE# high setup | 7T − 71.1 | ≥10 | 356.4 | 198.9 |
| WE# high hold | 9T − 33.5 | ≥10 | 519.0 | 316.5 |
| Normal to CBR tRP | 11T − 43 | ≥40 | 604.5 | 357 |
| Normal to CBR tRC | 23T − 43 | ≥110 | 1284.5 | 767 |
| Normal to CBR tCP | 11T − 51 | ≥10 | 626.5 | 379 |
| CBR to normal tRP | 5T − 33.5 | ≥40 | 239 | 126.5 |
| CBR to normal tRC | 9T − 33.5 | ≥110 | 419 | 216.5 |
| CBR to normal tCP | 11T − 33.5 | ≥10 | 644 | 396.5 |

The longest CBR pulse is 4 × 80 + 33.5 = 353.5 ns against 10 µs.
At 25 MHz tRPC is at least 9T − 43 = 317 ns (minimum 0), tCRP
at least 7T − 33.5 = 246.5 ns (minimum 5). After allowing tOFF of
15 ns, DQ floats at least 11T − 51 − 15 = 374 ns before CBR.

| Synchronous path | Budget including setup and 4 ns routing/skew | Spare at 25 MHz |
| --- | --- | ---: |
| Carry to ENP | 15 + 11.5 + 4 | 9.5 |
| Longest phase decode to register | 11 + 8.5 + 5.5 + 5 + 4 | 6 |
| PEND via AND and OR | 11 + 9 + 9 + 5 + 4 | 2 |
| WINDOW# to GO | 11 + 8.5 + 9 + 5 + 4 | 2.5 |
| GO to Step 4 input including its 22 ns requirement | 11 + 4 + 22 | 3 |
| DONE via U133 to SYNC8 | 11 + 14 + 5 + 4 | 6 |

REQ must be stable 9 + 9 + 5 + 4 = 27 ns before its sampling edge.
For synchronous RUN release allow 11 + 4 + 6 = 21 ns to the next
count. For P7 allow 11 + 4 ns to the U131/132 clocks. WARM cannot
enable a sampled REF at wrap because P2…P6 all clear there. Decode
glitches must settle before the next CLK. Check the 1 ns minimum
register delay against actual hold and clock skew, including the
shared P7 clock. Target differential clock skew below 1 ns. These
calculations do not establish metastability failure rates.

Assume qualified clock distribution and ≤50 pF per new output,
including probes. Each U140 refresh net drives four AHCT inputs,
leaving 10 pF for routing at 10 pF per input. Each final SIMM gate
drives one 32 pF line. Budget 0.6 mA low per F30 input and per F161A
CLK or clear. The two counters and two F30s add up to 2 × 55 + 2 × 4
= **118 mA** under the listed static tests. Include switching, AHCT
TTL-input current and the clock tree separately. Micron's 1048 mA
ICC8 at 110 ns cycles is an average under its test conditions.
Measure supply transients during simultaneous CBR.

## Simulation

Run `make refresh` for the integrated startup trace and calculated
bounds. Run `python3 -m unittest discover -s tests -p test_refresh.py -v`
for the following checks, also included in `make check`.

- The combined 42-package model produced eight startup cycles with
  WE# high and no early CPU enable. Reset injected at all 128 phases
  cleared pending work and initialization.
- All 128 request phases produced one grant each with waits spanning
  2–33 clocks. Both banks sustained reads and writes in every slot,
  with the next request queued during recovery.
- With no CPU transactions (HALT), the complete settled state repeated
  after 256 clocks. Stalled I/O reads and writes crossed CBR, timed out
  in the bus model and allowed subsequent RAM traffic. An intentionally
  faulty AS# input on U137 lost the middle refresh, giving a 256-clock
  gap. The selected wiring maintained 128 clocks.
- Tests check the four CAS# and RAS# pins, WE#, data isolation and RAM
  response. The logic model is independent of frequency. The separate
  bounds cover both speeds and the slow corner.

This is settled logic with a qualified CPU interface. The model omits
analog effects, gate delays, power ramps, CPU execution and DRAM cells.
The 32 ms result follows from periodicity and Micron's internal address
counter. Step 6 supplies local bus gates. See [Step 7](timing.md) for skew,
loads, pulse checks and reset timing.

## Bench checks — open

No measurements exist. Keep the RP2354B in reset. Start at 16 MHz,
then repeat at the upper target after timing review. Record board and
module revisions, rail, temperature, actual clock, probe load and skew.
Use a scope at the receivers and a logic analyzer for long captures.

| Probe points and procedure | Pass limits |
| --- | --- |
| Capture SIMM VDD 10/30/59 against VSS 1/39/72, CLK E1, PGOOD, RUN, WARM, DONE, CPU_OK, CPU RESET# F12 and HALT# H2 across cold starts and brownouts. | Valid rail 4.75–5.25 V. CLK period 40–80 ns, high and low 19–61 ns, transitions ≤4 ns. No strobes for ≥100 µs, then eight CBR cycles per bank with WE# high before CPU release. Reset ≥520 valid clocks. Repeat initialization after power loss. |
| Scope CAS# 40–43, RAS# 33/34/44/45, WE# 47, DQ and U121–124 pin 19. Alternate last-slot writes and first-slot reads across wrap. | Match the CBR drawing. CAS# setup/hold ≥5/10 ns and WE# high setup/hold ≥10/10 ns. Meet every interval above and both pulse maxima. No extra strobe, contention or DQ drive in refresh. Inputs ≤0.8 V low and ≥2.4 V high. |
| Capture all strobe groups for ≥100 ms each during continuous traffic to each bank, HALT and repeated I/O with ACK withheld. Count each RAS# fall preceded by low CAS# separately per pair. | Exactly one CBR per 128 clocks on each bank. No gap >10.274 µs, ≥2048 per bank in every rolling 32 ms. No rail excursion beyond 4.75–5.25 V. |
| Sweep REQ phase while probing CLK, PEND, GO, Q0, AS#, DS#, ACK#, DSACK and BERR#. Include a new beat during precharge and a stalled I/O cycle. | Exactly one E0 per qualified beat in 2–33 clocks. RAM terminates within 51 from acceptance. Stalled I/O faults at 64. No RAM ACK during CBR and no simultaneous DSACK and BERR#. |

## Sources

- Micron [MT16D832G-6][ram], unpaginated reproduction, Refresh,
  Fast Page Mode AC table, ICC8 and notes 4, 6–10, 13, 24–25.
  See the [32 MB diagram][block] and [CBR waveform][cbr].
- Motorola MC68030EC/D Rev. 1 [p. 5][clk] and [pp. 6–9][ec],
  [UM][um] pp. 7-36, 7-42 and 7-103. See [Step 1](parts.md)
  for clock tolerance and reset assumptions.
- TI [SN74F161A SDFS056B][161] pp. 1, 6–7. CLK to Q 2.7–11 ns,
  carry 4.2–15 ns, ENP setup up to 11.5 ns, hold 0, clear recovery
  6 ns, counting high/low ≥4/7 ns, guaranteed fmax ≥90 MHz.
- TI [SN74F30 SDFS043A][30] pp. 2–1 to 2–3. NAND ≤5.5 ns.
  Both bipolar types use 50 pF and 500 Ω switching tests.
- TI [SN74AHCT164 SCAS980][164] pp. 3–6. CLK to Q 1–14 ns,
  data setup/hold 4.5/0 ns, clear recovery 2.5 ns, pulses ≥5 ns.
  [SN74AHCT08 SCLS237P][08] pp. 3, 5–6, AND 1–9 ns.
  For U134–136, U139–140 and U142 see the [Step 4 TI tables](dram.md#ti-pin-and-timing-references)
  for SCLS375G pp. 3, 5–6, SCLS232R pp. 3, 5 and SCLS248O pp. 3, 5.

[pins]: https://github.com/thomasdstewart/leo68k/blob/main/spec/refresh.csv
[normal]: https://github.com/thomasdstewart/leo68k/blob/main/spec/dram.csv
[ram]: https://www.pjrc.com/mp3/simm/datasheet.html
[block]: https://www.pjrc.com/mp3/simm/blk_diag_32.gif
[cbr]: https://www.pjrc.com/mp3/simm/refresh_cas_before_ras.gif
[161]: https://www.ti.com/lit/ds/symlink/sn74f161a.pdf
[30]: https://www.ti.com/lit/ds/symlink/sn74f30.pdf
[164]: https://www.ti.com/lit/ds/symlink/sn74ahct164.pdf
[08]: https://www.ti.com/lit/ds/symlink/sn74ahct08.pdf
[um]: https://github.com/MelkhiorVintageComputing/MC68030_Doc_More_Readable/blob/21a185570d8b4e251a2aafbfd1c3cf4419bd0701/MC68030UM_split/09-section-07-bus-operation.pdf
[ec]: https://github.com/MelkhiorVintageComputing/MC68030_Doc_More_Readable/blob/21a185570d8b4e251a2aafbfd1c3cf4419bd0701/MC68030EC_split/05-ac-electrical-specifications-read-write.pdf
[clk]: https://github.com/MelkhiorVintageComputing/MC68030_Doc_More_Readable/blob/21a185570d8b4e251a2aafbfd1c3cf4419bd0701/MC68030EC_split/04-dc-electrical-specifications-clock-input.pdf
