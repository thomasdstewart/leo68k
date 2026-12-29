# Revision D · onboard USB-C power

**14P–R · engineering hold. Do not fabricate, populate or energise.**
Use one four-layer 220 × 155 mm motherboard. J9 takes a USB-C PD
charger offering **fixed 20 V at 3 A** and a 60 W C-to-C cable. J4
Micro-B still carries [console and management](management.md). The
68030 can start with J4 unplugged and JP2 fitted. Neither the RP2354B
nor a separate power processor participates in startup.

[Full schematic, supply on sheet 7](https://github.com/thomasdstewart/leo68k/blob/main/hardware/rev-d/schematic.pdf)
· [Placement drawing](https://github.com/thomasdstewart/leo68k/blob/main/hardware/rev-d/placement.pdf)
· [Copper layers](https://github.com/thomasdstewart/leo68k/blob/main/hardware/rev-d/board.pdf)
· [78 added positions](https://github.com/thomasdstewart/leo68k/blob/main/hardware/rev-d/placement.csv)

```text
J9 ── U301 reverse-blocking breaker ── U302 5 V buck ─┬─ CPU, DRAM, logic
 │       ▲                                           ├─ U303 3.3 V LDO → clock
 U300 ───┘                                           └─ U306 3.3 V buck → I/O
 PD contract           U304 + U305 check clock and enable I/O
                       U306 PG + U307 hold U187 in reset
```

The [14K fixture](usb-power.md) and its firmware remain C references.
The [first D design](https://github.com/thomasdstewart/leo68k/tree/f544c4d/hardware/rev-d)
needed 266 extra positions and a 110 mm extension. Removing the STM32,
precharge and bypass banks, shunts and ten large capacitors reduces the
extension to 20 mm after placement changes. **There is no 100 ms hold-up or managed shutdown.**
Sync and halt before unplugging. A sudden disconnect can lose SD writes.
The hardware can retry as voltages recover. It does not latch every fault.
J1 is an unpopulated rail test point. Never feed power into J1 or J4.
The [C fabrication files](../hardware/jlcpcb/README.md) cannot build D.

## 14P · limits and calculations

The [logic load model](power.md#harness-and-thermal-limits) estimates
31.78 W at 16 MHz and 34.45 W at the upper stress case. Keep the 25 MHz
option on hold. Budget the maximum rail allocations together, including
0.2 A on AUX for X1, U2 and the new clock detector. Assume each buck is
at least 90% efficient under this load. Confirm against parts and copper.

| Quantity | Calculation or allocation |
| --- | --- |
| 3V3 buck input | 3.465 V × 2.2 A / 0.90 = 8.47 W |
| U302 load | 5.3 A logic + 0.2 A LDO + 8.47 W / 4.95 V = 7.21 A. Allow additional charging current and verify thermal derating of the 10 A module |
| Supply | (5.25 V × 5.5 A + 8.47 W) / 0.90 + 1 W control and path allowance = 42.49 W |
| Low input | 19 V source less 1 V cable and 0.2 V path gives 17.8 V and 2.39 A. Check both the voltage and loss allocations |
| Breaker | 3334 / 1240 = 2.689 A nominal. Assumed ±10% gives 2.42–2.96 A. The lower margin is only about 33 mA. The exact trip range, load steps, inrush and source response need qualification |
| Heat | Budget at least 45 W enclosure dissipation. U303 alone can dissipate about 0.4 W. Check pad, copper and junction temperatures under simultaneous loads |

A direct 5 V, 3 A connection gives only 15 W. Even 5 V at 5 A gives
25 W. The STUSB4500 negotiates a higher **voltage**. U302 converts it
to the higher current needed on VCC. A linear regulator for the 2.2 A
I/O rail would waste about 3.7 W at nominal voltage. Only the small
clock load uses a linear regulator.

## 14Q · circuit

### Inlet and one-time configuration

- U300 uses [STUSB4500 DS12499 Rev 7 pp. 4–9, 11–13, 19–23, 25 and 32](https://raw.githubusercontent.com/usb-c/STUSB4500/master/Doc/stusb4500_datasheet_v7.pdf).
  J9 powers VDD directly. CC1DB and CC2DB connect to their CC pins.
  Leave data pins open. C300 and C304 present 4.8 µF nominal to the
  source before D301 and parasitics. Keep the total ahead of the breaker
  below 10 µF. C301 and
  C302 decouple internal regulators. R300 and R301 provide 1 kΩ
  discharge paths on opposite sides of U301. Rate each for ≥0.5 W.
- **Factory defaults are unsuitable.** With only current-limited 5 V
  at J9, contact J10 pads 1 SCL, 2 SDA and 3 GND. Use an external
  3.3 V I²C fixture with pull-ups, address 0x28. Never power the board
  through these pads. Save the original NVM, preserve unrelated fields,
  use the ST programming procedure, verify readback, disconnect fully
  and check again after a cold start. Use the [14S fixture checks](rev-d-sourcing.md#j10-fixture-and-acceptance)
  and archive the approved image and readback for each board. J10 has no SWD function.
- Set `SNK_PDO_NUMB=10b`, PDO1 to mandatory 5 V / 0.5 A (0001b),
  PDO2 to 20 V (400 × 50 mV) / 3 A (1011b), PDO3 disabled,
  `POWER_OK_CFG=10b`, `POWER_ONLY_ABOVE_5V=1` and `REQ_SRC_CURRENT=0`.
  Verify the actual RDO and PS_READY using a PD analyser. A charger
  marked 60 W that lacks this fixed profile cannot start D.
- Q300 and Q301 each inhibit EF_EN unless both VBUS_EN_SNK and
  POWER_OK2 sink current. POWER_OK2 alone can remain active on detach
  (p. 8). The independent input window rejects a factory 15 V PDO2.
  Do not assume the analogue window verifies negotiated current.
- U301 is a [TPS259474L, SLVSFC9C pp. 4–10, 29–32, 39, 60–61 and 73](https://www.ti.com/lit/ds/symlink/tps25947.pdf).
  R306–311 set nominal UV, OV and output-good rising trips of 17.16,
  21.72 and 17.04 V. R312 sets the latch-off breaker. ITIMER is open
  for minimum delay. C303 gives about 0.91 V/ms nominal, or about
  80 mA into 88 µF. PG clamps V_EN during charging. D300 limits
  negative excursions at OUT. [D301–303](rev-d-routing.md#inlet-protection)
  protect the inlet. Qualify actual transients and CC faults in 14T. Check reverse leakage with J4 attached.

### Startup, clock and reset

1. U302 [LMZ23610 pp. 3–5, 19–23](https://www.ti.com/lit/ds/symlink/lmz23610.pdf)
   uses 5.40 kΩ over 1 kΩ for 0.795 × 6.4 = 5.088 V nominal.
   Require ≥30 µF effective on IN20, check output ESR and ripple with
   C311–313 and the existing logic capacitors. Specify 0.1% total
   resistors for feedback and threshold dividers. Even ideal resistors
   give 4.960–5.216 V across the reference range. That overlaps both
   U187's 4.9763 V maximum rising trip and the high cutoff below.
   Screen or revise regulation. Target 5.09 ±0.04 V at U302 under load.
2. C305 must retain 15–26 µF. At 60 µA, the estimated fastest VCC
   ramp is 6.42 × 0.060 / 15 = 0.0257 V/ms. U303
   [TPS7A20 pp. 3–7](https://www.ti.com/lit/ds/symlink/tps7a20.pdf)
   follows VCC. Allow 1.15 ms starting at 3.6 V and 10 ms for
   [X1](qualification.md#clock-and-crystal). That puts clock startup
   near 3.89 V. Verify tracking, slow input operation, startup and
   reverse current in hardware. The [MC68030 clock requirement](parts.md#clock-and-reset)
   applies **before VCC reaches 4.75 V**, even with reset asserted.
3. U304 [SN74LVC1G123 pp. 1, 12](https://www.ti.com/lit/ds/symlink/sn74lvc1g123.pdf)
   retriggers from CLK.0 through R317. The 10 kΩ / 470 pF network
   targets a 1–5 µs missing-edge timeout. It cannot certify frequency,
   skew or duty cycle. U305 and U307 use the
   [TPS3700 pp. 3, 6–7, 10–11](https://www.ti.com/lit/ds/symlink/tps3700.pdf).
   U305 OUTB pulls V_EN down above 4.40 V without retriggers. Q302
   adds the 49.9 kΩ leg when clock is present, raising the nominal
   trip to 5.20 V. Check startup transients and repeated retries with
   clock absent. OUTA only enables U306 above nominal 4.92 V.
4. U306 [TPS62130A pp. 3–6, 9–10, 14–17](https://www.ti.com/lit/ds/symlink/tps62130.pdf)
   steps VCC down to 0.8 × 4.17 = 3.336 V. L300 is 1 µH. Qualify
   saturation, ripple and effective output capacitance. C320 gives
   about 11 ms soft start. The A variant pulls PG low when disabled
   with input power. Its rising threshold can be as low as 92%, so
   U307 adds a nominal 3.260–3.424 V window. Loss of V_EN turns Q303
   off, raising IO_OV to assert MR# while 3V3 is still charged. The
   low detector takes over as 3V3 collapses. Check gate thresholds
   and leakage over temperature against the [2N7002 data](../datasheets/jscj-2n7002.pdf).
5. U306 PG and both U307 outputs share MR# with SW1 and JP1.
   [U187 and the existing reset path](local.md#power-and-external-reset)
   supply the reset delay. Clock loss also inhibits U302. Verify trip
   tolerance, hysteresis, propagation and restart with the actual
   load. The 3V3 monitor signals reset, it cannot disconnect a failed
   regulator. Verify protection against a shorted high-side switch.

## Placement and automated evidence

The 20 mm strip across the north edge holds 77 supply positions.
R317 sits on the back beside TP21 in the logic area.
The [previous placement](https://github.com/thomasdstewart/leo68k/blob/1af9af0/hardware/rev-d/placement.pdf)
used 45 mm. Board height drops from 180 to 155 mm, saving 55 cm²
(13.9%). The mounting holes remain 5 mm from the edges, with centre
spacing of 210 × 145 mm. Update the enclosure drawing before drilling.

J9 and J10 move left. The clock circuitry sits near the middle, U302
near the rail pads and U306 and U307 to the right. U302's 15.62 mm
footprint box leaves 2.19 mm on each side of the strip. The generator
requires 1 mm between front supply boxes and reserves both top corners.
Only J9 may overhang the board. The position table includes rotation
in KiCad degrees so the switch pad on L300 faces U306.

**Placement calculation.** The straight line from U302 pin 11 to J1
pin 1 falls from 39.7 to 19.7 mm. The first 155 mm trial put those
pads 65.8 mm apart. Moving U302 toward J1 lengthens the lower-current
protected 20 V feed instead. The wide path runs along the north edge
above the clock parts. See the [routed inlet model](rev-d-routing.md#dc-simulation)
and qualify temperature and coupling in 14T. These distances are between pad centres before routing.

```sh
python3 -m scripts.integrated
kicad-cli sch erc --exit-code-violations -o build/rev-d/erc.rpt build/rev-d/leo68k.kicad_sch
/usr/bin/python3 -m scripts.integrated_layout
cmp hardware/rev-d/placement.csv build/rev-d/placement.csv
python3 -m unittest discover -s tests -p test_integrated.py
```

KiCad 9.0.2 reports 557 footprints, no ERC or DRC violations,
no parity errors and zero opens. All 18,601 inherited tracks and vias match after
translation. The CSV gives mm from the top left. J9 faces north.
The added positions include eight ICs, 34 resistors, 25 capacitors,
four MOSFETs, four diodes, one inductor and two connector footprints.
Generated files live in `build/rev-d/`. The supply uses passive pin
types for connectivity checks and retains rail flags at J1.

**Simulation scope.** Nine tests check the net boundary, pin maps,
contract gates, DC limits, startup estimates, reset network and
placement, clamps and routing. The inlet sheet model covers DC copper
loss only. There is no time-domain converter, PD, thermal or
power-loss simulation. The old controller simulation applies to C only.

## Open validation

- **14R follow-up** See the [inspection and bench checklist](rev-d-routing.md)
  for inlet protection, tap loading, return paths, AUX drop, paste and fit.
- **14S–U** Confirm exact supplier codes, NVM process, capacitor
  derating, divider tolerances and fault energy. Resolve narrow trip
  margins and any unsafe rail decay before repeating Step 19.
- **Bench results are open.** No physical measurements exist. After
  review use protected dummy loads before connecting the logic.

| Probe and procedure | Pass limits |
| --- | --- |
| PD analyser at J9, U300.16/.20, U301.1/.3/.6. Reverse cable, try 5 V, 15 V, 20 V below 3 A, correct 20 V and hot detach. | No main power on mismatch, IN20 below 0.2 V after discharge. Only a valid 20 V / 3 A contract enables the path. Stay within 3 A in normal service and check reverse current against device limits. |
| Sweep and step all loads together. Scope C305, J1.1/.5/.7, TP2–4, U1.C6, X1 and R35. Log hot and cold starts. | VCC 4.75–5.25 V in operation, AUX 3.135–3.465 V, R35 3.25–3.465 V. No nuisance trip. Meet the efficiency, thermal and slew allocations above and all junction limits. |
| Stop and restart CLK.0. Capture TP21–24, U1.E1, U304.5, U305.6, TP7–11, U1.F12/H2. | Without clock VCC stays below 4.75 V. Require 1–5 µs detector timeout, 40–80 ns period, 19–61 ns phases, ≤4 ns edges and ≤0.5 ns skew. RESET stays low ≥100 µs and ≥520 clocks after valid power, HALT high at release. |
| Unplug at each ramp stage and under load, interrupt an SD write, inject undervoltage and overload. Scope U301.3, U307.1/.6, U189.19, U190.1, TP10 and TP104. | MR# asserts and bus drivers isolate before unsafe levels. No back-power, spurious ACK, uncontrolled restart or excessive rail voltage. Breaker must latch on overcurrent. Verify recovery from the last valid boot slot. Redesign if decay is too fast. |
| Finally fit only JP2 at 16 MHz, leave J4 unplugged, hold U4 reset or omit it and run the [independent diagnostic](bringup.md#bench-checks--open). | Normal vector fetch, two full 32 MiB passes and LED1 pass indication without RP firmware. |
