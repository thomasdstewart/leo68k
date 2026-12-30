# Revision D routing and inspection

**14R · Engineering hold.** Use the [D review files](https://github.com/thomasdstewart/leo68k/blob/main/hardware/rev-d/README.md)
for this 204 × 155 mm four-layer board. The [D worksheet](../hardware/jlcpcb/README.md) covers the main KiCad project.
Do not order, populate or energise either revision.

## Key findings

- [Schematic](../hardware/leo68k.pdf)
  sheet 7 shows the [supply](integrated-power.md). J9 takes fixed 20 V
  at 3 A. J4 remains data only. No changes to the 74-series northbridge,
  boot selection or ROM. JP2 still selects independent boot.
- [Copper](../hardware/leo68k-board.pdf)
  runs front, ground, power, back viewed from above. The
  [assembly drawing](../hardware/leo68k-assembly.pdf)
  shows each face from outside. The board has 559 footprints.
  The narrower profile removes 10 mm west and 6 mm east. J5 and its
  decoupling move west 3.5 mm. J4 changes to USB-C, with two new
  [Rd resistors](management.md#usb-port-choice) on the back. Retain U4
  and the dense fanout at the original coordinates. The Leo logo moves
  6 mm east, above the KiCad OSHW symbol. This mark makes no certification claim.
  KiCad 9.0.2 finds zero ERC messages, open connections, parity
  issues and DRC violations after refill. The generator saves and reloads
  the routed board before filling so the inner planes clear the new vias.
  A separate check of the saved polygons passed all 16,388 comparisons
  of a via drill against a different net's pour at 0.20 mm clearance.
- The inlet plane estimate uses about 26 mV of the 200 mV path allowance.
  The [14T feed](#distribution-screen) reduces the worst AUX loop drop
  to 19.001 mV. The [voltage limits](electrical.md) still block release.
- D retains the C assembly risks. Review 91 placement origins, 840 vias,
  the stencil and socket fit before approving the [14U package](verification.md#revision-d-recheck).
  No supplier approval, electrical qualification or bench measurements exist.

## Inlet protection

J9 VBUS runs to PD20 and U301. D301 sits on the underside beside the
right VBUS via bank. It returns directly to In1 through two vias.
[TI TVS2200, SLVSED5C pp. 3, 5–6](https://www.ti.com/lit/ds/symlink/tvs2200.pdf)
assigns 1–3 and the thermal pad to ground, 4–6 to input. The 22 V
standoff exceeds the 21 V source ceiling. Add 105 pF typical to 4.8 µF
nominal before the breaker. Measure the total including J9, device and
layout capacitance. Maintain the 10 µF limit.

**Conditional protection only.** For an 8/20 µs positive pulse at 24 A,
zero initial bias and 27 °C, the maximum clamp is 27.7 V. That leaves just
0.3 V to the 28 V ceiling at [U300 VDD, DS12499 p. 27](https://raw.githubusercontent.com/usb-c/STUSB4500/master/Doc/stusb4500_datasheet_v7.pdf)
and [U301 IN, SLVSFC9C p. 7](https://www.ti.com/lit/ds/symlink/tps25947.pdf).
At 35 A, 22 V initial bias and 125 °C the specified maximum is **28.35 V**.
Negative strikes can also violate pin limits. D300 only protects OUT.
Include cable ringing, trace inductance and actual shield return. Define
the exposure and revise protection if necessary before 14V. No IEC pass claimed.

D302 and D303 sit behind J9 on CC1 and CC2. Each CC trace has one via
to its bidirectional clamp and a separate ground via. [TPD1E10B06,
SLLSEB1G pp. 3–5](https://www.ti.com/lit/ds/symlink/tpd1e10b06.pdf)
gives ±5.5 V working range, 12 pF typical and a 10 V positive clamp
at 1 A, 8/20 µs. Check both signs against CC and CCxDB limits and
verify PD signalling in both orientations. A sustained VBUS-to-CC
short can destroy these parts. Qualify or add fault isolation before release.

## Copper and return paths

Coordinates in this review are mm from the D northwest corner. In1 is
ground. In2 carries VCC with separate PD20 and protected IN20 islands
and a 3V3 extension into the existing I/O plane. The two 20 V domains
meet only through U301's switch in normal operation. Each power pin
escapes to four vias, split between the ends of the long land. IN20
runs above the clock section in a nominal 4.5 mm corridor before
antipads. In1 separates it from the front clock parts. Check coupling
into the back AUX run and the long V_EN control tree. Keep the northern
VCC path above L300 clear so U306 and U307 stay connected.

| Circuit | Inspection of the plots | Follow-up |
| --- | --- | --- |
| U302 | C310 and C314 connect directly to paired IN and OUT lands. Six vias per bank feed the plane. The module contains the switch and inductor. The thermal land fans out to 24 surrounding ground vias. FB5 uses 8.20 mm total. | Check the external capacitor returns, ground gradients, exposed land voids and temperature under simultaneous loads. |
| U306 | Local input bypass C322, three parallel switch pads, L300 and C323 are on the front. The 4.77 mm switch tree has no via and projects entirely over ground. FB3 uses 6.85 mm total. Ground vias flank the package. | Check high di/dt input return, output ripple, sense error at the load, ringing and coupling into MR#. |

Compare [LMZ23610 pp. 19–23](https://www.ti.com/lit/ds/symlink/lmz23610.pdf)
and [TPS62130A pp. 14–17](https://www.ti.com/lit/ds/symlink/tps62130.pdf).
Lengths sum all segments, including parallel branches. They do not
measure loop inductance. Confirm actual components and pad drawings in 14S.

### Clock tap calculation

R317 is now a 220 Ω 0402 on the back, 2.16 mm from TP21 centre to
centre. A 1.66 mm branch before the resistor adds about 0.20 pF of
trace at the [C estimate](layout.md) of 0.12 pF/mm, plus pad and
resistor parasitics. The series resistor limits initial current to
about 15 mA at 3.3 V with an ideal source. It cannot remove this load.

Behind it, 101.26 mm × 0.12 pF/mm + 14 vias × 0.30 pF + 3 pF typical
at U304.2 gives 19.35 pF. A lumped 220 Ω model gives 4.26 ns RC and
about 9.4 ns 10–90% rise. Compare 31.25 ns nominal half-period at
16 MHz and 20 ns at the 40 ns cycle limit. U304 has a Schmitt B input
and a 3 ns minimum trigger pulse at 3.3 V ±0.3 V
([SN74LVC1G123 pp. 1, 6–7](https://www.ti.com/lit/ds/symlink/sn74lvc1g123.pdf)).
Verify actual pulse widths, retrigger behaviour and veto timing over
supply ramp and corners. The CPU clock tree still needs ≤4 ns edges.
Keep 25 MHz on hold.

The plane projection in `references.csv` samples midpoints at ≤0.05 mm
intervals. CLK_TAP has 58.20 mm over In1 on the front and 11.46 mm
against In1 on In2. Its back runs have 21.74 mm against VCC. Gaps total
3.23, 2.27 and 4.37 mm respectively, including via antipads. These sums
cannot show where the return current flows. Model the transitions,
bypass paths, crosstalk and source impedance before approving timing.

## DC simulation

`scripts.integrated_drop` rasterises the largest connected portion of
each filled inlet plane. It solves the resistor mesh between equipotential
via banks with 0.2 mm contact radii. Assume 35 µm copper at 70 °C and
0.588 mΩ/square as in [14G](power.md#routed-distribution). Compare two
grid sizes. The values below include neither the outside traces, pads and
via barrels nor J9, U301, return current or supply dynamics.

| In2 section | Feed / load contacts | 6 cells/mm, mΩ | 10 cells/mm, mΩ | 2.39 A, finer grid | 3 A, finer grid |
| --- | ---: | ---: | ---: | ---: | ---: |
| J9 to IN of U301 | 5 / 4 | 1.414 | 1.396 | 3.34 mV | 4.19 mV |
| OUT of U301 to U302 | 4 / 6 | 9.360 | 9.674 | 23.12 mV | 29.02 mV |
| Sum | | 10.774 | 11.070 | 26.46 mV | 33.21 mV |

At 2.39 A the two estimates differ by 0.71 mV. The finer grid implies
63 mW on these sheets. Recheck the complete 0.2 V and 1 W path budgets
with connector resistance, breaker, charging currents and thermal limits.
There is no thermal, EMC, transient or converter simulation here.

**Superseded 14R AUX calculation.** From U303 to the J1.7 hole, the common
feed has about 60 squares of outer copper. Add three full barrels at
1.6 mm board thickness, 0.25 mm drill and 20 µm plating. This gives
35.3 + 6.3 = 41.6 mΩ and 4.86 mV at 116.8 mA. Adding this to C's
18.001 mV startup case gives **22.9 mV**, above 20 mV. This sensitivity
keeps the old J1 return assumption. See the [14T reroute](#distribution-screen) below.

## Assembly and mechanical review

Reviewed all four copper plots, both assembly faces, paste, mask and
legends. The [rebuild instructions](https://github.com/thomasdstewart/leo68k/blob/main/hardware/rev-d/README.md)
produce the per-item reports. Dimensions are nominal.

- **Paste and polarity.** U301 shows ten distinct apertures. The four
  split corner lands merge into L shapes. The two centre apertures stay
  separate. Pin 1 is northwest. Compare [TI 4225183/A, p. 73](https://www.ti.com/lit/ds/symlink/tps25947.pdf)
  with the final stencil reduction. U302 has a large solid paste opening.
  Obtain a window pattern, void limit and X-ray process. Also confirm
  U300, U306 and D301 exposed lands. D300 cathode goes to IN20.
  Check D301's underside orientation with its grounded pad and J9 pin A1.
  CC clamps are bidirectional. Review printed polarity and all new supply
  references before release. The assembly drawings carry more detail than
  the silkscreen.
- **U4.** The stepped courtyard reaches ±5.60 mm at the pin banks and
  ±5.25 mm at the corners. Retain nine paste windows, 3.4 mm exposed
  pad and 0.22 × 0.78 mm lands per [RP2350 release 9, p. 1327 fig. 150](../datasheets/rp2350-release-9.pdf).
  DRC clearance alone cannot settle nozzle access, mask webs or paste yield.
- **Vias.** Of 2,911 through vias, diameter/drill in mm is 0.30/0.15
  for 2,730, 0.34/0.17 for 5, 0.36/0.18 for 27, 0.40/0.20 for 123
  and 0.50/0.25 for 26. The minimum nominal ring is 0.075 mm.
  With the [C registration assumptions](fabrication.md#via-edges-and-paste)
  there are no nominal mask or paste overlaps. For paste, 843 drill
  pairs and 396 land pairs flag 824 sites. For mask, 860 and 410 flag
  840. The union remains 840. Minimum nominal gaps 0.090 and 0.015 mm
  become −0.100 and −0.035 mm. Check plating, tenting, registration
  and stencil compensation with the supplier. No drill waiver assumed.
- **Placement.** Reuse C's 374 proposed factory placements, add 77 supply parts and two CC resistors,
  omit J1 and J10. The smallest same-face centre distance is 1.46 mm.
  U148/U165, U190/U200 and U191/U192 still share XY on opposite faces.
  Review reflow order and support. Of 91 SMD origins offset ≥0.05 mm
  on either axis from the bounding-box centre, 11 are new. They are D301,
  J9, Q300–303, U302–305 and U307. U302's X offset is −1.5875 mm.
  Check actual pickup points and rotations before changing the CPL.
- **Legends and rails.** 881 small texts still need printer approval.
  TP21's reference moved clear of R317. Require three asymmetric,
  non-collinear fiducials per panel face, rail clearance around J9,
  and approval of local alignment at U4. None are provided on the board.
- **Access.** The four centres are (4.6,17.65), (199,17.65), (4.6,150), (199,150).
  Keep the Ø8 mm hardware sweep clear on both sides. Subtract 10 mm from C board-relative X and add 20 mm to Y for inherited logic, connectors and probes. Recheck
  the [socket, J2 latch and J6 antenna exclusions](mechanical.md).
  J9 faces north at X 22. Leave the plug and strain relief envelope open.
  J10 starts at (10,8) with 2.54 mm pitch toward the south. Allow vertical
  fixture access before installation. Reserve underside space for R317,
  D301–303 and TP21. Obtain mating and enclosure drawings before drilling.

## Bench checks remain open

No physical measurements exist. After the release reviews, use a protected
fixture and dummy loads first. Record parts, lots, temperature, probe
loading and scope captures. Repeat the [power and independent boot
sequence](integrated-power.md#open-validation) with JP2 fitted at 16 MHz.

| Procedure and probe points | Pass limits |
| --- | --- |
| Inspect bare boards, trial fit posts, enclosure, J9 cable both ways, J10 pogo pins and TP21 probe. Inspect stencil and X-ray hidden pads on the first assembly. | ≥6 mm rear clearance, no forced seating, contact, obscured probes, solder bridges or opens. Require supplier-approved registration, annular ring, polarity and void limits. |
| Kelvin probe J9 VBUS, U301.5/.6 and U302.1 to local grounds under 2.39 A input and load steps. Thermal soak the breaker, module, L300 and vias. | Complete onboard path ≤0.20 V and within the 1 W allowance. U302 ≥17.8 V at the low corner. All parts within qualified junction, ripple and current limits. |
| Differential probes at U303.5, J1.7, X1.4 and U2.6. Ramp and soak with all rails loaded. Probe U306 SW, C323 and R35 for ringing and load steps. | AUX drop ≤20 mV, AUX 3.135–3.465 V, R35 3.25–3.465 V. No pin exceeds its absolute limits. |
| With an approved transient fixture, monitor J9 CC1/2, U300.24 and U301.5 on attach, reverse, detach and controlled strikes. Start below the agreed stress and stop before a pin limit. | VBUS below 28 V at both ICs and all pins within positive and negative limits. Correct negotiation, no false enables, damage or leakage change. No release without a defined stress profile. |
| Deskew low-capacitance probes at TP21–24, R317, U304.2/.5 and U1.E1. Stress both converters, then interrupt the clock. | No spurious clock or veto. Period 40–80 ns, phases 19–61 ns, CPU edges ≤4 ns and skew ≤0.5 ns. Detector times out in 1–5 µs. VCC stays below 4.75 V without startup clock. |

## Power legends

Read the front and mirrored back pages of the assembly drawing from the
component side. Eight PWR captions identify U300–307. U301 is the input
breaker. The 68 other new parts beside J9 and J10 carry their references
and, except for C303 and D301–303, their values. Check the BOM for ratings
and tolerances. The 0.8 mm letters and 0.15 mm strokes match the logic
section. The 140 power texts contribute to the 881 below the 1 mm guidance. Clearance alone cannot guarantee a readable print.

**First article, open.** With power off, compare both faces against the
drawing under magnification. Check each of the 78 locations, especially
R317 by TP21, the underside diodes, pin 1 and polarity. Require every
reference, orientation mark and printed value to be legible, unambiguous
and free of solder openings. Record photographs before fitting parts.

## Distribution screen

**Calculation.** At 25 MHz the [rail budget](integrated-power.md)
counts 1,158.047 µF on VCC. With the original 0.08 V/ms assumption the
startup allocation exceeds 5.3 A by 13.2 mA. Rounding the D ramp estimate
of 0.0257 V/ms up to 0.026 leaves 81.7 mA at 25 MHz or 590.9 mA at 16 MHz.
Verify the [retained capacitance](electrical.md) and actual ramp. These are logic loads.
Add the downstream regulators separately when sizing U302.

**DC simulation.** Run `OPENBLAS_NUM_THREADS=1 /usr/bin/python3 -m scripts.distribution`
after `make layout`. The 70 °C sheet model now drives the VCC and 3V3
output via banks, merges both 3V3 pours and returns the simultaneous
logic loads to the U302 ground bank. J1 is a tap. The AUX model follows
U303.5 to the clock loads. The initial route through J1.7 lost up to
23.28 mV at 116.8 mA. The new 2.9 mm back run and front shortcut branch
before J1 and remove one via. The feed to U2 is 132.69 mm and 120.18 mΩ
using 35 µm copper and a conservative 0.15 mm barrel bore. Include a
short local return, barrel and the computed ground rise. Concentrate
the full 100 mA plus 12.3 µF × 1.5 × 1 V/ms at U2 for the ground solve.
Charge the entire current to each feed in turn. This screens the common
clock route, excluding the separate detector stub, converter losses,
dynamic ripple and manufacturing tolerances.

| Cells/mm | X1 at 118.45 mA | U2 at 100 mA | U2 at 116.8 mA | U2 at 118.45 mA |
| ---: | ---: | ---: | ---: | ---: |
| 4 | 14.394 mV | 16.676 mV | 18.793 mV | 19.001 mV |
| 6 | 14.355 mV | 16.640 mV | 18.757 mV | 18.965 mV |

**Conditional pass.** With 5 mV reserved for ground instead of the
modelled 4.07 mV the total is 19.93 mV against 20 mV. Check the actual
stack, plating and hot resistances before release. See
`build/verification/aux.csv`. No voltage was measured. Use the
differential probes, load sweep and limits in the bench table above.
