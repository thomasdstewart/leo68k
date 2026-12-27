# Power and protection

**Step 14D · Revision C design complete. Fabrication remains on hold.**
Start at 16 MHz, JP2 fitted, JP1, JP3 and JP4 open. The external supply controls
MR# without depending on RP firmware, USB or the monitor. All limits
below apply with the interface fitted, even when U4 is absent.

## Key findings

- [Four indicators](board-review.md#four-indicators) now use the actual
  control and interface gates. No logic package moved. LED1 remains the
  independent CPU diagnostic. LED2 indicates VCC presence only.
- C27 changes to 10 µF. C26 feeds a separate feedback trace. D1–3 clamp
  J4 D−, D+ and VBUS to ground. All three are in the [parts list](../hardware/jlcpcb.csv).
- The calculated VCC demand including startup allowance is 4.682 A at
  16 MHz and 5.192 A at the 25 MHz stress corner. The latter leaves
  **108 mA** to the proposed limit. Do not power an unkeyed board.
- [Step 14G](#routed-distribution) widens AUX and bridges VCC across
  the 3V3 strip. Worst modelled AUX startup drop is 18.001 mV with
  the proposed 35 µm copper on all four layers.
- **Open before release.** Require evidence for each screened lot, the
  mating harness, sequencer and cooling. Obtain written fine-pitch,
  mask and stencil approval from JLCPCB. No supplier approval or
  physical performance is inferred from the KiCad checks.

## Regulator and reset

Use [RP2350 release 9 pp. 410–413, Figs. 25–28](../datasheets/rp2350-release-9.pdf),
the [component sources and corners](qualification.md#supply-components)
and [TPS3890 calculation](local.md#reset-calculations). Screen over
0–70 °C local ambient, actual hot part temperatures, bias, AC amplitude,
mounting, intended life and measurement uncertainty. Reject missing
evidence. The catalogue grades alone do not guarantee these limits.

| Item | Selection and acceptance |
| --- | --- |
| C27, U4.64 input | [CC0805KKX7R7BB106](https://jlcpcb.com/partdetail/C326595), 0805 X7R 16 V. 10 × 0.9 × 0.85 × 0.65 = 4.9725 µF if remaining retention ≥65%. Require ≥4.7 µF effective and ESR ≤50 mΩ at 3.25–3.465 V. |
| C26, U4.65 output sense | Select [C354262](https://jlcpcb.com/partdetail/C354262) after reflow to 4.00–5.35 µF over temperature and 1.05–1.16 V. Allow up to 5% further loss, giving ≥3.80 µF. Require 3.76–5.64 µF throughout, ESR ≤250 mΩ, ESL ≤6 nH. Exclude C41 from the local value. |
| L1 | [Abracon pp. 1, 4](../datasheets/abracon-aota-b201610s3r3.pdf), 2.64–3.96 µH initial. Require hot DCR ≤250 mΩ, guaranteed 30% saturation current ≥1.5 A and above measured peak. Keep winding ≤125 °C. Require a supplier minimum because the table labels 2.4 A as a maximum. |
| R1 and R2 | Select each to ≤200 ppm after reflow, ≤10 ppm/°C effective over 45 °C and ≤350 ppm further drift. Sum ≤1,000 ppm total per part. This gives falling ≥4.8166 V and rising ≤4.9763 V, conditional on sense bias. If unavailable, change grade and repeat the screen before release. |

### Layout and stencil

U4.64, C27, C26 and L1 are on the front. C27 and C26 share the
wide local return to U4.62 with one tie region to In1 at the paired
ground vias. C28 has its own return for the filtered AVREG input.
LX runs 6.914 mm from U4.63 to L1.1 with no via. The In1 exclusion
covers LX and extends under both L1 lands. Fit the dot at pad 2.
The U4.65 trace runs directly to C26.1. The 1V1 distribution now
leaves that capacitor on a separate 0.28 mm branch to a via and
0.25 mm inner track. Recheck impedance, current density, loop area
and coupling under load before release. These 0805 capacitors take more
space than the reference layout.

Use [U4 Fig. 150 p. 1327](../datasheets/rp2350-release-9.pdf),
[TPS3890 DSE pp. 24–26](https://www.ti.com/lit/ds/symlink/tps3890.pdf)
and [TPD1E05U06 DPY pp. 34–36](https://www.ti.com/lit/ds/symlink/tpd1e05u06.pdf).
Dimensions in mm. Zero nominal mask expansion and 1:1 paste on the
perimeter give the following design openings before process compensation.

| Part | Aperture and pitch | Nominal mask web |
| --- | --- | ---: |
| U4 | 0.22 × 0.78 on 0.40, nine 0.91 rounded windows on 1.13 centres over the 3.4 square exposed pad | 0.18 |
| U187 | 0.25 × 0.80 at pin 1, 0.25 × 0.70 elsewhere, R0.05 on 0.50 | 0.25 |
| D1–3 | 0.30 × 0.50, R0.05 on 0.70 | 0.40 |

Screen a 0.10 mm foil using aperture area divided by perimeter ×
thickness, with a project minimum of 0.66. Rounded apertures pass,
with about 61% nominal exposed-pad paste coverage. TI's DSE example
uses 0.125 mm, so confirm reduced volume at U187 or agree a step
stencil. Require non-mask-defined openings with registration within
the TI examples (0.05 DSE and 0.07 DPY), no encroachment and approval
for U4's 0.22 mm width below the [general limit](fabrication.md#3--qualify-footprints-and-power).
Inspect actual compensated plots, bridging, voids and paste transfer.

### USB hot plug

Use [TPD1E05U06DPYR](https://jlcpcb.com/partdetail/C436349),
[TI SLVSBO7O PDF pp. 3, 6–8, 12, 34–37](https://www.ti.com/lit/ds/symlink/tpd1e05u06.pdf).
Pad 1 connects to the exposed line, pad 2 to GND. All three are within
4 mm of the corresponding J4 pad centre. D1 and D2 sit on the connector
side of the 27 Ω resistors. Allow 0.42 pF typical per data line.
D3 sees VBUS ahead of U5. VBUS only drives the sense path and pull-down.
Keep the shell grounded. The 5.5 V standoff and 10 V clamp at 1 A
do not establish downstream transient safety. Check cable ringing,
ground bounce, powered-off leakage and return continuity before claiming
system ESD performance. Require the host to leave data idle until attach.

## Supply calculations

Run `make jlc-review`. `scripts/power.py` reads the exported XML and
routed loads to generate `power-budget.csv`. These are sizing scenarios.
Dynamic current, simultaneous switching and transient recovery still need
measurement. Include all four lights even if logic prevents that state.

- **VCC.** [CPU, flash programming and SIMM](parts.md#calculations) contribute
  1,631 mA. The 102 VCC logic packages add 942.70 mA static. Charge
  400 signal inputs including bidirectional pins at 1.5 mA each for
  TTL-level highs, including U204. Allow 0.16 mA static for U204
  ([TI SCHS166F p. 5](https://www.ti.com/lit/ds/symlink/cd74hc221.pdf)). Use 5 mA per package for internal switching and
  unmodelled activity. These are allowances. Add 50 mA for pull networks,
  supervisor and divider. Four 1 kΩ and three 4.7 kΩ paths at −1%,
  zero forward and sink drops give 24.60 mA including 18.17 mA new.
  Charge the 10,775.6 pF modelled load once per cycle at 5.25 V
  using I = CVf. At 25 MHz this adds 1,414 mA. Multiple transitions
  and internal dissipation can exceed this model.
- **AUX.** Allow 100 mA for X1, U2 and loaded branches. Compare
  [ASEDV pp. 1–2](../datasheets/abracon-asedv.pdf) and
  [CDCV304 p. 5](https://www.ti.com/lit/ds/symlink/cdcv304.pdf)
  at 37 mA under the 67 MHz, 3.6 V test.
- **3V3.** Allocate 600 mA for U4 including conversion, 25 mA per
  LVC package including U5, 600 mA radio, 250 mA card, 10 mA RTC,
  50 mA panel and 40 mA pulls and reserve. Require module vendors
  to confirm peak limits or resize the supply and connector.
- **Inrush.** Limit VCC to **0.08 V/ms** and AUX and 3V3 to 1 V/ms.
  [Flash service](management.md#rom-update) adds four ICs, 0.4 µF
  of local bypass, up to 10 mA more for programming and the U3 data
  and control pin loads. The former 0.70 V/ms rate gives 165.94 mA
  extra and exceeds the 5.3 A stress ceiling by about 39 mA. The slower
  slope needs at least 62.5 ms to reach 5 V before pauses. Verify slow
  ramp behaviour of all parts and interlocks before applying power.
  Keep the existing clock plateau. Add I = C × dV/dt to the
  full running load. Take 1.5 times fitted capacitance including
  AVREG and DVDD on 3V3, plus up to 20 µF on VCC and 100 µF on 3V3
  for removable loads. Qualify actual module capacitance and startup.

| Rail | Local µF | Run mA at 16 / 25 MHz | Extra mA | Hard ceiling mA |
| --- | ---: | ---: | ---: | ---: |
| VCC | 144.7 | 4,663 / 5,173 | 18.96 | 5,300 |
| AUX | 11.2 | 100 / 100 | 16.8 | 200 |
| 3V3 | 106.3 | 1,700 / 1,700 | 259.45 | 2,200 |

Static currents in mA per package use the larger test corner in the
[pinned TI PDFs](../datasheets/README.md#texas-instruments). AS00 17.4
p. 4, AS02 20.1, AS08 24, AS10 13, AS27 17.1 and AS32 26.6 p. 3.
F08 12.9, F21 7.3, F260 9.5 and F30 4 p. 2. F112 19, F521 32,
F74 16 and F86 28 p. 3. F161A 55 p. 6 and LS07 45 p. 5.
Allow 30 for ABT273 p. 3, 0.08 for ACT244 p. 6 and 0.04 for
AHCT pp. 5–6 at rail inputs. The incremental current tests use
one input at a specified voltage. Verify aggregate current in circuit.

### Harness and thermal limits

Use the [J1 pinout](schematic.md#power-and-clock) and the captive key
in `hardware/J1-guide.scad`. Render the guide with OpenSCAD and the
mating GO gauge with `-D 'part="plug"'`. Locate the fixture at X151.27,
Y8.08 on the [board drawing](mechanical.md#harness-and-enclosure).
Capture the guide in the chassis before installing the harness. Its
7.9 × 15.5 opening surround extends to Z11.5. Require posts below Z9,
a 5.5 × 13.1 keyed receptacle overmould and a northwest rib extending
to X−3.4 relative to centre. Allow ≤0.10 mm combined error per face
within the 0.15 mm nominal clearance. Require engagement before any
contact, strain relief and cable exit by Z25. A bare PM254 can bypass
this design. Supply only the captive assembly and inhibit power unless
the latch and continuity checks pass.

Use short matched leads, ≤5 mΩ per leg including termination, plus
[≤20 mΩ per contact](mechanical.md#harness-and-enclosure) hot. Enforce
45–55% VCC sharing, ≤2.915 A each against 3 A, and ≤1.75 A per return
on five returns. Monitor each lead for loss or imbalance. Include
limiter tolerance inside the ceilings. Allocate 20 mV distribution
loss and 10 mV ripple/overshoot. With VCC 5.190 ±0.025, AUX 3.350
±0.025 and 3V3 3.430 ±0.015 V at source, subtract 25 mΩ × (worst
outgoing + return current) and 30 mV. Calculated floors at the loads
are 5.018, 3.246 and 3.286 V respectively. Verify all loads including
the far SIMM, R35 and oscillator. Use board sensing with independent
overvoltage protection if the allocation fails.

Budget 5.25 × 5.3 + 3.465 × 2.4 = 36.14 W including the loads.
Design the enclosure and airflow for ≥37 W continuous. A VCC contact
at 2.915 A and 20 mΩ dissipates 170 mW. Target ≤20 °C contact rise,
≤70 °C local ambient and ≥15 °C junction margin to each absolute
maximum within all operating ratings. Derate ambient or add forced
air if necessary. Check the [U145 estimate](board-review.md#electrical-estimates).

### Routed distribution

**Calculation.** The old J1.7 to X1.4 feed alone dropped 34.0 mV
at 100 mA and 70 °C. Step 14G widens the main feed past C8. The
remaining 0.10 mm sections serve the TP4 branch. Trace each connected
segment from J1.7 and sum ρL/(wt) for 35 µm copper, 1.72 × 10⁻⁸ Ω m
at 20 °C and 0.00393/°C. At 70 °C the 78.45 mm path to X1.4 gives
72.01 mΩ. The 97.20 mm route to U2.6 gives 109.39 mΩ including two
1.6 mm barrels with assumed 0.15 mm diameter and 20 µm plating.
Charge each local return for 1 mm of 0.25 mm track and a full barrel.

The VCC feed from J1.1 now crosses the 3V3 strip on the back. A 7 mm
wide bridge at X 194 links two rows of seven vias at Y 65 and 76.8.
This supplies the lower pour without sending all its current around
the strip. The KiCad stack calls for **35 µm on all four layers**.
Do not substitute thinner inner copper without repeating this analysis.

**DC simulation.** `scripts/distribution.py` solves the filled planes
at 70 °C on two square grids. Each cell has four neighbours and uses
sheet resistance. Rasterise clearances at four times the grid density
and retain cells with at least half copper. Use equipotential J1 contacts
within 0.7 mm, two equipotential bridge rows, 0.15 mm via depth to In2
and the actual feed widths. Check current balance at the inlets.

Apply 5.3 A on VCC with 548 mA at U1, 1.048 A at J2, 35 mA at U3
and the balance shared by logic. Apply 2.2 A on 3V3 with 600 mA at J6,
250 mA at J5, 10 mA at J7, 25 mA per other logic package and the
remainder at U4. Divide loads equally among each package's supply pins
and among its returns. Add 116.8 mA at the U2 return in both cases.
For each AUX endpoint charge the entire run or startup current to that
feed and local return, then add its simulated ground shift.

| Cells/mm | Worst GND / VCC / 3V3 sheet drop, mV | X1 run / start, mV | U2 run / start, mV |
| ---: | ---: | ---: | ---: |
| 4 | 5.335 / 12.850 / 8.561 | 12.12 / 13.43 | 16.06 / 18.00 |
| 6 | 5.268 / 12.707 / 8.447 | 12.07 / 13.38 | 16.01 / 17.95 |

AUX has about 2 mV spare against 20 mV. Adding the largest supply
and ground drops across both grids gives 18.18 mV for VCC and 13.90 mV
for 3V3 before local connections. Verify the remaining 1.82 mV on VCC
with actual contact sharing and escape geometry. Combined sheet loss is about
105 mW. Treat this as a sensitivity check. Grid spacing can erase
narrow paths. The solver projects pins onto the nearest connected cell
(see `snap_mm` in `plane-dc.csv`) and omits same-net drill voids,
VCC and 3V3 local tracks and barrels, joints, transients, copper
tolerance and self-heating. Check these separately before accepting
any rail floor. Require 3.135–3.465 V at X1 and U2.

`make jlc-review` reconstructs holes in each filled KiCad polygon, then
insets all edges by half the trial width with rounded corners and 5 µm
arc error. Count via centres in a surviving region containing at least
one J1 pad centre of that rail. This tests the pour alone, ignoring
outer tracks, holes in the pads themselves and parallel narrow paths.
It estimates neither current capacity nor voltage drop.

| Plane | Vias | 0.20 mm path | 0.50 mm path |
| --- | ---: | ---: | ---: |
| In1 GND | 480 | 480 | 443 |
| In2 VCC | 345 | 333 | 266 |
| In2 3V3 | 43 | 42 | 37 |

Widening the 3V3 entry around J1.6 to Y 56.53–59.63 mm restored
37 connections at the wider threshold from zero. The six remaining
exceptions are the U189 pair and four taps near U4. U189's second via
uses the 0.20 mm wide front link. Check the narrow VCC taps, the
3V3 entry at 2.2 A, both VCC contacts at 5.3 A combined and the
return at every load with the proposed 35 µm inner copper.
For U4, C27.1 to U4.64 and C27.2 to U4.62 each span 2.22 mm
centre to centre. Inspect the local return at (228.15, 170.66)
and (228.15, 171.16) and the separate sense path to C26. Those
distances and the [regulator layout](#layout-and-stencil) checks
cannot determine bypass loop inductance.

## Clock and interlock

Use [MC68030 EC pp. 5, 10 and UM pp. 7-103, 13-1](parts.md#clock-and-reset)
and the [clock sources](qualification.md#clock-and-crystal). Allocate
±0.10 ns peak period variation and ±0.50 ns further phase distortion
through U2 and routing. Apply duty to the shortened or extended period
then subtract or add the phase allowance. Check skew separately.

| Source requirement | Period ns | Shortest / longest phase ns |
| --- | ---: | ---: |
| Fitted 16 MHz ±30 ppm, 45–55% | 62.398–62.602 | 27.579 / 34.931 |
| Future 24.9 MHz ±50 ppm, 49–51% | 40.059–40.263 | 19.129 / 21.034 |

Reject 25 MHz nominal and a 45% phase at 24.9 MHz. The upper target
has only 59 ps period margin. It needs a qualified source and receiver
measurements. RMS jitter alone cannot meet this evidence requirement.

1. Use a separately powered external sequencer with a normally asserted
   open-drain MR# on J1.9, current limiting, reverse blocking and rail
   monitors. Check key, wiring and discharge before enabling outputs.
2. Hold VCC at 4.0 ±0.1 V and start AUX. Require valid clock by 10 ms
   after AUX enters tolerance and wait ≥12 ms before advancing. Sense
   the actual clock with a high-impedance fixture at TP21 and verify
   the other receivers independently. Never cross 4.75 V without clock.
3. Finish VCC, then enable 3V3. Require all rails and clock valid for
   ≥100 µs before releasing MR#. U187 and the reset chain follow.
4. On loss of any permit assert MR# and latch off. On controlled shutdown
   or early undervoltage warning, maintain energy for reset and bus
   isolation, remove 3V3, lower VCC to the plateau, stop AUX, then
   remove VCC. Follow the [discharge limits](schematic.md#power-and-clock).
   Require a fresh cold start. Qualify hold-up time and fault energy
   before relying on this sequence during abrupt supply loss.

## Simulation

`make check` exercises the sampled startup contract in `sim/sequencer.py`,
including early VCC, missing clock, premature 3V3, rail loss and a latched
fault. The model accepts a qualified 100 µs hold and rejects release at
99 µs. It models neither analog droop nor the external controller hardware.
Tests also flag insufficient VCC reserve at 1 V/ms and reject a 2 V/ms VCC ramp at the stress corner and out-of-range
synthetic lots. [Indicator tests](board-review.md#verification) use the
same gate lists as the CPU. No monitor or ROM changes are required.

## Bench checks — open

No measurements exist. Record board, parts, ambient, loads, captures and
probe capacitance. Start on dummy loads and repeat on the assembled board.

| Procedure and probe points | Pass limits |
| --- | --- |
| Power off, gauge J1 both ways and shifted. Ring out each contact. Exercise latch, missing return and reversed cable on a protected fixture. | Only keyed alignment can make contact. Any missing permit keeps supplies off and J1.9 asserted. |
| Scope J1.9, TP2–4, TP21–24, U1.E1, TP8/10/11 and U4.61 through ramps, interrupted starts and shutdown. Inject clock loss and undervoltage. | Sequence above, clock before 4.75 V, 40–80 ns period, 19–61 ns phases, ≤4 ns edges and ≤0.5 ns skew. Fault latches, no bus drive after isolation. Repeat [independent boot](bringup.md#bench-checks--open). |
| Load each rail through startup and worst coincident activity including radio TX, SD writes and all LED branches. Measure each J1 lead, U1.C6/C5, SIMM, X1.4 and R35. Thermal soak to equilibrium. | Meet rail, current, sharing, ripple and temperature limits above. Repeat [biased impedance, L1 current, DVDD and supervisor checks](qualification.md#bench-checks--open). |
| Kelvin measure J1.7 to X1.4 and U2.2/.6, including local return to the J1 grounds. Ramp AUX at 116.8 mA and repeat at 100 mA after thermal soak with VCC and 3V3 simultaneously loaded. Probe TP4 for comparison. | Total distribution drop ≤20 mV under the current allocation, 3.135–3.465 V at each load throughout operation and valid startup. |
| Inspect U4, U187, D1–3 with paste inspection, microscope and X-ray. Verify L1 mark, continuity and feedback at C26. | Approved openings and transfer limits, all joints continuous, no bridges, exposed pad bonded within agreed void limit. Keep open until supplier defines acceptance. |
| Cycle J4 with each power state. Probe J4.1–3, U5.2, GP47, 3V3 and the USB pins. On a qualified fixture apply both polarities to the shell, target ±8 kV contact and ±15 kV air at the enclosure. | No off-rail powering, unintended reset, damage or latch-up. U5 input within ratings on hot plug, GP47 ≤0.8 V absent and ≥2.0 V present when powered. Re-enumerate and transfer without errors after each test. |
