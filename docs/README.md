# Design record

**Do not order this board.** See the [fabrication review](fabrication.md) for the JLCPCB checks, sourcing list and release blockers.

See [USB management and recovery](management.md) for JP3, the reset command, Step 17 SD upload and protected ROM programming via JP4.

The [build plan](../PLAN.md#completed-design-work-and-outstanding-actions)
tracks what each step delivered and what remains. Steps 1–14 have design
or simulation evidence. All physical checks below remain open. The
[four-layer Revision D layout](rev-d-routing.md) passes project DRC and parity.
[Steps 14A–14V](../PLAN.md#before-fabrication) cover the next board revision
and supplier review. [Steps 15–19](../PLAN.md#netbsd-and-networking) cover
the [NetBSD port](netbsd.md), storage, networking and reproducible boot.

[Step 14A](board-review.md#indicator-load-check) passes in the design
model. [Step 14B](mechanical.md) updates the sockets and lands. [Step 14C](qualification.md)
checks sourcing. [Step 14D](power.md) implements the four indicators,
USB protection and regulator changes. The [monitor heartbeat](monitor.md#status-heartbeat) is tested in simulation.
[Step 14F](layout.md#assembly-legends) adds both legends and checks
the [parts list](../README.md#parts). The [routing review](layout.md#plane-coverage) removes
both D25 rail crossings and shortens the clock gaps. The revised
[AUX feed](rev-d-routing.md#distribution-screen) passes the DC model. RP service
under contention, return paths and via registration still block release.
The [datasheet library](../datasheets/README.md) collects the references.

## Design progress

| Step | Design evidence | Physical validation |
| --- | --- | --- |
| 1 · [Parts](parts.md) | Data sheet review, pin tables and clock, loading and supply calculations | [Open](parts.md#bench-record--all-open) |
| 2 · [Bus](bus.md) | Address map, generated constants and functional decode tests | [Open](bus.md#bench-checks--open) |
| 3 · [SIMM](simm.md) | Address and lane mapping, all 16 byte masks and split transfers | [Open](simm.md#bench-checks--open) |
| 4 · [DRAM controller](dram.md) | Normal-cycle gate and pin assignments, functional simulation and timing budgets | [Open](dram.md#bench-checks--open) |
| 5 · [Refresh](refresh.md) | Power-up, both-bank CAS-before-RAS cycles, bounded grants and rolling deadline proof | [Open](refresh.md#bench-checks--open) |
| 6 · [Local bus](local.md) | Power-on reset, vector and prefetch trace, flash, LED, overlay, timeout and response exclusion | [Open](local.md#bench-checks--open) |
| 7 · [Timed logic](timing.md) | Gate delays, loads, clock skew, revised clear and buffer paths, waveforms and margins at both clocks | [Open](timing.md#bench-checks--open) |
| 8 · [Southbridge](southbridge.md) | Byte registers, GPIOs, PIO exchange, interrupt and reset rules, buffer loads and fault recovery | [Open](southbridge.md#bench-checks--open) |
| 9 · [Schematic](schematic.md) | Seven KiCad sheets, service access, bypass, ERC and exported pin comparison | [Open](schematic.md#bench-checks--open) |
| 10 · [Test ROM](rom.md) | Cross-build, image and disassembly checks, 32 MiB CPU test, DRAM execution and LED fault codes | [Open](rom.md#bench-checks--open) |
| 11 · [Layout](layout.md) | Four-layer routing, connectivity, parity and trace calculations. Release checks open | [Open](layout.md#bench-checks--open) |
| 12 · [Core bring-up](bringup.md) | Board-model boot, two full RAM passes, ten injected faults and dual-clock bus replay | [Open](bringup.md#bench-checks--open) |
| 13 · [I/O firmware](firmware.md) | RP2354B cross-build, register and peripheral tests. 201 cycles in the base model | [Open](firmware.md#bench-checks--open) |
| 14 · [ROM monitor](monitor.md) | Console commands, protected memory, ELF validation and SD boot in simulation | [Open](monitor.md#bench-checks--open) |
| 14A · [Indicators](board-review.md) | Buffered sensing, load, release and placement checks with `make indicators` | [Open](board-review.md#verification) |
| 14B · [Mechanical](mechanical.md) | Drawings, socket drills, service access and spacer with `make mechanical` and `make jlc-review` | [Open](mechanical.md#bench-checks--open) |
| 14C · [Parts qualification](qualification.md) | TI order codes, supply exceptions, electrical limits and fitted indicator quantities with `make jlc-review` | [Open](qualification.md#bench-checks--open) |
| 14D · [Power and protection](power.md) | Sequencing, rail budgets, stencil, USB clamps and routed indicators | [Open](power.md#bench-checks--open) |
| 14E · [Prompt heartbeat](monitor.md#status-heartbeat) | Linked monitor, rollover, input, faults and handoff with `make monitor-test rom-test` | [Open](monitor.md#bench-checks--open) |
| 14F · [Layout review](layout.md#plane-coverage) | Four-layer routing reviewed. [98 probe labels](layout.md#finding-a-test-point), [USB geometry](layout.md#usb-pair) and [via tolerances](fabrication.md#via-edges-and-paste) checked. Supplier qualification open | [Open](layout.md#bench-checks--open) |
| 14G · [Candidate verification](fabrication.md#5--close-design-verification) | Hot DC model, return paths, timing, placements and concurrent I/O reviewed. 14T revises the service loop | [Open](fabrication.md#bench-results--open) |
| 14H · [Baseline comparison](verification.md#baseline-comparison) | Archived C order package and all recorded inputs verified | Superseded by D |
| 14I · [Error log](review-findings.md) | All 17 IDs reviewed. U4 and L1 qualification open | [Open](review-findings.md#bench-checks-open) |
| 14J · [Controls and pinout](layout.md#external-controls-and-pin-legends) | Four six-pin headers, switches, jumpers and first-start legend checked in assembly views | [Open](layout.md#bench-checks--open) |
| 14K · [USB-C supply](usb-power.md) | Historical C panel sink, captive loom, independent controller and fault tests. Superseded by 14P | [Open](usb-power.md#bench-checks-open) |
| 14L · [USB roles](management.md#usb-port-choice) | Keep dual CDC on J4 and independent PD power | [Open](management.md#limits-and-recovery) |
| 14M · [Mounting](mechanical.md#corner-mounting) | Four M3 NPTHs on a 194.4 × 132.35 mm grid. Service and copper clearances checked | [Open](mechanical.md#bench-checks--open) |
| 14N · [Assembly mapping](qualification.md#procurement) | C baseline of 374 factory positions and three local. Five-board loss estimate | Supplier quote and lot approval open |
| 14O · [Order worksheet](../hardware/jlcpcb/README.md) | Reproducible HOLD files and separate design BOM | CAM, assembly and supplier approval open |
| 14P–Q · [Single-board power](integrated-power.md) | 60 W USB-C PD, hardware reset, 78 added positions including inlet protection | Electrical and sourcing checks open |
| 14R · [Revision D routing](rev-d-routing.md) | Four copper layers, two assembly views, inlet loss estimate and exception counts | AUX measurements, clamp limits, clock loading, fit and supplier process open |
| 14S · [D sourcing](rev-d-sourcing.md) | 453 factory placements reviewed, J10 fixture and readback checker specified | Exact selections, quotes, U4 stepping, lot and fixture evidence open |
| 14T · [Electrical limits](electrical.md) | Revised clock feed and three-wait firmware model. Unscreened voltage corners fail | [Open](electrical.md#bench-checks-open) |
| 14U · [Integrated verification](verification.md#revision-d-recheck) | Clean D rebuild, manufacturing comparison, software and boot evidence | [Release blocked](fabrication.md) |
| 15A · [NetBSD baseline](netbsd.md) | Pinned checkout, reference ports and monitor handoff reviewed. Unextended Unicorn 2.1.0 fails the PMOVE probe. See 15C | [Open](netbsd.md#bench-checks-open) |
| 15B · [Cross-build](netbsd.md#15b-reference-build) | Built virt68k GENERIC. Host and ROM rejected its low address | [Open](netbsd.md#bench-checks-open) |
| 15C · [Supervisor MMU](netbsd.md#15c-supervisor-emulation) | Linked page walks, remapping, write protection and restart through both bus fault frame formats | [Open](netbsd.md#bench-checks-open) |
| 15D · [Board and peripherals](netbsd.md#15d-board-and-peripherals) | Independent JP2 boot, SD handoff, translated firmware registers, timer autovector and bus errors in simulation | [Open](netbsd.md#bench-checks-open) |
| 15E · [LEO68K kernel](netbsd.md#15e-leo68k-kernel) | NetBSD 11.99.12 reached its first polled message through the ROM and SD loader with translation off | [Open](netbsd.md#bench-checks-open) |
| 15F · [MMU handoff](netbsd.md#15f-mmu-handoff) | Mapped console, vectors, LWP0 stack, UVM reservations, two remaps and two recovered faults in the same simulated boot | [Open](netbsd.md#bench-checks-open) |
| 16 · [Single-user shell](netbsd.md#16-single-user-shell) | Cold ROM boot to NetBSD on a 3 MiB RAM disk, user mode, 100 Hz clock, TTY, fork/wait, software FPU and shell restart in simulation | [Open](netbsd.md#bench-checks-open) |
| 17 · [Persistent SD root](netbsd.md#17-persistent-sd-root) | Read-only mount, file write, sync, CDC 1 kernel update, cold boot and file readback on simulated media | [Open](netbsd.md#bench-checks-open) |
| 18 · [PPP and Wi-Fi gateway](network.md) | Two cold boots, DNS, UDP loss and retry, address translation, live console and automatic reconnect in simulation. ESP32-C3 cross-build passes | [Open](network.md#bench-checks-open) |
| 19 · [Clean verification](verification.md) | Rebuilt ROM, controllers, gateway and NetBSD. Independent RAM, shell, SD and PPP tested in simulation | [Physical checks open](verification.md#physical-checks--open) |

## Board review and first article

- [The board review](board-review.md) records the placement decision,
  circuit estimates and [indicator bench procedure](board-review.md#verification).
- [Fabrication review](fabrication.md) separates the routed load screen and
  timing model from supplier approval. Follow the [first-article checks](fabrication.md#bench-results--open)
  after assembly. Start at 16 MHz with the RP2354B held in reset.

## Reproduce the checks

Run `CROSS_COMPILE=m68k-linux-gnu- make -k check site` with the
[development tools](../hardware/README.md#local-checks). This runs the
design tests, KiCad checks, exports and site checks without a board.

To run just the combined bus and SIMM test with Python 3.10 or later, use
`python3 -m unittest discover -s tests -p test_core.py -v`.
It reads synthetic vectors and a high ROM instruction, removes the overlay,
then writes distinct patterns to the first and last longword of each of
4,096 rows across two banks. It withholds I/O acknowledgement, checks
for a bus error after 64 clocks, reads back all 8,192 locations and checks
the LED latch and external reset. This passes at the functional level.
The test supplies the transactions and stores the patterns. For a separate
32 MiB execution test with flat memory, run `make rom-test`. Run `make bringup`
for the [integrated simulation](bringup.md) and timed replay.
Run `make board-test` for the [ROM and firmware boot tests](netbsd.md#15d-board-and-peripherals).
Signal quality remains open. Run `make refresh`
and `python3 -m unittest discover -s tests -p test_refresh.py -v` for
the separate refresh calculations and integrated control tests.
Run `make local` for the integrated local bus trace and timing budgets.
Run `make timing` for the event simulation and per-clock reports.
Run `make southbridge map` for interface margins and register constants.
Run `make layout` for the [routed board and open checks](layout.md).
Run `make pico-sdk firmware` for the linked service bound and `make jlc-review`
for the separate [routed checks](fabrication.md#reproduce-the-review).
See [schematic verification](schematic.md#verification) for the KiCad netlist checks.

## Evidence template

- Plan step, design revision, intended parts and clock targets
- Requirement, source URL, document revision and page
- Assumptions, tolerances and unresolved inputs
- Calculation with units and worst-case margin
- Test commands, model version, coverage limits, results and trace references
- Bench equipment, probe points, procedure and pass limits
- Measured result, board revision, fitted parts, actual clock and capture reference, or open
- Decision and remaining risks

Keep bench checks open until measurements exist. Include both 16 MHz and
25 MHz cases where timing matters.
