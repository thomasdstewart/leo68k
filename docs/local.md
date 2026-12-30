# Local bus and boot

**Design complete.** The design uses a preprogrammed
SST39SF040 with the RP2354B held in reset. [The local pin list][pins]
joins the [DRAM](dram.md) and [refresh](refresh.md) pin lists. Each
numbered column is a package pin. A trailing # indicates active low.

## Key findings

- Hold off CPU release until the supply supervisor, memory initialization
  and eight refresh cycles have completed. Release HALT# four clocks
  before RESET#. Only an external reset restores the low ROM alias.
- The two reset vectors and first instruction prefetch take **12 byte
  cycles**. Even the first 16-bit NOP arrives in a 32-bit prefetch.
- A separate 245 isolates the bidirectional flash data bus. At 25 MHz allow
  **50.7 ns** between latest flash data and ACK launch. The tightest
  budget is **0.5 ns** on CIIN# setup. See [timed checks](timing.md).
- A synchronized I/O response can win through edge 63. Edge 64 always
  faults a still-waiting cycle. Refresh continues in either case.
- Full decoding and control add 49 standard logic packages, bringing
  the combined design to **91**, excluding the supervisor, oscillator,
  clock distribution and peripheral interface. The [routed board](layout.md) uses all 91.
  Check extracted loads and supply capacity before fabrication.

## Power and external reset

Use an independent, continuous [RC25 clock](parts.md#calculations).
Clock startup must precede the CPU rail reaching 4.75 V. Specify a
clock source on an earlier supply with a 5 V compatible output and
power sequencing that prevents back-powering. Hold MR# low with an
open-drain interlock until the clock is valid. Provide a momentary
reset switch to ground on the same net. The clock source, distribution
and rail sequencing still need qualification.

| Part and connection | Function |
| --- | --- |
| U187 TPS389001DSER, DSE pins 4/2 | Local 5 V and ground with 100 nF at the pins. Same rail at CPU, flash, SIMM and logic. |
| U187.1 SENSE | 32.4 kΩ from 5 V, 10 kΩ to ground, each ±0.1% total including drift. |
| U187.3 MR#, .5 CT | 10 kΩ MR# pull-up, 10 nF ±10% low-leakage ceramic to ground on CT. Hold MR# low ≥100 µs for full discharge (device minimum pulse 1 µs). |
| U187.6 SUP_OK | 10 kΩ pull-up to 5 V. U143.1–4 Schmitt pair gives PGOOD to U136. |
| U144.2 HALT# | Direct to CPU H2. No peripheral or error logic can pull HALT# low. |
| U144.12 RESET_ALLOW → U145.1–2 | LS07 open collector to CPU F12 with 680 Ω ±1% to 5 V. Sense this line for peripheral reset through a high-impedance buffer. |
| U144.15 ENABLE | Separate release for local decode. U170.2 supplies DISABLE. |

Once powered, U187 holds SUP_OK low through startup and for about
10.7 ms after SENSE and MR# qualify. The [refresh startup sequence](refresh.md#power-up-and-clock)
then drives CPU_OK on model edge 3977. CPU_OK clears U144 and U180
when low. U144 shifts ones on rising CLK. HALT# rises on edge 3978
and RESET_ALLOW and ENABLE on 3982. These edge counts start after
supervisor release and omit analog delays and synchronizer uncertainty.
On power loss the clear path acts without a clock. Discard RAM and
repeat initialization. A CPU-generated 512-clock RESET drives F12
low independently. There is no feedback from F12 to SUP_OK, the
overlay latch or refresh.

Bias AS#, DS#, flash selects and the module strobes inactive during
reset with individual 10 kΩ pull-ups, subject to the load checks below.
Keep BR#, BGACK#, STERM#, CBACK#, CDIS#, MMUDIS# and unused IPL#
inputs high. Bias IO_ACK low on the local side of the isolator and
keep the I/O data drivers disabled without a qualified request.
Use the [RC pin table](parts.md) for all connections. Check supply
ramp behavior below logic operating voltage separately.

[Remote reset](management.md#remote-reset) adds an optional Q1 sink through JP3 at U187.3, in parallel with SW1. It starts the full external sequence. The CPU RESET instruction still leaves the overlay unchanged.

### Reset calculations

Use the TPS389001’s 1.15 V reference, ±1% threshold and 0.825%
maximum hysteresis. Allow ±100 nA sense bias based on the 5 V
input current test. Verify this allowance at the actual sense voltage.
With Rtop and Rbottom in ohms,
bound falling trip by the low extreme of
`Vref × (1 + Rtop/Rbottom) − 100 nA × Rtop`. For the high rising
extreme multiply the high reference by 1.00825 and add the bias term.
The calculated falling trip is at least **4.8166 V**
and rising release at most **4.9763 V**. Target 5.00–5.25 V at startup.
These bounds assume ±0.1% total. The [candidate R1/R2 drift](fabrication.md#electrical-calculations)
widens the range to 4.8084–4.9848 V in the example. Resolve the grade
and include distribution losses and ripple. A falling rail must stay valid
through supervisor and logic propagation. The data sheet's 5% overdrive
test does not cover arbitrary ramps or fast dips.

For a discharged CT with ≤10 nA added current, allow at least
9 nF × 1.17 V / (1.35 + 0.01) µA = 7.74 ms of charge time. The
digital delay alone adds 3974 clocks after RUN, at least 158.96 µs.
This covers 520 CPU clocks and 100 µs flash startup even if the
capacitor has residual charge. The F12 pull-up draws at most
5.25/673.2 ≈ 7.80 mA, below 10.7 mA CPU and 16 mA LS07 sink tests.
Budget 0.30 mA total off leakage and 50 pF. With 686.8 Ω the final
high is at least 4.54 V. The ideal RC time from 0 to 2 V is at most
20 ns. Verify actual threshold crossings and the 1.5T transition limit
at the CPU. TTL thresholds, LS07 turn-off and rail behavior need scope
confirmation.

## Decode and one-shot selection

Use the [bus address map](bus.md#address-selection). All comparisons are
on the full physical bus, with FC and size checked on each beat.
U146–168, U183 and U205–206 implement these tests. The decode remains
combinational until captured. No address decode clocks a flip-flop.

```text
MEM       = FC1 XOR FC0                     FC 1, 2, 5 or 6
BYTE      = !S1 & S0
SUPBYTE   = FC2 & !FC1 & FC0 & BYTE
ZTOP      = A31..28 == 0
ZMID      = A27..25 == 0
Z22, Z19  = A24..22 == 0, A21..19 == 0
OVERLAY   = !ROM_OFF
OUTSIDE   = !(Z19 & Z22 & OVERLAY)
CIIN#     = ZTOP & ZMID & OUTSIDE & MEM
PROG_OK   = SUPBYTE & FLASH_ARM & ISP_EN
FLASHDEC  = MEM & (RW | PROG_OK) & ZMID & Z19 & Z22 &
            ((A31..28 == F) | (ZTOP & OVERLAY))
LOCALDEC  = SUPBYTE & !RW & (A31..0 == D0000000)
IODEC     = SUPBYTE & (A31..8 == E00000) & !(A7 & A6)
VECTOR    = (FC == 7) & BYTE & RW & A0 &
            (A31..4 == FFFFFFF) & (A3..1 != 0)
INVALID   = !(CIIN# | FLASHDEC | LOCALDEC | IODEC | VECTOR)
```

U151–155 compare byte groups against 00, D0 and E0. U156–160 test
the full IACK mask and level. AVEC# alone terminates levels 1–7.
U149.6 drives CPU L1 directly so CIIN# settles before the first
required rising edge. In a valid memory cycle high means DRAM.
Changing ROM_OFF during a D-window write cannot change its selection.

U169.1 ASLIVE and U147.8 XFER drive U188.15 and .14.
ASLIVE requires ENABLE and AS# low. XFER also requires DS# low.
The [clear and release checks](timing.md#clear-and-release-paths) require this dual F112.
With J and preset high and K low, pins 5 and 9 release AS_OK and
DS_OK on falling CLK. Low inputs clear the respective outputs
asynchronously. AS_OK clears U171–173 and DS_OK clears U177–179
when low. U178 and U179 are ABT273s for faster release.
U171 shifts AS1, ACCEPT and PERMIT. Define **edge 0** as the rising
edge setting ACCEPT. U177 independently shifts DS1 and DS2 so writes
wait for data. Allow the first stage of each chain a settling clock
before using its second stage. Verify clear recovery and metastability
with actual clocks. AS# high clears the counter and rearms acceptance
even when the pulse lies between rising edges.

U175.6 admits a transfer only with PERMIT, DS2 and count below 16.
U176.3 and U177.6 hold OPEN until either strobe rises. Its **one rising
edge** clocks U178. The six target bits remain fixed until DS_OK clears.
AS# and DS# must stay asserted until termination, except on external
reset. On a normal read OPEN rises at edge 2. A write with DS# sampled
first at edge 1 opens at edge 3. Missing DS# leaves the timeout running.
The admission cutoff allows even a late opening at 16 to finish a RAM
beat by 16 + 2 + 33 + 10 = 61. This cutoff is a fault safeguard.
For normal CPU timing require OPEN by edge 6 to meet the [refresh arbiter's budget](refresh.md#cpu-arbitration).

| Captured output | Action |
| --- | --- |
| RAMSEL | U177 samples RAM_D and REQ from RAMSEL and !RAM_D. REQ lasts one clock. U135 samples it two clocks after OPEN. GO sets LOCK. U104 owns the RAM response. |
| FSEL | Assert FLASH# on U181.8. Shift FSEL through U179 to ROM_ACK four clocks later. |
| LSEL | Shift through the other half of U179 to LOCAL_ACK four clocks later. |
| IOSEL | U171 samples IO_ARM. Wait for a fresh hardware handshake below. |
| AVSEL | U170.8 asserts AVEC# at CPU E2. Leave D31–D0 undriven. |
| BAD | U169.4 asserts BERR# at H1. No port selected. |

### Flash and local outputs

Connect PH PDIP A0–A18 in order. FLASH# selects CE# 22.
U206.6 drives OE# 24 only for reads. U207.8 drives WE# 31, biased
high by R64. U182.2–9 connect FD0–7 to D24–31 on pins 18–11.
RN14 biases FD with 47 kΩ pull-ups. U207 samples RW on ACCEPT
for DIR. DS# or FLASH# high disables U182 via U206.3. U176.8
still detects either strobe ending for the write interlock.
See [JP4, D26 and write timing](management.md#rom-update).

U180 clocks on rising LOCAL_ACK. Pin 2 stores D24 OR ROM_OFF via
U167.6 and pin 5 stores D25. Only external initialization clears the
sticky bit. Use a red LED from 5 V through 1 kΩ ±1% to U145.4 LED_K.
U170.6 inverts LED for the open-collector sink. Add 4.7 kΩ from
LED_K to 5 V to limit off-state glow. For assumed Vf 1.7–2.2 V and
VOL ≤0.4 V allow about 2.1–3.6 mA LED current plus ≤1.13 mA shunt.
Confirm brightness with the fitted LED. A reset before LOCAL_ACK
cancels the pending write. A completed write of 01 removes the alias,
02 then lights the LED and 00 extinguishes it with RAM still visible.

U145.5 receives PERIPH_OK and U145.9 receives HALT_LED#.
The [routed circuit](board-review.md#indicator-load-check) uses U197.8 for
RESET and a spare OR gate at U185.9/.10 → .8 for HALT. This leaves F12
unchanged and keeps the long HALT indicator run off H2. Do not connect
a new LS07 input directly to F12.

## Timeout and response exclusion

U172–173 count on CLK after ACCEPT. U172 ENT is ACCEPT. RUNCOUNT
enables U172 ENP and, with its carry, U173 ENP. TC5…0 are the six
elapsed bits and TC6 is the registered 64th carry. U168.6 stops
counting on LOCK, either fixed ACK, IO_DONE or TC6. LOCK holds on
GO, or after OPEN for an invalid cycle or autovector. A committed RAM
grant must run to completion. The timeout covers waiting for the
grant and does not detect a defective memory device after grant.

U144 samples active-high IO_ACK twice. U183 and U176 admit one request
after IO_ARM with ACK2 low and TC5 low. ISSUED holds until DS_OK clears.
U177.19 registers IO_REQ so clearing the timeout cannot generate a
second request. IO_READ indicates a requested read. The [southbridge interface](southbridge.md#gate-connections-and-cancellation)
captures direction at OPEN and waits for IO_DONE before driving the CPU.
The reply latch holds data through request removal. On cancellation
OFFER falls, suppressing IO_ACK while a late RAW_ACK drains privately.
Use the four-phase handshake and keep new requests blocked until
the previous reply drains. A stale ACK held high prevents reissue. The core
works with this entire interface held inactive.

```text
LAST#    = !(TC5 & TC4 & TC3 & TC2 & TC1 & TC0)       U186.8
IO_REQ'  = ISSUED & !TC6 & (LAST# | IO_DONE)          U175.8 → U177.19
IO_DONE' = IO_DONE | (IO_REQ & ACK2 & LAST# & !TC6)  U165.6 → U171.12
ACK8#    = !(ROM_ACK | LOCAL_ACK | (IO_DONE & XFER)) U181.12
DSACK1#  = ACK#                                      U109.8
DSACK0#  = ACK# & ACK8#                              U109.11
BERR#    = !(BAD | TC6)                              U169.4
```

A prime denotes the next rising edge. ACK# is the [DRAM controller's](dram.md) RAM response.
At count 62 an eligible ACK sets IO_DONE on edge 63, freezing the
count at 63. A waiting cycle at count 63 has LAST# low. The next
edge blocks IO_DONE, drops IO_REQ and sets TC6. TC6 then prevents
both a retry and a late success. Only AS# release or external reset
clears the timeout. The 64 clocks measure the decision, excluding pin
propagation and CPU sampling.

The six captured choices are mutually exclusive. BAD has no ACK source.
Fixed responses stop their counter before expiry. RAM stops it on
grant before ACK. AVSEL selects neither ACK nor BERR#. The boundary
rule above separates I/O success from timeout. Thus no legal settled
state asserts DSACK and BERR together. See [timing](timing.md) for transition skew
and asynchronous clears.

## Timing calculations

Use RC25 limits at 16 and 25 MHz. Take T = 62.5 or 40 ns and a
minimum 19 ns high time. Assume 0–70 °C, the stated load limits and
the [DRAM controller method](dram.md#calculations). All entries are ns.
These are conditional budgets before loading and skew verification.

| Margin | 16 MHz | 25 MHz |
| --- | ---: | ---: |
| Cache inhibit setup | 23 | 0.5 |
| Flash data before ACK launch | 140.7 | 50.7 |
| Flash data setup | 220.2 | 107.7 |
| Flash buffer release before write | 1.7 | 1.7 |
| Flash deselect before next AS | 1.1 | 1.1 |
| Byte ACK release | 3.5 | 3.5 |
| Timeout release from AS | 6.5 | 6.5 |
| RAM request register | 29.7 | 7.2 |
| Request to refresh arbiter | 24.5 | 2 |
| Counter stop | 24 | 1.5 |
| Counter cascade | 26.5 | 4 |
| Last chance IO decision | 28 | 5.5 |
| IO request cancellation | 25.7 | 3.2 |

- CIIN# must meet setup and hold even during waits. From the address
  launch allow 20 + 5.5 + 4.5 + 5.5 + 2 routing + 2 setup through
  U147, U148 and U149. FC and upper address paths are shorter. The CPU
  holds the address through termination. Verify ≥8 ns hold at each
  required rise. Include actual CPU pin and receiver loads.
- From OPEN's launching clock allow 11 + 7.3 + 5.5 ns to FLASH#.
  Address is already stable. Allow 70 ns CE# or 35 ns OE# access,
  9.5 ns buffer data delay and 6 ns routing. Buffer enable takes
  ≤16 ns after U206 (5.8 ns). Latest valid is 109.3 ns against 4T to ACK launch. Earliest
  data sample allows 5T + 19 − 2. Buffer release from DS#
  takes 5.8 + 16.5 + 3 = 25.3 ns against 27 ns to a CPU write. The
  flash itself can take 25 ns more after deselect on its private bus.
- Flash deselect takes 5.5 + 7.5 + 7.4 + 5.5 + 3 against 30 ns strobe
  recovery. Add 6.6 and 1 more for routing to release ACK within 40 ns. For I/O,
  XFER gates IO_VALID directly. Timeout release from AS# takes
  4.5 + 7.5 + 13 + 4.5 + 4. Use AS# as the reference for a missing DS#.
- Allow 4 ns routing and skew on internal paths. RAMSEL to REQ
  takes 11 + 7.3 + 5.5 + 5 + 4 including setup. Allow 11 + 27
  through [refresh admission](refresh.md#pin-timing-and-load-budgets).
  Counter stop takes 11 + 6.5 + 5.5 + 11.5 + 4, cascade
  15 + 5.5 + 11.5 + 4. Decoding the six registered bits directly
  saves 3 ns over using ripple carry for LAST#. Allow 11 + 5.5
  to LAST#, then 4.5 + 4.5 for the decision or 5.8 + 5.5 for
  cancellation, plus 5 setup and 4 routing. Check other data paths
  and minimum delays in the timed model.
- A28–31 each drive five F inputs, up to 3.0 mA low against 3.2 mA.
  AS# drives seven AS inputs including U125, about 3.5 mA at the
  specified 0.4 V test point plus bias and CMOS loads against 5.3 mA.
  Check actual low levels, 50 pF logic loads, 130 pF CPU output limit,
  clock fan-out and static and switching current. Five F521 packages
  alone allow 5 × 32 = 160 mA in their static ICC test. No power
  or timing sign-off follows from these estimates.

## Simulation

Run `make local` for the integrated trace and calculations. Run
`python3 -m unittest discover -s tests -p test_local.py -v` for the
pin checks. The synthetic flash prefix supplies the first two
longwords and two NOPs. The returned PC drives the fetch address.
All rows use FC 6, CIIN# low, CE# and OE# low, WE# high, DSACK
10 at edge 6 and BERR# high. Each entry below spans four consecutive
byte cycles. SIZ counts bytes remaining.

| Read | CPU addresses | SIZ sequence | Flash offsets | D31–24 bytes |
| --- | --- | --- | --- | --- |
| Initial interrupt stack pointer | 00000000–00000003 | 00 11 10 01 | 0–3 | 02 00 00 00 |
| Initial program counter | 00000004–00000007 | 00 11 10 01 | 4–7 | F0 00 00 08 |
| First instruction prefetch | F0000008–F000000B | 00 11 10 01 | 8–B | 4E 71 4E 71 |

The stack starts one byte above RAM and grows down. The script does
not execute instructions or touch the stack. Tests compare the gate
decode with the map at boundaries and single-bit address changes,
exercise all FC and size codes, IACK, LED writes, alias removal and
external restart. They sweep latch DS# arrivals from edges 0–65, all 32 RAM grant
phases with late write DS# and I/O decision edges 8–67 including ties,
missing DS#, stuck ACK
and absent peripherals. No overlapping responses or data drivers were
observed at settled edges. The tests inject reset during transactions.

The model starts at the digital supervisor output. It omits analog
power and reset, synchronization failures, propagation, short glitches,
physical data-bus resolution and the I/O peer. See [timing](timing.md) for
digital timing. [Core bring-up](bringup.md) runs the actual ROM in emulation.

## Bench checks — open

No measurements exist. Hold the RP2354B in reset for boot. Use a scope
at receivers and a logic analyzer for long traces. Record board, fitted
parts, temperature, actual clock, rail and probe loading. Start at
16 MHz and repeat at the upper target after timing review.

| Probe points and procedure | Pass limits |
| --- | --- |
| Ramp the rail and operate MR#. Capture CPU C6/C5, CLK E1, U187.1/.6, CPU_OK, HALT# H2 and RESET# F12. Repeat with peripheral RESET. | CLK stable by 4.75 V and within the [clock limits](parts.md#clock-and-reset). SUP_OK delay ≥7.74 ms from qualification with CT discharged. ≥520 valid clocks, ≥100 µs and eight CBR cycles before release. HALT# high before RESET# rises. RESET# transitions ≤1.5T. Peripheral reset leaves ROM_OFF unchanged. |
| With known image, capture AS# J2, DS# K2, FC, SIZ, address, [U3 PH PDIP](parts.md#flash) CE# 22, OE# 24 and WE# 31, U182.1/.19, D31–24, CIIN# L1 and both DSACK pins. Follow reads with writes. | Match the trace and image. No write enable with JP4 open. CIIN# setup/hold ≥2/8 ns. Read data setup ≥2 ns. ACK and data release ≤40 ns with no driver overlap. Buffer high Z before the next write. |
| From high ROM write 01, 02, 00 to D0000000. Probe D24/D25, U179.19, U180.2/.5, LED_K and flash CE#. Read address zero and high ROM after each, then reset. | One latch edge per valid write. Low reads give DSACK 00 after 01, high reads 10. LED off/on/off. External reset restores low flash and LED off. No latch change on illegal access. |
| Probe IO_REQ, IO_ACK, ACK2, TC6, BERR# H1, DSACK G2/F1 and AVEC# E2. Withhold ACK, then use a fixture for synchronized decisions at edges 63 and 64. Try unmapped accesses and IACK. | Edge 63 gives 10 only. Absent or edge 64 ACK gives BERR# only at 64. Unmapped access faults, valid IACK asserts AVEC# alone. No overlapping responses or extra request pulse. Next legal read succeeds. Refresh meets its [limits](refresh.md#bench-checks--open). |

## Sources

- Motorola MC68030 UM [pp. 5-9, 5-12][sig], [pp. 7-7, 7-19 Table
  7-6, 7-36, 7-42 and 7-103–105][bus], [p. 8-5 §8.1.1][exception].
  MC68030EC/D Rev. 1 [p. 5][clk] and [pp. 6–9][rw], specs 6, 9,
  12–17, 27–32, 47A/B, 55, 60–61 and notes 2, 12–13.
- Microchip [SST39SF040 DS20005022C][sf] pp. 5–7, 11–14,
  Tables 1, 6, 8 and 11. Use the 70 ns column.
- TI [TPS3890 SLVSD65A][sup] pp. 3, 5 and 11–12, §§5–6,
  7.5–7.6 and 8.3, Eq. 1. [SN74AHCT14 SCLS246T][14] pp. 3, 5–6 and
  [SN74LS07 SDLS021D][07] pp. 3–5.
- TI pin and switching tables below use PDF pages, SN74 grades,
  50 pF loads and the AS columns where ALS is also listed. Use the
  [DRAM controller](dram.md#ti-pin-and-timing-references), [refresh](refresh.md#sources)
  and [timing](timing.md#sources) tables for the shared parts.

| Device | Revision and pages | Allocation |
| --- | --- | --- |
| [SN74AHCT245][245] | pp. 3–6, commercial 50 pF | Data 9.5 ns, enable 16 ns and disable 16.5 ns |
| [SN74F521][521] | SDFS091 pp. 1, 3–4 | Compare 11 ns |
| [SN74F260][260] | SDFS012A pp. 1–2 | NOR 6.5 ns |
| [SN74F21][21] | SDFS006A pp. 1–3 | AND 5.5 ns |
| [SN74F86][86] | SDFS019B pp. 1, 3–4 | XOR 8 ns |
| [SN74AS27][27] | SDAS112B pp. 1, 4 | NOR 5.5 ns |
| [SN74AS10][10] | SDAS002B pp. 1, 4 | NAND 4.5 ns |
| [SN74AS00][00] | SDAS187A pp. 1, 4 | NAND 4.5 ns |
| [SN74AS02][02] | SDAS111B pp. 1, 4 | NOR 4.5 ns |
| [SN74AS08][08] | SDAS191A pp. 1, 4 | AND 5.5 ns |

[pins]: https://github.com/thomasdstewart/leo68k/blob/main/spec/local.csv
[exception]: ../datasheets/mc68030um-10-section-08-exception-processing.pdf
[sig]: ../datasheets/mc68030um-07-section-05-signal-description.pdf
[bus]: ../datasheets/mc68030um-09-section-07-bus-operation.pdf
[clk]: ../datasheets/mc68030ec-04-dc-electrical-specifications-clock-input.pdf
[rw]: ../datasheets/mc68030ec-05-ac-electrical-specifications-read-write.pdf
[sf]: ../datasheets/sst39sf040-ds20005022c.pdf
[sup]: https://www.ti.com/lit/ds/symlink/tps3890.pdf
[14]: https://www.ti.com/lit/ds/symlink/sn74ahct14.pdf
[07]: https://www.ti.com/lit/ds/symlink/sn74ls07.pdf
[245]: https://www.ti.com/lit/ds/symlink/sn74ahct245.pdf
[521]: https://www.ti.com/lit/ds/symlink/sn74f521.pdf
[260]: https://www.ti.com/lit/ds/symlink/sn74f260.pdf
[21]: https://www.ti.com/lit/ds/symlink/sn74f21.pdf
[86]: https://www.ti.com/lit/ds/symlink/sn74f86.pdf
[27]: https://www.ti.com/lit/ds/symlink/sn74as27.pdf
[10]: https://www.ti.com/lit/ds/symlink/sn74as10.pdf
[00]: https://www.ti.com/lit/ds/symlink/sn74as00.pdf
[02]: https://www.ti.com/lit/ds/symlink/sn74as02.pdf
[08]: https://www.ti.com/lit/ds/symlink/sn74as08.pdf
