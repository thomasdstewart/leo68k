# leo68k build plan

## Project summary

**Build one four-layer motherboard. Fabrication and assembly remain on hold.**
Revision D is the main [KiCad project](hardware/README.md). Its 204 × 155 mm
outline extends 20 mm north of the old C logic area. Use a 60 W cable
and fixed 20 V at 3 A on J9 for the [onboard supply](docs/usb-power.md).
J1 and J10 remain bare. Program U300 before first power. No power
daughterboard or controller firmware is required. Use only the
[D review package](hardware/jlcpcb/README.md) for current dimensions.
[Revision C](https://github.com/thomasdstewart/leo68k/tree/56a1eb4/hardware)
is archived for comparison.

| Steps | Evidence so far | Work left |
| --- | --- | --- |
| 1–9 | CPU, standard logic, DRAM, local boot and southbridge designed and modelled | Verify electrical corners, independent reset and real memory |
| 10–14G | Board routed, indicators, firmware, ROM, monitor and diagnostic boot exercised offline | Fit, signal integrity, timing and actual boot |
| 14H–J | Baseline package, findings and controls reviewed offline | Carry unresolved supplier and first-article checks into 14V |
| 14K–M | External power prototype design superseded, dual CDC and four mounts retained | Verify the new inlet, clearance, standoffs and cable loads |
| 14N–O | Revision C sourcing map and reproducible JLCPCB HOLD package | Requalify all changed parts and regenerate all outputs |
| 14P–Q | Single-board power requirements and integrated design | Qualify startup and fault response |
| 14R | [Routed D and inspected both faces](docs/layout.md) | Resolve tap return paths, AUX measurements, clamping and assembly exceptions |
| 14S | [D sourcing and fixture](docs/sourcing.md) reviewed offline | 47 placement exceptions, lot evidence and actual fixture results |
| 14T | [AUX, reset monitor, regulator and thermal budgets revised](docs/usb-power.md#voltage-limits) | Screen lots, prove isolation, resolve clock skew and ringing, qualify cooling and latency |
| 14U | [Routed D rebuilt and compared](docs/verification.md) | Review CAM, assembly, power and physical limits before 14V |
| 14V | Open | Freeze only after release blockers close |
| 15A–F | NetBSD reference, emulator and diagnostic kernel with MMU and fault recovery | Check real CPU and devices |
| 16–18 | Shell, persistent SD root, upload and PPP tested in simulation | Timing, recovery, security and physical peripherals |
| 19 | [Clean rebuild and boot checks](docs/verification.md) complete offline | 14U repeats this on D. Measure the first article |
| First article | No measurements | Inspect, power up under limits, boot independently, then test the full machine |

First target **16 MHz**, JP2 fitted and U4 held in reset or absent.
Keep the [physical service timing check](docs/firmware.md#linked-service-paths)
open. Neither emulated success nor Step 19 authorises fabrication.

## Completing a step

Work one step at a time. Read [README.md](README.md), the selected step and
its linked evidence. Preserve independent 68030 boot with JP2 fitted and
JP1, JP3 and JP4 open. Keep the northbridge in standard 74-series logic. Start at 16 MHz.
Check the 25 MHz timing limit separately. No cycle may be shorter than
40 ns including tolerance and jitter.

Update this plan and the [design record](docs/README.md) together. Cite
data sheet pages, state assumptions, add tests and report changed files,
commands, results and model limits. Mark only the demonstrated work complete.
Carry failures, missing evidence and unresolved choices into an identified
follow-up. Keep calculations, simulations and bench results separate.
A bench check stays open with probes, procedure and pass limits until
measurements exist. It need not block further design or emulation.

For 14H–V, copy the **Prompt** under the chosen step into Codex, Claude
or Qwen with the repository available. Use that step’s checklist as the
completion criteria. Keep the four-layer design. Recheck earlier decisions
when later changes affect them, especially connector labels and clearances.
Keep fabrication and assembly on hold until the final review.

## Completed design work and outstanding actions

The [bench index](docs/README.md#design-progress) links each step to its
physical checks. The outstanding actions below refer to the revision steps
and software milestones that follow.

| Step | Completed work | Outstanding action |
| --- | --- | --- |
| 1 · [Parts](docs/parts.md) | RC25, FPM SIMM and flash pin tables, clock and loading calculations | 14F–V · Source matched parts and confirm socket tolerances. Qualify clock startup and total rail demand beyond the 1.621 A core estimate. |
| 2 · [Bus](docs/bus.md) | Physical map, C and assembly constants, alias, cache policy, IACK and timeout tests | First article · Capture ACK at clocks 63 and 64 and verify recovery. Steps 15–16 must preserve uncached I/O and handle fault frames. |
| 3 · [SIMM](docs/simm.md) | Both banks, all 16 byte masks, split and unaligned transfers | First article · Check J2 sample fit and plating. Measure lane order and guarded writes across bank and RAM boundaries. |
| 4 · [DRAM](docs/dram.md) | Buffered writes, revised strobes, gate assignments and pin simulation | 14F–G · Recheck loaded MA and WE#, data before ACK and precharge. Verify the 1.4 ns DSACK skew and 2.7 ns turnaround margins. |
| 5 · [Refresh](docs/refresh.md) | Eight startup cycles, arbitration and rolling deadline proof under stalls and HALT | First article · Measure pending-register timing and both banks at clock extremes, including reset and continuous traffic. |
| 6 · [Local bus](docs/local.md) | Reset sequencing, vectors, flash waits, sticky overlay, LED1 and response exclusion | First article · Verify the buffered indicators and screened divider. Recheck peripheral RESET, HALT release and flash isolation. |
| 7 · [Timing](docs/timing.md) | Revised buffers and clears, gate traces and six corners at each clock | 14F–G · Extract interconnect. Check ≤0.5 ns clock skew, hold and the 0.5 ns CIIN# setup margin at 25 MHz. Allow a later BERR# sample. |
| 8 · [Southbridge](docs/southbridge.md) | Register contract, pinout, PIO, interrupt and stale-reply protection | 14C–G · Confirm RP stepping, D24/D25 loading, reset isolation, rearm and ACK deadlines with the actual interface. |
| 9 · [Schematic](docs/schematic.md) | Five child sheets, service pads, ERC and netlist comparison | 14F–V · Confirm drawing suffixes, sample fit and qualify power, bypass and protection. |
| 10 · [Test ROM](docs/rom.md) | 512 KiB image, vectors, disassembly, DRAM execution and all 14 LED fault codes | Standalone simulation repeated. Verify programmed flash and fault codes on the first article. |
| 11 · [Layout](docs/layout.md) | Revision C routed, strict DRC and parity passed, review plots and assembly exports generated | 14B–V · Socket fit, return paths, stackup, supplier rules and manufacturing release remain open. |
| 12 · [Core bring-up](docs/bringup.md) | Emulated independent boot, two 32 MiB sweeps, ten injected faults and timed replay at both clocks | 14G replay passed. On the first article check retention, bus timing and boot with U4 held in reset, then absent. |
| 13 · [I/O firmware](docs/firmware.md) | Arm build, simulated devices and linked service estimate of 201 of 280 cycles at 144 MHz | Bound contention and verify SD specification pages. Test physical USB, RTC and media on the first article. |
| 14 · [Monitor](docs/monitor.md) | Six commands, protected memory, ELF checks and test payload handoff in simulation | 14E · Heartbeat, offline handler and media faults tested in simulation. Verify physical fault dispatch on the first article. Step 15 verified the kernel handoff in simulation. |

### Board review completed after Step 14

- [Placement and logic](docs/board-review.md#placement-and-consolidation).
  All seven possible gate pairs cross functional blocks. Keep the 91
  northbridge and 12 interface packages in place. Revision C uses three spare gates.
- [Routing and screening](docs/layout.md#key-findings). Via count fell from
  4,543 to 2,716 with no via centres in SMD pads. All 399 estimated loads
  and 12 routed timing cases passed. CIIN# has just 0.091 pF spare in
  that model. These results apply to the existing circuit.
- [Review package](docs/fabrication.md#reproduce-the-review). The local
  HOLD archive contains provisional sourcing, Gerbers, drills, BOM, CPL and
  check reports. Never submit it. The [review PDFs](hardware/README.md#github-actions)
  are available in Git and on Pages.

## Before fabrication

Work through the following steps in order. The numbered links refer to
the six supplier and engineering checks in the [fabrication review](docs/fabrication.md#release-checklist-in-dependency-order).
Record drawings, supplier decisions and report paths against the candidate
revision. Keep unresolved checks open if supplier evidence is unavailable.
Continue independent analysis and simulation while waiting for drawings
or quotes. Never treat missing approval as a pass.

### 14A · Check indicator loads — design complete

- [x] Keep LED1 as STATUS and reserve [three positions and a top window](docs/board-review.md#visibility-and-placement)
  at the south edge. The proposed aperture and northbound J8 cable clear
  the footprint bounds. See 14B for revised tolerances and open sample checks.
- [x] Reject the direct taps. [Use U197.8 and U185.8](docs/board-review.md#four-indicators)
  to feed U145. The candidate budgets 47.943 pF on CPU_RESET# and
  48.969 pF on HALT# including a 2 pF reserve each. `make indicators`
  checks loads, drive, heat, timing and reset behaviour. Revision C uses
  actual pin tables and routes. HALT# now estimates 47.519 pF.

### 14B · Freeze mechanical interfaces — drawing review complete

- [x] [Check 1](docs/fabrication.md#1--freeze-parts-and-mechanical-interfaces).
  Reviewed all 50 [assignments](hardware/footprints.csv) against part or
  family drawings. Replaced the assumed grids with U1 individual
  receptacles and J2 TE 5822021-4. Rerouted and checked the board.
  `make mechanical indicators` tests the [mechanical design](docs/mechanical.md)
  including locator holes, access and the revised viewing budget.
- [ ] Keep [sample checks](docs/mechanical.md#bench-checks--open) open.
  For 14F qualification confirm U1 engagement and force, M-6 plating, capacitor suffixes,
  harnesses and carrier drawings. Gauge the 14D key. 14F–V require finished
  hole tolerances, retention, support, height, aperture and cable checks
  before release. Revisit any affected land pattern if the parts change.

### 14C · Qualify the parts list — design review complete

- [x] [Check 2](docs/fabrication.md#2--qualify-every-electrical-choice).
  [Screened all 307 SMT placements](docs/qualification.md), matched 301
  to JLCPCB and checked all 37 TI order codes against package addenda.
  Added the [separate build list](hardware/build-list.csv), a 30-placement
  quote list and a forecast for the indicator parts. U2 changes packing only.
- [ ] For 14F qualification obtain controlled socket, capacitor and carrier drawings.
  Before 14V obtain approved supply for the 12 flagged parts,
  including seven SMT placements without codes. Require matched socket samples,
  A3 or later RP2354B lot evidence, clock, bias and thermal qualification.
  Record [physical results](docs/qualification.md#bench-checks--open)
  on the first article. Keep fabrication on hold.

### 14D · Revise the circuit and power design — design complete

- [x] [Check 3](docs/fabrication.md#3--qualify-footprints-and-power).
  [Calculated](docs/power.md) rail demand, inrush, contact drop and
  clock limits. Specified the original J1 key (superseded by 14K) and external interlock.
  Tested startup and fault inhibition. Selected 10 µF for C27, separated
  the C26 feedback path, revised the LX cutout and checked stencil geometry.
- [x] Routed D1–3 and [all four indicators](docs/board-review.md#four-indicators).
  Checked real pin tables, polarity, isolation, BOM, load and release
  timing. Logic placement, CPU diagnostic and monitor are unchanged.
- [ ] For 14F qualification require JLCPCB acceptance of U4 lands and stencil,
  signed limits for C26/C27, hot L1 and total R1/R2 error, and a
  mechanical check of the new J9 inlet. Before release qualify the actual
  sequencer, supply, clock duty and startup, transient protection and
  cooling. Record [first-article measurements](docs/power.md#bench-checks--open)
  when hardware exists. Keep the 24.9 MHz option on hold.

### 14E · Add the monitor heartbeat — complete in simulation

- [x] [Pulse STATUS](docs/monitor.md#status-heartbeat) only at the online
  prompt. Verified timer rollover, delayed link, input during pulses and
  transition-only writes. Commands, offline handling and payload entry
  restore steady light. The independent diagnostic image is byte-identical.
- [ ] Check [real cadence, fault dispatch and handoff](docs/monitor.md#bench-checks--open)
  on the first article. Software injection bypasses the BERR stack frame.

### 14F · Route and inspect the revised board — offline review complete

- [x] Keep four layers on the 220 × 135 mm board. Retain the In1 ground
  plane and the In2 supply pours. Review their discontinuities below.
- [x] Add [front and back legends](docs/layout.md#assembly-legends) and
  check the [parts table](README.md#parts) against the exported schematic.
  Check the legend-only change for unchanged routed lengths, via counts, parity and
  [indicator branch budgets](docs/board-review.md#indicator-load-check).
- [x] Draw the eight branches in each [bussed network](docs/schematic.md#reading-a-resistor-network).
  Mark all 18 common pins and rails. Label all 215 individual
  [resistors and capacitors](docs/layout.md#resistors-and-capacitors)
  on the component side, with 196 values where space permits.
- [x] Label all 98 [test points](docs/layout.md#finding-a-test-point)
  on the pad side and export the probe map. Check the nearest pad,
  mirroring and the assembly PDF against the schematic and PCB.
- [x] Screen the [adjacent pours](docs/layout.md#plane-coverage) for
  the four clock outputs, D24–25 and both halves of the USB pair.
  Export the coordinates of each sampled interval for routing review.
- [x] Check [nominal via edges against paste](docs/fabrication.md#via-edges-and-paste).
  The closest drill edge is 0.090 mm away and the closest land edge is
  0.015 mm away. Check the supplier tolerances separately.
- [x] [Check 4 design review](docs/fabrication.md#4--qualify-the-routing).
  Remove the two D25 supply crossings and replace the long CLK.2 and CLK.3
  gaps. [Review return paths](docs/layout.md#return-paths-across-the-board)
  across 552 routed nets and all 1,838 signal vias. Retain the shorter
  crossings for extraction. Widen the 3V3 inlet and check supply necks,
  bypass loops and the [U4 regulator](docs/power.md#layout-and-stencil).
- [x] Reroute the [USB pair](docs/layout.md#usb-pair) with R44 clear of
  both lines. Check mismatch, coupling and nominal impedance. Apply
  drill, mask and stencil registration sensitivities to both faces.
- [x] Repeat routing, parity, indicator, load, plane and timing checks.
  [Inspect copper, drill, mask, paste and assembly plots](docs/layout.md#plot-inspection).
  Check probe references, polarity marks, courtyards and fiducial provision.
- [ ] **Qualification hold.** Close the 14B–D drawing, sample, harness
  and part actions above. Confirm the finished stack, drills, mask,
  finish, paste and via treatment with JLCPCB. Resolve the 14G findings
  below before fabrication. Agree the 14V panel fiducials. Leave
  [printed legends, fitted access and physical tests](docs/layout.md#bench-checks--open)
  open until measurements exist.

### 14G · Verify the release candidate — engineering run complete, release blocked

- [x] Widen [AUX and bridge VCC](docs/power.md#routed-distribution).
  Repeat the routing checks on four layers with 35 µm copper throughout.
  The worst AUX drop across both DC meshes is 18.001 mV against 20 mV allowed.
- [x] Run [Check 5](docs/fabrication.md#5--close-design-verification).
  Save [return paths](docs/layout.md#return-paths-across-the-board)
  including 52 signals over both supplies, the step response estimates,
  399 loads, 12 timing cases, 374 placement checks and all 848
  [via registration exceptions](docs/fabrication.md#via-edges-and-paste).
  Project DRC, parity and connectivity pass.
- [x] Repeat independent boot, RAM and fault injection, bus timeout,
  refresh under stall, monitor handoff and concurrent RP peripheral
  tests. Save traces, margins and checksums with
  [`make verify-candidate`](docs/fabrication.md#reproduce-the-review).
- [ ] Obtain supplier DFM, stack, 90 Ω USB, via treatment and placement
  preview approval. Resolve return discontinuities and verify extracted
  loads, ringing, slew and timing at both clocks, especially the
  0.083 pF CLK.3 allowance. Qualify hot power and thermal margins.
  Repeat 14F and 14G after copper, stack or manufacturing changes.
- [ ] Establish a worst-case RP arbitration limit or revise the service
  path. 14T brings three additional waits down from 312 to 279 cycles.
  Verify [SD protocol pages](docs/firmware.md#sources-and-open-checks).
  Physical tests below remain open until measured.

### Management changes before the first-article freeze

- [x] Route [remote reset](docs/management.md#remote-reset) on GPIO31.
  Add the CDC 1 command, normally open JP3 and hardware timeout.
  Leave the independent boot path and ROM images unchanged.
- [x] Check [SD wiring](docs/management.md#sd-upload). U4 is the sole
  SPI master. No additional pins or bus switch are needed.
- [x] Implement [protected in-system ROM programming](docs/management.md#rom-update).
  U182 and U205–208 provide a registered write path. Leave JP4 open
  by default. Keep the socket and external programmer for first use and
  recovery. The CDC 1 bridge and RAM flasher have software tests.
- [ ] Before release confirm the new D26 load, DS# turnaround, FD bus
  timing, reset inhibition and write pulse at U3. Test interruption and
  external recovery with a sacrificial device. Recheck both board faces.
- [ ] Confirm D’s VCC ramp limit of 0.026 V/ms, revised assembly quotes,
  3V3 return paths and timer component corners. Carry the [reset bench
  tests](docs/management.md#bench-checks-open) into first article.

### 14H · Review the existing first-article files — baseline checked in 14U

- [x] Record the [Revision C source commit](https://github.com/thomasdstewart/leo68k/blob/a6ab2b55e610369178c5ab7f24a6e718c6c94a6e/docs/verification.md#baseline-comparison), review files, checksums and
  open 14B–G and management findings. Use the [archived C package](https://github.com/thomasdstewart/leo68k/tree/56a1eb4/hardware/jlcpcb)
  as a baseline for comparison. Final approval belongs to 14V.
- [x] Carry missing supplier evidence forward. Work on 14I can begin
  without a quote, sample or physical board.

**Prompt**

> Read README.md and PLAN.md. Follow “Completing a step” for 14H only.
> Inventory the current candidate and record which claims need new evidence
> after the planned changes. Keep the existing package on hold.

### 14I · Resolve the board review findings — offline review complete

- [x] Review the five ERROR findings and six UNVERIFIED findings in order.
  Keep all 17 source IDs in the [findings register](https://github.com/thomasdstewart/leo68k/blob/a6ab2b55e610369178c5ab7f24a6e718c6c94a6e/docs/review-findings.md).
  Both original logs are archived in Git at `da4dd04`.
- [x] Track each finding in the design record with the affected revision,
  reproduction, evidence, correction and regression result. Distinguish
  fixed, disproved, already resolved and still open. Give each open item
  a next check and state whether it blocks release.

- [x] [Recorded all 11 findings](https://github.com/thomasdstewart/leo68k/blob/a6ab2b55e610369178c5ab7f24a6e718c6c94a6e/docs/review-findings.md). Added U3 to
  the bypass check, refreshed four verified TI pins and blocked automatic
  U4 allocation. The original 38-placement quote is superseded by 14N.
- [ ] Before release require A3+ evidence and L1 hot limits. Carry the
  [physical checks](https://github.com/thomasdstewart/leo68k/blob/a6ab2b55e610369178c5ab7f24a6e718c6c94a6e/docs/review-findings.md#bench-checks-open) forward.

**Prompt**

> Read README.md, PLAN.md and [the findings register](https://github.com/thomasdstewart/leo68k/blob/a6ab2b55e610369178c5ab7f24a6e718c6c94a6e/docs/review-findings.md).
> Use the archived logs linked there. Follow “Completing a step” for 14I
> only. Investigate one finding at a time against the current
> design, generated netlist, source data sheets and tests. Check the STATUS
> path, actual bypass placement and counts, TI file provenance and RP2350-E9
> lot requirement. Then resolve boot storage, missing test prerequisites,
> SIMM references, L1, BOOT# bias and LED2 polarity. Fix confirmed defects
> at source and rerun the affected checks before moving on. Verify file
> identity before changing a digest. Record evidence for every ID, including
> anything that still needs a sample or supplier response. Finish with
> `make check` and reconcile the register against the cleaned log.

### 14J · Label headers, jumpers and switches — offline review complete

- [x] Check the [pin assignments](docs/schematic.md) against the exported
  netlist and mating view. Mark pin 1, ground, voltage and signal direction
  where relevant. Compare J3 with named SWD probe standards and publish
  the adapter mapping if needed. VTREF is sense only. Mark power and
  data roles on the external connectors and card orientation at J5.
- [x] Label each pin of J6 radio, J7 RTC and J8 panel. Check these proposed
  legends in pin order against the board as viewed from the component side.

  | Header | 1 | 2 | 3 | 4 | 5 | 6 |
  | --- | --- | --- | --- | --- | --- | --- |
  | J3 SWD | VTREF | SWCLK | GND | SWDIO | RUN | GND |
  | J6 radio | 3V3 | GND | ESP RX | ESP TX | EN | GND |
  | J7 RTC | 3V3 | GND | SDA | SCL | INT# | GND |
  | J8 panel | IN0 | IN1 | GND | OUT0 | OUT1 | GND |

- [x] Mark JP1–JP4 with their fitted function and safe defaults. Distinguish
  master reset, RP hold, remote reset enable and ROM write enable. Verify
  [SW1 resets both processors](docs/management.md#remote-reset) and SW2
  selects RP USB boot when held through RUN release. Add a short line of
  first-use guidance in the free lower-right area. Reserve screw clearance
  for 14M. Revisit the legends after 14K–M.

- [x] [Labelled all 24 header pins](docs/layout.md#external-controls-and-pin-legends),
  four shunts, both switches, USB and card entry. Verified assembly views,
  net alignment and unchanged copper. J3 needs a Cortex Debug adapter.
- [ ] Check the actual print and mated clearances on the first article.

**Prompt**

> Read README.md and PLAN.md. Follow “Completing a step” for 14J only.
> Make the board usable without a pinout printout. Trace each header,
> jumper and switch before adding concise silk. Check SWD compatibility,
> distinguish the radio’s RX/TX from the host’s and show the panel inputs
> and lamp control outputs. Try “RESET BOTH”, “HOLD FOR RP USB BOOT” and
> “RAM TEST · FIT JP2 ONLY · START 16 MHz” where they fit. Preserve existing
> part, polarity and test point labels. Run `make check site`, compare
> copper and connectivity before and after, and inspect both assembly
> views and renders at actual size for clipping, collisions and readability.

### 14K · Replace the main power header with USB-C — prototype design complete, superseded by 14P

- [x] [LEO-PD-01](https://github.com/thomasdstewart/leo68k/blob/a6ab2b55e610369178c5ab7f24a6e718c6c94a6e/docs/usb-power.md) replaces the J1 header with
  a captive output loom from a panel USB-C sink. Compared contracts,
  allocated startup and radio loads at both clocks and selected fixed
  20 V at 4 A with a 5 A marked cable. Four-layer CPU routing retained.
- [x] Built the independent controller and exercised its contract,
  reset, sequencing, brownout, clock and shutdown policy on the host.
  Checked J4 VBUS separation in the netlist. Keep J4 dual CDC for 14L.
  Charger-only operation with JP2 fitted needs no RP firmware.
- [x] Retired the fixture for D. Keep the 14K firmware, simulations and
  bench procedure as C records. Apply the [D checks](docs/usb-power.md#bench-checks--open)
  in 14V, including charger-only independent startup.

**Prompt**

> Read README.md, PLAN.md and docs/power.md. Follow “Completing a step”
> for 14K only. Design and implement USB-C as the main power input.
> Compare practical PD contracts, select orderable parts and show the
> rail budgets and fault sequencing before replacing J1. Preserve the
> MR# safety function without depending on RP firmware. Check CC, VBUS
> isolation, inrush, reverse current, discharge, heat, return paths and
> the effect on USB data. Update the schematic generator, PCB, parts,
> harness, instructions and tests. Run `make mechanical verify-candidate`.
> Record any unmet margins and leave physical power checks open.

### 14L · Choose the USB console and management arrangement — review complete

- [x] [Keep composite J4](docs/management.md#usb-port-choice) and the
  separate USB-C PD supply. Documented discovery, the two alternatives,
  connection and recovery. No routing or firmware changes.
- [x] Checked CDC 0 console and CDC 1 management concurrently, disconnect,
  embedded commands and exclusive reset, flash and SD behaviour.
- [ ] Before release allocate production USB identifiers, test host
  enumeration, DTR and [physical recovery](docs/management.md#limits-and-recovery).

**Prompt**

> Read README.md, PLAN.md, docs/management.md and the USB descriptors
> and serial parser in firmware/rp2354b. Follow “Completing a step” for
> 14L only. Explain how to find and open both ports today. Compare the
> three options in a table and include 14K power constraints. Show how
> a user would power, connect and recover each option. Prefer retaining
> dual CDC when it meets the requirements. Keep this a review until a
> change is agreed. Test simultaneous console and management, disconnects,
> binary data containing command strings and reset, SD and flash interlocks.
> Record the selected roles for the silk, firmware and host tools.

### 14M · Add four corner mounting holes — design complete

- [x] [Four Ø3.4 M3 clearances](docs/mechanical.md#corner-mounting)
  on 210 × 125 centres. Added two 10 mm copper-free strips to clear
  the SIMM and microSD. Retained all four layers and existing routing.
- [x] Updated drawing, hardware list, indicator window and probe offsets.
  Check all seven NPTH hits separately from the plated J4 slots.
- [ ] Before release confirm the carrier reaches the new east edge and
  [measure fit, isolation and supported deflection](docs/mechanical.md#bench-checks--open).

**Prompt**

> Read README.md, PLAN.md and docs/mechanical.md. Follow “Completing a
> step” for 14M only. Place four corner standoff holes and publish a
> dimensioned mounting pattern. Check unplated clearance holes first.
> Reroute and refill as needed. Add tests for hole count, size, locations
> and mechanical and copper clearances. Run `make mechanical verify-candidate`,
> inspect the drill plots and both assembly views and repeat the affected
> 14F–G checks. Leave physical fit, insulation and deflection open.

### 14N · Match every part to JLCPCB assembly — mapping complete, sourcing on hold

- [x] [Catalogue and purchasing review](docs/sourcing.md#procurement).
  Linked the [Parts table](README.md#parts), checked all 71 codes and
  reconciled 347 SMT and 27 through-hole positions with the CPL.
- [x] Confirmed C6930 at U117/U118 and C2863859 at U204. Specified
  exact TI supply for U147, U181, U183, U208 and U131–133. No approved
  JLCPCB code for either group. Budgeted losses for a five-board estimate.
- [ ] Before release obtain the 28-placement quote, including consignment
  and U4 A3+ evidence. Resolve the J2 listing conflict and U1 contacts.
  Approve lots, feeders, orientation and through-hole work with JLCPCB.

**Prompt**

> Read README.md, PLAN.md, docs/qualification.md and hardware/jlcpcb.csv.
> Follow “Completing a step” for 14N only. Check every fitted part against
> the live JLCPCB library. Start with SN74ACT244PWR (C6930) and
> SN74AS27D (U147, U181, U183, U208). Check exact matches, approved
> packing variants and supplier sourcing before assigning manual work.
> Never guess a code. For a substitute,
> recheck pinout, logic levels, timing, load, power and land pattern before
> adoption. Keep unresolved rows visible and block release on unapproved
> parts. Run `make jlc-review check site` and test link generation, missing
> codes, quantities, reference coverage and BOM/CPL agreement.

### 14O · Prepare and version the JLCPCB order files — HOLD package prepared

- [x] [Order worksheet](hardware/jlcpcb/README.md) maps both guides,
  KiCad file specifications and Standard PCBA limits to Revision C.
  See [the HOLD candidate](https://github.com/thomasdstewart/leo68k/tree/main/hardware/jlcpcb)
  for the two distinct BOMs, Gerbers, drills and slots, CPL, settings,
  exceptions, source identity and checksums. Reuse the tracked drawings.
- [x] [Hardware Actions](hardware/README.md#github-actions) refresh
  changed files from one export. Check repeat generation, hashes, stale
  sources, missing files and the Pages BOM. Review the first hosted run.
- [ ] Before release resolve the 886 current short silk text items, three pairs
  of opposing centres, 90 pickup offsets, U4 lands, 840 via risks,
  sourcing, panel and stack approvals. Inspect supplier CAM and confirm
  first-article inspection and testing under 14V. No upload or order.

**Prompt**

> Read README.md and PLAN.md. Follow “Completing a step” for 14O only.
> Read both JLCPCB guides linked in 14O. Turn their requirements into
> a checked order worksheet. Extend the existing exporter and workflow so
> a reviewer can get every required file directly from Git. Document which
> file goes in each upload field. Verify the layer stack, outline, drills,
> mask, paste, BOM codes, CPL units, origin, side and rotations. Run
> `make jlc-review check site` twice, compare hashes and test that stale
> or incomplete outputs fail verification. Leave inaccessible requirements
> open. Keep the package on hold and do not upload or order anything.

### 14P · Specify single-board power — design requirements complete

- [x] [Power and mechanical budget](docs/usb-power.md). Put the sink,
  protection and converters directly on one four-layer PCB. Preserve
  the 68030 bus, independent boot and separate J4 data port.
- [x] Replace the 80 W design and storage bank with a 60 W contract,
  a 5 V buck, a 3.3 V buck, early clock LDO and hardware reset gates.
  Drop the 100 ms hold-up assumption. Treat unplug as abrupt power loss.
  Unmeasured margins and fault behaviour remain open after 14T.

**Prompt**

> Read README.md, PLAN.md, docs/power.md and docs/usb-power.md. Follow
> “Completing a step” for 14P only. Replace the external supply requirement
> with a single motherboard. Calculate startup, loss and shutdown limits
> for both clocks. Identify reusable routing and record all assumptions.

### 14Q · Integrate supply and enlarge motherboard — schematic and initial placement complete

- [x] Generate the [Revision D design](docs/usb-power.md) from the
  routed C baseline. Add component-level power circuitry and place it on
  the enlarged PCB. Verified 18,601 inherited tracks and vias, ERC and parity.
- [x] Replace the 266 supply positions with 75. Check the inlet interlock,
  divider and ramp calculations, clock veto and I/O voltage window.
- [x] Spread the 75 positions across a 20 mm strip. Keep the four
  mounting centres 5 mm from each edge. Check the revised outline,
  connector access, supply pad spacing and inherited copper in KiCad.
- [x] Close the 192 initial opens in 14R. Carry qualification into 14S–U.
  Keep C frozen as a reference only.

**Prompt**

> Read README.md, PLAN.md and docs/usb-power.md. Follow “Completing
> a step” for 14Q only. Implement the single-board schematic, parts and
> layout extension. Check the netlist, fit and preserved copper against C.
> Record open connections and hold all manufacturing outputs.

### 14R · Route and inspect Revision D — complete offline, engineering hold

- [x] Add J9 transient protection and check its limits. Place the clock tap at its
  source. Check U301 paste apertures and both buck switching loops.
  Verify the longer protected 20 V feed past the clock section.
  Complete power and sense routing, ground and power
  planes, thermal vias, tap loading and return paths. Refill and require
  zero opens, parity errors and DRC errors. Check enclosure and access.
- [x] Recount C exceptions including 740 small texts, 848 via risks,
  80 pickup offsets, three close XY pairs and U4 courtyard/process limits.
  Inspect stencil, annular rings, polarity, keepouts and supplier rails.
- [x] Record the [routing review](docs/layout.md). The original 14R retained 18,601 C tracks
  and vias. After the interface and 14T reroutes there are zero opens
  and 840 via registration flags. Obtain approval for 90 origins, including 10 in the supply, before 14V.
- [x] Match the D power legends to the rest of the board. Both faces now
  have 886 short texts in total. Obtain print acceptance before 14V.
- [ ] Verify the revised AUX feed, clock branch and return gaps,
  clamp limits and thermal margins before 14V. Verify mechanical fit,
  stencil, polarity and process exceptions before 14V and on first articles.

**Prompt**

> Read README.md, PLAN.md, docs/usb-power.md and docs/fabrication.md.
> Follow “Completing a step” for 14R only. Route D, minimise logic rerouting,
> inspect each fabrication exception and record clean plots or blockers.

### 14S · Qualify Revision D sourcing — complete offline, purchasing hold

- [x] Refresh the [catalogue and sourcing review](docs/sourcing.md)
  for every position, including J9 and cable, D301–303, R317, sockets and
  local assembly. Reconcile 457 factory placements. Specify J10 and test
  the U300 readback checker with synthetic data.
- [ ] Before 14V verify derating, hot L1 and L300 limits, precision grades,
  and transients. Before 14V obtain package overlays, manual fit and supplier
  review for 22 preorder, nine consignment, 15 unselected and one
  restricted placement. Require U4 A3+ lot evidence. Approve every
  substitution individually before 14V. Record actual NVM image, cold
  readback and PD traces on the fixture before accepting any board.

- [x] Promote D to the main KiCad, Pages and HOLD workflow. Compare
  the routed power artwork with the board in the normal test suite.
  C remains in Git history. This does not close 14U or authorise an order.

**Prompt**

> Read README.md, PLAN.md and docs/qualification.md. Follow “Completing a
> step” for 14S only. Reconcile the D BOM and JLCPCB codes against dated
> availability and lot evidence. Report unknowns without ordering.

**D interface update before 14T.** [USB-C data](docs/management.md#usb-port-choice)
on J4, separate J9 PD, [revised mounting](docs/mechanical.md#corner-mounting)
and narrower outline supersede the C dimensions and connector in 14L–M.
Test both plug orientations and check the enclosure and assembly preview before 14V.

### 14T · Close electrical and timing margins — offline review complete, release blocked

- [x] Resolve the U303 to U2 drop above 20 mV in the
  [D distribution model](docs/power.md#routed-distribution).
  Require C305 to retain 15–26 µF for the 0.026 V/ms startup limit.
  The older 0.08 V/ms allocation no longer passes at 25 MHz.

- [x] Repeat the 14A, D and G engineering checks. Record [corner
  limits](docs/usb-power.md#voltage-limits) and enforce [three waits](docs/firmware.md#contention-sensitivity)
  in the linked-image and candidate checks.
- [x] Replace the inadequate falling trip and Q303 with
  [U307/308 and local storage](docs/usb-power.md#power-loss-isolation).
  Route and check all four independent reset inputs. Simulate loss of
  SUP_OK at 13 phases of reads and writes with and without ACK and no
  further CPU clock. Preserve JP2-only independent boot.
- [x] Calculate [selected regulator limits](docs/usb-power.md#converter-selection)
  including power save, the 3V3 ramp and isolation time, update the
  hot plane model at actual ground taps and define [cooling and inductor
  limits](docs/usb-power.md#energy-and-heat). Unselected parts can fail.
- [x] Sweep the [clock loads](docs/layout.md#clock-integrity) with the
  watchdog tap and compare damping values at all 16 inputs. The fitted
  model flags 0.810 ns skew, recrossings and 0.778 V undershoot.
  All 21 CLK.0 resistor trials fail edge time or single crossing.
- [ ] Before 14V verify the selected regulator and reference lots, actual
  capacitance, transient behaviour and ≤1 µs isolation. Resolve skew,
  recrossings and undershoot with supplier stack extraction and clock
  tree changes as needed. Neither 4.7 Ω nor 10 Ω alone passes.
  Qualify cooling, discharge, clamp and fault energy. Check cold PD,
  missing clock, back-feed, SD interruption, RP service under three
  waits and contention. Keep the [bench checks](docs/usb-power.md#bench-checks--open)
  open and 25 MHz on hold.

**Prompt**

> Read README.md, PLAN.md, docs/usb-power.md and docs/firmware.md.
> Follow “Completing a step” for 14T only. Recompute worst cases from D,
> fix failed margins, rerun tests and distinguish measurements from models.

### 14U · Verify the integrated candidate — offline checks complete, HOLD

- [x] Repeat offline 14F–O checks on D, close 14H, regenerate the design, PDFs,
  renders, BOM, CPL and fabrication files together. Repeat Step 19 on
  this revision. See the [run record and manifest](docs/verification.md).
- [ ] Keep the [order package](hardware/jlcpcb/README.md) on HOLD.
  Repeat the clean build after the monitor change. Before 14V qualify
  the 14T voltage and isolation limits, clock and
  return-path limits, real arbitration, CAM acceptance of U4 and 840 via
  locations, 886 short labels, 90 pickup offsets, 47 procurement exceptions,
  U300 readback, J4/J9 mating, standoffs and supplier placement preview.
  Rebuild after any change. No physical or supplier sign-off is recorded.

**Prompt**

> Read README.md, PLAN.md and docs/fabrication.md. Follow “Completing a
> step” for 14U only. Check the promoted Revision D project and its
> release pipeline. Rebuild from a clean checkout and check every generated file
> against the same revision. Keep a reproducible manifest.

### 14V · Review and freeze first-article files — open

- [ ] Close all pre-release blockers from 14A–U on the same candidate.
  Repeat 14F–G after the last design or manufacturing change. Reconcile
  the 14I findings, USB decisions, power evidence, mounting, legends, sourcing,
  supplier approvals and order worksheet. Carry first-article measurements
  into the next section.
- [ ] [Check 6](docs/fabrication.md#6--issue-a-new-reviewed-package).
  Agree panel rails, fiducials, stencil and inspection. Independently
  inspect copper, mask, paste, slots and drills. Reconcile both sides of
  the BOM and CPL with the approved sourcing and manual lists. Freeze a
  new revision, checksums and approval record. Only a separately reviewed
  Gerber/drill ZIP, BOM and CPL can go to the respective order fields.

**Prompt**

> Read README.md, PLAN.md and docs/fabrication.md. Follow “Completing a
> step” for 14V only. Rebuild the proposed first article from a clean
> checkout, run `make verify-candidate` and compare every tracked order
> file with 14O. Inspect the plots independently and check the placement
> preview against the approved BOM. Report each blocker and missing
> approval. Freeze only the reviewed revision when all release conditions
> are met. Preserve its files and checksums across subsequent CI runs.
> A freeze does not authorise an order.

## First article — open

No measurements exist. After release and assembly, follow the
[first-article procedure](docs/fabrication.md#bench-results--open).
Check fit and power first. Start at 16 MHz with JP2 fitted. Capture reset,
HALT, flash, refresh, RAM and LED1 before enabling I/O. Then check the
[new indicators and heartbeat](docs/board-review.md#verification),
service latency and SD boot. Qualify the upper clock separately after
the lower-speed checks pass. Record actual parts, probes, captures and
image hashes before any production decision.

## NetBSD and networking

**Steps 15–19 are complete offline.** The board remains on engineering
hold. Carry 14T electrical holds into verification and freeze. Use the leo68k memory map and devices. Keep source pins,
patches and cross-build scripts in `netbsd/`, and generated trees and
logs in `build/`. Save console logs and image hashes for each boot.
A reference-machine boot alone cannot verify this port.

### 15 · Start the NetBSD port

Work in order and update the [port record](docs/netbsd.md) at each step.

| Step | Work and completion check |
| --- | --- |
| 15A · Source and boot contract · complete | Pin and verify a clean NetBSD checkout. Compare virt68k and Atari 68030 startup with the monitor. Record the [emulator probe](docs/netbsd.md#emulator-probe) and the missing PMMU support for 15C. |
| 15B · Cross-build baseline · complete | [NetBSD 11.99.12 GENERIC](docs/netbsd.md#reference-build) built from the unmodified pin. The host checker and linked monitor reject its 00002000 load address. Reproduce with `make netbsd-reference`. |
| 15C · 68030 emulation · complete in simulation | [Linked supervisor tests](docs/netbsd.md#supervisor-emulation) pass for TC/SRP, code and data remapping, ATC flush, vector 2, A/B frames, saved status, restart and unsupported operations. See [model limits](docs/netbsd.md#model-limits). |
| 15D · Board and peripherals · complete in simulation | [Board tests](docs/netbsd.md#board-and-peripherals) pass for independent JP2 boot, cache clear, overlay, RAM and ROM, byte registers, timeout and level 2 autovector. The Step 14 payload boots from SD. A second payload exercises translated I/O with the Step 13 firmware. `make board-test` saves transcripts and hashes under `build/review/board/`. [Bench checks](docs/netbsd.md#bench-checks-open) remain open. |
| 15E · LEO68K kernel · complete through first message in simulation | [NetBSD 11.99.12](docs/netbsd.md#leo68k-kernel) boots via `load` and `go` with no FPU. The build and boot checks verify RX/RW segments, register handoff, zero fill, LWP0, supervisor tables and reserved RAM. The polled console prints once with translation off. `make netbsd-kernel` records hashes and logs in `build/netbsd/leo68k/`. [Bench checks](docs/netbsd.md#bench-checks-open) remain open. |
| 15F · MMU handoff · complete in simulation | [The same kernel](docs/netbsd.md#mmu-handoff) prints on both sides of the MMU switch, installs vectors, uses the cache-inhibited console and LWP0 stack, remaps code and data and logs two recovered faults. [UVM receives 7,867 pages](docs/netbsd.md#memory-budget) with both monitor regions protected. Cold boot, independent JP2 boot and missing-bridge tests pass. [Bench checks](docs/netbsd.md#bench-checks-open) remain open. |

### Steps 16–19

16. **Reach a shell · complete in simulation.** The [SHELL kernel](docs/netbsd.md#single-user-shell) continues through NetBSD `main()`, uses the shared m68k trap and user MMU paths, and runs a static single-user shell from a 3 MiB FFS RAM disk. The bridge provides IPL2 dispatch, a 100 Hz clock and console TTY. A cache-off loop provides early delays. `make netbsd-shell` checks the 32 MiB budget, monotonic sleep, fork/wait, software FPU and shell restart. `make netbsd-kernel` retains the separate 15F diagnostic. [Physical timing and boot checks](docs/netbsd.md#bench-checks-open) remain open. Calibrate delays, add RTC and entropy support and replace the unauthenticated diagnostic init before general use.

17. **Boot from SD · complete in simulation.** The [SDROOT kernel](docs/netbsd.md#persistent-sd-root) mounts an 8 MiB FFS root read-only at LBA 196608. `make netbsd-sd` remounts it for a write, syncs, returns to read-only, installs the kernel in the other slot and cold boots again to verify the file. The monitor still handles legacy images and an empty socket.

   - The [CDC 1 uploader](docs/management.md#firmware-and-ownership) requires an idle monitor grant. A mounted root locks out uploads and management reset. Publication follows a full readback and a separate commit. `make sd-test monitor-test` covers conflicts, interrupted writes, stale requests, damaged images and fallback.
   - Before release verify [SD protocol references](docs/firmware.md#sources-and-open-checks), physical timing, card durability and [power interruption recovery](docs/netbsd.md#bench-checks-open). Measure interrupt latency during polled writes. Provide filesystem repair and orderly shutdown before using persistent data of value.

18. **Connect the network · complete in simulation.** The [NETWORK kernel](docs/network.md) runs NetBSD `pppd` on a second TTY while the shell stays on the console. `make netbsd-network` tests a Linux userspace peer over a virtual USB serial link, then the ESP32-C3 gateway code and Espressif lwIP over a virtual UART. Both boots pass DNS and UDP retry. The gateway also passes address translation, outage and automatic reconnection checks.

   - `make esp32c3` cross-builds the Wi-Fi station and PPP server. Keep credentials outside Git. Verify the carrier, USB adapter, real Linux PPP, RF, power, service latency and sustained simultaneous traffic in the [open bench checks](docs/network.md#bench-checks-open). Resolve the diagnostic root limitations before general use.

19. **Verify the build · complete offline.** The [clean rebuild](docs/verification.md) records tool versions, intended parts, clock targets and image hashes. Repeated the independent 32 MiB diagnostic, NetBSD boots, SD update, PPP, timing and KiCad checks. The [14U repeat](docs/verification.md) covers the compact routed D board. Keep both packages on hold. Qualify the one-cycle service margin, power limits, vendor dependency check and path-dependent image hashes. Keep fitted parts, actual clock, measured timing and board boot open for the first article.
