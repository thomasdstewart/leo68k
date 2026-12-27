# USB management and recovery

**Revision C engineering design.** J4 exposes the 68030 console on CDC 0
and RP2354B management on CDC 1. CDC 1 answers `?` and accepts `RESET 68030`.
Flash programming uses a separate exclusive session. SD upload remains a Step 17 proposal. The [standalone diagnostic](rom.md) must still
boot with U4 absent or JP2 fitted. Leave JP1, JP3 and JP4 open for this test.

| Request | What the board supports today | Recommendation before fabrication |
| --- | --- | --- |
| [Upload a boot image](#sd-upload) | U4 already owns the complete SD bus | Keep the hardware. Develop the uploader and recovery format in Step 17. |
| [Update the socketed ROM](#rom-update) | JP4 plus a software arm enables a RAM flasher over CDC 1 | Prove timing and external recovery on a sacrificial board. |
| [Reset the CPU](#remote-reset) | GPIO31 drives a qualified pulse through JP3 to the supervisor | Leave JP3 open except for service. Qualify startup and reset on the first article. |

Use separate commands with explicit target, length, session and final
confirmation. Keep `?` available outside exclusive sessions. Never parse binary payload bytes as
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

### Operating procedure

**Engineering build only.** Check the actual board for JP4, U205–208 and
the U182 AHCT245. Earlier boards with a 541 and strapped WE# cannot do
this. Use a disposable SST39SF040-70 PH, the 16 MHz oscillator and an
independently verified spare. This single-bank design cannot guarantee
recovery after power loss. A trusted operator must verify the image's
origin before starting. CRC32 detects corruption and offers no authentication.

1. For first use, build `make monitor firmware`. Program U4 and fit U3
   with the [externally programmed monitor](schematic.md#programming-and-io).
   Check a normal cold boot with JP4 open first. Keep an external dump.
2. With all supplies off, open JP1, JP2 and JP3. Fit JP4 WRITE.
   Disconnect other bus masters. Use stable power and close the CDC 0
   console and other management clients. Start from a fresh monitor boot.
3. On a POSIX host identify CDC 1 by USB interface. For example, to
   install a new monitor build, run
   `python3 -m scripts.flash /dev/ttyACM1 build/review/monitor/monitor.bin --program`.
   The flag authorises sector erase and programming. Staging overwrites
   DRAM from 00010000 through 0008FFFF. Installing the standalone
   diagnostic removes the uploader until a monitor is fitted again.
4. Wait for **Readback passed**. Power off, remove JP4, then cold boot.
   Repeat the independent diagnostic with JP2 fitted. Only change
   shunts with power removed. If verification fails or USB drops after
   commit, leave power stable for the autonomous operation to complete.
   A timeout gives no proof the CPU has stopped. Check activity at U3
   and allow any internal operation to finish before shutdown. Recover
   by removing U3 with power off, externally blank-checking, programming
   and comparing all 524288 bytes, or fitting the verified spare.
   Never attach a programmer to a live board.

### Hardware

The CPU owns the bus throughout. U4 needs no new GPIO, address latches
or bus takeover. Replacing U182 with a bidirectional transceiver avoids
a second octal load on D24–31. Keep the PH socket. See the [Control
sheet](../hardware/leo68k.pdf) and [decode equations](local.md#decode-and-one-shot-selection).

- R63 pulls ISP_LOCK high with JP4 open. U208 disables both permission
  and the write flip-flop. JP4 grounds ISP_LOCK. R64 biases WE# high.
  External reset clears U180. A supervisor byte store of 01 to D0000000
  must first remove the low alias. On a **later** LOCAL_ACK, U205.6
  qualifies D26 with ISP_EN and the previous ROM_OFF. U180.13 → .12
  stores FLASH_ARM. Write 05 to arm and 01 or 03 to clear. The hardware
  does not authenticate code. Any supervisor code can arm with JP4 fitted.
- U205.8 admits only armed supervisor **data byte** beats. U206.8 lets
  those writes through the existing full ROM address comparison. Low
  addresses now reach DRAM. Other high-window writes time out or fault
  without selecting flash. Reads keep normal dynamic sizing and CIIN# low.
- U207A samples RW on ACCEPT before OPEN. DIR high connects FD0–7 to
  D24–31. DIR low reverses the path. U206.3 qualifies FBUS# with DS#
  and FLASH#. U206.6 holds OE# high on writes. CE# remains FLASH#.
  The private FD bus has RN14 pull-ups. U207B samples LWR on F1.
  Its inverted output drives U3.31 low until F3 clears it via U208.6.
  U206.11 and U208 inhibit the pulse on disable, lost strobe or lock.
  A reset during a pulse can truncate it and corrupt data. ROM_ACK on
  clock four acknowledges the bus beat only. No SD or DRAM write-enable
  net connects to U3. Neither U4 nor USB is required for normal boot.

### Transfer and programming

CDC 1 accepts `FLASH 68030` plus LF or CRLF under the reset command's
one-second line and readiness rules. Close CDC 0 and drain both FIFOs
first. After `FLASH LINK` the firmware routes only CDC 1 through the
existing console FIFOs, applies USB backpressure and sets console status
bit 4 while connected. The command parser, including reset, stays
disabled even through USB loss until U4 restarts. Keep JP3 open in case
of a separate RP restart. No SD transaction is involved.

The host sends LF, `flash`, LF and waits for `READY SF040 1`. All response
lines use CRLF. Send bytes 4C 36 38 01, size 00080000 and IEEE CRC32
of the full image, integers big-endian. The monitor sends one `+` per
512-byte block before receiving it. Each receive has a 30 s idle-wait
deadline measured from block start. Drop, overrun or a bad frame stops
the session. The monitor requires SSP 02000000, an even high-ROM PC
after the vectors, and matching CRC before `COMMIT xxxxxxxx` with eight
uppercase hex digits. Only `BURN` and that CRC in binary yield `!`.
No erase occurs before this exchange. There is no resume or live retry.

Cold start disables caches and copies and verifies the linked RAM
section at 00001000 below scratch at 00002000. The flasher masks
interrupts, installs RAM handlers at VBR zero, uses the high DRAM stack
and checks CRC again before arming. It checks BF/B7, exits ID mode,
skips identical sectors and erases changed 4 KiB sectors with sector
zero last. It checks every erased byte and skips FF programming.
DQ7 polling and two stable reads are bounded at 200000 attempts for
erase and 256 for each byte. A complete byte comparison and another
DRAM CRC precede success. The CPU disarms before reporting `K` or `E`
and stops in RAM. A bus exception attempts to disarm and stops without
a reply. No RP service is required between arming and disarming.

### Calculated limits

[SST DS20005022C][sf] pp. 7–10, 12–17 and 19–20 cover commands,
polling and timing. [TI AHCT245][245] pp. 3–6 and
[AHCT74](https://www.ti.com/lit/ds/symlink/sn74ahct74.pdf) pp. 3–6
give pinouts and 50 pF timing. Use the [AS and ABT limits](local.md#sources)
and qualify actual interconnect. At 25 MHz two periods give 80 ns
nominal WE# low. Even subtracting 7.3 ns F1 delay, 10 ns CLK-to-Q
and 4 ns skew leaves 58.7 ns against 40. From the F3 clock allow
7.3 + 5.5 + 13 + 4 = 29.8 ns to WE# high before the next ACK clock.
From OPEN launch allow 11 + 7.3 + 5.5 + 5.8 + 16 + 6 = 51.6 ns
for write data. Earliest end at 3T less 4 ns leaves 64.4 ns of setup
against 40. Normal DS# release to high impedance takes up to
5.8 + 16.5 + 3 = 25.3 ns against 27. The discarded read after ID
entry and exit takes more than 150 ns at either clock. Internal
operation maxima alone sum to 128 × 25 ms + 524288 × 20 µs = 13.69 s.
USB, CPU, refresh, command and comparison time are additional.

### Simulation and open evidence

`tests/test_flash.py` exercises the protected decode and pulse timing,
streams the host protocol into the linked monitor and executes the
linked RAM flasher with no executable ROM. The C fixture injects wrong
ID, stuck busy and corrupted readback. The firmware tests exercise
exclusive transport and reset suppression. These are separate models.
No physical flash, USB transfer or analogue timing has been measured.
Keep the [bench checks](#bench-checks-open) open.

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
the protected flash wiring, command bytes and the three-level-pair
sequence. `sim/management.py` models ideal edges, independent timer
extremes, partial sequences, high impedance, JP3 isolation and
supervisor feedback. It does not simulate Schmitt hysteresis, propagation
skew, analogue startup or a USB host. `make firmware` checks the linked
bus path separately. It also executes the linked reset routine on the
Cortex-M33 instruction model, substituting GPIO and delay calls. Of the
eight RESET_N, READY and VBUS combinations only all-high may issue the
six GP31 levels with interrupts masked. This checks the requested delays,
not elapsed time. The reset tests do not write a card or flash.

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
| With JP4 open, attempt supervisor stores and unlock sequences before and after removing the alias. Repeat with JP4 fitted, software disarmed, wrong size and wrong FC. Probe TP93, U3.24/.31, U180.12, U182.1/.19 and D24–31. | Zero WE# pulses and unchanged dump. No fault on valid reads. No driver overlap. DS# to high impedance ≤25.3 ns. Independent boot with JP2 fitted and JP4 open. |
| With a sacrificial U3 use the procedure above. Probe AS#, DS#, A0–18, U3.22/.24/.31, FD0–7, U179.9 and U207.5. Trigger on unlock, erase and byte writes. Repeat at 25 MHz only after clock qualification. | One WE# pulse per authorised byte, low ≥40 ns, high ≥30 ns. CE# low throughout. Address stable by falling edge with ≥30 ns hold. Data stable ≥40 ns before rising edge. OE# high throughout and ≥10 ns afterwards. WE# high before ACK. No contention or spurious writes. |
| Inject bad CRC, unplug USB before and after commit, send reset bytes in payload, and interrupt power during erase and programming on separate runs. Use an external programmer for comparison. | No precommit changes or management reset. Every reported success matches all 524288 bytes. After a cut, recover externally and repeat cold boot with JP2 fitted. No guarantee of intact contents after a cut. |

[rp]: ../datasheets/rp2350-release-9.pdf
[sf]: ../datasheets/sst39sf040-ds20005022c.pdf
[245]: https://www.ti.com/lit/ds/symlink/sn74ahct245.pdf
