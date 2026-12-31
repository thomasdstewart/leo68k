# leo68k

<img src="docs/leo68k.svg" alt="leo68k logo" width="120" align="right">

leo68k is a homebrew Motorola 68030 computer for NetBSD. Standard 74-series logic controls the memory bus. A separate microcontroller handles I/O. The board has a serial console and no video hardware.

**First 68030 test** — Hold the RP2354B southbridge in reset. The 68030 must still fetch its reset vectors, test all 32 MiB of DRAM and run code from RAM. A local LED shows the result. Run `make bringup` to exercise the [test ROM](docs/rom.md) against the [board models](docs/bringup.md) without hardware.

**One motherboard, two USB-C ports.** The [USB-C supply](docs/usb-power.md)
uses a 60 W charger offering fixed 20 V at 3 A on J9. J4 USB-C carries console
and management data. The four-layer board is 204 × 155 mm. The [layout](docs/layout.md) is routed and inspected offline.
The [supply review](docs/usb-power.md#voltage-limits) found overlapping regulator and supervisor limits. Assembly qualification and [sourcing](docs/sourcing.md) remain open.

**Fabrication on hold.** Read the [JLCPCB review and release checklist](docs/fabrication.md) before ordering. The [14T electrical review](docs/electrical-review.md) found seven load overruns and possible extra clock edges. The proposed [clock spine](docs/clock-mesh.md) passes pre-layout simulations without input sorting. Output sharing and placement remain open. The socket, power and sourcing reviews remain open.

The [build plan](PLAN.md) records completed and outstanding work. The
[design record](docs/design-record.md) links
the calculations, simulations and unmeasured bench checks. The [NetBSD port](docs/netbsd.md)
has a working m68k cross-build. [Supervisor MMU tests](docs/netbsd.md#supervisor-emulation)
and [board boot tests](docs/netbsd.md#board-and-peripherals) pass in
simulation. Run `make board-test` to boot the monitor and SD payload.
The [single-user shell](docs/netbsd.md#single-user-shell) boots in
simulation with either a 3 MiB RAM disk or an [8 MiB persistent SD
root](docs/netbsd.md#persistent-sd-root). [PPP networking](docs/network.md)
works in simulation on a second TTY. The [LEO68K
diagnostic](docs/netbsd.md#mmu-handoff) remains a separate test of
MMU switching and fault recovery.

**On the board.** [Board power](docs/power.md) covers the rail budgets,
copper distribution and USB data protection. The [four indicators](docs/board-review.md) show 5V,
RESET, HALT and CPU status. The [monitor heartbeat](docs/monitor.md#status-heartbeat) shows when the prompt is active.
Check the [socket drawings](docs/mechanical.md) and [parts restrictions](docs/qualification.md)
before release.

## Design choices

- Use the MC68030 for its on-chip MMU. The 68000 and 68EC030 lack an MMU. A 68020 would need a separate 68851.
- Start with an RC25 at 16 MHz. Aim for 25 MHz. The RC25 covers both nominal speeds. Allow for tolerance and jitter so no cycle is shorter than 40 ns. The RC33, RC40 and RC50 have higher minimum clocks. Omit the FPU on the first board.
- Build the northbridge from standard 74-series parts. No FPGA, CPLD or GAL. Each control signal can be traced on the schematic and probed on the board.
- Keep the CPU clock, reset circuit, flash and DRAM refresh independent of the southbridge.
- Use four layers on a 204 × 155 mm board. Plan for double-sided SMT assembly.

## Architecture

```mermaid
flowchart TB
  pwr["J9 USB-C PD supply"] -->|AUX 3.3 V · TP4| clocks
  subgraph clocks["Clock distribution"]
    osc["16 MHz oscillator"] --> clk["Clock buffer"]
  end
  subgraph core["5 V computer"]
    cpu["MC68030RC25"]
    sup["Reset supervisor and switch"] -->|Supply good · TP8| nb
    nb -->|RESET#, HALT#| cpu
    cpu <--> bus["68030 bus"]
    bus <--> nb
    subgraph nb["74-series northbridge"]
      dec["Address decode, overlay latch and timeout"]
      dctl["DRAM controller"]
      arb["Refresh timer and arbiter"]
      dec --- dctl
      arb --> dctl
    end
    bus <-->|Isolating transceivers| ram["32 MiB FPM SIMM"]
    dctl -->|Muxed address, RAS, CAS, WE| ram
    bus <-->|8 bits via buffer| rom["Boot flash"]
    dec -->|Select| rom
    nb -->|DSACK, BERR| cpu
    nb --> led["LEDs: CPU status, 5V, RESET, HALT"]
  end
  clk --> cpu
  clk --> nb
  pwr -->|VCC 5 V · TP2| core
  pwr -->|Reset interlock · TP7| sup
  pwr -->|3.3 V · TP3| devices
  bus <-->|8 bits via LVC level shifters| io["I/O data latch and address buffers"]
  nb <-->|Select, request, ACK| io
  subgraph devices["3.3 V peripherals"]
    rp["RP2354B"]
    rp <-->|USB| usb["J4 console and management"]
    usb -->|VBUS sense via U5| rp
    rp <--> sd["microSD"]
    rp <-->|UART| wifi["ESP32-C3 Wi-Fi"]
    rp <-->|I²C| rtc["DS3231 RTC"]
    rp <--> panel["Front panel and SWD"]
  end
  io <--> rp
  rp -->|IPL level 2 interrupt| nb
  nb -.->|Reset sense via U192| rp
```

## Bus cycle: decode, select and terminate

```mermaid
flowchart TB
  cpu["U1 MC68030"]
  cpu -->|"A31-0, FC2-0, SIZ1-0, R/W"| dec["Address decode<br/>U146-168, U183<br/>(U151-155 comparators)"]
  cpu -->|"AS#, DS#"| qual["Strobe qualify and shift<br/>U171, U177, U188"]
  dec -->|"CIIN#"| cpu
  dec -->|"6 target bits"| sel["Select register<br/>U178"]
  qual -->|"OPEN"| sel
  qual -->|"ACCEPT"| tmo["Timeout counter, 64 clocks<br/>U172-173"]

  sel -->|"RAMSEL"| ram["DRAM request<br/>U177"]
  sel -->|"FSEL"| flash["Boot flash U3<br/>+ transceiver U182"]
  sel -->|"LSEL"| latch["Local latch U180"]
  latch -->|"FLASH_ARM"| isp["JP4 and flash controls U205–208"]
  isp -->|"Write permission"| dec
  isp -->|"DIR, OE#, WE#"| flash
  sel -->|"IOSEL"| io["I/O handshake<br/>(diagram 4)"]
  sel -->|"AVSEL"| av["Autovector"]
  sel -->|"BAD"| err["Bus error, U169"]
  tmo -->|"TC6"| err

  ram -->|"REQ"| arb["Arbiter (diagram 3)"]
  arb -->|"GO"| dram["DRAM sequencer (diagram 2)"]
  sel -->|"FSEL, LSEL"| wait["4-clock wait<br/>U179"]
  wait -->|"ROM_ACK, LOCAL_ACK"| ack8["8-bit ACK, U181"]
  io -->|"IO_DONE"| ack8
  wait -->|"LOCAL_ACK"| latch

  dram -->|"ACK#"| dsack["DSACK gates, U109"]
  ack8 -->|"ACK8#"| dsack
  dsack -->|"DSACK1#, DSACK0#"| cpu
  err -->|"BERR#"| cpu
  av -->|"AVEC#"| cpu
  flash -->|"D31-24"| cpu
  latch -->|"ROM_OFF (ends boot overlay)"| dec
  latch -->|"LED"| led["Status LED, U145"]
```

## DRAM data path and sequencer

```mermaid
flowchart TB
  go(["GO from arbiter"]) --> seq["Shift-register sequencer<br/>U105, U101-102<br/>Q0-Q11"]
  seq -->|"Q taps"| tim["Timing gates U106-108<br/>ROW, COL, WW, BUSY"]

  a(["CPU A23-2"]) --> mux["Row/column mux<br/>U114-116"]
  seq -->|"MUX"| mux
  mux -->|"Y10-0"| drv["Address drivers<br/>U117-118"]
  drv -->|"MA10-0"| simm["J2 32 MiB FPM SIMM<br/>2 banks, 4 byte lanes"]

  ctl(["SIZ, A1-0, R/W, CIOUT#"]) --> mask["Byte mask<br/>U110-113"]
  mask -->|"M3-0"| cap["Cycle capture, U103<br/>clocked by Q0"]
  a24(["A24, R/W"]) --> cap

  tim -->|"ROW"| ras["RAS gates U119"]
  cap -->|"B1-0 bank"| ras
  tim -->|"COL"| cas["CAS gates U120"]
  cap -->|"L3-0 lanes"| cas
  ras -->|"NRAS3-0#"| mrg["Refresh merge<br/>U127-128"]
  cas -->|"NCAS3-0#"| mrg
  ref(["REF_R#, REF_C#"]) --> mrg
  mrg -->|"RAS3-0#, CAS3-0#"| simm

  tim -->|"WW"| we["WE gate U109, U106"]
  cap -->|"W"| we
  we -->|"via U118: WE#"| simm

  seq -->|"Q2, Q7"| flags["ARM# and ACK# flops<br/>U104"]
  flags -->|"ACK#"| out(["to DSACK gates"])
  flags -->|"ARM#"| oe["Transceiver enables<br/>U125-126"]
  strb(["AS#, DS#"]) --> oe
  oe -->|"OE3-0#"| xcv["Data transceivers<br/>U121-124"]
  cap -->|"W, W2 (direction)"| xcv
  cpud(["CPU D31-0"]) <--> xcv
  xcv <-->|"DQ, 32 bits"| simm
```

## Power-up, refresh and arbitration

The [USB-C supply](docs/usb-power.md#startup-clock-and-reset) starts the clock before
VCC reaches its operating range and holds reset until the rails are valid. Keep J4 for data. **Never connect USB voltage to the J1 pads.**
Supply qualification remains open.

```mermaid
flowchart TB
  sup["Supervisor U187<br/>+ switch"] -->|"SUP_OK"| pg["Schmitt U143"]
  pg -->|"PGOOD"| run["Run synchroniser<br/>U136"]
  run -->|"RUN"| div["Refresh divider<br/>U129-130"]
  run -->|"RUN"| seq["CBR sequence register<br/>U134"]
  run -->|"RUN_S"| warm

  div -->|"P6-0"| dec["Count 124-127 decode<br/>U137, U139"]
  div -->|"P7"| warm["Warm-up delay<br/>U131-132"]
  warm -->|"WARM"| dec
  dec -->|"REF"| seq
  seq -->|"C0, C2 via U140"| strb(["REF_C#, REF_R# to U127-128"])
  seq -->|"DONE"| init["Count 8 refreshes<br/>U133"]
  init -->|"INIT8"| en["Sync and release<br/>U135"]

  div -->|"P4-0"| slot["CPU slot every 32 clocks<br/>U138, U135"]
  en -->|"ENABLED"| slot
  req(["REQ from U177"]) --> pend["One-entry pending<br/>U141-142, U135"]
  slot -->|"WINDOW"| pend
  pend -->|"GO"| dram(["to DRAM sequencer"])

  en -->|"CPU_OK"| rel["CPU release register<br/>U144"]
  rel -->|"HALT#"| cpu["U1 MC68030"]
  rel -->|"RESET_ALLOW"| oc["Open collector U145"]
  oc -->|"RESET#"| cpu
  rel -->|"ENABLE"| bus(["local decode on"])
```

## Southbridge interface (5 V to 3.3 V)

```mermaid
flowchart TB
  cpu["68030 bus (5 V)"]
  local["Local control<br/>(diagram 1)"]
  cpu -->|"A7-0"| abuf["U191"]
  abuf -->|"GP0-7"| rp["U4 RP2354B"]
  cpu <-->|"D31-24"| xcv["Transceiver U189"]
  xcv <-->|"WD7-0"| rp
  rp -->|"GP16-23 reply"| lat["Read latch U190"]
  lat -->|"WD7-0"| xcv

  local -->|"IO_REQ, R/W"| hs["Handshake logic<br/>U193-199"]
  hs -->|"OFFER, PENDING, R/W via U192<br/>GP24-26"| rp
  cpu -->|"RESET# sense via U197, U192<br/>GP27 and RUN"| rp
  rp -->|"GP28 RAW_ACK"| sch["Schmitt U200"]
  rp -->|"READY, IRQ"| sch
  sch -->|"F_ACK, F_READY, F_IRQ"| hs
  sch -->|"F_ACK clocks"| lat
  hs -->|"BUS_OE#, direction"| xcv
  hs -->|"IO_ACK"| local
  hs -->|"IPL1# (level 2)"| cpu

  rp <-->|"USB"| usb["J4: console and management"]
  rp <-->|"SPI"| sd["J5 microSD"]
  rp <-->|"UART1"| esp["J6 ESP32-C3"]
  rp <-->|"I2C1"| rtc["J7 DS3231"]
  rp <--> panel["J8 panel, J3 SWD"]
```

## Parts

The board has **122 ICs** across **49 part numbers**. Of the 109 standard 74-series ICs, 91 form the northbridge, 12 connect the southbridge, four qualify remote reset, one senses USB power and one watches the clock. Eight ICs handle power conversion and supervision. The remaining five are the CPU, clock buffer, flash, microcontroller and reset supervisor.

The table groups identical schematic values across both sides of the board. Use the schematic references to find a chip on the [assembly drawing](hardware/leo68k-assembly.pdf). The [sourcing review](docs/sourcing.md) covers order suffixes and availability.

| Qty | Part | Name | Function | Schematic references | JLCPCB |
| ---: | --- | --- | --- | --- | --- |
| 1 | [MC68030RC25][cpu] | 32-bit microprocessor with MMU, 25 MHz grade | Main CPU, initially at 16 MHz | U1 | Customer supply |
| 1 | [CDCV304PW](https://www.ti.com/lit/ds/symlink/cdcv304.pdf) | 1-to-4 clock buffer | Distribute the system clock | U2 | [C105237](https://jlcpcb.com/partdetail/C105237) |
| 1 | [SST39SF040-70-4C-PHE][rom] | 4 Mbit parallel NOR flash | 512 KiB boot ROM on an 8-bit port | U3 | Customer supply |
| 1 | [RP2354B][rp] | Dual-core microcontroller with 2 MiB stacked flash | Southbridge and peripheral service | U4 | [C39843328](https://jlcpcb.com/partdetail/C39843328) (lot hold) |
| 1 | [CD74HCT221M96](https://www.ti.com/lit/ds/symlink/cd74hc221.pdf) | Dual non-retriggerable monostable | Limit the key window and reset pulse | U204 | [C2863859](https://jlcpcb.com/partdetail/C2863859) |
| 1 | [TPS389001DSER](https://www.ti.com/lit/ds/symlink/tps3890.pdf) | Adjustable voltage supervisor | Monitor supply voltage for reset | U187 | [C1509297](https://jlcpcb.com/partdetail/C1509297) |
| 1 | [SN74LVC1G17DBV](https://www.ti.com/lit/ds/symlink/sn74lvc1g17.pdf) | Single Schmitt-trigger buffer | USB VBUS sensing | U5 | [C7836](https://jlcpcb.com/partdetail/C7836) |
| 2 | [SN74ABT273PWR](https://www.ti.com/lit/ds/symlink/sn74abt273.pdf) | Octal D-type flip-flops with clear | Latch device selects and count wait states | U178, U179 | [C2860069](https://jlcpcb.com/partdetail/C2860069) |
| 2 | [SN74ACT244PWR](https://www.ti.com/lit/ds/symlink/sn74act244.pdf) | Octal three-state buffer/driver | Drive DRAM address and write enable | U117, U118 | [C6930](https://jlcpcb.com/partdetail/C6930) |
| 3 | [SN74AHCT00PWR](https://www.ti.com/lit/ds/symlink/sn74ahct00.pdf) | Quad 2-input NAND | DRAM row and column strobes, I/O ACK and interrupt | U119, U120, U199 | [C155174](https://jlcpcb.com/partdetail/C155174) |
| 1 | [SN74AHCT02PWR](https://www.ti.com/lit/ds/symlink/sn74ahct02.pdf) | Quad 2-input NOR | DRAM sequence control | U107 | [C87964](https://jlcpcb.com/partdetail/C87964) |
| 4 | [SN74AHCT04PWR](https://www.ti.com/lit/ds/symlink/sn74ahct04.pdf) | Hex inverter | DRAM, refresh and local signal polarity | U106, U139, U140, U170 | [C8190](https://jlcpcb.com/partdetail/C8190) |
| 7 | [SN74AHCT08PWR](https://www.ti.com/lit/ds/symlink/sn74ahct08.pdf) | Quad 2-input AND | Refresh, arbitration, address decode, I/O and reset qualification | U127, U128, U141, U166, U196, U197, U202 | [C155175](https://jlcpcb.com/partdetail/C155175) |
| 2 | [SN74AHCT14PWR](https://www.ti.com/lit/ds/symlink/sn74ahct14.pdf) | Hex Schmitt-trigger inverter | Condition power and remote reset inputs | U143, U201 | [C7481](https://jlcpcb.com/partdetail/C7481) |
| 5 | [SN74AHCT32PWR](https://www.ti.com/lit/ds/symlink/sn74ahct32.pdf) | Quad 2-input OR | DRAM timing, refresh requests, boot overlay and I/O handshake | U108, U126, U142, U167, U198 | [C129435](https://jlcpcb.com/partdetail/C129435) |
| 4 | [SN74AHCT74PWR](https://www.ti.com/lit/ds/symlink/sn74ahct74.pdf) | Dual positive-edge D-type flip-flops | Latch I/O requests, qualify reset edges and sequence flash writes | U193, U194, U203, U207 | [C141308](https://jlcpcb.com/partdetail/C141308) |
| 8 | [SN74AHCT157PWR][mux] | Quad 2-to-1 multiplexer | DRAM sequence feedback, address and byte selection | U105, U110, U111, U112, U113, U114, U115, U116 | [C2674471](https://jlcpcb.com/partdetail/C2674471) |
| 3 | [SN74AHCT164PWR](https://www.ti.com/lit/ds/symlink/sn74ahct164.pdf) | 8-bit serial-in, parallel-out shift register | Delay startup and count initial refresh cycles | U131, U132, U133 | Customer supply |
| 5 | [SN74AHCT245PWR](https://www.ti.com/lit/ds/symlink/sn74ahct245.pdf) | Octal three-state bus transceiver | Isolate the 32-bit DRAM bus and boot flash | U121, U122, U123, U124, U182 | [C10910](https://jlcpcb.com/partdetail/C10910) |
| 10 | [SN74AHCT273PWR](https://www.ti.com/lit/ds/symlink/sn74ahct273.pdf) | Octal D-type flip-flops with clear | DRAM and refresh sequencing, reset, local control and STATUS latch | U101, U102, U103, U134, U135, U136, U144, U171, U177, U180 | [C7625](https://jlcpcb.com/partdetail/C7625) |
| 1 | [SN74AS00DR](https://www.ti.com/lit/ds/symlink/sn74as00.pdf) | Quad 2-input NAND | I/O decode and completion | U165 | [C2878635](https://jlcpcb.com/partdetail/C2878635) |
| 1 | [SN74AS02DR](https://www.ti.com/lit/ds/symlink/sn74as02.pdf) | Quad 2-input NOR | Fault and timeout detection | U169 | [C2878609](https://jlcpcb.com/partdetail/C2878609) |
| 1 | [SN74AS08DR](https://www.ti.com/lit/ds/symlink/sn74as08.pdf) | Quad 2-input AND | Timeout and I/O response control | U174 | [C2868921](https://jlcpcb.com/partdetail/C2868921) |
| 2 | [SN74AS10DR](https://www.ti.com/lit/ds/symlink/sn74as10.pdf) | Triple 3-input NAND | Address and timing checks, I/O output enables | U148, U195 | [C2871154](https://jlcpcb.com/partdetail/C2871154) |
| 4 | [SN74AS27D](https://www.ti.com/lit/ds/symlink/sn74as27.pdf) | Triple 3-input NOR | Address decode, response exclusion and flash protection | U147, U181, U183, U208 | Customer supply |
| 4 | [SN74AS32DR](https://www.ti.com/lit/ds/symlink/sn74as32.pdf) | Quad 2-input OR | DRAM lane enables, bus handshake, HALT indication and flash enables | U125, U176, U185, U206 | [C2865152](https://jlcpcb.com/partdetail/C2865152) |
| 1 | [SN74F08DR](https://www.ti.com/lit/ds/symlink/sn74f08.pdf) | Quad 2-input AND | DRAM write enable and DSACK | U109 | [C2878688](https://jlcpcb.com/partdetail/C2878688) |
| 7 | [SN74F21DR](https://www.ti.com/lit/ds/symlink/sn74f21.pdf) | Dual 4-input AND | Address and bus cycle decode including flash writes | U149, U162, U163, U164, U175, U184, U205 | [C7164](https://jlcpcb.com/partdetail/C7164) |
| 7 | [SN74F30DR](https://www.ti.com/lit/ds/symlink/sn74f30.pdf) | 8-input NAND | Refresh slots, interrupt acknowledge and timeout decode | U137, U138, U156, U157, U158, U159, U186 | [C2866046](https://jlcpcb.com/partdetail/C2866046) |
| 1 | [SN74F74DR](https://www.ti.com/lit/ds/symlink/sn74f74.pdf) | Dual positive-edge D-type flip-flops | DRAM arming and acknowledge | U104 | [C6805](https://jlcpcb.com/partdetail/C6805) |
| 1 | [SN74F86DR](https://www.ti.com/lit/ds/symlink/sn74f86.pdf) | Quad 2-input XOR | Function code, size and overlay polarity | U150 | [C2878692](https://jlcpcb.com/partdetail/C2878692) |
| 1 | [SN74F112DR](https://www.ti.com/lit/ds/symlink/sn74f112.pdf) | Dual negative-edge J-K flip-flops | Release local clears on the falling edge | U188 | [C2677806](https://jlcpcb.com/partdetail/C2677806) |
| 4 | [SN74F161ADR](https://www.ti.com/lit/ds/symlink/sn74f161a.pdf) | Synchronous 4-bit binary counter | Refresh divider and timeout counters | U129, U130, U172, U173 | [C2868663](https://jlcpcb.com/partdetail/C2868663) |
| 4 | [SN74F260DR](https://www.ti.com/lit/ds/symlink/sn74f260.pdf) | Dual 5-input NOR | Address, response and timeout decode | U146, U160, U161, U168 | [C2869710](https://jlcpcb.com/partdetail/C2869710) |
| 5 | [SN74F521DWR](https://www.ti.com/lit/ds/symlink/sn74f521.pdf) | 8-bit identity comparator | Local address matching | U151, U152, U153, U154, U155 | [C2878464](https://jlcpcb.com/partdetail/C2878464) |
| 1 | [SN74LS07DR](https://www.ti.com/lit/ds/symlink/sn74ls07.pdf) | Hex open-collector buffer | Drive CPU reset and the STATUS, RESET and HALT LEDs | U145 | [C371970](https://jlcpcb.com/partdetail/C371970) |
| 1 | [SN74LVC14APWR](https://www.ti.com/lit/ds/symlink/sn74lvc14a.pdf) | Hex Schmitt-trigger inverter | Condition southbridge ACK, READY and IRQ | U200 | [C7663](https://jlcpcb.com/partdetail/C7663) |
| 2 | [SN74LVC244APWR](https://www.ti.com/lit/ds/symlink/sn74lvc244a.pdf) | Octal three-state buffer/driver | Translate I/O address and request signals to 3.3 V | U191, U192 | [C7668](https://jlcpcb.com/partdetail/C7668) |
| 1 | [SN74LVC245APWR](https://www.ti.com/lit/ds/symlink/sn74lvc245a.pdf) | Octal three-state bus transceiver | Transfer I/O data | U189 | [C7848](https://jlcpcb.com/partdetail/C7848) |
| 1 | [SN74LVC574APWR](https://www.ti.com/lit/ds/symlink/sn74lvc574a.pdf) | Octal D-type flip-flops with three-state outputs | Capture read data on ACK | U190 | [C7672](https://jlcpcb.com/partdetail/C7672) |
| 1 | [STUSB4500QTR](docs/usb-power.md#pd-contract-and-one-time-configuration) | USB PD sink | Negotiate J9 power | U300 | [C2678061](https://jlcpcb.com/partdetail/C2678061) |
| 1 | [TPS259474LRPWR](https://www.ti.com/lit/ds/symlink/tps25947.pdf) | Latching eFuse | Gate and protect 20 V input | U301 | [C2864845](https://jlcpcb.com/partdetail/C2864845) |
| 1 | [LMZ23610TZ](https://www.ti.com/lit/ds/symlink/lmz23610.pdf) | 10 A buck module | Supply VCC | U302 | [C2872752](https://jlcpcb.com/partdetail/C2872752) |
| 1 | [TPS7A2033PDBVR](https://www.ti.com/lit/ds/symlink/tps7a20.pdf) | 3.3 V LDO | Supply AUX | U303 | [C2862740](https://jlcpcb.com/partdetail/C2862740) |
| 1 | [SN74LVC1G123DCUR](https://www.ti.com/lit/ds/symlink/sn74lvc1g123.pdf) | Retriggerable monostable | Detect missing CPU clock | U304 | [C352969](https://jlcpcb.com/partdetail/C352969) |
| 1 | [TPS3700DDCR](https://www.ti.com/lit/ds/symlink/tps3700.pdf) | Window comparator | Supervise clock startup | U305 | [C33002](https://jlcpcb.com/partdetail/C33002) |
| 1 | [TPS62130ARGTR](https://www.ti.com/lit/ds/symlink/tps62130a.pdf) | 3 A buck regulator | Supply 3V3 | U306 | [C337502](https://jlcpcb.com/partdetail/C337502) |
| 1 | [TLV9024PWR](https://www.ti.com/lit/ds/symlink/tlv9024.pdf) | Quad open-drain comparator | Assert reset on rail or enable faults | U307 | Customer supply |
| 1 | [REF3425IDBVR](https://www.ti.com/lit/ds/symlink/ref34.pdf) | 2.5 V reference | Set monitor thresholds | U308 | Customer supply |

The northbridge splits into 26 [DRAM controller](docs/dram.md) packages, 16 for [refresh and arbitration](docs/refresh.md) and 45 for [local control](docs/local.md). The DRAM sheet includes two refresh isolation packages, U127 and U128, counted with refresh here. Run `make timing` to reproduce the [timed bus checks](docs/timing.md) at 16 and 25 MHz.

### Other components

The schematic has **466 component positions** plus 98 probes. Of these, 435 SMT and 27 through-hole positions are proposed for factory assembly. Fit the CPU contacts and SIMM socket locally and leave J1 and J10 bare. The 344 positions outside the IC table comprise 190 capacitors, 101 resistors, 18 resistor networks, two inductors, seven diodes, four LEDs, ten connector or fixture positions, four jumper headers, four MOSFETs, two switches and two clock sources.

| Reference | Part or connection | Assembly notes |
| --- | --- | --- |
| U1 | 128 Mill-Max 1001-0-15-15-32-14-04-0 contacts | Check spacer and pin engagement |
| U3 | Connfly DS1009-32AT1WX-0A2 [C72122](https://jlcpcb.com/partdetail/C72122) | Removable boot flash |
| X1, Y1 | Abracon ASEDV-16.000MHZ-LR-T and ABM8-272-T3 | 16 MHz CPU oscillator and 12 MHz RP crystal |
| J2 | TE 5822021-4 and [Micron MT16D832M-6][simm] | 72-pin, 5 V, 32 MiB, 60 ns FPM SIMM |
| JP1, JP2, JP3, JP4 | Two-pin shunt headers | Board hold, RP hold, remote reset enable and flash write permission. Ship only JP2 fitted. |
| Q1 | [JSCJ 2N7002](datasheets/jscj-2n7002.pdf) | Open-drain reset request |
| J1, J10 | Bare test pads and programming holes | Rail measurement and [U300 programming](docs/sourcing.md#j10-fixture-and-acceptance). Never supply power here. |
| J9 | [USB-C PD inlet](docs/usb-power.md#inlet) | Fixed 20 V at 3 A |
| J3, J8 | SWD and panel headers | Check keying and cable clearance |
| J4, J5 | USB-C (USB 2.0) and microSD sockets | Console and storage |
| J6, J7 | ESP32-C3 and [DS3231][rtc] headers | External Wi-Fi and RTC modules |

Sockets, individual contacts and plug-in modules share the listed positions. See the [mechanical review](docs/mechanical.md) before sourcing them.

## Physical address map

See the [bus specification](docs/bus.md) for reset, cache, interrupt and timeout rules. Run `make map` to generate C and assembly constants from `spec/map.json` and the [southbridge specification](docs/southbridge.md).

All ranges are hexadecimal and inclusive. The 8-bit ports use D31–D24. Mark I/O as non-cacheable.

| Start | End | Use |
| --- | --- | --- |
| `00000000` | `01FFFFFF` | 32 MiB DRAM after reset overlay clears |
| `02000000` | `03FFFFFF` | Reserved for another 32 MiB |
| `10000000` | `1FFFFFFF` | Expansion |
| `D0000000` | `D0000000` | Local latch for overlay, LED and flash arming |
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

The baseline below excludes gate and board delays. Its single clock from column selection to CAS misses the [controller's address budget](docs/dram.md#key-findings) at 25 MHz.

| Clock edge | Action | 16 MHz | 25 MHz |
| ---: | --- | ---: | ---: |
| 0 | Select row address | 0 ns | 0 ns |
| 1 | Assert RAS | 62.5 ns | 40 ns |
| 2 | Select column address | 125 ns | 80 ns |
| 3 | Assert CAS for active bytes | 187.5 ns | 120 ns |
| 5 | Assert DSACK | 312.5 ns | 200 ns |

For the reference SIMM, wait at least 100 µs after power-up. Issue eight refresh cycles with WE high before use. Then complete 2,048 refresh cycles per bank in 32 ms. The [refresh controller](docs/refresh.md) reserves a CAS-before-RAS cycle on both banks every 128 clocks. Run `make refresh` for the startup trace, arbitration bounds and timing margins.

## Console, monitor and network

The [RP2354B firmware](docs/firmware.md) implements the southbridge register
interface. Run `make firmware-test` for simulated devices and
`make pico-sdk firmware` for the Arm build and linked handler checks.
The linked service model passes at 144 MHz. Bench checks remain open.

Run `make monitor-test` to boot the [ROM monitor](docs/monitor.md) in
simulation, exercise its commands and start a test ELF from a raw SD
image. The standalone LED diagnostic remains available with `make rom`.

- **USB console** — The ROM monitor runs on the 68030. Use it to test RAM, inspect memory, load an image and start it. The NetBSD diagnostic polls the same console.
- **SD update** — Park the monitor with `sd` on CDC 0. [Upload a boot image](docs/management.md#firmware-and-ownership) over CDC 1 to the inactive slot. The uploader leaves root alone. A mounted SD root blocks updates and remote reset.
- **ROM update** — [Program the socketed flash](docs/management.md#rom-update) from the monitor through management CDC 1. Leave JP4 open for write protection. Keep an external programmer and a verified spare.
- **USB management** — [CDC 1 on J4](docs/management.md#find-and-open-both-ports) talks to the RP2354B while CDC 0 carries the console. Check status with `?`. With JP3 fitted, send [`RESET 68030`](docs/management.md#remote-reset) followed by a newline to restart the board. Leave JP3 open for independent boot. The local LED works with both USB ports offline.
- **[Network](docs/network.md)** — NetBSD `pppd` uses UART1 through the RP2354B. J6 accepts a 3.3 V USB serial adapter for a Linux peer or an ESP32-C3 Wi-Fi carrier. Both paths have virtual tests. Physical tests remain open.

## NetBSD boot target

[Clean build verification](docs/verification.md) records the rebuild,
image checksums and emulated boots. Power faults, physical service timing and 25 MHz
qualification remain open. No physical boot
has been demonstrated.

The `leo68k` machine port reuses [NetBSD/m68k][m68k] startup and MMU code. [virt68k][virt] is a reference with a different device map. Follow the [build instructions](docs/netbsd.md#build-and-repeat) to reproduce the boot.

1. The ROM monitor reads an ELF kernel from microSD into DRAM.
2. All four kernels print before and after enabling the MMU. The diagnostic checks remapping and fault recovery.
3. The [SHELL build](docs/netbsd.md#single-user-shell) mounts FFS on `md0a` and runs NetBSD `/bin/sh` on the USB console. Tests exercise the clock, processes, emulated floating point and shell restart.
4. Run `make netbsd-sd` after the [build prerequisites](docs/netbsd.md#persistent-sd-root). SDROOT writes and syncs a file on `leosd0a`, then verifies it on a second cold boot.
5. Follow the [network build](docs/network.md#build-and-repeat) to run `make netbsd-network` and cross-build the gateway with `make esp32c3`. The console remains available during PPP loss and reconnection in simulation.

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
To edit the design, open [hardware/leo68k.kicad_pro](https://github.com/thomasdstewart/leo68k/blob/main/hardware/leo68k.kicad_pro) in KiCad 9.
The [seven-sheet schematic](docs/schematic.md) includes service access
and [98 numbered test points](docs/layout.md#finding-a-test-point). The [four-layer board](docs/layout.md) is routed with zero
open connections. Socket fit, signal integrity and manufacturing
qualification remain open.
Run `make check` to validate the project and generate review files in
`build/review/`. See the [hardware workflow](hardware/README.md) for setup,
CI and the limits of these checks.

## Bootstrap

The 68030 boots from socketed flash. Program the first monitor externally. Later updates can use the [USB service procedure](docs/management.md#rom-update).
It does not need the RP2354B to test memory. This sequence has only
been tested in simulation.

1. Build the ROM with `make monitor` and write
   `build/review/monitor/monitor.bin` to the flash chip.
2. At power-on, the 74-series logic initialises DRAM and releases
   the CPU.
3. The 68030 runs a destructive test of all 32 MiB of DRAM.
4. The LED shows the result. Steady means pass, and groups of 1–14
   blinks identify a failure.
5. The ROM monitor then starts on the 68030 and checks for the
   RP2354B. If it is absent, the monitor stops with the LED lit.
6. The monitor waits for the USB console to be opened. At the prompt,
   the LED blinks off briefly once a second.

The RP2354B passes console bytes between USB and the monitor. The
available commands are `help`, `dump`, `write`, `memtest`, `load`
(from microSD) and `go`. A second USB serial port talks to the
RP2354B itself. [USB management and recovery](docs/management.md) covers the reset command, SD uploader and socketed flash options.

For a memory test without the monitor, build `make rom` and write
`build/review/rom/leo68k.bin` instead.

See the [test ROM](docs/rom.md) and [ROM monitor](docs/monitor.md)
documentation for details.

## Licence

Leo68k is open source hardware.

- The hardware design in [hardware/](hardware/README.md) (KiCad schematics, PCB layout,
  symbols, footprints, rules, board and assembly outputs) is licensed under the
  [CERN Open Hardware Licence v2, Strongly Reciprocal](https://github.com/thomasdstewart/leo68k/blob/main/hardware/LICENSE)
  (`CERN-OHL-S-2.0`).
- Firmware, simulation, scripts, tests, other software and documentation are
  licensed under the [GNU General Public License v3.0 or later](https://github.com/thomasdstewart/leo68k/blob/main/LICENSE)
  (`GPL-3.0-or-later`).
- Third-party datasheets in [datasheets/](datasheets/README.md) keep their own
  licences.
