# Fabrication review

**HOLD.** The four-layer board measures 204 × 155 mm.
See the [layout](layout.md) for copper and assembly risks
and [sourcing](sourcing.md) for the 462 factory placements and 52 exceptions.
Use [J9](usb-power.md) for power only after qualification. J1 and J10
remain bare. The [supply review](usb-power.md#voltage-limits) requires screened regulators, a verified reset path and thermal qualification.
The [14T nonlinear check](electrical-review.md) predicts extra clock
edges. The [clock trial](clock-trial.md) requires screened inputs and
is excluded from the order package. The [two-buffer tree](clock-pairs.md)
has a routed trial board. Keep it out of the order package pending I/O timing, current and signal integrity checks.
Resolve clock integrity before ordering even
at 16 MHz. Keep 25 MHz disabled.

Match the full board SHA-256 in
`HOLD.json` before comparing results. The checklist is for a **16 MHz first
article**. Keep the standard-logic northbridge and the independent CPU boot
path. Start with the [JLCPCB order worksheet](../hardware/jlcpcb/README.md)
for upload fields, supplier limits and open blockers. Keep
the [design BOM](../hardware/jlcpcb/design-bom.csv) separate from PCBA.

## Key findings

| Check | Evidence | Decision |
| --- | --- | --- |
| Generated sheets, netlist, board | KiCad 9 project ERC, DRC, connectivity and schematic parity pass. 564 schematic references including 98 probe pads, plus four mechanical holes. | Logical agreement only. Review manufacturer pin drawings independently. |
| JLCPCB process | Zero markers in the KiCad rule subset. Minimum track and clearance 0.10 mm. | Obtain approval for the 0.22 mm QFN lands, drill process and stackup. |
| Assembly | 2,923 vias, zero centres in SMD pads. See the [board figures](layout.md#key-findings). | Check partial overlaps, stencil and rotation with supplier. |
| Electrical | The 399-net baseline passes. Adding pad and coupling estimates flags seven nets and four 25 MHz cases. | Resolve clock crossings, loads and return gaps on the agreed stack. Apply the [prototype source limits](usb-power.md#prototype-input-envelope). |
| Sourcing | 435 SMT, 27 proposed factory through-hole, two local, two bare interfaces and 98 test pads. [52 placements need quotes or approval](sourcing.md#procurement). | No approved purchasing BOM. |
| Firmware and boot | ROM, monitor, RP firmware and 74-series simulations test separate layers. | NetBSD and PPP pass in simulation. Board boot and radio measurements remain open. |

## Reproduce the review

Use the [project toolchain](../hardware/README.md) including KiCad 9 with
its Python bindings, m68k and Arm cross tools and the pinned Pico SDK.
Install SciPy and Pillow for the same system Python as KiCad
(`python3-scipy` and `python3-pil` on Debian).

```sh
make verify-candidate
sha256sum --quiet -c build/verification/SHA256SUMS
```

The candidate check enforces the [AUX drop limit](power.md#routed-distribution). It runs `check`, `timing`, `bringup`, `pico-sdk`, `firmware`,
`jlc-review` and `site`, verifies the JLC review checksums, solves the
[DC model](power.md#dc-simulation) and writes
`build/verification/HOLD-evidence.zip`. Run from the repository root.
Keep this local archive with the corresponding Git revision. It contains
the PCB, executable images, monitor log, traces, margins, registration
exceptions and checksums. In `build/verification/`, compare the four lumped
branches without split damping in `clock.csv` with the fitted receiver
results in `receivers.csv`. See `clock-corners.csv` for resistance and
inductance limits and the summary for the watchdog pulse calculation.
`HOLD-summary.json` retains electrical warnings and the assumptions
for the selected converter example.
**A successful run does not authorise manufacture.**

`make jlc-review` regenerates the schematic and board **exports** after
checking their sources. Success means the review files were created.
There is no release target. Keep the archive local. After any failed run
discard earlier outputs and correct the failure before using them.
For a reproducible Git snapshot use `make order-snapshot` and check a
second independent export with `make order-check`. Both require clean
design inputs and full Git history. Use the same KiCad build for exact
hash comparisons. The larger local diagnostics archive contains timestamps.
The following files are in `build/jlcpcb/leo68k-HOLD-review.zip`.

| File | Intended use |
| --- | --- |
| review.html | Offline map of via centres and searchable sourcing table. Filter by net, reference, part number or supply status. Links open JLCPCB online. |
| HOLD.json, SHA256SUMS, fabrication.md | Board identity, counts, integrity and this assessment. Follow documentation links in the source checkout. |
| HOLD-Gerbers.zip | 11 Gerber X2 layers and two separate metric Excellon files at ZIP root. Inspect the PTH file including all eight J4/J9 G85 slots. Check four USB-C locators, three J2 locators and four M3 NPTH hits against the drawing. |
| HOLD-BOM.csv, HOLD-CPL.csv | Matching assembly designators. Top 276, bottom 186. Blank part codes are unresolved. Absolute mm, Y up, same origin as copper, positive CCW rotation. No supplier rotation offsets applied. |
| sourcing.csv, purchasing.csv, manual.csv, sockets.csv, footprints.csv | Per-board quantities, links, unmatched and short items, manual subset, separate socket requirements and 59 assignments. Keep the manual parts off the SMT line. |
| U1-spacer.svg, mechanical.md | Top-view spacer template, dimensional limits and open sample checks. |
| HOLD-quote.csv | Subset of purchasing.csv for sourcing and lot review. |
| build-list.csv, usb-power.md, sourcing.md | Equipment, USB-C supply and J10 fixture. Exclude from SMT placements. |
| power.md, power-budget.csv | Lot requirements, copper distribution and rail calculations. Indicators are in the fitted BOM. |
| management.md | JP3 reset, JP4 flash programming, recovery checks and SD upload. |
| qualification.md, component-limits.csv | Parts decisions and electrical screening calculations. |
| schematic.pdf, board.pdf, placement.pdf | Schematic, four copper layers and front/back assembly views. Back view mirrored for visual inspection only. |
| erc.rpt, drc.json, screen.json | Project checks and separate screening violations with coordinates. |
| pickups.csv | All assembly centres and angles checked against the PCB, with vectors to pad 1 or L1 pad 2. |
| origin-review.csv | Footprint bounds whose centres differ from the CPL origin by at least 0.05 mm along either axis. Check pickup centres against drawings. Bounds include graphics and may include card travel. Do not apply these as offsets. |
| vias.csv, via-in-pad.csv | All through vias and the subset centred in SMD pads. KiCad coordinates in mm, Y down. |
| test-points.csv | Test pad centres from the top left of each face as viewed. Flip left to right to read the back. |
| planes.csv, plane-spans.csv | [Adjacent pour totals and locations](layout.md#plane-coverage) for selected fast nets in KiCad page coordinates. |
| all-planes.csv, all-plane-spans.csv, transitions.csv | Whole-board [return review](layout.md#return-paths-across-the-board), signal via and bypass locations. |
| supply-paths.csv | [Plane width screen](power.md#plane-necks) from the feed banks to each supply and ground via. |
| via-paste.csv, via-mask.csv | Signed drill and land edge gaps on both faces and remaining clearance under the assumed registration errors. |
| loads.csv, routed-timing.csv, routed-margins.csv | Load screen per modelled net and timing results by frequency and corner. |

### Manufacturing calculations

Use the [JLCPCB PCB limits](https://jlcpcb.com/capabilities/pcb-capabilities)
for ordinary 1 oz multilayer routing. The minimum track and space are
0.09/0.09 mm. The local 3 mil BGA escape exception cannot cover this board.
The [board rules](layout.md#layers-and-placement) set a 0.10 mm floor with 0.12 mm
plane clearances. No via centres sit in SMD pads.

The separate KiCad run retains stricter project settings. It checks
0.09 mm solder mask opening clearance to neighbouring traces,
0.20 mm minimum hole clearance and 0.15 mm silk clearance. The project
rules also check 0.15 mm different-net SMD spacing and PTH hole to track
clearances of 0.28 mm externally and 0.30 mm internally. The via map
tests centres only. Check mask webs and use the separate edge report below.
The results do not cover every supplier rule.

### Via edges and paste

`make jlc-review` checks both paste layers against the 2,923 through
vias. For each axis-aligned rectangle, rounded rectangle or oval, measure
the shortest signed distance from the via centre to the nominal stencil
boundary. Subtract each via’s drill or land radius (0.075 and 0.150 mm on the smallest vias).
Include the separate U4 paste windows. The calculation assumes the
uncompensated KiCad apertures with zero paste margin.

The [JLCPCB capability table](https://jlcpcb.com/capabilities/pcb-capabilities)
lists ±0.075 mm hole position, +0.13/−0.08 mm through-hole diameter,
1:1 mask openings and a surcharge for 0.15 mm via drills. Confirm
via-specific limits separately. As a sensitivity check, apply 0.075 mm
radial displacement and 0.065 mm radius growth to every via. Assume
another 0.050 mm radial shift of each mask or stencil relative to copper.
Project each error toward the nearest edge. Mask and stencil are checked
independently. These are assumptions pending written process limits.

Subtract 0.190 mm from the nominal drill gap and 0.050 mm from the
nominal land gap. Include every aperture within 0.190 mm of a drill edge.
No nominal overlap was found. C104.1 on the back ends at Y 152.435 mm.
The VCC via at (111.5, 152.6) has 0.165 mm centre clearance.

| Layer pair | Front / back pairs | Unique vias | Drill reserve ≤0 | Land reserve ≤0 |
| --- | ---: | ---: | ---: | ---: |
| Paste | 383 / 460 | 824 | 843 | 396 |
| Mask | 391 / 469 | 840 | 860 | 410 |

The minimum drill and land gaps are 0.090 and 0.015 mm on both reports.
Worst reserves are **−0.100 and −0.035 mm**. The assumed position
error alone consumes the 0.075 mm annular ring. These sensitivities
do not establish supplier yield. Keep the two-sided tenting setting on
the engineering board. Require via-specific registration, finished holes,
annular rings, mask webs, compensated paste and via treatment in writing.
Move affected vias or obtain an approved fill and cap process if the holes
can open in the print area. Repeat the checks against vendor CAM.
Use the [first-article inspection](power.md#bench-checks--open) on both
faces, including every flagged site. Require no exposed hole in a paste
area, solder wicking, bridges or unapproved land exposure.

### Electrical calculations

- At 35 µm copper and 1.72 × 10⁻⁸ Ω m resistivity, a 0.10 mm trace
  has 4.91 mΩ/mm resistance. An illustrative 50 mm run at 0.5 A drops
  123 mV. Nominal 3.30 V has only 50 mV to the lower limit at R35.
  The 3V3 tracks total 62.23 mm across branches plus the pours and 49 vias.
  1V1 has 54.41 mm of track and six vias.
  These sums do not give point-to-point resistance. Check current sharing,
  hot copper, contacts and ground return under peak load. The [AUX feed](power.md#routed-distribution) meets the 20 mV allocation in the hot DC model.
- The R1/R2 candidates specify ±0.1% initial and ±25 ppm/°C. At 45°C
  from nominal, allow ±0.2125% before ageing. The [supervisor
  equations](local.md) give 4.8084 V falling minimum and 4.9848 V
  rising maximum instead of 4.8166 and 4.9763 V. Requalify or select
  tighter grades. Startup has only 15.2 mV to spare at 5.00 V in this example.
- For each modelled net subtract the original 4 pF or 5 pF allowance,
  then add 0.12 pF/mm of track and a provisional 0.30 pF per through via.
  [Geometry and assumptions](layout.md#trace-estimates) cover whole nets
  including branches. The 399 rows include boundary inputs and exclude
  internal RP logic. These are engineering budgets.

| Net | Track mm | Vias | Estimated pF | Budget pF |
| --- | ---: | ---: | ---: | ---: |
| CIIN# | 65.077 | 7 | 49.909 | 50 |
| D25 | 26.402 | 1 | 49.468 | 50 |
| IO_DONE | 134.683 | 11 | 49.462 | 50 |
| D24 | 26.144 | 1 | 49.437 | 50 |
| MA0 | 27.435 | 4 | 99.492 | 100 |
| Q0 | 76.024 | 0 | 49.123 | 50 |
| WE# | 37.441 | 0 | 131.493 | 132 |
| OPEN | 73.297 | 0 | 48.796 | 50 |
| S1 | 80.150 | 1 | 44.918 | 50 |

An extra 0.014 pF per via would consume the CIIN# allowance. Do not
attach a probe without including its capacitance. Extract pads, sockets,
vias, coupling and receiver paths. Check slew, ringing and setup/hold.

### Simulation and software review

- The baseline routed sweep in `sim/routed.py` passes six cases at each
  of 16 and 25 MHz. It supplies routed loads to the ACT model and adds
  flight time beyond the assumed slow wire delay. The fast paths retain
  their minimum-delay assumptions. Above 50 pF, CIIN# uses a 1.2 V band
  and 1/20 mA source/sink from [SN74F21](https://www.ti.com/lit/ds/symlink/sn74f21.pdf)
  p. 2. Q0, OPEN and IO_DONE use 4.45 V and 8 mA from the
  [AHCT273](https://www.ti.com/lit/ds/symlink/sn74ahct273.pdf) p. 4.
  This sensitivity approximation is ΔC × ΔV / I. It is inactive below
  the test load. Other outputs retain their device delays. This sweep
  cannot establish physical skew or timing closure.
- The [bus](bus.md), [DRAM](dram.md), [refresh](refresh.md) and
  [local control](local.md) models cover decode, lanes, sizing, arbitration,
  refresh, timeout and overlay. [Timing replay](timing.md) uses the
  original assumed loads. CIIN# setup margin is 23 ns at 16 MHz and
  only 0.5 ns at 25 MHz under those assumptions.
- The [ROM](rom.md) and [bring-up](bringup.md) exercise reset vectors,
  overlay removal, 32 MiB RAM and execution from DRAM with the RP held
  in reset. Preserve this test after every change to clock, reset or I/O.
- The [southbridge](southbridge.md) and [firmware](firmware.md) use
  separate PIO, host, linked instruction and service-path tests.
  The [linked model](firmware.md#linked-service-paths) gives 201 of
  280 cycles at 144 MHz. The full allocation leaves 1,342 ns and 82 ns
  ACK margin at 16 and 25 MHz. Three extra waits per memory instruction
  leave just one cycle. Bound actual arbitration
  latency and repeat on the assembled board.
- The [monitor](monitor.md) tests console, RAM loading and SD handoff.
  [NetBSD port](netbsd.md#persistent-sd-root) boots a shell from writable
  SD in simulation. [PPP](network.md) recovered from a simulated Wi-Fi
  outage. The [clean rebuild](verification.md) covers the
  routed board. Board boot, radio operation and card recovery under
  power loss still need measurements.

## Sourcing

[Socket requirements](../hardware/sockets.csv) are separate from the
plug-in components. [C72122](https://jlcpcb.com/partdetail/C72122) buys
the CONNFLY DS1009-32AT1WX-0A2 socket only. Its [Rev E drawing](../datasheets/connfly-ds1009.pdf)
specifies 0.85 ±0.05 mm holes. Confirm finished size after plating.
The SST39SF040-70-4C-PHE flash must be sourced and programmed separately.

Use the [purchasing review](sourcing.md#procurement) for exact
codes, dated quantities, loss allowance, approved packing and reasons for
each exception. U3 appears in both operations. Install the socket at
the factory and insert the programmed flash locally. Keep U4 on hold.

## Release checklist in dependency order

**All six checks remain open.** [Indicator loads](board-review.md#indicator-load-check)
and [monitor behaviour](monitor.md#simulation) are checked separately from
these supplier and hardware checks.

### 1 · Freeze parts and mechanical interfaces

The [mechanical record](mechanical.md) covers
the [59 assignments](../hardware/footprints.csv), socket drawings,
drill sizes, service access, height and harness requirements. Require
supplier resolution of the U1 contact depth discrepancy, evidence for the
matched MT16D832M-6 module, locator and plating tolerances, both USB-C connectors
and [sample checks](mechanical.md#bench-checks--open) before release.
Source CPU, memory and flash separately from the sockets.

### 2 · Qualify every electrical choice

[Parts qualification](qualification.md) records the clocks, silicon
acceptance, reset, networks, regulator parts and indicators.
[Sourcing](sourcing.md) has the exact quote lines. Apply the [acceptance limits](power.md#regulator-and-reset). Obtain lot evidence, consignment acceptance and carrier drawings.
Requalify any substitutions and complete the [open tests](qualification.md#bench-checks--open).

### 3 · Qualify footprints and power

[Board power](power.md) records the U187 stencil
comparison, C26 feedback and L1 cutout, USB clamps and supply budget. U4 uses the recommended 0.22 × 0.78 mm
lands below JLCPCB’s general 0.25 mm minimum pad dimension. Obtain
explicit fine-pitch acceptance, mask registration and paste approval.
Confirm J9 plug clearance, electrical limits, supply sequencing and
[bench checks](usb-power.md#bench-checks--open) before release.

### 4 · Qualify the routing

**Qualification open.** Use four layers
at 204 × 155 mm. The [plane review](layout.md#plane-coverage) locates the
remaining clock and data gaps. The [plot review](layout.md#plot-inspection)
covers both faces. Require JLCPCB to confirm the proposed 1.6 mm FR-4
[35 µm four-layer construction](layout.md#usb-pair), ENIG finish, dielectrics, mask,
impedance, drill and stencil options. Keep checks 1–3 open for drawings,
sample fit and lot data. Use continuous references, low-impedance supply pours and
short bypass loops. Resolve In2 return discontinuities. Apply production
rules including 0.10 mm ordinary pad-to-trace, 0.15 mm different-net
SMD spacing, 0.28 mm PTH-to-track, 0.30 mm inner hole clearance,
mask webs and drill tolerances. Confirm 0.30/0.15 mm vias and any
surcharge. Tenting alone cannot seal vias in paste areas.

### 5 · Close design verification

**Qualification open.** KiCad found
zero opens, parity errors or project rule violations. The extra process
screen was clear. All 399 estimates and 12 routed cases pass the
baseline. Run the [additional electrical screens](electrical-review.md#reproduce-the-review)
separately. They currently block freeze. Review the
672 individual margins in `routed-margins.csv`. The independent 68030
ROM, fault injections, refresh under stall and monitor handoff passed
in simulation. No RP response is needed for the independent boot.

**Signal sensitivity.** For each modelled net use the full routed tree
flight time τ and L = 50 Ω × τ with the estimated capacitance at the end.
Solve a unit step into this series RLC circuit at 25, 50 and 75 Ω source
resistance. `steps.csv` reports first 10–90% rise and overshoot. For
CLK.3 (220.93 ps, 44.971 pF) the rises are 1.73, 4.45 and 7.08 ns and
overshoot is 1.57%, 0% and 0%. The variation crosses the 4 ns clock
edge limit. A lumped model omits branching, distributed return paths,
coupling, clamps and driver nonlinearity. Obtain a coupled extraction
and actual driver models before accepting the edges. Review the
[signal gaps](layout.md#return-paths-across-the-board) and the
[AUX and VCC distribution](power.md#routed-distribution) together.

**Assembly review.** All 462 placements match PCB side, checked centre and angle. For the 27 through-hole parts transform pin 1 to pin-grid centre and independently average the actual pad positions.
In the Y-up CPL frame LED1–4 cathodes are 0.70 mm left of centre.
U4 at 180° has pin 1 at (+4.8965, −3.8) mm relative to its origin.
Review the carrier orientation and the 90 bounding-box offsets before
any supplier correction. `registration.csv` combines both surfaces
and both aperture types into 840 unique via locations with nonpositive
reserve under the assumed tolerances. No nominal overlap was found.

**Flash service.** Verify JP4 isolation, the load and timing at U182 and U3, and [external recovery](management.md#bench-checks-open) before approving writes.

**Remote reset.** Include the [JP3 and reset fault checks](management.md#bench-checks-open).
Review U4.39 escape, RP_READY and RP_RUN loading and the 3V3 neck.
Ship with the reset shunt removed. Keep U3 externally programmed.

**Before release**, require zero
opens, parity errors and production DRC violations, vendor DFM approval,
acceptable voltage drop and temperature, and positive worst-case margins
with extracted loads. Check 90 Ω differential USB geometry with the
stackup provider. Rework over-budget nets and verify both clock targets
separately. Check every BOM reference, CPL centre, bottom orientation,
pin 1 and LED cathode in a placement preview, especially J4/J5, U4,
U187 and X1. Verify printed legends, polarity, revision and fixture access.

### 6 · Issue a new reviewed package

The [order worksheet](../hardware/jlcpcb/README.md) describes the
tracked order files. Keep them on hold until this final review.
Use [Standard double-sided PCBA](https://jlcpcb.com/capabilities/pcb-assembly-capabilities).
Agree rails, fiducials, stencil windows and X-ray inspection of hidden
joints. If panelising, reconcile origins with both assembly files.
Inspect [Gerbers and drills](https://jlcpcb.com/help/article/how-to-generate-gerber-and-drill-files-in-kicad-9)
together in an independent viewer. Compare the [BOM and CPL](https://jlcpcb.com/help/article/advice-for-bom-and-cpl-files-preparation)
and [rotations](https://jlcpcb.com/help/article/pick-place-file-for-pcb-assembly)
with the approved catalogue. Resolve every empty code or explicitly
move it to manual assembly in both lists. Freeze a new revision and
checksums. Only the approved Gerber ZIP, BOM and CPL belong in the
respective order fields. Never upload this review archive.

## Bench results — open

No measurements exist. After delivery, follow the [bring-up order](../PLAN.md) from power through RP2354B to independent CPU boot. Complete the following first-article tests
before authorising a production run. Include the
[indicator and heartbeat checks](board-review.md#verification).
Record component lots, rail and clock extrema, temperature, probe loading,
captures and software hashes.

| Procedure and probes | Required result |
| --- | --- |
| Power off, gauge every socket and plug. Fit JP2, leave JP1, JP3 and JP4 open. Use a protected supply at J9 and monitor TP2–4, TP104, U4.61 and U187.6 through power cycles. | No forced fit or interference. [Rail sequence and limits](schematic.md#bench-checks--open), VCC 4.75–5.25 V, AUX 3.135–3.465 V, 3V3 3.25–3.465 V, AVREG 3.135–3.63 V and DVDD 1.05–1.16 V with no back-power. |
| Start at 16 MHz. Deskew active probes at TP21–24, U1.E1 and receiving logic. Capture TP10/11, TP30–35, TP92/93/95 and U3 at cold boot. | [Clock and reset limits](layout.md#bench-checks--open), ≤0.5 ns receiver skew, ≥520 valid reset clocks, [correct vectors and overlay release](bringup.md#bench-checks--open), two error-free RAM passes and steady success LED from DRAM with RP held. |
| Exercise both banks and alternating transfers. Capture U117/118, SIMM MA and WE#, U1.L1/G2/F1 and U124.2/.3. | [Timing limits](timing.md#bench-checks--open) including MA ≤25 ns, WE# ≤30 ns, CIIN# setup/hold ≥2/8 ns, DSACK skew ≤7 ns and no contention. |
| With power off remove JP2, program via J3, restart and stress USB, SD and IRQs. Capture GP25/26/28, TP99/100 and U144.17. Boot a known SD payload. | [Service checks](firmware.md#bench-checks--open) ≤280 clocks and ACK stable ≥5 ns before edge 61. [Monitor](monitor.md#bench-checks--open) loads the correct image and rejects corrupt media. |
