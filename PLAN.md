# Build plan

## Project summary

**Revision E is approved for engineering review. Fabrication remains on hold.**
The [motherboard](hardware/README.md) now carries the approved
[two-buffer clock tree](docs/clock-pairs.md). The KiCad sources,
drawings, renders and JLCPCB review files describe the same four-layer
board. The 68030 can still start independently at 16 MHz with only JP2 fitted.

Both routed waveform sweeps and all 15 short paths pass in simulation.
The stricter digital test fails six of 48 cases at U144. The load screen
flags six non-clock nets. Resolve these, clock and power margins, mechanical
clearance and [supplier exceptions](docs/sourcing.md#procurement) before
the 14V freeze. Keep 25 MHz disabled. No hardware measurements exist.

- [ ] **Before ordering** — finish the electrical design, supplier review
  and 14V freeze using drawings, calculations, simulation and build checks.
- [ ] **After delivery** — inspect the assembly, then bring up power, the
  RP2354B, the independent 68030 and the complete system in that order.
- [ ] **Before wider use** — qualify faults, endurance, cooling and software
  recovery on the first article. Decide separately on 25 MHz and production.

## Completing a step

Work one step at a time from [README.md](README.md) and the linked
[design record](docs/design-record.md). Keep the northbridge in standard 74-series
logic and preserve independent 16 MHz boot with only JP2 fitted.
Record assumptions, data sheet pages, files, commands, tests and results.
Check off only demonstrated work. Keep calculations, simulations and
measurements separate. Use the [bench index](docs/design-record.md#design-progress)
for probes, procedures and limits. All physical checks start after delivery.

## Completed design work

### Core and interfaces

- [x] **1** — Select the [CPU, SIMM, flash and clock](docs/parts.md) and check pin assignments and loads.
- [x] **2** — Define the [bus map](docs/bus.md), alias, cache policy, IACK and timeout.
- [x] **3** — Model [both SIMM banks](docs/simm.md), byte masks, split and unaligned accesses.
- [x] **4** — Simulate [DRAM strobes and buffered writes](docs/dram.md) at the pins.
- [x] **5** — Check [refresh](docs/refresh.md) startup, arbitration and rolling deadlines under stalls and HALT.
- [x] **6** — Implement [reset, flash waits, overlay and LED1](docs/local.md).
- [x] **7** — Run [gate timing](docs/timing.md) at six corners per clock.
- [x] **8** — Define the [southbridge](docs/southbridge.md) registers, PIO, interrupts and stale-reply protection.
- [x] **9** — Generate the [schematic](docs/schematic.md) and check ERC and netlist parity.
- [x] **10** — Build the [512 KiB diagnostic ROM](docs/rom.md) and simulate the 14 fault codes.
- [x] **11** — Route the [board](docs/layout.md) and generate copper and assembly drawings.
- [x] **12** — Simulate [independent boot](docs/bringup.md), two 32 MiB sweeps and ten injected faults.
- [x] **13** — Cross-build the [RP2354B firmware](docs/firmware.md) and model device service.
- [x] **14** — Exercise the [monitor](docs/monitor.md), protected memory, ELF checks and handoff.

### Board review and revisions

- [x] **14A** — Review [logic placement and indicator loads](docs/board-review.md). Retain the functional groups and add power, reset and halt beside STATUS.
- [x] **14B** — Check [footprints, sockets and mechanical interfaces](docs/mechanical.md) against drawings.
- [x] **14C** — Review [electrical parts and package options](docs/qualification.md).
- [x] **14D** — Calculate [rail demand, inrush, distribution and clock limits](docs/power.md).
- [x] **14E** — Simulate the [online heartbeat](docs/monitor.md#status-heartbeat) and handoff.
- [x] **14F** — Route four layers, label parts and probes and inspect both faces.
- [x] **14G** — Run the [routing, load and timing review](docs/fabrication.md) and identify release risks.
- [x] **Management** — Implement [GPIO31 reset through JP3 and protected ROM programming through JP4](docs/management.md). Retain the socket and external programmer.
- [x] **14H** — Archive the [Revision C baseline](https://github.com/thomasdstewart/leo68k/tree/56a1eb4/hardware/jlcpcb) for comparison.
- [x] **14I** — Review all [17 finding IDs](https://github.com/thomasdstewart/leo68k/blob/a6ab2b55e610369178c5ab7f24a6e718c6c94a6e/docs/review-findings.md) and carry open checks forward.
- [x] **14J** — Check [header, switch and jumper legends](docs/layout.md#external-controls-and-pin-legends) against the netlist.
- [x] **14K** — Select fixed 20 V at 3 A over USB-C PD. The original external supply proposal was superseded by 14P.
- [x] **14L** — Keep [one dual-CDC USB-C data port](docs/management.md#usb-port-choice) on J4 and power on J9.
- [x] **14M** — Add [four M3 mounting holes](docs/mechanical.md#corner-mounting).
- [x] **14N** — Map the [parts table](README.md#parts) and factory placements to the [sourcing register](docs/sourcing.md).
- [x] **14O** — Version the [JLCPCB HOLD package](hardware/jlcpcb/README.md) and automate snapshot comparisons.
- [x] **14P** — Specify [onboard power](docs/usb-power.md) with no daughterboard.
- [x] **14Q** — Integrate the sink, protection and converters into the motherboard schematic and placement.
- [x] **14R** — Route and inspect the 204 × 155 mm board, including protection, switch loops, legends and USB-C data.
- [x] **14S** — Reconcile the proposed factory placements and test the [J10 readback checker](docs/sourcing.md#j10-fixture-and-acceptance) with synthetic data.
- [x] **14T** — Revise the [reset monitor](docs/usb-power.md#power-loss-isolation), simulate 52 bus interruptions and check regulator, isolation, AUX and thermal budgets.
- [x] **14T** — Identify [clock skew and ringing](docs/layout.md#clock-integrity) on the original four-output routes. None of 21 CPU damping trials passed both edge tests.
- [x] **14T** — Split and damp the earlier four-output tree. Check all 16 receivers, repeat timing and [watchdog calculations](docs/layout.md#clock-tap) at 16 MHz. The linear model gives one crossing, ≤0.475 ns skew, ≤3.695 ns edges and <0.365 V excursion.
- [x] **14U** — Record the [clean baseline](docs/verification.md) and refresh drawings, renders and order files after the monitor change.

### NetBSD and networking

- [x] **15A** — Pin NetBSD sources and compare [boot contracts](docs/netbsd.md#emulator-probe).
- [x] **15B** — Cross-build the [reference kernel](docs/netbsd.md#reference-build) and reject its incompatible load address.
- [x] **15C** — Exercise [68030 supervisor emulation](docs/netbsd.md#supervisor-emulation), MMU translation and fault restart.
- [x] **15D** — Test [board and peripheral models](docs/netbsd.md#board-and-peripherals), independent boot and translated I/O.
- [x] **15E** — Boot the [LEO68K kernel](docs/netbsd.md#leo68k-kernel) to its first message.
- [x] **15F** — Simulate the [MMU transition](docs/netbsd.md#mmu-handoff), memory handoff and two recovered faults.
- [x] **16** — Boot a [single-user shell](docs/netbsd.md#single-user-shell) with a RAM disk, timer, TTY and software FPU in simulation.
- [x] **17** — Simulate [persistent SD root](docs/netbsd.md#persistent-sd-root), slot recovery and [upload ownership and readback](docs/management.md#firmware-and-ownership).
- [x] **18** — Test [PPP](docs/network.md) with virtual Linux and ESP32-C3 peers, DNS, UDP retry and reconnection.
- [x] **19** — Reproduce the [build and boot checks](docs/verification.md) and record tools, image hashes and model limits.

## Before fabrication

### 14T · Electrical design

The first studies below are historical controls. The approved population
is U2 and U6, C70 as a bypass and R70–85 as individual series resistors.
Exclude the experimental clock shunts and shared spine.

- [x] Compare the [supplier stack, USB geometry and returns](docs/electrical-review.md#calculations). Review DS# turnaround, FD loads, U3 timing and reset inhibition, including both active write cycles.
- [x] Run the [nonlinear clock sweep](docs/electrical-review.md#clock-receivers) with packages, lands, coupling and lighter receivers. Repeat gate timing at 1 ns skew. Six 16 MHz cases pass with clean edges. Four 25 MHz cases fail.
- [x] Specify a [protected prototype supply](docs/usb-power.md#prototype-input-envelope), breaker and transient limits, selected rails, ramp, effective capacitance, isolation, reverse feed and cooling stops. Keep unrestricted supplies excluded.
- [x] Bound [RP arbitration](docs/firmware.md#contention-sensitivity) under exclusive priority, check it before READY and count waits per transfer. Cross-check the [SD protocol](docs/firmware.md#sd-protocol-cross-check) and require CRC, compatible OCR and valid addresses.
- [x] Route and check a [damped alternative](docs/clock-trial.md). Add R75 before the CLK.3 fork, tune R70–74 and balance CLK.1/2 with C70/71. All 54 selected-load cases pass at both time steps. KiCad reports no violations.
- [x] Calculate [incoming capacitance limits](docs/clock-trial.md#proposed-component-limits) and repeat the 32-net screen and timing. All 32 fit conditionally. The light and 10 pF controls fail.
- [x] Design a [16 MHz clock spine](docs/clock-mesh.md) with U6, twelve isolated 27 Ω feeds and sixteen damped branches. Check the separate schematic, 5,238 cases at two resolutions, 65,536 endpoint masks at one corner and 792 output timing variations.
- [x] Compare [independent outputs and path-specific skew](docs/clock-pairs.md). Generate a separate schematic and run two 14,904-case waveform sweeps. The direct paths have positive modeled margins. Retire the shared spine from the preferred design.
- [x] Check [placement](docs/clock-pairs.md#placement) of U6, C70 and all sixteen dampers in a separate KiCad project. Revise target lengths and repeat the two waveform sweeps.
- [x] Model [OFFER withdrawal and retry](docs/clock-pairs.md#acknowledgement-and-retry) through U196, ACK1 and ACK2. All 1,484 runs pass assuming 50 ns resolution plus wiring. Retain the six strict control failures.
- [x] Compare [simulated pin currents](docs/clock-pairs.md#output-current) against the TI Figure 4 fixture. The tree has a lower maximum peak but longer pulses.
- [x] Sweep [rearm at OPEN](docs/clock-pairs.md#rearm-at-open). All 576 cases pass with the same settling assumption at U193.
- [x] **Approve and integrate Revision E.** Adopt the [independent tree](docs/clock-pairs.md#routed-trial) on the main schematic and board. Preserve the standard-logic northbridge, JP2 boot and detector tap. Check all 24 output and receiver sections, XO and CLK_TAP. KiCad reports zero ERC, DRC, opens and parity errors.
- [x] **Repeat the routed simulations.** Both 14,904-case waveform sweeps pass. The 15 signed short paths remain positive. The smallest margin is 60.7 ps on RESET# from U135 to U102. CPU_OK has about 76 ps. The largest modelled arrival difference is 1.833 ns. Retain the earlier 0.5 ns screen for comparison.
- [x] **Repeat the [36-net load screen](docs/clock-pairs.md#rebuild-the-routed-trial).** The eight outputs span 13.43–26.29 pF against 45 pF. This closes the earlier aggregate clock load exception in this model. All six 16 MHz cases pass with 1 ns skew and clean edges.
- [ ] **Resolve [ACK timing](docs/clock-pairs.md#digital-timing-and-open-io-failure).** The routed 16 MHz profiles pass 42/48. Six miss U144.17 IO_ACK setup by up to 4.45 ns. One passing case has only 7 ps hold margin. Even the aligned control misses setup by 1.85 ns. Qualify or redesign the 50 ns settling assumptions at U144 and U193. Repeat OFFER withdrawal, cancellation, retry and rearm around OPEN including reset and supply loss. Prove ACK2 setup, no stale replies and no lost or duplicate beats.
- [ ] **Verify clock margins.** Confirm ABT and F-series input ranges, U188 low-level margin (82 mV before offsets), U135 to U144 clear removal, jitter and inter-buffer skew. Check the 75.46 mA peak lead current, simultaneous switching, pulse ratings and damping tolerances. Bound XO with both inputs, lands and TP20 below 15 pF. Verify R317, detector and JP2-only startup.
- [ ] **Check [return paths](docs/layout.md#return-paths-across-the-board).** Extract forks, sockets, pad and probe effects and coupled lines on the agreed stack. CLK.2–7 exceed the old 5 pF wiring allowance. Review the 64 additional vias, CK04 ground distance (3.202 mm), CLK.0 bypass radius (5.595 mm) and CLK.3 back-layer gaps (13.72 mm total). Repeat waveforms, signed setup, hold and recovery with power transitions.
- [ ] **Resolve six remaining loads** using supported component limits or routing changes. CIIN#, D24, D25 and D26 exceed 50 pF, MA0 exceeds 100 pF and WE# exceeds 132 pF. Check HALT# with two extra vias and only 1.652 pF reserved margin. Rerun both load and timing screens without selected clock parts.
- [ ] **Recheck [power distribution](docs/power.md#routed-distribution).** Model the copper links joining four VCC outlines and restore the multi-resolution DC check before candidate verification. Check AUX bypass loops, 12.4 µF installed capacitance and 118.6 mA startup assumption. The conservative drops to U2 and U6 are about 26 and 24 mV against 20 mV. Verify branch currents or reroute. Revisit inrush, regulator tolerances, isolation and thermal limits under simultaneous load.
- [ ] **Keep 25 MHz disabled.** Four stress cases miss CIIN# setup by 1.704 ns, the detector has no guaranteed low time at a 19 ns phase, and VCC reserve is 75.279 mA against 80 mA. Require a separate qualification before raising the clock.

### 14U · Supplier and candidate review

- [ ] Obtain the custom stack drawing and J4 impedance solution. Confirm screened power grades, R312 trip, source transient envelope, off-state leakage and cooling evidence or revise the design. Check SD v9.10 page references against an authorised copy.
- [x] Include both CDCV304s, C70 and R70–85 in the catalogue and regenerate the schematic, copper, assembly, both renders and the revision-bound HOLD order package.
- [ ] Resolve [55 purchasing exceptions](docs/sourcing.md#procurement) across 475 factory placements. Confirm both buffers, C70 and 0201 parts. The 62, 68 and 75 Ω listings showed zero stock. Obtain A3+ U4 evidence, regulator grades, C26/C27, divider and hot L1/L300 specifications. Recheck minimum buys, consignment and unverified codes.
- [ ] **Resolve [U1 access](docs/mechanical.md#u1-processor).** X1, C8, R70, R77 and R78 enter the reserved insertion envelope by up to 1.275 mm. Check package, tool and spacer drawings and tolerances. Relocate if necessary and repeat clock checks.
- [ ] Check drawings for U1 contacts, J2 plating, socket tolerances, standoffs, harnesses, panel window, carrier, J4/J9 and test access. Agree manual work and the U300 programming method.
- [ ] Obtain JLCPCB DFM review for stack, copper, drills, mask, U4 lands, stencil, 823 via sites, 891 short labels, 0.76 mm closest same-face centres, 90 pickup offsets and three opposed pairs. Review polarity and both placement previews.
- [ ] Repeat 14F–G and Step 19 from a clean checkout on the final design. Run `make verify-candidate`, compare the tracked order files and review dependencies and path-dependent hashes.

### 14V · Freeze and order one first article

- [ ] Reconcile the [release checklist](docs/fabrication.md#release-checklist-in-dependency-order), supplier approvals and open risks. Agree panel rails, fiducials, inspection and X-ray. Independently inspect copper, mask, paste, slots and drills.
- [ ] Freeze the approved prototype revision, Gerber/drill ZIP, BOM, CPL, manual list and checksums. Keep unapproved review archives on HOLD. Preserve the frozen files across later CI runs.
- [ ] After explicit order approval, submit the approved board and placement files, arrange local parts and wait for delivery. A freeze alone does not authorise purchase.

## First article — after delivery

No measurements exist. Follow the linked procedures and stop at the first failed
limit. Record the board revision, fitted lots, temperature, probe loading,
captures, firmware and image hashes. Power down, disconnect J4 and J9 and
confirm discharge before changing jumpers or removable parts.

- [ ] **1 · Inspect unpowered.** Compare the assembly with the BOM and [drawings](docs/mechanical.md#bench-checks--open). Inspect shorts, orientation, joints, legends, socket fit, mounts, cable travel and rail resistance. Complete local work. Leave the CPU, SIMM, ROM, card and radio out initially. Fit only JP2.
- [ ] **2 · Configure power.** Follow the [J10 procedure](docs/sourcing.md#j10-fixture-and-acceptance) with current-limited 5 V at J9. Require IN20 below 0.2 V. Program U300 and verify cold readback before trying a 20 V contract. Never power via J1, J3 or J4.
- [ ] **3 · Check rails and reset.** Use protected J9 power, cooling and current limits. Follow the [supply tests](docs/usb-power.md#bench-checks--open) at TP2–4, U4.61, TP104 and TP7–11. Check startup, PD negotiation, clock presence, rail windows, no back-feed and no overheating before proceeding. Repeat under load later. With deskewed probes check TP4 against X1.4 and both buffers at pins 2 and 6, including local ground. Require AUX 3.135–3.465 V and ≤20 mV loop drop. Verify U304.2 high and low ≥3 ns and loss timeout 1–5 µs.
- [ ] **4 · Prove the RP2354B alone.** Leave U1 out, open JP2 and use [J3 SWD and J4 USB](docs/schematic.md#bench-checks--open). Verify the ID twice, flash and verify firmware, check BOOTSEL recovery, dual CDC enumeration, DTR, management and idle bus isolation. Keep JP3/4 open.
- [ ] **5 · Prove the independent 68030.** Install U1, the SIMM and externally verified diagnostic ROM. Fit JP2 only and leave J4 disconnected. At 16 MHz check [loaded clock and reset](docs/layout.md#bench-checks--open), ≥520 valid reset clocks, HALT, vectors, overlay, LED1 and [two error-free 32 MiB RAM passes](docs/bringup.md#bench-checks--open). Follow the [loaded receiver checks](docs/clock-pairs.md#measurements-open) at TP20–24 and all sixteen loads. Require one crossing per edge, ≤4 ns edges, 19–61 ns phases and positive signed margins. Check both banks, refresh, retention, fault codes and timeout at clocks 63/64.
- [ ] **6 · Connect both processors.** Install the monitor ROM and open JP2. Verify [service latency](docs/firmware.md#bench-checks--open) ≤280 RP clocks, ACK setup ≥5 ns before edge 61, rearm, IRQs, stale replies and no contention. Check heartbeat, fault dispatch, reset recovery, panel and RTC.
- [ ] **7 · Test recovery on disposable media.** Check [SD upload and management interlocks](docs/management.md#bench-checks-open), exclusive ownership, readback, interrupted writes and fallback. Test JP3 reset and JP4 flashing separately with a sacrificial ROM and external recovery available. Restore both open.
- [ ] **8 · Boot NetBSD.** Verify [MMU faults, shell and SD root](docs/netbsd.md#bench-checks-open), cold restart, persistence, interrupt latency and orderly shutdown. Test [real PPP and Wi-Fi](docs/network.md#bench-checks-open), RF, USB and simultaneous traffic.
- [ ] **9 · Qualify the assembled system.** Repeat [power and thermal checks](docs/usb-power.md#bench-checks--open) at load and temperature corners. Measure ≤1 µs to bus isolation, clock loss, discharge, protection and recovery with approved fixtures. Check [memory timing and ringing](docs/fabrication.md#bench-results--open) and long-run stability.

## Beyond the first article

- [ ] Keep 25 MHz on hold. Resolve the watchdog low pulse at the 19 ns phase limit. Recheck jitter, duty, CIIN#, hold and arbitration separately. No cycle may be shorter than 40 ns including tolerance.
- [ ] Allocate production USB identifiers, calibrate delays, add RTC and entropy support, replace diagnostic init and provide filesystem repair and safe shutdown before general use.
- [ ] Review all measured failures, substitutions and remaining risks before any production decision.
