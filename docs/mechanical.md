# Mechanical interfaces

**Drawing review complete. Fabrication remains on hold.**
The board uses individual receptacles for U1 and a keyed TE socket
for J2. See the [layout](layout.md) for plots and assembly risks.
The [59 assignments](../hardware/footprints.csv) are design choices.
[Socket quantities](../hardware/sockets.csv) are separate from the
removable devices. Only the U3 socket enters the [factory BOM](sourcing.md#procurement). Require physical evidence before release.

## Key findings

- The stock 128-way PGA socket has the wrong inner contacts. The
  U1 design needs a positioning fixture and an insulating spacer. **Confirm
  the usable contact depth with Mill-Max before accepting this design.**
- J2 takes the tin/lead **MT16D832M-6** to match the socket plating. See
  the [sourcing holds](qualification.md#sockets-and-equipment).
- J1 is a test point bank. Never connect a supply to it. J9 takes power.
- Dimensions are mm, component side up. For component and harness
  dimensions keep the placement grid with X east and Y south from
  KiCad (60, 40). **Add 20 to Y** to measure from the northwest
  corner. The mounting drawing, LED window and probe map already
  measure from that corner. Z is height above the component face. Enclosure,
  carriers, plug bodies and cable limits are design requirements pending
  actual mating drawings. Board thickness target is 1.60.

## Sockets and calculations

### U1 processor

**Revision E tool clearance.** The 42 × 42 square service area was
a tool allowance. X1, C8, R70, R77 and R78 enter its east edge by up to
1.275. None overlaps the 35.052 maximum CPU body (1.380 inches)
or 35 square spacer. X1 starts at KiCad X 155.725, leaving 2.199
from the nominally centred maximum body.

Use straight insertion with a guided pressure plate. For extraction,
engage opposite **north and south** faces with a parallel lift.
Require the entire moving assembly including jaws to fit **37 east–west
by 41 north–south** throughout travel. Reserve 0.50 per side for total
relative error including jig, socket, component placement and tilt.
The resulting 38 × 42 check spans KiCad X 117–155 and Y 76–118 and
leaves another 0.725 at X1. Keep the original square as a regression
check for incompatible tools. Avoid east-side leverage. A full-width
42 square extractor will clash. Confirm tool drawings, available grip,
force and supported vertical travel before use. A failed fit requires
a revised fixture or placement and a fresh clock check.

![Top view of the U1 extractor clearance gauge](u1-clearance.svg)

Print the [clearance gauge](u1-clearance.svg) at actual size and check
its 10 mm scale. Centre the swept outline on U1 on a 1:1 assembly
drawing. Reject any intrusion into the 38 × 42 area. A centred maximum
body projects only (35.052 − 35)/2 = 0.026 beyond the spacer on each
side and a smaller body may have no lip. Do not depend on hooks under
the ceramic. Check a padded parallel side grip against supplier force
limits before use. After delivery, support the socket area, measure
insertion and lift loads and stop at any slip, tilt, board deflection
or supplier limit. Recheck pins, solder joints and contact continuity.
Keep physical fit open until those limits and measurements exist.

[Motorola UM pp. 14-1, 14-2 and 14-4](../datasheets/mc68030um-16-section-14-ordering-info-and-mechanical-data.pdf)
show a bottom view. Mirror columns for the board top. A1 is southeast,
N13 northwest. Triangles mark U1.A1 and J2.1 on the assembly and silk layers.
Keep the physical NC contacts. In the inner seven columns,
K and D have pins 4, 5 and 10, F has 4 and 10, H has none.
Reject [510-93-128-13-041001 p. 4](../datasheets/mill-max-510-128.pdf).
Its 128-13-041 diagram splits the two intermediate contacts across two
rows. Rotation cannot align all 128.

Use 128 [Mill-Max 1001-0-15-15-32-14-04-0](../datasheets/mill-max-1001.pdf)
low-force receptacles on the 2.54 grid. Pages 1–4 specify 0.381–0.660
mating diameter versus Motorola 0.44–0.55. Use the **alternate solder
tail** mount on p. 3, 0.610 finished PTH in a 1.60 land. The 1.448
press fit is for a different mounting method. Request 0.61 ±0.03 finished
for the 0.508 ±0.051 tail. Minimum diametral clearance is 0.021 before
positional error. Require a plated coupon and fixture trial. Do not solder
with the CPU installed. Hold the flanges level with a removable alignment
jig until cool. Prevent solder wicking into the contacts.

The p. 1 section shows 3.71 to the bore floor and 2.34 to the contact
region. The p. 2 table says 0.371 hole depth. **These disagree.** Obtain
a controlled drawing and minimum engagement, force and wipe limits.
Conditionally, a 1.65 ±0.05 spacer over the flanges leaves 4.32 − 1.70
to 4.95 − 1.60 = 2.62–3.35 engagement. Against the section with ±0.13
length tolerance this leaves 0.15 beyond 2.47 and 0.23 before 3.58.
Establish the seated stack including coplanarity. Reject any bottoming
or incomplete contact. Allow Z 11 for 4.191 + 0.13 + 1.70 + 3.81 plus
assembly allowance. Reserve X 57–95, Y 36–78 for straight extraction.

The local HOLD archive contains **U1-spacer.svg**, a top-view review
template generated from the pads. Use a rigid nonconductive 35 square
sheet, 128 holes Ø1.10 ±0.05, position error ≤0.10, A1 marked.
The holes clear the leads and are smaller than the 1.778 flanges.
Verify the 10 mm scale. Keep extraction force off the board and use
even lift on the north and south sides. Include the receptacles in the
capacitance extraction. See the [CIIN# sensitivity check](timing.md#revision-e-driver-loads).

### J2 memory

[TE drawing 5822021 Rev B1, sheet 1](../datasheets/te-5822021.pdf),
**72-position −4 row**, socket side turned 180°. Pin 1 and the small end
post are west. Relative to (69, 9), start at (−47.625, −1.27), step X by
1.27 and add 5.08 after pin 36. Odd contacts are north, even south.
This gives 44.45 per group, 6.35 across the key and 95.25 overall.
Use 72 finished Ø1.02 ±0.08 PTHs. The three unplated locating holes
at Y 9 are Ø1.63 at X 13.12 and 69, Ø2.41 at X 124.88.
Both locator sizes require ±0.03. Obtain written process acceptance.
[AMP 114-1061 pp. 2–5](../datasheets/amp-114-1061.pdf) gives a family
board thickness of 0.062 ±0.005 in (1.448–1.702). Request 1.60 ±0.10.

TE notes 4 and 6 specify matte tin contacts and recommend tin/lead over
nickel on the module. Select [Micron M-6, FPM table](../datasheets/simm/mt16d832.htm),
without the EDO suffix. Require documented plating thickness and
lead compliance for the intended use. The [module drawing](../datasheets/simm/mechanical_32.gif)
matches the 1.19–1.37 card thickness, 95.25 contact span and nominal
107.95 length. Check the actual latch holes and chip setbacks. Section
X–X has 9.14 minimum opening versus 8.98 maximum populated width, only
0.16 total difference. This alone cannot establish fit at the slot.

Keep X 5–133 and Y 2–16 clear on the board. The nominal 115.57 housing
has 6.215 at each end within that reservation. Remove the north cover
and approach from the latch side. [AMP 408-9413 pp. 2–3](../datasheets/amp-408-9413.pdf)
describes approximately 30° insertion for the vertical family. At 30°
the projected half-envelope is 25.65 sin(30°) + 4.49 cos(30°) = 16.71.
Allow 18 from the **slot axis** towards the open edge, with the cover
off and free space outside the board. Seat first and then rotate. Check
the actual pivot offset, latch travel and module components on a sample.
Reserve Z 42 in use (14.61 socket maximum + 25.65 module plus clearance)
and unrestricted access for removal.

### U3 flash

[Connfly DS1009 Rev E, sheet 1](../datasheets/connfly-ds1009.pdf), 32W,
straight tails, gives 38.10 span, 15.24 rows and 0.85 ±0.05 plated
holes. A 0.65 × 0.20 maximum tail has a 0.680 diagonal versus 0.80
minimum hole. Gauge position and size after plating. Allow 41.14 × 18.08
maximum socket body. [Microchip fig. 22, p. 27](../datasheets/sst39sf040-ds20005022c.pdf)
gives 1.655 in maximum length before flash. Including 0.010 in per end
gives 42.55. The 24 × 46 lift area centred at (19.62, 67.05) leaves
1.72 at each end. Use side grips, lift vertically with cover off, reserve
Z 14 seated and match pin 1 northwest to the programmer. C25 is on the rear.

## Remaining assignments

The [drawing index](../datasheets/README.md#mechanical-drawings)
links the source files. Values called out as reservations include design
allowances. Confirm the exact ordered suffixes, assembly processes,
courtyards and heights with the supplier.

| Reference | Drawing and board comparison | Height or fit requirement |
| --- | --- | --- |
| C1 | TDK C series PDF pp. 3, 46, 5750, lands 1.8 × 5.4 | Reserve 3.5. The 280 example is 2.80 ±0.30. Confirm the T000E suffix. |
| C2 | Murata GRM32 p. 1, 3225, lands 1.15 × 2.7 | 2.70 max |
| C3, C20, C49 | Samsung CL PDF pp. 4–5, CL31 3216, lands 1.15 × 1.8 | Reserve 2.0 for H. Require exact KAH drawing. |
| C24, C50 | Samsung CL PDF pp. 4, 28, CL32 3225, lands 1.15 × 2.7 | 2.70 max |
| C26–28, C41 | Yageo PDF pp. 3, 6, 2012, lands 1.0 × 1.45 | 1.45 max. Confirm C27 thickness. |
| RN1–16, RN17–18 | Fenghua pp. 63–64 and network PDF pp. 1–2. Type A, common 1 at dot, eight branches, 2.54 pitch, body ≤22.82 × 3.00 | 5.08 max. Ø0.90 ±0.05 PTH vs 0.695 max lead diagonal |
| SW1, SW2 | PTS810 p. B–32, outer span 5.2, inner gap 3.1, row pitch 2.15. Contacts common along each row | Reserve 3 high, 4 × 4 centred plunger access. Keep clear of TP7. |
| X1 | Abracon ASEDV p. 5, lands 1.4 × 1.0 on 2.2 × 1.6 centres | 1.20 max, pin 1 AUX |
| Y1 | Abracon 456603 p. 2, lands 1.4 × 1.1 on 2.2 × 1.6 centres | Reserve 0.8. Use pin order, chamfer can vary. |
| LED1–4 | Kento PDF p. 2, 0.70 square lands, gap 0.70. Local pad 1 is cathode, match the green cathode mark to pad 1 | 0.60 ±0.10, see [window limits](board-review.md#visibility-and-placement) |
| L1 | Abracon Rev A p. 4, lands 1 × 1.6, gap 1, mark at pad 2 | Reserve 1.3. See the [switching loop](power.md#layout-and-stencil). |
| U4 | [RP2350 release 9 p. 1327 fig. 150](../datasheets/rp2350-release-9.pdf), 0.22 × 0.78, exposed 3.4 square | Reserve 1.2. Require fine-pitch and paste approval. |
| U5 | [TI DBV0005A PDF p. 41](https://www.ti.com/lit/ds/symlink/sn74lvc1g17.pdf), 1.1 × 0.6 on 2.6 row centres, 0.95 pitch | 1.45 max |
| D1–3 | [TI DPY0002A pp. 34–36](https://www.ti.com/lit/ds/symlink/tpd1e05u06.pdf), 0.30 × 0.50 on 0.70 pitch | 0.45 max, pad 1 to connector line |
| U187 | [TI DSE0006A PDF p. 25](https://www.ti.com/lit/ds/symlink/tps3890.pdf), width 0.25, length 0.8 at 1 and 0.7 elsewhere, pitch 0.5 | 0.80 max. Confirm mask and paste. |

### Harness and enclosure

- **J1 and J10** — Keep the rail test bank and programming pads bare.
  Provide insulated vertical probe clearance and isolate them from the
  lid. Use the [J10 fixture](sourcing.md#j10-fixture-and-acceptance)
  before applying the full J9 input.
- **J3, J6–8, JP1–4** — XFCN PZ254V-11 sheet 1. 2.54 pitch and 0.64 square
  tail, single rows of six or two, 2.5 body and 6.1 ±0.2 free post.
  Reserve Z 10 unmated. Mark pin 1. Use dedicated mating guides and
  remove cables vertically. Reserve Z 25 for plugs. JP2 fitted and
  JP1, JP3 and JP4 open must be possible with the RP held in reset.
  JP4 pin 1 is at X 138.9, Y 9.85. Use a vertical insulated tool and
  gauge the WRITE shunt against C1, C6 and the SIMM before release.
  JP3 pin 1 is at X 158, Y 19.5. Reserve X 155.65–160.35,
  Y 17.15–24.39 for vertical shunt access. Check finger or tool
  clearance to SW1 before approval. Change shunts with power off.
- **Q1** — [JSCJ 2N7002](../datasheets/jscj-2n7002.pdf) SOT-23,
  gate 1, source 2 and drain 3. Check orientation and the exact
  land drawing with the assembly house.
- **J6** — Keep X 181–210, Y 19.35–45.35 free on both faces apart
  from J6. Use a supported overhanging carrier. Its antenna **and entire
  vendor keepout** must lie east of grid X 210, clear of posts, walls and
  cables. Require a carrier drawing before release.
- **J8** — Require the plug within X 173.25–191.45, Y 9.25–14.75.
  Rise vertically, cross above J7 at Z ≥27 and leave north below Z 40.
  Limit the bend and strain relief to that volume. Disconnect J8 before
  servicing J7. A flat exit at board level would hit J7.
- **J4 and J9** — [GCT USB4105 drawing](https://gct.co/files/drawings/usb4105.pdf).
  Use the [local footprint](https://github.com/thomasdstewart/leo68k/blob/main/hardware/supply/README.md) as the current
  dimensional assumption pending vendor overlay. Each socket uses two Ø0.65
  posts and four plated 0.60 slots, one 1.40 and one 1.70 long per side.
  Centre J4 at X 171.8, Y 131.325, leaving X 165.9–177.7 open south.
  J9 faces north at board X 22. Check plug shells and strain relief in both orientations.
- **J5** — [Hirose DM3AT pp. 1–4](../datasheets/hirose-dm3.pdf),
  1.68 high, 1.1 signal pitch. Five top copper exclusions. Detect B
  (9) is normally open to A (10, ground), shell 11 grounded. Keep
  X 178.65–194.5 open south. From the housing rear, overstroke, lock and
  eject are 16.75, 17.55 and 21.55. Allow 4.80 total travel and
  leave the edge exposed for finger access.

## Corner mounting

Use the [dimensioned enclosure drawing](../hardware/mounting.svg).
The 204 × 155 outline starts at KiCad (60, 20). H1–4 centres are
(4.6,17.65), (199,17.65), (4.6,150), (199,150) from that corner.
Four Ø3.40 ±0.10 unplated clearance holes on 194.4 × 132.35 centres have no chassis bond.
Specify ≤0.10 combined screw-to-hole offset. The smallest 3.30 hole
around a 3.00 thread leaves 0.15 radial clearance. With 0.10 edge
registration error the largest hole leaves ≥2.75 of laminate to the edge.

Fit [M3 nylon hardware](../hardware/build-list.csv), 10 high female
posts, Ø6 maximum base and head, Ø7 maximum washers and slim Ø8
maximum driver. Reserve Ø8 through the full height on both faces.
Check washer and head tolerances including offset. A 6 screw through
0.5 washer and 1.6 board gives 3.9 nominal engagement. Gauge both
thread depths. Avoid bottoming and use the hardware maker’s torque
limit. Keep ≥6 clear underneath for rear parts and insulation and a
removable lid above Z42 except over the recessed indicator window.

The hole pads enforce 2.3 clearance to copper on all layers. The west pair clears
J2 insertion. The east pair clears the overhanging radio carrier,
J3 probe, J5 travel, solder tails and startup legend. Keep the antenna
and vendor keepout beyond the east edge. Recheck the carrier reach.
Support U1, J2 and U3 locally during insertion with a relieved insulating
fixture matched to the rear assembly. The four posts alone cannot
guarantee acceptable flex under insertion loads.

## Verification

Run `make mechanical indicators` for drawing checks. Run
`make -k check site snapshot jlc-review` for the integrated review. Tests compare board pads
with the independent grid rules, check NPTH keying, header order, service
and mounting clearances, window margins and the spacer template. The review pack checks the metric drill exports for the three J2
locators, four M3 clearances, all eight USB-C slots and socket tool counts.

**Simulation.** The [routed electrical sweep](fabrication.md#simulation-and-software-review)
and independent boot models exercise the changed layout and logical
interfaces separately. No insertion force, solder, RF, thermal or 3D
collision simulation has been performed.

## Bench checks — open

No samples or measurements. Record board hash, lot, drawing revision,
instrument resolution and worst result for each check. With power off,
use a pin gauge or optical comparator and a current-limited continuity
meter. Use bare coupons for isolated-contact measurements.

| Probe or operation | Pass condition |
| --- | --- |
| Gauge H1–4, seat all posts without preload and check both faces. On an unpowered sample measure centre and socket deflection with a dial indicator during supported insertion. Probe isolated chassis hardware to all rails and ground. | Hole and position limits above, ≥6 mm rear clearance, no contact, no force to align, ≥10 MΩ isolation at 5 V, provisional ≤0.5 mm peak and ≤0.1 mm permanent deflection. Require socket supplier approval. |
| Gauge all U1, J2, U3, RN and header holes after plating. Measure thickness and compare both drill files. | All sizes and positions within the limits above and the applicable drawings. No forced tails. Three J2 NPTHs, no copper or plating inside. |
| Trial U1 on a coupon with a dummy PGA before the CPU. Measure flange coplanarity, spacer seating and force over the full stroke. Kelvin probe each pin to its tail. | Supplier depth and force limits confirmed and met. No bottoming, bent pins or lifted barrels. All 128 paths ≤10 mΩ each after fixture subtraction. |
| Align J2.1 to the cutout. Tilt, seat, latch and remove with adjacent parts fitted. Probe each of 72 contacts to its own tail on a test card. | Correct key, both latches seat together, no collisions or scraping, continuity <1 Ω on each path, isolated neighbours >1 MΩ. |
| Insert and extract U3, gauge pins 1/16/17/32, read the flash externally. | No rocking, lift obstruction or bent leads. All 32 paths continuous, socket ≤20 mΩ per contact. Exact ROM byte comparison. |
| Power off. Check J9 plug access and isolation of J1 from the enclosure. Cycle J3–8, JP1–3 and SW1–2 with standoffs, lid and cables fitted. | No movement at solder joints. Correct J1 rails and returns per schematic. No interference, unintended reset, fastener contact with components or cable within the J6 keepout. |
| Insert USB-C both ways and cycle microSD. Probe J4.S1 and J5.10/11 to ground, then J5.9 to J5.10 on an isolated socket. | Shells <1 Ω to ground. Detect >1 MΩ empty and <1 Ω seated. Full lock, overstroke, eject and plug travel. |
| Gauge populated heights, lid, LED tops and J8 travel. Exercise each light per the [indicator procedure](board-review.md#verification). | All reserved volumes clear through full motion, no board flex damage, no cable shadow, four visible legends through ±25° on both axes. |
