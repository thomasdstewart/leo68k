# Routed board

**Revision C reference.** See [Revision D](integrated-power.md) for the larger
single motherboard with onboard USB-C power and the [14R review](rev-d-routing.md)
for updated plots, coordinates and assembly risks. Keep both revisions on hold.

**Steps 11, 14F and 14G · Revision C engineering layout.** The 220 × 135 mm board
passes KiCad connectivity, DRC and schematic parity on four copper layers.
**Do not fabricate.** See the [release checklist](fabrication.md) for
remaining mechanical, sourcing, process and electrical checks.

[Revision C](power.md) keeps logic placement and adds 82 vias over
Revision B. LED2–4 share LED1's front row, 4 mm from the south edge.
The [branch checks](board-review.md#indicator-load-check) use the
new lengths. Preserve the [window](board-review.md#visibility-and-placement).

## Key findings

| KiCad board measurement | Original at 97c35b0 | Revision C |
| --- | ---: | ---: |
| Outline, mm | 160 × 100 | 220 × 135 |
| Through vias | 4,543 | 2,716 |
| Signal vias including controls | 3,674 | 1,838 |
| Supply and ground vias | 869 | 878 |
| Via centres inside SMD pads | 907 | 0 |
| Routed segments | 31,393 | 15,885 |
| Total track length excluding pours | 32.06 m | 29.02 m |
| Tracks on In2 | 0.30 m | 2.08 m |

Board area grew 85.625% including the two 10 mm mounting strips. Via count fell 40.2% and signal vias fell
50.0%. Of the remaining supply vias, 480 serve GND, 345 VCC, 43 3V3,
six 1V1 and four AUX. Preserve short bypass and return connections.
There are 479 footprints including four board-only holes, 242 front and 237 back including 98 probe
pads. Both sides require factory assembly. The 68030 still has an
independent [boot path](rom.md) with JP2 fitted and JP1, JP3 and JP4 open.
The northbridge remains standard logic. The [Step 14G power changes](power.md#routed-distribution)
add 14 VCC vias for a back-layer bridge and widen the AUX feed.
[Remote reset](management.md#remote-reset) adds 20 footprints and 52
vias to that layout without moving earlier parts. The front JP3 beside
SW1 is marked FIT TO ENABLE. Q1 goes to pin 1, MR# to pin 2. U202 and U204
are on the front and U201 and U203 on the back. The two timing networks
sit beside U204. The four new VCC bypass distances are 2.34–2.67 mm.
In2 extends VCC from X 215 to 228 over Y 74–110 in absolute KiCad mm.
Inspect the narrower 3V3 path to U4 and the new In2 escape beside U4.39.
The added READY, RUN and request lines all traverse both supply regions.
The original bus timing cases do not qualify these new branches.

[In-system programming](management.md#rom-update) adds JP4, R63 and
R64 on the front and U205–208 with C205–208 on the back. U182 changes
function in place. The update adds 159 vias. D26 now drives U205 and
screens at 49.296 pF, leaving 0.704 pF. Inspect the new branches and
plane clearances at U182. The WE# tree runs 161.17 mm with five vias
and OE# runs 157.627 mm with 18 vias. Check edge quality at U3.
The earlier visual review does not cover this routing.

## Assembly legends

Step 14F keeps four layers and the existing logic placement. R44 moves
2.30 mm east and R47 moves 0.34 mm west for USB routing.
Each IC has a label on its own side, 56 on the front and 57 on the back.
Individual labels keep the circuit role visible when the same part occurs
in several blocks. The [parts table](../README.md#parts) groups identical
schematic values and lists every reference. Use the first page of each
linked TI logic data sheet for the device function and the schematic pin
connections for its role on this board.

| Mark | Meaning |
| --- | --- |
| RST | Optional hardware-qualified management reset on Power. |
| DRAM, REF, CTRL, I/O | DRAM controller, refresh, local control and peripheral interface sheets. U127–128 isolate refresh on the DRAM sheet. |
| U143 CTRL · 74AHCT14 · HEX ST INV | Six Schmitt-trigger inverters. Two condition supply good. [TI SCLS246T p. 1](https://www.ti.com/lit/ds/symlink/sn74ahct14.pdf) |
| U101 DRAM · 74AHCT273 · OCTAL D FF | Eight D-type flip-flops with clear. U101 holds sequencer stages Q0–7. [TI SCLS375G p. 1](https://www.ti.com/lit/ds/symlink/sn74ahct273.pdf) |
| 4x2, OC, SIPO, XCVR | Four 2-input gates, open collector, serial-in parallel-out, transceiver |

U2, U129, U136 and U177 have room for the reference and block only.
The other 109 show the part family, with a function where space permits.
Both faces use 0.8 mm lettering and 0.15 mm strokes for the new marks.
J1–8, JP1–4, SW1–2, X1 and Y1 are labelled too. Test the final
silkscreen after mask clipping and assembly. Keep the four LED legends
and cathode marks clear.


### External controls and pin legends

**Step 14J.** Read the front with J7 at the top. The “1” marks the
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
J1 LOOM receives the [regulated panel outputs](usb-power.md). Never connect VBUS here.
J4 carries USB data and VBUS sense. The arrow at J5 points into the
card socket. The lower-right legend gives the initial clock, diagnostic
and normal shunt settings and the two [CDC roles](management.md).

| Control | Action |
| --- | --- |
| SW1 or JP1 | Assert MR# at U187. Reset the 68030 and then U4 via U197, U192 and R37. JP1 holds both in reset. |
| SW2 | Hold through reset release to enter the RP USB bootloader. It does not reset the board by itself or reprogram U3. |
| JP2 | Ground RP_RUN. Fit only this shunt for the standalone test ROM. |
| JP3 | Enable the qualified remote reset path. Leave open except during service. |
| JP4 | Permit ROM writes subject to software arming. Leave open for write protection. |

Power down before changing shunts. Run with all four open for normal
monitor and NetBSD use. Recheck labels after connector and mounting
changes. The 14J board edits affect only front silk including the
R38 label position. The layout tests check the net under each legend,
alignment, control text and minimum stroke. The review uses rendered
artwork. Physical print and access remain open.

### Resistors and capacitors

Each of the 60 resistors and 161 capacitors has its reference on the
component side. The larger text beside the part is the silkscreen.
The small reference inside the outline appears only on the assembly
drawing. **198** also show their value. Look up the other 23 by reference
in the BOM or schematic. These are R1, R2, R14, R17, R27, R39, C6, C7, C8, C9, C23, C32,
C33, C39, C41, C101, C102, C106, C134, C172, C177, C183 and C188.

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
TP104 on the 1V1 rail is 38.792 mm from the left and 113.756 mm from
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
`positions.csv` contains 377 components in absolute KiCad coordinates
with Y up and excludes probe pads and mounting holes. `drc.json` includes schematic parity.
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
release. Use the [four M3 standoffs](mechanical.md#corner-mounting).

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
| CLK.2 | 22.312 | 2 | 2.68 | 5 | 153 |
| CLK.3 | 30.976 | 4 | 3.72 | 5 | 224 |
| D24 | 26.144 | 1 | 3.14 | 4 | 166 |
| D25 | 26.402 | 1 | 3.17 | 4 | 168 |

Allowing 0.30 pF per via leaves 0.563 and 0.532 pF on D24 and D25
for the socket, pads, resistor pack and probe. This is a sensitivity
assumption. Extract actual parasitics and confirm receiver delays and
U2 skew before accepting the [interface limits](southbridge.md#electrical-limits).

The [Step 7 ACT screen](timing.md#buffer-loading) with track load alone
gives 18.95 ns at MA0 against 25 ns and 25.11 ns at WE# against 30 ns.
Including four vias raises the MA0 calculation to 19.18 ns.
CLK.3 has only 5 − (30.976 × 0.12 + 4 × 0.30) = **0.083 pF**
left in its wiring allowance. Include pad, barrel, package and probe
effects in extraction. A passive probe can invalidate this budget.

The 119 pairs in `bypass.csv` use the centres of the supply pads.
The maximum is 4.409 mm on U1 and 3.212 mm on U101–208 (U206).
U3.32 to C25.1 is 2.485 mm. Use a 4.5 mm placement limit for U1 and
4 mm for the others. See the [pin audit](review-findings.md).
These distances omit return length, vias and inductance.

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
| CLK.2 | 0.53 | 1.95 | Check the TP23 stub |
| CLK.3 | 1.18 | 1.91 | Check ACK2 and four transitions |
| D24 | 0.58 | 1.34 | Review U1.M5 to U124.2 and branches |
| D25 | 0.55 | 1.90 | 17.56 mm over VCC and zero over 3V3 |

Use `plane-spans.csv` alongside `planes.csv` to locate the sampled
intervals. These are **KiCad page coordinates** in mm, X right and Y
down, viewed from the front for every layer. The upper left board corner
is (50, 50). Endpoints are rounded sampling boundaries within individual
track segments. Adjacent spans can continue across a bend or a branch.

- CLK.2 now joins the via at (168.1, 116.6) directly from U134.
  READY and RESET# pass south of the old diagonal on In2. The 2.26 mm
  gap is gone. Of the 1.95 mm remaining, 0.60 and 0.49 mm lie on the
  TP23 stub across READY/RESET# and REF. The rest falls at clock vias.
- CLK.3 changes sides at (170.16, 100.39) by U177.11. Moving TC6 and
  adjusting the nearby escapes removes the 1.41 mm gap. The back trace
  still passes over ACK2 near (168.9, 99.9) for 0.49 mm plus via gaps.
- D25 retains its original length. End the 3V3 zone at Y 74.30 and
  connect U189 through a 1.43 mm front link between supply vias.
  This removes both rail crossings. The shorter 3V3 branch along
  Y 73.55 also moves the boundary away from FD0 at Y 74.10.

### Return paths across the board

Run `make jlc-review`. Inspect `all-planes.csv` and `all-plane-spans.csv`
under `build/jlcpcb/`. The whole-board pass uses the same sampling for
the ten nets above and at most 0.25 mm intervals elsewhere. Project In2
tracks onto In1 to locate ground gaps, even though the 1.2612 mm core
separates them. Treat each projection as a clearance screen. It cannot
establish a low-inductance return or account for a split beside the trace.

`transitions.csv` lists all 1,838 signal vias, the closest GND via
and one capacitor per plane rail. Select the capacitor with the smallest
distance to its farther pad from the signal via. For the 11 clock and
D24–25 vias the largest GND distance is 3.068 mm at CLK.3 (178.1, 99.4).
The largest VCC bypass radius is 5.347 mm to C13 at CLK.0 (158, 111.5).
D25 has C182 within 4.922 mm. Distances are planar. Verify the actual
loop through the planes, capacitor pads and vias. A GND stitch alone
cannot transfer return current between GND and a supply. Check isolation
before adding any bypass across rails.

**Step 14G geometry.** `build/verification/returns.csv` summarises
547 signal nets and locates the longest single sampled gap per net.
The 52 nets sampling both supplies include FD0 at the U189 branch.
These lengths include stubs. Adjacent gaps can span more than one
track segment. Use the individual spans to inspect continuity.

| Signal | Total over gaps, mm | Longest segment over a gap, mm |
| --- | ---: | ---: |
| Q0 | 26.26 | 6.91 from (143.41, 148.71) to (148.30, 153.60) |
| LOWROM | 9.43 | 4.15 at X 140 |
| A2 | 18.18 | 4.06 at X 139.6 |
| FD0 | 4.54 | 0.98 by (185.6, 76) |
| CLK.0 / .1 / .2 / .3 | 1.18 / 1.50 / 2.48 / 3.09 | 0.30 / 0.30 / 0.60 / 0.49 |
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

**Revision D USB-C update.** From U4.66/.67 through R46/R47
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

## Checks and simulation

Layout tests check all 2,818 schematic pins across 707 named
nets including individual NC nets, socket orientation, service envelopes,
placement and routing rules, ground connectivity, bypass distances,
trace estimates and exports. `make parity` runs the same strict KiCad
comparison used by CI. No exclusions are applied.

`make timing` repeats the [Step 7 event simulation](timing.md#results)
at 16 and 25 MHz using its original budgets. The 0.5 ns CIIN# setup
margin at 25 MHz and the 0.5 ns receiver skew limit need particular care.
Field extraction and signal integrity simulation remain open.

### Plot inspection

Compared the four copper plots, PTH and NPTH drill maps and both assembly
views with the mask, paste and legends. The Gerbonara readback of
`make plots` found 3,154 plated features and three non-plated locators.
It warned about the KiCad absolute-coordinate G90 after the drill header.
Verify the origin and the four J4 slots again on the final panel files.
At 20 pixels/mm the nominal mask and legend images had no overlapping
pixels on either face. This is a finite-resolution check. The nine
U4 paste windows, pin-one mark and four indicator marks are visible.
The JLC export checks all 98 probe references on the correct legend and
mask layers and excludes them from paste. No board fiducials are fitted.
Request three asymmetric non-collinear marks per face on panel rails
and supplier approval of local alignment at U4. If local fiducials are
required, revise the layout before release. Check harness access and
printed marks on hardware.

## Before fabrication

1. Qualify every footprint, effective capacitor value and socket. Confirm
   the J6 carrier, supplier antenna rules and standoff fit.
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
| With power off, inspect both populated faces under magnification against the assembly PDF. Read each legend and check orientation, LED windows and probe access with the harness fitted. | All 113 IC references and 16 connector, jumper, switch and clock labels legible on the correct side. All 24 header pin legends align with the wired contacts. All 221 R/C references and 18 network labels readable. Each pack dot matches the pin 1 mark. No ink on exposed pads, clipped characters, reversed marks or blocked service points. |
| With power off, gauge U1, J2 and U3 against their approved drawings. Seat and remove each with adjacent parts fitted. Mate all plugs, operate both switches and jumpers, cycle the card and check J6 against the antenna template. | Every pin and locator aligns, zero forced contacts, collisions or interference through the full travel. All latches engage. No host material enters the specified antenna clearance. |
| With power disconnected, use the test point CSV on each face. Check TP2 against J1.1 and J1.3, TP3 against J1.5, TP4 against J1.7, TP25 against J1.2 and TP104 against C26.1. Check each remaining pad against its schematic net. Check access with the intended probe and fitted hardware. | All 98 labels uniquely identify the correct pad. No missing or mirrored numbers, obscured marks, probe slips or contact with adjacent copper. Verify continuity to an independent node on each accessible net. |
| Check rails at TP2–4 and TP104 against local grounds using the [power sequence](schematic.md#bench-checks--open). Fit JP2. Deskew active probes at TP21–24, U1.E1, U188.1/.13, U129.2, U2.7, U134–136.11, U144.11 and U179.11. Repeat at both clock targets. | Meet all rail limits, period 40–80 ns, phases 19–61 ns, edges ≤4 ns and receiver skew ≤0.5 ns. |
| Capture U1.M5/N4 and U124.2/.3 during alternating reads and writes. Account for probe load. Repeat the [RAM diagnostic](rom.md#bench-checks--open) with U4 held in reset, then absent. | ≤50 pF total per data net including ≤4 pF interconnect and probe. Meet the [bus timing limits](timing.md#bench-checks--open), zero contention, correct vectors and steady success LED after DRAM execution. |
| On the agreed stack, measure the differential coupon by de-embedded TDR. Inspect U4.66/.67, R46/R47 and J4 A7/B7 and A6/B6 with a low-capacitance differential probe. Run sustained bidirectional full-speed USB traffic while toggling the bus. | Coupon 81–99 Ω, pass the full-speed eye mask at the applicable test plane, no errors or disconnects. Repeat [hot-plug and protection checks](power.md#bench-checks--open). |
