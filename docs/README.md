# Design record

**Do not order this board.** See the [fabrication review](fabrication.md) for the JLCPCB checks, sourcing list and release blockers.

Follow [the build plan](../PLAN.md#completing-a-step) one step at a time.
[Step 11 · Board layout](layout.md) is routed with strict DRC and
schematic parity passing. Fabrication qualification remains open.
[Step 12](bringup.md) passes in simulation independently of routing.
[Step 13 · I/O firmware](firmware.md) passes the linked service model.
Confirm the cycle assumptions under load on hardware.
[Step 14 · ROM monitor](monitor.md) passes in simulation, including
the SD payload handoff. Steps 15–19 are pending.

The [datasheet library](../datasheets/README.md) collects the source documents.
See the [status LED proposal and gate count](board-review.md) for the
next board review. The current layout and monitor retain LED1.

## Design progress

| Step | Design work | Physical validation |
| --- | --- | --- |
| 1 · [Parts](parts.md) | Data sheet review, pin tables and clock, loading and supply calculations | [Open](parts.md#bench-record--all-open) |
| 2 · [Bus](bus.md) | Address map, generated constants and functional decode tests | [Open](bus.md#bench-checks--open) |
| 3 · [SIMM](simm.md) | Address and lane mapping, all 16 byte masks and split transfers | [Open](simm.md#bench-checks--open) |
| 4 · [DRAM controller](dram.md) | Normal-cycle gate and pin assignments, functional simulation and timing budgets | [Open](dram.md#bench-checks--open) |
| 5 · [Refresh](refresh.md) | Power-up, both-bank CAS-before-RAS cycles, bounded grants and rolling deadline proof | [Open](refresh.md#bench-checks--open) |
| 6 · [Local bus](local.md) | Power-on reset, vector and prefetch trace, flash, LED, overlay, timeout and response exclusion | [Open](local.md#bench-checks--open) |
| 7 · [Timed logic](timing.md) | Gate delays, loads, clock skew, revised clear and buffer paths, waveforms and margins at both clocks | [Open](timing.md#bench-checks--open) |
| 8 · [Southbridge](southbridge.md) | Byte registers, GPIOs, PIO exchange, interrupt and reset rules, buffer loads and fault recovery | [Open](southbridge.md#bench-checks--open) |
| 9 · [Schematic](schematic.md) | Five KiCad sheets, service access, bypass, ERC and exported pin comparison | [Open](schematic.md#bench-checks--open) |
| 10 · [Test ROM](rom.md) | Cross-build, image and disassembly checks, 32 MiB CPU test, DRAM execution and LED fault codes | [Open](rom.md#bench-checks--open) |
| 11 · [Layout](layout.md) | Four-layer routing, connectivity, parity and trace calculations. Release checks open | [Open](layout.md#bench-checks--open) |
| 12 · [Core bring-up](bringup.md) | Board-model boot, two full RAM passes, ten injected faults and dual-clock bus replay | [Open](bringup.md#bench-checks--open) |
| 13 · [I/O firmware](firmware.md) | RP2354B cross-build, register and peripheral tests. Modeled maximum 279 cycles | [Open](firmware.md#bench-checks--open) |
| 14 · [ROM monitor](monitor.md) | Console commands, protected memory, ELF validation and SD boot in simulation | [Open](monitor.md#bench-checks--open) |

Carry the [electrical limits](parts.md#key-findings) into the controller
design. Verify write buffering, bus turnaround and flash wait states
on hardware before timing sign-off. Socket drawings and sample fit remain open.

The [controller margins](dram.md#data-and-release-checks) depend on
the selected TI parts and interconnect budgets. Check loaded MA and WE#,
the 1.4 ns DSACK skew margin, 2.7 ns turnaround margin and
[0.5 ns CIIN# setup margin](local.md#timing-calculations) against actual loads.
Carry the [clock limits](timing.md#fan-out-and-clock-skew) and
[revised interface loads](southbridge.md#electrical-limits) into layout.
Qualify the [clock buffer, supply sequence and regulator filter](schematic.md#power-and-clock)
and close the outstanding socket and footprint selections before fabrication.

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
Signal quality remains open. Run `make refresh`
and `python3 -m unittest discover -s tests -p test_refresh.py -v` for
the separate refresh calculations and integrated control tests.
Run `make local` for the integrated local bus trace and timing budgets.
Run `make timing` for the event simulation and per-clock reports.
Run `make southbridge map` for interface margins and register constants.
Run `make layout` for the [routed board and open checks](layout.md).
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
