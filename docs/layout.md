# Board layout

**Engineering hold. Do not order, populate or energise.** The board
measures 204 × 155 mm and uses four copper layers. KiCad 9.0.2 finds zero
ERC messages, open connections, parity issues and DRC violations after
refill. See the [release checklist](fabrication.md) for the remaining
mechanical, sourcing, process and electrical checks.

The [copper plots](../hardware/leo68k-board.pdf) run front, ground, power,
back, all viewed from above. The [assembly drawing](../hardware/leo68k-assembly.pdf)
shows each face from outside. Positions on this page are mm from the
northwest board corner, X east and Y south, unless marked KiCad. That
corner is at (60, 20) in KiCad page coordinates.

## Key findings

- The [original load model](#trace-estimates) leaves only 0.029 pF on
  CLK.3. The [nonlinear review](electrical-review.md) predicts up to
  three clock crossings and seven loads over their budgets. The separate
  [clock trial](clock-trial.md) passes its selected-load screen only.
  The [independent clock placement](clock-pairs.md#placement) fits on a separate copy. Routing is open.
  Its schematic is separate from these plots.
- [Return paths](#return-paths-across-the-board) still have gaps. Q0 has
  the longest, 6.91 mm. 53 of 589 signal nets project over both supplies.
- The worst AUX loop drop is 18.817 mV against 20 mV. See [routed
  distribution](power.md#routed-distribution).
- Assembly needs supplier approval for 840 via sites, 90 placement origins,
  889 small texts, the stencil and the socket fit. See the [assembly
  review](#assembly-review).
- The 68030 keeps its independent [boot path](rom.md) with JP2 fitted and
  JP1, JP3 and JP4 open. The northbridge is standard logic throughout.
- No supplier approval, electrical qualification or bench measurements exist.

| Board measurement | Value |
| --- | ---: |
| Outline, mm | 204 × 155 |
| Footprints (325 front, 243 back) | 568 |
| Of which probe pads / mounting holes | 98 / 4 |
| Through vias | 2,923 |
| Signal vias including controls | 1,872 |
| Ground vias | 580 |
| Supply vias (369 VCC, 52 3V3, 22 IN20, 16 PD20, 6 AUX, 6 1V1) | 471 |
| Via centres inside SMD pads | 0 |
| Routed segments | 16,444 |
| Total track length excluding pours | 30.25 m |
| Tracks on In2 | 2.10 m |

## Layers and placement

Edit the placement and tracks in `hardware/leo68k.kicad_pcb`. Both
sides require factory assembly.

| Layer | Use |
| --- | --- |
| F.Cu | Front components, local rails and signals |
| In1.Cu | Ground, no routed signals, local switching-node cutout |
| In2.Cu | VCC and 3V3 pours, including a 3V3 branch to U189, the PD20 and IN20 islands, plus local signal crossings |
| B.Cu | Back components, local rails and signals |

Assume 1.6 mm FR-4. Use 0.10 mm minimum track and clearance, 0.30 mm
via lands, 0.15 mm drills, 0.075 mm annular rings, 0.20 mm hole-to-hole
clearance and 0.50 mm copper setback. Pours have 0.12 mm clearance and
minimum width. The nominal thickness-to-via-drill ratio is 10.7 to 1.
Confirm the stackup and drill process. Each supply pour has one
connected outline, which can still have narrow necks. Inspect back-layer
returns across splits and slots, stitching at transitions and current
density through the 3V3 branch.

- **Supply.** A 20 mm strip across the north edge holds every supply part
  except R317, which sits on the back beside TP21. See the [supply
  section](#supply-section).
- **Memory.** U117 and U118 sit by the SIMM.
- **I/O.** The RP2354B, its regulator, USB data and the card socket occupy the
  southeast corner.
- **Indicators.** LED1–4 share a front row 4 mm from the south edge.
  Preserve the [window](board-review.md#visibility-and-placement).
- **Remote reset.** U202 and U204 are on the front, U201 and U203 on the
  back. The two [timing networks](management.md#remote-reset) sit beside U204.
  JP3 is beside SW1. Q1 goes to pin 1, MR# to pin 2.
- **Flash service.** JP4, R63 and R64 are on the front, U205–208 on the back.
  Their D26 load screens at 49.296 pF, leaving 0.704 pF. The WE# tree at U3
  runs 161.17 mm with five vias and OE# runs 157.627 mm with 18 vias.
  Check edge quality at U3 and plane clearances at U182. See [in-system
  programming](management.md#rom-update).

Keep the matched bypass parts with the associated logic. Preserve short
bypass and return connections. U103, U106, U110, U193, R30 and TP40 sit
where they do to keep the Q0, OPEN, S1 and WE# loads in budget. A trial
with fewer vias but longer paths exceeded them.

In2 extends VCC from X 215 to 228 over Y 64–100 in KiCad mm. Inspect the
narrower 3V3 path to U4 and the In2 escape beside U4.39. The READY, RUN
and reset request lines all traverse both supply regions. The bus timing
cases do not qualify these branches.

## Supply section

J9 and J10 sit at the west end of the strip, the clock supply near the
middle, U302 beside the rail pads at J1, and U306–308 to the east.
U302's 15.62 mm footprint box leaves 2.19 mm on each side of the strip.
Both top corners are reserved. Review the close spacing around U307 and U308 against nozzle clearances before assembly.
Only J9 may overhang the board. The switch pad on L300 faces U306.

U302 pin 11 is 19.7 mm from J1 pin 1 in a straight line. Keeping U302 near
the logic lengthens the lower-current protected 20 V feed instead. That
feed, IN20, runs above the clock section in a nominal 4.5 mm corridor
before antipads. In1 separates it from the front clock parts. Check
coupling into the back AUX run and the long V_EN control tree, and qualify
temperature before release. Keep the northern VCC path above L300 clear so
U306–308 stay connected.

The two 20 V domains meet only through U301's switch in normal operation.
Each of its power pins escapes to four vias, split between the ends of the
long land.
See the [inlet model](usb-power.md#inlet-copper) for its DC loss.

| Circuit | Inspection of the plots | Follow-up |
| --- | --- | --- |
| U302 | C310 and C314 connect directly to paired IN and OUT lands. Six vias per bank feed the plane. The module contains the switch and inductor. The thermal land fans out to 24 surrounding ground vias. FB5 uses 8.20 mm total. | Check the external capacitor returns, ground gradients, exposed land voids and temperature under simultaneous loads. |
| U306 | Local input bypass C322, three parallel switch pads, L300 and C323 are on the front. The 4.77 mm switch tree has no via and projects entirely over ground. FB3 uses 6.85 mm total. Ground vias flank the package. | Check high di/dt input return, output ripple, sense error at the load, ringing and coupling into MR#. |

Compare [LMZ23610 pp. 19–23](https://www.ti.com/lit/ds/symlink/lmz23610.pdf)
and [TPS62130A pp. 14–17](https://www.ti.com/lit/ds/symlink/tps62130.pdf).
Lengths sum all segments, including parallel branches. They do not
measure loop inductance. Confirm actual components and pad drawings
during [sourcing](sourcing.md).

A separate check of the saved polygons passed all 16,447 comparisons
of a via drill against a different net's pour at 0.20 mm clearance.

## Signal routing

### Trace estimates

Use 6 ps/mm and 50 Ω as the initial interconnect model. Dividing
delay per length by impedance gives 0.12 pF/mm. Sum the routed
segments on each net. For the flight estimate add the full 1.6 mm
per via. These totals include branches and omit pad and package paths.
Group clock sections on either side of each resistor by U2 output.
See the [individual receiver estimates](#clock-integrity) below.

| Net | Track mm | Vias | Track pF | Wiring and probe limit pF | Track and barrel ps |
| --- | ---: | ---: | ---: | ---: | ---: |
| CLK.0 | 20.226 | 1 | 2.43 | 5 | 131 |
| CLK.1 | 20.703 | 2 | 2.48 | 5 | 143 |
| CLK.2 | 21.672 | 2 | 2.60 | 5 | 149 |
| CLK.3 | 30.422 | 4 | 3.65 | 5 | 221 |
| D24 | 26.144 | 1 | 3.14 | 4 | 166 |
| D25 | 26.402 | 1 | 3.17 | 4 | 168 |

Allowing 0.30 pF per via leaves 0.563 and 0.532 pF on D24 and D25
for the socket, pads, resistor pack and probe. This is a sensitivity
assumption. Extract actual parasitics and confirm receiver delays and
U2 skew before accepting the [interface limits](southbridge.md#electrical-limits).

The [ACT buffer screen](timing.md#buffer-loading) with track load alone
gives 18.95 ns at MA0 against 25 ns and 25.11 ns at WE# against 30 ns.
Including four vias raises the MA0 calculation to 19.18 ns.
CLK.3 has only 5 − (30.422 × 0.12 + 4 × 0.30 + 2 × 0.06) = **0.029 pF**
left in its wiring allowance. Include pad, barrel, package and probe
effects in extraction. A passive probe can invalidate this budget.

**Bypass.** The 119 pairs in `bypass.csv` use the centres of the supply pads.
The maximum is 4.409 mm on U1 and 3.212 mm on U101–208 (U206).
U3.32 to C25.1 is 2.485 mm. Use a 4.5 mm placement limit for U1 and
4 mm for the others. These distances omit return length, vias and
inductance, so high-frequency impedance still needs qualification.

### Clock tap

**Calculation.** R317, 390 Ω on the back beside TP21, isolates U2.3
from the [clock detector](usb-power.md#startup-clock-and-reset). Both
CPU and logic paths split off **before** R317. The separate CLK_TAP load
is 101.259 mm × 0.12 pF/mm + 14 vias × 0.30 pF + 3 pF typical at U304.2,
or 19.351 pF. Nominal RC is 7.55 ns. Only the Schmitt input sees this
slow edge. The other receivers still require ≤4 ns.

For U304.B use 2.0 V high, 0.8 V low and ≥3 ns pulse width at 3.3 V
±0.3 V ([SN74LVC1G123 pp. 4, 6–7](https://www.ti.com/lit/ds/symlink/sn74lvc1g123.pdf)).
Allow R317 +3%, 50 Ω drive, 2 pF stray and 100 mV residual rail drop.
This gives τ = 9.644 ns. Reserve 4 ns per transition plus the time to
charge from zero towards 3.035 V or discharge from 3.465 V towards 0.1 V.
At [16 MHz](qualification.md#clock-and-crystal) budget 27.52 ns per
phase (28.124 ns less an assumed 0.6 ns distortion and jitter allowance).
The remaining valid high and low times are 13.14 and 8.38 ns. At the
19 ns minimum CPU phase the same calculation gives 4.62 ns high and
**no guaranteed low time**. Keep 25 MHz on hold. Revisit duty, jitter,
tap load and retrigger margin before raising the clock.

The plane projection in `references.csv` samples midpoints at ≤0.05 mm
intervals. CLK_TAP has 58.20 mm over In1 on the front and 11.46 mm
against In1 on In2. Its back runs have 21.74 mm against VCC. Gaps total
3.23, 2.27 and 4.37 mm respectively, including via antipads. These sums
cannot show where the return current flows. Model the transitions,
bypass paths, crosstalk and source impedance before approving timing.

### Clock integrity

**Revision D routing.** One series resistor at U2.3 could not damp both
loads within the edge limit. Separate the CPU and U188 paths. Delay the
early U102 branch at its source and damp only the far sections on the
remaining outputs. The oscillator, fanout, reset logic and independent
JP2 boot path are unchanged. Read the new parts on the CPU sheet and
R317 on Supply. TP22 is downstream of R72.

| U2 pin and probe | Path to receivers |
| --- | --- |
| 3, TP21 | CLK.0 → R70 12 Ω → CLK.0C to U1.E1, R71 27 Ω → CLK.0F to U188.1/.13, and R317 to U304.2 |
| 5, TP22 | CLK.1S → R72 10 Ω → CLK.1 to U101.11, U102.11, U129.2 and U130.2 |
| 7, TP23 | CLK.2 to U134–136.11, then R73 10 Ω → CLK.2F to U144.11 |
| 8, TP24 | CLK.3 to U171.11, U177.11 and U172.2, then R74 10 Ω → CLK.3F to U179.11 and U173.2 |

**Calculations.** Sum the nine copper sections by output. Including
barrels and 0.06 pF per new pad gives 32.967, 33.204, 43.321 and
44.971 pF before the isolated tap. At 16 MHz even 45 pF × (3.465 V)² ×
16 MHz gives 8.65 mW per branch for ideal capacitive switching.
Check pulse ratings and derating for the [50 mW parts](sourcing.md#procurement).

**AUX calculation.** [TPS7A20 DBV p. 6](https://www.ti.com/lit/ds/symlink/tps7a20.pdf)
gives ±1.5% at 3.6–6 V input and 1–300 mA. Once in regulation, allow
0–20 mV [loop loss](power.md#dc-simulation). This leaves 3.2305–3.3495 V
at the load, with 95.5 mV to the lower limit and 115.5 mV to the upper
limit before transients. The full 3.135–3.465 V operating range below
also covers disturbances. Check startup, light load and actual ripple
separately.

**Receiver simulation.** After `make layout`, run
`OPENBLAS_NUM_THREADS=1 /usr/bin/python3 -m scripts.clock_tree`.
The [TI CDCV304 model SCAC024](https://www.ti.com/lit/zip/scac024),
revision 1.3, CDCV304_OUT_3p3, supplies PW package RLC, source resistance
from current at 1.6698 V drop and a linear ramp from the 50 Ω fixture
20–80% time. Divide each exported length among the manually reduced
sections between junctions. The tests check track length and via count
on each side of every resistor. Merge short pad stubs. Use 6 mΩ/mm,
50 Ω × flight time for inductance and half the wire capacitance at each
end. Model each 0201 as 0.23 nH plus its resistance and pad loads. Use
20 pF for U1 and 5 or 10 pF per logic input. Integrate by matrix
exponential with 5 ps midpoint steps. A 2.5 ps repeat changes fitted
skew and edge estimates by ≤6 ps and excursions by ≤2 mV.

Compare all 16 receivers at 1.5 V, both polarities, three driver models
and 3.135, 3.300 and 3.465 V. Add 100 ps to each crossing spread.
[CDCV304 pp. 3–6](https://www.ti.com/lit/ds/symlink/cdcv304.pdf) specifies
this skew only for matched 10 pF loads. Use ≤0.5 ns skew, ≤4 ns edges,
one crossing and <0.5 V excursion as simulation screens.

| Circuit | Worst 10–90% | Skew including allowance | Excursion | Most crossings |
| --- | ---: | ---: | ---: | ---: |
| Earlier Revision D, 220 Ω tap | 3.390 ns | 0.810 ns | 0.778 V | 3 |
| New routing, R70–74 shorted, 390 Ω tap | 2.905 ns | 0.805 ns | 0.779 V | 3 |
| Fitted values, 18 cases | 3.615 ns | 0.445 ns | 0.327 V | 1 |
| Resistance and line inductance limits, 54 cases | 3.695 ns | 0.475 ns | 0.365 V | 1 |

Vary resistance independently by ±7% at R71 and ±3% elsewhere including
R317 (tolerance plus 2% drift allowance). At each common line inductance
scale of 95%, 100% and 105%, combine earliest and latest crossings across
resistance choices. Signs on pin names follow R70, R71, R317 for CLK.0
and the single resistor elsewhere. Worst skew is the fast 3.465 V rise
from U188.1 to U102.11 with 105% inductance. Only **25 ps** remains.

**Nonlinear follow-up.** The [IBIS analysis](electrical-review.md#clock-receivers)
fails 59 of 108 cases. The 25 ps margin applies only to the linear model.

**Before freeze.** Obtain supplier stack, pad and package parasitics,
coupled return paths, actual receiver thresholds, clamp currents and
nonlinear driver waveforms. Recheck the small CLK.3 load reserve,
duty distortion, skew, pin ratings and timing. The linear screen holds
input capacitance fixed. The separate lumped `clock.csv` omits branch
resistors and serves as a control only.

**Bench results open.** After delivery, deskew low-capacitance probes
against local ground at U2.3/.5/.7/.8 and compare each path in the table,
including both ends of R70–74. Include probe loading in extraction.
Repeat with the CPU installed over supply and temperature and with both
converters switching. Require the same crossing, skew and edge limits
and compliance with actual pin ratings. Check the [detector and clock
loss](#bench-checks--open) separately. No waveforms have been measured.

### Plane coverage

`make layout` writes `build/review/layout/planes.csv`. Divide each selected
straight outer segment into equal intervals of at most 0.10 mm. Project
each midpoint onto the adjacent filled KiCad zone. Sum the interval
lengths by net, layer and pour. A gap means the midpoint missed all
adjacent pours, including at via clearances. Values are totals across
branches. They give no measure of the longest individual slot, return
impedance or actual current path.

| Net | Front outside In1 GND (mm) | Back outside In2 pours (mm) | Review priority |
| --- | ---: | ---: | --- |
| CLK.0 | 0.89 | 0.65 | Check via transitions and the TP21 branch |
| CLK.1 | 0.94 | 0.57 | Check via transitions |
| CLK.2 | 0.53 | 1.95 | Check the TP23 stub |
| CLK.3 | 1.17 | 1.91 | Check ACK2 and four transitions |
| D24 | 0.58 | 1.34 | Review U1.M5 to U124.2 and branches |
| D25 | 0.55 | 1.90 | 17.56 mm over VCC and zero over 3V3 |

Use `plane-spans.csv` alongside `planes.csv` to locate the sampled
intervals. These are **KiCad page coordinates** in mm, X right and Y
down, viewed from the front for every layer. Endpoints are rounded
sampling boundaries within individual track segments. Adjacent spans can
continue across a bend or a branch.

- CLK.2 joins the via at (168.1, 106.6) directly from U134. Of its
  1.95 mm of gaps on the back, 0.60 and 0.49 mm lie on the TP23 stub across
  READY/RESET# and REF. The rest falls at clock vias.
- CLK.3 changes sides at (170.16, 90.39) by U177.11. The back trace
  passes over ACK2 near (168.9, 89.9) for 0.49 mm plus via gaps.
- D25 has no rail crossings. The 3V3 zone ends at Y 64.30 and U189
  connects through a 1.43 mm front link between supply vias. The 3V3
  branch along Y 63.55 keeps the boundary away from FD0 at Y 64.10.

### Return paths across the board

Run `make jlc-review`. Inspect `all-planes.csv` and `all-plane-spans.csv`
under `build/jlcpcb/`. The whole-board pass uses the same sampling for
the nets above and the USB pair, and at most 0.25 mm intervals elsewhere.
Project In2 tracks onto In1 to locate ground gaps, even though the
1.2612 mm core separates them. Treat each projection as a clearance
screen. It cannot establish a low-inductance return or account for a split
beside the trace.

`transitions.csv` lists 1,910 vias outside the main rails, the closest GND
via and one capacitor per plane rail. Select the capacitor with the smallest
distance to its farther pad from the signal via. For the 11 clock and
D24–25 vias the largest GND distance is 3.068 mm at CLK.3F, KiCad (178.1, 89.4).
The largest VCC bypass radius is 5.347 mm to C13 at CLK.0, KiCad (158, 101.5).
D25 has C182 within 4.922 mm. Distances are planar. Verify the actual
loop through the planes, capacitor pads and vias. A GND stitch alone
cannot transfer return current between GND and a supply. Check isolation
before adding any bypass across rails.

`build/verification/returns.csv` summarises
589 signal nets and locates the longest single sampled gap per net.
The 53 nets sampling both supplies include FD0 at the U189 branch.
These lengths include stubs. Adjacent gaps can span more than one
track segment. Use the individual spans to inspect continuity. Positions
in this table are KiCad mm.

| Signal | Total over gaps, mm | Longest segment over a gap, mm |
| --- | ---: | ---: |
| Q0 | 28.87 | 6.91 from (143.41, 138.71) to (148.30, 143.60) |
| LOWROM | 9.43 | 4.15 at X 140 |
| A2 | 18.18 | 4.06 at X 139.6 |
| FD0 | 5.27 | 0.98 by (185.6, 66) |
| CLK.0 / .1 / .2 / .3 | 1.55 / 1.50 / 2.48 / 3.09 | 0.40 / 0.30 / 0.60 / 0.49 |
| D24 / D25 | 1.92 / 2.45 | 0.40 / 0.60 |

Check skew, ringing and induced noise with simultaneous switching. Move
failing sections to the front over In1 or restore the reference underneath,
then repeat loading and timing. Preserve the intentional LX cutout.

### USB pair

Request a [controlled stack](https://jlcpcb.com/impedance) matching
the board file. Allow 0.0994 mm outer dielectrics, relative permittivity
4.1, a 1.2612 mm core and 0.035 mm copper on all four layers for
1.60 mm nominal. This is a custom proposal. Require confirmation of finished
thickness, etch, mask, copper and controlled impedance on the quote.

From U4.66/.67 through R46/R47
and D1/D2 to J4 A7/B7 and A6/B6, the pair stays on the front without
vias. The 0.17 mm traces have a 1.435 mm uninterrupted parallel
vertical run at 0.33 mm edge gap. Total copper including the reversible
contact links is 12.179 mm DM and 12.293 mm DP. The 0.114 mm
difference compares copper totals. Paths to the A contacts measure
12.179/10.517 mm and to B 9.587/11.418 mm (D−/D+). At 6 ps/mm, the largest skew estimate is 11 ps. Measure both orientations. The fanout,
clamps and short branches change the coupling.

The bare microstrip estimate in `HOLD.json` uses dimensions in mm.
For height h, width w, copper thickness t, gap s and permittivity εr,
use Z₀ = 87 ln(5.98h / (0.8w + t)) / √(εr + 1.41) and
Zdiff = 2Z₀ (1 − 0.48 exp(−0.96s/h)). This gives **90.52 Ω** on
the uniform section. This approximation excludes mask, adjacent copper,
pad loading and material variation. Require a supplier field solution
and coupon for 90 Ω ±10% before accepting this geometry.
The [2D field study](electrical-review.md#stack-and-usb) checks mask
and etch sensitivity and identifies the stock inner copper mismatch.

## Legends and test points

### Assembly legends

Each IC has a label on its own side, 65 on the front and 57 on the back.
Individual labels keep the circuit role visible when the same part occurs
in several blocks. The [parts table](../README.md#parts) groups identical
schematic values and lists every reference. Use the first page of each
linked TI logic data sheet for the device function and the schematic pin
connections for its role on this board.

| Mark | Meaning |
| --- | --- |
| PWR | USB-C supply and the reset supervisor. |
| RST | Optional hardware-qualified management reset on Power. |
| DRAM, REF, CTRL, I/O | DRAM controller, refresh, local control and peripheral interface sheets. U127–128 isolate refresh on the DRAM sheet. |
| U143 CTRL · 74AHCT14 · HEX ST INV | Six Schmitt-trigger inverters. Two condition supply good. [TI SCLS246T p. 1](https://www.ti.com/lit/ds/symlink/sn74ahct14.pdf) |
| U101 DRAM · 74AHCT273 · OCTAL D FF | Eight D-type flip-flops with clear. U101 holds sequencer stages Q0–7. [TI SCLS375G p. 1](https://www.ti.com/lit/ds/symlink/sn74ahct273.pdf) |
| 4x2, OC, SIPO, XCVR | Four 2-input gates, open collector, serial-in parallel-out, transceiver |

U2, U129, U136, U177 and U301 have room for the reference and block only.
The other 117 show the part family, with a function where space permits.
U301 is the input breaker. Both faces use 0.8 mm lettering and 0.15 mm
strokes. J1–10, JP1–4, SW1–2, X1 and Y1 are labelled too. Test the final
silkscreen after mask clipping and assembly. Keep the four LED legends
and cathode marks clear.

The Leo logo sits above the open hardware symbol at the front southwest.
This mark makes no certification claim.

### External controls and pin legends

Read the front with J7 at the top. The “1” marks the
first contact. Read J7 and J8 left to right, J3 and J6 top to bottom.
Do a continuity check from the mating face before powering a cable.
The [assembly PDF](../hardware/leo68k-assembly.pdf) includes both views.

| Header | 1 | 2 | 3 | 4 | 5 | 6 |
| --- | --- | --- | --- | --- | --- | --- |
| J3 SWD | VTREF | SWCLK | GND | SWDIO | RUN | GND |
| J6 radio | 3V3 | GND | ESP_RX | ESP_TX | EN | GND |
| J7 RTC | 3V3 | GND | SDA | SCL | INT# | GND |
| J8 panel | IN0 | IN1 | GND | OUT0 | OUT1 | GND |

J3 is a project-specific 1×6, 2.54 mm header. A 2×5 Cortex Debug
cable needs an adapter. Using KiCad 9 `Connector:Conn_ARM_JTAG_SWD_10`
as the probe pinout, map probe 1, 4, 3, 2, 10 and 5 respectively
to J3.1–6. Tie probe ground detect 9 to ground as required. Leave
6 and 8 open, 7 keyed. Check the actual probe first. VTREF senses
3.3 V only. Drive RUN open-drain only. See [RP2350 release 9](../datasheets/rp2350-release-9.pdf),
pp. 1328–1334, for U4 pin functions. Remove JP2 before debugging.

J6 names the ESP end. ESP_RX receives from the RP. See the [carrier
guide](network.md). J7 requires 3.3 V pulls. J8 IN0/1 go to dry
switches to ground and OUT0/1 to high-impedance lamp drivers.
J9 is marked PD 20V 3A and takes the [charger](usb-power.md). J4 is marked
DATA and carries USB data and VBUS sense. J1 is marked TEST and J10
PD NVM. Both stay bare. Never connect USB voltage to either. The arrow at
J5 points into the card socket. The lower-right legend gives the initial
clock, diagnostic and normal shunt settings and the two [CDC roles](management.md).

| Control | Action |
| --- | --- |
| SW1 or JP1 | Assert MR# at U187. Reset the 68030 and then U4 via U197, U192 and R37. JP1 holds both in reset. |
| SW2 | Hold through reset release to enter the RP USB bootloader. It does not reset the board by itself or reprogram U3. |
| JP2 | Ground RP_RUN. Fit only this shunt for the standalone test ROM. |
| JP3 | Enable the qualified remote reset path. Leave open except during service. |
| JP4 | Permit ROM writes subject to software arming. Leave open for write protection. |

Power down before changing shunts. Run with all four open for normal
monitor and NetBSD use. The layout tests check the net under each legend,
alignment, control text and minimum stroke. Physical print and access
remain open.

### Resistors and capacitors

Each of the 101 resistors and 190 capacitors has its reference on the
component side. The larger text beside the part is the silkscreen.
The small reference inside the outline appears only on the assembly
drawing. **255** also show their value. Look up the other 36 by reference
in the BOM or schematic. These are R1, R2, R14, R17, R27, R39, R41, R44,
R45, R70–74, C6, C7, C8, C9, C23, C32, C33, C39, C41, C101, C102, C106, C129, C134, C135,
C172, C177, C183, C188, C303, C326 and R332. Check the BOM for ratings and tolerances.

All 18 nine-pin resistor networks show the reference, branch value and
common rail. The filled dot beside the square pad marks pin 1. Align the
dot on the pack with this end. For example, `RN10 8x47k +5V` above TP54
means eight 47 kΩ pull-ups to VCC. Follow [DQ1 on the DRAM sheet](schematic.md#reading-a-resistor-network)
to see how one branch connects. The yellow bars in the 3D view are
generic pack models. Check the [circuit and pin-one marking](qualification.md#pull-networks-and-indicators)
on the supplied part before installation.

### Finding a test point

The silkscreen shows all **98** KiCad test point references, 41 on the
front and 57 on the back. The sequence has intentional gaps. Each label
is the pad footprint's own reference. The small identifier inside the
circle on the assembly PDF belongs to the fabrication drawing. Only the
larger label beside it and the ring print on the board.

Select **Test points CSV** on the project site or run `make layout` and
open `build/review/layout/test-points.csv`. Find the TP number, signal,
net and face. Keep the top edge up and measure from the left and top of
the face you are looking at. Flip left to right for the back. For example,
TP104 on the 1V1 rail is 32.792 mm from the left and 133.756 mm from
the top **as seen from the back**. Use the same view as page 2 of the
assembly PDF. The CSV gives nominal pad centres in mm. It omits fixture,
enclosure and probe tolerances. The component placement file excludes
all test points.

## Assembly review

Reviewed all four copper plots, both assembly faces, paste, mask and
legends. `scripts.integrated_review` writes the per-item reports under
`build/`. Dimensions are nominal.

- **Paste and polarity.** U301 shows ten distinct apertures. The four
  split corner lands merge into L shapes. The two centre apertures stay
  separate. Pin 1 is northwest. Compare [TI 4225183/A, p. 73](https://www.ti.com/lit/ds/symlink/tps25947.pdf)
  with the final stencil reduction. U302 has a large solid paste opening.
  Obtain a window pattern, void limit and X-ray process. Also confirm
  U300, U306 and D301 exposed lands. D300 cathode goes to IN20.
  Check D301's underside orientation with its grounded pad and J9 pin A1.
  CC clamps are bidirectional. Review printed polarity and all supply
  references before release. The assembly drawings carry more detail than
  the silkscreen.
- **U4.** The stepped courtyard reaches ±5.60 mm at the pin banks and
  ±5.25 mm at the corners. Retain nine paste windows, 3.4 mm exposed
  pad and 0.22 × 0.78 mm lands per [RP2350 release 9, p. 1327 fig. 150](../datasheets/rp2350-release-9.pdf).
  DRC clearance alone cannot settle nozzle access, mask webs or paste yield.
- **Vias.** Of 2,923 through vias, diameter/drill in mm is 0.30/0.15
  for 2,730, 0.34/0.17 for 5, 0.36/0.18 for 28, 0.40/0.20 for 134
  and 0.50/0.25 for 26. The minimum nominal ring is 0.075 mm.
  With the assumed [registration errors](fabrication.md#via-edges-and-paste)
  there are no nominal mask or paste overlaps. For paste, 843 drill
  pairs and 396 land pairs flag 824 sites. For mask, 860 and 410 flag
  840. The union remains 840. Minimum nominal gaps 0.090 and 0.015 mm
  become −0.100 and −0.035 mm. Check plating, tenting, registration
  and stencil compensation with the supplier. No drill waiver assumed.
- **Placement.** 462 positions go to the factory. U1 and J2 are fitted
  locally and J1 and J10 stay bare. The smallest same-face centre distance
  is 1.46 mm. U148/U165, U190/U200 and U191/U192 share XY on opposite faces.
  Review reflow order and support. 90 SMD origins are offset ≥0.05 mm
  on either axis from the bounding-box centre. Ten belong to the supply, including
  D301, J9, Q300–302, U302–305 and U308. U302's X offset is −1.5875 mm.
  Check actual pickup points and rotations before changing the CPL.
- **Legends and rails.** 889 small texts between 0.80 and 0.94 mm high
  still need printer approval, 145 of them in the supply. Clearance alone
  cannot guarantee a readable print. Require three asymmetric,
  non-collinear fiducials per panel face, rail clearance around J9,
  and approval of local alignment at U4. None are provided on the board.
- **Access.** The four mounting centres are (4.6, 17.65), (199, 17.65),
  (4.6, 150) and (199, 150). Keep the Ø8 mm hardware sweep clear on both
  sides. Recheck the [socket, J2 latch and J6 antenna exclusions](mechanical.md).
  J9 faces north at X 22. Leave the plug and strain relief envelope open.
  J10 starts at (10, 8) with 2.54 mm pitch toward the south. Allow vertical
  fixture access before installation. Reserve underside space for R317,
  D301–303 and TP21. Obtain mating and enclosure drawings before drilling.

## Checks and simulation

Layout tests check all 3,106 schematic pins across 760 nets
including individual NC nets, socket orientation, service envelopes,
placement and routing rules, ground connectivity, bypass distances,
trace estimates and exports. `make parity` runs the same strict KiCad
comparison used by CI. No exclusions are applied.

`make timing` runs the [event simulation](timing.md#results)
at 16 and 25 MHz using assumed loads. The 0.5 ns CIIN# setup
margin at 25 MHz and the 0.5 ns receiver skew limit need particular care.
Distributed extraction and receiver waveform checks remain open.

### Review files

Run `make check site` using the [hardware tools](../hardware/README.md#local-checks).
The [Git copies](../hardware/README.md#github-actions) include all three
review PDFs. Under `build/review/`, `board.pdf` has one page per copper layer.
The BOM and XML netlist come from the schematic. Under `layout/`,
`placement.pdf` shows front and mirrored back assembly views with references and silkscreen.
`positions.csv` contains 466 components in absolute KiCad coordinates
with Y up and excludes probe pads and mounting holes. `drc.json` includes schematic parity.
`bypass.csv`, `spans.csv` and `routing.csv` report bypass placement,
pad-centre tree estimates and actual track geometry respectively.
`make plots` produces local review Gerbers, Excellon files and drill
maps under `build/plots/`. Keep those plots out of production.

### Plot inspection

Compared the copper plots, PTH and NPTH drills and both assembly
views with the mask, paste and legends. The order files have eight plated
USB slots and 11 unplated holes: four mounts, three J2 locators and two
per USB-C socket. Verify the origin and the slots again on the final panel files.
The JLC export checks all 98 probe references on the correct legend and
mask layers and excludes them from paste. If local fiducials are
required, revise the layout before release. Check plug access and
printed marks on hardware.

## Before fabrication

1. Qualify every footprint, effective capacitor value and socket. Confirm
   the J6 carrier, supplier antenna rules and standoff fit. See the
   [mechanical review](mechanical.md) for the U1, J2 and U3 hole patterns.
   Confirm mask, paste and exposed-pad treatment at U4.
   U187 follows the TI [TPS3890](https://www.ti.com/lit/ds/symlink/tps3890.pdf)
   DSE0006A land example (PDF p. 25). [Abracon Rev A](../datasheets/abracon-aota-b201610s3r3.pdf)
   pp. 1 and 4 specify L1 and its two 1.0 × 1.6 mm lands with a 1.0 mm gap.
   Fit the dot at pad 2 (VOUT) per the rotated RP layout on p. 411 Fig. 26.
   C27 and C26 sit between the QFN and inductor. Check the actual return
   and feedback paths against the reference before release.
2. Agree a stackup and rules with the fabricator. Check both outer
   signal layers against their references. Size power distribution for worst-case
   loads and confirm the estimates on the first article. Keep fast returns continuous and stitch at layer
   changes. Follow RP2350 pp. 410–413 Figs. 25–28 for the switching loop,
   plane cutout and feedback. Keep unrelated traces away from the cutout.
3. Extract and recheck all [timing budgets](timing.md), especially
   D24–25, clock skew, MA and WE#. Verify USB impedance, probe access,
   power drop and thermal margins. Check print registration and fiducials.
4. Require zero open connections, clean production DRC and schematic
   parity. Inspect plotted copper, drill, mask, paste and assembly layers
   before releasing Gerbers, drills, BOM, positions or assembly drawings.

## Bench checks — open

No board or measurements exist. Record the fitted parts, lots, temperature,
probe loading, captures and tolerances with each result. Start with a
protected fixture and dummy loads. Run the [supply](usb-power.md#bench-checks--open)
and [rail](power.md#bench-checks--open) checks first.

| Procedure | Pass limits |
| --- | --- |
| With power off, inspect both populated faces under magnification against the assembly PDF. Read each legend and check orientation, LED windows and probe access. Check all 82 supply positions, especially R317 by TP21, the underside diodes, pin 1 and polarity. Photograph the board before fitting removable parts. | All 122 IC references and 18 connector, jumper, switch and clock labels legible on the correct side. All 24 header pin legends align with the wired contacts. All 291 R/C references and 18 network labels readable. Each pack dot matches the pin 1 mark. No ink on exposed pads, clipped characters, reversed marks or blocked service points. |
| With power off, gauge U1, J2 and U3 against their approved drawings. Seat and remove each with adjacent parts fitted. Mate all plugs, both USB-C sockets both ways and the J10 pogo pins, operate both switches and jumpers, cycle the card and check J6 against the antenna template. | Every pin and locator aligns, zero forced contacts, collisions or interference through the full travel. ≥6 mm rear clearance. All latches engage. No host material enters the specified antenna clearance. |
| Inspect the stencil and X-ray hidden pads on the first assembly. | No solder bridges or opens. Require supplier-approved registration, annular ring, polarity and void limits. |
| With power disconnected, use the test point CSV on each face. Check TP2 against J1.1 and J1.3, TP3 against J1.5, TP4 against J1.7, TP25 against J1.2 and TP104 against C26.1. Check each remaining pad against its schematic net. Check access with the intended probe and fitted hardware. | All 98 labels uniquely identify the correct pad. No missing or mirrored numbers, obscured marks, probe slips or contact with adjacent copper. Verify continuity to an independent node on each accessible net. |
| Check rails at TP2–4 and TP104 against local grounds using the [power sequence](schematic.md#bench-checks--open). Fit JP2. Deskew active probes at TP21–24, U1.E1, U188.1/.13, U129.2, U2.7, U134–136.11, U144.11 and U179.11. Start at 16 MHz. Repeat only at approved speeds. | Meet all rail limits, period 40–80 ns, phases 19–61 ns, edges ≤4 ns and receiver skew ≤0.5 ns. |
| Deskew low-capacitance probes at TP21–24, R317, U304.2/.5 and U1.E1. Stress both converters, then interrupt the clock. | One crossing per edge, no spurious clock or veto. U304.2 high and low each ≥3 ns. Clock limits as above. Detector times out in 1–5 µs. VCC stays below 4.75 V without startup clock. |
| Capture U1.M5/N4 and U124.2/.3 during alternating reads and writes. Account for probe load. Repeat the [RAM diagnostic](rom.md#bench-checks--open) with U4 held in reset, then absent. | ≤50 pF total per data net including ≤4 pF interconnect and probe. Meet the [bus timing limits](timing.md#bench-checks--open), zero contention, correct vectors and steady success LED after DRAM execution. |
| On the agreed stack, measure the differential coupon by de-embedded TDR. Inspect U4.66/.67, R46/R47 and J4 A7/B7 and A6/B6 with a low-capacitance differential probe. Run sustained bidirectional full-speed USB traffic while toggling the bus. | Coupon 81–99 Ω, pass the full-speed eye mask at the applicable test plane, no errors or disconnects. Repeat [hot-plug and protection checks](power.md#bench-checks--open). |
