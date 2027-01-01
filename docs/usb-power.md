# USB-C supply and converters

**Engineering hold. Do not fabricate, populate or energise.** The supply
is part of the motherboard and runs along its north edge. J9 takes a
USB-C PD charger offering **fixed 20 V at 3 A** and a 60 W C-to-C cable.
J4 USB-C carries [console and management](management.md) only. The
68030 can start with J4 unplugged and JP2 fitted. Neither the RP2354B
nor a separate power processor participates in startup. [Board
power](power.md) covers the rails after the converters.

[Full schematic, supply on sheet 7](../hardware/leo68k.pdf)
· [Placement drawing](../hardware/leo68k-assembly.pdf)
· [Copper layers](../hardware/leo68k-board.pdf)
· [82 supply positions](https://github.com/thomasdstewart/leo68k/blob/main/hardware/supply/placement.csv)

```text
J9 ── U301 reverse-blocking breaker ── U302 5 V buck ─┬─ CPU, DRAM, logic
 │       ▲                                           ├─ U303 3.3 V LDO → clock
 U300 ───┘                                           └─ U306 3.3 V buck → I/O
 PD contract           U304 + U305 check clock and enable I/O
                       U306 PG + U307 hold U187 in reset
```

**There is no hold-up energy or managed shutdown.** Sync and halt before
unplugging. A sudden disconnect can lose SD writes. The hardware can
retry as voltages recover. It does not latch every fault. J1 is an
unpopulated rail test point. Never feed power into J1 or J4.

## Key findings

- **Use screened converters only.** The revised [voltage windows](#voltage-limits)
  separate the selected operating ranges from all three rail trips.
  The full catalogue ranges still overlap. Reject assemblies outside
  the specified limits, including at light load.
- **Isolation has 2.74 mV calculated 3V3 margin** at 110 µF and 1 µs.
  The [four-channel clamp](#power-loss-isolation) works independently of
  firmware. Its complete delay and effective capacitance need measurement.
- **Limit local air to 40 °C** and qualify forced cooling at maximum
  load. See [heat](#energy-and-heat) and the [clock receiver margins](layout.md#clock-integrity).
- **The breaker margin is tight.** The assumed trip range starts at 2.42 A
  against a 2.39 A demand.
- **The inlet clamp can exceed a pin limit.** D301 is specified to
  28.35 V in the worst corner against a 28 V ceiling. See [inlet
  protection](#inlet-protection).
- The inlet copper drops about 26 mV of the 200 mV path allowance.
- Keep 25 MHz disabled. The first article target is 16 MHz, JP2 only,
  with U4 reset or absent.

## Prototype input envelope

For the first article use a protected, current-limited fixed 20 V / 3 A
PD source and a known cable. Require **19–21 V at J9 under load**
after negotiation. This is tighter than the general cable budget below.
Verify the source and cable envelope separately, including attach,
detach and load steps, before powering the board. No unrestricted
chargers, powered accessories or surge exposure.

- At 19 V less 0.2 V path drop, 42.5 W takes 2.261 A. Allow up to
  0.100 A extra peak. The 2.361 A ceiling leaves 59 mA against a
  **screened** 2.42–2.96 A U301 trip. At 17.8 V the same peak
  exceeds the lower trip. Reject unknown R312 trip limits, simultaneous
  input charging and converter start, or either efficiency below 90%.
- Limit the **positive peak to 26 V** at U300.24 and U301.5 including
  uncertainty and cable/board ringing. This project limit reserves
  2 V below absolute maximum. Require all negative, CC and unpowered
  pin limits too. The [TVS](#inlet-protection) cannot enforce this
  envelope. Require source and path evidence or revise the inlet.
- Keep J1 and external rails open. Remove J10 programming power,
  debug probes and powered peripherals. Connect J4 only in its
  [data role](management.md). With J9 off, test each permitted
  interface separately under current limit. Stop on a rising rail,
  reverse current beyond specified off leakage, or a driven pin
  outside its unpowered ratings. Require rails discharged below
  0.8 V before refitting cables or socketed parts.
- Require the [selected rail windows](#voltage-limits), 15–26 µF
  effective C305, [isolation limits](#power-loss-isolation) and
  [forced cooling](#energy-and-heat). Stop above 40 °C local air,
  at a junction estimate of 115 °C or the lower device limit,
  on clock loss without inhibition or on any rail excursion.

`scripts.electrical.protected_source` tests the input requirements.
These are conditions for a supervised prototype. They give no
protection guarantee for a charger fault or an IEC transient.

## Power budget

The [rail budget](power.md#supply-calculations) estimates 32.02 W at
16 MHz and 34.69 W at the upper stress case. Keep the 25 MHz option on
hold. Budget the maximum rail allocations together, including 0.2 A on
AUX for X1, U2, U6 and the clock detector. Assume each buck is at least 90%
efficient under this load. Confirm against parts and copper.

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

## Inlet

### PD contract and one-time configuration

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
  and check again after a cold start. Use the [fixture checks](sourcing.md#j10-fixture-and-acceptance)
  and archive the approved image and readback for each board. J10 has no SWD function.
- Set `SNK_PDO_NUMB=10b`, PDO1 to mandatory 5 V / 0.5 A (0001b),
  PDO2 to 20 V (400 × 50 mV) / 3 A (1011b), PDO3 disabled,
  `POWER_OK_CFG=10b`, `POWER_ONLY_ABOVE_5V=1` and `REQ_SRC_CURRENT=0`.
  Verify the actual RDO and PS_READY using a PD analyser. A charger
  marked 60 W that lacks this fixed profile cannot start the board.
- Q300 and Q301 each inhibit EF_EN unless both VBUS_EN_SNK and
  POWER_OK2 sink current. POWER_OK2 alone can remain active on detach
  (p. 8). The independent input window rejects a factory 15 V PDO2.
  Do not assume the analogue window verifies negotiated current.

### Input breaker

U301 is a [TPS259474L, SLVSFC9C pp. 4–10, 29–32, 39, 60–61 and 73](https://www.ti.com/lit/ds/symlink/tps25947.pdf).
R306–311 set nominal UV, OV and output-good rising trips of 17.16,
21.72 and 17.04 V. R312 sets the latch-off breaker. ITIMER is open
for minimum delay. C303 gives about 0.91 V/ms nominal, or about
80 mA into 88 µF. PG clamps V_EN during charging. D300 limits
negative excursions at OUT. Qualify actual transients and CC faults
before release. Check reverse leakage with J4 attached.

### Inlet protection

J9 VBUS runs to PD20 and U301. D301 sits on the underside beside the
right VBUS via bank. It returns directly to In1 through two vias.
[TI TVS2200, SLVSED5C pp. 3, 5–6](https://www.ti.com/lit/ds/symlink/tvs2200.pdf)
assigns 1–3 and the thermal pad to ground, 4–6 to input. The 22 V
standoff exceeds the 21 V source ceiling. Add 105 pF typical to 4.8 µF
nominal before the breaker. Measure the total including J9, device and
layout capacitance. Maintain the 10 µF limit.

**Conditional protection only.** For an 8/20 µs positive pulse at 24 A,
zero initial bias and 27 °C, the maximum clamp is 27.7 V. That leaves just
0.3 V to the 28 V ceiling at [U300 VDD, DS12499 p. 27](https://raw.githubusercontent.com/usb-c/STUSB4500/master/Doc/stusb4500_datasheet_v7.pdf)
and [U301 IN, SLVSFC9C p. 7](https://www.ti.com/lit/ds/symlink/tps25947.pdf).
At 35 A, 22 V initial bias and 125 °C the specified maximum is **28.35 V**.
Negative strikes can also violate pin limits. D300 only protects OUT.
Include cable ringing, trace inductance and actual shield return. Define
the exposure and revise protection if necessary before release. No IEC pass claimed.

D302 and D303 sit behind J9 on CC1 and CC2. Each CC trace has one via
to its bidirectional clamp and a separate ground via. [TPD1E10B06,
SLLSEB1G pp. 3–5](https://www.ti.com/lit/ds/symlink/tpd1e10b06.pdf)
gives ±5.5 V working range, 12 pF typical and a 10 V positive clamp
at 1 A, 8/20 µs. Check both signs against CC and CCxDB limits and
verify PD signalling in both orientations. A sustained VBUS-to-CC
short can destroy these parts. Qualify or add fault isolation before release.

### Inlet copper

`scripts.integrated_drop` rasterises the largest connected portion of
each filled inlet plane. It solves the resistor mesh between equipotential
via banks with 0.2 mm contact radii. Assume 35 µm copper at 70 °C and
0.588 mΩ/square as in the [rail model](power.md#routed-distribution). Compare two
grid sizes. The values below include neither the outside traces, pads and
via barrels nor J9, U301, return current or supply dynamics.

| In2 section | Feed / load contacts | 6 cells/mm, mΩ | 10 cells/mm, mΩ | 2.39 A, finer grid | 3 A, finer grid |
| --- | ---: | ---: | ---: | ---: | ---: |
| J9 to IN of U301 | 5 / 4 | 1.414 | 1.396 | 3.34 mV | 4.19 mV |
| OUT of U301 to U302 | 4 / 6 | 9.360 | 9.674 | 23.12 mV | 29.02 mV |
| Sum | | 10.774 | 11.070 | 26.46 mV | 33.21 mV |

At 2.39 A the two estimates differ by 0.71 mV. The finer grid implies
63 mW on these sheets. Recheck the complete 0.2 V and 1 W path budgets
with connector resistance, breaker, charging currents and thermal limits.

## Startup, clock and reset

These are nominal values. The [voltage limits](#voltage-limits) below
show where the tolerances break the sequence.

1. U302 [LMZ23610 pp. 3–5, 19–23](https://www.ti.com/lit/ds/symlink/lmz23610.pdf)
   bucks 20 V to VCC. It uses 5.40 kΩ over 1 kΩ for 0.795 × 6.4 = 5.088 V nominal.
   Require ≥30 µF effective on IN20, check output ESR and ripple with
   C311–313 and the logic capacitors. Specify 0.1% total
   resistors for feedback and threshold dividers. Even ideal resistors
   give 4.960–5.216 V across the reference range. That overlaps both
   U187's 4.9763 V maximum rising trip and the high cutoff below.
   Accept 5.05–5.12 V at U302 and the monitor over the entire load range.
2. C305 must retain 15–26 µF. At 60 µA, the estimated fastest VCC
   ramp is 6.42 × 0.060 / 15 = 0.0257 V/ms. U303
   [TPS7A20 pp. 3–7](https://www.ti.com/lit/ds/symlink/tps7a20.pdf)
   follows VCC. Allow 1.15 ms starting at 3.6 V and 10 ms for
   [X1](qualification.md#clock-and-crystal). That puts clock startup
   near 3.89 V. Verify tracking, slow input operation, startup and
   reverse current in hardware. The [MC68030 clock requirement](parts.md#clock-and-reset)
   applies **before VCC reaches 4.75 V**, even with reset asserted.
3. U304 [SN74LVC1G123 pp. 1, 12](https://www.ti.com/lit/ds/symlink/sn74lvc1g123.pdf)
   retriggers from CLK.0 through [R317, 390 Ω](layout.md#clock-tap).
   This tap precedes R70 and R71. An open resistor downstream can
   leave U304 retriggering without a valid CPU clock, so verify U1.E1
   independently during bring-up. The 10 kΩ / 470 pF network
   targets a 1–5 µs missing-edge timeout. It cannot certify frequency,
   skew or duty cycle. U305 uses the
   [TPS3700 pp. 3, 6–7, 10–11](https://www.ti.com/lit/ds/symlink/tps3700.pdf).
   U305 OUTB pulls V_EN down above 4.40 V without retriggers. Q302
   adds the 49.9 kΩ leg when clock is present, raising the nominal
   trip to 5.20 V. Check startup transients and repeated retries with
   clock absent. OUTA only enables U306 above nominal 4.92 V.
4. U306 [TPS62130A pp. 3–6, 9–10, 14–17](https://www.ti.com/lit/ds/symlink/tps62130.pdf)
   bucks VCC down to 0.8 × 4.17 = 3.336 V. L300 is 1 µH. Qualify
   saturation, ripple and effective output capacitance. C320 gives
   about 11 ms soft start. The A variant pulls PG low when disabled
   with input power. Its rising threshold can be as low as 92%, so
   U307 adds independent trips at nominal 3.310 and 3.4125 V. Require
   3V3 slew ≤0.8 V/ms. At 2.7 µA into ≥12 nF effective C320, even a
   0.68 tracking ratio and 4.18 divider gain give 0.640 V/ms. This
   extrapolates the 350 mV tracking point. Verify the actual slope,
   startup into pre-bias and current limiting below 0.5 V.
5. U306 PG and all four open drains of U307 share MR# with SW1 and JP1.
   [U187 and the reset path](local.md#power-and-external-reset)
   supply the reset delay. Clock loss also inhibits U302. Verify trip
   tolerance, hysteresis, propagation and restart with the actual
   load. The 3V3 monitor signals reset, it cannot disconnect a failed
   regulator. Verify protection against a shorted high-side switch.

See [clock tap loading](layout.md#clock-tap) for the branch that feeds
U304 and the [supply section](layout.md#supply-section) for the copper
around both bucks.

## Voltage limits

Run `make layout`, then `/usr/bin/python3 -m scripts.electrical`.
Use the exported divider values. Sweep independent ±0.1% total resistor
errors, both reference limits and both signs of input bias. The formula
is Vref × (1 + Rtop/Rbottom) ± Ibias × Rtop. Add the parallel shunt
conductance for Q302 on. Assume ideal switches. These are sensitivity
ranges, excluding noise, leakage, drift outside the resistor allowance,
trace loss and dynamic line/load error.

| Node | Calculated V | Input to the calculation |
| --- | ---: | --- |
| U301 enable, OV, PG | 16.872–17.535, 21.355–22.195, 16.728–17.439 | TPS259474L pp. 8–10, 1.183–1.223 V, 100/100/300 nA |
| U302 VCC | 4.952–5.225 | LMZ23610 pp. 3–5, 0.775–0.815 V, 5 nA typical only |
| U305 I/O enable | 4.859–4.981 | TPS3700 pp. 6–7, 0.396–0.404 V, 25 nA |
| U305 veto without / with clock | 4.347–4.454 / 5.139–5.265 | Same rising range, 15 nA |
| U306 3V3 | 3.278–3.398 | TPS62130A pp. 5–6, initial 0.788–0.8128 V, 100 nA |
| U306 PWM / power save | 3.268–3.404 / 3.251–3.438 | Same data sheet p. 6, 0.7856–0.8144 / 0.7816–0.8224 V |
| U301 PG falling on IN20 | 15.211–15.916 | TPS259474L pp. 10–11, 1.076–1.116 V, 300 nA |
| U307 VCC low | 4.922–4.958 | R332/R333, 9.76 kΩ / 10 kΩ |
| U307 3V3 low | 3.299–3.321 | R328/R329, 3.24 kΩ / 10 kΩ |
| U307 3V3 high | 3.401–3.424 | R330/R331, 3.65 kΩ / 10 kΩ |

The comparator bias specifications use other test voltages. Confirm them
near the trip points. Do not combine independent worst cases into a
prediction for one specific device.

- **Cold attach.** Even 15 V +5% is below minimum enable. At 17.8 V
  there is 265 mV over maximum enable and at 21 V there is 355 mV
  below minimum OV. Both sink outputs, the correct RDO and PS_READY
  still need checking. Voltage alone cannot reject an under-rated 20 V
  source. Require [J10 programming and readback](sourcing.md#j10-fixture-and-acceptance).
  At R312 = 1.24 kΩ the assumed 2.42–2.96 A breaker window is tight
  against 2.39 A. Do not extrapolate a guarantee from the 750 Ω and
  1.65 kΩ test points. Charging 88.047 µF at 0.91 V/ms adds 80 mA.
  Verify PG prevents overlap with converter startup.
- **Clock first.** At 60 µA, maximum divider gain 6.411 and 15 µF
  retained on C305 give 0.02564 V/ms. From 3.6 V allow 1.15 ms for
  U303 plus 10 ms for X1, reaching 3.886 V. Require 15–26 µF over
  bias, ageing and temperature. At 10 µF the 0.03846 V/ms ramp misses
  the allocation. Absence of edges lowers the static cutoff below
  4.75 V but stored energy, retriggering and startup overshoot remain
  unbounded.

### Converter selection

Use the fitted feedback values. Select U302 for 793–797 mV effective
feedback and U306 for 803.5–805.5 mV across temperature, including
power save. After the divider and bias sweep, allow a further ±9 mV on
VCC and ±10 mV on 3V3 for line/load change, ripple and uncertainty.
That gives **5.0576–5.1184 V** and **3.3323–3.3772 V**. Reject outside
5.05–5.12 V and 3.33–3.38 V including transients at the converter and
monitor. Verify at both supervisor inputs too. The 5.139 V minimum
clock veto assumes ideal Q302, so measure that cutoff on each assembly.
These are procurement and final test requirements. No vendor bin or
yield is assumed. If the selection cannot be supplied, change the
feedback solution and repeat the sweep before release.

U308 is the six-pin [REF3425, SBAS804G pp. 3–6 and §9.2.2.1](https://www.ti.com/lit/ds/symlink/ref34.pdf).
Connect force to sense at each end, EN to IN, with C325 at the input
and C326 retaining ≥0.1 µF at the output. Require ±0.15% total at
U307 after assembly, including ground difference, ageing, 0.05%
initial accuracy and up to 6 ppm/°C drift. Allocate ±3 mV input
error including ±2 mV comparator offset and common-mode effects, plus
±25 nA per divider for bias and leakage. Check the resulting limits
at actual trip voltages in both directions. No hysteresis credit.
See [TLV9024, SNOSDA3H pp. 5–7, 13–14 and 21](https://www.ti.com/lit/ds/symlink/tlv9024.pdf)
for the PW pinout, open drains, fail-safe inputs and timing.

### Power-loss isolation

U307.5 compares VCC, .7 monitors V_EN directly, .9 checks low 3V3
and .10 checks high 3V3 with reversed polarity. Outputs .1, .2, .13
and .14 can each pull TP7 low. U306 PG still holds reset during
initialisation. The previous falling threshold could reach only 3.268 V,
less than the 3.270 V needed even before propagation. The new circuit
removes the Q303 gate dependency. No RP2354B command or clock edge
is needed for the asynchronous clear path.

- **Input loss.** With 100 kΩ / 24 kΩ and net pin current from −10 to
  +30 µA into V_EN, require 2.51–5.0 V when enabled, ≤1 V when
  clamped. Include U302 EN hysteresis current. Require U301 PG to drop
  on loss of IN20. At 30 µF retained, 15.211 V down to an assumed 10 V
  regulation floor leaves 46.37 µs at 42.5 W constant power, from
  C × (Vstart² − Vend²) / (2P). Compare 12 µs typical PG deglitch plus
  the isolation time. Verify PG as its own supply disappears. No
  reliance on PG alone, including for overcurrent. See
  [TPS25947 pp. 7–11, 40–41](https://www.ti.com/lit/ds/symlink/tps25947.pdf)
  and LMZ23610 p. 5.
- **Rail loss.** From the lowest trip allow another 5 mV at the
  comparator input to develop overdrive, then ≤1 µs total to high
  impedance. Subtract path error including ESR and ground, then
  I × time / C. C327 and C328 add 44 µF nominal directly to 3V3.
  Require 110–200 µF effective directly connected, without relying on
  removable loads or capacitance behind R35 or the core converter.
  Check fitted modules against the 200 µF ceiling and verify stability.
  TPS62130A table 9-2 tests nominal combinations up to 200 µF at 1 µH.
  The [inrush budget](power.md#supply-calculations) includes additional
  downstream and removable capacitance and does not qualify the loop.

| Rail | Minimum trip | Overdrive allowance | Path | Load and effective C | Spare above minimum at 1 µs |
| --- | ---: | ---: | ---: | --- | ---: |
| VCC | 4.92156 V | 9.89 mV | 80 mV | 7.25 A, ≥750 µF at C311–313 | 72.00 mV above 4.75 V |
| 3V3 | 3.29937 V | 6.625 mV | 20 mV | 2.2 A, ≥110 µF | 2.74 mV above 3.25 V |

**3V3 sensitivity.** The exported netlist gives 158.0 µF nominal
directly between 3V3 and GND, compared with 172.3 µF in the broader
startup model. The directly connected bank must retain at least 69.62%
of nominal under bias, temperature, tolerance and ageing. At nominal
that leaves only 42 µF for added modules under the 200 µF limit.
Check the maximum actual sum including positive tolerance. The 100 µF
startup allowance does not give permission to add 100 µF. Start with
removable modules disconnected. Avoid adding bulk until the actual
range and converter stability are known.

At the 1.70 A running allocation the same calculation leaves 7.29 mV
at 1 µs and reaches zero headroom at 1.472 µs. At 2.2 A it reaches
zero at 1.137 µs. Keep the 1 µs and 2.2 A limits. A lower average
load cannot guarantee the instantaneous draw during collapse. Verify
delay, ESR and discharge under the [rail checks](power.md#dc-simulation).

Allocate 450 ns for the divider and U307, 400 ns for U187, and
150 ns through U143, U136, U135, U144, U170, U147, U188, U177 and
U195 to U189/U190 high impedance. U307's 100 ns at 100 mV and
[U187's 250 ns MR delay, pp. 6–7](https://www.ti.com/lit/ds/symlink/tps3890.pdf)
are typical under different conditions. Neither guarantees this budget.
Check MR# low ≥1 µs and ≥100 µs for full CT discharge. Shorter dips,
fast shorts, reference failure, upstream back-feed and a failed high-side
switch require separate fault tests. Reset cannot prevent overvoltage.
The 3V3 corner **fails** at 1.2 µs. A failed screen requires more
retained charge or faster isolation before freeze.

## Energy and heat

- **Energy.** At 21 V the nominal 4.8 and 88.047 µF banks store
  1.058 and 19.414 mJ. A continuously connected 1 kΩ path alone would
  take 15.7 and 287.7 ms to reach 0.8 V. Verify the actual switched
  discharge and resistor pulse ratings. At 22.195 V a 1 kΩ load
  dissipates 0.493 W. Use derated parts. Neither RC calculation includes
  energy from the source. The [D301 hot clamp](#inlet-protection)
  can exceed 28 V by 0.35 V even before parasitics. Define the surge
  envelope and change the protection if that corner is required.
  There is no shutdown reserve for an SD write.

**Cooling specification.** Keep local air ≤40 °C with forced flow across
U302, U303 and U306. Start qualification at 225 linear feet/minute
(1.14 m/s). Require junction estimates below 115 °C or the part limit
if lower. Keep at least 45 W of enclosure heat rejection. Verify with
all loads active and stop on fan loss. No automatic fan interlock is
fitted. The numbers below are conditional calculations using Tj = Tair
+ loss × effective thermal resistance.

| Device | Loss | Required or assumed K/W | Estimated junction |
| --- | ---: | ---: | ---: |
| U302 | 4.149 W at 37.345 W out, 90% | ≤17 | 110.54 °C |
| U303 | 0.256 W at 118.6 mA plus 1 mA bias allowance | 187.1 | 87.85 °C |
| U306 | 0.847 W at 2.2 A, 90% | 45 | 78.12 °C |

Solving the same loss equations for the 115 °C stop gives a common
efficiency boundary of 89.45% at 40 °C and a local air boundary of
44.46 °C at 90%. U302 limits both. These are calculated sensitivities.
Retain ≥90% efficiency, forced air and the 40 °C local limit.

The U302 budget retains 200 mA for AUX input sizing. Limit actual AUX
to 100 mA running and 118.6 mA during startup. A sustained 200 mA fails
the thermal screen. At 87% converter efficiency or 45 °C local air the
module misses its target too. Require measured cooling performance on
this PCB. LMZ23610 p. 4 and §10.3 use heavier outer copper and 210 vias.
See TPS7A20 DBV pp. 5–6 and TPS62130A pp. 5–6 for the package data.

With L300 ≥0.8 µH hot and ≥2 MHz full-load PWM, 5.25 V to 3.25 V
gives 0.774 A peak-to-peak and 2.587 A peak at 2.2 A. Require hot
saturation current ≥3 A and DCR ≤40 mΩ (about 0.196 W copper loss
including ripple). Check core loss and actual frequency. FSW is grounded
for 2.5 MHz typical. Reject 1.25 MHz operation at this load. See
TPS62130A pp. 12–16 and the [L1 limits](power.md#regulator-and-reset).

## Checks and simulation

```sh
make check-schematic erc drc
/usr/bin/python3 -m scripts.integrated_review
/usr/bin/python3 -m scripts.integrated_drop
/usr/bin/python3 -m scripts.electrical
python3 -m unittest discover -s tests -p test_integrated.py
```

The supply has nine ICs, 34 resistors, 29 capacitors, three MOSFETs,
four diodes, one inductor and two connector footprints. The placement
CSV gives mm from KiCad (50, 20). Subtract 10 from X for the left edge.
The supply uses passive pin types for connectivity checks and retains
rail flags at J1.

**Digital simulation.** The local and interface gate lists receive a
falling SUP_OK during reads and writes at 13 different phases each,
both with and without ACK after the offer. All 52 cases disable
BUS_OE# and READ_OE#, clear the handshake and return idle without
another CPU tick. This checks logic after supervisor assertion.
The propagation budget above still requires measurement.

**Simulation scope.** The tests check the net boundary, pin maps,
contract gates, DC limits, startup estimates, reset network and
placement, clamps and routing. The inlet sheet model covers DC copper
loss only. There is no time-domain converter, PD, thermal, EMC or
power-loss simulation. These calculations do not establish converter
stability.

## Bench checks — open

No measurements exist. Before release confirm exact supplier codes, the
NVM process, capacitor derating, divider tolerances and fault energy.
Resolve the narrow trip margins and any unsafe rail decay. Then use
isolated, current-limited loads before connecting the logic. Record
parts, lots, temperature, probe loading and scope captures. See the
[layout checks](layout.md#bench-checks--open) for inspection and fit.

| Probe and procedure | Pass limits |
| --- | --- |
| PD analyser at J9, U300.16/.20, U301.1/.3/.6. Reverse cable, try 5 V, 15 V, 20 V below 3 A, correct 20 V and hot detach. | No main power on mismatch, IN20 below 0.2 V after discharge. Only a valid 20 V / 3 A contract enables the path. Stay within 3 A in normal service and check reverse current against device limits. |
| Kelvin probe J9 VBUS, U301.5/.6 and U302.1 to local grounds under 2.39 A input and load steps. Thermal soak the breaker, module, L300 and vias. | Complete onboard path ≤0.20 V and within the 1 W allowance. U302 ≥17.8 V at the low corner. All parts within qualified junction, ripple and current limits. |
| With an approved transient fixture, monitor J9 CC1/2, U300.24 and U301.5 on attach, reverse, detach and controlled strikes. Start below the agreed stress and stop before a pin limit. | VBUS ≤26 V at both ICs for the prototype and all pins within positive and negative limits. Correct negotiation, no false enables, damage or leakage change. No release without a defined stress profile. |
| Sweep and step all loads together. Scope C305, J1.1/.5/.7, TP2–4, U1.C6, X1 and R35. Log hot and cold starts. | VCC 4.75–5.25 V in operation, AUX 3.135–3.465 V, R35 3.25–3.465 V. No nuisance trip. Meet the efficiency, thermal and slew allocations above and all junction limits. |
| With current-limited rails, sweep line, hot/cold, no load through full load, light-load mode and steps. Capture U302 FB, U306.5, C305, C320, C326 and U307.4–11. Repeat with JP2 alone and U4 absent. | Meet selected converter and trip ranges, VREF 2.49625–2.50375 V, no false release, chatter or overshoot. Record effective capacitance and ESR under bias. |
| Interrupt J9, force clock loss and ramp down each rail separately during reads and writes. Trigger at 5 mV overdrive at U307. Probe TP7, U187.6, U144.15, U189.19, U190.1 and both data directions with weak bias to detect high impedance. | Meet all three delay allocations and ≤1 µs to actual high impedance. Confirm MR# duration and CT discharge, reset before invalid voltage and safe restart. Reject an earlier loss of regulation. |
| Kelvin probe U302 output, U305 inputs, U307 inputs and R35. Sweep hot/cold load and inject slow ramps and fast input loss. Deskew MR#, TP10, U189.19, U190.1 and TP104. | Meet the screening windows above with uncertainty. Reset and isolate before R35 falls below 3.25 V or VCC below 4.75 V. No simultaneous drive or false ACK. |
| Instrument U301–303, U306, L1 and L300 during load steps and enclosure soak. Log breaker current and both sides of D301 under approved stresses only. | At thermal equilibrium, meet the cooling table and hot L300 limits including uncertainty. Junctions below the lower of rated limits and 115 °C, no saturation, latch on overload, U300/301 below 28 V and all pins within ratings. |
| Stop and restart CLK.0. Capture TP21–24, U1.E1, U304.5, U305.6, TP7–11, U1.F12/H2. | Without clock VCC stays below 4.75 V. Require 1–5 µs detector timeout, 40–80 ns period, 19–61 ns phases, ≤4 ns edges and positive [signed clock margins](clock-pairs.md#short-paths). RESET stays low ≥100 µs and ≥520 clocks after valid power, HALT high at release. |
| Unplug at each ramp stage and under load, interrupt an SD write, inject undervoltage and overload. Scope U301.3, U307.1/.7, U189.19, U190.1, TP10 and TP104. | MR# asserts and bus drivers isolate before unsafe levels. No back-power, spurious ACK, uncontrolled restart or excessive rail voltage. Breaker must latch on overcurrent. Verify recovery from the last valid boot slot. Redesign if decay is too fast. |
| With J4 attached both ways, remove J9 during negotiation, reset, SD upload and slot activation. Repeat with J4 only and with JP2 fitted and U4 absent. Monitor J4 VBUS, J9, IN20, TP2–4 and J5 CS/CLK. | No reverse feed or unsolicited bus activity. IN20 <0.2 V after discharge. Only a complete verified image may boot. Read back the old and new slots and check recovery. |
| Finally fit only JP2 at 16 MHz, leave J4 unplugged, hold U4 reset or omit it and run the [independent diagnostic](bringup.md#bench-checks--open). | Normal vector fetch, two full 32 MiB passes and LED1 pass indication without RP firmware. |
