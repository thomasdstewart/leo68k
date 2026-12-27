# USB management and recovery

**Revision C engineering design.** J4 exposes the 68030 console on CDC 0
and RP2354B management on CDC 1. CDC 1 answers `?` and accepts `RESET 68030`.
SD upload and in-system programming remain proposals. The [standalone diagnostic](rom.md) must still
boot with U4 absent or JP2 fitted. Leave JP1 and JP3 open for this test.

| Request | What the board supports today | Recommendation before fabrication |
| --- | --- | --- |
| [Upload a boot image](#sd-upload) | U4 already owns the complete SD bus | Keep the hardware. Develop the uploader and recovery format in Step 17. |
| [Update the socketed ROM](#rom-update) | Read-only, even for supervisor writes | Keep the socket and external programmer. Decide whether to add a protected CPU write path before freezing copper. |
| [Reset the CPU](#remote-reset) | GPIO31 drives a qualified pulse through JP3 to the supervisor | Leave JP3 open except for service. Qualify startup and reset on the first article. |

Use separate commands with explicit target, length, session and final
confirmation. Keep `?` available. Never parse binary payload bytes as
commands. Reject a second destructive operation while one is active.
Do not reset during a flash erase, SD write, flush or ownership change.
The proposals assume a trusted operator with physical USB access.
A checksum detects damage. It does not authorise an image or a reset.

## SD upload

### Hardware review

No PCB, BOM, socket, extra GPIO, write-enable or SPI mux change is
needed. The 68030 accesses [registers](southbridge.md#register-contract)
through U4. It has no electrical connection to the card bus. U4 already
sends commands on the same line it will use for write data.

| Function | U4 GPIO / pad | J5 | Existing bias |
| --- | --- | --- | --- |
| SPI0 receive, DAT0 | 32 / 40 | 7 | RN17.6 |
| Software CS#, DAT3 | 33 / 42 | 2 | RN17.4 |
| SPI0 clock | 34 / 43 | 5 | Driven by U4 |
| SPI0 transmit, CMD | 35 / 44 | 3 | RN17.7 |
| Card detect, active low | 44 / 55 | 9 | RN17.5 |

RN17.1 is the 3V3 common of eight 10 kΩ pull-ups. DAT1 and DAT2 are
also biased high. J5.4 has 3V3, J5.6/.10/.11 have ground. C46 and C49
provide 100 nF and 10 µF nominal nearby. J4.2/.3 reach U4.66/.67 via
R46/R47. The two CDC ports share that USB pair. J4 does not power the
board. See [RP2350 release 9][rp] pp. 541, 1333–1334 and the
[power budget](power.md#routed-distribution). Keep the 250 mA card
allocation conditional on measured write peaks. J5 has no independent
power switch. A wedged card may need removal or a board power cycle.
Unattended hard power cycling would require a separate load switch and
protection against back-feeding the card through the signal pins.

### Step 17 firmware and ownership

- **Firmware.** Extend `firmware/rp2354b/serial.c` with bounded CDC 1
  framing and a host tool. A proposed `sd put` accepts a complete
  [LEO68K01 boot image](monitor.md#card-layout-and-loader), length and
  expected SHA-256. Reject malformed headers, capacity overflow, stale
  sessions and out-of-order frames. Number 512-byte chunks, check a
  frame CRC and acknowledge only completed blocks. A lost ACK can
  retry the same verified block. Provide status, cancellation and a
  final explicit commit. Never offer arbitrary physical-sector writes
  on this command.
- **One owner.** Core 1 in `io.c` arbitrates CPU and management requests
  before publishing jobs. Core 0 in `devices.c` is the only SPI worker.
  A USB callback may enqueue work but must never call back into the
  device driver while it is pumping USB. Use separate buffers and an
  atomic ownership handshake. Preserve bounded bus replies and CDC 0.
- **Acquire.** Default to CPU access with management writes locked.
  Require the monitor to enter maintenance with no load in progress,
  or NetBSD to sync, unmount and relinquish the device. Boot from a
  RAM disk if root is on the card. Stop new submissions, finish queued
  writes, flush, wait for the card to leave busy and resolve unread
  or partially staged blocks before granting a lease. Reject a request
  when the CPU cannot quiesce. No activity timeout may steal a mount.
  JP1 also resets U4, so it cannot be used to hold just the CPU here.
- **While leased.** Return a defined ownership error promptly for CPU
  SD commands, including SD_RESET and FIFO accesses. Keep other
  registers working. A CPU byte must never enter the uploader buffer.
  Specify owner, media generation and error semantics in
  `spec/southbridge.csv` and the ABI before implementing them. Keep
  ownership across the entire upload, verification and commit.
- **Release.** On disconnect, timeout, reset or removal, revoke the
  session, stop accepting data and settle the outstanding device
  operation or mark the medium unavailable. Clear stale staging and
  completions. Reinitialise and validate the card before regranting
  access. Require fresh CPU media discovery and invalidate any old
  monitor `go` target. A reconnect must obtain a new grant.

### Interrupted uploads and ROM changes

The current single header and in-place ELF cannot preserve a previous
image through a failed rewrite. Writing LBA 0 last would still overwrite
the old payload. Use two independent slots on newly provisioned cards.
One possible **physical** map uses 512-byte sectors and leaves room
for the existing 32 MiB maximum ELF plus its header in each slot.

| Region | Proposed LBAs inclusive |
| --- | --- |
| Fixed format identifier, written during provisioning only | 0 |
| Commit record A / B | 2048 / 4096 |
| Boot image A | 8192–73728 |
| Boot image B | 81920–147456 |
| NetBSD root area | 196608 onward |

Reserve everything below root from ordinary OS writes. Keep the root
offset in one shared image specification. This is a proposed raw format,
not an MBR. Require explicit offline provisioning on disposable media.
Old cards remain bootable read-only. Never silently convert a legacy
card or accept an upload on an unknown layout.

1. Invalidate only the **inactive** slot's record, flush and read it
   back. Write the new image to that slot, check SD data responses,
   wait for write completion with timeouts and flush.
2. Read every block back from the card using fresh SPI reads. Compare
   the complete image digest, length, header, ELF bounds and padding.
   Verify the card identity and session again before committing.
3. Write only that slot's commit record last. Include format, slot,
   increasing generation, length, digest and record CRC. Flush and
   read it back before reporting success. Leave the old record and
   image intact. On a lost final response query committed state.
4. **ROM.** Update `rom/mkimage.py` and `rom/monitor.c` together.
   For the new format, check both records, fixed bounds and full
   content digests. Try the newest valid generation then the other.
   Retain existing ELF validation, invalidate `go` on failure and
   fall back to the prompt with no valid card. Keep the old loader
   for legacy images. An old single-slot monitor needs an off-board
   upgrade before using the new layout. No change to the test ROM.

A torn sector is possible. The design assumes the card preserves
unrelated previously completed writes. Two slots on one flash
controller cannot guarantee that. Keep an external recovery image.

**Documentation and tests for Step 17.** Publish the exact framing,
status codes, ownership transitions, SD source pages, host examples,
card format and migration procedure in the [firmware](firmware.md),
[southbridge](southbridge.md) and [monitor](monitor.md) guides.
Inject power loss at each write, busy interval, flush and commit,
including corrupted records, card swaps, duplicate frames, USB loss
and RP restart. Race CPU reads, staged writes, reset and mounted-root
traffic against acquisition and release. Require one owner, zero
overlap with root, exact readback, boot of the old or fully verified
new image, or a safe prompt if both are corrupt. Rerun service timing.
The [SD specification review](firmware.md#sources-and-open-checks)
remains open.

## ROM update

### Why Revision C needs an external programmer

U3 is the socketed SST39SF040-70 PH. Pin 31 WE# goes directly to VCC.
CE# (22) and OE# (24) share FLASH# at TP93. U182 is an AHCT541 that
only drives FD0–7 **towards** D24–31. Its enables are END_DATA on
pin 1 and FLASH# on pin 19. Even with WE# disconnected, the
[local decode](local.md#decode-and-one-shot-selection) requires a read.
A store faults with BERR# at both flash views. After overlay removal a
low-address store accesses RAM. The SIMM WE# at TP40 is unrelated.

| Option | Hardware implications | Decision |
| --- | --- | --- |
| Keep Revision C | No extra logic, no new load. Power off, remove U3 and use the external programmer. | Lowest risk. Retain this recovery path in every revision. |
| 68030 flasher in DRAM | Bidirectional data path, separate CE#/OE#/WE#, new write decode and sequencing, physical write protection. | Preferred if in-system updates justify a board revision. |
| Keep U182 and add a reverse driver | Enable a second tri-state octal only for writes. Needs the same control changes and guaranteed dead time. | Poor fit. D24 and D25 have only 0.563 and 0.532 pF spare. Even 2 pF per input would exceed both budgets. |
| Let U4 program U3 directly | Isolate 19 address lines driven by U1, eight data lines and controls. Add 3.3/5 V buffers, address latches or a serial bridge, hardware ownership and reset isolation. | Avoid. GPIO31 now serves reset. No general-purpose pins remain. Holding the CPU reset also holds U4 reset. |

### Proposed hardware for a CPU flasher

1. Replace U182 with an SN74AHCT245PWR. Both parts use TSSOP-20 PW.
   Pads 2–9 remain FD0–7 and 18–11 remain D24–31. **This needs new
   control wiring.** Pad 1 becomes DIR, high for A to B reads and
   low for writes. Pad 19 becomes the sole OE#. Recreate the current
   fast AS#/DS# release path and hold OE# high across every direction
   change. Check setup before enabling. The two parts quote typical
   4 pF at the CPU-facing pins, not a guaranteed load match.
2. Keep the read selection, split U3.22 and .24, remove the hard VCC
   link from .31 and give WE# its own pull-up. A normally disabled
   physical service link must gate write permission in hardware. Inhibit
   writes on reset, undervoltage, timeout or lost permission. Require
   ROM_OFF, supervisor data FC 5, byte size, write, full high window
   `F0000000–F007FFFF`, valid AS#/DS# and a deliberately armed session.
   Never write via the reset alias. Keep writes disabled by default even
   with U4 absent. Do not repurpose the DRAM write path.
3. Add a registered write sequencer in standard logic. Update selection,
   invalid-cycle exclusion, CIIN#, DSACK and timeout together. Keep
   OE# high throughout a write. Set direction while disabled, drive
   stable data, select CE#, pulse WE# once, release WE# before CE#,
   then acknowledge the byte and disable the driver before turnaround.
   A bus ACK covers the command beat only. Poll internal completion in
   subsequent uncached reads. Recheck the read path and both clock
   targets before choosing gates or changing copper.
4. Block management reset during programming. A manual reset or power
   failure can still interrupt a pulse or erase. Preserve the PDIP
   socket, first-boot programmer and a verified spare. Never attach a
   programmer to the live bus. No independent boot recovery is promised
   from a partially erased single chip.

**Calculation.** The −70 part requires ≥40 ns WE# low, ≥30 ns high,
≥30 ns address hold, ≥40 ns data setup and ≥10 ns OE# high after
writing. At 25 MHz one nominal period gives zero allowance on a
40 ns minimum. Start with two full periods low and two high, allowing
80 ns nominal each. Check actual minima at U3 after delays and skew,
including the earlier of WE# or CE# rising. Allow up to 25 ns for
read outputs to float. Budget up to 35 mA for U3 during programming.
For 128 × 4 KiB sectors and 524288 bytes, the sum of specified maximum
internal operation times is 128 × 25 ms + 524288 × 20 µs = 13.69 s,
excluding command, transport, polling and verification time.

### Firmware, ROM and verification if adopted

- **Firmware.** Use CDC 1 to stage a complete 512 KiB image through
  a dedicated flow-controlled mailbox in the existing peripheral
  window. Keep CDC 0 usable. The CPU pulls bytes into DRAM. Check
  target, length, digest, version and explicit operator approval before
  arming. Avoid any dependency on the USB link after erase starts.
- **ROM.** Load a separately linked RAM tool through the monitor.
  Keep code, constants, stack, VBR, vectors, exception handlers and
  image in disjoint tested RAM. Mask interrupts, handle non-maskable
  faults locally, remove the overlay and disable or invalidate caches
  as required. No ROM calls, flash instruction fetches or conflicting
  device activity during programming. The monitor's ordinary `write`
  stays RAM-only.
- **Program.** Read and check device ID. Use byte commands at offsets
  5555 and 2AAA hex in the high mapping, sector erase and byte program.
  Poll DQ6/DQ7 with independent timeouts and verify every sector.
  Program reset vectors last, verify full readback, disarm and perform
  an external reset to restore the overlay. A 68030 RESET instruction
  alone does not restore it. On a failure remain in RAM where possible
  and use the socket recovery procedure if needed.
- **Documentation and tests.** Revise the bus map, gate tables,
  schematic, BOM, routing, timing, power, monitor and programmer guides.
  Test locked writes, alias protection, invalid FC and sizes, wrong ID,
  cancellation, power cuts, stuck busy, bad readback, read/write
  turnaround and independent cold boot with JP2 fitted. Require no
  driver overlap, one pulse per authorised beat and zero unintended
  writes. Repeat 14F and 14G before manufacture.

Sources include [Microchip DS20005022C][sf] pp. 5–8, 10, 12–17
and 19–22, [TI SCLS269Q][541] pp. 3, 5–7 and
[TI SCLS233S][245] pp. 3, 5–6 and 9. See the [routed load
screen](fabrication.md#electrical-calculations) and [bus contract](bus.md).

## Remote reset

**Implemented in the Revision C design and RP firmware. No ROM changes.**
JP3 isolates the management drain. Ship JP3 and JP1 open, JP2 fitted.
Fit or remove shunts **only with the power off**. Never connect a
live shunt to a timer which might already be active.

### Operation

1. Save work and quiesce the CPU. A reset discards RAM state and
   disconnects both serial ports. There is no filesystem shutdown.
2. With power off, remove JP2, leave JP1 open and fit JP3. Power up
   normally, including the [external interlock](power.md).
3. Open J4's second CDC port with DTR asserted. Use `?` for status.
   Check `ready=1`. Send the exact ASCII line `RESET 68030` ending
   in LF or CRLF within one second. For example, with a terminal
   already configured for raw output, send `printf 'RESET 68030\n'`
   to the management device. Keep the port open through delivery.
4. Expect USB disconnect and re-enumeration. Reopen the ports, query
   status and check the new console banner or diagnostic LED sequence.
   Never retry automatically. A surviving `reset requested` reply means
   only that the firmware attempted the key. It cannot sense JP3.
   With JP3 open expect continuous CPU operation. Remove the service
   shunt at the next power-off.

Core 0 parses one byte per poll. A malformed line is discarded through
LF. Loss of DTR clears partial input. The immediate status query remains
independent. Unready or busy devices cannot initiate the pulse. At
dispatch both SD and RTC jobs must be idle. An active job returns
`busy` when output space permits. The current media path only reads.
Step 17 must extend this exclusion across ownership changes, all writes
and recovery. A one-time idle check cannot protect a future writable
filesystem. No CPU-side register, CDC 0 byte, monitor escape or UART
command generates a reset.

### Hardware and failure modes

See [Power and IO](schematic.md), [the reset pin list](https://github.com/thomasdstewart/leo68k/blob/main/spec/reset.csv)
and [GPIO allocation](https://github.com/thomasdstewart/leo68k/blob/main/spec/rp2354b.csv). GPIO31 is U4.39. Pin 31
is XOUT. All 48 GPIOs now have assignments. Retain the A3 or later
silicon requirement. Reserve GP29 and GP31 from bootloader LED, OTP,
debug and alternate peripheral functions.

- **Idle.** R58 isolates the request through 1 kΩ. R59 holds KEY_IN
  low when GP31 floats. U201 squares it and makes FALL, a positive
  edge after KEY goes low. R40 pulls READY down. R61 loads RUN
  lightly. U201.12 inhibits U204.1 when JP2 grounds RUN. R62/C53
  and two Schmitt stages condition POR_OK. U202 permits arming only
  with PGOOD, READY, POR_OK and no output pulse. Keep the external
  interlock asserted during ramp and brownout. The RC alone cannot
  guarantee a power-on state through arbitrary supply trajectories.
- **Request.** Core 0 initialises GP31 low before asserting READY.
  It masks its own interrupts and issues three SIO highs with 75 µs
  per level. There is no autonomous PIO, timer output or PWM left
  running on a crash. Core 1 continues servicing the bus. The first
  rise starts U204A. KEY_WIN releases both U203 clears. Two falling
  edges shift in ones. PRIMED_N goes low while KEY is low, so only
  the third rise starts U204B. Check the relative delays on the
  second fall since a falling A with B still high can also trigger.
- **Delivery.** PULSE_N clears the window. PULSE and POR_OK drive
  Q1 through U202.11. Q1 can only sink MR# through JP3. R60 holds
  its gate down when undriven. SW1, JP1 and J1.9 retain priority.
  U187 drops SUP_OK. The [full startup sequence](local.md#power-and-external-reset)
  resets U1 and, through U197/U192/R37, U4. U204B clear depends on
  POR_OK alone, so loss of RUN, READY or PGOOD cannot shorten a
  committed request. Its timeout releases the drain even with U4
  stopped. Supervisor recovery exceeds the pulse and prevents an
  immediate second arm. CPU RESET still resets peripherals only.
- **Fault boundary.** JP2, BOOTSEL, normal RP-only reset, a high-Z
  pad, one edge, a stuck level or a stalled instruction stream cannot
  form a fresh key. Two completed pulses and a third rising edge
  already constitute a request. A crash after that point allows one
  bounded pulse to finish. Arbitrary code or electrical noise reproducing
  the complete key while enabled is indistinguishable from a command.
  Keep JP3 open for physical lockout, including firmware development.

### Calculations

These are design screens. The supply and capacitor corners require
qualification. Nominal travel times do not establish noise immunity.

| Check | Calculation and limit |
| --- | --- |
| Key timing | Third rise at 300 µs. Six levels take 450 µs plus instruction overhead. Require the third rise within 400 µs and both timers in 500–1000 µs. An interrupted sequence expires. |
| U204 | R56/C51 and R57/C52 each use 10 kΩ and 100 nF between the specified timing pins. At 5 V the data sheet gives 595–805 µs. Assuming linear scaling, ±1% R and **effective** ±15% C give 500.7–935.0 µs. Check bias, temperature, ageing and rail dependence. X7R nominal tolerance alone does not establish this range. |
| KEY_IN | At 2.62 V high, 1.01 kΩ series and 9.9 kΩ down give 2.38 V before leakage, above 2.1 V. At 0.5 V low the opposite tolerance corner gives 0.456 V, below 0.5 V. Use 4 mA GPIO drive. Check at U201.1. |
| RUN | With JP2 open and no debugger, require ≤100 µA static source or sink at U192.12. At −40 to +85 °C this gives ≥3.05 V or ≤0.20 V at U192. Allowing 101 mV across R37 leaves ≥2.949 V or ≤0.301 V against 2.1 / 0.5 V at U201.13. JP2 grounds RUN directly. Check both receivers, including U4 absent and a debugger attached. |
| Added wiring | RST_REQ 58.845 mm, KEY_IN 30.569 mm, RP_READY 123.247 mm and RP_RUN 117.564 mm total routed length per net. Check READY at U200.5 and U202.1 for monotonic switching and the AHCT transition limit. Recheck the asynchronous handshake. |
| Sink | R4 alone draws at most 5.25 V / 9.9 kΩ = 0.531 mA. Q1.1/.2/.3 are gate/source/drain. The 7 Ω figure at 5 V and 25 °C suggests 3.7 mV for that load. It gives no guarantee at the minimum AHCT drive or hot. Check the actual gate voltage, supervisor current, MR# low and off leakage. Do not rely on threshold voltage to guarantee conduction. |

Sources use printed pages unless specified. [RP2350 release 9][rp]
pp. 16–17, 541, 721, 1230, 1233 and 1333–1337 cover pinout, pad control,
BOOTSEL LED and electrical limits. See TI [LVC244A](https://www.ti.com/lit/ds/symlink/sn74lvc244a.pdf) p. 7, [AHCT14](https://www.ti.com/lit/ds/symlink/sn74ahct14.pdf)
pp. 3–6, [AHCT08](https://www.ti.com/lit/ds/symlink/sn74ahct08.pdf)
pp. 3–6, [AHCT74](https://www.ti.com/lit/ds/symlink/sn74ahct74.pdf)
pp. 3, 5 and 8, [CD74HCT221 SCHS166F](https://www.ti.com/lit/ds/symlink/cd74hc221.pdf)
pp. 1–2 and 5–7, [TPS3890 SLVSD65A](https://www.ti.com/lit/ds/symlink/tps3890.pdf)
pp. 3, 5 and 11–12 and [JSCJ 2N7002](../datasheets/jscj-2n7002.pdf)
pp. 1–3. Qualify against the ordered package and lot.

### Simulation and static checks

`make check` compares exported nets and pads, checks SD pin ownership,
the read-only flash wiring, command bytes and the three-level-pair
sequence. `sim/management.py` models ideal edges, independent timer
extremes, partial sequences, high impedance, JP3 isolation and
supervisor feedback. It does not simulate Schmitt hysteresis, propagation
skew, analogue startup or a USB host. `make firmware` checks the linked
bus path separately. It also executes the linked reset routine on the
Cortex-M33 instruction model, substituting GPIO and delay calls. Of the
eight RESET_N, READY and VBUS combinations only all-high may issue the
six GP31 levels with interrupts masked. This checks the requested delays,
not elapsed time. Neither test writes a card or flash.

### Bench checks open

No measurements exist. Record board serial, shunts, firmware, ROM, media,
supply, temperature and traces. Use low-capacitance probes at receivers.
Leave every row open until measured.

| Procedure and probe points | Pass limits |
| --- | --- |
| JP3 open, send the command. Then power down and fit JP3. Test power-up with JP2 fitted, U4 absent, BOOTSEL held, RP-only reset and watchdog restart. Capture U4.39, U201.1/.13, U202.1, U204.5, TP7, TP10, TP106 and TP92. | No added MR# low or CPU restart after normal interlock release. Independent diagnostic and 32 MiB RAM test pass with JP2. RUN low ≤0.49 V at U201, high ≥2.1 V. KEY_IN low ≤0.49 V, high ≥2.1 V. Check READY ≤0.8 or ≥2.0 V and ≤20 ns/V at U202. |
| JP3 fitted and JP2 open. Trigger on GP31. Capture KEY, FALL, U203.8, U204.13/.5, Q1 gate, TP7–11, TP106 and TP92. Send a valid key and stop the RP via SWD after each successive transition on repeat runs. Hold each state beyond 2 ms. | No trip before rise three. KEY low before PRIMED_N falls. Window 500–1000 µs on an incomplete request. One 500–1000 µs output pulse after acceptance, even through RP reset. TP7 ≤0.25 VCC for ≥100 µs then ≥0.70 VCC with other sinks open. TP8 low for ≥7.74 ms after release with CT discharged. HALT# releases before RESET# after ≥520 valid clocks. Overlay restored, vectors fetched and both ports return. |
| Repeat bad lines, partial key, stuck high/low and reset during read traffic. Check U200.5, U202.1, TP109/110 and TP10. | No false CPU reset, stale ACK, double edge or contention. Repeat the [bus checks](southbridge.md#bench-checks--open) at both clocks. |
| Step 17 only, disposable media. Log CDC 1 and CPU accesses, capture J5.2/.3/.5/.7/.9 and rail J5.4. Cut power and remove media at each phase. | Zero conflicting transactions, ≤250 mA card allocation, 3.25–3.465 V at J5, full byte-for-byte readback on success, prior or fully verified new image after interruption and unchanged root sentinels. |
| Current U3, attempt both alias and high-window writes. Capture U3.31/.22/.24 and TP93. Only on a future write-enabled board repeat with a sacrificial flash and probe DIR and both enables. | Current WE# stays at VCC, no contents change. Future design must satisfy every write and turnaround limit above, zero unauthorised pulses and complete external-programmer recovery with JP2 fitted. |

[rp]: ../datasheets/rp2350-release-9.pdf
[sf]: ../datasheets/sst39sf040-ds20005022c.pdf
[245]: https://www.ti.com/lit/ds/symlink/sn74ahct245.pdf
[541]: https://www.ti.com/lit/ds/symlink/sn74ahct541.pdf
