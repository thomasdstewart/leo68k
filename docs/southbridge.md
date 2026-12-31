# Southbridge interface

**Design complete.** The 68030 owns the bus. Only a
supervisor data byte at E0000000–E00000BF reaches the peripheral
interface. Use D31–24 with CIIN# low and caches inhibited. Local
logic still supplies the clock, reset, memory, LED, refresh, bus
errors and autovectors. The RP2354B can be absent or held in reset.

## Key findings

- A timed-out transfer can leave a reply in the PIO pipeline. Hardware
  keeps a request pending until that particular reply drains. A new
  beat that finds the interface busy faults locally after 64 clocks.
  The old reply cannot complete it.
- Separate GPIOs receive writes and supply reads. U190 retains the
  acknowledged byte during an RP-only reset. U189 is the only interface
  device on CPU D31–24. Its 5.5 pF typical port load sets
  the [D24 and D25 allocation](timing.md#fan-out-and-clock-skew).
- Use one shared **level 2** interrupt with a local autovector. A
  single active-low wire avoids intermediate encoded levels. Slow
  peripherals run asynchronously behind the byte registers.
- At 25 MHz the [linked service model](firmware.md#linked-service-paths)
  fits a 280-cycle allocation at 144 MHz. This leaves **82.0 ns**
  before the last safe ACK input deadline. Pin measurements remain open.

## Register contract

[Byte registers][regs] define the offset, access, reset byte, write mask
and meaning. All numeric CSV fields are hexadecimal. [Interface parameters][abi]
supply the FIFO depths, PIO assignment and IRQ bit order. Run `make map`
for C and GNU assembler constants. Add a `LEO_SB_*` register offset to
`LEO_IO_BASE`, for example `LEO_IO_BASE + LEO_SB_SCRATCH`.

Use individual volatile bytes. Within the decoded range, holes and
write-only registers read 00. Ignore writes to holes, read-only
registers and masked bits. Reserved C0–FF and illegal cycles fault
in the [northbridge](bus.md#address-selection). Lists of flags in
the CSV start at bit 0. Write one to clear a W1C flag. New events
win simultaneous clears. Reading status never clears it.

- **Configuration.** Probe ID 4C and ABI 01 under a bus-error handler.
  Features reports compiled capabilities even with media or links down.
  Both scratch bytes are independent.
- **Console and network.** Each has independent 64-byte RX and TX
  FIFOs. A data read pops RX. A write appends TX. Empty reads return
  zero and full writes are discarded. Both set diagnostic flags.
  Incoming overflow drops the newest byte and sets overrun. Link
  indicates an attached console or active network peer. The network
  byte stream is independent of USB management.
- **Timer.** Write high then low to commit the big-endian millisecond
  divisor. Zero stops it. A run transition reloads the committed
  divisor. On expiry increment the 32-bit wrapping count, latch expired,
  and set missed if already expired. Reload in periodic mode or clear
  run in one-shot mode. Reading the most significant count byte freezes
  a copy until the next such read.
- **RTC.** Stage unsigned big-endian UTC seconds from 1970. Fetch
  replaces all four bytes together on success. Set copies the staged
  value on acceptance. Use 2000–2099. Report invalid time, oscillator
  stop, missing device or I²C failure as error on fetch.
- **SD.** Stage the 32-bit LBA most significant byte first. Read
  produces exactly 512 bytes, consumed in order through SD_DATA.
  Write requires exactly 512 staged bytes. Data ready means unread
  receive bytes. An idle reset discards staging and clears completion
  and error while preserving media detection. Require reset before
  switching direction with a partial block. Reject underrun, overrun
  and invalid commands with protocol error. Flush waits for previous
  accepted writes to finish programming and checks CMD13 status. See
  [SPI limits](firmware.md#operation-and-assumptions). CPU writes require
  a valid v2 label, mounted ownership and LBA 196608–212991.
- **SD ownership.** ABI 01 adds SD_GRANT at 69, SD_OWNER at 6A and
  SD_GENERATION at 6B. From CPU (00) write 01 to park or 03 to lock
  the mount until reset. Confirm by reading the owner. BUSY, uncleared
  completion or error, unread data or staged bytes prevent a grant.
  In parked (01) or management (02) states SD_STATUS reports ERROR
  plus MEDIA if present, SD_ERROR reads 06, FIFO reads return zero and
  writes including SD_RESET are ignored. Other peripherals remain live.
  Media changes and [lease release](management.md#firmware-and-ownership)
  increment an eight-bit counter. Treat it as a change hint. A separate
  sticky flag prevents reuse of a mounted card after removal even if
  the counter wraps. Error 07 also covers uncertain write completion.
- **Command completion.** A legal RTC or SD command snapshots its
  arguments, clears prior completion and error and sets busy. Complete
  with busy clear and exactly one of done or error. While busy ignore
  new commands and writes to that device, return zero on FIFO access
  and flag bad command. Use bounded device timeouts. Never wait for
  media, USB or I²C in the bus response path.
- **Panel and diagnostics.** Sample active-high switches every 1 ms.
  Accept a change after eight consecutive identical samples. Latch
  either edge. Lamps are active high. Diagnostic flags persist until
  W1C or reset. A cancelled operation can already have had a side effect.
  Do not blindly retry FIFO and command writes.

### Interrupts and acknowledge

Bits 0–6 select console, network, timer, RTC, SD, panel and diagnostics.
UART pending is enabled RX available or overrun, or enabled TX space.
Disable TX interrupts while there is nothing to send. Timer flags,
RTC and SD completion or error, panel changes and diagnostic flags
are latched sources. Mask starts at zero. Assert RP_IRQ while any
pending bit is unmasked. Update it after every event or register change.

U199.6 drives CPU G13 low only when LIVE_IO and F_IRQ are high.
Pull IPL2# G12, IPL1# G13 and IPL0# H13 up separately with 10 kΩ
to 5 V. Active levels are 101. Levels 1 and 3–7 are unassigned.
FC 7 byte read FFFFFFF5 gives AVEC# alone and vector 26. The local
decoder handles all valid levels without an RP transaction.
IACK leaves pending bits intact. Read active, service the timer first,
drain or mask level sources and clear latched flags at the device.
Re-read until quiescent. An empty active set after IACK is harmless.
On a device bus fault raise the CPU interrupt mask before recovery.

## Pins and PIO

[RP2354B pin assignments][gpio] cover all 48 GPIOs. Directions are
relative to the RP. ESP_RX and ESP_TX name the ESP end. Use SPI0
with software chip select, UART1 and I²C1 with pull-ups to 3.3 V.
Keep RTC, ESP, card and panel signals in the 3.3 V domain. Condition
VBUS into USB_SENSE with a power-safe 3.3 V detector. GP47 cannot
take raw VBUS. Use A3 or later silicon to avoid RP2350-E9. On A2 the
workaround needs pull-downs of 8.2 kΩ or less (pp. 1359–1360), so the
47 kΩ packs on REPLY and WD (RN15–16) rule it out.
A3 and A4 both report CHIP_ID.REVISION 0x3. To distinguish them,
read the boot ROM version byte at 0x00000013 on the RP. It is
0x3 for A3 and 0x4 for A4.

| Dedicated QFN-80 pins | Connection |
| --- | --- |
| 30, 31 | 12 MHz crystal on XIN and XOUT |
| 33, 34, exposed pad | SWCLK, SWDIO and ground at debug header |
| 35 | RUN from U192.12 through 1 kΩ, JP2 to ground, R61 to ground and U201.13 sense |
| 39 | GPIO31 SIO output to [remote reset qualifier](management.md#remote-reset), idle low |
| 66, 67 | USB DM, DP each through 27 Ω, two CDC ports in firmware |
| 5, 15, 24, 29, 41, 50, 60, 76 | IOVDD at 3.3 V |
| 68, 69 | USB_OTP_VDD and QSPI_IOVDD at 3.3 V |
| 70–75 | Internal flash bus. Minimize stubs, reserve BOOTSEL access |

See the [schematic](schematic.md#programming-and-io) for the regulator,
ADC supply and bypass network. Never tie the RP reset jumper to F12.
U197.9 senses CPU RESET# and U197.8 drives PERIPH_OK. The [indicator
review](board-review.md#indicator-load-check) selects this buffered
output to feed U145.5. The routed estimate including U192, U196 and
2 pF reserve is 31.821 pF.
U192 sends P_RESET# to
GP27 and RUN. External reset and the CPU RESET instruction both
restart the peripheral. Only external initialization restores the
[local alias](local.md#power-and-external-reset). On RP restart set
READY, IRQ, ACK and reply outputs low, discard all pending software
work, reset the register image and clear both FIFOs and shift registers.
Configure directions before asserting RP_READY. Require ACK low and
P_PENDING low before joining. A local RAM test needs no READY.

[PIO program][pio] uses PIO0 SM0, GPIOBASE 0, eight of 32 instructions,
both four-word FIFOs unjoined, no DMA, no side-set and no PIO IRQ.
Leave input synchronizers enabled. Reserve one core polling from
SRAM at 144 MHz with SM divider 1. Leave three SMs and 24 instructions
in PIO0 and both other PIO blocks free. While USB is active,
RP2350-E12 requires clk_sys at least 10% faster than the 48 MHz
clk_usb. The planned 144 MHz exceeds the 52.8 MHz minimum.

1. Wait for GP26 P_PENDING. Allow seven extra cycles for data.
   Shift 26 inputs left into a cleared ISR and push one word. Bits
   7–0 are A7–0, 15–8 are write data, 23–16 are ignored, 24 is R/W,
   25 is P_OFFER. Ignore write data on reads.
2. Service one word at a time. Check both captured and current
   P_OFFER before side effects. If cancelled, record a diagnostic
   and return a dummy zero to drain the request. Return exactly one
   word per push including writes. Keep any slow work off this path.
3. Pull one word. Shift right, driving the low byte onto GP16–23.
   After four clocks raise GP28 RAW_ACK and hold it for at least four
   clocks. Wait for P_PENDING low, then clear RAW_ACK. Hold the byte
   through this sequence. A reset discards both sides of the exchange.

## Gate connections and cancellation

[Interface pins][pins] continue the local list at U189. The 3V3
packages are U189–192 and U200. VCC means 5 V. U191 buffers A0–7.
U192 buffers R/W, OFFER, PENDING and peripheral reset. U200 uses
three Schmitt pairs to condition ACK, READY and IRQ. Use individual
4.7 kΩ pull-downs on those three RP outputs and on the filtered
outputs. Bias REPLY and WD lines low with 47 kΩ each. Maintain
valid interface supplies during operation even when the RP is absent.

```text
LIVE_IO   = PERIPH_OK & F_READY
IDLE_IO   = !PENDING & !F_ACK
RD8       = RW sampled on OPEN                     U193.5
WR8       = !RD8                                    U193.6
ARMED     = IDLE_IO sampled on OPEN, clear if !LIVE_IO
OFFER     = IO_REQ & ARMED
PENDING   = set on OFFER rise, clear if !LIVE_IO or (!OFFER & F_ACK)
IO_ACK    = OFFER & F_ACK
PASS_IO   = IO_DONE | (OFFER & WR8)
BUS_OE#   = !(XFER & IO_REQ & PASS_IO)              U195.12
READ_OE#  = !(XFER & IO_REQ & RD8)                  U195.6
```

U193 captures direction before the request and holds it through
release. U189 A faces CPU D24–31, B faces WD0–7 and GP8–15.
DIR high writes A to B. On reads U190 drives only WD. Its rising
F_ACK clocks the GP16–23 reply. U189 drives the CPU only after
U144 has synchronized ACK and U171 has committed IO_DONE. Even
if the RP resets after that decision the latched byte stays valid
while the interface supply holds. Neither device drives WD during
idle. U190 can drive WD privately on an unanswered read.

The [two-buffer timing study](clock-pairs.md#acknowledgement-and-retry)
checks this path with delayed F_ACK, including replies during a retry.
Its first-stage resolution assumption still needs qualification.

The [local counter](local.md#timeout-and-response-exclusion) drops
IO_REQ on timeout. OFFER then falls, preventing a late F_ACK from
reaching the counter. U194 retains PENDING even if the PIO is
stalled. PENDING clears after both OFFER low and F_ACK high.
A new OPEN during drain samples IDLE_IO low and remains blocked
for that entire beat. Once ACK falls a later beat can rearm.
A permanently stalled peer costs 64 clocks per I/O attempt. Flash,
DRAM, local writes and refresh remain available. Reset the peer to
recover a wedged queue. There is no southbridge path to BERR#,
DSACK#, HALT# or CPU RESET# that can hold the core waiting.

## Calculations

### Electrical limits

Use 0–70 °C, 5 V ±5% and a common 3.3 V ±5% rail. The latter spans
3.135–3.465 V within the LVC switching range, USB and RP2354 flash
limits. Use TTL thresholds on the 5 V side. The RP digital levels
below use the 3.3 V table. Verify actual rail corners.

| Path | Guaranteed or allocated levels | Spare high / low |
| --- | --- | --- |
| CPU to LVC | ≥2.4 / ≤0.5 V into 2.0 / 0.8 V | 0.4 / 0.3 V |
| AS to LVC controls | ≥2.5 / ≤0.5 V into 2.0 / 0.8 V | 0.5 / 0.3 V |
| LVC output to TTL or RP | ≥2.2 / ≤0.55 V at 24 mA into 2.0 / 0.8 V | 0.2 / 0.25 V |
| RP to LVC574A | ≥2.62 / ≤0.5 V into 2.0 / 0.8 V | 0.62 / 0.3 V |
| RP to U200 | ≥2.62 / ≤0.5 V against worst switching points 2.0 / 0.6 V | 0.62 / 0.1 V |
| AHCT to LVC | ≥3.8 / ≤0.44 V at 8 mA into 2.0 / 0.8 V | 1.8 / 0.36 V |

LVC inputs accept 5.5 V. U189 specifies high-Z leakage through
5.5 V and partial power down. Keep all RP pins behind 3.3 V drivers.
U200 outputs meet AHCT thresholds at light load. Pull-downs draw
≤0.74 mA each at 3.465 V. Select 4 mA RP drive. A grounded RUN
jumper draws ≤3.47 mA from U192 with the nominal 1 kΩ resistor.
With JP2 open, R61 draws at most 3.465 V / 46.53 kΩ = 74.5 µA
on a high. The approximate 50 kΩ RUN pull-up sources about 69.3 µA
on a low. Require each direction, including GP27 and leakage, to
stay within 100 µA static when using the light-load [reset screen](management.md#calculations).
Verify RUN and the Schmitt input with the real pull-up and debugger.
Keep 5 V valid while 3.3 V drives AHCT. Follow the [power sequence](schematic.md#power-and-clock)
and verify ramp and power-off isolation on hardware.

U189 Cio is 5.5 pF typical. Allocate 6 pF. At D24 and D25 allow
20 CPU + 5 RAM transceiver + 5 disabled flash output + 10 local
logic + 6 U189 + **4 wiring and probe** = 50 pF. These are limits
to verify by extraction. OPEN rises to 45 pF. OFFER drives four
AHCT inputs and one LVC input, 40 + 5 + 5 wiring = 50 pF.
Require ≤50 pF on new logic outputs including probes. At F12
allow ≤50 pF and use the [reset pull-up](local.md#reset-calculations).
Worst ideal slope at 2 V is 686.8 Ω × 50 pF / (4.54 − 2) = 13.52 ns/V
against 20 ns/V allowed by U197. Confirm actual slew.

### Time budgets

`make southbridge` reports spare ns. Edge 0 is ACCEPT. A normal
transfer raises OPEN at 2 and IO_REQ at 5. To win at 63 the raw
local IO_ACK must meet U144 setup at 61. Edge 64 always faults a
waiting beat. Use 56 CPU periods less 11 + 9 + 10 + 5.9 for U177,
U196, U194 and U192, 12.8 for U200, 9 for U196, 5 setup and 12
wiring. Allocate 20 SM clocks for synchronization, phase, PIO and
pad latency plus 280 service clocks at 144 MHz. These cover
RX polling through TX submission including arbitration.

| Margin in ns | 16 MHz | 25 MHz |
| --- | ---: | ---: |
| Normal rearm | 127.9 | 37.9 |
| IO_ACK setup at edge 61 | 1342.0 | 82.0 |
| Direction before IO_REQ | 162.5 | 95 |
| Write sampling | 11.6 | 11.6 |
| Reply setup at U190 | 19.8 | 19.8 |
| Read setup at CPU | 34.5 | 12 |
| Release before next CPU write | 5.5 | 5.5 |

- Direction has 3T less 11 + 10 + 4. For a write, seven SM delay
  clocks allow 48.6 ns from OFFER. Allow 9 + 9 + 4.5 + 8.5 + 6
  through U196, U198, U195, U189 and routing.
- Four SM clocks allow 27.8 ns before RAW_ACK. Subtract 2 setup and
  6 skew. Hold data ≥1.5 ns after F_ACK. U190 needs 3.3 ns high
  and low and ≤7 ns clock to Q. Its data settles during ACK sync.
- From IO_DONE to valid data allow 9 + 4.5 + 8.5 + 4 plus 2 setup.
  Even immediate recognition leaves one clock to data sampling.
  On release allow 5.5 XFER + 4.5 U195 + 7.5 disable + 4 wiring
  against 27 ns to a CPU write. No firmware response controls release.
- Check normal rearm before the next OPEN. Allow 28.6 to drop IO_REQ,
  9 to OFFER, 9 + 9 + 13 to clear PENDING, 5.9 to GP26, 4 SM clocks
  to drop ACK, 12.8 through U200, 9 + 9 for IDLE_IO and 15 wiring
  plus 5 setup. Total 153.1 ns against ≥30 + (40 − 18) + 19 + 3 × 40
  = 191 ns at 25 MHz. A late drain can block another I/O beat.
  Keep RP_READY stable while issuing requests. Verify U193 setup
  and asynchronous release near reset and retry boundaries.

## Simulation

Run `python3 -m unittest discover -s tests -p test_southbridge.py -v`.
The tests connect the local pin model to the additional gates, replay
PIO steps with two synchronization cycles and a scripted service
delay, and check register access, masks, IRQ, IACK, pin mapping and
load budgets. They exercise both clocks with scratch writes and reads,
RP absence, withdrawal of READY, a stuck ACK, a stalled reply crossing
another request, external reset and RP reset after read commitment.
Successful local RAM and flash responses follow absent-device faults. A peripheral-only
reset clears the handshake without restoring the overlay. All 12
interface tests passed. The full suite also checks the generated constants
with the 68030 cross compiler and assembler.

The eight instructions also assemble with Pico SDK 2.2.0
[`pioasm`][assembler]. Reproduce with
`pioasm -o hex spec/southbridge.pio`. The output is
`279a 401a 8020 80a0 6308 e301 201a e000`.
The Python replay models settled logic and one service schedule.
It omits gate hazards, metastability, reset aperture violations, analog
effects and firmware execution. The [timed model](timing.md) includes the
boundary loads. See the [firmware](firmware.md) for the peripheral queues,
service bound and device operations.

## Bench checks — open

No measurements exist. Record board, fitted silicon and stepping,
actual clocks, rails, temperature, probe loads and capture files.
Start at 16 MHz and repeat at the qualified upper speed.

| Procedure and probe points | Pass limits |
| --- | --- |
| Ground RUN 35, then repeat unpopulated. Probe F12, G13, IO_REQ U177.19, H1, F1, G2, CE# and RAS#. Probe ID with a bus-error handler and continue in local RAM. | Vectors and RAM work, IPL inactive. No CPU-side I/O drive. Decision TC6 at edge 64, BERR# alone, then a valid local access. Refresh meets its [limits](refresh.md#bench-checks--open). |
| Alternate scratch 55/AA writes and reads with immediate RAM writes. Capture U189.1/.19, U190.1/.11, U195.12, D24/31, WD0/7, GP25/26/28, U144.17 and ACK2. | Exactly one exchange per beat. Direction stable throughout enable. IO_ACK ≥5 ns before edge 61 for normal service. Reply setup/hold ≥2/1.5 ns. CPU setup ≥2 ns. High Z within 21.5 ns of release, no overlap. |
| Stall PULL, issue another access then release the stall. Assert RUN or external reset before ACK and after IO_DONE, for both directions. Capture OFFER, PENDING, F_ACK, XFER, U189.19, RESET# and BERR#. | No stale ACK or duplicate command. Blocked requests fault by decision 64. RP-only reset after commitment preserves read data. External reset isolates the bus and restores alias. Reprobe ID after READY. |
| Raise each interrupt and simultaneous sources. Probe GP30, G12/G13/H13, FC, A3–1 and E2. Mask, acknowledge and clear sources one at a time. | Only level 2, vector 26, AVEC# alone. Line remains asserted until last enabled source clears. No RP request on IACK. |
| Sweep supplies and switch all eight data lines. Probe U189, U190, U192, U200, RUN and F12 at receivers. Include power-off sequencing and the reset jumper. | Meet voltage and load limits above, F12 ≤20 ns/V at U197, LVC245A/244A inputs ≤10 ns/V. No clamp conduction or spurious ACK. |

## Sources

- Raspberry Pi [RP2350 Datasheet, Release 9][rp], 19 November
  2026, build `f6dffdf503a8`. All references use printed pages.
  QFN-80, RUN pull-up, GPIO functions and stacked flash, pp. 13–19,
  540–541 and 1327–1328. Pin tables 1674–1679, pp. 1332–1335.
  PIO resources, instructions and synchronizers, pp. 791–794, 797,
  804–808, 813 and 822–824. Digital IO and power tables 1683 and
  1688, pp. 1336–1337 and 1340–1341. Steppings and RP2350-E9,
  pp. 1349–1350 and 1358–1359. USB clock and RP2350-E12, pp. 472,
  1060 and 1366–1367.
- Motorola [MC68030EC/D Rev. 1](parts.md#evidence) pp. 5–9,
  MC68030 UM [pp. 7-19, 7-36, 7-42 and 7-103–105](local.md#sources).
  See [local timing](local.md#timing-calculations) for existing paths.
- TI PDF pages below use the SN74, 3.3 V ±0.3 V or 5 V columns
  spanning 0–70 °C. Confirm part revisions before ordering.

| Parts | Pin, electrical and timing pages |
| --- | --- |
| U189 [SN74LVC245A SCAS218Y][245] | 3, 5–8 |
| U190 [SN74LVC574A SCAS301T][574] | 3–4, 6–9, 14 |
| U191–192 [SN74LVC244A SCAS414AG][244] | 3–4, 6–8, 10 |
| U193–194 [SN74AHCT74 SCLS263R][74] | 3, 5–6 |
| U195 [SN74AS10 SDAS002B][10] | 1, 4 |
| U196–197 [SN74AHCT08 SCLS237P][08] | 3, 5–6 |
| U198 [SN74AHCT32 SCLS248O][32] | 3–5 |
| U199 [SN74AHCT00 SCLS229L][00] | 3, 5–6 |
| U200 [SN74LVC14A SCAS285AC][14] | 3–4, 7–10 |

[regs]: https://github.com/thomasdstewart/leo68k/blob/main/spec/southbridge.csv
[abi]: https://github.com/thomasdstewart/leo68k/blob/main/spec/southbridge.json
[gpio]: https://github.com/thomasdstewart/leo68k/blob/main/spec/rp2354b.csv
[pio]: https://github.com/thomasdstewart/leo68k/blob/main/spec/southbridge.pio
[pins]: https://github.com/thomasdstewart/leo68k/blob/main/spec/interface.csv
[rp]: ../datasheets/rp2350-release-9.pdf
[assembler]: https://github.com/raspberrypi/pico-sdk/tree/2.2.0/tools/pioasm
[245]: https://www.ti.com/lit/ds/symlink/sn74lvc245a.pdf
[574]: https://www.ti.com/lit/ds/symlink/sn74lvc574a.pdf
[244]: https://www.ti.com/lit/ds/symlink/sn74lvc244a.pdf
[74]: https://www.ti.com/lit/ds/symlink/sn74ahct74.pdf
[10]: https://www.ti.com/lit/ds/symlink/sn74as10.pdf
[08]: https://www.ti.com/lit/ds/symlink/sn74ahct08.pdf
[32]: https://www.ti.com/lit/ds/symlink/sn74ahct32.pdf
[00]: https://www.ti.com/lit/ds/symlink/sn74ahct00.pdf
[14]: https://www.ti.com/lit/ds/symlink/sn74lvc14a.pdf
