# Step 19 · clean build verification

## Revision D recheck

**14U · Engineering checks only. Fabrication remains on hold.** The
[tested design](https://github.com/thomasdstewart/leo68k/tree/7878bf0a8a72ee608e99db766bb81939814db8de)
is a 204 × 155 mm four-layer board. J4 carries data over USB-C and J9
takes USB-C PD. Use the [D order worksheet](../hardware/jlcpcb/README.md).
The [electrical review](electrical.md) identifies failures that a clean
build cannot clear. Start at 16 MHz, JP2 only. Do not approve 25 MHz.

### Baseline comparison

For 14H we unpacked [56a1eb4](https://github.com/thomasdstewart/leo68k/tree/56a1eb4/hardware/jlcpcb)
with `git archive`. The C order settings identify design
`87abe60a9d799b2d5ae312fad2bb269bdc55521c`. We checked all 13 package
hashes, the ZIP contents for corruption and all 22 recorded inputs
against the archived Git blobs. The board SHA-256 matched
`6a6fe8b914bdb471054a1f15b80a16e803a0cc7daab91e928005fa8ba1ee0a48`.
Retain this solely as a comparison. The socket, fine-pitch, lot,
power, return path, reset, flash recovery and assembly issues from
14B–G and the [findings log](review-findings.md) carry forward.
C used 374 placements and 28 exceptions. Its files cannot build D.

### Design and assembly checks

- **14F–G.** KiCad 9.0.2 regenerated six child sheets and the index.
  The schematic matched Git. ERC, project and process screens, parity
  and open connections were clear. There are 555 references, 98 of
  them probe pads, four additional mounting holes and 2,911 vias.
  The [D plots and registration review](rev-d-routing.md) include both
  board faces, 16,388 drill-to-other-plane comparisons and 840 via sites
  needing process review. There is no supplier CAM approval.
- **14I–M.** Rechecked the [finding dispositions](review-findings.md),
  controls, test legends, two separate USB-C functions and all four
  standoffs. The [USB data routing](layout.md#usb-pair) covers
  both J4 contact pairs. The sweep for an 8 mm fastener is a drawing
  check. Require plug travel, card ejection, enclosure and print samples.
  The archived C controller still has regression tests. D uses U300.
- **14N–O.** Reconciled 457 positions with 426 SMT, 27 factory
  through-hole, two local and two bare. All 453 proposed centres and
  rotations passed the board comparison, 267 top and 186 bottom.
  [43 positions](rev-d-sourcing.md) require action. Review 91 origin
  offsets, three opposed pairs, 881 short texts, U4 lands, paste windows,
  panel rails, fiducials and all polarities with the supplier.
  The HOLD archive contains eleven Gerbers and separate PTH and NPTH
  drills. Checked eight plated USB slots and 11 unplated hits. All
  28 tracked inputs and the 13 package digests passed. A second export
  from the clean clone matched the entire order directory byte for byte.
  No upload, purchase or supplier preview was performed.

### Calculations and simulation

The detailed results are in [14T](electrical.md) and the [routing
screen](fabrication.md#5--close-design-verification). All 399 load
estimates and 12 routed cases pass the model. The step sensitivity
covers 1,197 combinations. CLK.3 reaches 4.44 ns at 50 Ω against a
4 ns limit. Extract actual driver and receiver paths. Of 584 return
summaries, 53 project over both VCC and 3V3. The worst simulated AUX
drop was 19.0009 mV. Three extra memory waits in the linked RP image
leave one cycle. Neither calculation bounds the actual hardware.

All 313 original tests passed in both checkouts. We repeated the
10 board tests and 13 MMU tests separately. The initial clean
archive step then exposed a dependency on C’s retired PD loom.
An incremental build still had that CSV. The fixed archive selects
the onboard supply records and validates each review file against
the active manifest. A new regression test rejects leftover and
modified files. The final suite has 314 tests. The site check covered 37
pages, eight KiCad downloads and 68 archived references. The clean
checkout reproduced the three PDFs, load, timing, placement, via and
supply reports. Both render hashes matched the tracked views.

The independent ROM completed two 32 MiB sweeps, LED latch 01 then
03, PC 00001026 and all ten injected faults. Timed replay passed at
16 and 25 MHz. The NetBSD diagnostic entered mapped execution, changed
translations and recovered read and write faults. The shell reported
27,804 KiB available and passed fork, floating point and restart tests.
SDROOT wrote and synced data, management verified 2,878 sectors and a
cold boot read slot B generation 2. Simulated USB and UART PPP both
recovered dropped traffic. UART reconnected once. These runs exercise
the host register implementation and virtual devices. No hardware ran.

Six normalised transcripts matched the [original evidence](https://github.com/thomasdstewart/leo68k/tree/main/verification/19)
including independent boot, GENERIC rejection, the diagnostic,
SD write, USB and UART. The [new shell and SD read logs](https://github.com/thomasdstewart/leo68k/tree/main/verification/14u)
differ only in the timing or appearance of the entropy warning.

### Reproduce the D run

Use the [tool setup and commands below](#reproduction), omitting the
historical D placement generator. The fresh clone used the pinned
upstream sources and cached cross tools. The independent NetBSD
kernels, userland, GENERIC and ESP gateway builds started on `65a5642`.
A Git comparison confirmed identical Makefile, ROM, NetBSD, ESP,
simulator, fixture and specification inputs at `7878bf0`. We relinked
Hatari with the changed RP sources and repeated the diagnostic, shell,
SD and network tests. We checked those sources byte-for-byte, then
fast-forwarded the clone to the clean design commit for KiCad, Arm,
ROM, candidate and board checks. The ESP build disabled component
management and the online Python constraints check as in Step 19.
Repeat vendor dependency validation before relying on that build.

Run `make schematic` and check for a clean hardware tree. Run
`make verify-candidate` and `make board-test mmu-test` on the design.
Run `/usr/bin/python3 -m scripts.integrated_review`,
`/usr/bin/python3 -m scripts.integrated_drop` and
`/usr/bin/python3 -m scripts.electrical` for the separate supply review.
The [manifest](https://github.com/thomasdstewart/leo68k/blob/main/verification/14u/SHA256SUMS)
includes 53 entries for both views, three PDFs, the board, order checksums, simulation
tables and software payloads. In a checkout containing the 14U evidence,
use the following checks after rebuilding the same inputs.

```sh
python3 -m scripts.order verify
python3 -m scripts.order compare
(cd hardware/jlcpcb && sha256sum --quiet -c SHA256SUMS)
sha256sum --quiet -c build/verification/SHA256SUMS
sha256sum -c verification/14u/SHA256SUMS
```

Compare the tracked order snapshot with an independent export.
Regenerate the PDFs and compare bytes. The renders are cached against
the board SHA-256 because ray tracing varies. Both faces were rendered
after the last copper change, then checked as cached files. The Pages check excludes private
order files. The image hashes identify this
run. The clean and working builds produced identical diagnostic ROM,
monitor, board test image and contention CSV. Of 48,452 RP firmware
bytes only 47,369–47,370 differed, the SDK date changing from Dec 28 to
Dec 30. The numbers are one-based. SDK build dates, filesystem metadata and embedded paths can affect
new binaries. Keep the checks of execution and the input revisions.

**Bench and supplier evidence remain open.** Use the [14T probes and
limits](electrical.md#bench-checks-open), [mechanical checks](mechanical.md#bench-checks--open)
and [physical boot procedure](#physical-checks--open). Stop before
fabrication until the [release review](../PLAN.md#before-fabrication).

## Original Step 19 run

**Engineering verification only. Fabrication remains on hold.** The
[tested commit](https://github.com/thomasdstewart/leo68k/tree/f544c4d73357da0911b1c7db54de90f4c60b65c4)
contains the routed C reference and the earlier 80 W D supply. The
[compact D replacement](integrated-power.md) postdates this run.
The D counts and hashes here apply to the historical design. This run used
a fresh Git clone with no previous project objects, ROMs, firmware,
filesystem images or kernel builds. It reused the pinned upstream source
trees, host tools, SDKs and NetBSD cross tools. No software test models
the new analogue power path.

The first parallel run passed 298 of 299 tests. The busy-card test
hit the host’s eight-second timeout at `F00002F6`, the status read
inside the monitor’s polling loop. The standalone rerun reproduced
the timeout. The only change in the verification checkout was to
`tests/test_monitor.py`. The updated test counts status reads, stops on
an overrun and keeps a 60-second host watchdog for this case. It required
exactly 2,000,000 reads, the SD error and rejection of a subsequent
`go`. The individual test and all **299 tests** passed on rerun.
The two monitor binaries compared byte for byte equal.

## Hardware under review

| Item | Intended configuration | Evidence |
| --- | --- | --- |
| C | Four layers, 220 × 135 mm, [377 component positions](../hardware/jlcpcb/design-bom.csv), 98 test pads, four mounts | ERC and DRC clean, 2,716 vias, zero open connections or parity errors |
| D | Four layers, 220 × 245 mm, same logic, J1 unpopulated, [266 added positions](https://github.com/thomasdstewart/leo68k/blob/f544c4d73357da0911b1c7db54de90f4c60b65c4/hardware/rev-d/placement.csv) including J9 | ERC and parity clean, 18,601 inherited tracks and vias matched, **499 opens** remain |
| Processor and memory | MC68030RC25, 32 MiB MT16D832M-6, socketed SST39SF040, 74-series northbridge | 16 MHz first. JP2 fitted, JP1/3/4 open. The diagnostic tolerates U4 absent |
| Managed boot | RP2354B at 144 MHz, JP2 open, monitor, SD and optional ESP32-C3 | Separate emulated runs, no fitted part or oscillator claims |

The C order comparison reproduced the tracked HOLD package. The C
plane model gave a worst AUX loop drop of 18.0008 mV against 20 mV.
There are still 848 vias requiring review and 28 factory quote positions.
For D the clean placement CSV and timestamp-normalised schematic PDF
matched exactly. The placement PDF differed in bytes, with identical
extracted text and identical 600 dpi monochrome rasters. The [board and
MMU checks](netbsd.md) passed 10 and 13 tests respectively.

The C manufacturing BOM and CPL exclude local positions and are unsuitable
for D. See [sourcing](qualification.md), [power limits](integrated-power.md)
and [release gates](../PLAN.md#before-fabrication). Actual part lots,
controller stepping, SIMM and socket fit, oscillator and measured service
latency are unknown.

## Reproduction

The [checksum manifest](https://github.com/thomasdstewart/leo68k/blob/main/verification/19/SHA256SUMS)
covers the design inputs and rebuilt payloads. Run
`sha256sum -c verification/19/SHA256SUMS` in the matching verification checkout
with the generated files present. Use the manifest from Step 19. It identifies this run. Rebuilding with
other timestamps, SDK metadata, paths or filesystem identifiers may
produce different bytes. Check the boot assertions as well as hashes.
For example, the RP2354B binary differs from the previous local build
at just byte 47,378, in the SDK date string (Dec 28 versus Dec 29).
The earlier locally built diagnostic ELF and SD image also differ.
That working directory was outside the clean verification checkout and
its prior source state is unverified.

Use the [hardware setup](../hardware/README.md#local-checks), [NetBSD
cross-build](netbsd.md#15b-reference-build) and [network setup](network.md).
The following commands group the independent builds by purpose.

```sh
make -j2 verify-candidate
python3 -m scripts.order compare
make board-test mmu-test
# Historical commands at the recorded commit only.
python3 -m scripts.integrated
kicad-cli sch erc --exit-code-violations -o build/rev-d/erc.rpt build/rev-d/leo68k.kicad_sch
/usr/bin/python3 -m scripts.integrated_layout
cmp hardware/rev-d/placement.csv build/rev-d/placement.csv

make netbsd-check
# With no cached NetBSD tools use make netbsd-reference first.
make netbsd-audit
make netbsd-emulator
make netbsd-userland
make netbsd-kernel
make netbsd-shell
make netbsd-sd
make netbsd-network
IDF_COMPONENT_MANAGER=0 IDF_PYTHON_CHECK_CONSTRAINTS=no make esp32c3
```

The previous GENERIC comparison in [15B](netbsd.md#15b-reference-build)
used a common source location. This clone produced a different SHA-256,
with the same 4,423,908 bytes and entry at 00002000. Both ELFs embed
absolute configuration paths, with the new one containing an extra
`build/19/src/`. Treat cross-directory binary reproducibility as open.
Both the loader model and linked monitor rejected the reserved address.

For GENERIC the run reused the pinned cross compiler, regenerated the
wrapper for the new checkout and ran the kernel stage of
`netbsd/reference.py` in a fresh object tree. The vendor ESP constraints
file was unavailable. The [documented local Python environment](network.md)
checked core requirements with locally pinned package versions. The
vendor URL returned HTTP 403 on retry. The gateway application binary
matches the [Step 18 checksum](network.md).

| Tool or source | Version or Git revision |
| --- | --- |
| Host | GCC 14.2.0, Python 3.12.14 for build scripts, Python 3.13.5 with Unicorn 2.1.0, CMake 3.31.6 |
| CAD and site | KiCad 9.0.2, Hugo 0.173.1 |
| ROM | m68k-linux-gnu GCC 14.2.0, GNU binutils 2.44 |
| Arm | arm-none-eabi GCC 14.2.1, Pico SDK 2.2.0 at `a1438dff1d38bd9c65dbd693f0e5db4b9ae91779`, TinyUSB `86ad6e56c1700e85f1c5678607a762cfe3aa2f47` |
| NetBSD | `a0acf24867f7aeb40fc1e1a21ec57e93d85067fd`, MKREPRO_TIMESTAMP 1798362622, m68k GCC 14.4.0, binutils 2.46.0.20260210 |
| Hatari CPU | `7deb4ff4c41bfafcf0cd5f0da0281d5e10269ef1` with the project board adapter |
| ESP | riscv32-esp-elf GCC 14.2.0, ESP-IDF 5.4.3 `ea1c174c1cbb7348bd8ba0ff1eb306246938dd80`, lwIP `fd432e4ee2cfb7f7f1c7eb7227e0173412e7b84e` |

## Calculations and timing

The logic model ran six scenarios and 56 margin checks at each frequency.
The [linked service path](firmware.md#linked-service-paths) produced
the following sweep. Extra waits apply to each memory instruction.

| Extra waits | Service cycles | Spare of 280 | ACK spare at 16 MHz | ACK spare at 25 MHz |
| --- | ---: | ---: | ---: | ---: |
| 0 | 220 | 60 | 1758.633 ns | 498.633 ns |
| 1 | 250 | 30 | 1550.300 ns | 290.300 ns |
| 2 | 280 | 0 | 1341.967 ns | 81.967 ns |
| 3 | 312 | −32 | 1119.744 ns | **−140.256 ns** |

The third wait exceeds the cycle budget at both clocks. At 25 MHz it
also misses the ACK deadline. Qualify arbitration, XIP and interrupt
contention before releasing any clock. Keep the 25 MHz option on hold.
See [14U](#revision-d-recheck) for the rerun after the service fix. The 14Q regulator and current
limit margins remain unresolved.

## Simulation

- **JP2 diagnostic** · The rebuilt ROM completed two 33,554,432-byte
  passes, latch writes 01 then 03 and final PC 00001026. Eight inhibited
  lanes produced codes 1–8. Aliasing and upper-page faults gave 9 and 10.
  The [bring-up model](bringup.md#simulation) accelerates interior RAM
  accesses. It does not measure DRAM timing or retention.
- **Diagnostic kernel** · The monitor loaded the rebuilt LEO68K ELF at
  00010000. Both pre-MMU and post-MMU messages printed. The same virtual
  page returned 42 then 43 after remapping. The two recovered faults
  returned ABCDEF01 and 89ABCDEF. UVM received 7,867 pages.
- **SHELL** · The rebuilt kernel booted the static shell from a 3 MiB
  FFS RAM disk. It reported 27,804 KiB available, completed a 210 ms
  sleep, fork/wait and software floating-point tests, and restarted the shell.
- **SDROOT** · Slot A mounted the 8 MiB root read-only, remounted it
  for a write, flushed the file and returned to read-only. CDC readback
  verified 2,878 sectors before publishing slot B generation 2. A second
  cold boot read the file successfully with zero writes.
- **NETWORK** · Two cold boots passed DNS and 256-byte UDP echo on
  retry after one deliberately dropped packet each. The UART gateway
  lost its uplink, kept the shell responsive and renegotiated PPP once.
  After recovery the first echo succeeded. Both boots issued 6,680 SD
  reads and zero writes. The NETWORK kernel, boot image, FFS and SD
  image match the [Step 18 results](network.md).
- **Open software issues** · The diagnostic root lacks entropy and a
  time-of-day clock. PPP reports a read-only TTY permission change and
  a missing PID directory. Provide writable runtime state, a secure
  init, time and entropy sources, filesystem repair and shutdown
  before using real credentials or valuable persistent data.

[Console transcripts and checksums](https://github.com/thomasdstewart/leo68k/tree/main/verification/19)
include the expected rejection of GENERIC and the JP2 trace. Console
text is stored with normalised line endings and trailing whitespace
removed. The virtual Linux and UART peers use isolated test traffic.

## Physical checks · open

No measurements, RF test, card endurance, factory preview, fabrication
or real boot occurred. After 14T–V use the [power procedure](integrated-power.md#open-validation)
on protected loads. Scope TP21 and the clock receivers before VCC reaches
4.75 V. Require 40–80 ns period, 19–61 ns phases, ≤4 ns edges and
≤0.5 ns skew. Then follow the linked procedures for [JP2 and LED1](bringup.md#bench-checks--open),
[bus response](firmware.md#bench-checks--open), [NetBSD and storage](netbsd.md#bench-checks-open)
and [radio and PPP](network.md#bench-checks-open). Record actual parts,
probe loading, trace files, temperatures, clock and observed pass limits
before closing any item.
