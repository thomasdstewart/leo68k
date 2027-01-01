# Clean build verification

**Engineering checks only. Fabrication remains on hold.** This is the
14U baseline before the [reset monitor](usb-power.md#power-loss-isolation)
and [clock routing](layout.md#clock-integrity) changes.
The archived counts, hashes and clean-clone evidence apply only to that
build. Use the [current layout](layout.md), [procurement review](sourcing.md)
and [order worksheet](../hardware/jlcpcb/README.md) for the revised board.
Repeat the full clean build before freeze. Also run the [14T stress
checks](electrical-review.md#reproduce-the-review). Their load and
clock failures supersede the earlier electrical pass for release decisions.

The [tested design](https://github.com/thomasdstewart/leo68k/tree/7878bf0a8a72ee608e99db766bb81939814db8de)
was rebuilt from a fresh Git clone and compared with the tracked files.
The run reused the pinned upstream source trees, host tools, SDKs and
NetBSD cross tools. The [voltage limits](usb-power.md#voltage-limits)
identify failures that a clean build cannot clear. Start at 16 MHz, JP2
only. Do not approve 25 MHz.

| Item | Intended configuration |
| --- | --- |
| Board | Four layers, 204 × 155 mm. J4 carries data over USB-C and J9 takes USB-C PD power. |
| Processor and memory | MC68030RC25, 32 MiB MT16D832M-6, socketed SST39SF040, 74-series northbridge. 16 MHz first. JP2 fitted, JP1/3/4 open. The diagnostic tolerates U4 absent. |
| Managed boot | RP2354B at 144 MHz, JP2 open, monitor, SD and optional ESP32-C3. Separate emulated runs, no fitted part or oscillator claims. |

Actual part lots, controller stepping, SIMM and socket fit, oscillator and
measured service latency are unknown.

## Design and assembly checks

- **Schematic and board.** KiCad 9.0.2 regenerated six child sheets and the
  index. The schematic matched Git. ERC, project and process screens, parity
  and open connections were clear. There are 555 references, 98 of
  them probe pads, four additional mounting holes and 2,911 vias.
  The [plots and registration review](layout.md#assembly-review) include both
  board faces, 16,388 drill-to-other-plane comparisons and 840 via sites
  needing process review. There is no supplier CAM approval.
- **Controls and connectors.** Rechecked the
  [controls and test legends](layout.md#external-controls-and-pin-legends),
  two separate USB-C functions and all four standoffs. The [USB data
  routing](layout.md#usb-pair) covers both J4 contact pairs. The sweep for
  an 8 mm fastener is a drawing check. Require plug travel, card ejection,
  enclosure and print samples.
- **Order files.** Reconciled 457 positions with 426 SMT, 27 factory
  through-hole, two local and two bare. All 453 proposed centres and
  rotations passed the board comparison, 267 top and 186 bottom.
  [43 positions](sourcing.md) require action. Review 91 origin
  offsets, three opposed pairs, 881 short texts, U4 lands, paste windows,
  panel rails, fiducials and all polarities with the supplier.
  The HOLD archive contains eleven Gerbers and separate PTH and NPTH
  drills. Checked eight plated USB slots and 11 unplated hits. All
  28 tracked inputs and the 13 package digests passed. A second export
  from the clean clone matched the entire order directory byte for byte.
  No upload, purchase or supplier preview was performed.

## Calculations

See the [voltage limits](usb-power.md#voltage-limits), [rail
distribution](power.md#routed-distribution) and [routing
screen](fabrication.md#5--close-design-verification) for the detailed
results. All 399 load estimates and 12 routed cases pass the model. The
step sensitivity covers 1,197 combinations. CLK.3 reaches 4.44 ns at 50 Ω
against a 4 ns limit. Extract actual driver and receiver paths. Of 584
return summaries, 53 project over both VCC and 3V3. The worst simulated AUX
drop was 19.0009 mV. Three extra memory waits in the [linked RP
image](firmware.md#contention-sensitivity) leave one cycle. Neither
calculation bounds the actual hardware.

All 314 tests pass. The 10 board tests and 13 MMU tests also ran
separately. The evidence archive validates each review file against the
active manifest, so leftover and modified files are rejected. The clean
checkout reproduced the three PDFs and the load, timing, placement, via and
supply reports. Both render hashes matched the tracked views.

## Simulation

These runs exercise the host register implementation and virtual devices.
No hardware ran.

- **JP2 diagnostic** · The rebuilt ROM completed two 33,554,432-byte
  passes, latch writes 01 then 03 and final PC 00001026. Eight inhibited
  lanes produced codes 1–8. Aliasing and upper-page faults gave 9 and 10.
  Timed replay passed at 16 and 25 MHz. The [bring-up
  model](bringup.md#simulation) accelerates interior RAM
  accesses. It does not measure DRAM timing or retention.
- **Diagnostic kernel** · The monitor loaded the rebuilt LEO68K ELF at
  00010000. Both pre-MMU and post-MMU messages printed. The same virtual
  page returned 42 then 43 after remapping. The two recovered faults
  returned ABCDEF01 and 89ABCDEF. UVM received 7,867 pages.
- **SHELL** · The rebuilt kernel booted the static shell from a 3 MiB
  FFS RAM disk. It reported 27,804 KiB available, passed the sleep,
  fork/wait and software floating-point tests, and restarted the shell.
- **SDROOT** · Slot A mounted the 8 MiB root read-only, remounted it
  for a write, flushed the file and returned to read-only. CDC readback
  verified 2,878 sectors before publishing slot B generation 2. A second
  cold boot read the file successfully with zero writes.
- **NETWORK** · Two cold boots passed DNS and 256-byte UDP echo on
  retry after one deliberately dropped packet each. The UART gateway
  lost its uplink, kept the shell responsive and renegotiated PPP once.
  After recovery the first echo succeeded. Both boots issued 6,680 SD
  reads and zero writes. The NETWORK kernel, boot image, FFS and SD
  image match the [recorded hashes](network.md#simulation-results).
- **GENERIC rejection** · The loader model and linked monitor both rejected
  the reserved load address of the reference kernel.
- **Open software issues** · The diagnostic root lacks entropy and a
  time-of-day clock. PPP reports a read-only TTY permission change and
  a missing PID directory. Provide writable runtime state, a secure
  init, time and entropy sources, filesystem repair and shutdown
  before using real credentials or valuable persistent data.

The console transcripts cover [shell and SD readback](https://github.com/thomasdstewart/leo68k/tree/main/verification/14u)
and [the other six cases](https://github.com/thomasdstewart/leo68k/tree/main/verification/19).
Those six matched an earlier clean build exactly, so they are stored once.
Line endings are normalised and trailing whitespace is removed. The virtual
Linux and UART peers use isolated test traffic.

## Reproduction

Use the [hardware setup](../hardware/README.md#local-checks), [NetBSD
cross-build](netbsd.md#reference-build) and [network setup](network.md).
Run `make schematic` first and check for a clean hardware tree. The
following commands group the independent builds by purpose.

```sh
make -j2 verify-candidate
make board-test mmu-test
/usr/bin/python3 -m scripts.integrated_review
/usr/bin/python3 -m scripts.integrated_drop
/usr/bin/python3 -m scripts.electrical

python3 -m scripts.order verify
python3 -m scripts.order compare
(cd hardware/jlcpcb && sha256sum --quiet -c SHA256SUMS)
sha256sum --quiet -c build/verification/SHA256SUMS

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

The NetBSD kernels, userland, GENERIC and ESP gateway were built at
`65a5642`. A Git comparison confirmed identical Makefile, ROM, NetBSD, ESP,
simulator, fixture and specification inputs at the tested design commit.
Hatari was relinked with the changed RP sources before the diagnostic,
shell, SD and network tests. The clone then moved to the tested commit for
the KiCad, Arm, ROM, candidate and board checks.

For GENERIC the run reused the pinned cross compiler, regenerated the
wrapper for the new checkout and ran the kernel stage of
`netbsd/reference.py` in a fresh object tree. The vendor ESP constraints
file was unavailable (HTTP 403), so the [documented local Python
environment](network.md#build-and-repeat) checked core requirements with
locally pinned package versions. Repeat vendor dependency validation before
relying on that build.

### Checksums

The [checksum manifest](https://github.com/thomasdstewart/leo68k/blob/main/verification/14u/SHA256SUMS)
identifies this run. Its 53 entries cover both views, three PDFs, the board,
order checksums, simulation tables and software payloads. Check it with
`sha256sum -c` in a checkout of
[a6ab2b5](https://github.com/thomasdstewart/leo68k/tree/a6ab2b5), which first
recorded the evidence, after rebuilding the same inputs. Documentation
changes since then refresh the schematic PDF and the order checksums.

Compare the tracked order snapshot with an independent export.
Regenerate the PDFs and compare bytes. The renders are cached against
the board SHA-256 because ray tracing varies. The Pages check excludes private
order files.

Rebuilding with other timestamps, SDK metadata, paths or filesystem
identifiers may produce different bytes. Check the boot assertions as well
as hashes. The clean and working builds produced identical diagnostic ROM,
monitor, board test image and contention CSV. Of 48,452 RP firmware
bytes only 47,369–47,370 differed (one-based), the SDK date string. GENERIC
embeds absolute configuration paths, so its SHA-256 changes with the source
directory while its 4,423,908 bytes and entry at 00002000 stay the same.
Treat cross-directory binary reproducibility as open.

### Tool versions

| Tool or source | Version or Git revision |
| --- | --- |
| Host | GCC 14.2.0, Python 3.12.14 for build scripts, Python 3.13.5 with Unicorn 2.1.0, CMake 3.31.6 |
| CAD and site | KiCad 9.0.2, Hugo 0.173.1 |
| ROM | m68k-linux-gnu GCC 14.2.0, GNU binutils 2.44 |
| Arm | arm-none-eabi GCC 14.2.1, Pico SDK 2.2.0 at `a1438dff1d38bd9c65dbd693f0e5db4b9ae91779`, TinyUSB `86ad6e56c1700e85f1c5678607a762cfe3aa2f47` |
| NetBSD | `a0acf24867f7aeb40fc1e1a21ec57e93d85067fd`, MKREPRO_TIMESTAMP 1798362622, m68k GCC 14.4.0, binutils 2.46.0.20260210 |
| Hatari CPU | `7deb4ff4c41bfafcf0cd5f0da0281d5e10269ef1` with the project board adapter |
| ESP | riscv32-esp-elf GCC 14.2.0, ESP-IDF 5.4.3 `ea1c174c1cbb7348bd8ba0ff1eb306246938dd80`, lwIP `fd432e4ee2cfb7f7f1c7eb7227e0173412e7b84e` |

## Physical checks — open

No measurements, RF test, card endurance, factory preview, fabrication
or real boot occurred. After the [release review](fabrication.md#release-checklist-in-dependency-order)
use the [supply procedure](usb-power.md#bench-checks--open)
on protected loads. Scope TP21 and the clock receivers before VCC reaches
4.75 V. Require 40–80 ns period, 19–61 ns phases, ≤4 ns edges and
positive [signed clock margins](clock-pairs.md#short-paths). Then follow the linked procedures for [JP2 and LED1](bringup.md#bench-checks--open),
[bus response](firmware.md#bench-checks--open), [NetBSD and storage](netbsd.md#bench-checks-open)
and [radio and PPP](network.md#bench-checks-open). Record actual parts,
probe loading, trace files, temperatures, clock and observed pass limits
before closing any item.
