# Design record

**Do not order this board.** See the [fabrication review](fabrication.md) for the JLCPCB checks, sourcing list and release blockers.

This page shows what has been checked and what still needs hardware. The
evidence comes from data sheets, calculations, KiCad checks and simulation.
**Every physical check is open.** The first target is 16 MHz with JP2 fitted
and U4 held in reset or absent.

See [USB management and recovery](management.md) for JP3, the reset command, SD upload and protected ROM programming via JP4.
The [datasheet library](../datasheets/README.md) collects the references.

## Design progress

### Architecture and logic

| Subject | Design evidence | Physical checks |
| --- | --- | --- |
| [Core parts](parts.md) | Data sheet review, pin tables and clock, loading and supply calculations | [Open](parts.md#bench-record--all-open) |
| [Bus and reset](bus.md) | Address map, generated constants and functional decode tests | [Open](bus.md#bench-checks--open) |
| [SIMM mapping](simm.md) | Address and lane mapping, all 16 byte masks and split transfers | [Open](simm.md#bench-checks--open) |
| [DRAM controller](dram.md) | Normal-cycle gate and pin assignments, functional simulation and timing budgets | [Open](dram.md#bench-checks--open) |
| [Refresh](refresh.md) | Power-up, both-bank CAS-before-RAS cycles, bounded grants and rolling deadline proof | [Open](refresh.md#bench-checks--open) |
| [Local bus](local.md) | Power-on reset, vector and prefetch trace, flash, LED, overlay, timeout and response exclusion | [Open](local.md#bench-checks--open) |
| [Timing](timing.md) | Gate delays, loads, clock skew, clear and buffer paths, waveforms and margins at both clocks | [Open](timing.md#bench-checks--open) |
| [Southbridge interface](southbridge.md) | Byte registers, GPIOs, PIO exchange, interrupt and reset rules, buffer loads and fault recovery | [Open](southbridge.md#bench-checks--open) |

### Software and firmware

| Subject | Design evidence | Physical checks |
| --- | --- | --- |
| [Test ROM](rom.md) | Cross-build, image and disassembly checks, 32 MiB CPU test, DRAM execution and LED fault codes | [Open](rom.md#bench-checks--open) |
| [ROM monitor](monitor.md) | Console commands, protected memory, ELF validation and SD boot in simulation | [Open](monitor.md#bench-checks--open) |
| [Prompt heartbeat](monitor.md#status-heartbeat) | Linked monitor, rollover, input, faults and handoff with `make monitor-test rom-test` | [Open](monitor.md#bench-checks--open) |
| [I/O firmware](firmware.md) | RP2354B cross-build, register and peripheral tests. 201 of 280 service cycles in the base model, 279 with three added waits | [Open](firmware.md#bench-checks--open) |
| [USB management](management.md) | Dual CDC on J4, verified SD upload, protected ROM programming and qualified remote reset | [Open](management.md#bench-checks-open) |
| [NetBSD reference build](netbsd.md#reference-build) | Pinned checkout and reference ports reviewed. Built virt68k GENERIC. Host and ROM rejected its low address | [Open](netbsd.md#bench-checks-open) |
| [Supervisor MMU](netbsd.md#supervisor-emulation) | Linked page walks, remapping, write protection and restart through both bus fault frame formats | [Open](netbsd.md#bench-checks-open) |
| [Board and peripherals](netbsd.md#board-and-peripherals) | Independent JP2 boot, SD handoff, translated firmware registers, timer autovector and bus errors in simulation | [Open](netbsd.md#bench-checks-open) |
| [LEO68K kernel](netbsd.md#leo68k-kernel) | NetBSD 11.99.12 reached its first polled message through the ROM and SD loader with translation off | [Open](netbsd.md#bench-checks-open) |
| [MMU handoff](netbsd.md#mmu-handoff) | Mapped console, vectors, LWP0 stack, UVM reservations, two remaps and two recovered faults in the same simulated boot | [Open](netbsd.md#bench-checks-open) |
| [Single-user shell](netbsd.md#single-user-shell) | Cold ROM boot to NetBSD on a 3 MiB RAM disk, user mode, 100 Hz clock, TTY, fork/wait, software FPU and shell restart in simulation | [Open](netbsd.md#bench-checks-open) |
| [Persistent SD root](netbsd.md#persistent-sd-root) | Read-only mount, file write, sync, CDC 1 kernel update, cold boot and file readback on simulated media | [Open](netbsd.md#bench-checks-open) |
| [PPP and Wi-Fi gateway](network.md) | Two cold boots, DNS, UDP loss and retry, address translation, live console and automatic reconnect in simulation. ESP32-C3 cross-build passes | [Open](network.md#bench-checks-open) |

### Power

| Subject | Design evidence | Physical checks |
| --- | --- | --- |
| [USB-C supply and converters](usb-power.md) | Fixed 20 V, 3 A contract, four-channel reset monitor, regulator selection, loss timing and thermal limits. **Unscreened parts still fail** | [Open](usb-power.md#bench-checks--open) |
| [Board power](power.md) | Rail budgets, hot DC model of the planes and AUX feed, regulator limits, stencil and USB data clamps | [Open](power.md#bench-checks--open) |

### Board design

| Subject | Design evidence | Physical checks |
| --- | --- | --- |
| [Schematic](schematic.md) | Seven KiCad sheets, service access, bypass, ERC and exported pin comparison | [Open](schematic.md#bench-checks--open) |
| [Independent clock outputs](clock-pairs.md) | Two-buffer placement, switching pulses, short paths, U144 synchronisation and retries | [Open](clock-pairs.md#measurements-open) |
| [Clock spine](clock-mesh.md) | Pre-layout schematic and full receiver budget simulations, output sharing and placement limits | [Open](clock-mesh.md#measurements-open) |
| [Clock trial](clock-trial.md) | Routed damping, shunt placement, input limits and nonlinear waveform comparison | [Open](clock-trial.md#measurements-open) |
| [Electrical review](electrical-review.md) | Nonlinear clock failures, stack comparison, seven load exceptions and 16 MHz stress timing | [Open](electrical-review.md#measurements-open) |
| [Layout](layout.md) | [Clock damping and receiver margins](layout.md#clock-integrity), four-layer routing, connectivity, parity, [return paths](layout.md#return-paths-across-the-board), [USB geometry](layout.md#usb-pair) and trace calculations | [Open](layout.md#bench-checks--open) |
| [Controls and legends](layout.md#legends-and-test-points) | Four six-pin headers, switches, jumpers, first-start legend and [98 probe labels](layout.md#finding-a-test-point) checked in assembly views | [Open](layout.md#bench-checks--open) |
| [Mechanical](mechanical.md) | Drawings, socket drills, service access, spacer and four M3 mounting holes with `make mechanical` | [Open](mechanical.md#bench-checks--open) |
| [Status LEDs](board-review.md) | Buffered sensing, load, release and placement checks with `make indicators` | [Open](board-review.md#verification) |

### Integration and verification

| Subject | Design evidence | Physical checks |
| --- | --- | --- |
| [Core bring-up](bringup.md) | Board-model boot, two full RAM passes, ten injected faults and dual-clock bus replay | [Open](bringup.md#bench-checks--open) |
| [Clean build verification](verification.md) | Rebuilt the board files, ROM, RP firmware, gateway and NetBSD. Independent RAM, shell, SD and PPP tested in simulation | [Open](verification.md#physical-checks--open) |

### Fabrication and sourcing

| Subject | Design evidence | Physical checks |
| --- | --- | --- |
| [Parts qualification](qualification.md) | Socket, clock and regulator limits, TI order codes and fitted indicator quantities | [Open](qualification.md#bench-checks--open) |
| [Sourcing and PD programming](sourcing.md) | 462 factory placements reviewed, J10 fixture and readback checker specified | 52 placements, U4 stepping, lots and [fixture results](sourcing.md#j10-fixture-and-acceptance) open |
| [Fabrication review](fabrication.md) | Process rules, [via tolerances](fabrication.md#via-edges-and-paste), loads, timing, placements and concurrent I/O | **Release blocked.** [Open](fabrication.md#bench-results--open) |
| [Order worksheet](../hardware/jlcpcb/README.md) | Reproducible HOLD files and separate design BOM | CAM, assembly and supplier approval open |

After assembly follow the [first-article checks](fabrication.md#bench-results--open).
Start at 16 MHz with the RP2354B held in reset.

## Reproduce the checks

Run `CROSS_COMPILE=m68k-linux-gnu- make -k check site` with the
[development tools](../hardware/README.md#local-checks). This runs the
design tests, KiCad checks, exports and site checks without a board.
Use it on a fresh checkout before running single tests. It generates the
netlist, BOM, placements and test images that some of them need.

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
Run `make board-test` for the [ROM and firmware boot tests](netbsd.md#board-and-peripherals).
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

- Subject, design commit, intended parts and clock targets
- Requirement, source URL, document revision and page
- Assumptions, tolerances and unresolved inputs
- Calculation with units and worst-case margin
- Test commands, model version, coverage limits, results and trace references
- Bench equipment, probe points, procedure and pass limits
- Measured result, board marking, fitted parts, actual clock and capture reference, or open
- Decision and remaining risks

Keep bench checks open until measurements exist. Include both 16 MHz and
25 MHz cases where timing matters.
