# USB management and recovery

**Engineering design.** J4 exposes the 68030 console on CDC 0
and RP2354B management on CDC 1. CDC 1 answers `?` and accepts `RESET 68030`.
Flash programming uses a separate exclusive session. SD upload requires an explicit monitor grant. The [standalone diagnostic](rom.md) must still
boot with U4 absent or JP2 fitted. Leave JP1, JP3 and JP4 open for this test.

| Request | What the board supports today | Recommendation before fabrication |
| --- | --- | --- |
| [Upload a boot image](#sd-upload) | U4 already owns the complete SD bus | Verify dual-slot recovery with disposable media. |
| [Update the socketed ROM](#rom-update) | JP4 plus a software arm enables a RAM flasher over CDC 1 | Prove timing and external recovery on a sacrificial board. |
| [Reset the CPU](#remote-reset) | GPIO31 drives a qualified pulse through JP3 to the supervisor | Leave JP3 open except for service. Qualify startup and reset on the first article. |

Use separate commands with explicit target, length, session and final
confirmation. Keep `?` available outside exclusive sessions. Never parse binary payload bytes as
commands. Reject a second destructive operation while one is active.
Do not reset during a flash erase, SD write, flush or ownership change.
These operations assume a trusted operator with physical USB access.
A checksum detects damage. It does not authorise an image or a reset.

## USB port choice

**The board has two USB-C receptacles.** J4 on the south edge
carries both CDC ports over one USB 2.0 pair. J9 on the north edge
takes [fixed 20 V, 3 A PD power](usb-power.md). They share
ground. J4 uses A5 and B5 as independent sink inputs, with one
5.1 kΩ pull-down each (R65 and R66). Leave SBU1/2 open. Tie A6/B6
for D+ and A7/B7 for D−. The four J4 VBUS contacts feed D3, R45 and
the U5 sense input for GP47 only. No high-voltage contract on J4.
An ordinary PC can host J4 without supplying the rails. A suitable PD
host could in principle do both over Type-C, but sharing would require
PD and data role checks, new routing, protection and translation of
VBUS sense. A charger alone has no console. Retain the independent
16 MHz diagnostic with JP2 only and J4 unplugged.

| Data option | Hardware and operation with J9 power | Disconnect, binary traffic and recovery |
| --- | --- | --- |
| Composite J4, selected | One cable, existing U4 controller, two host ports. Open either or both. | Independent DTR and byte streams. Unplug loses both. Recover U4 at J4. |
| Two data connectors | For simultaneous use add a second controller or USB–UART bridge, protection, routing and pins. UART0 and UART1 already serve other functions, so plan for a pin and firmware review. Open one device per cable. | Separate links simplify labelling but require two VBUS domains. Recover U4 over its native USB cable. A bridge alone cannot enter BOOTSEL. |
| One serial stream | Existing connector, one host port. Both tools would need a mode protocol, quoting and a timeout to return to console. | No concurrent transparent console. Arbitrary binary can contain any escape. Reset mode on disconnect, recover by native USB. |

### Find and open both ports

After supply qualification, start the monitor with all shunts open
and SW2 released. Connect the PC to J4 with a data cable. The self-powered
descriptor in `firmware/rp2354b/usb.c` advertises development ID
`cafe:4001`, no serial number and two CDC ACM functions. Reserve a
production VID/PID and unique serial before distribution. Match the
physical path if multiple boards share the ID. Device numbers can change
after every reset.

| Silk and TinyUSB instance | USB interfaces | Endpoints (notification, OUT, IN) | Client |
| --- | --- | --- | --- |
| 0 Console | 00 and 01 | 81, 02, 82 hex | 68030 monitor or NetBSD terminal |
| 1 Management | 02 and 03 | 83, 04, 84 hex | RP commands, scripts.sd or scripts.flash |

On Linux, use the USB interface number for the control interface.
Look for 00 and 02 on the same device. Inspect `lsusb -v -d cafe:4001`
if udev omits names. On Windows check the parent device and MI_00 /
MI_02 in Device Manager. On macOS match USB location and interface in
System Information or IORegistry to the two /dev/cu.usbmodem devices.

```sh
for dev in /dev/ttyACM*; do
    echo "$dev"
    udevadm info --query=property --name="$dev" | grep -E '^ID_(VENDOR_ID|MODEL_ID|USB_INTERFACE_NUM|PATH)='
done
```

For example, if 00 maps to ttyACM0 and 02 to ttyACM1, run
`picocom -b 115200 /dev/ttyACM0` and
`picocom -b 115200 /dev/ttyACM1` in different terminals. Assert DTR,
disable local echo and flow control. Baud is a host convention. Type
`?` on management for a `leo68k ready=` response. No escape is needed.
Close the management terminal before running a host tool. Never paste
unframed binary into the management command parser.

### Limits and recovery

The 64-byte queues can overrun. Stream separation does not guarantee
lossless flow under stalls. SD payloads use framed hex, CRC and the
[monitor grant](#sd-upload). On disconnect recheck the published slot.
The [flash link](#rom-update) needs CDC 0 closed and empty. Once entered,
CDC 1 becomes the exclusive binary path until hardware restart, including
after unplug. Never interrupt programming. Wait for completion before
resetting. JP4 gates writes, JP3 gates the [remote reset](#remote-reset).
Keep both open except for the corresponding service operation.

For a normal restart use SW1, which resets both processors. For U4
recovery with J4 attached and JP2 open, hold SW2 through SW1 release.
Expect a boot volume instead of serial devices. Load trusted U4 firmware
or release SW2 and reset. Rediscover both ports. U4 holds 2 MB of flash
in its package and U4.75 has a default pull-up. SW2 grounds it through
R38 (1 kΩ), so leave SW2 open for a normal start. This assumes the
default boot policy and a valid image. See [RP2350 release 9][rp] pp. 338, 340,
1328 and 1334 and the [BOOTSEL checks](#bench-checks-open).

**Simulation.** The host fixture exercises the C serial code with both
links active, binary command strings, loss of one link mid-key and
exclusive flash transport. SD and reset tests inject busy states, torn
writes and stale sessions. Descriptor checks cover role and endpoint
assignments. USB enumeration and real cable timing need hardware.

**Bench open.** Observe J4 VBUS, GP47, TP7, TP10, U3.31 and both host
streams. With JP3 and JP4 open run a loopback payload containing every
byte and command strings while polling status. Require exact echo,
correct management replies, no reset or flash write and no port
cross-talk. Drop management DTR mid-command, reopen and send the suffix.
Require no reset. Unplug J4 during idle and recover both interfaces,
then repeat BOOTSEL and the [service interruption tests](#bench-checks-open).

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
provide 100 nF and 10 µF nominal nearby. J4 A7/B7 and A6/B6 reach U4.66/.67 via
R46/R47. The two CDC ports share that USB pair. J4 does not power the
board. See [RP2350 release 9][rp] pp. 541, 1333–1334 and the
[power budget](power.md#supply-calculations). Keep the 250 mA card
allocation conditional on measured write peaks. J5 has no independent
power switch. A wedged card may need removal or a board power cycle.
Unattended hard power cycling would require a separate load switch and
protection against back-feeding the card through the signal pins.

### Firmware and ownership

**Implemented and tested in simulation.** Use a trusted host and the
matching [monitor](monitor.md#card-layout-and-loader) and [RP firmware](firmware.md).
Keep JP1–JP4 open for normal operation. Start with a disposable card
provisioned offline from the [SDROOT build](netbsd.md#persistent-sd-root).
Keep an independent backup. These commands replace only the boot image.
They cannot initialise a card, change root or upload a whole disk.

1. At the idle monitor prompt on CDC 0 type `sd` and wait for `SD parked`.
   This discards the old entry and idle staging. Disconnect any other
   management clients. Identify CDC 1 on the host. The example uses Linux.
2. Within 60 seconds run **one** command below from the repository root.
   The first checks the active image without writing. Park again before
   using the second. Keep DTR asserted for the transfer.

   ```sh
   python3 -m scripts.sd /dev/ttyACM1 --status
   python3 -m scripts.sd /dev/ttyACM1 --put build/netbsd/sd/boot.img
   ```

3. Check the reported slot and generation. On a new card expect A/1,
   then B/2. At CDC 0 use `load` and check the slot and entry before
   `go`. If uncertain, follow the recovery procedure below.

**Exclusion.** Core 1 grants maintenance only with no SD operation,
unread data, partial write or pending completion. Core 0 alone drives
SPI and uses separate buffers. During a card operation it can pump USB
without re-entering the worker. From parking through release the
[register interface](southbridge.md#register-contract) rejects CPU
card access with error 06. CDC 0 remains live. Reset and flash-link
requests return `busy` during parking, management and mounted ownership.
A mounted root never times out. Even a read-only mount requires a
restart into the monitor before maintenance. Sync and restore read-only
first. Do not remove power while writing or use JP1 to park the CPU.

**CDC 1 wire format.** Use one request at a time. Send ASCII `SD`, then
uppercase hexadecimal encoding of the following bytes, then LF alone.
Lengths below refer to decoded bytes. All integers are unsigned big-endian.

| Offset | Field |
| --- | --- |
| 0 | One ASCII operation byte |
| 1–4 | Session token |
| 5–8 | Sequence or block count |
| 9 onward | Operation payload, 0, 32 or 512 bytes |
| Last four | IEEE CRC32 of all preceding decoded bytes, as in zlib |

Maximum line length is 2 + 2 × (9 + 512 + 4) + 1 = 1,053 bytes.
Replies are ASCII `SD STATUS TTTTTTTT VVVVVVVV AAAAAAAA` followed
by CRLF, with eight uppercase hex digits each for token, value and
active slot (0 A, 1 B). A framing error gives `SD FRAME` and CRLF.
Tokens correlate requests and provide no authentication.

| Op | Sequence and payload | Completion |
| --- | --- | --- |
| Q | Token 0, sequence 0, empty | Claim the parked card, check capacity, CID, label and active image. READY returns a nonzero token and generation. A repeated query during transfer reports NEXT or VERIFIED with the block count received. |
| B | Total blocks, 32 raw SHA-256 bytes | Invalidate the other record, flush and read back zeros. NEXT 0. |
| D | Zero-based block index, 512 bytes | Write and wait for status. NEXT reports the next index. A duplicate of the last block must match a fresh read. |
| V | Total blocks, empty | Flush and reread the entire declared image. Check length, envelope, ELF, padding and SHA-256. VERIFIED returns the count. |
| C | Total blocks, same digest | Check the session and card again. Publish the new record, flush and reread it. COMMITTED returns the next generation and new active slot. |
| X | 0, empty | CANCEL releases without publication. |

Use the returned token after Q. BUSY means no grant. CRC, SESSION and
ORDER reject bad data, stale tokens and invalid transitions. ABSENT
and EXPIRED can accompany lost media and lease expiry. FAILED means
card access or validation failed. A disconnect may give no reply.
The host limits sending to 10 seconds per line, waits 5 seconds for
D and 180 seconds for other responses. Only D gets one timeout retry.
After failure, stop sending, close the port and let the worker settle.
A 60-second idle timeout, USB loss or removal revokes maintenance.
Release clears the session, increments media generation and forces
fresh card initialisation on next use. Uncertain programming or flush
completion requires physical removal or restart. Wait for the card
to finish programming before doing either.

### Interrupted uploads and ROM changes

The raw layout in `spec/southbridge.json` uses physical 512-byte sectors.
There is no MBR. Keep old `LEO68K01` media for read-only boot. Update the
monitor and firmware first. Provision a separate new file with
`python3 -m rom.sdcard boot.img root.ffs NEW.img`, or use the generated
`sd.img`. Copy the complete disk image to a spare card starting at
sector zero with an offline imager and verify the copy. This destroys
any previous partitions on the target. No in-place conversion is offered.

| Region | LBAs inclusive |
| --- | --- |
| Fixed label | 0 |
| Commit record A / B | 2048 / 4096 |
| Boot image A | 8192–73728 |
| Boot image B | 81920–147456 |
| FFS root | 196608–212991 |

Each label and record ends with the big-endian IEEE CRC32 of bytes
0–507 at offset 508. Zero all unused bytes. The label starts with
`LEO68K02` followed by root LBA and root block count (two 32-bit words).
A record starts with `LSD2`, three 32-bit words for slot, generation
and length in sectors (2–65,537), then 32 digest bytes at offset 16.
Hash exactly the declared `LEO68K01` image including its header and zero
padding. Unused slot capacity is outside the digest. Generation starts
at 1 and never wraps. Reprovision offline before exhaustion.

**Recovery.** ROM checks both records, tries the newest valid image
first (A wins ties) and falls back to the other. The uploader refuses
a legacy card, unknown layout, insufficient capacity, ambiguous I/O
failure or two bad images. It validates the active copy before choosing
the other and rechecks CID and label before changing either record.
After interruption park again and run `--status`. A lost commit reply
can mean the new copy is already active. Check generation and slot
before retrying from the beginning. With neither copy valid, recover
from an external image. Keep the original root backup separate.
The design assumes a torn write leaves unrelated completed sectors
intact. Two slots on one flash controller cannot guarantee this.

**Simulation.** `make sd-test monitor-test` tests CPU conflicts, mounted
ownership, reset exclusion, stale sessions, malformed lines, duplicate
data, failed readback, disconnect, expiry, removal and legacy media.
For every write to a test image, including both record writes, the
fixture reboots with 0, 1, 32, 256 or 511 leading bytes applied. It also
injects rejected data, stuck busy, bad status and lost replies. Recovery
selects the old or fully verified new image. See the [two cold boots](netbsd.md#persistent-sd-root),
[open SD specification review](firmware.md#sources-and-open-checks)
and [physical interruption tests](#bench-checks-open).

## ROM update

### Operating procedure

**Engineering build only.** Check the actual board for JP4, U205–208 and
the U182 AHCT245. Use a disposable SST39SF040-70 PH, the 16 MHz oscillator and an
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
linked RAM flasher with no executable ROM. The [14T test](electrical-review.md#digital-timing) also
checks reset inhibition at 16 positions around a write. The C fixture injects wrong
ID, stuck busy and corrupted readback. The firmware tests exercise
exclusive transport and reset suppression. These are separate models.
No physical flash, USB transfer or analogue timing has been measured.
Keep the [bench checks](#bench-checks-open) open.

## Remote reset

**Implemented in the board and RP firmware. No ROM changes.**
JP3 isolates the management drain. Ship JP3 and JP1 open, JP2 fitted.
Fit or remove shunts **only with the power off**. Never connect a
live shunt to a timer which might already be active.

### Operation

1. Save work and quiesce the CPU. A reset discards RAM state and
   disconnects both serial ports. There is no filesystem shutdown.
2. With power off, remove JP2, leave JP1 open and fit JP3. Power up
   normally, including the [supply interlock](usb-power.md#startup-clock-and-reset).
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
`busy` when output space permits. Parking, updating or
mounting the card also blocks management reset. No CPU-side register, CDC 0 byte, monitor escape or UART
command generates a reset.

### Hardware and failure modes

See [Power and IO](schematic.md), [the reset pin list](https://github.com/thomasdstewart/leo68k/blob/main/spec/reset.csv)
and [GPIO allocation](https://github.com/thomasdstewart/leo68k/blob/main/spec/rp2354b.csv). GPIO31 is U4.39. Pin 31
is XOUT. All 48 GPIOs have assignments. Retain the A3 or later
silicon requirement. Reserve GP29 and GP31 from bootloader LED, OTP,
debug and alternate peripheral functions.

- **Idle.** R58 isolates the request through 1 kΩ. R59 holds KEY_IN
  low when GP31 floats. U201 squares it and makes FALL, a positive
  edge after KEY goes low. R40 pulls READY down. R61 loads RUN
  lightly. U201.12 inhibits U204.1 when JP2 grounds RUN. R62/C53
  and two Schmitt stages condition POR_OK. U202 permits arming only
  with PGOOD, READY, POR_OK and no output pulse. The supply
  interlock must stay asserted during ramp and brownout. The RC alone cannot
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
  its gate down when undriven. SW1, JP1 and the supply interlock retain priority.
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
| JP1–4 open, U4 programmed with the default boot policy, on an approved fixture. Capture TP106, U4.75 and J4 enumeration with a low-capacitance probe over two cold starts. Then hold SW2 through RUN release. Release SW2 and reset. | CSn high at sampling and both CDC interfaces with SW2 open. CSn low at sampling and the RP USB boot volume with SW2 held. Original firmware returns after reset. Levels within the actual QSPI supply and input limits. |
| JP3 open, send the command. Then power down and fit JP3. Test power-up with JP2 fitted, U4 absent, BOOTSEL held, RP-only reset and watchdog restart. Capture U4.39, U201.1/.13, U202.1, U204.5, TP7, TP10, TP106 and TP92. | No added MR# low or CPU restart after normal interlock release. Independent diagnostic and 32 MiB RAM test pass with JP2. RUN low ≤0.49 V at U201, high ≥2.1 V. KEY_IN low ≤0.49 V, high ≥2.1 V. Check READY ≤0.8 or ≥2.0 V and ≤20 ns/V at U202. |
| JP3 fitted and JP2 open. Trigger on GP31. Capture KEY, FALL, U203.8, U204.13/.5, Q1 gate, TP7–11, TP106 and TP92. Send a valid key and stop the RP via SWD after each successive transition on repeat runs. Hold each state beyond 2 ms. | No trip before rise three. KEY low before PRIMED_N falls. Window 500–1000 µs on an incomplete request. One 500–1000 µs output pulse after acceptance, even through RP reset. TP7 ≤0.25 VCC for ≥100 µs then ≥0.70 VCC with other sinks open. TP8 low for ≥7.74 ms after release with CT discharged. HALT# releases before RESET# after ≥520 valid clocks. Overlay restored, vectors fetched and both ports return. |
| Repeat bad lines, partial key, stuck high/low and reset during read traffic. Check U200.5, U202.1, TP109/110 and TP10. | No false CPU reset, stale ACK, double edge or contention. Repeat the [bus checks](southbridge.md#bench-checks--open) at both clocks. |
| Upload to disposable media. Log CDC 1 and CPU accesses, capture J5.2/.3/.5/.7/.9 and rail J5.4. Cut power and remove media at each phase. | Zero conflicting transactions, ≤250 mA card allocation, 3.25–3.465 V at J5, full byte-for-byte readback on success, prior or fully verified new image after interruption and unchanged root sentinels. |
| With JP4 open, attempt supervisor stores and unlock sequences before and after removing the alias. Repeat with JP4 fitted, software disarmed, wrong size and wrong FC. Probe TP93, U3.24/.31, U180.12, U182.1/.19 and D24–31. | Zero WE# pulses and unchanged dump. No fault on valid reads. No driver overlap. DS# to high impedance ≤25.3 ns. Independent boot with JP2 fitted and JP4 open. |
| With a sacrificial U3 use the procedure above. Probe AS#, DS#, A0–18, U3.22/.24/.31, FD0–7, U179.9 and U207.5. Trigger on unlock, erase and byte writes. Repeat at 25 MHz only after clock qualification. | One WE# pulse per authorised byte, low ≥40 ns, high ≥30 ns. CE# low throughout. Address stable by falling edge with ≥30 ns hold. Data stable ≥40 ns before rising edge. OE# high throughout and ≥10 ns afterwards. WE# high before ACK. No contention or spurious writes. |
| Inject bad CRC, unplug USB before and after commit, send reset bytes in payload, and interrupt power during erase and programming on separate runs. Use an external programmer for comparison. | No precommit changes or management reset. Every reported success matches all 524288 bytes. After a cut, recover externally and repeat cold boot with JP2 fitted. No guarantee of intact contents after a cut. |

[rp]: ../datasheets/rp2350-release-9.pdf
[sf]: ../datasheets/sst39sf040-ds20005022c.pdf
[245]: https://www.ti.com/lit/ds/symlink/sn74ahct245.pdf
