# Clock distribution without input sorting

**Earlier alternative.** Reproduce this study at [`bb6ae10`](https://github.com/thomasdstewart/leo68k/tree/bb6ae10). The [two-buffer tree](clock-pairs.md) now takes
priority. The output-sharing review below applies only if this study is revived.

**Pre-layout study · engineering hold.** The replacement circuit uses ordinary
parts across the full receiver budgets in the timing model. The
[previous trial](clock-trial.md) needed a narrow capacitance band. This
design removes that purchasing assumption for the clock. It does not
change the [Revision E order package](fabrication.md) or resolve the
other six over-budget signals.

The key open question is whether TI supports the **resistively combined
outputs** under startup, switching and shutdown conditions. Get that
answer before committing to this layout. No outputs are directly shorted.
Do not substitute zero-ohm links, independently enabled drivers or
drivers from separate packages.

## Circuit

```mermaid
flowchart LR
  X["X1 · 16 MHz"] --> S["U6 · Schmitt buffer"]
  S --> RC["R98 · 56 Ω<br/>C75 · 6.8 pF"]
  RC --> U["U2 · CDCLVC1112<br/>1G tied to AUX"]
  U --> F["12 separate outputs<br/>27 Ω on each"]
  F --> H["CLK.0<br/>shared spine"]
  H --> A["10 Ω · CPU E1"]
  H --> B["9 × 22 Ω<br/>individual 273 clocks"]
  H --> C["6 × 30 Ω<br/>individual F-series clocks"]
  H --> D["R317 · 390 Ω<br/>clock detector U304"]
```

A separate output driving the CPU sees up to 20 pF of input capacitance.
An output driving a bipolar clock sees just 5 pF in the model. Their
delays diverge even with equal launch times. Here the drivers charge a
shared trace. Changes to a single input move more of the delay in common.
Each receiver still has its own damping resistor. This costs one additional
IC, 24 additional resistors and six additional capacitors relative to D.
The northbridge stays in standard logic. The clock starts without U4 or
firmware assistance. Start at 16 MHz with JP2 alone.

- **Input.** [X1 pp. 1–2](../datasheets/abracon-asedv.pdf) allows an
  8 ns edge. [U2 pp. 3–7, 10–13](https://www.ti.com/lit/ds/symlink/cdclvc1112.pdf)
  requires 1–4 V/ns. [U6 pp. 3, 5–7](https://www.ti.com/lit/ds/symlink/sn74lvc1g17.pdf)
  is an SN74LVC1G17DBVR, the same type as U5. Fit R98 at its output and
  C75 at U2.1. Use C0G with ±5% total tolerance. Keep the connection
  to 4 mm. Allow 0–2.5 pF input plus 0.60 pF lands. Confirm X1's
  15 pF load limit with U6, TP20 and copper.
- **Distribution.** U2 is CDCLVC1112PWR, TSSOP-24. Retain C9 and add
  C70–73 for one 100 nF bypass per supply pin. C74 serves U6. All are
  0402. Connect each Y pin through its own R70–81 to CLK.0. Use 1%
  0201 resistors with ±3% total allowance including drift. Confirm
  pulse ratings, decoupling, return inductance and rail bounce. No
  shunt balancing capacitors on the receiver branches.
- **Monitoring.** R317 taps the common signal ahead of the sixteen
  branch resistors. TP21–24 now show CK00, CK04, CK08 and CK11 at
  U1.E1, U129.2, U135.11 and U171.11. The detector cannot diagnose
  a single open branch.

## Calculations

| Branches | Inputs | Capacitance per pin | Series resistance |
| --- | --- | ---: | ---: |
| CK00 | U1.E1 | 0–20 pF | R82, 10 Ω |
| CK03, 05, 07–12, 14 | AHCT273 and ABT273 | 0–10 pF | 22 Ω |
| CK01, 02, 04, 06, 13, 15 | F112 and F161A | 0–5 pF | 30 Ω |

Use zero as the limiting case where no minimum is specified. Keep
copper, pad and via capacitance even at zero. The
[68030 EC p. 5](../datasheets/mc68030ec-04-dc-electrical-specifications-clock-input.pdf)
and [AHCT273 p. 5](https://www.ti.com/lit/ds/symlink/sn74ahct273.pdf)
give maxima. The ABT and bipolar values are the existing
[design budgets](timing.md), **not guaranteed vendor limits**.
[ABT273 p. 3](https://www.ti.com/lit/ds/symlink/sn74abt273.pdf) gives
7 pF typical. Confirm the package envelopes and include CPU socket
parasitics during extraction. No lot screening is assumed.

The sixteen receivers total 140 pF at their upper endpoints. Including
the distributed model, packages and detector gives 243.35 pF external
to the output dies. At 3.465 V and 16 MHz, CVf gives 13.49 mA.
Adding 6 pF typical internal switching per output and 10 mA static
gives 27.49 mA for U2 before current sharing losses. This is an
estimate. Do not divide by twelve to infer equal peak currents.
The five extra bypass capacitors bring AUX to approximately 12.8 µF.
At 1.5 times nominal and 1 V/ms, reserve 19.2 mA. To preserve the
[118.45 mA startup ceiling](usb-power.md#energy-and-heat), limit
running AUX to **99.25 mA** including U6, X1 and the detector.

[F112 p. 3](https://www.ti.com/lit/ds/symlink/sn74f112.pdf) allows
2.4 mA per low clock input. [F161A p. 6](https://www.ti.com/lit/ds/symlink/sn74f161a.pdf)
allows 0.6 mA. With 0.1 mA per remaining pin, the DC sensitivity
case sinks 8.2 mA total. Equal driver curves give a worst estimated
low of 0.126 V. Check actual current imbalance separately.

At the [detector](layout.md#clock-tap) retain the 21.351 pF conservative
load and 9.644 ns RC bound for timing. With a 4 ns source transition
and a 3 ns valid pulse, allow at least 22.15 ns per phase to cover
the slower discharge. X1's shortest nominal phase is 28.124 ns.
Keep the combined budget for U6 duty distortion, U2 pulse skew,
jitter, distribution and detector threshold variation below 5.97 ns.
Verify the actual duty cycle. Keep 25 MHz disabled.

## Simulations

The two-output control drives the CPU and a 5 pF bipolar input
independently with U2.3 and U2.24. Vary only the CPU input between 0
and 20 pF. All 18 combinations miss the 0.500 ns skew screen for at
least one endpoint. The worst is 1.705 ns including 100 ps reserve.
This is one concrete alternative, not a bound on all fanout buffers.

The shared design uses the TI [SLLM088B](https://www.ti.com/lit/zip/SLLM088)
and [SCEM299C](https://www.ti.com/lit/zip/SCEM299) models. Check the
LF-normalised hashes before use. Reconstruct the two switching weights
from resistive V/T tables. Replaying the rising low and falling high
fixtures at each model supply reproduces tabulated points within
1.21 mV. This checks the solver against its inputs. It is not a
comparison with measured silicon.

The transient solver integrates branch currents half a step from node
voltages and uses midpoint die currents. Every output has a separate
package RLC and switch time. Use three driver columns, both edges and
3.135/3.300/3.465 V. Treat supply offsets from the vendor columns as
sensitivity cases. Apply the 50 ps U2 matched-load skew window in both
spatial orders and an alternating order. Retain the project's extra
100 ps reserve on measured crossing spreads.

Model two banks feeding a 4 mm spine through 3.2 mm escapes. Each
half has 5 pF lumped land allowance. Split the 9–15 mm receiver paths
into equal sections with one via and one damper per branch.
Use 0.8 mm CPU and 0.4 mm logic tracks with 0.30 mm separation over
the proposed 99.4 µm dielectric. The [cross-section model](electrical-review.md#stack-and-usb)
suggests 0.37 pF/mm and 0.11 nH/mm at the CPU, 0.215 pF/mm and
0.18 nH/mm elsewhere. Sweep ±5% C, opposing ±10% L, ±0.4 mm length,
±3% resistance and a deterministic mixed case. Approximate the remote
detector by 390 Ω, ten equivalent mm and 18 pF at its input.
Re-extract the full tap after routing.

The 97 input patterns include common load fractions, every single
maximum and single minimum, the previous light-load cases, grouped
and random endpoint masks and intermediate values. For each of
the 5,238 cases apply the same 1.5 V crossing, skew, 10–90% edge
and rail excursion limits as [the four-output control](electrical-review.md#clock-receivers).

All runs gave one crossing per receiver. Maxima are rounded up and can
come from different cases. The current column is the largest absolute
package lead current on any U2 output.

| Sweep | Cases | Skew (ns) | Edge (ns) | Receiver excursion (V) | Output excursion (V) | Peak (mA) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Review limits | | ≤0.500 | ≤4.000 | <0.500 | <0.500 | <50 |
| 2.5 ps, 4 sections | 5,238 | 0.438 | 3.873 | 0.025 | 0.049 | 46.730 |
| 1.25 ps, 8 sections | 5,238 | 0.437 | 3.885 | 0.022 | 0.045 | 46.480 |
| Binary endpoints | 65,536 | 0.457 | 2.093 | 0.013 | 0.029 | 46.730 |
| One early or late output | 576 | 0.462 | 2.668 | 0.014 | 0.047 | 48.013 |
| Simultaneous outputs | 216 | 0.459 | 3.885 | 0.021 | 0.041 | 45.387 |

Enumerate every combination of zero and maximum input at the sampled
worst skew corner (fast falling, 3.465 V, mixed tolerances). Bit 0
selects CK00, bit 15 selects CK15. The widest spread is at `fdf0`,
from the CPU to U135.11. Then put each of the twelve outputs 50 ps
early or late relative to the other eleven. Use both edges at fast
3.465 V, all three tolerance cases and masks `0000`, `ffff`, `fdf0`
and `fdf4` (the worst mask from the earlier 24 Ω trial). Both additional
sweeps use 2.5 ps and four sections. Increasing the feeds from 24 to
27 Ω reduced the peak in the single-output check from 49.56 to 48.01 mA.
Only about 39 ps of skew margin and 116 ps of edge margin remain.

In a separate check all twelve outputs switch together for the same
four masks, three tolerance cases, three driver columns, both edges
and three rails. Use eight sections and 1.25 ps.

U6 drives U2 within the proposed slew window in 432 cases. The
20–80% range is 1.35–3.25 V/ns. The 10–90% range is 1.15–2.66 V/ns.
Repeat the 216 lumped-load cases with the SLLM088B pin 1 package
(0.16770 Ω, 3.96810 nH, 0.66088 pF) and H_in_3p3 die capacitances
of 0.8876, 1.095 and 1.267 pF. Report the slew at U2.1. The IBIS
capacitances are model inputs, not procurement limits.

### Limits of the result

- The endpoint enumeration is exhaustive for one edge and one
  electrical corner only. Intermediate loads, arbitrary skew patterns,
  driver mismatch, switching currents through common grounds, clamps,
  unpowered receivers, startup, supply impedance and actual coupling
  still need verification. Validate the clock-input thresholds against
  the full waveforms.
- The CDCLVC1112 specifies ±50 mA **continuous** output current as an
  absolute maximum. Use 50 mA as a conservative transient review trigger.
  TI describes independent terminations. Ask TI to confirm that twelve
  outputs of one package may each feed the same node through 27 Ω,
  including the switching current, enable behaviour, thermal limits
  and supply ramp. The IBIS output model does not simulate enable.
  If unsupported, abandon the shared connection.
- The [placement check](#reproduction) uses pad centres and a 45° path
  metric with no credit for pads or resistor bodies. U1.E1 to U173.2
  needs 35.166 mm against 33.8 mm through the two banks. U1.E1 to U179.11
  needs 32.932 mm against 32.8 mm.

### Placement calculation

Minimise the largest branch overrun subject to two point-like bank
centres at most 4 mm apart. Express each 45° distance as eight linear
inequalities. Allow each branch its target plus 0.4 mm. Positive
values mean at least one branch is too long.

| Pad-centre case | Best worst overrun |
| --- | ---: |
| Existing positions | +0.683 mm |
| Ignore the U173 and U179 constraints | +0.248 mm |
| Move U172, U173 and U179 3 mm west and 3 mm south | −0.317 mm |

The last case gives KiCad coordinates (166.222, 97.595) and
(166.102, 101.545) mm for the two banks. This is a starting point
for floorplanning. There is no allowance for other components,
courtyards, resistor fanout, tuning or routing obstacles. Make room
for the larger U2 and verify all affected timing. No routed PCB,
DRC or fabrication release exists for this study.

## Reproduction

Run `make layout` first. Use KiCad 9 with Python bindings, GNU C++17,
NumPy and SciPy. Extract the two vendor archives to the same folder.
The code reads the supplier originals locally. Keep them out of Git.

```sh
export HOME="$PWD/build/home" OPENBLAS_NUM_THREADS=1
mkdir -p build/ibis
unzip -jo SLLM088.zip '*cdclvc1112.ibs' -d build/ibis
unzip -jo SCEM299.zip '*sn74lvc1g17.ibs' -d build/ibis
/usr/bin/python3 -m scripts.mesh_schematic
/usr/bin/python3 -m scripts.mesh_checks build/ibis
/usr/bin/python3 -m scripts.clock_mesh build/ibis
/usr/bin/python3 -m scripts.clock_mesh build/ibis --dt .00125 --sections 8
/usr/bin/python3 -m scripts.mesh_endpoints build/ibis
/usr/bin/python3 -m unittest discover -s tests -p 'test_clock*.py'
/usr/bin/python3 -m scripts.mesh_layout
```

Review `build/clock-mesh/study.pdf` page 3 and the editable KiCad
project in the same directory. Check `branches.csv`, the ERC report,
netlist, slew, DC, fixture, outlier, placement and transient CSVs.
The last command returns nonzero (HOLD) for the current board.
See `placement.csv` for receiver pairs and `banks.csv` for the bank centres.
The schematic export passed ERC and the pin comparison against D.

## Measurements open

After delivery, follow the [staged bring-up plan](../PLAN.md). With
current limiting, JP2 alone and U4 inactive, establish AUX at TP4
before VCC reaches 4.75 V. Check U6.2/.4 and U2.1 for clean transitions
and U2.1 slew of 1–4 V/ns. Use deskewed active probes, account for
loading and measure across R70–81 for sharing current. Compare the
spine, TP21–24 and all 16 receivers during startup, alternating ROM,
DRAM and I/O traffic, and hot/cold restarts. Stop for multiple 1.5 V
crossings, skew above 0.500 ns, edges over 4 ns, excursions ≥0.500 V,
or current outside the confirmed limits. Check 40–80 ns period,
19–61 ns CPU phases, ≥3 ns valid high and low at U304.2, and
[clock loss and reset](usb-power.md#startup-clock-and-reset).
No physical measurements exist.
