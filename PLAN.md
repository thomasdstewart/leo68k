# leo68k build plan

**Revision B is routed. Fabrication and assembly are on hold.** The
200 × 135 mm four-layer board has no open connections. [Step 14B](docs/mechanical.md)
replaced both trial socket patterns and reviewed all 50 assignments. No
sample fit or boot has been measured.

**Next step — 14D.** Revise the circuit and power design. The
[14C parts review](docs/qualification.md) found that C27 can miss the
minimum even at initial tolerance. Resolve C26, divider drift and hot
inductor limits. Keep supplier and measurement checks open.
[Step 14A](docs/board-review.md#indicator-load-check)
selected buffered RESET and HALT sensing. Revision B still has LED1 only.
Steps [14A–14H](#before-fabrication) cover the next board revision through
first-article release. [Steps 15–19](#netbsd-and-networking) retain their
original numbers and can proceed in emulation without waiting for hardware.

## Completing a step

Work one step at a time. Read [README.md](README.md), the selected step and
its linked evidence. Preserve independent 68030 boot with JP2 fitted and
JP1 open. Keep the northbridge in standard 74-series logic. Start at 16 MHz.
Check the 25 MHz timing limit separately. No cycle may be shorter than
40 ns including tolerance and jitter.

Update this plan and the [design record](docs/README.md) together. Cite
data sheet pages, state assumptions, add tests and report changed files,
commands, results and model limits. Mark only the demonstrated work complete.
Carry failures, missing evidence and unresolved choices into an identified
follow-up. Keep calculations, simulations and bench results separate.
A bench check stays open with probes, procedure and pass limits until
measurements exist. It need not block further design or emulation.

## Completed design work and outstanding actions

The [bench index](docs/README.md#design-progress) links each step to its
physical checks. The outstanding actions below refer to the revision steps
and software milestones that follow.

| Step | Completed work | Outstanding action |
| --- | --- | --- |
| 1 · [Parts](docs/parts.md) | RC25, FPM SIMM and flash pin tables, clock and loading calculations | 14C–D · Source matched parts and confirm socket tolerances. Qualify clock startup and total rail demand beyond the 1.621 A core estimate. |
| 2 · [Bus](docs/bus.md) | Physical map, C and assembly constants, alias, cache policy, IACK and timeout tests | 14G · Replay ACK at clocks 63 and 64 and check recovery. Steps 15–16 must preserve uncached I/O and handle fault frames. |
| 3 · [SIMM](docs/simm.md) | Both banks, all 16 byte masks, split and unaligned transfers | 14C, 14G · Check J2 sample fit and plating. Recheck lane order and guarded writes across bank and RAM boundaries. |
| 4 · [DRAM](docs/dram.md) | Buffered writes, revised strobes, gate assignments and pin simulation | 14F–G · Recheck loaded MA and WE#, data before ACK and precharge. Verify the 1.4 ns DSACK skew and 2.7 ns turnaround margins. |
| 5 · [Refresh](docs/refresh.md) | Eight startup cycles, arbitration and rolling deadline proof under stalls and HALT | 14G · Recheck pending-register timing and both banks at clock extremes, including reset and continuous traffic. |
| 6 · [Local bus](docs/local.md) | Reset sequencing, vectors, flash waits, sticky overlay, LED1 and response exclusion | 14D · Implement the buffered indicators and resolve supervisor drift. Recheck peripheral RESET, HALT release and flash isolation. |
| 7 · [Timing](docs/timing.md) | Revised buffers and clears, gate traces and six corners at each clock | 14F–G · Extract interconnect. Check ≤0.5 ns clock skew, hold and the 0.5 ns CIIN# setup margin at 25 MHz. Allow a later BERR# sample. |
| 8 · [Southbridge](docs/southbridge.md) | Register contract, pinout, PIO, interrupt and stale-reply protection | 14C–G · Confirm RP stepping, D24/D25 loading, reset isolation, rearm and ACK deadlines with the actual interface. |
| 9 · [Schematic](docs/schematic.md) | Five child sheets, service pads, ERC and netlist comparison | 14C–D · Confirm drawing suffixes, sample fit and qualify power, bypass and protection. |
| 10 · [Test ROM](docs/rom.md) | 512 KiB image, vectors, disassembly, DRAM execution and all 14 LED fault codes | 14E, 14G · Preserve the standalone image and steady pass. Verify programmed flash and fault codes on the first article. |
| 11 · [Layout](docs/layout.md) | Revision B routed, strict DRC and parity passed, review plots and assembly exports generated | 14B–H · Socket fit, return paths, stackup, supplier rules and manufacturing release remain open. |
| 12 · [Core bring-up](docs/bringup.md) | Emulated independent boot, two 32 MiB sweeps, ten injected faults and timed replay at both clocks | 14G · Repeat after design changes. On the first article check retention, bus timing and boot with U4 held in reset, then absent. |
| 13 · [I/O firmware](docs/firmware.md) | Arm build, simulated devices and linked service bound of 279 of 280 cycles at 144 MHz | 14G · Check contention and SD specification pages. Test physical USB, RTC and media on the first article. Writes and flush belong to Step 17. |
| 14 · [Monitor](docs/monitor.md) | Six commands, protected memory, ELF checks and test payload handoff in simulation | 14E · Add the prompt heartbeat. Simulate offline faults and SD removal. Verify physical fault dispatch on the first article. Step 15 supplies the kernel. |

### Board review completed after Step 14

- [Placement and logic](docs/board-review.md#placement-and-consolidation).
  All seven possible gate pairs cross functional blocks. Keep the 87
  northbridge and 12 interface packages in place. Revision B has only LED1.
- [Routing and screening](docs/layout.md#key-findings). Via count fell from
  4,543 to 2,475 with no via centres in SMD pads. All 384 estimated loads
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
  checks loads, drive, heat, timing and reset behaviour. The proposed
  wiring exists in the model only. Recheck after layout.

### 14B · Freeze mechanical interfaces — drawing review complete

- [x] [Check 1](docs/fabrication.md#1--freeze-parts-and-mechanical-interfaces).
  Reviewed all 50 [assignments](hardware/footprints.csv) against part or
  family drawings. Replaced the assumed grids with U1 individual
  receptacles and J2 TE 5822021-4. Rerouted and checked the board.
  `make mechanical indicators` tests the [mechanical design](docs/mechanical.md)
  including locator holes, access and the revised viewing budget.
- [ ] Keep [sample checks](docs/mechanical.md#bench-checks--open) open.
  Before 14F confirm U1 engagement and force, M-6 plating, capacitor suffixes,
  harnesses and carrier drawings. 14D must key J1. 14F–H require finished
  hole tolerances, retention, support, height, aperture and cable checks
  before release. Revisit any affected land pattern if the parts change.

### 14C · Qualify the parts list — design review complete

- [x] [Check 2](docs/fabrication.md#2--qualify-every-electrical-choice).
  [Screened all 307 SMT placements](docs/qualification.md), matched 301
  to JLCPCB and checked all 37 TI order codes against package addenda.
  Added the [separate build list](hardware/build-list.csv), a 30-placement
  quote list and a forecast for the indicator parts. U2 changes packing only.
- [ ] Before 14F obtain controlled socket, capacitor and carrier drawings.
  Before 14H obtain approved supply for the nine flagged logic lines,
  including six placements without codes. Require matched socket samples,
  A3 or later RP2354B lot evidence, clock, bias and thermal qualification.
  Record [physical results](docs/qualification.md#bench-checks--open)
  on the first article. Keep fabrication on hold.

### 14D · Revise the circuit and power design — next

- [ ] [Resolve the 14C limits](docs/qualification.md#supply-components).
  Qualify C27 at ≥4.7 µF effective, C26 at 3.76–5.64 µF, L1 hot saturation
  and R1/R2 at ≤0.1% total. Reserve 18.2 mA for the extra LED branches
  plus logic. Verify duty at the upper speed and startup before 4.75 V.
- [ ] [Check 3](docs/fabrication.md#3--qualify-footprints-and-power).
  Obtain U4 land approval, check U187 and the L1 switching loop, add USB
  ESD protection and specify the sequenced supply, interlock, inrush,
  voltage drop and thermal limits. Include all indicators at maximum load.
- [ ] Implement the selected [four indicators](docs/board-review.md#four-indicators)
  in the pin tables and schematic generator. Regenerate sheets, update the
  BOM and tests, and check ERC, polarity, unused gates and reset isolation.
  Move the 14A simulation to the updated pin tables and remove the
  temporary wiring override. Leave the independent diagnostic and logic
  placement intact.

### 14E · Add the monitor heartbeat — open

- [ ] Implement the [nonblocking prompt indication](docs/board-review.md#monitor-heartbeat)
  only after console readiness. Keep steady light before I/O, offline,
  during long commands and at handoff. Test transition-only latch writes,
  timer rollover, idle cadence, input during pulses, offline faults and
  no monitor writes after handoff. Repeat the standalone ROM and monitor tests.

### 14F · Route and inspect the revised board — open

- [ ] [Check 4](docs/fabrication.md#4--qualify-the-new-routing).
  Agree the four-layer stackup, copper, finish, drills and mask rules with
  JLCPCB. Route the revised nets within the [Step 14A branch budgets](docs/board-review.md#indicator-load-check).
  Replace the branch allowances in the model with actual route measurements.
  Resolve In2 return breaks, stitching, supply necks, bypass loops, USB
  pair geometry and via edges near paste.
  Check legends, polarity, test access and component clearance on both sides.

### 14G · Verify the release candidate — open

- [ ] [Check 5](docs/fabrication.md#5--close-design-verification).
  Require zero opens, parity errors and production rule violations.
  Obtain vendor DFM acceptance. Check 90 Ω USB, power and thermal limits,
  extracted loads, ringing, slew and timing at both targets. Resolve
  failing paths before release. Check every pickup centre and rotation.
- [ ] Run the [review commands](docs/fabrication.md#reproduce-the-review).
  Save traces, margins and checksums from one revision. Repeat the
  independent ROM, fault injections, refresh under stall, service timing
  and monitor handoff. Stress RP service under concurrent peripheral load.
  Verify the 280-cycle allocation, ACK setup and SD protocol sources. Keep unmeasured latency and physical checks open.

### 14H · Review and freeze first-article files — open

- [ ] [Check 6](docs/fabrication.md#6--issue-a-new-reviewed-package).
  Agree panel rails, fiducials, stencil and inspection. Independently
  inspect copper, mask, paste, slots and drills. Reconcile both sides of
  the BOM and CPL with the approved sourcing and manual lists. Freeze a
  new revision, checksums and approval record. Only a separately reviewed
  Gerber/drill ZIP, BOM and CPL can go to the respective order fields.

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

**Steps 15–19 are pending.** Run them on the emulated leo68k with a 68030 MMU, the project
address map and modeled peripherals. Extend the emulator as needed.
Save console logs from the built images. A boot on a reference machine
alone cannot verify this port.

15. **Start the port.** Pin a NetBSD source revision. Extend the emulator for the MMU, exception frames and the Step 8 devices. Compare `sys/arch/virt68k` with a physical 68030 port. Reuse shared m68k code. Keep patches and cross-build scripts in `netbsd/`. Build a `LEO68K` kernel. Check the ELF layout against the Step 14 loader and handoff limits. Print a message on the polled console before and after enabling the MMU.

16. **Reach a shell.** Add exception handling, interrupt dispatch, the system clock and console TTY. Enable software FPU emulation. Build a small RAM disk. Check the memory budget against 32 MiB. Boot single-user and test the clock, process creation and floating-point arithmetic.

17. **Boot from SD.** Add block writes and flush support to the RP2354B. Write the NetBSD disk driver. Define the root partition location without overwriting the monitor header or ELF. Build a disposable SD image with the kernel and root filesystem. Mount read-only first. Test write, sync, reboot and readback. Check that the monitor remains usable with no card.

18. **Connect the network.** Add the second TTY. Run PPP to a Linux host over a virtual serial link modeling the USB path while the console stays active. Then implement and cross-build the UART PPP peer and Wi-Fi routing in `firmware/esp32c3/`. Exercise the peer with a virtual UART and a simulated uplink. Test DNS, packet loss and reconnection. Leave physical USB and radio tests open. Keep credentials outside the repository.

19. **Verify the build.** Rebuild all images from a clean checkout. Record checksums, tool versions, board design revision, intended BOM and clock targets. Repeat the independent RAM test and full NetBSD boot from the rebuilt images in emulation. Rerun the timing and KiCad checks. Record the results in `docs/` and link them from the README with outstanding faults. Keep fitted parts, actual clock, measured timings and board boot results open until physical evidence exists.
