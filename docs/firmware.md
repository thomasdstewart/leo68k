# RP2354B I/O firmware

**Step 13 · In progress.** The RP2354B image builds and the register
handlers pass simulation. The 160-cycle service budget still needs a
worst-case timing check. Physical operation is open.

## Key findings

- The linked Cortex-M33 code returns ID `4C`, ABI `01` and features `7F`.
  All 192 decoded offsets match the [Step 8 reset image](southbridge.md#register-contract).
  Scratch at `03` and diagnostic scratch at `A1` are independent.
- Core 1 polls PIO0 SM0 from SRAM. Core 0 runs USB, UART1, SPI0 and I²C1.
  An SD timeout leaves the CPU register path available. The register
  block never waits for an external device.
- The [independent boot](bringup.md) still runs with JP2 fitted.
  No firmware signal controls the 68030 clock, reset, overlay or refresh.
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
`leo_io.elf` for SWD, `leo_io.bin`, `leo_io.dis` and `instructions.csv`.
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
| USB | GP47 senses VBUS. CDC 0 carries console bytes when DTR is set. Send `?` to CDC 1 for READY, media presence and peak observed service interval in core clocks. Management traffic never enters the console. |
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

At 125 MHz one cycle is 8 ns. The [allocation](southbridge.md#time-budgets)
of 160 cycles from polling through FIFO submission gives 1,280 ns.
Including the separate 20-cycle PIO and pad allowance gives 1,440 ns.
The quoted 725.3 ns margin at 25 MHz depends on meeting that allocation.
At 115200 bit/s, 64 bytes of 8N1 traffic take about 5.56 ms on the wire.

The linked image ran on Unicorn's Cortex-M33 instruction model.
The longest sampled register handler used **76 instructions** across
reset-state reads and writes of FF. This excludes polling, the PIO
wrapper, peripheral arbitration and SRAM contention. Instruction counts
do not establish elapsed cycles. The firmware splits idle updates
between polls and uses core 1 SysTick to track the time from the previous
poll to TX submission. The management maximum can include an entire
preceding poll interval. Capture it under load and compare it with
independent pin timing before accepting either clock target.

## Simulation

Ten host tests compile the same register, serial and device C sources.
They check the reset table, holes, masks, scratch, both OFFER samples,
reset with work outstanding, FIFO overflow, underflow, wrap, IRQ
masking, timer snapshot and rollover, and panel debounce. The PIO peer
uses the C handler against the local and interface gates at both CPU
clock rates, including a reply drained during a later request. The
peer supplies the provisional 160-cycle delay.

The device fixtures exercise RTC leap dates and limits, invalid BCD,
oscillator stop and an absent RTC. The SPI fixture supplies CSD and
block packets with independently generated CRCs, rejects a wrong LBA,
and injects no card, range, data corruption, initialization and token
timeouts. Simulated USB console, management and UART exchange distinct
bytes during an SD timeout. The host tests run the two cores serially.
They omit TinyUSB enumeration, electrical timing, concurrent scheduling,
physical media and real oscillator drift. The Arm test calls linked
handlers directly and does not emulate the complete RP2354B.

## Bench checks — open

Start at 16 MHz. Repeat at the upper target only after all clock and
timing limits pass. Record board, chip stepping, binary checksum, clock,
load, probe skew and captures. No measurements exist.

| Procedure and probes | Pass limits |
| --- | --- |
| Fit JP2 and repeat [core bring-up](bringup.md#bench-checks--open). Remove JP2 with power off. Use J3 SWD, then capture TP106, TP109/110, GP28 and TP10 through reset. | Independent RAM success with JP2. On restart READY stays low until the handshake is idle. RP reset alone never asserts CPU RESET# or restores the overlay. |
| From a bus fixture alternate scratch 55/AA, stream both FIFOs, read SD and trigger all IRQs. Probe GP25/26/28, TP99/100, U144.17, TP33–35 and TP111. Read CDC 1 service maximum. | Correct ID and data, one reply per accepted byte, service ≤160 clocks including polling. IO_ACK stable ≥5 ns before edge 61. No spurious BERR or stale completion. Verify [all interface limits](southbridge.md#bench-checks--open). |
| Attach USB at J4 and loop UART1 TX to RX with the radio disconnected. Run full queues, issue `?`, unplug USB and trigger simultaneous timer and panel events. Observe GP30, GP36/37, GP40–43 and GP47. | Exact byte order, isolated management, correct sticky overrun, no back-power. With J8 open PANEL_IN reads 00. Ground pins 1 and 2 separately for 01 and 02 after eight samples. Only level 2, vector 26, IRQ releases after all enabled sources clear. |
| Probe GP38/39 at J7 and GP32–35/44 at J5. Set and fetch a known UTC time. Read a known sector, then remove media, suppress a response and reset in flight. | RTC within one second on immediate readback. All 512 bytes match. Error only on failed commands, bounded waits as above, no stale data after reset. Repeat the independent boot test. |

## Sources and open checks

- [RP2350 Release 9 and interface references](southbridge.md#sources),
  printed pp. 13–19, 165–166 (SysTick), 540–541 (GPIO), 791–794,
  797, 804–808 and 822–824 (PIO), 1327–1328 (stacked flash),
  1358–1359 and 1366–1367 (errata).
- [Pico SDK 2.2.0](https://github.com/raspberrypi/pico-sdk/tree/2.2.0)
  and [TinyUSB at the SDK revision](https://github.com/hathach/tinyusb/tree/86ad6e56c1700e85f1c5678607a762cfe3aa2f47).
- The [DS3231 register tables](https://www.analog.com/media/en/technical-documentation/data-sheets/DS3231.pdf)
  and [SD Physical Layer Simplified Specification](https://www.sdcard.org/downloads/pls/)
  need page-level verification. The protocol assumptions above remain
  provisional pending access to both sources.
