# Revision D · onboard USB-C power

**14P and 14Q · engineering design only. Do not fabricate, populate or energise.**
Use one four-layer motherboard. The user plugs a dedicated USB-C charger into
J9. J4 Micro-B still carries [console and management](management.md) over
two CDC ports. Leave J4 unplugged for independent boot. The power controller
has its own flash, clock and supply. Neither a USB host nor the RP2354B
can grant the initial power permit.

The [14K fixture](usb-power.md) is a historical design reference. Omit
its evaluation boards, Nucleo, comb, panel and cable. Fit components to
the motherboard itself, including three encapsulated switching regulators.
J1 is an **unpopulated internal test boundary**. Neither VBUS nor a bench
supply belongs on J1. The [Revision C package](../hardware/jlcpcb/README.md)
contains no D parts and remains on hold.

## 14P · limits and calculations

Use a certified isolated source offering **fixed 20 V at 4 A or more**
and a 5 A marked C-to-C cable. Reject 5 V, 15 V and 20 V at 3 A.
The [load model](power.md#harness-and-thermal-limits) totals 31.78 W
at 16 MHz and 34.45 W at 25 MHz. Keep JP2 fitted and JP1/3/4 open for
the first 16 MHz test. The faster case is for stress calculations only.

| Design allocation | Bound |
| --- | --- |
| Simultaneous VCC, AUX, 3V3 | 5.3, 0.2, 2.2 A at 5.25, 3.465, 3.465 V gives 36.141 W |
| Input | (36.141 + 4 W local) / 0.80 + 3 W control and bleed = 53.18 W |
| Low input | 19 V source less 1 V cable and 1.5 V path gives 16.5 V, 3.223 A |
| Path at 3.4 A | 0.18 Ω drops 0.612 V and heats 2.08 W. All other elements including sink, diode, FET, shunt and fuses must stay within 0.888 V |
| Storage | Ten 10 mF, 35 V snap-ins at ±20%, 80–120 mF before local caps. Allow 121 mF total maximum, 20 mΩ combined ESR maximum |
| Hold-up | From 16 to 10 V at minimum C, 6.24 J available against 5.32 J for 100 ms. Reserve 0.5 V for detection and ESR. Verify all shutdown phases within that window |
| Service hazard | Up to 26.7 J at 21 V. A 1 kΩ bleed at +5% and 121 mF takes 387 s to 1 V. Wait at least eight minutes and **measure below 1 V** before handling |
| Precharge | Sixteen parallel 160 Ω ±1% resistors. Initial maximum 2.13 A at 21 V. Require ≥2 J pulse capacity per element including imbalance and ≥2 W continuous rating |
| Bypass | Four 720 mΩ ±1% resistors in parallel. Require handoff after ≥1 s with STORE ≥17 V and difference ≤0.65 V. Measure peak including control below 3.7 A |
| Thermal | Provide ≥65 W enclosure heat removal. Check control LDO at 21 V, converter efficiency, surge sharing, fuse breaking capacity and copper temperature |

The precharge and bypass banks need a supplier pulse curve. A 2512
outline alone does not establish a rating. D1 of the original fixture
becomes D300. Its forward voltage and the PD switch resistance may
exhaust the input allowance. Reject that combination if the measured
drop or 15 s handover deadline fails.

## 14Q · circuit

[Full schematic](https://github.com/thomasdstewart/leo68k/blob/main/hardware/rev-d/schematic.pdf)
· [Placement drawing](https://github.com/thomasdstewart/leo68k/blob/main/hardware/rev-d/placement.pdf)
· [266 added positions](https://github.com/thomasdstewart/leo68k/blob/main/hardware/rev-d/placement.csv)

- J9 feeds U300. [TPS25730D pp. 5–6, 9–12, 31, 34–37 and REF0038A land pattern](https://www.ti.com/lit/ds/symlink/tps25730.pdf)
  specifies joined VBUS and VBUS_IN pins. ADCIN1/3 use 23.2 kΩ over
  10 kΩ, ADCIN2 ties high and ADCIN4 uses 83 kΩ over 10 kΩ. Codes
  4/7/4/2 request 20 V, 4 A at address 0x20. PPHV may appear early.
  Require the fixed PDO and matching RDO in firmware before charging.
- U303 detects the 17.8–21.0 V nominal wake interval. Q300 and two
  diodes isolate the bias feed. U315 is a bare STM32F401RET6. Verify
  LQFP64 assignments against [STM32F401xD/E, pinouts and pin description](https://www.st.com/resource/en/datasheet/stm32f401re.pdf)
  before procurement. J10 is a custom 5-pin SWD connection. Pin 1
  senses BIAS only, followed by IO, CLK, GND and NRST. Use HSI and
  [the existing firmware](../firmware/power/controller.c). Program
  by SWD with downstream fuses removed and confirm no backfeed.
- U304/306/309/312 monitor input and each rail. U307/310/313 provide
  windows. Keep the [14K trip limits and timing](usb-power.md#interlocks).
  U322 latches SAFE on delayed POR and the run grant on delayed RELEASE.
  Loss of valid input immediately inhibits charging and release while
  STORE permits ordered shutdown. Overcurrent, overvoltage or heartbeat
  loss vetoes the converters. Q311 pulls MR# low by default. Keep the
  mechanical switch, existing supervisor and RP reset gate in circuit.
- U305/308/311 use [LMZ23610 pp. 3–5, 21–24](https://www.ti.com/lit/ds/symlink/lmz23610.pdf).
  Require effective input ≥30 µF per converter under bias. Check output
  capacitance, compensation, stability and soft start at temperature.
  For U305, VCC before shunt is
  `Vref × (1 + 4100/806 + 4100/12000) − Vfollow × 4100/12000`.
  Include the injection resistor in both states. At 0.795 V this gives
  3.983 V then 5.111 V. AUX and 3V3 use 3214/1000 for 3.350 V nominal.
  Require 3.92–4.08 V initially, clock established before 4.75 V and
  no faster than 0.08 V/ms on VCC. Retain the 14K ramp and discharge tests.
- Target 5.111 ±0.020 V and 3.350 ±0.020 V at the sources.
  At maximum current VCC loses 26.5 mV in its shunt, 3V3 loses 22 mV
  and AUX loses 2 mV. Allocate ≤10 mV from shunt to J1 and ≤20 mV
  beyond, including ground. Check firmware thresholds at each ADC pin.
  **Unscreened regulation fails.** At 0.815 V reference U305 can reach
  5.239 V, above the 5.22 V firmware limit. Redesign or qualify trims,
  reference, bias, ADC and trip accuracy over line, temperature and load
  before release. No tolerance guarantee follows from nominal operation.

## Placement and automated evidence

Run from the root using KiCad 9 with the standard symbol and footprint
libraries and Debian pcbnew bindings.

```sh
python3 -m scripts.integrated
kicad-cli sch erc --exit-code-violations -o build/rev-d/erc.rpt build/rev-d/leo68k.kicad_sch
/usr/bin/python3 -m scripts.integrated_layout
python3 -m unittest discover -s tests -p test_integrated.py
make power-controller
```

Open the editable project under `build/rev-d/`. The generators reuse
the five C sheets and routed PCB. The new Supply sheet uses passive
pin declarations for the power parts. ERC checks connectivity, with
existing rail flags retained at J1. It cannot certify analogue directions,
ratings or regulation. The tests separately check shared nets, firmware
pins, clamp topology, storage, divider limits and inventory.

The north edge moves outward 110 mm. Coordinates in the CSV are mm
from the new northwest corner, measured to footprint origins. Four
mounts remain 5 mm from each edge. Check 210 × 235 mm standoff spacing,
SIMM extraction, capacitor height, ventilation and connector access.
The J9 reference line lies 3.675 mm from its origin. Round the four
outer ground pad corners to 0.42 of pad width to clear the locating
holes without relaxing the board rules. Check actual lead overlap and
supplier drill tolerances. The QFN split exposed pads and trial stencil
require review against the land drawing before adding thermal vias.

KiCad 9.0.2 reports zero ERC messages and zero schematic parity or
clearance violations. All 18,601 inherited track and via records match
after translation. The 745 footprints include 266 additions. **499
connections remain open** in the placed design. The four-layer C copper
is a starting point for 14R. Do not use D for manufacturing.

## Open validation

- **14R** Route J9, CC, short switching loops, fused pours, Kelvin pairs,
  quiet returns, bypass and ground stitching. Revisit placement before
  routing, especially tap resistors at TP21, TP10, U189.19 and U190.1.
  Check buffered TP104 loading. Recalculate clock, reset and bus margins.
  Add input transient protection after checking clamping and capacitance.
- **14S–U** Match exact supplier suffixes, ratings and mechanical drawings.
  Resolve margins above and rebuild the full release package. Verify
  [the firmware tests](usb-power.md#controller-and-simulation) on the
  selected silicon. No switching, thermal or PD analogue simulation
  is claimed here.
- **Bench open** Use current-limited dummy loads first. Probe J9 VBUS,
  U300 PPHV, STORE at C313, U315 BIAS and PC0–5, J1.1/5/7/9, TP21,
  TP10 and TP104. Sweep both cable orientations, insufficient and valid
  PDOs, unplug, overload, stalled heartbeat and stopped clock. Require
  no charging on invalid contracts, the limits above and the
  [startup, fault and shutdown procedure](usb-power.md#bench-checks-open).
  Repeat [independent boot](bringup.md#bench-checks--open) only after
  release review. No physical measurements exist.
