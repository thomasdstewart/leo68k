# Schematic and service access

**Design complete. Engineering hold.** The board takes [USB-C power](usb-power.md)
at J9. Leave J1 and J10 unpopulated.

Open `hardware/leo68k.kicad_pro` in KiCad 9.
The root sheet indexes six circuits. Boxed labels connect sheets, plain
labels stay local and # marks active low. Each 74-series symbol shows a
complete package, including its power pins. Follow the number at the
wire to find the corresponding column in the gate list.

## Key findings

- Fit **JP2** to hold U4 in reset. Leave **JP1, JP3 and JP4** open for normal operation.
  X1, U2, U6, U187, the 91 northbridge packages, flash, SIMM and LED1 operate
  independently of U4. Fit the 12 interface packages and power all rails
  even when omitting U4. An unanswered peripheral cycle faults locally.
- U3 lifts out for programming. JP4 and the [RAM flasher](management.md#rom-update) also permit in-system programming. SWD on J3
  programs the RP2354B only.
- ERC found **zero errors and zero warnings**. The exported XML covers
  all **1,694 pins of the 107 logic packages**, including unused pins.
  The schematic tests check the exported circuit and BOM.
- U2 and U6 drive eight independent outputs. Equal-load buffer skew
  does not bound the [receiver arrival differences](clock-pairs.md).
- Screen C26, C27, L1 and both divider resistors across their full
  [operating range](power.md#regulator-and-reset).
- The 577 BOM references include 98 probe pads. The [mechanical
  review](mechanical.md) covers 59 land assignments. Do not order from this BOM.
- The [four indicators](board-review.md#four-indicators) include
  PERIPH_OK from IO to Control on a sheet connection.

## Sheet guide

| Sheet | Follow these paths |
| --- | --- |
| Supply | J9 inlet, U300–308 and J10 programming pads |
| Power | J1 test pads, U187 supervisor, SW1 and JP1 to MR#, R5 to CPU_RESET#. C1–C6 provide bulk and local bypass. U201–204 qualify [GPIO31 reset requests](management.md#remote-reset) to Q1 and JP3. |
| CPU | U1 socket, X1 oscillator, U2 and U6 fan-out, C10–19 at the ten CPU VCC contacts, C20 bulk, R10–21 and RN1–9 for idle levels. |
| DRAM | U101–128, J2 72-pin socket, C21–24, RN10–13 on DQ, R22–30 on the four RAS#, four CAS# and WE# lines. |
| Control | U129–142 startup and refresh, U143–186 and U188 local controller, U205–208, JP4 and R63–64 for flash service, U3 and C25, RN14 on FD, R31 on FLASH#, R32 on IO_ACK, R33–34, R51–55 and LED1–4. |
| IO | U189–200 interface, U4 and local supplies, USB sense U5, D1–3, J3–8, JP2, SW2, Y1. |

C101–208 are 108 separate 100 nF ceramics, one per matching U reference including
U187. Fit near the supply pin with a short return. Unused
pack ends, CPU outputs, unneeded SIMM presence contacts and stacked
flash pins 70–74 are intentionally open. Never connect together pads
marked NC. Treat resistors as ±1% and packs as ±5% unless specified
more tightly. Capacitor values are effective values under bias.
Confirm package, voltage rating, ESR and derating before release.

### Reading a resistor network

Search the DRAM sheet for **RN10**. Each rectangle is one 47 kΩ
resistor. The dotted junctions join one end of each resistor to the
common bus, marked COM at pin 1. RN10 pin 1 goes to VCC. Pins 2–9
pull up DQ1–DQ8 individually.

For example, RN10 pin 2, TP54, U121 pin 18 (B1) and J2 pin 2 all
share DQ1. Follow the DQ1 label between symbols. Only the resistor
connects this branch to the common bus inside the pack. The
[board markings](layout.md#resistors-and-capacitors) identify the
common rail for each pack, including the pull-downs on RN15 and RN16.

## Power and clock

J9 takes fixed 20 V at 3 A. Use J1 for measurement only. Probe VCC at
1 and 3, 3V3 on 5, AUX on 7, MR# on 9 and returns on the even pins.
AUX supplies the clock and watchdog. Require
3.3 V ±5% AUX. Design 3V3 for 3.25–3.465 V at R35. It feeds the
interface and peripherals. No energy comes from J4 VBUS or SWD VTREF.
The [core estimate](parts.md#loading-and-supply) of 1.621 A excludes
logic, switching and peripherals. See [board power](power.md#supply-calculations)
for the complete load and inrush budget.

The [onboard supply](usb-power.md#startup-clock-and-reset) must meet this sequence.

1. Assert MR# before raising VCC. Start AUX with VCC above the maximum AUX
   output swing but below 4.75 V. U302's soft start must allow
   X1, U2 and U6 to settle before VCC reaches 4.75 V.
   Qualify this ramp and the clock input voltage against actual devices.
2. Finish the ramp to 5.00–5.25 V at startup. Enable 3V3 only with
   VCC valid and the bus idle in reset. After all rails and clocks
   qualify, release MR# after at least 100 µs low. U187 and the
   [startup chain](local.md#power-and-external-reset) then release the CPU.
3. On loss of power MR# must assert and the bus drivers isolate before
   3V3 or VCC leaves tolerance. There is no stored energy for an ordered
   stop, so [qualify the decay](usb-power.md#energy-and-heat). Discharge
   U4.61 below 0.87 V before a new cold start. Disconnect external
   drivers or leave them high impedance while their target rail is off.

U195 holds BUS_OE# and READ_OE# high during reset. R49–50 pull toward
the driving 5 V domain. U189–192 accept 5 V inputs and specify partial
power-down leakage. U200 has no assumed powered-off drive tolerance.
Its inputs and paired stages stay in the 3V3 domain. R39–44 pull the
three raw and three conditioned lines down. U197 senses F12, U192
buffers P_RESET# and R37 isolates U4.35. JP2 grounds only the RP
side of R37. F12 cannot set the overlay latch. The sequence above
excludes live insertion, partial-bias transients and arbitrary brownouts
from the operating envelope. Verify ramps and rail faults before release.

### Calculations

| Check | Result and limit |
| --- | --- |
| Clock input | Assume a 3.3 V CMOS oscillator with enable high on 1, return 2, output 3, supply 4. Meet ≤0.3 AUX and ≥0.7 AUX at U2.1 and U6.1. Start at 16 MHz, qualify 24.9 MHz for the upper target. At ±50 ppm that leaves about 0.159 ns of period shortening before the 40 ns floor. Check duty and jitter separately. |
| U2 and U6 outputs | At 3 V and 12 mA, high ≥2.4 V and low ≤0.55 V give 0.40 and 0.25 V against TTL limits. The U188 clock pair alone needs 4.8 mA low. Branches 0–3 and 4–7 respectively use pins 3, 5, 7, 8. The [clock allocation](timing.md#fan-out-and-clock-skew) includes wiring and probe pads. The 100 ps equal-load data cannot prove the path-specific timing margins. |
| Bias | RN4 adds at most 5.25 / (47 × 0.95) = 0.118 mA per low address bit. A28–31 allow 3.2 − 3.0 − 0.118 = 0.082 mA remaining before other leakage. R49 and R50 each add ≤0.531 mA against a 20 mA U195 low rating. At 3.465 V R37 draws ≤3.50 mA with JP2 fitted and 1% tolerance. |
| AVREG | With the original 3.135 V lower limit any R35 drop could violate U4.61. Assume ≤3 mA, compared with the manufacturer's 220 µA USB idle example. At 3.25 V, 3.25 − 33 × 1.01 × 0.003 = 3.150 V, about 15 mV above minimum. Verify current and ripple. Nominal R35 × C28 is 155 µs. |
| Crystal | Y1 ABM8-272-T3, 12 MHz, 10 pF load. Two 15 pF capacitors in series give 7.5 pF. Assume 2.5 pF stray and 1 kΩ damping. Verify oscillation, drive and USB frequency across corners. |

Carry the [timing margins](timing.md) and [interface load limits](southbridge.md#electrical-limits)
forward. Include socket, pack, pad, probe and routing capacitance in
the existing allowances, especially 4 pF total on D24 and D25. Use
in-line pads with no long stubs. The RC calculations and DC checks
do not establish transient performance.

## Programming and I/O

- **68030 flash.** U3 represents a removable PH PDIP-32 in a socket. Provide independent contacts for all 32 pins on
  removal. With power off, lift it, use a 5 V SST39SF040-compatible
  programmer with a 600 mil DIP socket, erase, blank-check, program and compare
  all 524,288 bytes. Refit with correct pin 1 orientation. The board drives pins 22, 24 and 31 separately. The programmer must control
  those three pins separately. Never drive the installed memory bus
  with a programmer. See the [socket drawing and outstanding checks](mechanical.md#u3-flash).
- **RP supply.** Use shielded, marked L1 AOTA-B201610S3R3-101-T
  (3.3 µH ±20%, DCR ≤250 mΩ, saturation ≥1.5 A). C27 10 µF nominal, ≥4.7 µF effective,
  ESR ≤50 mΩ. C26 is 4.7 µF ±20%, ESR ≤250 mΩ and ESL ≤6 nH.
  Sense at C26 with U4.65. Keep the high-current loop and U4.62
  return short, follow the manufacturer's inductor orientation and
  layer cutout and give C28 a separate ground path to pad 81.
  C29–36 serve IOVDD, C37–39 serve ADC, USB and QSPI. C40–42
  serve pads 10, 32 and 51 respectively. C41 is the remote 4.7 µF.
- **Debug and USB.** J3 pins 1–6 are VTREF, SWCLK, ground, SWDIO,
  open-drain RUN and ground. Remove JP2 to debug. Hold SW2 during
  RUN release for BOOTSEL via R38. J4 uses [USB-C](management.md#usb-port-choice),
  grounded shell, independent CC pull-downs and 27 Ω on each data line. [D1–3](power.md#usb-hot-plug) protect
  both data lines and VBUS. VBUS also reaches U5.2 and R45. U5 is a 5.5 V tolerant Schmitt buffer
  with partial power-down protection. Review the J4 mating plug, ESD
  protection and USB routing before release.
- **Expansion.** J5 uses standard microSD SPI contacts 1–8 with
  grounded shell and normally open card detect to ground. J6 and
  J7 are project-specific 3.3 V headers for an ESP32-C3 UART module
  and a DS3231 RTC module. Require local radio boot straps and RTC
  backup on the modules. Check pull-ups and disable any 5 V sources.
  J8 takes two switches to ground and two high-impedance lamp driver
  inputs. No direct lamp current is assumed. J5 maps detect, common and shell to 9, 10 and 11.
  Verify [harness keying and service travel](mechanical.md#harness-and-enclosure).

## Verification

Run `make check-schematic erc review` then
`/usr/bin/python3 -m unittest discover -s tests -p test_schematic.py -v`.
Use the [full workflow](../hardware/README.md#local-checks) for regressions.

**Static checks.** KiCad 9.0.2 exported a seven-page schematic, 577 BOM
entries, 609 named nets and 171 isolated contacts. The XML comparison
checks every numbered column in `dram.csv`, `refresh.csv`, `local.csv`
`interface.csv` and `reset.csv` against its actual U reference. CLK is the only
split signal. The [clock check](layout.md#clock-integrity) maps 24 copper
sections through R70–85 to eight output loads and checks the R317 tap separately.
It checks all 128 PGA positions with pins, 72 SIMM contacts, 32 PH pads,
48 GPIOs and 33 dedicated RP pads including the exposed ground.

**ERC exceptions.** None suppressed. Power outputs at J1 model the
onboard rail boundary and at L1.2 the buck output. The filtered AVREG input
is passive for ERC and checked by netlist and voltage budget. Bidirectional
pads, jumpers and header contracts need the explicit tests above.
The routed board passes strict `make parity` with 577 schematic footprints and four mounting holes.
The 98 test points remain in the BOM and are excluded from machine placement.

**Simulation.** The full suite replays six timing cases per clock with
56 margin checks each at 16 and 25 MHz. It also checks boot transactions,
both banks, refresh and timeout with the peer absent. These are digital
models of the pin lists. They omit analog ramps, oscillator startup,
regulator stability, parasitics, module behavior and instruction execution.
See the [test ROM](rom.md) and [core bring-up](bringup.md) for the emulated boot.

## Bench checks — open

No physical measurements exist. Record board revision, fitted parts,
ambient, supply settings, probe loading, captures and extrema. Start
at 16 MHz and repeat at the upper target only after timing qualification.

| Open procedure and probes | Pass limits |
| --- | --- |
| With power disconnected check U1, J2, U3 and U4 orientation and continuity against the XML. Lift U3 and verify programmer access. | All intended contacts continuous, all documented opens isolated. Full image byte comparison identical. U3.31 high with JP4 open. |
| With JP2 fitted, capture TP2/3/4, U4.61, TP104 and J1.9 through slow and fast power cycles with USB present and absent. Monitor supply currents and U189.19, U190.1. | Sequence above, VCC 4.75–5.25 V in operation, AUX 3.135–3.465 V, 3V3 3.25–3.465 V, AVREG 3.135–3.63 V and DVDD 1.05–1.16 V. No back-power, spurious ACK or bus enable during reset. |
| Deskew active probes at TP21–24 and receivers U1.E1, U188.1/.13, U129.2, U134.11 and U179.11. Trigger on supply rise. Check TP8, TP10, TP11 and TP106. | Clock stable by 4.75 V, 40–80 ns period, 19–61 ns phases, ≤4 ns edges and positive [signed clock margins](clock-pairs.md#short-paths). Reset held ≥520 valid clocks and ≥100 µs, HALT# released first, RUN ≤0.8 V. |
| Capture TP93/94, TP30–35, TP40–48 and TP92 during independent boot. Repeat with U4 absent and a stalled I/O read. Then short JP1 for ≥100 µs. | Correct vectors, eight initial refreshes per bank then ≥2048 per bank per 32 ms, 64-clock stall decision, no simultaneous DSACK and BERR, reset restores alias. Run the [independent RAM test](bringup.md#bench-checks--open) with the test ROM. |
| Remove JP2 and attach 3.3 V SWD at J3. Read the device ID twice. Capture GP47 with J4 unplugged and plugged. Pulse RUN during traffic and repeat the [interface checks](southbridge.md#bench-checks--open). | Both ID reads identify the target, GP47 ≤0.8 V absent and ≥2.0 V present, never above 3V3. RUN alone never asserts TP10 or changes TP92. No stale ACK or contention. |

## Sources

- [Motorola, Micron and Microchip](parts.md#evidence). MC68030 UM
  pp. 5-9–5-12, 7-103–105, 14-1–2 and EC pp. 5–10. Micron MT16D832M
  front-view assignments and 32 MB block diagram. SST39SF040
  DS20005022C pp. 5–6, 11–14, 24 and 26.
- [Control and supervisor](local.md#sources), [DRAM](dram.md#ti-pin-and-timing-references),
  [refresh](refresh.md), [timing](timing.md) and [interface](southbridge.md#sources)
  give the 74-series part and page references. TI TPS3890 SLVSD65A
  pp. 3, 5, 11–12 and SN74AS10 SDAS002B pp. 1, 4.
- TI [CDCV304 SCAS643I](https://www.ti.com/lit/ds/symlink/cdcv304.pdf)
  pp. 3–5, including §5.7 note 2. TI [SN74LVC1G17 SCES351Y](https://www.ti.com/lit/ds/symlink/sn74lvc1g17.pdf)
  pp. 3–6 and 10.
- Raspberry Pi [RP2350 Datasheet, Release 9](../datasheets/rp2350-release-9.pdf),
  printed pp. 336, 400–402, 410–413 (Figures 25–28), 465,
  506–507, 1332–1335, 1340–1341 and 1344 (Table 1693).
