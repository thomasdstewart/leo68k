# Core parts and clock limits

**Step 1 · Design review.** Start at 16 MHz. The parts below have been
checked against manufacturer specifications. Physical samples, socket
drawings and electrical measurements remain open.

## Key findings

| Calculated limit or budget | 16 MHz | 25 MHz |
| --- | ---: | ---: |
| Clock period (ns) | 62.5 | 40 |
| Allowed high duty (%) | 30.4–69.6 | 47.5–52.5 |
| CPU reset minimum, 520 clocks (µs) | 32.5 | 20.8 |
| Flash startup minimum (µs) | 100 | 100 |
| Nominal clocks for flash startup | 1600 | 2500 |
| Two-period flash read margin (ns) | +33 | -12 |

- **Clock.** The RC25 supports both nominal rates. At 25 MHz even the
  shortest cycle must reach 40 ns, including tolerance and jitter.
- **Reset.** Hold reset for at least 100 µs after valid power to cover
  flash startup. Initialize DRAM separately before the first RAM access.
- **Boot flash.** Two periods from the CPU clock edge leave a 12 ns
  deficit at 25 MHz before decode or routing delays. Budget extra wait
  time in the 74-series controller before acknowledging a read.
- **DRAM.** The CPU guarantees a high of 2.4 V and the SIMM requires
  2.4 V. Direct writes have **zero guaranteed high-level noise margin**.
  Evaluate 5 V TTL-input buffers with adequate output swing and include
  their propagation and turnaround delays before committing to a bus design.

The [calculations](#calculations) give the assumptions behind these limits.
All [bench checks](#bench-record--all-open) remain open.

## Working selections

| Function | Working selection | Evidence and remaining decision |
| --- | --- | --- |
| CPU | Motorola MC68030RC25, ceramic PGA | Both nominal frequencies fit. Obtain a genuine full-MMU sample and the mating socket drawing. |
| RAM | Micron MT16D832G-6, 72-contact 5 V FPM | Gold contacts, no X suffix. Obtain a matching sample and socket drawing. |
| Boot | Microchip SST39SF040-70-4C-WHE | Proposed commercial TSOP for surface assembly. Confirm supply and the programming fixture before ordering. |

The [build plan](../PLAN.md) assigns bus decoding and DRAM sequencing to
later steps. Keep clock, reset supervision, flash selection, reset overlay,
refresh, timeout and LED on the 5 V side. Use ordinary 74-series counters,
flip-flops, muxes, buffers and gates. Keep the I/O transceivers disabled by
hardware at reset. Neither a GPIO level nor a reply from the RP2354B may be
needed for core startup or refresh. Hold the RP2354B in reset throughout
the independent boot test.

## Evidence

Use printed pages for the Motorola and Microchip scans. The Micron
reference is unpaginated, so citations give table names, note numbers
and links to the drawings. Verify the fitted revisions before release.

- **UM** — Motorola *MC68030 User’s Manual*, [signals][sig] pp. 5-9–5-12,
  [bus][bus] pp. 7-7 and 7-103–7-105, [ratings][ratings] p. 13-1,
  [ordering and package][pkg] pp. 14-1, 14-2 and 14-4.
- **EC** — Motorola *MC68030 Electrical Specifications*, MC68030EC/D
  Rev. 1 (1990), [power][power] p. 2, [DC and clock][clk] p. 5,
  [read/write][rw] pp. 6–9 and [clock waveform][wave] p. 10, Fig. 2.
  Use the 25 MHz column even when running slowly.
- **SF** — Microchip [DS20005022C, April 2016][sf], specifically the
  SST39SF040 and the 70 ns column. Page 24 lists the selected combination.
- **RAM** — Micron [MT8D432(X) / MT16D832(X), 1998][pjrc], archived
  by PJRC. Use the 32 MB, FPM, -6 entries. [DM53][dm53] p. 1 describes
  MT8D132 and MT16D232 (4 and 8 MiB), so it cannot qualify this module.

## Processor

UM pp. 14-1–14-2, RC package **bottom view**. Read columns 1–13 left
to right as printed. Mirror the view when comparing to the socket top.
A dash means no pin. NC means a physical pin to leave open. Names below
omit overbars. Use UM Table 5-2 for direction and polarity.

```text
RC    1     2      3      4    5   6   7   8   9   10  11  12     13
N     D31   D28    D26    D25  D23 D21 D19 D18 D16 D15 D13 D11    D8
M     DBEN  ECS    D29    D27  D24 D22 D20 D17 D14 D12 D9  D6     D3
L     CIIN  SIZ0   R/W    D30  GND VCC GND GND GND D10 D7  D4     D2
K     CBREQ DS     SIZ1   VCC  NC  -   -   -   -   VCC D5  D1     D0
J     CBACK AS     GND    -    -   -   -   -   -   -   GND STATUS REFILL
H     BERR  HALT   VCC    -    -   -   -   -   -   -   VCC CDIS   IPL0
G     STERM DSACK1 GND    -    -   -   -   -   -   -   GND IPL2   IPL1
F     DSACK0 VCC   GND    NC   -   -   -   -   -   NC  VCC RESET  MMUDIS
E     CLK   AVEC   GND    -    -   -   -   -   -   -   GND NC     IPEND
D     FC2   FC0    OCS    VCC  NC  -   -   -   -   VCC A6  A3     A2
C     FC1   CIOUT  BGACK  A1   GND VCC GND A18 GND A11 A9  A5     A4
B     RMC   BG     A31    A29  A27 A25 A22 A20 A16 A14 A12 A8     A7
A     BR    A0     A30    A28  A26 A24 A23 A21 A19 A17 A15 A13    A10
```

Connect all ten VCC and fourteen GND pins with local decoupling for
the separate buffer and logic groups. Keep MMUDIS high to allow translation.
RESET is bidirectional open drain. Use a compatible supervisor and pull-up.
HALT is a separate active-low input. Hold it inactive for normal execution.
Define idle levels on unused inputs including arbitration, interrupts and
cache controls. Do not connect the five NC positions.

**Drawing** — UM p. 14-4, case 789C-01. 128 pins on a 13 × 13 grid,
2.54 mm pitch, 34.04–35.05 mm square body, dimension C 2.54–3.81 mm,
pin diameter 0.44–0.55 mm and K 4.32–4.95 mm. Inches control.
Verify socket contact range, missing positions, orientation, insertion
height, drill pattern and extraction clearance on the actual socket.

**Electrical** — UM pp. 13-1, 14-1 and EC p. 5. Commercial ambient
0–70 °C, 5 V ±5%. TTL inputs require low ≤0.8 V and high ≥2.0 V.
Address and data outputs guarantee low ≤0.5 V at 3.2 mA and high ≥2.4 V
at −400 µA. AS, DS and R/W have 5.3 mA low drive. RESET sinks 10.7 mA
at 0.5 V. Input capacitance ≤20 pF. Output load limits are 50 pF for
ECS/OCS, 70 pF for CIOUT/STATUS/REFILL and 130 pF otherwise.
EC p. 5 lists 2.6 W maximum at ambient 0 °C. See the calculation below
for a provisional current allowance.

## Flash

SF p. 5 Fig. 3 and p. 6 Table 1. **WH TSOP top view**, pin numbers
increase within each row below. The PLCC and DIP diagrams use different
numbering. A trailing # means active low.

```text
WH
 1 A11 A9  A8  A13 A14 A17 WE# VDD
 9 A18 A16 A15 A12 A7  A6  A5  A4
17 A3  A2  A1  A0  DQ0 DQ1 DQ2 VSS
25 DQ3 DQ4 DQ5 DQ6 DQ7 CE# A10 OE#
```

Connect A0–A18 directly in bit order. Route DQ0–DQ7 to CPU D24–D31
through the [Step 6 buffer](local.md#flash-and-local-outputs).
Use CE# for decode, OE# for qualified reads and default WE# high even
while the bus floats. Provide a way to program the flash before first
boot without depending on the I/O controller. UM p. 7-7 Table 7-1 gives
DSACK1 high, DSACK0 low for each byte. A longword takes four byte reads.

**Drawing** — SF p. 26 Fig. 21, WH, JEDEC MO-142 BA. Body
7.90–8.10 × 12.30–12.50 mm, lead span 13.80–14.20 mm, pitch 0.50 mm,
height ≤1.20 mm. Confirm pin 1 and the assembler's land pattern.

**Electrical** — SF pp. 11–12 Tables 5–9. Commercial 0–70 °C, 4.5–5.5 V.
Inputs use 0.8/2.0 V limits. Outputs guarantee ≤0.4 V at 2.1 mA and
≥2.4 V at −400 µA. Input and I/O capacitances are ≤6 and ≤12 pF
at 25 °C, 1 MHz. Read IDD ≤25 mA under the 70 ns test conditions
(OE# high, I/Os open), program/erase ≤35 mA. Standby ≤3 mA at TTL
deselect or ≤100 µA with CE# ≥ VDD − 0.3 V. Budget output switching
separately.

**Read limits** — SF pp. 11–14 Tables 6, 8 and 11. Allow ≥100 µs
after valid power before reading or programming. At 100 pF load and 5 ns
input edges, read cycle ≥70 ns, address and CE# access ≤70 ns, OE#
access ≤35 ns. Outputs may turn on immediately and take up to 25 ns
to float after deselect. Address change guarantees only 0 ns hold.
Use the latest of the three access deadlines, then add board delay and
receiver setup. Budget turn-off separately before enabling another driver.

## SIMM

[RAM][pjrc], Features, Options, Part Numbers and General Description.
MT16D832G-6 is the gold-contact, 60 ns, 5 V, 72-pin fast-page module.
The X suffix selects EDO, which has different data release timing.
Use the x32 configuration. The [32 MB block diagram][block] shows
sixteen 4M × 4 chips. Two banks each latch A0–A10 twice, once on RAS#
for the row and once on CAS# for the column.

### Pinout and fit

RAM, Pin Assignment (Front View) and JEDEC-Defined Presence-Detect,
MT16D832(X). Each row begins with its first contact number. **Micron
numbers data pins DQ1–DQ32.** These numbers identify module signals,
not CPU data bits. Leave NC open, including contact 29.

```text
SIMM
 1 VSS DQ1 DQ17 DQ2 DQ18 DQ3 DQ19 DQ4 DQ20 VDD NC A0
13 A1 A2 A3 A4 A5 A6 A10 DQ5 DQ21 DQ6 DQ22 DQ7
25 DQ23 DQ8 DQ24 A7 NC VDD A8 A9 RAS3# RAS2# NC NC
37 NC NC VSS CAS0# CAS2# CAS3# CAS1# RAS0# RAS1# NC WE# NC
49 DQ9 DQ25 DQ10 DQ26 DQ11 DQ27 DQ12 DQ28 DQ13 DQ29 VDD DQ30
61 DQ14 DQ31 DQ15 DQ32 DQ16 NC PRD1 PRD2 PRD3 PRD4 NC VSS
```

- PRD1–4 at 67–70 should read open, ground, open, open. This pattern
  also occurs on the -6 X version. Verify FPM from the actual marking.
- RAS0#/RAS2# select U1–U8 together. RAS1#/RAS3# select U9–U16
  together. Never enable both banks for a read.
- CAS0#, CAS1#, CAS2# and CAS3# select DQ1–8, 9–16, 17–24 and 25–32
  respectively in either bank. See the [CPU byte lane mapping](simm.md#big-endian-data-wiring).

**Drawing** — RAM, [72-Pin SIMM (32MB)][outline]. Length 107.70–108.20 mm,
height 25.15–25.65 mm, PCB thickness 1.19–1.37 mm and contact pitch
1.27 mm typical. The drawing labels maximum populated thickness as
0.350 in (8.98 mm). The conversion gives 8.89 mm. Reserve at least
8.98 mm plus clearance and check the sample. Confirm plating, pin 1,
key, drill pattern, insertion arc and latch clearance against the
selected socket drawing.

### Electrical limits

RAM, Absolute Maximum Ratings, DC Electrical Characteristics and
Operating Conditions, Capacitance and notes 1–3, 23. Ambient 0–70 °C,
VDD 4.5–5.5 V. Inputs require low ≤0.8 V and high ≥2.4 V. Outputs
guarantee ≤0.4 V at 4.2 mA and ≥2.4 V at −5 mA. Maximum loads below
are **per pin** for the complete module. Capacitance is sampled at
1 MHz and 4.5 V with 2.4 V bias.

| Signal | Capacitance (pF) | Absolute leakage (µA) |
| --- | ---: | ---: |
| A0–A10 | 95 | 32 |
| WE# | 127 | 32 |
| Each RAS# or CAS# | 32 | 8 |
| Each DQ, disabled | 16 | 10 |

RAM, ICC Specifications and Conditions, 32 MB -6, notes 3, 4 and 22.
The cycling values are maximum **average** currents at minimum cycle
time with outputs open. Do not treat them as transient peaks.

| Condition | Limit (mA) |
| --- | ---: |
| TTL standby, RAS# and CAS# high (ICC1) | 32 |
| CMOS standby, inputs at VDD − 0.2 V (ICC3) | 8 |
| Random read/write, 110 ns cycles (ICC4) | 1048 |
| Fast page, 35 ns cycles (ICC5) | 816 |
| RAS-only or CBR refresh, 110 ns cycles (ICC7/8) | 1048 |

### Timing at the module

RAM, AC Electrical Characteristics, Fast Page Mode -6, notes 6–9,
12–19 and 24. Use monotonic input transitions between 0.8 and 2.4 V.
The transition range is 2–50 ns. Published FPM AC timings assume
5 ns transitions and the stated two-TTL-gate plus 100 pF output load.

| Operation | Pin limits |
| --- | --- |
| Random cycle | tRC ≥110 ns, tRP ≥40 ns, tRAS 60–10,000 ns, tCAS 15–10,000 ns, tCP ≥10 ns |
| Address | Row and column setup ≥0 ns, hold ≥10 ns each, tRAD ≥15 ns, tRCD ≥20 ns |
| Read | tRAC ≤60 ns, tAA ≤30 ns, tCAC ≤15 ns. Observe all three deadlines. tRSH ≥15 ns and tCSH ≥60 ns. |
| Bus release | Low impedance no earlier than 3 ns from CAS# assertion. FPM turns off 3–15 ns from the first rising RAS# or CAS# edge. |
| Early write | WE# low before CAS#. WE# and data setup ≥0 ns, hold ≥10 ns relative to falling CAS#. WE# pulse ≥10 ns, tCWL and tRWL ≥15 ns. |
| [CBR refresh][cbr] | CAS# low ≥5 ns before falling RAS# and ≥10 ns after. WE# high ≥10 ns before and ≥10 ns after falling RAS#. Respect tRC, tRAS and tRP. |

OE# is hardwired low. Use early writes only. A CPU read-modify-write
must use separate legal memory cycles. Do not issue a late write
within a DRAM read cycle (RAM note 19).

## Calculations

### Clock and reset

EC p. 5 and p. 10 Fig. 2 specify a continuous 12.5–25 MHz clock,
40–80 ns period, **both** pulses 19–61 ns at 1.5 V and rise/fall ≤4 ns
between 0.8 and 2.0 V. UM p. 13-1 requires continuous clock while powered.
Do not gate it to insert wait states. UM p. 7-103 requires a stable clock
by the time CPU VCC reaches minimum operating voltage and ≥520 reset
clocks after the rail enters tolerance. Verify oscillator startup against
the actual rail ramp. A longer reset alone cannot fix late clock startup.

Nominal values use T = 1000 / MHz in ns. Duty is high time divided by T.
The duty interval enforces both high and low pulse limits.

At 16 MHz, even 45–55% duty gives ≥28.125 ns nominal pulse width.
At 25 MHz that same oscillator specification permits 18 ns, which fails.
A nominal 25 MHz ±50 ppm part can reach 25.00125 MHz. Select a source
whose fastest cycle, including tolerance, aging, temperature and jitter,
is ≥40 ns. For example, 24.9 MHz ±50 ppm leaves about 0.159 ns for
period shortening before jitter. Verify pulse widths separately. No
oscillator or supervisor part has been approved for production. See the
[proposed supervisor](local.md#power-and-external-reset) for the startup rail target.

Use an independent supervisor with a **guaranteed minimum** hold of
100 µs after both CPU and flash supplies are valid, with additional
design margin for threshold error. Keep CE# and OE# inactive during
startup. Keep RESET transitions ≤1.5 clock periods (EC p. 7, spec 32).
If a counter is used, round up at the fastest possible frequency.
Delay RAM access separately until initialization finishes.

### Read windows and capacity

- 19 flash address lines on an 8-bit port give 2^19 bytes = 512 KiB.
  For the key findings table, start at the CPU clock edge and calculate
  2T − 20 ns clock-to-address (EC p. 6 spec 6) − 70 ns access (SF p. 13)
  − 2 ns setup (EC p. 7 spec 27). Assume CE# and OE# are early enough.
  Derive actual DSACK timing from EC pp. 7–9 specs 27, 29, 29A, 31
  and note 2. Allow ≥2 ns data setup to the sampling falling edge.
  For asynchronous release the 40 ns bus high-Z limit minus 25 ns
  flash disable leaves ≤15 ns for the rest of the disable path.
- 2 × 2^11 × 2^11 × 4 bytes = 32 MiB. For the README read sequence,
  use max(RAS# + 60 ns, column valid + 30 ns, CAS# + 15 ns) from
  RAM notes 14–15. The last of these dominates at both nominal rates.
- RAM, Refresh and note 6. Wait ≥100 µs after power-up, then issue eight
  RAS-only or CBR refreshes per bank with WE# high. Repeat initialization
  after a missed refresh deadline and treat previous contents as lost.
  32 ms / 2048 = 15.625 µs per bank on average. Use a shorter request
  interval to cover arbitration, tolerance and any bank serialization.
  This arithmetic does not prove the rolling deadline.

### Loading and supply

At the CPU, flash and SIMM pins the common operating window is 4.75–5.25 V,
0–70 °C. CPU to flash static high/low margins before noise are
2.4 − 2.0 = 0.4 V and 0.8 − 0.5 = 0.3 V. Flash to CPU gives 0.4 V
in each direction at rated loads. Use TTL-compatible 5 V AHCT inputs
on CPU-driven nets. Verify any HC counter input against its actual source.

CPU-to-SIMM high/low margins are 2.4 − 2.4 = **0 V** and
0.8 − 0.5 = 0.3 V. SIMM-to-CPU gives 0.4 V in both states.
For a shared upper data bit, flash sees 20 + 16 = 36 pF from CPU and
RAM, leaving 64 pF of its 100 pF test load. CPU sees 12 + 16 = 28 pF,
leaving 102 pF of 130 pF. RAM sees 20 + 12 = 32 pF before other loads.
Subtract logic, translators, socket, traces and probe capacitance too.
Recalculate for each side of any buffer. Check leakage and pull currents
against rated drive. Two RAS# pins together present 64 pF. Check the
74-series drivers at actual loads, particularly 95 pF per multiplexed
address and 127 pF on WE#, before using catalog propagation delays.

EC pp. 2 and 5 give PD = ICC × VCC + I/O dissipation. Treating all
2.6 W as internal at 4.75 V gives **548 mA** rounded up, a planning
estimate at the specified condition, subject to measured ICC.
Adding flash read and random RAM current gives a conservative subtotal
of 548 + 25 + 1048 = **1621 mA** before output switching. Allow 10 mA
more for flash program/erase. Add oscillator, supervisor, logic, LED,
3.3 V converter input and transient demand before rating the supply.

### Timing cross-checks

Nominal README edges assume no gate, trace or skew delays. The data
deadline is relative to edge 0. The remaining interval to DSACK is
not the CPU setup margin. At 25 MHz one period gives exactly the 40 ns
minimum RAS precharge, leaving no allowance for skew.

| MHz | RAS to CAS (ns) | CAS to DSACK (ns) | Average clocks per refresh per bank | Data valid by (ns) | Time to DSACK (ns) |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 16 | 125 | 125 | 250 | 202.5 | 110 |
| 25 | 80 | 80 | 390.625 | 135 | 65 |

## Simulation

Step 1 covers part limits and arithmetic checks. See [Step 5](refresh.md)
for arbitration and refresh coverage and [Step 7](timing.md) for gate
delays, fan-out and bus turnaround.

## Bench record — all open

Use a grounded, low-capacitance active probe at the receiver, a scope
with sufficient edge bandwidth, a logic analyzer for cycle counts and
a calibrated shunt for current. Log board and part revisions, supply,
ambient, probe loading, clock and captures. Test at 16 MHz first.
Repeat at the upper target only after clock and bus budgets pass.

| Open check | Probe points and procedure | Pass limits |
| --- | --- | --- |
| Fit and continuity | Unpowered, compare pin 1/A1, socket key, all supply and signal contacts to signed drawings. Dry-fit the CPU and SIMM and sweep the latches. | All contacts match, NC pads isolated, no interference and all measured dimensions inside drawing tolerances. Blocked on drawings and samples. |
| Power and clock | Cold start with RP2354B held reset. Capture CPU VCC C6 relative to C5, flash 8 relative to 24, CLK E1, RESET F12 and HALT H2. Repeat on slow and fast supply ramps, then under continuous reads. | CLK stable by 4.75 V and continuous, period 40–80 ns, high and low 19–61 ns, edges ≤4 ns. Both rails stay 4.75–5.25 V in operation. RESET low for ≥520 valid clocks and ≥100 µs after valid rails, transitions ≤1.5 T. HALT high at release. |
| Flash and overlay | Probe TSOP 30, 32, 7, A0–A18, D31–D24, CPU AS J2, DS K2, DSACK1 G2 and DSACK0 F1. Trigger on reset release with known vectors and capture the first fetch in high ROM. | No reads before 100 µs. WE# high, DSACK1:0 = 10 in physical levels. Bytes 0–7 equal the programmed vectors in order. First instruction address matches the high-ROM PC. Meet the read, setup and release limits above with no overlap. |
| Current | Measure individual CPU, flash and SIMM rail shunts at idle, repeated reads and refresh. For data-sheet comparison reproduce the specified temperature, frequency and loading in a fixture. | Under SF Table 7 conditions read ≤25 mA, program/erase ≤35 mA. EC p. 5 CPU dissipation ≤2.6 W at 0 °C under specified conditions. SIMM ≤1048 mA average at ICC4 or ICC8 conditions. Total supply limit open. No acceptance from estimated current alone. |
| SIMM interface | Probe DQ at the module and CPU, address, WE#, CAS# and RAS# during alternating reads and writes to both banks. Measure at the receiver under worst loading. | SIMM inputs ≤0.8 V low and ≥2.4 V high with positive measured margin. Check every timing limit above, including output release before the next driver enables. |
| Independent RAM | Probe module supplies 10/30/59 against 1/39/72, RAS 33/34/44/45, CAS 40–43 and WE 47 after pin verification. Capture initialization and rolling refresh during RAM traffic and HALT. Run the ROM test with I/O held reset and observe the local LED and RAM instruction fetch. | ≥8 startup refreshes per bank after ≥100 µs, WE high, then ≥2048 per bank in every 32 ms. Zero mismatches across 32 MiB, pass LED and execution from DRAM. Requires steps 10–12. |

[sig]: https://github.com/MelkhiorVintageComputing/MC68030_Doc_More_Readable/blob/21a185570d8b4e251a2aafbfd1c3cf4419bd0701/MC68030UM_split/07-section-05-signal-description.pdf
[bus]: https://github.com/MelkhiorVintageComputing/MC68030_Doc_More_Readable/blob/21a185570d8b4e251a2aafbfd1c3cf4419bd0701/MC68030UM_split/09-section-07-bus-operation.pdf
[ratings]: https://github.com/MelkhiorVintageComputing/MC68030_Doc_More_Readable/blob/21a185570d8b4e251a2aafbfd1c3cf4419bd0701/MC68030UM_split/15-section-13-electrical-characteristics.pdf
[pkg]: https://github.com/MelkhiorVintageComputing/MC68030_Doc_More_Readable/blob/21a185570d8b4e251a2aafbfd1c3cf4419bd0701/MC68030UM_split/16-section-14-ordering-info-and-mechanical-data.pdf
[power]: https://github.com/MelkhiorVintageComputing/MC68030_Doc_More_Readable/blob/21a185570d8b4e251a2aafbfd1c3cf4419bd0701/MC68030EC_split/02-power-considerations.pdf
[clk]: https://github.com/MelkhiorVintageComputing/MC68030_Doc_More_Readable/blob/21a185570d8b4e251a2aafbfd1c3cf4419bd0701/MC68030EC_split/04-dc-electrical-specifications-clock-input.pdf
[rw]: https://github.com/MelkhiorVintageComputing/MC68030_Doc_More_Readable/blob/21a185570d8b4e251a2aafbfd1c3cf4419bd0701/MC68030EC_split/05-ac-electrical-specifications-read-write.pdf
[wave]: https://github.com/MelkhiorVintageComputing/MC68030_Doc_More_Readable/blob/21a185570d8b4e251a2aafbfd1c3cf4419bd0701/MC68030EC_split/06-timing-diagrams.pdf
[sf]: https://github.com/Bobrowicz/Sega-Genesis-Flash-Cart/blob/3598f372e31f9b72d80b61538f7c51d9f6e89b2b/Docs/Flash%20Memory%20SST39SF040.pdf
[pjrc]: https://www.pjrc.com/mp3/simm/datasheet.html
[dm53]: https://www.pjrc.com/mp3/simm/dm53.pdf
[block]: https://www.pjrc.com/mp3/simm/blk_diag_32.gif
[outline]: https://www.pjrc.com/mp3/simm/mechanical_32.gif
[cbr]: https://www.pjrc.com/mp3/simm/refresh_cas_before_ras.gif
