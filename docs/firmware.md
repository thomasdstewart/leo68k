# RP2354B I/O firmware

**Step 13 · Service timing checked in the linked-image model.** The
RP2354B image builds and the register handlers pass simulation.
The physical timing and peripheral checks remain open.

## Key findings

- The base model gives **222 cycles at 144 MHz**. Two additional waits
  per memory instruction use all 280 allocated cycles. Three waits
  exceed the allocation and miss the 25 MHz ACK deadline. Qualify
  arbitration and memory timing before release.
- The linked Cortex-M33 code returns ID `4C`, ABI `01` and features `7F`.
  All 192 decoded offsets match the [Step 8 reset image](southbridge.md#register-contract).
  Scratch at `03` and diagnostic scratch at `A1` are independent.
- Core 1 polls PIO0 SM0 from SRAM. Core 0 runs USB, UART1, SPI0 and I²C1.
  An SD timeout leaves the CPU register path available. The register
  block never waits for an external device.
- The [independent boot](bringup.md) still runs with JP2 fitted.
  The 68030 clock, overlay and refresh run independently. Only the
  [qualified management command](management.md#remote-reset) with JP3 fitted can request a board reset from U4.
  The [monitor heartbeat](board-review.md#monitor-heartbeat) belongs to the
  68030 monitor. Keep the local LED and startup independent of RP service.
- The card driver reads SDHC and SDXC blocks in SPI mode. Standard
  capacity byte addressing is unsupported. Writes and flush return
  protocol error until Step 17.

## Build and check

Install the [hardware tools](../hardware/README.md#local-checks). For
the cross-build add the following Debian 13 packages as administrator.

```sh
apt-get install --no-install-recommends git cmake ninja-build g++ gcc-arm-none-eabi libnewlib-arm-none-eabi libnewlib-dev libstdc++-arm-none-eabi-dev
```

Run from the project root.

```sh
make firmware-test
make pico-sdk firmware
make bringup
```

The SDK target checks out Pico SDK 2.2.0 at
`a1438dff1d38bd9c65dbd693f0e5db4b9ae91779` under `build/pico/sdk`
and initializes its TinyUSB submodule. For an existing checkout set
`PICO_SDK_PATH` and run `make firmware`. The custom board selects
the B package, Arm secure target, 12 MHz crystal and 2 MiB internal
flash. Use A3 or later silicon. The build uses the generated register
header and assembles the same eight instructions as Step 8.

The review artifact under `build/review/firmware/` includes
`leo_io.elf` for SWD, `leo_io.bin`, `leo_io.dis`, `instructions.csv`, `service.csv`
and `contention.csv`.
This build omits picotool and UF2 generation. Use the ELF only on a
qualified target. The USB identifiers `CAFE:4001` are for development.
Obtain an allocated pair before distribution.

## Operation and assumptions

Follow the [register contract](southbridge.md#register-contract) for all
offsets and masks. U4 RUN resets both cores. Reinitialize the register
image and queues with READY low. After PENDING and RAW_ACK go low and
GP27 goes high, enable the state machine, then assert READY. A request
with either OFFER sample low drains with a zero reply and diagnostic
bit 3 set. A cancellation after commitment can leave a side effect.
Reconcile FIFO and command state before retrying.

| Interface | Firmware choices |
| --- | --- |
| USB | GP47 senses VBUS. CDC 0 carries console bytes when DTR is set. Send `?` to CDC 1 for READY, media presence and peak observed service interval in core clocks. Send `RESET 68030` and LF on CDC 1 with DTR asserted and JP3 fitted for a board restart. [FLASH 68030](management.md#rom-update) takes exclusive control of the console FIFOs on CDC 1 until hardware restart. Close CDC 0 first. Console status bit 4 indicates the live service link. |
| UART1 | GP36 TX and GP37 RX use 115200 bit/s, 8N1. GP45 enables the ESP. Link indicates a received byte within 30 seconds. PPP peer detection belongs to Step 18. |
| Interrupts | Level 2, active while any enabled source is pending. Mask starts at zero. Local IACK returns vector 26. Clear or mask individual sources. |
| Timer and panel | A 1 ms software tick drives one-shot or periodic expiration and eight-sample switch debounce. The most significant byte snapshots the wrapping tick count. J8 switches pull low when pressed and read as set bits in PANEL_IN. Lamps reflect the low two output bits. |
| RTC | DS3231 at `68` hex, 400 kHz, 1 ms timeout per I²C transfer. Fetch checks oscillator stop, BCD, date and 12/24-hour mode. Set writes UTC in 24-hour mode for 2000–2099 and clears oscillator stop. |
| SD | Active-low detect GP44. Start at 400 kHz, request high capacity with CMD8/ACMD41, check OCR and CSD v2, then use 10 MHz nominal SPI. Allow 1 second for initialization and 100 ms per data token. CMD17 returns 512 bytes only after CRC16 passes. |

The two serial ports each have 64-byte RX and TX rings. One core
publishes bytes before advancing each producer index. The other consumes
in order. RTC and SD each have one outstanding command. The bus core
snapshots arguments, publishes a request, then accepts results only
after the worker publishes completion. The two devices share a worker,
so a pending RTC operation can wait behind card initialization.
SD polling services serial traffic. No RTOS or DMA is assumed.

## Calculations and timing limits

The 68030 has 56 periods from request to the last ACK setup edge.
At 25 MHz this gives 2,240 ns. Subtract 74.7 ns for logic, wiring
and setup per the [interface calculation](southbridge.md#time-budgets).
At 144 MHz the remaining 2,165.3 ns fits 311 whole RP clocks.
Reserve 20 for PIO, synchronization and pads. The new 280-cycle service
allocation uses 1,944.4 ns, leaving 82.0 ns after all allowances.
At 16 MHz the margin rises to 1,342.0 ns. A 100 ppm slow RP clock
would consume another 0.21 ns. Confirm actual clocks before release.

### Linked service paths

`make firmware` walks the linked Thumb disassembly between the
`bus_poll` and `bus_tx` labels and saves the longest paths with
individual cycle charges in `service.csv`. It follows calls and returns,
takes the more expensive branch at each fork and charges all predicated
slots. This includes infeasible combinations. Unexpected instructions,
indirect branches, loops inside a path and fetches outside SRAM fail
the build. Jump tables are disabled for this code.

| Path | Modeled maximum cycles |
| --- | ---: |
| Empty poll through the next poll, including one background operation | 99 |
| FIFO submission through the next poll, including IRQ and peak accounting | 93 |
| Poll with a request through the TX FIFO store | 123 |

The four-phase handshake allows one outstanding word. The worst arrival
just misses a poll or follows the previous reply. Take the larger of
99 and 93, then add 123, giving 222. Core 1 interleaves FIFO
checks with seven background phases for RX/TX state on each port,
RTC, SD, link and overrun on each port, and media detection.
Timer, panel and IRQ updates also run in separate polls. The bus
core records timer, panel, SD and RTC interrupt bits at the source.
Clearing the last event or starting a new job clears its bit. Serial
and diagnostic causes are evaluated when read. Each queue operation
uses one snapshot of its producer and consumer indices.

Core 1 uses local SysTick for both 1 ms scheduling and
peak interval reporting, avoiding APB waits. A full wrap takes about
116.5 ms. Core 1 masks normal interrupts and receives exclusive high
bus priority before READY. Core 0 and USB retain low priority. No
debugger traffic, DMA, NMI, faults, clock changes or flash fetches
on the service path are assumed.

The cycle model charges one for simple instructions, three for single
loads, stores, acquire/release, GPIO coprocessor operations, MUL and MLA,
four for doubleword transfers and taken branches, and one for untaken
branches. Register lists cost two plus the register count, with three
extra for a PC reload. The memory charges assume zero-wait AHB and
include a slot for a fetch/data conflict on ordinary transfers. These
are engineering allowances. The RP datasheet specifies bus arbitration
but does not guarantee all M33 pipeline costs. The result is conditional
on these costs, SRAM residency and the clock assumptions. Check actual
FIFO and pin latency under simultaneous USB, SD, timer and UART load.
At 115200 bit/s a 64-byte 8N1 queue covers about 5.56 ms.

### Contention sensitivity

`contention.csv` recomputes the longest paths with extra cycles
on each memory instruction, including PUSH and POP. Each row charges
per instruction, including one charge per multiple transfer. Add
(280 − cycles) / 144 MHz to the ACK margin at allocation. The required
5 ns setup is already deducted.

| Added waits | Service cycles | Spare cycles | ACK spare at 16 MHz, ns | ACK spare at 25 MHz, ns |
| ---: | ---: | ---: | ---: | ---: |
| 0 | 222 | 58 | 1744.74 | 484.74 |
| 1 | 250 | 30 | 1550.30 | 290.30 |
| 2 | 280 | 0 | 1341.97 | 81.97 |
| 3 | 310 | −30 | 1133.63 | −126.37 |

These values use Arm GNU 14.2.1 with the bus loop compiled at `-O1`.
The candidate check requires the first three rows to meet both limits.
The last row demonstrates a failure boundary. Actual fetch stalls,
arbitration and peripheral waits are unbounded by this experiment.
Recheck after any compiler, SDK, optimisation or source change.

## Simulation

Thirteen host tests compile the same register, serial and device C sources.
They check the reset table, holes, masks, scratch, both OFFER samples,
reset with work outstanding, FIFO overflow, underflow, wrap, IRQ
masking, timer snapshot and rollover, and panel debounce. The PIO peer
uses the C handler against the local and interface gates at both CPU
clock rates, including a reply drained during a later request. The
peer supplies the full 280-cycle delay. The separate Unicorn instruction
check sampled up to 57 instructions in a handler. It omits elapsed time.

The device fixtures exercise RTC leap dates and limits, invalid BCD,
oscillator stop and an absent RTC. The SPI fixture supplies CSD and
block packets with independently generated CRCs, rejects a wrong LBA,
and injects no card, range, data corruption, initialization and token
timeouts. Simulated USB console, management and UART exchange distinct
bytes during an SD timeout. A threaded host
test holds the SPI token pending during 128 bus iterations for each
of 64 blocks. It checks scratch data, busy state, concurrent timer
and panel interrupts, absent RTC, both serial streams and every byte
of each 512-byte read. Separate tests check interrupt lifetime and all
256 eight-sample patterns on one switch while the other settles.
The fixtures omit TinyUSB enumeration, electrical timing, physical
media, real arbitration and oscillator drift. The Arm test calls linked
handlers directly and does not emulate the complete RP2354B.

## Bench checks — open

Start at 16 MHz. Repeat at the upper target only after all clock and
timing limits pass. Record board, chip stepping, binary checksum, clock,
load, probe skew and captures. No measurements exist.

| Procedure and probes | Pass limits |
| --- | --- |
| Fit JP2 and repeat [core bring-up](bringup.md#bench-checks--open). Remove JP2 with power off. Use J3 SWD, then capture TP106, TP109/110, GP28 and TP10 through reset. | Independent RAM success with JP2. On restart READY stays low until the handshake is idle. RP reset alone never asserts CPU RESET# or restores the overlay. |
| From a bus fixture alternate scratch 55/AA, stream both FIFOs, read SD and trigger all IRQs. Probe GP25/26/28, TP99/100, U144.17, TP33–35 and TP111. Read CDC 1 service maximum. | Correct ID and data, one reply per accepted byte, service ≤280 clocks including polling. IO_ACK stable ≥5 ns before edge 61. No spurious BERR or stale completion. Verify [all interface limits](southbridge.md#bench-checks--open). |
| Attach USB at J4 and loop UART1 TX to RX with the radio disconnected. Run full queues, issue `?`, unplug USB and trigger simultaneous timer and panel events. Observe GP30, GP36/37, GP40–43 and GP47. | Exact byte order, isolated management, correct sticky overrun, no back-power. With J8 open PANEL_IN reads 00. Ground pins 1 and 2 separately for 01 and 02 after eight samples. Only level 2, vector 26, IRQ releases after all enabled sources clear. |
| Probe GP38/39 at J7 and GP32–35/44 at J5. Set and fetch a known UTC time. Read a known sector, then remove media, suppress a response and reset in flight. | RTC within one second on immediate readback. All 512 bytes match. Error only on failed commands, bounded waits as above, no stale data after reset. Repeat the independent boot test. |

## Sources and open checks

- [RP2350 Release 9 and interface references](southbridge.md#sources),
  printed pp. 13–19, 22–24 (AHB and core priority), 165–166 (SysTick), 540–541 (GPIO), 791–794,
  797, 804–808 and 822–824 (PIO), 1171 (priority ACK), 1327–1328 (stacked flash),
  1358–1359 and 1366–1367 (errata).
- [Pico SDK 2.2.0](https://github.com/raspberrypi/pico-sdk/tree/2.2.0)
  and [TinyUSB at the SDK revision](https://github.com/hathach/tinyusb/tree/86ad6e56c1700e85f1c5678607a762cfe3aa2f47).
- [Maxim DS3231, 19-5170 Rev 10](../datasheets/ds3231.pdf), pp. 11–12
  (Fig. 1, BCD and timekeeping), 14 (oscillator stop, bit 7 of 0Fh)
  and 16–17 (seven-bit address 1101000 and register transfers).
  UTC and the 2000–2099 range are firmware conventions.
- The [SD Physical Layer Simplified Specification](https://www.sdcard.org/downloads/pls/)
  v9.10 requires agreement to the SD Association download terms.
  Page-level verification remains open for an authorised copy.
  Verify SPI initialization, addressing, CRC and timeouts for the read path.
  Step 17 must also cover write completion and flush. Keep SD protocol
  assumptions provisional until checked.
