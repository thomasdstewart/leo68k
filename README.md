<img src="docs/leo68k.svg" alt="leo68k logo" width="120" align="right">

# leo68k

leo68k is a homebrew Motorola 68030 computer for NetBSD. Standard 74-series logic controls the memory bus. A separate microcontroller handles I/O. The board has a serial console and no video hardware.

**First test** — Hold the RP2354B southbridge in reset. The 68030 must still fetch its reset vectors, test all 32 MiB of DRAM and run code from RAM. A local LED shows the result. Run `make bringup` to exercise the [test ROM](docs/rom.md) against the [board models](docs/bringup.md) without hardware.

**Fabrication on hold.** Read the [JLCPCB review and release checklist](docs/fabrication.md) before ordering. The socket, power, signal integrity and sourcing reviews remain open.

The [build plan](PLAN.md) records completed design work for Steps 1–14 and
the actions each step left open. The [design record](docs/README.md) links
the calculations, simulations and unmeasured bench checks. NetBSD and
networking are pending.

**Next board revision.** [Step 14A](docs/board-review.md) selects 5V,
RESET and HALT beside LED1 without moving the logic. The buffered design
passes the load model. [Step 14B](docs/mechanical.md) replaces the trial sockets. Revision B still
has LED1 only. The [Step 14C parts review](docs/qualification.md) covers
sourcing and flags regulator and reset limits. Step 14D addresses power
and implements the indicators. The monitor heartbeat follows in 14E.

## Design choices

- Use the MC68030 for its on-chip MMU. The 68000 and 68EC030 lack an MMU. A 68020 would need a separate 68851.
- Start with an RC25 at 16 MHz. Aim for 25 MHz. The RC25 covers both nominal speeds. Allow for tolerance and jitter so no cycle is shorter than 40 ns. The RC33, RC40 and RC50 have higher minimum clocks. Omit the FPU on the first board.
- Build the northbridge from standard 74-series parts. No FPGA, CPLD or GAL. Each control signal can be traced on the schematic and probed on the board.
- Keep the CPU clock, reset circuit, flash and DRAM refresh independent of the southbridge.
- Revision B uses four layers on a 200 × 135 mm board. Plan for double-sided SMT assembly.

## Architecture

```mermaid
flowchart TB
  subgraph core["5 V computer"]
    osc["Clock and reset"] --> cpu["MC68030RC25"]
    osc --> nb["74-series northbridge"]
    cpu <--> bus["68030 bus"]
    bus <-->|32 bits| ram["32 MiB FPM SIMM"]
    bus <-->|8 bits| rom["Boot flash"]
    bus <--> nb
    ref["Refresh timer"] --> nb
    nb -->|Address and strobes| ram
    nb -->|Select| rom
    nb --> led["Status LED"]
  end
  bus <-->|8 bits| io["Bus buffers"]
  nb <-->|Select and acknowledge| io
  subgraph devices["3.3 V peripherals"]
    rp["RP2354B"]
    rp <-->|USB| usb["Console and management"]
    rp <--> sd["microSD"]
    rp <-->|UART| wifi["ESP32-C3 Wi-Fi"]
    rp <-->|I²C| rtc["DS3231 RTC"]
  end
  io <--> rp
```

## Parts estimate

| Qty | Part | Name | Function |
| ---: | --- | --- | --- |
| 1 | [MC68030RC25][cpu] | Motorola 68030 32-bit microprocessor with on-chip MMU, 25 MHz | CPU and MMU |
| 1 | [Micron MT16D832M-6][simm] | Tin/lead 72-pin FPM SIMM for J2 | 72-pin, 5 V, 8M × 32, 60 ns FPM DRAM |
| 128 | Mill-Max 1001-0-15-15-32-14-04-0 | Individual U1 contacts | Require spacer and engagement check |
| 1 each | TE 5822021-4 and Connfly DS1009-32AT1WX-0A2 | Memory and flash sockets | Removable SIMM and boot flash |
| 1 | [SST39SF040][rom] or equivalent | 4 Mbit (512 KiB) parallel NOR flash | 512 KiB parallel flash, 8-bit port |
| 1 each | Oscillator and TPS389001 supervisor | Crystal clock oscillator and voltage supervisor with reset output | Clock, power-on reset and halt |
| 8 + 2 | [74AHCT157][mux] and 74ACT244 | Quad 2-input multiplexer; octal buffer/line driver (3-state) | Address, byte mask, sequencer feedback and address/WE buffers |
| 3 + 1 | 74AHCT273 and 74F74 | High-speed CMOS octal D-type flip-flop with master reset (positive-edge triggered); dual D-type flip-flop with set and reset | DRAM sequencing, captured controls and termination |
| 4 + 8 | 74AHCT245 and AHCT, F08 and AS32 gates | Octal bus transceiver (3-state); quad 2-input AND and OR gates | DRAM data, strobes, direction and handshake |
| 5 + 2 + 16 | 74F521, 74F161A and F gates | 8-bit identity comparator; 4-bit synchronous binary counter; fast logic gates | Local address decode and timeout |
| 1 | 74F112 | Dual negative-edge-triggered JK flip-flop | Falling-edge release of local clears |
| 4 + 2 + 5 | 74AHCT273, 74ABT273, AHCT gates and 541 | Octal D-type flip-flop with master reset; AHCT logic gates; octal buffer (3-state) | Local sequencing, latch and flash isolation |
| 9 + 1 | AS gates and 74LS07 | Advanced Schottky logic gates; hex open-collector buffer | Local control, open-collector reset and LED |
| 2 + 2 | 74F161A and 74F30 | 4-bit synchronous binary counter; 8-input NAND gate | Refresh divider and slot decode |
| 3 + 3 | 74AHCT164 and 74AHCT273 | 8-bit serial-in parallel-out shift register; octal D-type flip-flop with master reset | Power-up, refresh sequencing and grants |
| 2 + 3 + 1 | 74AHCT04, 74AHCT08 and 74AHCT32 | Hex inverter; quad 2-input AND gate; quad 2-input OR gate | Refresh strobes and arbitration |
| 1 + 1 + 2 + 1 | 74LVC245A, 74LVC574A, 74LVC244A and 74LVC14A | Octal bus transceiver, octal D-type flip-flop, octal buffer and hex Schmitt-trigger inverter | Data, reply latch and control at 3.3 V |
| 2 + 4 + 1 | 74AHCT74, AHCT gates and 74AS10 | Dual D-type flip-flop, AHCT logic gates and triple 3-input NAND gate | Direction, request tracking, output enables and interrupt |
| 1 | [RP2354B][rp] | Raspberry Pi dual-core microcontroller with stacked flash | I/O controller with 2 MiB of flash |
| 1 each | microSD socket, ESP32-C3, [DS3231][rtc] | microSD card connector; RISC-V Wi-Fi/Bluetooth LE SoC; temperature-compensated RTC | Disk, Wi-Fi and time of day |

The [normal DRAM controller](docs/dram.md) uses 26 logic packages and [refresh and arbitration](docs/refresh.md) add 16. The [local bus](docs/local.md) adds 45 for a total of 87 before clock distribution and peripheral interfacing. Run `make timing` to reproduce the [timed bus checks](docs/timing.md) at 16 and 25 MHz.

## Physical address map

See the [bus specification](docs/bus.md) for reset, cache, interrupt and timeout rules. Run `make map` to generate C and assembly constants from `spec/map.json` and the [southbridge specification](docs/southbridge.md).

All ranges are hexadecimal and inclusive. The 8-bit ports use D31–D24. Mark I/O as non-cacheable.

| Start | End | Use |
| --- | --- | --- |
| `00000000` | `01FFFFFF` | 32 MiB DRAM after reset overlay clears |
| `02000000` | `03FFFFFF` | Reserved for another 32 MiB |
| `10000000` | `1FFFFFFF` | Expansion |
| `D0000000` | `D0000000` | Local latch for overlay and LED |
| `E0000000` | `EFFFFFFF` | Southbridge window. Use the first 256 bytes |
| `F0000000` | `FFFFFFFF` | ROM window. Map flash at `F0000000–F007FFFF` |

At reset, flash also appears at `00000000–0007FFFF`. The CPU reads the initial stack pointer at `0` and the program counter at `4`. Start in high ROM. Clear the overlay before using low RAM. Keep the stack idle until DRAM is ready.

Run `make local` to trace the two reset vectors, the first high ROM prefetch, overlay removal and external reset.

The northbridge drives `DSACK1:0` low for 32-bit DRAM. For 8-bit ports, it drives only `DSACK0` low. It ends unmapped or stalled transfers with `BERR`. An absent southbridge must never block the CPU.

### Southbridge register offsets from `E0000000`

The [southbridge](docs/southbridge.md) adds 12 interface packages. It uses a shared level 2 interrupt and one PIO state machine. Run `make southbridge` for interface timing budgets.

| Offset | Function | Offset | Function |
| --- | --- | --- | --- |
| `00–0F` | ID and configuration | `50–5F` | RTC |
| `10–1F` | Console UART | `60–7F` | SD block controller |
| `20–2F` | Network UART | `80–9F` | GPIO and front panel |
| `30–3F` | System timer | `A0–BF` | Diagnostics |
| `40–4F` | Interrupt controller | `C0–FF` | Reserved |

## DRAM timing

The [DRAM controller](docs/dram.md) uses the [SIMM wiring and byte enables](docs/simm.md). From a qualified grant it launches RAS at edge 1, column select at 3, CAS at 5 and DSACK at 7. Run `make dram` for the read and write traces and timing budgets.

The original Step 1 baseline below excludes gate and board delays. Its single clock from column selection to CAS misses the Step 4 address budget at 25 MHz.

| Clock edge | Action | 16 MHz | 25 MHz |
| ---: | --- | ---: | ---: |
| 0 | Select row address | 0 ns | 0 ns |
| 1 | Assert RAS | 62.5 ns | 40 ns |
| 2 | Select column address | 125 ns | 80 ns |
| 3 | Assert CAS for active bytes | 187.5 ns | 120 ns |
| 5 | Assert DSACK | 312.5 ns | 200 ns |

For the reference SIMM, wait at least 100 µs after power-up. Issue eight refresh cycles with WE high before use. Then complete 2,048 refresh cycles per bank in 32 ms. The [refresh controller](docs/refresh.md) reserves a CAS-before-RAS cycle on both banks every 128 clocks. Run `make refresh` for the startup trace, arbitration bounds and timing margins.

## Console, monitor and network

The [RP2354B firmware](docs/firmware.md) implements the Step 8 register
interface. Run `make firmware-test` for simulated devices and
`make pico-sdk firmware` for the Arm build and linked handler checks.
The linked service model passes at 144 MHz. Bench checks remain open.

Run `make monitor-test` to boot the [ROM monitor](docs/monitor.md) in
simulation, exercise its commands and start a test ELF from a raw SD
image. The standalone LED diagnostic remains available with `make rom`.

- **USB console** — The ROM monitor runs on the 68030. Use it to test RAM, inspect memory, load an image and start it. The planned NetBSD port will use the same console.
- **USB management** — A second USB serial port talks to the RP2354B. Use it to check device status and I/O faults. The local LED works with both USB ports offline.
- **Planned network** — NetBSD `pppd` will use a separate UART. The RP2354B provides the UART. Step 18 adds the ESP32-C3 PPP peer and Wi-Fi routing. Test PPP first with a Linux peer over USB.

## NetBSD boot target

Build a new `leo68k` machine port. Reuse [NetBSD/m68k][m68k] for the CPU, MMU and floating-point emulation. Use [virt68k][virt] as a reference. Its device map differs from this board.

1. The ROM monitor reads an ELF kernel from microSD into DRAM.
2. The kernel starts the console, sets up the MMU and enables timer interrupts.
3. Boot to a single-user shell on a RAM disk. Then boot with root on microSD and start PPP.

[cpu]: datasheets/mc68030-1991.pdf
[simm]: datasheets/simm/mt16d832.htm
[rom]: datasheets/sst39sf040-ds20005022c.pdf
[mux]: https://www.ti.com/lit/ds/symlink/sn74ahct157.pdf
[rp]: datasheets/rp2350-release-9.pdf
[rtc]: datasheets/ds3231.pdf
[m68k]: https://wwwcdn.netbsd.org/pub/NetBSD/NetBSD-current/src/sys/arch/m68k/
[virt]: https://wwwcdn.netbsd.org/pub/NetBSD/NetBSD-current/src/sys/arch/virt68k/

## Hardware development

Browse the [datasheet library](datasheets/README.md) for the component references.
Review the [schematic](hardware/leo68k.pdf), [routed PCB](hardware/leo68k-board.pdf)
and [assembly drawings](hardware/leo68k-assembly.pdf) as PDFs without installing KiCad.
To edit the design, open [hardware/leo68k.kicad_pro](hardware/leo68k.kicad_pro) in KiCad 9.
The [five-sheet schematic](docs/schematic.md) includes service access
and probe points. The [four-layer board](docs/layout.md) is routed with zero
open connections. Socket fit, signal integrity and manufacturing
qualification remain open.
Run `make check` to validate the project and generate review files in
`build/review/`. See the [hardware workflow](hardware/README.md) for setup,
CI and the limits of these checks.

## Licence

Leo68k is open source hardware.

- The hardware design in [hardware/](hardware/) (KiCad schematics, PCB layout,
  symbols, footprints, rules, board and assembly outputs) is licensed under the
  [CERN Open Hardware Licence v2, Strongly Reciprocal](hardware/LICENSE)
  (`CERN-OHL-S-2.0`).
- Firmware, simulation, scripts, tests, other software and documentation are
  licensed under the [GNU General Public License v3.0 or later](LICENSE)
  (`GPL-3.0-or-later`).
- Third-party datasheets in [datasheets/](datasheets/README.md) keep their own
  licences.
