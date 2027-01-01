# 14T electrical review

**Historical four-output baseline.** See [Revision E](clock-pairs.md) for the approved routing, updated simulations and remaining holds. Reproduce the following studies at [`bb6ae10`](https://github.com/thomasdstewart/leo68k/tree/bb6ae10).

 The [original receiver model](layout.md#clock-integrity)
passes with 25 ps spare. With lighter flip-flop inputs the nonlinear
model predicts **three threshold crossings** on some edges. A slower
oscillator cannot fix extra edges within a single transition. Keep
the standard-logic northbridge and independent JP2-only 16 MHz boot
as design requirements. No board measurements are available.

## Reproduce the review

Use the [candidate build](verification.md#reproduction) for the KiCad 9
exports, returns and firmware. Use NumPy and SciPy in the same Python
environment. Obtain TI [SCAC024](https://www.ti.com/lit/zip/scac024)
from the manufacturer. The reader verifies the LF-normalised model
digest. The supplier file is not redistributed.

```sh
mkdir -p build/verification
unzip -p scac024.zip CDCV304_IBIS/cdcv304.ibs > build/verification/cdcv304.ibs
export OPENBLAS_NUM_THREADS=1
HOME="$PWD/build/home" /usr/bin/python3 -m scripts.coupling
/usr/bin/python3 -m scripts.electrical
/usr/bin/python3 -m scripts.route_stress
/usr/bin/python3 -m scripts.nonlinear_clock build/verification/cdcv304.ibs
/usr/bin/python3 -m scripts.nonlinear_clock build/verification/cdcv304.ibs --dt .0025
```

Run each command separately. Both stress programs write their tables
under `build/verification` and exit unsuccessfully on out-of-limit cases.
Save the first `nonlinear.csv` and `damping.csv` before repeating at
2.5 ps. The baseline candidate check does not run the vendor model.
Repeat extraction after every change to copper, stack or assembly.

## Calculations

### Stack and USB

The [JLCPCB stack table](https://jlcpcb.com/impedance) for
JLC04161H-3313 gives 35 µm outside, **15.2 µm inside**, 99.4 µm
outer dielectric and a 1.265 mm core. The [board file](layout.md#usb-pair)
requests **35 µm inside** and 1.2612 mm core. Obtain a custom stack
drawing, finished copper and impedance report. If the inner copper changes,
repeat the distribution and heating calculations.

For the uniform J4 pair solve the electrostatic half-section twice, in
vacuum and dielectric. Sum edge conductance times squared voltage
difference at 1 V for capacitance per length. Use the capacitance
ratio for effective permittivity, delay divided by capacitance for
odd-mode impedance and double it for differential impedance. Assume
rectangular 35 µm copper and planar mask to 10 µm above it, εr 3.4.
The centre is at zero potential in odd mode and insulating in even mode.

| Fine mesh | Nominal differential | Range over eight corners |
| --- | ---: | ---: |
| 5 µm | 90.39 Ω | 83.78–97.38 Ω |
| 2.5 µm | 90.59 Ω | 83.97–97.60 Ω |

The assumed corners combine width 160/180 µm at fixed 500 µm pitch,
dielectric 94.4/104.4 µm and εr 3.9/4.3. Both meshes meet 81–99 Ω
for this section. Only 1.435 mm is uniform. Require the supplier to
include fanout, etched profile, mask, ESD pads and both contact paths.
Use a coupon on the agreed stack. See `stress/usb.csv`.

### Loads and returns

`coupling.csv` sums projected parallel lengths at ≤0.30 mm copper
gap on the same layer. It can count both sides. For each net limit
exposure to total length. Use the mean of even and odd parameters
at 1 mm gap as isolated and repeat the exposed length with either
mode at 0.10 mm gap. This approximation omits phase relationships
between aggressors. CLK.3 has 13.37 mm
of exposure including 6.649 mm to RUNCOUNT. CIIN# has 12.862 mm
to D23 alone.

Add 0.30 pF per via and a single rectangular plate per signal pad
at 0.365 pF/mm². No credit for antipads, holes or overlap under
tracks. Include the original input budgets. The following rows of
`stress/loads.csv` exceed the limits. The last column is the available
**combined** pin, socket and probe budget after layout, rounded down.

| Net | Total pF | Limit pF | Available pF |
| --- | ---: | ---: | ---: |
| CIIN# | 51.837 | 50 | 38.16 |
| CLK.3 before the isolated detector | 46.854 | 45 | 38.14 |
| D24 | 51.797 | 50 | 44.20 |
| D25 | 51.894 | 50 | 44.10 |
| D26 | 51.408 | 50 | 39.59 |
| MA0 | 100.667 | 100 | 94.33 |
| WE# | 132.903 | 132 | 126.09 |

See `stress/incoming.csv` for the effect of the [proposed pin limits](clock-trial.md#proposed-component-limits)
on these seven nets alone, before adding the new parts or changing the
other clock inputs. These are purchasing targets only.

Resolve by extracting actual pad and socket fields and obtaining pin
limits or reducing fanout and route length. Check light loads too.
The largest FD bus estimate is FD0 at 39.60 pF. FLASH_OE# and
FLASH_WE# reach 30.09 and 26.18 pF. DS# reaches 65.52 pF against 130.
The ACT delay approximation gives 19.39 ns at MA0 and 25.38 ns
at WE# against 25 and 30 ns. It does not qualify the SIMM loading.

[Plane projections](layout.md#return-paths-across-the-board) in
`returns.csv` give longest individual gaps of 0.97 mm on CIIN#,
0.88 on MA0, 0.94 on WE#, 0.40/0.60/1.50 on D24/25/26,
1.30 on DS#, 2.50 on FD5 and 0.90 on FLASH_WE#. Inspect both
sides of every transition and the path back through a nearby bypass
or ground via. The uniform line model assumes a continuous plane.
It cannot clear these gaps.

### Flash and reset

The [U3 calculation](management.md#calculated-limits) uses the
shorter 40 ns period and allows 4 ns skew. WE# low and data setup
have 18.7 and 24.4 ns spare. DS# release to high impedance leaves
only **1.7 ns** after allowing 3 ns for interconnect. Verify the
combined DS#, gate, U182 and FD path against 27 ns. Recheck actual
loads and direction changes even though individual FD lines pass.

## Simulation

### Clock receivers

Use TI CDCV304 model 1.3, CDCV304_OUT_3p3. Subtract the current
already supplied by the clamps from each 50 Ω fixture demand,
including die capacitance. Solve the two equations at each time for
pull-up and pull-down weights. Apply them to the nonlinear I/V tables
at the simulated die voltage. Use the PW package RLC, die C of
2.8/1.8/3.8 pF for typical/slow/fast, 0.48 nH per via, 6 mΩ/mm,
and the [reduced trees and component assumptions](layout.md#clock-integrity).
Place pad capacitances at their nodes. Distribute trace and via LC
by branch length. Treat receiver package loads as part of input C.
Receiver clamps, package mutual inductance, ground bounce and losses
beyond the stated resistance are unmodelled.

Sweep three driver columns, two edges, three coupling modes and
3.135/3.300/3.465 V. Combine resistor endpoints conservatively at
each receiver, including R317. Compare the first 1.5 V crossings
plus the 100 ps device allowance. [CDCV304 pp. 5–6](https://www.ti.com/lit/ds/symlink/cdcv304.pdf)
specify matched loads. The allowance is conditional on this board.
Varying the rail independently of the IBIS columns is a sensitivity test.
For the second set change only the 273 clock inputs from 10 pF to
[AHCT273 p. 5](https://www.ti.com/lit/ds/symlink/sn74ahct273.pdf)
2.5 pF and [ABT273 p. 3](https://www.ti.com/lit/ds/symlink/sn74abt273.pdf)
7 pF at U179. Typical values are not lower bounds.

| Inputs | Failures | Skew | 10–90% edge | Outside rails | Crossings |
| --- | ---: | ---: | ---: | ---: | ---: |
| Required | 0 | ≤0.500 ns | ≤4 ns | <0.500 V | 1 |
| Pin budgets | 5/54 | 0.564 ns | 3.857 ns | 0.378 V | 1 |
| Typical 273 | 54/54 | 0.917 ns | 3.857 ns | 0.924 V | 3 |

Sixteen light-load cases recross at U102.11, U171.11 or U177.11.
U144.11 has the worst excursion. Halving the 5 ps time step preserves
the failure counts. The slow falling odd-mode case at 3.465 V spans
U136.11 to U188.1. Changing only R73 through 0, 10, 15, 22, 33, 47,
68 and 100 Ω at nominal other resistances leaves U177.11 recrossing
on the fast even-mode fall. R73 is on a different output.

The [routed follow-up](clock-trial.md) damps CLK.3 before its first fork
and balances the lighter branches. It passes with selected inputs and
fails outside that range. Keep the control and order files unchanged
until the parts, stack, clamps and current envelope are confirmed.

The [independent clock study](clock-pairs.md) uses two CDCV304s
and checks each short path. It keeps the same edge requirements.
Six strict control runs miss setup at the first I/O synchronizer stage.
The [gated simulations](clock-pairs.md#acknowledgement-and-retry)
show no stale replies under the stated resolution assumption.
The timing results below apply only to the four-output baseline.

### Digital timing

`stress/routed-timing.csv` repeats the six [routed cases](fabrication.md#simulation-and-software-review)
per frequency, using at least the original load on every path and
1 ns odd/even skew in both orders. Only delay functions sensitive
to load change. The digital model still assumes one clean edge.

- All six 16 MHz cases pass. Minimum CIIN# setup margin is 20.796 ns.
  Register hold and termination setup have only 0.100 and 0.123 ns spare.
- Four 25 MHz cases fail CIIN# setup by 1.704 ns. Keep 25 MHz disabled.
- The flash fixture drops SUP_OK at 16 successive cycle positions,
  including both active write cycles, then checks inhibition for eight
  samples each. This proves logical clear only. Treat interrupted data
  as suspect, verify externally and retain socket recovery.

## Measurements open

After delivery start with the [protected supply](usb-power.md#prototype-input-envelope).
Check [clocks](layout.md#bench-checks--open) at U2, TP21–24 and
each receiver against the table above with deskewed probes. Stop on
any extra crossing. Check the [SIMM and CPU probes](timing.md#bench-checks--open),
[flash control and turnaround](management.md#bench-checks-open)
and [RP service and SD](firmware.md#bench-checks--open) in that order.
Check 81–99 Ω on the coupon with a calibrated differential TDR.
Exercise J4 in both orientations. No order, component acceptance,
bench result or release follows from this review.
