# Two independent four-output clock buffers

**Approved Revision E routing for 16 MHz. Fabrication remains on hold.**
Use two copies of the existing CDCV304 and one resistor at the start
of each receiver trace. No outputs are tied together. No clock input
sorting or balancing capacitors are assumed. This removes the output
sharing question from the [earlier proposal](clock-mesh.md).

The main [board](layout.md#clock-integrity), schematic, drawings and
[HOLD package](../hardware/jlcpcb/README.md) use this tree. The earlier
[four-output control](electrical-review.md#clock-receivers) failed 26 of
108 cases even without a skew limit. Sixteen cases recrossed threshold.
The gated [ACK tests](#acknowledgement-and-retry)
pass with a bounded resolution time. The [current pulses](#output-current)
and short-path margins still need qualification.

## Routed trial

**Engineering hold.** The four-layer board keeps the CPU, the receiver
packages, JP2 and the 16 MHz boot path in place. X1 drives two permanently
enabled buffers. The RP2354B has no part in generating the clock. The
approved routing comes from the trial at `bb6ae10`. The board now has
2,987 vias, up 64. KiCad 9.0.2 reports zero ERC and DRC violations,
zero unconnected items and zero schematic parity differences
after filling the planes. DRC checks connectivity. The narrow VCC links
between filled areas and the AUX bypass loops need a power integrity
review. Check return continuity where clocks change layers or run on In2.

### Routed calculations

The following values supersede the placement targets for Revision E.
Within each row the entries follow resistor order. Escape is total copper
before the resistors, including the detector takeoff on U2.3. Lengths
exclude via barrels. The load column sums the high capacitance model
with maximum receiver inputs, lands, test pads, vias and output package.
It excludes the detector node behind 390 Ω. All eight fall below the
45 pF screening limit with the stated assumptions.

| Output | Series parts | Ω | Escape mm | Branch mm | Vias after resistor | Load pF |
|---|---|---|---:|---|---|---:|
| U2.3 | R70 | 27 | 2.99 | 8.25 | 1 | 24.83 |
| U2.5 | R71–72 | 68, 68 | 2.37 | 9.79, 7.44 | 0, 0 | 15.26 |
| U2.7 | R73–74 | 30, 75 | 2.31 | 21.44, 17.61 | 3, 3 | 25.78 |
| U2.8 | R75–76 | 56, 56 | 2.90 | 14.72, 18.85 | 3, 2 | 29.10 |
| U6.3 | R77–78 | 51, 51 | 2.37 | 14.42, 17.92 | 1, 1 | 28.26 |
| U6.5 | R79–80 | 68, 62 | 3.77 | 13.94, 17.21 | 2, 1 | 28.57 |
| U6.7 | R81–82 | 51, 51 | 2.42 | 19.04, 17.42 | 1, 0 | 28.29 |
| U6.8 | R83–85 | 75, 75, 75 | 3.58 | 1.81, 11.89, 22.48 | 0, 0, 4 | 25.38 |

XO now has 13.11 mm and three vias. At 0.12 pF/mm, 0.30 pF/via
and two typical 3 pF inputs that is 8.47 pF before pads and probing.
Confirm the maximum input capacitance, source skew and startup.

### Routed simulations

Using the initial three-via CK11 route and 39 Ω / 75 Ω on R81 / R82
gave −216 ps for CPU_OK in the coarse screen. Rerouting CK11 to one
via, moving CK09 and retuning the dampers gives +76 ps. Both sweeps
pass 14,904 waveform cases and all 15 short paths each. The smallest
margin is RESET# from U135 to U102 at **60.7 ps**. The largest modeled
arrival difference across all pairs is 1.833 ns. Peak lead current is
75.46 mA. Keep the [current qualification](#output-current) open.

The solver assigns each barrel to its corresponding section by distance
from the resistor. CK13 uses fewer sections to keep the integration
time step below the section delay. It lumps the source escape and
models each output leg as a single line including probe copper. This
approximates the forks, especially TP21 and R317. The model retains
the assumed detector load, trace parameters and skew reserves. Check
the stack, coupling, actual fork geometry, socket and supply transitions
before accepting the margins. The earlier bounded ACK study uses placement targets.
The strict run below now uses the routed lengths
and load floors. Repeat the bounded ACK study with extracted control delays
before release. No hardware measurements exist.

### Rebuild the routed trial

Use the dependencies and vendor file described under reproduction below.
Run `make layout` to export the netlist, clock pads, routed copper and
board digest. Use the checked-in KiCad project in `hardware/`.

```sh
export HOME="$PWD/build/home" OPENBLAS_NUM_THREADS=1
ibs=build/verification/cdcv304.ibs
/usr/bin/python3 -m scripts.clock_pairs "$ibs" --routed
/usr/bin/python3 -m scripts.clock_pairs "$ibs" --routed --fine
/usr/bin/python3 -m scripts.pair_timing --routed
```

Review `build/review/layout/clock-copper.csv`, `clock-pads.csv` and
`routing.csv` alongside the waveforms and margins in `build/clock-routed/`.
Extraction checks output pins, receiver nets, probe assignments and all
sixteen resistor values. A board digest change requires fresh extraction.

For the additional load and digital checks, run the following in order.
Retain both failure reports. Each of the last two commands should return
a nonzero status until the corresponding issues are resolved.

```sh
/usr/bin/python3 -m scripts.coupling
/usr/bin/python3 -m scripts.route_stress
/usr/bin/python3 -m scripts.pair_timing --routed --digital
```

**Revision E calculation.** The 36-net parallel trace and land screen
estimates 13.43–26.29 pF across the eight outputs against 45 pF.
The former clock exception is closed in this model. Six nets remain over
budget. See `build/verification/stress/loads.csv`. Each entry includes
receiver inputs, copper, lands, barrels and the worst modelled coupling.

| Net | Total pF | Limit pF |
| --- | ---: | ---: |
| CIIN# | 51.668 | 50 |
| D24 | 51.797 | 50 |
| D25 | 51.894 | 50 |
| D26 | 51.408 | 50 |
| MA0 | 100.667 | 100 |
| WE# | 132.903 | 132 |

**Simulation.** At 1 ns skew, all six 16 MHz cases pass. Four of six
25 MHz cases miss CIIN# setup by 1.704 ns. The independent arrival
profiles at 16 MHz also expose a separate ACK setup failure. Review
`failures.csv`, `margins.csv` and `ack.csv` in `build/clock-routed/`.
The [synchronizer trials](#acknowledgement-and-retry) assume a bound on
resolution time. They do not demonstrate that real parts meet it.

## Where skew matters

At 16 MHz there are 62.5 ns between rising edges. A positive difference
between capture and launch clock arrival gives a register more time to
meet setup on the next cycle, but less time to hold its **old** data
on this cycle. The latter check has no clock period term.

For example, [SN74AHCT273 pp. 5–6](https://www.ti.com/lit/ds/symlink/sn74ahct273.pdf)
gives 1 ns minimum clock to Q, 11 ns maximum at 50 pF, 5 ns setup
and zero data hold. U101 feeds U102 on Q2 and Q7. With no minimum
trace delay credit, U102 must clock less than 1 ns after U101 to retain
positive hold margin. In the other direction even 2 ns clock difference
and 2 ns wire delay leave 62.5 − 11 − 5 − 2 − 2 = 42.5 ns for setup.
Confirm the minimum at actual loads and thresholds. A negative control
delaying the U130 clock by 1.25 ns violates RUN clear recovery at
40, 62.5 and 80 ns periods.

Use signed pairwise limits for Revision E. The existing 0.5 ns
screen stays in place for earlier designs. Neither the largest
observed skew nor a fixed fraction of the period is a new limit.

## Circuit

X1 drives U2.1 and U6.1. Both OE and VDD pins use AUX. Add C70,
100 nF at U6.6, alongside the existing C9 at U2.6. Keep R317 at
390 Ω on U2.3 before R70 for the clock detector. Keep JP2-only
operation and the standard-logic northbridge. No firmware changes.
Relative to the previous board this adds one IC, one bypass and eleven resistors.
The earlier spine would add one IC, six capacitors and 24 resistors.

**Historical placement targets only.** Use the [routed values](#routed-calculations)
and BOM for all assembly work.

| Output | Receivers in resistor order | Resistors | Ω each | Target mm after resistor | Load pF |
| --- | --- | --- | ---: | --- | ---: |
| U2.3 | U1.E1 | R70 | 27 | 10 | 24.74 |
| U2.5 | U188.1, U188.13 | R71–72 | 68 | 10, 9 | 16.14 |
| U2.7 | U171.11, U172.2 | R73–74 | 51 | 19, 18 | 24.24 |
| U2.8 | U177.11, U179.11 | R75–76 | 56 | 14, 20 | 28.20 |
| U6.3 | U101.11, U102.11 | R77–78 | 43 | 13, 17 | 27.87 |
| U6.5 | U136.11, U135.11 | R79–80 | 56 | 12, 15 | 27.40 |
| U6.7 | U134.11, U144.11 | R81–82 | 43 | 13, 18 | 27.67 |
| U6.8 | U129.2, U130.2, U173.2 | R83–85 | 68 | 6, 15, 22 | 26.05 |

### Placement

The KiCad study keeps U2, C9, the CPU and all fifteen other receiver
pins in place. Move X1 and C8 northwest, put U6 at (161.90, 95.88) mm
and C70 at (164.00, 98.40) mm in KiCad coordinates. Shift TP2 and
TP22–24, with TP23 on the front. TP21 stays on the back. Keep the
component side clear for access to the CPU socket.

Seven initial branch targets were shorter than the minimum distance
between pads in this placement. The table above uses revised targets.
For each 45° route the lower bound is the greater axis separation
plus (√2 − 1) times the smaller one. The longest minimum distance
from buffer to resistor is 1.959 mm. Allocate 2.25 mm. Every branch
after a resistor has at least 2.02 mm beyond its minimum before
obstacles, test-point detours and return constraints.

The standalone placement copy strips tracks, pours and board graphics.
KiCad 9.0.2 reports zero placement violations and zero schematic parity
issues. It lists 499 unconnected items. This check only establishes
that the footprints fit. The [routed design](#routed-trial) includes copper and legends.

### Calculations

- Load estimates round up trace, land, one via per receiver and
  maximum input budgets before the isolated detector. All fit the
  45 pF screen. The 20/10/5 pF budgets and missing ABT and F-series
  guarantees are [unchanged](clock-mesh.md#calculations). Check socket
  parasitics. The table uses the high capacitance line model and includes package capacitance.
- [CDCV304 pp. 3–6](https://www.ti.com/lit/ds/symlink/cdcv304.pdf)
  gives 3 pF typical per input. With 13.112 mm total XO trace at 0.12 pF/mm
  and three 0.30 pF vias, estimate 8.47 pF against [X1's 15 pF limit](qualification.md#clock-and-crystal).
  Verify actual fanout, TP20, lands, noise and the assumed ≤100 ps
  XO arrival difference. Confirm both enables at startup.
- U188's [two F112 clocks](timing.md#sources) can each draw 2.4 mA
  low. With 0.55 V at 12 mA and 68 Ω +3%, estimate 0.718 V low
  before copper and ground offsets. This leaves only 82 mV below
  0.8 V. Check the low-state curves and returns.
- C70 raises nominal AUX capacitance to 12.4 µF. At 1.5 times
  nominal and 1 V/ms allow 18.6 mA charging and 100 mA running
  against the [118.6 mA startup allocation](power.md). Verify
  combined supply current, bypass loops, unpowered receivers and
  [detector timing](layout.md#clock-tap) before freeze.

## Simulations

Use TI SCAC024 revision 1.3, the same nonlinear curves as the
[control](electrical-review.md#clock-receivers), per-pin package RLC
and the [transient solver](clock-mesh.md#simulations) with separate
net clamp current. Allow a 2.25 mm common output stub, then independent 0201
resistors (±3% total), one via and 0.15 pF/mm, 0.25 nH/mm per trace.
Use nominal lines and two opposing ±10% C and L cases with length
±0.5 mm tracking C. Include the 21.351 pF detector after R317.
Compare every zero/maximum receiver combination and every resistor
endpoint per output, plus common quarter, half and three-quarter
loads. Use both edges, three driver columns and 3.135/3.300/3.465 V.

| Integration step and sections | Branch cases | Longest 10–90% edge | Worst receiver excursion | Worst skew with reserves | Peak lead current |
| --- | ---: | ---: | ---: | ---: | ---: |
| 2.5 ps, 4 | 14,904 | 3.650 ns | 0.325 V | 1.639 ns | 78.61 mA |
| 1.25 ps, 8 | 14,904 | 3.661 ns | 0.308 V | 1.644 ns | 79.08 mA |

All cases crossed 1.5 V once, with no reversal above 1 mV in the
0.8–2.0 V band. The largest skew is on a falling edge from U134 to
U179. Those devices sample on rising edges and have no direct data
path. The model excludes receiver clamps and shared rail noise.

### Output current

[TI SCAS643I pp. 3–5](https://www.ti.com/lit/ds/symlink/cdcv304.pdf)
lists ±50 mA continuous total output current, ±50 mA clamp current
and ±24 mA recommended drive at 3.3 V. Page 4 also gives 70 mA
typical sinking at 1.65 V. None is a permitted pulse envelope.

![The U6 falling edge has a lower but longer current peak than the TI test load.](clock-current.svg)

Reconstruct lead current from the package R and L at each half step
and compare its peak with the solver. Pair rising and falling traces
at identical settings. For the remainder of a 62.5 ns cycle beyond
the two 14 ns windows, allow the largest absolute current in either
final nanosecond. Sum the individual maxima within each package. This
deliberately takes no credit for cancellation or different peak times.

| Envelope across both grids | Peak | Absolute mean | RMS | Longest time above 50 mA per pin per edge |
| --- | ---: | ---: | ---: | ---: |
| Any single output | 79.08 mA | 6.02 mA | 12.05 mA | 0.823 ns |
| U2, four pin sums | 273.78 mA | 13.67 mA | 41.64 mA | 0.750 ns |
| U6, four pin sums | 301.97 mA | 12.16 mA | 45.84 mA | 0.823 ns |

These are switching estimates. They exclude DC receiver current,
internal supply current and rail bounce. Net die clamp current was
below 1 µA. The package sums are stress estimates for the return
and bypass design. They are not measured supply currents.

For comparison, simulate [Figure 4 on p. 7](https://www.ti.com/lit/ds/symlink/cdcv304.pdf)
with 10 pF and two 140 Ω resistors, equivalent to 70 Ω to half
supply. Start in DC equilibrium. Across 72 cases per grid the fixture
peaks at 92.78 mA rounded up, but spends at most 0.357 ns per edge
above 50 mA. The proposed tree has a lower maximum peak and a longer
pulse. A 50 mA instantaneous cutoff would also reject TI's reference
load in this model. The comparison gives no guarantee for the longer
pulse. Verify duration, duty cycle, DC bias and simultaneous switching
against supported device limits before release.

### Short paths

Pool outputs at a common driver column, rail and edge. Compare
receivers sharing an output in the same waveform only. Retain a
100 ps reserve everywhere. Add 400 ps between packages and 100 ps
more for XO routing. The data sheet's skew figures use matched loads.
Validate these assumptions on routed copper, including package
mismatch, jitter and threshold offsets. These are finite sensitivity
tests, not bounds on every combination of silicon and temperature.

| Launch → capture | Signal | Budget ns | Late capture ns, both grids | Spare ns |
| --- | --- | ---: | ---: | ---: |
| U101 → U102 | Q2, Q7 | 1 | ≤0.662 | ≥0.338 |
| U171 → U172 | ACCEPT | 1 | ≤0.649 | ≥0.351 |
| U135 → U144 | CPU_OK | 1 | ≤0.924 | ≥0.076 |
| U135 → U101 | RESET# | 1 | ≤0.933 | ≥0.067 |
| U135 → U102 | RESET# | 1 | ≤0.940 | ≥0.060 |
| U136 → U134 | RUN | 1 | ≤0.920 | ≥0.080 |

The CSV covers eleven direct paths and four additional paths.
For clear release require the old clear state to persist past this
edge and check recovery before the next. Zero removal time is an
assumption. Confirm actual removal limits. All direct rising-edge
paths between packages of logic use outputs of the same clock IC.

### Digital timing and open I/O failure

The Revision E simulation ran the [six timing cases](timing.md#test-conditions) with routed
non-clock load floors and flights. Apply four constructed profiles
with U6 early, U6 late, early clear sources or late local clocks.
Use slow-column rising offsets at 3.135 V and falling offsets at
3.465 V as separate stresses. The simulator combines the U188
channels, so apply the early or late bound together.

- **19 ns minimum phase** — 24/24 passed. Flash termination setup
  had 0.328 ns spare. This extreme duty cycle is a stress case.
- **27.52 ns minimum phase** — 18/24 passed. This uses the
  [16 MHz phase allowance](layout.md#clock-tap). Six cases missed
  setup on falling IO_ACK at U144.17 by up to 4.45 ns. All six
  used an 18 ns release and the simulator’s 10 ns ACK drop delay.
  In a passing case, U144 IO_ACK had just 7 ps of hold margin.
- **Control** — even with aligned clocks at 50% duty, the minimum
  delay case missed setup by 1.85 ns. The next rise comes 31.25 ns
  after the fall. IO_ACK falls at 18 + 0.1 + 10 = 28.1 ns, leaving
  3.15 ns against 5 ns setup. Replaying the six failures with 4 ns
  and 12 ns drop delays passed all twelve runs. Both outcomes remain
  possible at the first synchronizer stage.

### Acknowledgement and retry

The fixed-delay control remains on hold. In a separate run use
[the interface pin list](southbridge.md#gate-connections-and-cancellation)
for U193, U194 and U196–199. Start at conditioned F_ACK, with READY
high. U196 forms OFFER from ARMED and IO_REQ, then gates F_ACK to
U144.17. Drop F_ACK 52 ns after PENDING clears, allowing for U192,
PIO, U200 and wiring. This is a stimulus assumption. It keeps F_ACK
high while the CPU releases the bus or a cancelled request drains.

Only U144.17 can take either value within its 5 ns setup interval.
Replay the old and new values and mix subsequent choices independently.
For an uncertain capture, allow ACK1 to change 50 ns after the clock,
plus wiring. Every other setup and hold check stays strict, including
ACK1 at U144.18. With 0.5 ns wire allowance, 62.5 − 50 − 0.5 − 5
leaves **7.0 ns** for ACK2. The model assumes ACK1 has resolved by
then. A negative control at 58 ns fails setup at U144.18 as expected.
The netlist connects ACK1 exclusively to that second stage. This is
a sensitivity test, with no measured metastability rate.

| Test | Passed | Observations |
| --- | ---: | --- |
| Standard sequence, both capture policies | 96/96 | Two of 48 profiles put falling IO_ACK in the setup window, by up to 2.711 ns. Both capture outcomes drained safely. |
| Three consecutive accesses | 1,388/1,388 | No stale completion, duplicate offer or simultaneous DSACK and BERR. Includes 44 mixed capture sequences. |

Offset IO_ACK by −7, −5, −2.5, −0.1, 0 and +2 ns around U144
edges 61 and 62. If first sampled high at 61, ACK2 arrives on 62
and IO_DONE wins at 63. If first sampled at 62, timeout wins at 64.
Also return F_ACK at 65 and 80 relative to U144. The latter arrives
during a blocked retry. Require timeout for the second, unanswered
access, then success at 12 for a fresh reply. Check every response
pulse including release and the number of OFFER edges per access.

### Rearm at OPEN

A separate run shifts the cancelled reply so that IDLE_IO rises at
the same six offsets around the next OPEN at U193.11. Check the
achieved offset at U193.12. Inside its setup interval, allow U193.9
to retain the old idle decision or take the new one. With the same
50 ns settling assumption plus wiring, ARMED settles at least
137.176 ns before IO_REQ. The clocked request stays low throughout
that interval. The old decision blocks OFFER for the beat. The new
one allows exactly one fresh OFFER. Withhold a valid reply in both
cases, check the timeout, then require the following access to work.
All **576/576** cases passed.

Keep the crossing review open until the actual return path,
metastability risk for both registers and power/reset transitions
are qualified. These runs assume valid supplies, stable READY and
a single transition in each setup interval. CPU boot and firmware
are unchanged.

## Reproduction

For the earlier placement and ACK studies only, use a checkout of
[`bb6ae10`](https://github.com/thomasdstewart/leo68k/tree/bb6ae10).
Run `make layout` and the [control extraction](electrical-review.md#reproduce-the-review)
through `scripts.route_stress` first. Retain its load CSV. Use KiCad 9,
Python with NumPy, SciPy and pcbnew, and GNU C++17. The optional plot needs Matplotlib.

```sh
export HOME="$PWD/build/home" OPENBLAS_NUM_THREADS=1
ibs=build/verification/cdcv304.ibs
/usr/bin/python3 -m scripts.pair_schematic
/usr/bin/python3 -m scripts.pair_layout
/usr/bin/python3 -m scripts.clock_pairs "$ibs"
/usr/bin/python3 -m scripts.clock_pairs "$ibs" --fine
/usr/bin/python3 -m scripts.pair_current "$ibs" --plot
/usr/bin/python3 -m scripts.pair_ack
/usr/bin/python3 -m scripts.pair_ack --rearm
/usr/bin/python3 -m scripts.pair_timing
```

The final command returns HOLD for the I/O failures. Review
`build/clock-pairs/study.pdf` page 3, the ERC report, netlist and
CSVs. KiCad reported zero ERC messages. The exported netlist
matched the intended changes. Use the [routed commands](#rebuild-the-routed-trial) for Revision E.

## Measurements open

After first delivery, power up with JP2 alone and U4 inactive.
Deskew active probes and account for their capacitance. Compare
TP20 and both CLKIN pins, then TP21–24 at U1.E1, U171.11, U101.11
and U136.11 with all other receivers, especially U135.11 and U144.11.
Use alternating reads, writes and refresh, then repeat with U4 active.
Require one crossing, ≤4 ns edges, <0.5 V excursions, period 40–80 ns,
phases 19–61 ns, positive signed margins on every path and valid
clock before 4.75 V VCC. Check U304.2 pulses ≥3 ns. Measure both
driver currents against confirmed limits. Probe IO_REQ, U196.6
(OFFER), U196.10 (F_ACK), U144.17, U144.16 (ACK1), U144.19
(ACK2), DSACK and BERR. Sweep ACK around release and clocks 61–64,
then stall until the next OPEN and check U193.12 and U193.9.
Require ARMED stable before IO_REQ, at most one OFFER per beat,
≥5 ns setup for synchronous captures, no double or stale
completion, only ACK at 63 and only fault on a tie at 64. No bench
measurements exist.
