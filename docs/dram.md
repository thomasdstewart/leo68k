# DRAM controller

**Normal-cycle design and simulation complete.** This 5 V 74-series controller serves one
[decoded CPU beat](bus.md) at a time. Both clocks use the same circuit.
No signal comes from the RP2354B. Reset, grant arbitration, initialization
and refresh are local northbridge functions.

## Key findings

- The [baseline schedule](../README.md#dram-timing) allows one clock
  from mux select to CAS#. With a 53 ns address path budget it misses
  column setup by **13 ns at 25 MHz**. Move column selection to edge 3,
  CAS# to 5 and the DSACK launch to 7. Keep RAS# at edge 1.
- Use four SN74AHCT245s to isolate the data buses. A buffered write has
  **1.4 V static high margin** at the specified drive, up from zero.
  Allow 64 ns data setup at 25 MHz under the budgets below.
- The all-AHCT design missed four [release and skew limits](#data-and-release-checks)
  at the 50 pF test load. Use **SN74F74, SN74F08 and SN74AS32** at
  U104, U109 and U125. The calculated read-to-write margin is **2.7 ns**
  and the DSACK skew margin is **1.4 ns**. Both depend on wiring and
  loading, even at 16 MHz.
- The [pin list][pins] uses 26 packages for normal cycles and two
  more to combine the [refresh strobes](refresh.md). These final gates
  and their routes add 10 ns to the original RAS# and CAS# budgets.
  At 25 MHz read data precedes ACK launch by just **1.5 ns**.

## Grant and recovery

E0 is a rising CPU clock edge with a one-clock GO from the local arbiter.
It can be later than the bus timeout counter's edge 0. Grant exactly once
per DRAM beat, with initialization complete, BUSY low, AS# and DS# low
and ACK8# high. Require address, SIZ, R/W, CIOUT# and both strobes
stable for at least 2T before E0. This covers the late write DS# in
Motorola UM p. 7-42. Hold GO through E0 with at least 22 ns setup at
U105 (12 ns select + 4 ns wiring + 5 ns setup + 1 ns reserve). Meet
register hold too. Never gate CLK. No grant for an overlay
hit, unmapped address, CPU space, device access or unready RAM.

Reserve the response through termination before granting a beat. Allow
at least 10 clocks left in the [64-clock timeout](bus.md#interrupts-and-faults).
Never grant if a competing BERR# can still win. Once granted, a write
can commit at CAS# even if the CPU later resets. A new AS# can arrive
during the old precharge. The [arbiter](refresh.md#cpu-arbitration)
can queue it while BUSY drains. The [local controller](local.md)
qualifies each request, keeps competing drivers off and counts the
wait through arbitration. Verify physical driver release on the first article.

## Cycle drawings

Each column shows settled physical levels after the named rising edge,
through the next column. The example is a byte at 00246808, bank 0,
row 123 and column 202 in hex. The CPU recognizes ACK on the fall
after E7 and samples read data on the fall after E8. The strobes then
rise. The zero-delay model shows data and ACK disconnected at E9.
Actual pin release follows the delays below.
If recognition takes one more clock, extend those two responses through
E9 and release before E10. The SIMM sequence stays fixed.

```text
Cacheable read                      CPU done      precharge    idle
Edge       idle  0   1   2   3   5   7   9  11  13  17  21
BUSY          0  1   1   1   1   1   1   1   1   1   1   0
MA         row row row row col col col   x   x row row row
RAS3..0#      F  F   A   A   A   A   A   A   A   F   F   F
CAS3..0#      F  F   F   F   F   0   0   0   F   F   F   F
WE#           1  1   1   1   1   1   1   1   1   1   1   1
245 OE#       1  1   1   0   0   0   0   1   1   1   1   1
DSACK1:0     11 11  11  11  11  11  00  11  11  11  11  11
CPU data      Z  Z   Z   x   x   x RAM   Z   Z   Z   Z   Z

Early byte write                     CPU done      precharge    idle
Edge       idle  0   1   2   3   5   7   9  11  13  17  21
MA         row row row row col col col   x   x row row row
RAS3..0#      F  F   A   A   A   A   A   A   A   F   F   F
CAS3..0#      F  F   F   F   F   7   7   7   F   F   F   F
WE#           1  1   0   0   0   0   0   0   0   0   1   1
245 OE#       1  1   1   0   0   0   0   1   1   1   1   1
DSACK1:0     11 11  11  11  11  11  00  11  11  11  11  11
SIMM data     Z  Z   Z   x CPU CPU CPU   Z   Z   Z   Z   Z
```

Z describes this path only. An x is immaterial or settling. A later
CPU address can change MA after hold expires. RAS# and CAS# use
captured controls, so a change cannot select another bank or lane.
CAS# rises at E11. Allow another 15 ns after the pin rises for SIMM
outputs to float. RAS# rises at E13, WE# returns high at E17 and
BUSY falls after E21. Earliest next E0 is E22 if grant setup permits.
The normal-only minimum spacing is 1.375 µs or 880 ns. The [refresh
arbiter](refresh.md#cpu-arbitration) spaces grants by 32 clocks and checks the intervening CBR separately.
Apply arbitration to every
[split beat](simm.md#split-cycles). No late writes or FPM page hits.

## Gate and pin assignments

[spec/dram.csv][pins] is the wiring source for both the simulator and
the [schematic](schematic.md). Each numbered column is the physical pin for a
conventional 14-, 16- or 20-lead package. Use the TI order codes in the
part column. PWR denotes TSSOP and DR denotes SOIC here. NC is an individually open output.
Ground unused inputs. VCC is the local 5 V supply. Use a bypass capacitor
at each package. A trailing # denotes a physical active-low net. RW is
high on reads. S1 and S0 are the raw SIZ pins. All equations below
operate on pin levels.

### Sequence and captured controls

```text
NEXT = !Q9 & (GO | Q0)                 U105.4, mux select GO, disable Q9
Q0' = NEXT, Qi' = Q(i-1) i=1..11       U101, U102 on CLK rising
ROW = Q1 | Q3                          U108.3
COL = !(!Q5 | Q11)                     U106.8 -> U107.4
WW = Q1 | Q7                           U108.6
BUSY = (Q0 | Q9) | Q11                 U108.8 -> U108.11
```

U101 and U102 pin 1 clear the chain on local RESET# from U135. Ten ones
enter, followed by zeros. Qi is high from Ei through E(i+9). The
overlap in ROW, WW and BUSY prevents a handoff between adjacent
one-clock pulses. Q5 has fallen before Q11 returns low.

U102.13 samples Q2 alongside U101.8. The duplicate Q3 on U102.12
(MUX) drives U114–116. With the original shared Q3, five AHCT inputs
at 10 pF maximum each consumed the entire 50 pF allowance before wiring.
Keep the two outputs on separate nets.

U103 pin 11 captures once on rising Q0. Its pin 1 stays high so a reset
does not reverse an enabled write transceiver. B0, B1 and W are
!A24, A24 and !RW at pins 2, 5 and 6. L0…L3 capture M0…M3 at
9, 12, 15 and 16. U103.18 also samples !RW, giving a second direction
output W2 at pin 19. Their power-up values are immaterial with strobes
and drivers disabled. Q0, Q2 and Q7 must be clean register outputs
with suitable clock slew. Never clock a register from a decode glitch.

### Byte selection and address

Implement the [byte enable table](simm.md#deriving-the-enables) as four
layers of 157 muxes. In each row below the outputs are pins 4, 7,
9 and 12, in order. The select is pin 1. Choose the left tuple at 0
and the right at 1. U106.4 supplies !S1. FULL at U109.3 is RW AND
CIOUT# because CIIN# stays high on a granted RAM access.

```text
chip   select  outputs      0 inputs           1 inputs
U110   S0      T2 T3 T4 NC  1  !S1 !S1 0       S1 S1  0  0
U111   A0      X3 X2 X1 X0  1   T2  T3 T4      0  1   T2 T3
U112   A1      E3 E2 E1 E0  X3  X2  X1 X0      0  0   X3 X2
U113   FULL    M3 M2 M1 M0  E3  E2  E1 E0      1  1   1  1
```

T2, T3 and T4 mean at least two, three and four bytes respectively.
X is the low-half mask. Starting in the high-address half shifts
that mask down two bits. FULL requests all lanes for a cacheable read.
For an inhibited read only selected lanes contain valid data.

For each i = 0…10, Yi = MUX ? A(2+i) : A(13+i). U114–116 each
take four consecutive channels in the same pin order, leaving the
last unused. U117 and U118 continuously buffer Yi to MAi at the
[SIMM contacts](simm.md#address-wiring-and-capacity). The 244 input
and output pin pairs are 2/18, 4/16, 6/14, 8/12, 11/9, 13/7, 15/5
and 17/3. Never parallel driver outputs.

### Strobes, data and termination

```text
NRASi# = !(ROW & B(i mod 2))           U119.3,6,8,11 for i=0..3
NCASi# = !(COL & Li)                   U120.3,6,8,11 for i=0..3
RASi#  = NRASi# & REF_R#               U127.3,6,8,11
CASi#  = NCASi# & REF_C#               U128.3,6,8,11
WE#    = !(WW & W)                     U109.6 -> U106.10 -> U118.12
STOP   = DS# | !RESET#                 U106.12 -> U126.3
LIVE   = !(AS# | STOP)                 U107.1
ARM#   = !data_enabled                 U104.6, set data_enabled on Q2 rising
ACK#   = !acknowledged                 U104.8, set acknowledged on Q7 rising
OFF    = ARM# | DS#                    U126.6
OEi#   = OFF | AS#                     U125.3,6,8,11
DSACK1# = ACK# & 1                     U109.8
DSACK0# = ACK# & ACK8#                 U109.11
```

LIVE low clears both U104 halves asynchronously at pins 1 and 13.
Both D inputs and presets are high. Neither half can retrigger until
its next clock edge. A new request cannot revive an old ACK. Match the
two U109 output paths and loads. ACK8# is the [local controller's](local.md) active-low
8-bit response, held high during RAM and reset. The RAM response is
00 and idle is 11. Never wire push-pull responses together.

U121–124 cover D0–7 through D24–31 in increasing order. Pin 1 takes W
on U121–122 and W2 on U123–124. Pin 19 takes the corresponding OEi#. CPU bit n in a group is on pin
2 + (n mod 8), DQ(n+1) on pin 18 − (n mod 8). DIR high drives A to B.
OE# stays high through direction changes. Check idle and unselected
data inputs for floating levels and budget weak bias where needed.

## Calculations

Use the [part limits](parts.md#timing-at-the-module) and the RC25
column at both speeds. Let T be 62.5 or 40 ns. For margin calculations
charge the leading event the entire path delay and allow zero delay
for the trailing event. For upper limits reverse those choices.
Use 19 ns for the minimum high pulse. Require the shortest T ≥40 ns.
These are **conditional allocations** at 4.75–5.25 V and 0–70 °C.

| Path | Maximum allocation in ns |
| --- | --- |
| Address via select, loaded 244 and routing | 11 + 12 + 25 + 5 = 53 |
| RAS# via OR, NAND and AND | 11 + 9 + 9 + 9 + 5 = 43 |
| CAS# via inversion, NOR, NAND and AND | 11 + 8.5 + 8.5 + 9 + 9 + 5 = 51 |
| WE# via OR, AND, inverter and loaded 244 | 11 + 9 + 6.6 + 8.5 + 30 + 6 = 71.1 |
| Q2 launch to write data via U104 and two ORs | 11 + 9.2 + 9 + 5.8 + 16 + 5 = 56 |
| Q7 launch to both CPU ACK pins | 11 + 9.2 + 6.3 + 4 = 30.5 |

The last addend in each path covers interconnect and skew. Allow
8.5 ns inversion, four 12 ns mux stages, 8 ns interconnect and 5 ns
setup for the mask. Require Q0 and the captured bank outputs to
settle within 2 × 11 + 4 = 26 ns before the E1 row launch.
For the shift feedback allow 11 + 12 + 5 + 4 = 32 ns per clock.

Use the [TI switching tables](#sources-and-qualification-limits) at
50 pF with the SN74 limits covering 0–70 °C. For bipolar parts the
tables specify 500 Ω test loads. The heavily [loaded](timing.md#buffer-loading) U117–118 are ACT.
Confirm actual loads, threshold crossings and slew. Even 10 ns at 50 pF cannot
qualify **95 pF per MA and 127 pF on WE#** before adding wiring.
The [routed estimates](layout.md#trace-estimates) pass the 25 and 30 ns
budgets. Verify extracted delays and actual receiver transitions.

The 273 needs ≥6.5 ns high and low pulses, ≥6 ns clear, 2.5 ns
clear recovery, 5 ns data setup and 0 ns hold. The shift chain has
only 1 ns minimum clock-to-Q before accounting for clock skew. Check
that every capture clock arrives early enough. The F74 needs ≥4 ns
high and ≥5 ns low, ≥4 ns clear and 2 ns recovery. Its D inputs are
tied high. Verify the derived clock paths and reset sequencing.

### Loading

U107.1 drives two F74 clear inputs (2 × 1.8 mA low). Each F74 clock
and F08 input draws up to 0.6 mA low. ACK# drives two F08 inputs
(1.2 mA against a 20 mA sink). AS# and OFF each see four AS32 inputs
(2 mA at the specified 0.4 V test point). The CPU rates AS# at
5.3 mA and U126 at 8 mA. Include other loads and check the actual
low levels. The bipolar outputs guarantee at least 2.5 V high and
at most 0.5 V low at rated currents. Their receivers require ≥2.0 V
or ≤0.8 V. Allow for the extra AHCT input supply current at TTL levels.
The three bipolar packages add up to 16 + 12.9 + 26.6 = **55.5 mA**
using the largest listed static ICC tests. Budget switching separately.

At −8 mA the 245 guarantees ≥3.8 V against the SIMM's 2.4 V threshold.
At 8 mA it guarantees ≤0.44 V against 0.8 V, leaving 0.36 V low margin.
Keep each DQ load and CPU data load within the 245 test load or recheck
the timing. The [flash buffer](local.md#flash-and-local-outputs) isolates the
12 pF flash pins. Include its disabled outputs, the 20 pF CPU load,
local latch inputs, I/O, sockets, traces and probes on D24–31. Each RAS# has its
own gate to avoid combining two 32 pF loads.

### Data and release checks

- The write driver is valid by 2T + 56. CPU data precedes DS# by
  ≥5 ns and DS# is already low at grant. Early-write CAS# cannot fall
  before 5T. Even with the latest CAS#, data and column hold through
  the earliest strobe release at 8T + 19. Subtract 10 ns hold.
- Read data reaches the CPU by
  `max(T+43+60, 3T+53+30, 5T+51+15) + 9.5 + 3` ns. This precedes
  the earliest ACK, meeting EC 31. U109 has 1.7–6.3 ns falling delay.
  Allow 1 ns differential routing skew for 6.3 − 1.7 + 1 = 5.6 ns
  against EC 31A's 7 ns limit. Match both loads. ACK is asynchronous.
  Do not rely on recognition at the first falling edge. The second fall
  at 8T + 19 has ≥2 ns setup. Hold both until termination. Read data
  needs 2 ns setup at the fall one clock after recognition.
- Use EC 28, 29 and 29A from the first released strobe. The slow DS#
  path to ACK release takes 9 + 8.5 + 7.1 + 6.6 + 3 = 34.2 ns.
  From AS# to OFF allow 8.5 + 7.1 + 9 + 2 = 26.6 ns before a possible
  new AS# at 30 ns. These paths use the F74's **rising inverted output**
  on clear. From DS# to CPU high Z allow 9 + 5.8 + 16.5 + 3 = 34.3 ns.
- From AS# to CPU high Z budget **5.8 + 16.5 + 2 = 24.3 ns** via
  U125 and the 245s. EC 17 and 55 give ≥7 + 20 = 27 ns to a subsequent
  write drive. The separate SIMM bus may stay driven until 11T + 51 + 15.
  The next normal enable is no earlier than 24T. Keep refresh isolated too.

The original 0.5 ns turnaround estimate used 8 ns for U125. The AHCT32
only gives that limit at 15 pF. Using the same 50 pF conditions and
routing allowances for both candidates gives the following comparison.
Negative values fail. These four limits are independent of clock speed.

| Margin (ns) | All AHCT | Selected parts |
| --- | ---: | ---: |
| DSACK assertion skew | −2 | 1.4 |
| ACK release | −2.5 | 5.8 |
| OFF before new AS | −2.5 | 3.4 |
| Read to CPU write | −0.5 | 2.7 |

| Calculated margin (ns) | 16 MHz | 25 MHz |
| --- | ---: | ---: |
| Mask setup | 55.5 | 10.5 |
| Baseline column setup | 9.5 | -13 |
| Row hold / tRAD | 67 | 22 |
| Column setup | 72 | 27 |
| WE setup | 178.9 | 88.9 |
| Write data setup | 131.5 | 64 |
| Write data hold | 145.5 | 78 |
| Read data before ACK launch | 46.5 | 1.5 |
| Read setup at earliest sample | 126 | 58.5 |
| ACK assertion skew | 1.4 | 1.4 |
| ACK release | 5.8 | 5.8 |
| OFF before new AS | 3.4 | 3.4 |
| CPU bus release | 15.7 | 15.7 |
| Read to CPU write | 2.7 | 2.7 |
| RAS precharge | 542 | 317 |
| Shift feedback | 30.5 | 8 |

## Simulation

Run `make dram` for both edge traces and all static margins. Run
`python3 -m unittest discover -s tests -p test_dram.py -v` for the
pin checks. The settled logic model reads the pin list, samples the
registers together and propagates derived clocks. It agrees with the
[SIMM mapping model](simm.md#functional-model-and-tests) over 256 combinations of bank, offset, SIZ, direction,
CIOUT# and first or second fall recognition. Tests also cover all
address inputs, data paths, back-to-back grants, idle, reset and
independent strobe release.

The model assumes qualified GO. It does not execute CPU instructions,
store DRAM data or simulate propagation, transient hazards or
metastability. The standalone traces hold refresh inactive.
The [refresh tests](refresh.md#simulation) simulate both pin lists together. Reset can truncate strobes. Treat RAM as invalid and
repeat initialization. See [timing](timing.md) for reset ordering. Brownout
and clock integrity need physical checks.

## Bench checks — open

No board measurements exist. Hold the RP2354B in reset. After local
initialization and overlay removal, start at 16 MHz. Repeat at the
upper target only after timing review. Record actual load, temperature,
rail, clock and probe skew. Use a logic analyzer for sequencing and a
scope at the receiving pins for timing.

| Probe points and procedure | Pass limits |
| --- | --- |
| Probe CLK, GO, U101 Q0/Q1/Q3/Q5/Q7, U102 MUX, MA, RAS# and CAS#. Alternate rows and banks and then idle. | Match the drawings. At the SIMM require tRAD ≥15 ns, tRCD ≥20 ns, both address setups ≥0 ns and holds ≥10 ns. tRAS 60–10,000 ns, tCAS 15–10,000 ns, tRP ≥40 ns, tCP ≥10 ns, tRC ≥110 ns. No extra strobe. |
| Write alternating 00/FF and 55/AA bytes, words and longwords across both banks. Probe DS#, U121–124 DIR/OE#, WE#, all CAS# and the selected DQ at the module. | WE# and data valid ≥0 ns before and ≥10 ns after CAS# falls. WE# low ≥10 ns. DQ low ≤0.8 V, high ≥2.4 V. Only enabled bytes change. |
| Follow reads with immediate writes. Probe AS#, DS#, R/W, both DSACKs, U125 outputs and both sides of each 245. Use a calibrated high-Z load fixture to detect release. | Data setup ≥2 ns. DSACK assertion skew ≤7 ns. ACK and CPU-side drive persist through termination and release within 40 ns. CPU bus high Z before CPU drive, design target ≤24.3 ns from AS# high. SIMM floats ≤15 ns from first rising CAS# or RAS#. No overlap. |
| Issue a new request during recovery, then reset at each phase. Probe BUSY, GO, ARM#, ACK#, WE#, RAS# and CAS#. | No second GO before recovery. No old ACK or driver re-enable. Reset suppresses responses and memory strobes. Reinitialize before any RAM grant. |

## Sources and qualification limits

- Motorola [MC68030 UM][um] pp. 7-22–23, 7-27, 7-36 and 7-42.
  [MC68030EC/D Rev. 1][ec] pp. 6–9, specifications 9, 12–17, 23–31A,
  47A/B and 55, notes 2, 3 and 12. See [core parts](parts.md) for DC limits.
- Micron [MT16D832M-6, 1998][ram], unpaginated FPM AC table and
  notes 6–9, 13–19 and 21, [read][read] and [early write][write] diagrams.

### TI pin and timing references

Use the numbered PDF pages for the listed revisions. Check the package
option addenda for the exact order codes. All delays below are in ns.

| References | TI data sheet | Pin and timing pages | Limits used |
| --- | --- | --- | --- |
| U101–103 | [SN74AHCT273 SCLS375G][273] | 3, 5–6 | Clock to Q 1–9.8 rising, 1–11 falling. Clear ≤12.6. 45 MHz minimum guaranteed maximum frequency. |
| U104 | [SN74F74 SDFS046A][f74] | 2–1, 2–3 to 2–4 | Clock to inverted output falling ≤9.2, clear to inverted output rising ≤7.1. |
| U105, U110–116 | [SN74AHCT157 SCLS347L][157] | 3, 5 | Data ≤9.8, select and disable ≤12. |
| U106 | [SN74AHCT04 SCLS232R][04] | 3, 5 | Inversion ≤8.5. |
| U107 | [SN74AHCT02 SCLS262N][02] | 3, 5 | NOR ≤8.5. |
| U108, U126 | [SN74AHCT32 SCLS248O][32] | 3, 5 | OR ≤9. |
| U109 | [SN74F08 SDFS038A][f08] | 2–1 to 2–2 | AND 1.7–6.3 falling, 2.2–6.6 rising. |
| U117–118 | [SN74ACT244 SCAS517G][244] | 3–7 | Buffer 1.5–10 at 50 pF only. |
| U119–120 | [SN74AHCT00 SCLS229L][00] | 3, 6, 9 | NAND ≤9. |
| U121–124 | [SN74AHCT245 SCLS233S][245] | 3, 5–6, 9 | Data ≤9.5, enable ≤16, disable ≤16.5. |
| U125 | [SN74AS32 SDAS113B][as32] | 1, 3–4 | AS version, OR ≤5.8. |
| U127–128 | [SN74AHCT08 SCLS237P][08] | 3, 5–6 | Final strobe AND, 1–9. |

SCLS229L p. 3 Table 5-1 mislabels the types and descriptions for
channels 3 and 4. Use the pin names and numbers in Fig. 5-1 and the
gate function on p. 9. Outputs 3Y and 4Y are pins 8 and 11. The
original comparison uses [SN74AHCT74 SCLS263R][74] pp. 3, 5–6
(clear ≤13), [SN74AHCT08 SCLS237P][08] pp. 3–4, 6 (1–9) and the
AHCT32 above. Substituting these parts changes the margins.

[pins]: https://github.com/thomasdstewart/leo68k/blob/main/spec/dram.csv
[um]: ../datasheets/mc68030um-09-section-07-bus-operation.pdf
[ec]: ../datasheets/mc68030ec-05-ac-electrical-specifications-read-write.pdf
[ram]: ../datasheets/simm/mt16d832.htm
[read]: ../datasheets/simm/read_fpm.gif
[write]: ../datasheets/simm/early_write.gif
[273]: https://www.ti.com/lit/ds/symlink/sn74ahct273.pdf
[f74]: https://www.ti.com/lit/ds/symlink/sn74f74.pdf
[157]: https://www.ti.com/lit/ds/symlink/sn74ahct157.pdf
[04]: https://www.ti.com/lit/ds/symlink/sn74ahct04.pdf
[02]: https://www.ti.com/lit/ds/symlink/sn74ahct02.pdf
[32]: https://www.ti.com/lit/ds/symlink/sn74ahct32.pdf
[f08]: https://www.ti.com/lit/ds/symlink/sn74f08.pdf
[244]: https://www.ti.com/lit/ds/symlink/sn74act244.pdf
[00]: https://www.ti.com/lit/ds/symlink/sn74ahct00.pdf
[245]: https://www.ti.com/lit/ds/symlink/sn74ahct245.pdf
[as32]: https://www.ti.com/lit/ds/symlink/sn74as32.pdf
[74]: https://www.ti.com/lit/ds/symlink/sn74ahct74.pdf
[08]: https://www.ti.com/lit/ds/symlink/sn74ahct08.pdf
