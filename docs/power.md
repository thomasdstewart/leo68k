# Board power

**Fabrication remains on hold.** The [USB-C supply](usb-power.md) makes
three rails at the north edge. This page covers the rest of the board:
how much current each rail carries, the copper that distributes it, the
RP2354B's own regulator, reset supervision, the clock limits and the
protection on the data port. All limits apply with the interface fitted,
even when U4 is absent. Start at 16 MHz, JP2 fitted, JP1, JP3 and JP4 open.

| Rail | Source | Probe | Limits in operation | Feeds |
| --- | --- | --- | --- | --- |
| VCC | U302 | TP2 | 4.75–5.25 V | CPU, SIMM, flash, northbridge, indicators, U303 and U306 |
| AUX | U303 | TP4 | 3.135–3.465 V | X1, U2, U6 and the U304 clock detector |
| 3V3 | U306 | TP3 | 3.25–3.465 V at R35 | U4, LVC interface, radio, card, RTC and panel |
| AVREG | 3V3 through R35 | U4.61 | 3.135–3.63 V | U4 regulator analogue supply |
| 1V1 (DVDD) | U4 regulator and L1 | TP104 | 1.05–1.16 V | U4 core |

## Key findings

- The calculated VCC demand including startup allowance is 4.713 A at
  16 MHz and 5.225 A at the 25 MHz stress corner. The latter leaves
  **75 mA** to the proposed limit.
- The [AUX branch model](#routed-distribution) gives 19.596 mV maximum
  against 20 mV. Verify the current assumptions and local bypass transients.
- C27 is 10 µF. C26 feeds a separate feedback trace. D1–3 clamp
  J4 D−, D+ and VBUS to ground. All three are in the [parts list](../hardware/jlcpcb.csv).
- LED1 is the independent CPU diagnostic. LED2 indicates VCC presence
  only. See the [four indicators](board-review.md#four-indicators).
- **Open before release.** Require evidence for each screened lot and
  cooling. Obtain written fine-pitch, mask and stencil approval from
  JLCPCB. No supplier approval or physical performance is inferred from
  the KiCad checks.

## Supply calculations

Run `make jlc-review`. `scripts/power.py` reads the exported XML and
routed loads to generate `power-budget.csv`. These are sizing scenarios.
Dynamic current, simultaneous switching and transient recovery still need
measurement. Include all four lights even if logic prevents that state.
These are the loads on each rail. Add U303 and U306 when [sizing
U302](usb-power.md#power-budget).

- **VCC.** [CPU, flash programming and SIMM](parts.md#calculations) contribute
  1,631 mA. The 102 VCC logic packages add 942.70 mA static. Charge
  400 signal inputs including bidirectional pins at 1.5 mA each for
  TTL-level highs, including U204. Allow 0.16 mA static for U204
  ([TI SCHS166F p. 5](https://www.ti.com/lit/ds/symlink/cd74hc221.pdf)). Use 5 mA per package for internal switching and
  unmodelled activity. These are allowances. Add 50 mA for pull networks,
  supervisor and divider. Four 1 kΩ and three 4.7 kΩ paths at −1%,
  zero forward and sink drops give 24.60 mA, of which LED2–4 take 18.17 mA.
  Charge the 10,775.8 pF modelled load once per cycle at 5.25 V
  using I = CVf. At 25 MHz this adds 1,414 mA. Multiple transitions
  and internal dissipation can exceed this model.
- **AUX.** Allow 100 mA for X1, U2, U6 and loaded branches. Compare
  [ASEDV pp. 1–2](../datasheets/abracon-asedv.pdf) and
  [CDCV304 p. 5](https://www.ti.com/lit/ds/symlink/cdcv304.pdf)
  at 37 mA under the 67 MHz, 3.6 V test.
- **3V3.** Allocate 600 mA for U4 including conversion, 25 mA per
  LVC package including U5, 600 mA radio, 250 mA card, 10 mA RTC,
  50 mA panel and 40 mA pulls and reserve. Require module vendors
  to confirm peak limits or resize the supply.
- **Inrush.** Budget 0.026 V/ms on VCC, rounded up from the [0.0257 V/ms
  soft start](usb-power.md#startup-clock-and-reset), 1 V/ms on AUX
  and 0.8 V/ms on 3V3. The VCC rate needs C305 to retain 15–26 µF. At 0.08 V/ms the
  1,158 µF on VCC would push the 25 MHz startup total 19.6 mA over the
  5.3 A limit. Verify slow ramp behaviour of all parts and interlocks
  before applying power. Add I = C × dV/dt to the full running load. Take
  1.5 times fitted capacitance including AVREG and DVDD on 3V3, plus up
  to 20 µF on VCC and 100 µF on 3V3 for removable loads. Qualify actual
  module capacitance and startup.

| Rail | Local µF | Run mA at 16 / 25 MHz | Startup extra mA | Limit mA | Spare mA at 16 / 25 MHz |
| --- | ---: | ---: | ---: | ---: | ---: |
| VCC | 1,158.1 | 4,668 / 5,179 | 45.7 | 5,300 | 587 / 75 |
| AUX | 12.4 | 100 / 100 | 18.6 | 200 | 81 / 81 |
| 3V3 | 172.3 | 1,700 / 1,700 | 286.8 | 2,200 | 213 / 213 |

Static currents in mA per package use the larger test corner in the
[pinned TI PDFs](../datasheets/README.md#texas-instruments). AS00 17.4
p. 4, AS02 20.1, AS08 24, AS10 13, AS27 17.1 and AS32 26.6 p. 3.
F08 12.9, F21 7.3, F260 9.5 and F30 4 p. 2. F112 19, F521 32,
F74 16 and F86 28 p. 3. F161A 55 p. 6 and LS07 45 p. 5.
Allow 30 for ABT273 p. 3, 0.08 for ACT244 p. 6 and 0.04 for
AHCT pp. 5–6 at rail inputs. The incremental current tests use
one input at a specified voltage. Verify aggregate current in circuit.

### Thermal limits

At the rail upper limits the startup totals come to 32.02 W at 16 MHz and
34.69 W at 25 MHz. Budget the full allocation, 5.25 × 5.3 + 3.465 × 2.4
= 36.14 W including the loads. Allow at least 45 W of enclosure heat
removal once [converter losses](usb-power.md#energy-and-heat) are included.
Keep local air at or below 40 °C with forced cooling. Stay below
115 °C junction temperature and retain at least 15 °C to each absolute
maximum within all operating ratings. Check the [U145 estimate](board-review.md#electrical-estimates).

## Routed distribution

Coordinates in this section are KiCad mm.

**AUX feed.** The clock feed starts at U303.5. A 2.9 mm wide back run
and a front shortcut branch before J1, which is only a test tap. Trace
each connected segment and sum ρL/(wt) for 35 µm copper, 1.72 × 10⁻⁸ Ω m
at 20 °C and 0.00393/°C. At 70 °C use `scripts.distribution.aux_paths` to trace from U303.5,
including the via along the U6 branch. Model a 1.6 mm barrel with
0.15 mm bore and 20 µm plating. Charge each local return for four
squares plus one barrel and reserve 5 mV for common ground.

| Destination | Feed mm | Feed mΩ | Conservative startup drop, mV |
| --- | ---: | ---: | ---: |
| X1.4 | 112.11 | 111.37 | 18.90 |
| U2.6 | 131.55 | 171.70 | 26.06 |
| U6.6 | 124.90 | 152.72 | 23.81 |

This control puts 118.6 mA through each path separately, including
capacitors that charge before the feed reaches X1. Keep it to detect
changes. For the branch calculation follow the actual AUX tracks to
each load and sum downstream currents before computing each shared
segment drop. Use 37 mA per buffer as a design allocation, based on the
[67 MHz fixture](#supply-calculations), and assign all remaining 26 mA
to X1 even though U304 is near the regulator. The fixture uses different
loads. It cannot guarantee this split on the board.

At 1 V/ms and 1.5 times fitted capacitance, 10 µF C3 and 1 µF C6
draw 16.5 mA at their own branch, 0.1 µF each at C8, C9 and C70
draw another 0.45 mA. Conservatively charge C316 and C317's 1.65 mA
at X1. Include 1 mm of 0.25 mm copper plus a full barrel per local
return. The U2, U6 and X1 ground routes to the first via are about
0.44, 0.57 and 0.70 mm respectively. Reserve the entire startup return
in the sheet model even for the steady cases, assigning 37.15 mA at
each buffer and 44.3 mA at X1. Use the inlet as the reference without
credit for U303 ground rise.

C70 sits between the two VDD feeds. C9 is on the OE side of the
network. Do not count it as an independent short VDD loop. Check
both pin 6 voltages relative to their own pin 4 during switching.
The DC calculation cannot resolve inductive noise or prove startup.

**Switching calculation.** Sum the highest integrated absolute output
lead charge of each pin during a 14 ns edge, even across different
corners. The [return sweeps](clock-pairs.md#return-path-sensitivity)
give up to 387 pC for U2 and 385 pC for U6, rounded up. Supplying
772 pC solely from an ideal 100 nF C70 would cost 7.72 mV, or 15.44 mV
at half capacitance. AUX has 95.5 mV static low-side reserve with the
full 20 mV path allowance. This tests capacitance alone. Output charge
excludes internal buffer current, and loop inductance can dominate
during the edge. Keep C70 and the 37 mA allocations pending verification.
After delivery probe U2.6 to U2.4 and U6.6 to U6.4 simultaneously at
startup and under continuous 16 MHz traffic. Record current and both
rail extrema, including ripple. Require 3.135–3.465 V in operation
and check each buffer's average draw against 37 mA. Check output pulses
separately against [confirmed limits](clock-pairs.md#output-current).

**VCC bridge.** VCC crosses the 3V3 strip on the back. A 7 mm
wide bridge at X 194 links two rows of seven vias at Y 55 and 66.8.
This supplies the lower pour without sending all its current around
the strip. The KiCad stack calls for **35 µm on all four layers**.
Do not substitute thinner inner copper without repeating this analysis.

### DC simulation

Run `python3 -m scripts.distribution` after the KiCad exports. Solve
the four VCC outlines separately in one resistor network. Track endpoints
and widths on the board identify three interconnections. Include both
barrels on each path and omit parallel surface shortcuts. The model
rejects missing segments and disconnected polygons.

| Link via centres in KiCad mm | Layer | Hot mΩ |
| --- | --- | ---: |
| (158.8, 106) to (161.2, 106.6) | F.Cu | 12.562 |
| (167.2, 107.4) to (168, 105.6) | B.Cu | 5.668 |
| (175.9, 112.1) to (177.2, 110.7) | B.Cu | 19.435 |

Keep fractional copper coverage at 8× sampling per axis and use the
harmonic mean of neighbouring fractions for conductance. A binary
half-cell threshold broke narrow pours and could join separate ones.
Load VCC with 5.3 A locally plus 0.120 A at U303 and 1.830 A at
U306. Stress 3V3 at 2.2 A and return the full downstream currents
to the common ground inlets. This intentionally stresses the return
without credit for local conversion. Check current balance within 1 µA.

| Cells/mm | Worst VCC mV | Worst 3V3 mV | Worst GND mV | AUX X1 / U2 / U6 at startup, mV |
| ---: | ---: | ---: | ---: | --- |
| 4 | 9.109 | 5.268 | 4.803 | 15.596 / 19.594 / 18.805 |
| 6 | 10.495 | 5.353 | 4.807 | 15.595 / 19.596 / 18.807 |

All 18 AUX cases pass, including 100, 116.8 and 118.6 mA at both
resolutions. U2 leaves just **0.404 mV** to the DC allocation.
The 20 mV allocation itself leaves 95.5 mV to 3.135 V at −1.5%
regulation. Retain it for bench comparison. Adding independent sheet
maxima uses about 15.31 mV of the VCC 80 mV and 10.17 mV of the
3V3 20 mV [fault-path allocations](usb-power.md#voltage-limits).
The VCC maximum at U101 moves 1.39 mV with resolution. Treat these as
sensitivity estimates. Sub-cell slots, finished thickness, sharing
between pins, contact resistance, surface escapes and converter loops
remain uncertain. The largest supply pad to mesh projection is 2.23 mm
at U150, followed by 1.08 mm at U189.

**Local trace calculation.** Follow the copper to the via rather than
using the straight-line mesh projection as a trace length. At 70 °C
use 0.588 mΩ per square and 3.50 mΩ per full barrel. Round the number
of squares up including the local ground escape.

| Load | Route checked, KiCad mm | Squares / barrels | Current | Additional drop |
| --- | --- | ---: | ---: | ---: |
| U150 | Pin 14 via (146, 146.2), pin 7 via (152.5, 134.7). Charge one 0.10 mm feed, no parallel path credit | 53 / 2 | 35.622 mA | 1.36 mV |
| U189 | Pin 20 through (136.8, 65.6) and the 1.43 × 0.20 front link to (136.8, 64.17), pin 10 via (143, 71.7). Allow an extra barrel | 16 / 4 | 25 mA | 0.59 mV |
| U101 | Pin 20 via (167.9, 100.6), pin 10 via (161.1, 93.6) | 8 / 2 | 35.622 mA | 0.42 mV |

These local estimates fit within the remaining path allocations for
the model currents. A shared track carrying another load, contact drop
or switching transients need separate allowance.

See `build/verification/plane-dc.csv` and `aux.csv`. The candidate
calculation still relies on screened converters, 750/110 µF effective
and isolation within 1 µs. It leaves 72.00/2.74 mV on VCC/3V3.
The [thermal calculation](usb-power.md) gives U302 about 110.54 °C
under the specified cooling assumption. Require evidence for the
component limits and cooling. Measurements remain open.

### Plane necks

`make jlc-review` reconstructs holes in each filled KiCad polygon, then
insets all edges by half the trial width with rounded corners and 5 µm
arc error. Count via centres in a surviving region containing at least
one source via of that rail. This tests the pour alone, ignoring
outer tracks, holes in the pads themselves and parallel narrow paths.
It estimates neither current capacity nor voltage drop.

| Plane | Vias | 0.20 mm path | 0.50 mm path |
| --- | ---: | ---: | ---: |
| In1 GND | 584 | 584 | 549 |
| In2 VCC | 372 | 341 | 270 |
| In2 3V3 | 52 | 51 | 46 |
| In2 IN20 | 22 | 22 | 22 |
| In2 PD20 | 16 | 16 | 12 |

At the wider threshold the six 3V3 exceptions are the U189 pair and four
taps near U4. U189's second via uses the 0.20 mm wide front link. The four
PD20 exceptions are the vias at U301's input. Check the narrow VCC taps,
the 3V3 feed at 2.2 A, the VCC feed at 5.3 A and the return at every load
with the proposed 35 µm inner copper.
For U4, C27.1 to U4.64 and C27.2 to U4.62 each span 2.22 mm
centre to centre. Inspect the local return at (228.15, 160.66)
and (228.15, 161.16) and the separate sense path to C26. Those
distances and the [regulator layout](#layout-and-stencil) checks
cannot determine bypass loop inductance.

## Regulator and reset

U4 makes its own 1V1 core supply from 3V3. U187 supervises VCC.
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
The U4.65 trace runs directly to C26.1. The 1V1 distribution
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

## USB hot plug

This is the data port, J4. See [inlet protection](usb-power.md#inlet-protection) for J9.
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

## Clock limits

Use [MC68030 EC pp. 5, 10 and UM pp. 7-103, 13-1](parts.md#clock-and-reset)
and the [clock sources](qualification.md#clock-and-crystal). Allocate
±0.10 ns peak period variation and ±0.50 ns further phase distortion
through U2, U6 and routing. Apply duty to the shortened or extended period
then subtract or add the phase allowance. Check skew separately.

| Source requirement | Period ns | Shortest / longest phase ns |
| --- | ---: | ---: |
| Fitted 16 MHz ±30 ppm, 45–55% | 62.398–62.602 | 27.579 / 34.931 |
| Future 24.9 MHz ±50 ppm, 49–51% | 40.059–40.263 | 19.129 / 21.034 |

Reject 25 MHz nominal and a 45% phase at 24.9 MHz. The upper target
has only 59 ps period margin. It needs a qualified source and receiver
measurements. RMS jitter alone cannot meet this evidence requirement.

The [startup sequence](usb-power.md#startup-clock-and-reset) brings AUX
and the clock up before VCC reaches 4.75 V, then enables 3V3 and releases
MR#. U187 holds reset for at least 7.74 ms more, which covers the 100 µs and
520 clocks that the flash and CPU need. See the [reset
calculations](local.md#reset-calculations). Verify the clock at every
receiver, not just at TP21. Nothing stores energy for an ordered
stop, so qualify reset and bus isolation during abrupt supply loss.

## Simulation

`make check` reads the exported netlist and routed loads for both clock
rates. It checks the spare current on each rail, flags insufficient VCC
reserve at 0.08 V/ms and rejects out-of-range synthetic lots and clock
sources. [Indicator tests](board-review.md#verification) use the
same gate lists as the CPU. None of these tests models analogue droop.

## Bench checks — open

No measurements exist. Record board, parts, ambient, loads, captures and
probe capacitance. Pass the [supply checks](usb-power.md#bench-checks--open)
on dummy loads first and repeat on the assembled board.

| Procedure and probe points | Pass limits |
| --- | --- |
| Scope TP2–4, TP7, TP8, TP10, TP11, TP21–24, U1.E1 and U4.61 through ramps, interrupted starts and unplugging. Inject clock loss and undervoltage. | [Startup sequence](usb-power.md#startup-clock-and-reset) in order, clock before 4.75 V, 40–80 ns period, 19–61 ns phases, ≤4 ns edges and positive [signed clock margins](clock-pairs.md#short-paths). No bus drive after isolation. Repeat [independent boot](bringup.md#bench-checks--open). |
| Load each rail through startup and worst coincident activity including radio TX, SD writes and all LED branches. Measure the U302 and U306 outputs, U1.C6/C5, SIMM, X1.4 and R35. Thermal soak to equilibrium. | Meet rail, current, ripple and temperature limits above. Repeat [biased impedance, L1 current, DVDD and supervisor checks](qualification.md#bench-checks--open). |
| At hot simultaneous load, compare U302 output to U150.14/.7 and U101.20/.10, and U306 output to U189.20/.10. Measure differential supply and local return together. | ≤80 mV total VCC path and ≤20 mV total 3V3 path. Keep each rail within its operating range. |
| Kelvin measure U303.5 to X1.4, U2.2/.6 and U6.2/.6 including the local returns. Ramp AUX at 118.6 mA and repeat at 100 mA after thermal soak with VCC and 3V3 simultaneously loaded. Probe TP4 and J1.7 for comparison. | Total distribution drop ≤20 mV under the current allocation, 3.135–3.465 V at each load throughout operation and valid startup. |
| Inspect U4, U187, D1–3 with paste inspection, microscope and X-ray. Verify L1 mark, continuity and feedback at C26. | Approved openings and transfer limits, all joints continuous, no bridges, exposed pad bonded within agreed void limit. Keep open until supplier defines acceptance. |
| Cycle J4 with each power state. Probe J4 VBUS and both data lines, U5.2, GP47, 3V3 and the USB pins. On a qualified fixture apply both polarities to the shell, target ±8 kV contact and ±15 kV air at the enclosure. | No off-rail powering, unintended reset, damage or latch-up. U5 input within ratings on hot plug, GP47 ≤0.8 V absent and ≥2.0 V present when powered. Re-enumerate and transfer without errors after each test. |
