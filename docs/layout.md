# Routed board

**Step 11 · Revision B engineering layout.** The 200 × 135 mm board
passes KiCad connectivity, DRC and schematic parity on four copper layers.
**Do not fabricate.** See the [release checklist](fabrication.md) for
remaining mechanical, sourcing, process and electrical checks.

The [next board revision](../PLAN.md#before-fabrication) keeps the existing
logic placement. LED1 is on the front, 4 mm from the south edge at its
centre. Reserve the [Step 14A viewing window](board-review.md#visibility-and-placement)
and observe the [branch limits](board-review.md#indicator-load-check) when
routing the indicators. All counts and lengths below describe Revision B only.

## Key findings

| KiCad board measurement | Original at 97c35b0 | Revision B |
| --- | ---: | ---: |
| Outline, mm | 160 × 100 | 200 × 135 |
| Through vias | 4,543 | 2,469 |
| Signal vias including controls | 3,674 | 1,657 |
| Supply and ground vias | 869 | 812 |
| Via centres inside SMD pads | 907 | 0 |
| Routed segments | 31,393 | 14,428 |
| Total track length excluding pours | 32.06 m | 26.76 m |
| Tracks on In2 | 0.30 m | 1.91 m |

Board area grew 68.75%. Via count fell 45.7% and signal vias fell
54.9%. Of the remaining supply vias, 454 serve GND, 305 VCC, 43 3V3,
six 1V1 and four AUX. Preserve short bypass and return connections.
There are 433 footprints, 213 front and 220 back including 98 probe
pads. Both sides require factory assembly. The 68030 still has an
independent [boot path](rom.md) with JP2 fitted and JP1 open.
The northbridge remains standard logic.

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
those paths. The selected route uses 64 more vias and clears those four
screens. VCC ties at U136 and U150 were rerouted after checking filled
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
`placement.pdf` shows front and back assembly views with references.
`positions.csv` contains 335 components in absolute KiCad coordinates
with Y up and excludes probe pads. `drc.json` includes schematic parity.
`bypass.csv`, `spans.csv` and `routing.csv` report bypass placement,
pad-centre tree estimates and actual track geometry respectively.
`make plots` produces local review Gerbers, Excellon files and drill
maps under `build/plots/`. Keep those plots out of production.

## Mechanical assumptions

The following clearances are design reservations. None qualifies a socket.

| Part | Evidence and trial geometry |
| --- | --- |
| U1 | [Motorola UM pp. 14-1, 14-2 and 14-4](parts.md#processor). Mirror the bottom view left to right. A1 is at lower right. A 35.05 mm maximum body sits inside a 38 mm square socket estimate with 42 mm square access. |
| J2 | [Micron 32 MB drawing](../datasheets/simm/mechanical_32.gif), [dimensions](parts.md#simm). Assume a vertical socket at the north edge. Reserve 128 × 14 mm for a 122 × 12 mm housing and latches. A centred 108.20 × 8.98 mm module leaves 9.90 mm per end and 2.51 mm per side. The 25.65 mm module height excludes the socket. No angled insertion sweep was modelled. |
| U3 | [Microchip DS20005022C](parts.md#flash) p. 5 Fig. 4 and p. 27 Fig. 22 specify PH PDIP. [Connfly DS1009 Rev E](../datasheets/connfly-ds1009.pdf) sheet 1 gives 2.54 mm pitch, 15.24 mm rows, 38.10 mm contact span and 0.85 ±0.05 mm holes. Reserve 24 × 46 mm for straight lift. C25 is on the rear. Check finished-hole tolerance, insertion force and programmer orientation. |
| J1, J3, J6–8, JP1–2 | Vertical 2.54 mm headers with top access. Assume cable connections for RTC, SWD and panel. J6 reserves X 181–200, Y 19.35–45.35 mm on both faces for a custom carrier. The entire antenna and its specified clearance must project east of X 200. Reject a carrier requiring host copper removal until the return paths are checked again. |
| J4, J5 | Trial Amphenol 10118193-0001LF and Hirose DM3AT-SF-PEJM5 library shapes. [J4](../datasheets/amphenol-10118193.pdf) sheet 1 shows two plated slots. Its edge line is at Y 135 mm. [J5](../datasheets/hirose-dm3.pdf) pp. 2–4 show the DM3AT pattern. Card travel extends beyond the south edge. Check shell, card detect polarity, plug width, ESD parts and enclosure openings against supplier drawings. |

U1 and J2 assume 0.9 mm drills and 1.6 mm lands. J2 alternates
rows 2.54 mm apart, with 1.27 mm steps along the connector. Contact pitch
alone cannot establish a socket drill pattern. Obtain dimensioned drawings
including locators, keys, retention hardware, tolerances and seating planes.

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
gives 19.00 ns at MA0 against 25 ns and 25.03 ns at WE# against 30 ns.
Including three vias raises the MA0 calculation to 19.16 ns.
The USB DM and DP paths total 12.45 and 14.40 mm across the series
resistors with zero vias. Check pair coupling, length mismatch and
impedance against the actual stackup.

The longest straight supply-pin to bypass-pad distances are 4.409 mm
on U1 and 2.500 mm on U101–200. Use 4.5 and 4 mm respectively as
placement regression limits. These omit return length, vias and inductance.

## Checks and simulation

Layout tests check all 2,635 schematic pins across 663 named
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
   the J6 carrier, supplier antenna rules and mounting hole locations.
   Check [RP2350 Release 9](../datasheets/rp2350-release-9.pdf)
   p. 1327 Fig. 150. U4 now uses the recommended 0.22 × 0.78 mm lands
   and 3.4 mm exposed pad. Confirm mask, paste and exposed-pad treatment.
   Compare U187 with TI [TPS3890](https://www.ti.com/lit/ds/symlink/tps3890.pdf)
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
   power drop and thermal margins. Finish legends and fiducials.
4. Require zero open connections, clean production DRC and schematic
   parity. Inspect plotted copper, drill, mask, paste and assembly layers
   before releasing Gerbers, drills, BOM, positions or assembly drawings.

## Bench checks — open

No board or measurements exist. Record the fitted revisions, captures
and tolerances with each result.

| Procedure | Pass limits |
| --- | --- |
| With power off, gauge U1, J2 and U3 against their approved drawings. Seat and remove each with adjacent parts fitted. Mate all plugs, operate both switches and jumpers, cycle the card and check J6 against the antenna template. | Every pin and locator aligns, zero forced contacts, collisions or interference through the full travel. All latches engage. No host material enters the specified antenna clearance. |
| Check rails at TP2–4 and TP104 against local grounds using the [power sequence](schematic.md#bench-checks--open). Fit JP2. Deskew active probes at TP21–24, U1.E1, U188.1/.13, U129.2, U134.11 and U179.11. Repeat at both clock targets. | Meet all rail limits, period 40–80 ns, phases 19–61 ns, edges ≤4 ns and receiver skew ≤0.5 ns. |
| Capture U1.M5/N4 and U124.2/.3 during alternating reads and writes. Account for probe load. Repeat the [RAM diagnostic](rom.md#bench-checks--open) with U4 held in reset, then absent. | ≤50 pF total per data net including ≤4 pF interconnect and probe. Meet the [bus timing limits](timing.md#bench-checks--open), zero contention, correct vectors and steady success LED after DRAM execution. |
