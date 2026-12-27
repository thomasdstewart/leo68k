# Routed board

**Steps 11 and 14F · Revision C engineering layout.** The 200 × 135 mm board
passes KiCad connectivity, DRC and schematic parity on four copper layers.
**Do not fabricate.** See the [release checklist](fabrication.md) for
remaining mechanical, sourcing, process and electrical checks.

[Revision C](power.md) keeps logic placement and adds 16 vias over
Revision B. LED2–4 share LED1's front row, 4 mm from the south edge.
The [branch checks](board-review.md#indicator-load-check) use the
new lengths. Preserve the [window](board-review.md#visibility-and-placement).

## Key findings

| KiCad board measurement | Original at 97c35b0 | Revision C |
| --- | ---: | ---: |
| Outline, mm | 160 × 100 | 200 × 135 |
| Through vias | 4,543 | 2,491 |
| Signal vias including controls | 3,674 | 1,673 |
| Supply and ground vias | 869 | 818 |
| Via centres inside SMD pads | 907 | 0 |
| Routed segments | 31,393 | 14,799 |
| Total track length excluding pours | 32.06 m | 27.05 m |
| Tracks on In2 | 0.30 m | 1.95 m |

Board area grew 68.75%. Via count fell 45.2% and signal vias fell
54.5%. Of the remaining supply vias, 455 serve GND, 310 VCC, 43 3V3,
six 1V1 and four AUX. Preserve short bypass and return connections.
There are 444 footprints, 219 front and 225 back including 98 probe
pads. Both sides require factory assembly. The 68030 still has an
independent [boot path](rom.md) with JP2 fitted and JP1 open.
The northbridge remains standard logic.

## Assembly legends

Step 14F keeps four layers and the existing component placement.
Each IC has a label on its own side, 54 on the front and 51 on the back.
Individual labels keep the circuit role visible when the same part occurs
in several blocks. The [parts table](../README.md#parts) groups identical
schematic values and lists every reference. Use the first page of each
linked TI logic data sheet for the device function and the schematic pin
connections for its role on this board.

| Mark | Meaning |
| --- | --- |
| DRAM, REF, CTRL, I/O | DRAM controller, refresh, local control and peripheral interface sheets. U127–128 isolate refresh on the DRAM sheet. |
| U143 CTRL · 74AHCT14 · HEX ST INV | Six Schmitt-trigger inverters. Two condition supply good. [TI SCLS246T p. 1](https://www.ti.com/lit/ds/symlink/sn74ahct14.pdf) |
| U101 DRAM · 74AHCT273 · OCTAL D FF | Eight D-type flip-flops with clear. U101 holds sequencer stages Q0–7. [TI SCLS375G p. 1](https://www.ti.com/lit/ds/symlink/sn74ahct273.pdf) |
| 4x2, OC, SIPO, XCVR | Four 2-input gates, open collector, serial-in parallel-out, transceiver |

U2, U129, U136 and U177 have room for the reference and block only.
The other 101 show the part family, with a function where space permits.
Both faces use 0.8 mm lettering and 0.15 mm strokes for the new marks.
J1–8, JP1–2, SW1–2, X1 and Y1 are labelled too. Test the final
silkscreen after mask clipping and assembly. Keep the four LED legends
and cathode marks clear.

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
TP104 on the 1V1 rail is 28.792 mm from the left and 113.756 mm from
the top **as seen from the back**. Use the same view as page 2 of the
assembly PDF. The CSV gives nominal pad centres in mm. It omits fixture,
enclosure and probe tolerances. The component placement file excludes
all test points.

## Copper and process assumptions

Edit the placement and tracks in `hardware/leo68k.kicad_pcb`. The placement
search scored distances between connected pins, penalised side changes
and reserved access to sockets and connectors. The route search used
a 0.1 mm grid, prioritised the clock and upper data bits, then rerouted
conflicts and removed avoidable layer changes. U117 and U118 sit by the
SIMM. The RP, regulator, USB and card socket occupy the southeast corner.
Keep the matched bypass parts with the associated logic.

A 2,405-via trial passed connectivity but exceeded the Q0, OPEN, S1 and
WE# load budgets. Moving U103, U106, U110, U193, R30 and TP40 shortened
those paths. The initial Revision B used 64 more vias and cleared those four
screens. Step 14B added six more vias while updating J2 and X1. VCC ties at U136 and U150 were rerouted after checking filled
copper. Each supply pour now has one connected outline.

| Layer | Use |
| --- | --- |
| F.Cu | Front components, local rails and signals |
| In1.Cu | Ground, no routed signals, local switching-node cutout |
| In2.Cu | VCC and 3V3 pours, including a 3V3 branch to U189, plus local signal crossings |
| B.Cu | Back components, local rails and signals |

Assume 1.6 mm FR-4. Use 0.10 mm minimum track and clearance, 0.30 mm
via lands, 0.15 mm drills, 0.075 mm annular rings, 0.20 mm hole-to-hole
clearance and 0.50 mm copper setback. Pours have 0.12 mm clearance and
minimum width. The nominal thickness-to-via-drill ratio is 10.7 to 1.
Confirm the stackup and drill process. A single connected outline can
still have narrow necks. In2 carries more signal routing than before.
Inspect back-layer returns across splits and slots, stitching at transitions
and current density through the 3V3 branch.

## Review files

Run `make check site` using the [hardware tools](../hardware/README.md#local-checks).
The [Git copies](../hardware/README.md#github-actions) include all three
review PDFs. Under `build/review/`, `board.pdf` has one page per copper layer.
The BOM and XML netlist come from the schematic. Under `layout/`,
`placement.pdf` shows front and mirrored back assembly views with references and silkscreen.
`positions.csv` contains 346 components in absolute KiCad coordinates
with Y up and excludes probe pads. `drc.json` includes schematic parity.
`bypass.csv`, `spans.csv` and `routing.csv` report bypass placement,
pad-centre tree estimates and actual track geometry respectively.
`make plots` produces local review Gerbers, Excellon files and drill
maps under `build/plots/`. Keep those plots out of production.

## Mechanical assumptions

See the [drawing review and service limits](mechanical.md). U1 now
uses 128 individual receptacles with Ø0.61 PTHs. J2 uses two staggered
groups of 36, Ø1.02 PTHs, three keyed locating holes and a
northward insertion envelope. U3 retains Ø0.85 PTHs and straight lift.
Check the [sample procedures](mechanical.md#bench-checks--open) before
release. The four mounting clips require no board holes.

## Calculations

Use 6 ps/mm and 50 Ω as the initial interconnect model. Dividing
delay per length by impedance gives 0.12 pF/mm. Sum the routed
segments on each net. For the flight estimate add the full 1.6 mm
per via. These totals include branches and omit pad and package paths.
They give an initial estimate. Receiver-to-receiver skew remains open.

| Net | Track mm | Vias | Track pF | Wiring and probe limit pF | Track and barrel ps |
| --- | ---: | ---: | ---: | ---: | ---: |
| CLK.0 | 16.071 | 1 | 1.93 | 5 | 106 |
| CLK.1 | 20.968 | 2 | 2.52 | 5 | 145 |
| CLK.2 | 23.351 | 2 | 2.80 | 5 | 159 |
| CLK.3 | 29.799 | 4 | 3.58 | 5 | 217 |
| D24 | 26.144 | 1 | 3.14 | 4 | 166 |
| D25 | 26.402 | 1 | 3.17 | 4 | 168 |

Allowing 0.30 pF per via leaves 0.563 and 0.532 pF on D24 and D25
for the socket, pads, resistor pack and probe. This is a sensitivity
assumption. Extract actual parasitics and confirm receiver delays and
U2 skew before accepting the [interface limits](southbridge.md#electrical-limits).

The [Step 7 ACT screen](timing.md#buffer-loading) with track load alone
gives 18.95 ns at MA0 against 25 ns and 25.11 ns at WE# against 30 ns.
Including four vias raises the MA0 calculation to 19.18 ns.
The USB DM and DP paths total 12.34 and 14.38 mm across the series
resistors with zero vias. Check pair coupling, length mismatch and
impedance against the actual stackup.

The longest straight supply-pin to bypass-pad distances are 4.409 mm
on U1 and 2.500 mm on U101–200. Use 4.5 and 4 mm respectively as
placement regression limits. These omit return length, vias and inductance.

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
| CLK.0 | 0.92 | 0.25 | Check via transitions |
| CLK.1 | 0.94 | 0.57 | Check via transitions |
| CLK.2 | 0.53 | 6.56 | Inspect U2.7 to U134–136.11 and U144.11 first |
| CLK.3 | 1.18 | 3.35 | Inspect all four vias |
| D24 | 0.58 | 1.34 | Review U1.M5 to U124.2 and branches |
| D25 | 0.55 | 1.99 | Also spans 12.66 mm over VCC and 4.81 mm over 3V3 |

Use `plane-spans.csv` alongside `planes.csv` to locate the sampled
intervals. These are **KiCad page coordinates** in mm, X right and Y
down, viewed from the front for every layer. The upper left board corner
is (60, 50). Endpoints are rounded sampling boundaries within individual
track segments. Adjacent spans can continue across a bend or a branch.

- CLK.2 has a 2.26 mm diagonal from (167.0, 116.3) to (168.6, 117.9)
  with every sample outside the In2 pours.
- CLK.3 has a 1.41 mm diagonal from the via at (172.0, 98.7) to
  (171.0, 99.7) with the same result.
- D25 crosses between VCC and 3V3 near (136.03, 75.87) and
  (140.06, 76.26). Inspect both sides of the 3V3 branch to U189.

Identify clearance holes, signal cuts and splits in the copper plots.
Keep fast paths over continuous reference copper and verify the nearby
return at every transition before closing 14F. The four USB segments
on either side of the resistors sample entirely over In1 GND. Their
2.04 mm total length difference, pair spacing and 90 Ω differential
impedance still need review against the supplier stackup.

## Checks and simulation

Layout tests check all 2,657 schematic pins across 666 named
nets including individual NC nets, socket orientation, service envelopes,
placement and routing rules, ground connectivity, bypass distances,
trace estimates and exports. `make parity` runs the same strict KiCad
comparison used by CI. No exclusions are applied.

`make timing` repeats the [Step 7 event simulation](timing.md#results)
at 16 and 25 MHz using its original budgets. The 0.5 ns CIIN# setup
margin at 25 MHz and the 0.5 ns receiver skew limit need particular care.
Field extraction and signal integrity simulation remain open.

## Before fabrication

1. Qualify every footprint, effective capacitor value and socket. Confirm
   the J6 carrier, supplier antenna rules and clip fit.
   Check [RP2350 Release 9](../datasheets/rp2350-release-9.pdf)
   p. 1327 Fig. 150. U4 now uses the recommended 0.22 × 0.78 mm lands
   and 3.4 mm exposed pad. Confirm mask, paste and exposed-pad treatment.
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

No board or measurements exist. Record the fitted revisions, captures
and tolerances with each result.

| Procedure | Pass limits |
| --- | --- |
| With power off, inspect both populated faces under magnification against the assembly PDF. Read each legend and check orientation, LED windows and probe access with the harness fitted. | All 105 IC references and 14 connector, jumper, switch and clock labels legible on the correct side. No ink on exposed pads, clipped characters, reversed marks or blocked service points. |
| With power off, gauge U1, J2 and U3 against their approved drawings. Seat and remove each with adjacent parts fitted. Mate all plugs, operate both switches and jumpers, cycle the card and check J6 against the antenna template. | Every pin and locator aligns, zero forced contacts, collisions or interference through the full travel. All latches engage. No host material enters the specified antenna clearance. |
| With power disconnected, use the test point CSV on each face. Check TP2 against J1.1 and J1.3, TP3 against J1.5, TP4 against J1.7, TP25 against J1.2 and TP104 against C26.1. Check each remaining pad against its schematic net. Check access with the intended probe and fitted hardware. | All 98 labels uniquely identify the correct pad. No missing or mirrored numbers, obscured marks, probe slips or contact with adjacent copper. Verify continuity to an independent node on each accessible net. |
| Check rails at TP2–4 and TP104 against local grounds using the [power sequence](schematic.md#bench-checks--open). Fit JP2. Deskew active probes at TP21–24, U1.E1, U188.1/.13, U129.2, U2.7, U134–136.11, U144.11 and U179.11. Repeat at both clock targets. | Meet all rail limits, period 40–80 ns, phases 19–61 ns, edges ≤4 ns and receiver skew ≤0.5 ns. |
| Capture U1.M5/N4 and U124.2/.3 during alternating reads and writes. Account for probe load. Repeat the [RAM diagnostic](rom.md#bench-checks--open) with U4 held in reset, then absent. | ≤50 pF total per data net including ≤4 pF interconnect and probe. Meet the [bus timing limits](timing.md#bench-checks--open), zero contention, correct vectors and steady success LED after DRAM execution. |
