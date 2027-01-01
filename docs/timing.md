# Timed northbridge verification

**Baseline digital model.** The [simulator][sim] uses the three
pin lists for all 91 standard logic packages. It starts at the digital
supervisor output. Boot, memory, refresh, termination and recovery from
an absent peripheral work with the RP2354B held in reset in the model.

## Key findings

- Releasing the timeout counters directly from AS# can violate clear
  recovery. U188 releases both local clear chains on falling CLK.
  Faster registers at U178–179 keep flash and ACK release within budget.
- AHCT address and write buffers would exceed the estimated delay
  budgets under SIMM loading. U117–118 are ACT244s instead. The loaded
  delays still need measurement.
- The [Revision E load and skew sweep](clock-pairs.md#rebuild-the-routed-trial)
  gives 20.998 ns CIIN# setup margin at 16 MHz and **−1.502 ns**
  at 25 MHz. It assumes one clean clock edge. Extra crossings remain open.
- At 25 MHz the baseline CIIN# setup margin is **0.5 ns**.
  Register hold has **0.6 ns** spare. Keep the clock and routing limits
  below when adding peripherals.
- Timeout wins a tie at clock 64. BERR# can reach the first possible
  sample with **zero** setup margin. It stays asserted until AS# rises.
  The CPU may take an extra clock to recognize it. Allow for this when
  measuring fault latency.

## Calculations

Use the RC25 column at both speeds, 4.75–5.25 V and 0–70 °C.
All delays below are in ns. Keep the more restrictive budgets from
[DRAM](dram.md#data-and-release-checks), [refresh](refresh.md#pin-timing-and-load-budgets)
and the [local bus](local.md#timing-calculations) when routing. Those
calculations allow independent path extremes that a finite set of
timed runs cannot cover.

### Revision E driver loads

**Calculation.** Keep the all-pin screen as a control. For external
load, count all copper and lands, the
receivers and every disabled bus pad. Exclude only the active driver's
own bidirectional terminal. The [CPU](parts.md#processor) drives
writes, U124 DRAM reads, U182 ROM reads and U189 peripheral reads.
The AHCT245 and LVC245A I/O values are typical, so the 5 and 6 pF
allocations need checking. See TI [AHCT245 pp. 5–6](https://www.ti.com/lit/ds/symlink/sn74ahct245.pdf)
and [LVC245A pp. 6–7](https://www.ti.com/lit/ds/symlink/sn74lvc245a.pdf)
electrical characteristics, Cio and the 50 pF switching fixture.

| External pF before extra allowance | CPU, 130 pF | U124 or U182, 50 pF | U189, 50 pF |
| --- | ---: | ---: | ---: |
| D24 | 31.797 | 46.797 | 45.797 |
| D25 | 31.894 | 46.894 | 45.894 |
| D26 | 31.408 | 46.408 | 45.408 |

The worst transceiver retains 1.106 pF with another 2 pF for contacts,
pull network and probing combined. HALT# includes feedback into U144.4
even though U144.2 drives it. Including nine vias, lands and coupling
gives 47.493 pF or **49.493 pF** with the same allowance. Check this
against the [independent trace estimate](board-review.md). Use low
capacitance probes and include the socket in that budget.

MA0 and WE# exceed the previous wiring allocation by 0.667 and
0.903 pF. At maximum module capacitance plus extracted wiring and
2 pF extra the ACT model below gives **19.77 and 25.74 ns**, within
25 and 30 ns. The previous 100/132 pF budgets already required
extrapolation beyond 50 pF. Keep the existing buffers for the prototype
and check delay and slew at the module before relying on this estimate.

**Simulation.** After `scripts.route_stress`, run
`python3 -m scripts.load_review`. Inspect `build/verification/stress/external.csv`
and `extra/routed-timing.csv`. With 2 pF extra on all seven nets,
including CIIN# at 53.668 pF, all six 16 MHz corners pass with
1 ns skew. Minimum CIIN# setup and hold margins are 18.598 and
76.8 ns. Four 25 MHz runs fail hold by 6.098 ns. The gate model
times control paths. Data loading above is a separate calculation.
The ACT and F21 delays above their test loads are estimates. Keep
25 MHz disabled and verify thresholds, turnarounds and actual loads
on delivery. No measurement or vendor extension is implied.

### Clear and release paths

An AS# or DS# assertion 18 after CLK falls leaves only 19 − 18 = 1
before the next rise in the shortest low phase. Even before decode,
this misses F161A recovery of 6 and AHCT273 recovery of 2.5.
For a normal transfer, ASLIVE and XFER release U188's two clears.
Each F112 sets on the **following fall**. At 25 MHz allow
40 − 18 − 5.5 decode − 2 routing/skew − 5 recovery = **9.5** spare.
From that fall to the next rise allow 19 − 7.5 clock to Q − 2
routing/skew − 6 recovery = **3.5** spare. This can add one clock
before ACCEPT. Edge 0 and the 64-clock decision still refer to ACCEPT.

At transfer end each F112 clears asynchronously. Keeping AHCT273s
would take 5.5 + 7.5 + 12.6 + 5.5 + 3 = 34.1 to deselect flash
against 30, and 41.7 to release byte ACK against 40 including the
extra gate and routing. ABT273 clear to Q takes at most 7.4. This
leaves **1.1** for deselect and **3.5** for ACK. The ABT273 hold
requirement is 1.2. U179's direct feedback has 2.5 − 1.2 = 1.3
before wiring. Its first stage receives a signal through U177 and U178.

### Buffer loading

For a sensitivity check, add `(load_pF − 50) × (5.25 − 0.8) / current_mA`
to the 50 pF maximum delay for excess capacitance. This assumes a
constant current equal to the DC test value through the full swing.

| Path | SIMM + wiring and probe | AHCT, 9.5 and 8 mA | ACT, 10 and 24 mA | Budget |
| --- | ---: | ---: | ---: | ---: |
| MA | 95 + 5 pF | 37.31 | 19.27 | 25 |
| WE# | 127 + 5 pF | 55.11 | 25.20 | 30 |

TI specifies switching at 50 pF. The extrapolation supplies a simulation
input only. It cannot establish slew or propagation at the socket.
ACT guarantees ≥3.76 V high and ≤0.44 V low at 4.5 V and 24 mA.
Eight times 24 mA is 192 mA, close to the 200 mA absolute continuous
package limit. Check supply noise, simultaneous switching and transient
current separately. Keep the ACT inputs within 8 ns/V.

### Fan-out and clock skew

`fanout.csv` lists individual receiver pins, including repeated inputs.
Allocate 10 pF per AHCT, ACT or ABT input, 5 pF per bipolar input or
disabled/bidirectional bus pad and another 5 pF per net for trace and
probe. These are engineering allowances. Include 20 pF per CPU input,
6 pF per flash input, 32 pF per module strobe and 16 pF per SIMM DQ.
Allow 130 pF on CPU address, AS#, DS# and R/W. Screen other paths at
50 pF except MA and WE# above. **D24 and D25 reach 50 pF** including
the [southbridge transceiver](southbridge.md#electrical-limits). On these
two nets allow the transceiver 6 pF instead of 5 pF and limit wiring
and probe to 4 pF. Recalculate before adding any receiver.

Revision E uses [eight independent outputs](clock-pairs.md#routed-calculations)
with one resistor for each of the sixteen receivers. The receiver sum
is 140 pF before wiring. Use signed launch-to-capture differences for
each path. The earlier 0.5 ns equal-load screen remains a control.
The [handshake study](clock-pairs.md#acknowledgement-and-retry) found a
setup violation at U144 even with aligned clocks. Verify both first-stage
outcomes and keep ACK2 timing strict.

Allow at least 4.8 mA low drive for U188's two clocks alone and
3 mA per clear input at U169.1 and U147.8. Include other loads and
margin. Recheck DC fan-out, supply demand and clock quality with
the selected packages. The load test covers capacitance.

## Simulation

Run `make timing` from the repository root with Python 3.10 or later.
`python3 -m unittest discover -s tests -p test_timing.py -v` also
compares the four saved files with new output, restores the direct
clear on one counter to demonstrate the violation, tests excessive
clock skew and D24 load, and checks both buffer estimates. `make check` runs this
suite in CI. Review intentional trace changes before replacing
the files under [sim/results][results].

| Clock | Six-case margins | Write across refresh, then read |
| --- | --- | --- |
| 16 MHz | [CSV][m16] | [VCD][v16] |
| 25 MHz | [CSV][m25] | [VCD][v25] |

The saved waveforms show the mixed-a case with a local time origin.
Open them in a VCD viewer at 1 ps resolution. A suffix `_n` represents
an active-low pin. The full traces, event indexes in ns, load table
and reports go to `build/review/timing/` in the CI review artifact.
Each event index gives a window for inspection including release time.

### Test conditions

- The event queue groups simultaneous changes. Gates use inertial
  delays, so a return to the original level cancels a pending change.
  Registers check clock widths, clear width and recovery, setup and
  hold on connected data or enable inputs. The 161 carry uses a
  direct clock-to-carry delay. The 245s model driver enables including U182 on flash.
- Use the propagation envelopes in [parts.py][parts]. Combine rising
  and falling limits conservatively except on the F08 ACK paths.
  Treat 1 ns entries for fast logic and driver enable or disable as
  assumptions where no minimum is specified. Allocate up to 30 ns for
  LS07 release including its pull-up. The analog reset ramp is outside
  the simulation.
- Run minimum and maximum delays with 0.1 and 0.5 ns per connection,
  respectively. Mixed runs use maximum delays except for the early
  Q7, ACK# and one DSACK path. Case a speeds DSACK0#, case b DSACK1#.
  Case a uses 19 ns high, 3 ns strobe assertion and 0 ns release.
  Case b uses 19 ns low, 18 ns assertion and 18 ns release. Strobes
  are relative to falling CLK. Offset odd-numbered CLK receivers
  by 0.5 ns in a and even-numbered receivers in b relative to the CPU.
- Apply address and control 20 ns after launch. A write delays DS#
  one clock with data valid 5 ns before DS#. Use 70 ns flash access
  and the [module read limits](parts.md#timing-at-the-module).
  Check data-valid windows and turnaround. The model stores control
  bits for the local latch. It does not store flash or DRAM payloads.
- Start from settled reset. Raise SUP_OK at 12 ns, begin clocks at
  100 ns and check startup and eight refresh cycles. Read high flash,
  the reset alias and its boundary, then remove the alias. Queue a
  bank 1 write during the refresh exclusion window and check both
  banks with longword and byte traffic. Check every RAS#, CAS# and
  WE# pulse during normal operation and match CPU responses to beats.
- Withhold I/O ACK across refresh. Inject synchronized decisions at
  clocks 63 and 64, then test an unmapped address, autovector and
  successful flash recovery. Assert reset during an active write.
  Check that strobes, drivers, overlay and CPU responses return to
  reset state. A truncated write invalidates RAM.

### Results

All 12 runs passed 56 margin checks each. Selected minima in ns follow.
Positive values are spare time after subtracting the requirement.

| Check | 16 MHz | 25 MHz |
| --- | ---: | ---: |
| Register setup / hold | 5 / 0.6 | 4.5 / 0.6 |
| Clear recovery | 4.5 | 4.5 |
| CIIN# setup | 23 | 0.5 |
| DSACK assertion skew allowance remaining | 2 | 2 |
| RAM data before first ACK | 58.1 | 13.1 |
| Read data setup | 130.5 | 63 |
| Write data setup | 182 | 114.5 |
| RAM release before CPU write | 3.2 | 3.2 |
| Flash deselect | 1.6 | 1.6 |
| Flash release before CPU write | 3.2 | 3.2 |
| BERR# setup at first opportunity / one fall later | 0 / 62.5 | 0 / 40 |
| Refresh interval against 15,625 ns | 7,625 | 10,505 |

The stalled read accepts the first legal BERR# sample. The clock-64
tie deliberately waits another falling edge and checks that the fault
persists without ACK. Both use a 2 ns setup check. The model makes no
guarantee of first-edge recognition on a board. See [refresh](refresh.md#deadline-proof)
for the rolling refresh proof and [local bus](local.md#simulation) for
the wider settled transaction sweep.

These are scripted external cycles. They omit CPU execution, the I/O
peer, arbitrary phase and part-delay combinations, analog hazards,
metastability, power ramps and extracted board parasitics. A short
pulse can be filtered by the model. Recheck measured loads and
propagation before relying on these margins.

The [separate routed sweep](fabrication.md#simulation-and-software-review)
uses estimated routed loads. All twelve cases pass, as do the
[indicator checks](board-review.md#indicator-load-check).
Preserve the 50 pF limit on F12 and H2.

## Bench checks — open

No measurements exist. Start at 16 MHz with the RP2354B held in reset.
Repeat at the upper target with a qualified source. Record board and
parts revision, rail, temperature, actual clock, calibrated probe
loading and skew, captures and measured extrema.

| Probe points and procedure | Pass limits |
| --- | --- |
| Deskew active probes. Compare CPU E1 with U188.1/.13, U101.11, U129.2, U134.11, U172.2 and U179.11 during alternating reads and writes. Sweep duty cycle within the [CPU limits](parts.md#clock-and-reset). | Period 40–80 ns, high and low 19–61 ns, edges ≤4 ns, positive [signed clock margins](clock-pairs.md#short-paths). |
| Capture AS# J2, DS# K2, U188.15/.14 and .5/.9, U172.1, U177.1, U179.1 and clocks. Trigger on late strobes and consecutive flash reads. | U188 clear inactive ≥5 ns before falling CLK. Recovery ≥6 ns on F161A, ≥2.5 on AHCT273, ≥2 on ABT273. ABT data setup/hold ≥2.5/1.2 ns. Flash CE# high within 30 ns of release. |
| Toggle all address bits and alternate reads and writes at both banks. Compare U117/118 inputs with MA and WE# at the [SIMM contacts](parts.md#simm). Capture RAS#, CAS#, both sides of U121–124 and CPU L1, G2, F1. | Loaded MA ≤25 ns, WE# ≤30 ns. At the SIMM require monotonic 2–50 ns transitions, low ≤0.8 V and high ≥2.4 V. CIIN# setup/hold ≥2/8 ns, DSACK skew ≤7 ns. Meet all [DRAM limits](dram.md#bench-checks--open) without overlap. |
| Trigger on IO_REQ. Withhold ACK and then use an isolated fixture for edges 63 and 64. Probe TC6, H1, G2, F1, E2, AS# and refresh strobes. Reset via MR# during a write. | ACK only at 63, fault only on timeout or tie. BERR# stable ≥2 ns before recognition through AS# release. Responses inactive within 40 ns of release. Next legal read succeeds. Meet [refresh](refresh.md#bench-checks--open) and [restart](local.md#bench-checks--open) limits. |

## Sources

- [Motorola and memory references](parts.md#evidence). MC68030EC/D
  Rev. 1 pp. 5–10, specs 6, 9, 12–17, 27–32, 47A/B, 55, 60–61 and
  notes 2, 12–13. MC68030 UM [pp. 7-36, 7-42 and 7-103–105](local.md#sources).
  SST39SF040 DS20005022C pp. 11–14. Micron MT16D832M-6, unpaginated
  AC and capacitance tables, [notes and limits](parts.md#timing-at-the-module).
- TI [SN74F112 SDFS048A][112] pp. 2-1, 2-3–2-4, D package,
  1.2–7.5 ns from CLK or clear, 5 ns minimum clock phases, clear
  pulse and recovery. [SN74ABT273 SCBS185B][273] pp. 1, 3–5,
  PW package, CLK to Q 2.5–7.3 ns, clear to Q 2.5–7.4 ns,
  clock phases and clear pulse ≥3.3 ns. Use TI hold and clear limits.
- TI [SN74ACT244 SCAS517G][244] pp. 3–7, PW package, 1.5–10 ns
  at 50 pF. Original [SN74AHCT244 SCLS228O][old] pp. 4–5.
  See [DRAM](dram.md#ti-pin-and-timing-references),
  [refresh](refresh.md#sources) and [local logic](local.md#sources)
  for the remaining pin, load and switching tables.

[sim]: https://github.com/thomasdstewart/leo68k/tree/main/sim
[parts]: https://github.com/thomasdstewart/leo68k/blob/main/sim/parts.py
[results]: https://github.com/thomasdstewart/leo68k/tree/main/sim/results
[m16]: https://github.com/thomasdstewart/leo68k/blob/main/sim/results/16MHz.csv
[m25]: https://github.com/thomasdstewart/leo68k/blob/main/sim/results/25MHz.csv
[v16]: https://github.com/thomasdstewart/leo68k/blob/main/sim/results/16MHz.vcd
[v25]: https://github.com/thomasdstewart/leo68k/blob/main/sim/results/25MHz.vcd
[112]: https://www.ti.com/lit/ds/symlink/sn74f112.pdf
[273]: https://www.ti.com/lit/ds/symlink/sn74abt273.pdf
[244]: https://www.ti.com/lit/ds/symlink/sn74act244.pdf
[old]: https://www.ti.com/lit/ds/symlink/sn74ahct244.pdf
