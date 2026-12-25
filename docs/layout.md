# Routed board

**Fabrication on hold.** The [JLCPCB manufacturing screen](fabrication.md) found violations beyond the project rules.

**Step 11 · Routing complete for the provisional footprints.**
The 160 × 100 mm four-layer board passes KiCad connectivity, DRC and
schematic parity. **Do not fabricate it or order components yet.**
Socket qualification, signal and power integrity and production review
remain open.

## Key findings

- KiCad 9 reports **zero open connections**, zero rule violations and
  zero parity differences. The previous placement had 1,984 opens.
  The check uses the full connectivity graph as well as the DRC report.
- The board has 433 references, 206 front and 227 back, including
  98 probe pads. The routed layout contains 31,393 segments and
  4,543 through vias. Factory assembly must support both sides.
- All schematic references now have matching footprints. Fifty
  [provisional choices](../hardware/README.md#editing-the-schematic)
  include the three removable parts, radio interface and regulator.
  The assumed geometry still needs supplier drawings.
- The RP2354B remains optional for the independent [boot test](rom.md).
  Keep JP2 accessible, fit the interface logic and leave JP1 open.
  The northbridge logic and net assignments are unchanged.

## Copper and process assumptions

The editable source is `hardware/leo68k.kicad_pcb`. Placement and
routing reside in the same board. Routing started from the placement
study, with pad obstacles, connector keepouts and a 0.1 mm search grid.
Iterative rerouting resolved conflicting paths. A final plane fill
exposed an isolated VCC section near the clock logic. Moving two
inner routes and adding a VCC feed restored connectivity.

| Layer | Use |
| --- | --- |
| F.Cu | Front components, signals and local supplies |
| In1.Cu | One connected ground pour with no routed signals |
| In2.Cu | VCC pour and about 300 mm of local routing to cross congested areas |
| B.Cu | Back components, signals and local supplies |

Assume 1.6 mm thickness, 0.075 mm minimum track and clearance,
0.30 mm via lands, 0.15 mm finished drills, 0.075 mm annular rings,
0.20 mm hole-to-hole clearance and 0.50 mm copper setback at edges.
Plane fill clearance and minimum width are 0.08 mm. This requires
an advanced process including filled and capped vias in SMD pads.
The nominal thickness-to-hole ratio is 10.7 to 1. Get explicit
fabricator approval or revise and reroute. Tenting alone is insufficient.
A connected GND polygon cannot establish a local high-frequency return.
Check plane necks, via fences, layer transitions and back routes crossing
In2 discontinuities. Qualify the thin supply paths for peak currents.

## Review files

Run `make check site` using the [hardware tools](../hardware/README.md#local-checks).
Under `build/review/`, `board.pdf` has one page per copper layer.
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
| U3 | [Microchip DS20005022C](parts.md#evidence) pp. 24, 26 Fig. 21 specifies the WH TSOP. Assume a removable 1-to-1 carrier with a 21 × 43 mm body and two 2.54 mm pitch rows 15.24 mm apart. Reserve 24 × 46 mm for straight lift. Verify adapter and programmer wiring independently. |
| J1, J3, J6–8, JP1–2 | Vertical 2.54 mm headers with top access. Assume cable connections for RTC, SWD and panel. J6 reserves X 141–160, Y 19.35–45.35 mm on both faces for a custom carrier. The entire antenna and its specified clearance must project east of X 160. Reject a carrier requiring host copper removal until the return paths are checked again. |
| J4, J5 | Trial Amphenol 10118193-0001LF and Hirose DM3AT-SF-PEJM5 library shapes. J4's edge line is at Y 100 mm. J5 card travel extends beyond the south edge. Check shell, card detect polarity, plug width, ESD parts and enclosure openings against supplier drawings. |

U1, J2 and U3 assume 0.9 mm drills and 1.6 mm lands. J2 alternates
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
| CLK.0 | 15.454 | 1 | 1.85 | 5 | 102 |
| CLK.1 | 20.724 | 3 | 2.49 | 5 | 153 |
| CLK.2 | 22.592 | 2 | 2.71 | 5 | 155 |
| CLK.3 | 29.488 | 5 | 3.54 | 5 | 225 |
| D24 | 23.634 | 2 | 2.84 | 4 | 161 |
| D25 | 30.084 | 3 | 3.61 | 4 | 209 |

D25 leaves only 0.39 pF for three vias, pads, socket, pack and probe.
That allowance may be insufficient. Extract the actual parasitics before
accepting the [interface limits](southbridge.md#electrical-limits).
Check individual receiver delays including U2 skew and unequal loading.

Using the [Step 7 ACT sensitivity calculation](timing.md#buffer-loading)
with routed track capacitance gives 19.76 ns at MA0 against 25 ns
and 24.73 ns at WE# against 30 ns. MA0 alone contributes 7.64 pF,
above the original 5 pF estimate. Recheck load and slew at the
socket with vias and probe included. The USB DM and DP tracks total
18.28 and 16.65 mm across the series resistors, with two vias each.
Check pair coupling and impedance against the actual dielectric stack.

The longest straight supply-pin to bypass-pad distances are 4.409 mm
on U1 and 3.808 mm on U101–200. Use 4.5 and 4 mm respectively as
placement regression limits. These omit return length, vias and inductance.

## Checks and simulation

Eight layout tests check all 2,635 schematic pins across 663 named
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
   p. 1327 Fig. 150. The stock QFN has 0.20 × 0.80 mm perimeter lands versus
   0.22 × 0.78 mm recommended. Confirm paste and exposed-pad treatment.
   Compare U187 with TI [TPS3890](https://www.ti.com/lit/ds/symlink/tps3890.pdf)
   DSE0006A land example (PDF p. 25). L1 uses a size proxy for the
   [specified regulator parts](schematic.md#programming-and-io).
2. Agree a stackup and rules with the fabricator. Check both outer
   signal layers against their references. Size power distribution for the
   measured loads. Keep fast returns continuous and stitch at layer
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
