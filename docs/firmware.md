# RP2354B I/O firmware

**Service timing checked in the linked-image model.** The
RP2354B image builds and the register handlers pass simulation.
The physical timing and peripheral checks remain open.

## Key findings

- The base model gives **201 cycles at 144 MHz**. Three additional
  waits per memory instruction use 279 of 280 cycles. One cycle is
  about 6.94 ns. Qualify actual arbitration and timing before release.
- The linked Cortex-M33 code returns ID `4C`, ABI `01` and features `7F`.
  All 192 decoded offsets match the [register contract's reset image](southbridge.md#register-contract).
  Scratch at `03` and diagnostic scratch at `A1` are independent.
- Core 1 polls PIO0 SM0 from SRAM. Core 0 runs USB, UART1, SPI0 and I²C1.
  An SD timeout leaves the CPU register path available. The register
  block never waits for an external device.
- The [independent boot](bringup.md) still runs with JP2 fitted.
  The 68030 clock, overlay and refresh run independently. Only the
  [qualified management command](management.md#remote-reset) with JP3 fitted can request a board reset from U4.
  The [monitor heartbeat](board-review.md#monitor-heartbeat) belongs to the
  68030 monitor. Keep the local LED and startup independent of RP service.
- The SDHC/SDXC SPI driver reads sectors, writes a bounded root
  volume and supports [verified USB updates](management.md#sd-upload).
  Standard capacity byte addressing is unsupported.

## Build and check

Install the [hardware tools](../hardware/README.md#local-checks). For
the cross-build add the following Debian 13 packages as administrator.

```sh
apt-get install --no-install-recommends git cmake ninja-build g++ gcc-arm-none-eabi libnewlib-arm-none-eabi libnewlib-dev libstdc++-arm-none-eabi-dev
```

Run from the project root.

```sh
make firmware-test sd-test
make pico-sdk firmware
make bringup
```

The SDK target checks out Pico SDK 2.2.0 at
`a1438dff1d38bd9c65dbd693f0e5db4b9ae91779` under `build/pico/sdk`
and initializes its TinyUSB submodule. For an existing checkout set
`PICO_SDK_PATH` and run `make firmware`. The custom board selects
the B package, Arm secure target, 12 MHz crystal and 2 MiB internal
flash. Use A3 or later silicon. The build uses the generated register
header and assembles the eight instructions of the [PIO program](southbridge.md#pins-and-pio).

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
| UART1 | GP36 TX and GP37 RX use 115200 bit/s, 8N1. GP45 enables the ESP. Link indicates a received byte within 30 seconds. [NetBSD PPP](network.md) checks the peer separately with LCP echoes every 3 s and a three-miss limit. |
| Interrupts | Level 2, active while any enabled source is pending. Mask starts at zero. Local IACK returns vector 26. Clear or mask individual sources. |
| Timer and panel | A 1 ms software tick drives one-shot or periodic expiration and eight-sample switch debounce. The most significant byte snapshots the wrapping tick count. J8 switches pull low when pressed and read as set bits in PANEL_IN. Lamps reflect the low two output bits. |
| RTC | DS3231 at `68` hex, 400 kHz, 1 ms timeout per I²C transfer. Fetch checks oscillator stop, BCD, date and 12/24-hour mode. Set writes UTC in 24-hour mode for 2000–2099 and clears oscillator stop. |
| SD | Active-low detect GP44. Start at 400 kHz, request high capacity with CMD8/ACMD41, enable CRC with CMD59, check CMD58 OCR and CSD v2, then use 10 MHz nominal SPI. Allow 1 second for initialization and 100 ms per data token. CMD17 returns 512 bytes only after CRC16 passes. GP44 rising edges latch removal even across a rapid swap. |

The two serial ports each have 64-byte RX and TX rings. One core
publishes bytes before advancing each producer index. The other consumes
in order. RTC and SD each have one outstanding command. The bus core
freezes the SD LBA and staging buffer, publishes a request, then accepts results only
after the worker publishes completion. The two devices share a worker,
so a pending RTC operation can wait behind card initialization.
SD polling services serial traffic. No RTOS or DMA is assumed.

CMD24 sends a single 512-byte data packet with CRC16. Require an
accepted token (low five bits 05), clock through programming busy
(500 ms limit) and check both CMD13 status bytes for zero. Explicit
flush repeats the ready and status checks. This is the completion
boundary for this SPI implementation. It cannot guarantee that the
card controller preserves unrelated sectors during a power failure.
Treat uncertain write or flush completion as unavailable until removal
or restart. A mounted root remains locked through media changes.
Core 0 has a 4 KiB stack and core 1 has 2 KiB. Check stack high-water
marks during simultaneous USB, hashing and SPI tests on hardware.

## Calculations and timing limits

The 68030 has 56 periods from request to the last ACK setup edge.
At 25 MHz this gives 2,240 ns. Subtract 74.7 ns for logic, wiring
and setup per the [interface calculation](southbridge.md#time-budgets).
At 144 MHz the remaining 2,165.3 ns fits 311 whole RP clocks.
Reserve 20 for PIO, synchronization and pads. The 280-cycle service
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
| Empty poll through the next poll, including one background operation | 85 |
| FIFO submission through the next poll, including IRQ and peak accounting | 86 |
| Poll with a request through the TX FIFO store | 115 |

The four-phase handshake allows one outstanding word. The worst arrival
just misses a poll or follows the previous reply. Take the larger of
85 and 86, then add 115, giving 201. Core 1 interleaves FIFO
checks with seven background phases for RX/TX state on each port,
RTC, SD, link and overrun on each port, and media detection.
Timer, panel and IRQ updates also run in separate polls. The bus
core records timer, panel, SD and RTC interrupt bits at the source.
Clearing the last event or starting a new job clears its bit. Serial
and diagnostic causes are evaluated when read. Each queue operation
uses one snapshot of its producer and consumer indices.

The loop stages the tick check once per idle sweep, then runs the timer and
panel on successive empty polls when due. It still updates IRQ after TX.
The poll boundary is at the RX status read. Both return paths include
the next timestamp sample. Serial IRQ evaluation uses one snapshot of
the four bus-owned bytes. Branch hints favour SD transfers, but the
analyser still walks both outcomes. Check timer progress under sustained
I/O as well as the largest gap between polls.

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
| 0 | 201 | 79 | 1890.58 | 630.58 |
| 1 | 227 | 53 | 1710.02 | 450.02 |
| 2 | 253 | 27 | 1529.47 | 269.47 |
| 3 | 279 | 1 | 1348.91 | 88.91 |

These values use Arm GNU 14.2.1 with the bus loop compiled at `-O1`.
The candidate check requires all four rows to meet both limits.
The separate `arbitration.csv` counts waits **per data transfer**.
Doublewords cost two charges and register lists one per register.
At zero through four added waits the linked bounds are 201, 231,
261, 291 and 322 cycles. Two pass with 19 spare. Three fail by 11.

**Arbitration bound.** [RP2350 Release 9](../datasheets/rp2350-release-9.pdf)
pp. 22–24 §§2.1.1 and 2.1.4 give zero additional cycles from
lower-priority masters on zero-wait subordinates and describe
zero-wait AHB5 accesses. Core 1 has sole high priority. Both its
instruction and data ports share that priority. They can contend
with each other at an SRAM bank. Round-robin arbitration with one
other high-priority port adds at most one grant per simultaneous
single-beat conflict. Instructions execute from SRAM. The only
shared peripheral in the loop is PIO0 on fast AHB5, with nonempty
RX and a reserved TX slot. GPIO is local, SysTick is on the private
bus, and there is no APB access. USB cannot take priority over
PIO. Do not extend the argument to stalled targets, DMA, debugging
or flash. The per-transfer experiment adds waits even for traffic
that cannot see the shared SRAM conflict.

Core 1 now rereads BUS_PRIORITY and BUS_PRIORITY_ACK (p. 1171)
before enabling PIO. A mismatch leaves READY low. This bounds the
specified arbitration mechanism only. Fetch timing, pipeline and
peripheral assumptions still need the [loaded test](#bench-checks--open).
Recheck after any compiler, SDK, optimisation or source change.

## Simulation

Seventeen host tests compile the same register, serial and device C sources.
They check the reset table, holes, masks, scratch, both OFFER samples,
reset with work outstanding, FIFO overflow, underflow, wrap, IRQ
masking, timer snapshot and rollover, and panel debounce. The PIO peer
uses the C handler against the local and interface gates at both CPU
clock rates, including a reply drained during a later request. The
peer supplies the full 280-cycle delay. The separate Unicorn instruction
check sampled up to 49 instructions in a handler. It omits elapsed time.

The [SD tests](management.md#interrupted-uploads-and-rom-changes)
exercise ownership, write completion and publication failures. See the
[separate two-boot test](netbsd.md#persistent-sd-root) for file persistence.

The device fixtures exercise RTC leap dates and limits, invalid BCD,
oscillator stop and an absent RTC. The SPI fixture supplies CSD and
block packets with independently generated CRCs, verifies command
CRC7 by polynomial division, rejects missing CRC support, each missing
required OCR bit and a wrong LBA,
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

## SD protocol cross-check

The driver supports SPI-mode block-addressed SDHC/SDXC only. Cross-checks
against the Linux v6.12 implementation cover these decisions.

- [CMD8 and ACMD41](https://github.com/torvalds/linux/blob/v6.12/drivers/mmc/core/sd_ops.c#L162-L226)
  request high capacity after checking the echo. Require CMD59(1) and
  [CMD58](https://github.com/torvalds/linux/blob/v6.12/drivers/mmc/core/mmc_ops.c#L400-L427)
  power-up and capacity bits. Require both [voltage ranges](https://github.com/torvalds/linux/blob/v6.12/include/linux/mmc/host.h#L328-L329)
  spanning 3.2–3.4 V. [CSD v2](https://github.com/torvalds/linux/blob/v6.12/drivers/mmc/core/sd.c#L106-L181)
  gives (C_SIZE + 1) × 1024 sectors. Reject out-of-range CMD17 and
  CMD24 before issuing them, including from management.
- Send [CRC7](https://github.com/torvalds/linux/blob/v6.12/drivers/mmc/host/mmc_spi.c#L412-L427)
  on the whole command and address. Check [tokens, CRC16 and programming busy](https://github.com/torvalds/linux/blob/v6.12/drivers/mmc/host/mmc_spi.c#L580-L700).
  Require the accepted response and both [R2 status bytes](https://github.com/torvalds/linux/blob/v6.12/drivers/mmc/host/mmc_spi.c#L193-L209)
  clear on CMD13. Busy release and clean status cannot promise
  persistence through abrupt power loss. Keep readback and the
  [two-record update protocol](management.md#interrupted-uploads-and-rom-changes).
- Our 100 ms read timeout matches the [SPI floor](https://github.com/torvalds/linux/blob/v6.12/drivers/mmc/core/core.c#L729-L744).
  Linux allows at least 1 s for writes and records a 900 ms case.
  Our 500 ms bound deliberately rejects slow cards. Treat a timed-out
  write as uncertain and recheck media before retry.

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
  Confirm the implementation cross-check above against that edition
  before claiming standards compliance.
  The pinned [NetBSD command definitions](https://github.com/NetBSD/src/blob/a0acf24867f7aeb40fc1e1a21ec57e93d85067fd/sys/dev/sdmmc/sdmmcreg.h#L32-L42)
  and [SPI status definitions](https://github.com/NetBSD/src/blob/a0acf24867f7aeb40fc1e1a21ec57e93d85067fd/sys/dev/sdmmc/sdmmcreg.h#L199)
  provide a cross-check.
- [RP2350 release 9](../datasheets/rp2350-release-9.pdf), p. 627,
  table 795 gives the GP44 rising-edge latch at INTR5 bit 19. The
  worker clears that event only after observing absence or at startup.
