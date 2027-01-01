# Clock damping and input loading

**Superseded experiment.** The routed trial corrects the extra clock
edges in simulation for one specified range of input capacitance. The
range needs supplier evidence. At the original 10 pF flip-flop budget
the new shunts overload two more nets. Do not fit these values to
unscreened boards. The Revision E drawings and order files exclude these shunts.
Reproduce the historical trial from [`bb6ae10`](https://github.com/thomasdstewart/leo68k/tree/bb6ae10).

See the [preferred independent tree](clock-pairs.md) for the latest timing study.
The [clock spine study](clock-mesh.md) replaces the selected-load
assumption with separate branch resistors and a shared clock trace.

![Simulated falling clock at U171 pin 11. The four-output baseline crosses 1.5 V three times and the trial crosses once.](clock-trial.svg)

This comparison holds the package model and receiver loads constant.
Both traces use U2 pin 8, the fast TI column, even coupling, nominal
resistors, typical 273 inputs and a 3.3 V rail. The markers show each
crossing. A slower oscillator alone would still produce extra transitions.

## Circuit and layout

The trial keeps the four outputs of U2, the 74-series logic, RC25 at
16 MHz and independent JP2-only startup. R75 damps CLK.3 **before** the
first fork so that it also acts on U171 and U177. R74 still isolates the
far pair. C70 and C71 slow the lighter branches. The placement leaves
the clock detector on the source side of R70.

| Output | Trial parts | Routed length | Vias |
| --- | --- | ---: | ---: |
| U2.3 | R70 15 Ω to U1.E1, R71 33 Ω to U188, retain R317 390 Ω | 20.226 mm | 1 |
| U2.5 | R72 22 Ω, C70 10 pF to ground on its load side | 21.240 mm | 2 |
| U2.7 | C71 27 pF to ground on the TP23 branch, R73 27 Ω before U144 | 22.453 mm | 2 |
| U2.8 | R75 16.5 Ω after 3.904 mm of copper, R74 6.8 Ω before U179 | 30.030 mm | 4 |

R75 and C70 are on the front, C71 on the back. All three use 0201
lands. Require C0G capacitors and include tolerance, temperature and
assembly in ±3% on both shunts and all resistors except R71 (±7%).
Use 0.65 nH and 0.2 Ω per shunt including its return as engineering
estimates. Confirm with the actual parts, lands and ground vias.
The generator checks the reference netlist against the trial. Only U2.8
changes among the existing pins. KiCad 9 found **zero** ERC, DRC,
unconnected or schematic parity issues after refill.

## Calculations

Apply the same [32-net field and land model](electrical-review.md#loads-and-returns)
and the same limits to the trial copper. The 45 pF screen applies before
the isolated detector. Include the new lands and maximum shunts, even
in the unselected control. Values below are pF.

| Net | Original pin budgets on trial | Selected total | Limit | Selected margin |
| --- | ---: | ---: | ---: | ---: |
| CIIN# | 51.837 | 49.337 | 50 | 0.663 |
| CLK.0 | 35.171 | 35.171 | 45 | 9.829 |
| CLK.1 | 45.237 | 31.237 | 45 | 13.763 |
| CLK.2 | 72.371 | 44.371 | 45 | 0.629 |
| CLK.3 | 46.914 | 30.414 | 45 | 14.586 |
| D24 | 51.797 | 49.547 | 50 | 0.453 |
| D25 | 51.894 | 49.644 | 50 | 0.356 |
| D26 | 51.408 | 49.158 | 50 | 0.842 |
| MA0 | 100.667 | 98.667 | 100 | 1.333 |
| WE# | 132.903 | 130.903 | 132 | 1.097 |

For example CLK.2 needs four clock inputs at ≤3 pF, 27.81 pF for
C71 and 4.561 pF for copper, vias and lands. The 0.629 pF remainder
must also cover modelling error and any attached probe. All 32 nets
pass with the proposed limits. Nine fail without selection. The
[watchdog estimate](layout.md#clock-tap) still gives 13.14 ns high
and 8.37 ns low at U304.B for a 27.52 ns phase and 4 ns source edge.

### Proposed component limits

Require evidence across the operating range, including package,
contacts and uncertainty. **Typical capacitance provides no guaranteed
floor or ceiling.** None of these lots has been qualified.

- U101, U102, U134–136, U144, U171 and U177 pin 11 must each fall within
  2.5–3.0 pF. [TI AHCT273 p. 5](https://www.ti.com/lit/ds/symlink/sn74ahct273.pdf)
  gives 2.5 pF typical and 10 pF maximum.
- U179.11 must be 7–7.5 pF and U178.3 on CIIN# at most 7.5 pF.
  [TI ABT273 p. 3](https://www.ti.com/lit/ds/symlink/sn74abt273.pdf)
  gives 7 pF typical. [SCBM081](https://www.ti.com/lit/ibs/SCBM081)
  lists 0.443 pF maximum package capacitance for PW and only a typical
  7 pF die value. Do not infer a guaranteed 7.443 pF maximum.
- D24–26 each need ≤4 pF at both U124 and U182, plus ≤5.75 pF at
  U189. Count all three I/O ports. [TI AHCT245 p. 5](https://www.ti.com/lit/ds/symlink/sn74ahct245.pdf)
  and [LVC245A p. 6](https://www.ti.com/lit/ds/symlink/sn74lvc245a.pdf)
  give typical I/O loads of 4 and 5.5 pF. The [SCLM076](https://www.ti.com/lit/zip/sclm076)
  AHCT245_IO model gives 2.83 pF maximum die plus 0.259 pF PW package.
  Use that as a cross-check only.
- The [SIMM and socket](parts.md#electrical-limits) must together
  stay ≤93 pF on MA0 and ≤125 pF on WE#. The Micron capacitance table
  allows 95 and 127 pF for the module alone at 1 MHz, 4.5 V supply
  and 2.4 V bias. Require a tighter grade or revise the interface.

## Simulations

Use [SCAC024 revision 1.3](https://www.ti.com/lit/zip/scac024) with
the PW per-pin R, L and C entries for pins 3, 5, 7 and 8 in place of
package averages. Use the [nonlinear driver and modal lines](electrical-review.md#clock-receivers).
Each of the 54 combinations covers one driver column, edge, coupling
mode and rail. Vary every selected clock input and passive independently
between endpoints. Pool the 8, 16, 64 and 32 branch variants across all
16 receivers. Shared rail and driver cases do not cover different local
ground offsets. The 100 ps allowance assumes matched output skew
per [CDCV304 pp. 5–6](https://www.ti.com/lit/ds/symlink/cdcv304.pdf).

| Trial receiver case | Passes | Worst skew | Longest edge | Rail excursion | Max crossings |
| --- | ---: | ---: | ---: | ---: | ---: |
| Required | 54 | ≤0.500 ns | ≤4 ns | <0.500 V | 1 |
| Selected intervals | 54 | 0.482 ns | 3.981 ns | 0.266 V | 1 |
| Light, 2 pF AHCT and 6.5 pF ABT | 52 | 0.688 ns | 3.981 ns | 0.321 V | 3 |
| Original 10 pF per 273 | 0 | 1.143 ns | 5.236 ns | 0.074 V | 3 |

Halving the step from 5 to 2.5 ps preserved the pass counts. Skew changed
by less than 0.16 ps and edge duration by less than 0.30 ps. The light
case recrosses at U171.11 on fast 3.465 V rises. A wider 2–3 pF and
6.5–7.5 pF trial with R74 at 5.1 Ω and R75 at 19.6 Ω still failed
eight cases including U135 recrossing and 0.540 ns skew.

Peak simulated lead current reaches 132.2 mA with selected parts.
The model reports zero net U2 die clamp current. [CDCV304 p. 3](https://www.ti.com/lit/ds/symlink/cdcv304.pdf)
lists ±50 mA output clamp and continuous output limits. Obtain the
allowable switching pulse and simultaneous-output envelope. A transient
peak cannot be rated from the continuous limit. Receiver clamp currents,
shared supply inductance, discontinuities and actual return paths remain
open. Check the custom stack, receiver packages and clamp curves before
promoting this design. The remaining skew and slew margins are under 20 ps.

With clean edges, the selected loads and 1 ns skew, all six digital cases
pass at each frequency. Minimum CIIN# setup is 23 ns at 16 MHz and
0.5 ns at 25 MHz. Register hold has 0.1 ns spare. The unselected
[Four-output baseline control](electrical-review.md) still fails four 25 MHz cases.
Keep **16 MHz only** for bring-up.

## Reproduction

Run `make layout` and the [control extraction](electrical-review.md#reproduce-the-review)
first. Use KiCad 9, NumPy, SciPy and Matplotlib for the plot.
Run each line separately. The two sweeps deliberately return HOLD
for failed controls or missing lot evidence.

```sh
export OPENBLAS_NUM_THREADS=1
export HOME="$PWD/build/home"
ibs=build/verification/cdcv304.ibs
/usr/bin/python3 -m scripts.clock_trial
/usr/bin/python3 -m scripts.clock_sweep "$ibs"
/usr/bin/python3 -m scripts.clock_sweep "$ibs" --dt .0025
/usr/bin/python3 -m scripts.clock_plot "$ibs"
/usr/bin/python3 -m unittest discover -s tests -p test_clock_trial.py
```

Open `build/clock-trial/leo68k.kicad_pro` or `trial.pdf` for review.
That directory also contains ERC and DRC reports, coupling, loads,
routed timing, the two sweep CSVs and the plot. Use the column names in
`requirements.csv` for a separate file of supplier intervals and pass
it with `--samples`. Supply actual lower and upper bounds for every
listed item. Zero in the minimum requirement means any positive value.
The limits file itself is not evidence. Recheck parts, sourcing, board
plots and assembly before replacing any [fabrication files](fabrication.md).

## Measurements open

After delivery, follow the [power and bring-up order](../PLAN.md).
With JP2 alone and U4 inactive, deskew low-capacitance active probes
and account for their loading. Compare U2.3/5/7/8 and TP21–24 against
U1.E1 and the receiving pins, particularly U102, U135, U144, U171,
U177 and U179 pin 11 and U172 pin 2. Capture rising and falling edges
at startup and during alternating ROM, DRAM and I/O traffic across
the qualified rail and temperature range. Stop on any extra 1.5 V
crossing, skew above 0.500 ns, 10–90% edge over 4 ns or excursion
≥0.500 V. Check the [clock tap](layout.md#clock-tap), CIIN# at U178.3,
D24–26 at the transceivers and MA0/WE# at J2 against the load table and
[bus timing limits](timing.md#bench-checks--open). No measurements exist.
