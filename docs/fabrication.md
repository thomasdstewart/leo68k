# Fabrication review

**HOLD both bare boards and assembly.** The four-layer trial layout connects
the schematic, but the copper geometry exceeds JLCPCB's published process
limits. U1, J2 and U3 still have trial hole patterns. A bare board could
be unusable even if a fabricator accepted the copper.

This review covers the board at `97c35b0`. Match the full board SHA-256 in
`HOLD.json` before comparing results. The checklist is for a **16 MHz first
article**. Keep the standard-logic northbridge and the independent CPU boot
path. The [LED proposal](board-review.md) is outside this revision.

## Key findings

| Check | Evidence | Decision |
| --- | --- | --- |
| Generated sheets, netlist, board | KiCad 9 project ERC, DRC, connectivity and schematic parity pass. 433 references, 98 probe pads. | Logical agreement only. Review manufacturer pin drawings independently. |
| JLCPCB process | All 31,393 routed segments are 0.075 mm wide. Separate DRC runs returned 494–495 markers. | Reroute. This applies even without assembly. |
| Assembly | 907 of 4,543 via centres intersect SMD pads, including 15 at U4. Of these 907, 880 reach component pads and 27 reach probe pads only. | Move vias or qualify filled and copper-capped processing. |
| Electrical | 13 routed nets exceed earlier model load limits. The rail drop, startup, return paths and USB impedance are unqualified. | Redesign power distribution and close timing on the new routes. |
| Sourcing | 307 SMT placements, 28 manual or socketed, 98 test pads. 20 SMT placements lack exact codes. | No approved purchasing BOM. |
| Firmware and boot | ROM, monitor, RP firmware and 74-series simulations test separate layers. | No measured board boot or NetBSD kernel yet. |

## Reproduce the review

Use the [project toolchain](../hardware/README.md) including KiCad 9 with
its Python bindings, m68k and Arm cross tools and the pinned Pico SDK.

```sh
make -k check timing bringup
make pico-sdk firmware
make jlc-review
make site
(cd build/jlcpcb && sha256sum -c SHA256SUMS)
```

`make jlc-review` regenerates the schematic and board **exports** after
checking their sources. Success means the review files were created.
There is no release target. Keep the archive local. After any failed run
discard earlier outputs and correct the failure before using them.
The following files are in `build/jlcpcb/leo68k-HOLD-review.zip`.

| File | Intended use |
| --- | --- |
| review.html | Offline map of via centres and searchable sourcing table. Filter by net, reference, part number or supply status. Links open JLCPCB online. |
| HOLD.json, SHA256SUMS, fabrication.md | Board identity, counts, integrity and this assessment. Follow documentation links in the source checkout. |
| HOLD-Gerbers.zip | 11 Gerber X2 layers and two separate metric Excellon files at ZIP root. Inspect the PTH file including the two J4 G85 slots. The NPTH file currently contains no hits. |
| HOLD-BOM.csv, HOLD-CPL.csv | Matching SMT designators only. Top 136, bottom 171. Blank part codes are unresolved. Absolute mm, Y up, same origin as copper, positive CCW rotation. No supplier rotation offsets applied. |
| sourcing.csv, manual.csv, provisional.csv | Per-board quantities, links, unmatched and short items, manual subset and 50 provisional references. Keep the manual parts off the SMT line. |
| schematic.pdf, board.pdf, placement.pdf | Schematic, four copper layers and front/back assembly views. Back view mirrored for visual inspection only. |
| erc.rpt, drc.json, screen.json | Project checks and separate screening violations with coordinates. |
| origin-review.csv | Footprint bounds whose centres differ from the CPL origin by at least 0.05 mm along either axis. Check pickup centres against drawings. Bounds include graphics and may include card travel. Do not apply these as offsets. |
| via-in-pad.csv, loads.csv | Via centres in PCB editor coordinates (Y down) and routed estimates for the nets in the timing load table. |

### Manufacturing calculations

Use the [JLCPCB PCB limits](https://jlcpcb.com/capabilities/pcb-capabilities)
for ordinary 1 oz multilayer routing. The minimum track and space are
0.09/0.09 mm. The local 3 mil BGA escape exception cannot cover this board.
The [trial rules](layout.md) permit 0.075 mm and the plane clearances are
0.08 mm. Widening in place could short neighbours.

The checker copies the project and runs KiCad with 0.09 mm minimum width,
clearance and mask-to-adjacent-copper clearance, 0.20 mm minimum hole
clearance and 0.15 mm silk clearance. Runs reported 199 width, 199–200 hole,
45 clearance and 51 mask markers. KiCad limits reports per category.
Counts vary at the reporting cap. Use the exact totals in `HOLD.json`
for each run. The width check alone applies to
31,393 segments. The pad test uses via centres and misses partial
overlaps. Neither screen covers all supplier rules.

### Electrical calculations

- At 35 µm copper and 1.72 × 10⁻⁸ Ω m resistivity, 0.075 mm trace
  resistance is 6.55 mΩ/mm. An illustrative 50 mm run at 0.5 A drops
  164 mV. Nominal 3.30 V has only 50 mV to the 3.25 V lower limit at
  R35. The 3V3 network totals 413.779 mm and 61 vias across branches.
  Determine actual paths, currents, hot copper, contacts and return loss.
- The R1/R2 candidates specify ±0.1% initial and ±25 ppm/°C. At 45°C
  from nominal, allow ±0.2125% before ageing. The [supervisor
  equations](local.md) give 4.8084 V falling minimum and 4.9848 V
  rising maximum instead of 4.8166 and 4.9763 V. Requalify or select
  tighter grades. Startup has only 15.2 mV to spare at 5.00 V in this example.
- Replace the early 4 pF (D24–25) or 5 pF wiring allocation in
  `sim/parts.py` with total track mm × 0.12 pF/mm from [layout](layout.md).
  The estimates below exclude via, socket, pad and probe additions.
  The model counts selected receivers, including boundary inputs at
  the I/O interface. It does not extract all board parasitics.

| Nets | Estimated pF | Model limit pF |
| --- | ---: | ---: |
| CIIN# | 55.54 | 50 |
| IO_DONE | 51.60 | 50 |
| OPEN | 57.06 | 50 |
| Q0 | 55.04 | 50 |
| S1 | 57.43 | 50 |
| MA0–6, MA10 | 100.34–102.64 | 100 |

CIIN# has 129.48 mm of track and 18 vias. D25 has just 0.39 pF left for
three vias and everything else. The model limits are engineering budgets.
Exceeding them invalidates relying on those assumptions for release.
Check driver-specific limits, topology, crosstalk and reflection at each
receiver before claiming a timing failure or pass.

### Simulation and software review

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
  The linked model gives 279 of 280 cycles at 144 MHz, with allocated
  ACK margins of 1,342 ns and 82 ns at 16 and 25 MHz. One spare cycle
  warrants stress testing under contention. The estimate depends on
  instruction, SRAM, arbitration and peripheral latency assumptions.
- The [monitor](monitor.md) tests console, RAM loading and SD handoff.
  [Steps 15–19](../PLAN.md#netbsd-and-networking) still include the kernel
  port, MMU transition, interrupts, writable storage, networking and a
  reproducible full boot. Those are implementation work. No simulation
  here demonstrates an entire physical machine running NetBSD.

## Sourcing

The [candidate catalogue](../hardware/jlcpcb.csv) maps schematic value
and KiCad package to a manufacturer number and JLCPCB link. An unmatched
link opens a search. Quantities use a [jlcparts inventory
snapshot](https://github.com/yaqwsx/jlcparts/tree/a30018252d72cdd8e33b2b709a558c46e0e8bc9f)
for screening. Part-detail pages were checked against the proposed numbers.
Stock, price, order multiples, presale and lead time require a fresh quote.
For example [C7625](https://jlcpcb.com/partdetail/C7625) had one in the
snapshot against ten SN74AHCT273PWR per board. Allow for attrition and
order quantity even where the snapshot covers one board.

| Exact logic number still needed | Designators |
| --- | --- |
| SN74AHCT02PWR | U107 |
| SN74AHCT164PWR | U131–133 |
| SN74AHCT32PWR | U108, U126, U142, U167, U198 |
| SN74AS02DR | U169 |
| SN74AS10DR | U148, U195 |
| SN74AS27D | U147, U181, U183 |
| SN74F08DR | U109 |
| SN74F260DR | U146, U160, U161, U168 |

## Release checklist in dependency order

1. **Freeze parts and mechanical interfaces.** Obtain part numbers and
   drawings for the U1 RC128 socket, J2 vertical 72-contact SIMM socket
   and U3 removable WH TSOP32 1:1 carrier. Source the actual MC68030RC25,
   MT16D832G-6 and SST39SF040-70-4C-WHE separately. Check top vs solder
   view, all contacts, pin 1, locators, finished holes, retention, height,
   insertion travel, programming access and module clearance. Replace
   Trial footprints. Verify J1 current rating, keying and mating harness,
   J4/J5 edge and shell positions, SD detect polarity, J6 antenna clearance,
   panel access, supports and enclosure. Close every provisional reference.
2. **Qualify every electrical choice.** Arrange exact procurement or
   consignment for missing logic. Any substitution requires pin, logic
   level, fanout, drive, delay and package rechecks. Validate X1 startup,
   duty, jitter and enable, Y1 load, R1/R2 drift, effective capacitor values
   under DC bias, ESR, L1 saturation and polarity markings. Confirm bussed
   SIP networks with common pin 1. J6–8 codes buy headers only. Add the
   ESP32-C3 assembly, RTC and backup supply, panel, shunts, cables, flash
   programmer adapter and external supply to the separate build list.
3. **Correct footprints and power.** Resolve U4's 0.20 × 0.80 mm lands
   against recommended 0.22 × 0.78 mm and JLCPCB's general 0.25 mm minimum
   pad dimension. Obtain explicit fine-pitch acceptance. Implement the L1
   keepout, regulator return and sense layout per [RP2350 release 9](../datasheets/rp2350-release-9.pdf)
   pp. 410–413, Figs. 25–28 and p. 1327 Fig. 150. Check U187 against
   [TPS3890](https://www.ti.com/lit/ds/symlink/tps3890.pdf) DSE drawing
   p. 25. Add USB ESD protection and review hot-plug paths. Specify the
   [external sequencer](schematic.md#power-and-clock), current limiting,
   inrush and thermal budget including all logic, modules and cables.
4. **Reroute with the chosen stackup.** Agree 160 × 100 mm, FR-4, four
   layers, proposed 1.6 mm thickness and 1 oz outer copper. Confirm inner
   copper, dielectrics, finish, mask, impedance and drill options with
   JLCPCB. Use continuous references, low-impedance supply pours and
   short bypass loops. Resolve In2 return discontinuities. Apply production
   rules including 0.10 mm ordinary pad-to-trace, 0.15 mm different-net
   SMD spacing, 0.28 mm PTH-to-track, 0.30 mm inner hole clearance,
   mask webs and drill tolerances. Confirm 0.30/0.15 mm vias and any
   surcharge. Tenting alone cannot seal vias in paste areas.
5. **Close design verification.** Rerun all checks above, require zero
   opens, parity errors and production DRC violations, vendor DFM approval,
   acceptable voltage drop and temperature, and positive worst-case margins
   with extracted loads. Check 90 Ω differential USB geometry with the
   stackup provider. Rework over-budget nets and verify both clock targets
   separately. Check every BOM reference, CPL centre, bottom orientation,
   pin 1 and LED cathode in a placement preview, especially J4/J5, U4,
   U187 and X1. Add readable legends, polarity, revision and fixture access.
6. **Issue a new reviewed package.** Use [Standard double-sided PCBA](https://jlcpcb.com/capabilities/pcb-assembly-capabilities).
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

No measurements exist. Commission the following first-article tests
before authorising a production run. Record component lots, rail and
clock extrema, temperature, probe loading, captures and software hashes.

| Procedure and probes | Required result |
| --- | --- |
| Power off, gauge every trial replacement and plug. Fit JP2, leave JP1 open. Use a protected sequenced supply and monitor TP2–4, TP104, U4.61 and U187.6 through power cycles. | No forced fit or interference. [Rail sequence and limits](schematic.md#bench-checks--open), VCC 4.75–5.25 V, AUX 3.135–3.465 V, 3V3 3.25–3.465 V, AVREG 3.135–3.63 V and DVDD 1.05–1.16 V with no back-power. |
| Start at 16 MHz. Deskew active probes at TP21–24, U1.E1 and receiving logic. Capture TP10/11, TP30–35, TP92/93/95 and U3 at cold boot. | [Clock and reset limits](layout.md#bench-checks--open), ≤0.5 ns receiver skew, ≥520 valid reset clocks, [correct vectors and overlay release](bringup.md#bench-checks--open), two error-free RAM passes and steady success LED from DRAM with RP held. |
| Exercise both banks and alternating transfers. Capture U117/118, SIMM MA and WE#, U1.L1/G2/F1 and U124.2/.3. | [Timing limits](timing.md#bench-checks--open) including MA ≤25 ns, WE# ≤30 ns, CIIN# setup/hold ≥2/8 ns, DSACK skew ≤7 ns and no contention. |
| With power off remove JP2, program via J3, restart and stress USB, SD and IRQs. Capture GP25/26/28, TP99/100 and U144.17. Boot a known SD payload. | [Service checks](firmware.md#bench-checks--open) ≤280 clocks and ACK stable ≥5 ns before edge 61. [Monitor](monitor.md#bench-checks--open) loads the correct image and rejects corrupt media. |
