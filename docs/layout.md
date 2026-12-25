# Board placement

**Step 11 · In progress.** The two-sided placement study is unrouted.
Do not order a PCB or parts from these files.

## Key findings

- The trial packages fit the four-layer 160 × 100 mm outline in plan view.
  There are 206 references on the front and 227 on the back, including
  98 probe pads across the two faces. Factory assembly must support both sides.
- KiCad 9 reports no placement violations. **1,984 connections remain open.**
  The CLI listed only 499. The full count comes from the board connectivity
  graph. The production PCB still contains only the outline.
- The [schematic](schematic.md) supplies 383 footprint assignments. The other
  50 are trial choices in `hardware/placement.csv`. The riskiest assumptions
  are the three removable parts, the radio module and the regulator layout.
- The RP2354B remains optional for the independent [boot test](rom.md).
  Keep JP2 accessible, fit the interface logic and leave JP1 open.
  No net or logic changes were needed.

## Review files

Run `make layout` using the [hardware tools](../hardware/README.md#local-checks).
Open `build/review/layout/study.kicad_pcb` with its adjacent trial library
or inspect `placement.pdf`. The second page looks at the back of the board.
References are on the assembly layers. Production silkscreen is pending.

Edit the CSV to change placement. Coordinates are footprint anchors in mm
from the upper left, right and down positive, viewed from above. B flips
top to bottom before setting KiCad rotation. The generated board is replaced
on each run. The review directory contains the schematic BOM and netlist.
The layout subdirectory adds KiCad's `positions.csv` for 335 parts (absolute
KiCad origin, Y up, probe pads excluded), `drc.json`, `spans.csv` and
`bypass.csv`. Do not feed these positions to a placement machine.

## Mechanical assumptions

The following clearances are design reservations. None qualifies a socket.

| Part | Evidence and trial geometry |
| --- | --- |
| U1 | [Motorola UM pp. 14-1, 14-2 and 14-4](parts.md#processor). Mirror the bottom view left to right. A1 is at lower right. A 35.05 mm maximum body sits inside a 38 mm square socket estimate with 42 mm square access. |
| J2 | [Micron 32 MB drawing](https://www.pjrc.com/mp3/simm/mechanical_32.gif), [dimensions](parts.md#simm). Assume a vertical socket at the north edge. Reserve 128 × 14 mm for a 122 × 12 mm housing and latches. A centred 108.20 × 8.98 mm module leaves 9.90 mm per end and 2.51 mm per side. The 25.65 mm module height excludes the socket. No angled insertion sweep was modelled. |
| U3 | [Microchip DS20005022C](parts.md#evidence) pp. 24, 26 Fig. 21 specifies the WH TSOP. Assume a removable 1-to-1 carrier with a 21 × 43 mm body and two 2.54 mm pitch rows 15.24 mm apart. Reserve 24 × 46 mm for straight lift. Verify adapter and programmer wiring independently. |
| J1, J3, J6–8, JP1–2 | Vertical 2.54 mm headers with top access. Assume cable connections for RTC, SWD and panel. J6 reserves X 141–160, Y 19.35–45.35 mm on both faces for a custom carrier. The entire antenna and its specified clearance must project east of X 160. Reject a carrier requiring host copper removal until the return paths are checked again. |
| J4, J5 | Trial Amphenol 10118193-0001LF and Hirose DM3AT-SF-PEJM5 library shapes. J4's edge line is at Y 100 mm. J5 card travel extends beyond the south edge. Check shell, card detect polarity, plug width, ESD parts and enclosure openings against supplier drawings. |

U1, J2 and U3 assume 0.9 mm drills and 1.6 mm lands. J2 alternates
rows 2.54 mm apart, with 1.27 mm steps along the connector. Contact pitch
alone cannot establish a socket drill pattern. Obtain dimensioned drawings
including locators, keys, retention hardware, tolerances and seating planes.

## Calculations

For a placement comparison, assume 50 Ω and 6 ps/mm on the outer layers.
For a lossless line the capacitance per length is delay per length divided
by impedance, or 0.12 pF/mm. Sum Manhattan distances on a minimum spanning
tree of pad centres, including probe and resistor pack pads. This estimate
can change in either direction with shared branches, diagonals and detours.

| Net | Tree (mm) | Trace estimate (pF) | Wiring and probe budget (pF) |
| --- | ---: | ---: | ---: |
| CLK.0 | 21.08 | 2.53 | 5 |
| CLK.1 | 25.24 | 3.03 | 5 |
| CLK.2 | 25.46 | 3.06 | 5 |
| CLK.3 | 34.53 | 4.14 | 5 |
| D24 | 24.44 | 2.93 | 4 |
| D25 | 27.18 | 3.26 | 4 |

D25 leaves only about 0.74 pF for all other interconnect effects.
Extract socket, pack, via, pad and probe loading before accepting the
[interface limits](southbridge.md#electrical-limits). Tree totals cannot
establish receiver skew. Recalculate individual flight times at the chosen
stackup and include driver skew, edge rates and unequal loads.

The longest straight supply-pin to bypass-pad distances are 4.409 mm
on U1 and 3.808 mm on U101–200. Use 4.5 and 4 mm respectively as
placement regression limits. These omit return length, vias and inductance.

## Checks and simulation

`make check` regenerates the study. Seven placement tests check all
2,635 schematic pins across 663 named nets including individual NC nets,
socket orientation, service envelopes, KiCad placement rules, bypass
distances, estimated trace loads and exports. These tests cover the trial
geometry. Run strict `make parity` after populating the production board.

`make timing` repeats the [Step 7 event simulation](timing.md#results)
at 16 and 25 MHz using its original budgets. The 0.5 ns CIIN# setup
margin at 25 MHz and the 0.5 ns receiver skew limit need particular care.
Post-route timing and signal integrity simulation remain open.

## Before fabrication

1. Qualify every footprint, effective capacitor value and socket. Confirm
   the J6 carrier, supplier antenna rules and mounting hole locations.
   Check [RP2350 Release 9](https://datasheets.raspberrypi.com/rp2350/rp2350-datasheet.pdf)
   p. 1327 Fig. 150. The stock QFN has 0.20 × 0.80 mm perimeter lands versus
   0.22 × 0.78 mm recommended. Confirm paste and exposed-pad treatment.
   Compare U187 with TI [TPS3890](https://www.ti.com/lit/ds/symlink/tps3890.pdf)
   DSE0006A land example (PDF p. 25). L1 uses a size proxy for the
   [specified regulator parts](schematic.md#programming-and-io).
2. Agree a stackup and rules with the fabricator. Plan outer signal
   layers over two ground references. Size power distribution for the
   measured loads. Keep fast returns continuous and stitch at layer
   changes. Follow RP2350 pp. 410–413 Figs. 25–28 for the switching loop,
   plane cutout and feedback. Keep unrelated traces away from the cutout.
3. Route, extract and recheck all [timing budgets](timing.md), especially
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
