# USB-C main supply

**Revision C reference.** See [Revision D](integrated-power.md) for the larger
single motherboard with onboard USB-C power. Keep both revisions on hold.

**14K · Engineering prototype, dummy loads only.** The USB-C inlet is
on a separate panel assembly, LEO-PD-01. J1 on the CPU board is the
soldered end of its captive output cable. **Never apply VBUS to J1.**
The four-layer board keeps its regulated inputs, power planes, reset
interlock and independent CPU. The panel supply is a wired development
fixture using evaluation modules. It adds substantial volume and cost.
It has no production PCB or assembly approval. Keep the fabrication hold.

Use the [parts list](../hardware/build-list.csv), [wiring schedule](../hardware/pd-wiring.csv),
[power sheet](schematic.md#power-and-clock) and [comb](../hardware/J1-guide.scad)
together. Prefixes PD, CTRL and V/A/I in the schedule refer to the sink,
controller and three converter boards. Unprefixed J1, J4 and TP numbers
below refer to the CPU board.

## Ports and startup

- Use an isolated, certified USB PD source advertising a **fixed 20 V
  PDO at ≥4 A**, a 5 A electronically marked C-to-C cable and no hub.
  A multiport charger can renegotiate when another device connects.
  Disconnect other loads. Verify the advertised PDO on the intended port.
- The panel receptacle is **PD.J3** on a TPS25730EVM. Secure the module
  behind a cutout with a nonconductive cradle. Retain the factory CC1,
  CC2, protection and VBUS layout. No extension, parallel receptacle,
  extra capacitance on VBUS or power drawn through a data pin. Bond
  shell to chassis at entry. Return load current to PD.J4−.
- For the diagnostic, fit JP2 only and the test ROM at 16 MHz.
  U4 may be absent. Leave J4 unplugged. The power controller runs
  from the charger, independently of USB enumeration and RP firmware.
- J4 remains Micro-B with VBUS detection through U5, D3 protection and
  [two simultaneous CDC functions](management.md). The common ground
  means the ports have no galvanic isolation. Check ground current or
  isolate the data host. One Type-C port could carry USB 2 data and PD
  if its host advertises the required profile and maintains the data
  roles. Ordinary hosts cannot guarantee it and a wall charger supplies
  no host. Combining would need a new D+/D− layout, protection, valid
  5 V sense translation and host qualification. Preserve J4 for 14L.

## Calculations

The [rail budget](power.md#harness-and-thermal-limits) includes flash,
LEDs, radio TX at 600 mA, card at 250 mA and board inrush. Using the
coincident startup totals at rail upper limits gives the following
screens. The faster row is a stress case. Keep the existing timing hold.

| Clock | VCC A | AUX A | 3V3 A | Board W |
| --- | ---: | ---: | ---: | ---: |
| 16 MHz | 4.6824 | 0.1168 | 1.9595 | 31.78 |
| 25 MHz | 5.1916 | 0.1168 | 1.9595 | 34.45 |
| Allocated | 5.300 | 0.200 | 2.200 | 36.14 |

Assume ≥80% weighted converter efficiency. Reserve 4 W on the converter
outputs for local charging, bleeders and losses, plus 3 W for controller,
sensors and storage bleed. Require (36.141 + 4)/0.80 + 3 = **53.18 W**.
Allow 5% source tolerance and 1 V cable drop. At 18 V after the cable,
budget another 1.5 V for D1, switches, fuse, shunt and main resistor.
Demand at 16.5 V is 3.223 A, leaving 0.777 A of the contract. Reject
5 V × 3 A and 15 V × 3 A. Even 20 V × 3 A leaves only 49.5 W here.
At 3.4 A, 0.18 Ω dissipates 2.08 W and drops 0.612 V. Limit all other
series drops to 0.888 V together. Budget ≥65 W enclosure heat removal
including the motherboard and transient headroom. Verify regulator and
resistor derating at actual local temperatures.

The 1 pF active heads raise CLK.0 and CPU_RESET# to 33.229 and
46.943 pF. Allowing 10 pF per LVC input and 0.30 pF per via gives
27.254 pF on BUS_OE# and 19.501 pF on READ_OE# with heads.
These four additional pF at 5.25 V and 25 MHz cost up to 0.525 mA
at one charge per cycle, inside the 108 mA stress reserve. Flying
leads directly on logic signals invalidate these figures.

## Assembly circuit

### Negotiation and input

Use [TPS25730EVM guide pp. 4–12](https://www.ti.com/lit/pdf/SLVUCP4),
[TPS25730 pp. 34–37](https://www.ti.com/lit/ds/symlink/tps25730.pdf)
and [host interface pp. 9–10, 15–16](https://www.ti.com/lit/pdf/SLVUCJ7).
Fit J5–8 on the sink module. With power removed set just switch
**5, 8, 5, 3** respectively on ADCIN1–4 (decoded 4, 7, 4, 2).
The autonomous sink requests 20 V minimum and maximum, 4 A operating
and maximum. Its path may conduct at 5 V. SINK_EN or a sampled CAP_MIS
level alone cannot qualify power. Check both active objects via 7-bit
address 0x20, length-prefixed little-endian 0x34 and 0x35, alternating
each millisecond. Reject a mismatch, GiveBack, short response, timeout,
incorrect PDO type, voltage or current. Use open drains with 4.7 kΩ
effective pull-ups to the sink LDO_3V3 only. Check actual pull-ups first.

- F1 is a 5 A DC fuse at PD.J4+. D1 is an STPS10L60D Schottky.
  Feed two IRF4905 P-channel sources from its cathode. Each has 10 kΩ
  gate to source, 12 V gate clamp (cathode to source) and 4.7 kΩ
  from gate to an independent 2N7002 drain. Ground sources of the
  drivers and fit 47 kΩ gate pull-downs. Enable only inside the input
  window with SAFE and heartbeat valid. Open both on loss. Keep D1
  upstream of both body diodes. Also isolate the control supply below.
- PRE charges through 10 Ω ±1%, chassis mounted 100 W, ≥40 J pulse
  capability. Initial ≤2.13 A. BYPASS selects a separate 0.18 Ω ±1%
  10 W branch. Wait ≥1 s and for measured PPHV minus STORE ≤0.65 V,
  with STORE ≥17 V. Require actual transition current <3.7 A including
  controls. Trip on excess. Verify offsets, diode drop and startup load
  permit the handover within 15 s. No forced timeout bypass.
- STORE uses twelve parallel 10,000 µF 35 V electrolytics. Screen
  96–144 mF effective including converter input caps, ESR ≤20 mΩ.
  Fuse each module feed individually at the star (4/1/2 A V/A/I,
  DC breaking capacity above prospective short current). Keep live
  terminals covered. 1 kΩ 2 W bleed across STORE. Allow over 8 minutes
  for passive decay and meter **below 1 V** before service. At 21 V
  and 144 mF stored energy is 31.8 J. Between 16 and 10 V at minimum C,
  usable energy is 7.49 J against 5.32 J for 100 ms. Reserve 0.5 V from
  trip for detection and ESR. The ordered stop has 89 ms of timeouts
  plus detection. A shorted reservoir or failed converter can defeat
  hold-up. Assert reset and cut on a hard trip even if ordering fails.
- CTRL_UV uses another normally off P-channel stage as above, driven
  from a TPS3700 window detector. Supply the detector and its
  10 kΩ output pull-ups from a dedicated [TLV70433 p. 1](https://www.ti.com/lit/ds/symlink/tlv704.pdf)
  on fused PPHV with 1 µF input and 2.2 µF output. **Keep the
  18 V-rated detector on 3.3 V.** Use separate 435 kΩ and 515 kΩ
  tops over 10 kΩ to ground at INA+ and INB− (17.8 and 21.0 V
  nominal). AND open drains with the gate driver pull-down changed
  to 470 kΩ. OR this feed and STORE via separate
  Schottky diodes into a TSR 1-2450 feeding CTRL E5V. No path from
  STORE to PPHV. Keep control input capacitance behind the switch,
  limit wake current to 100 mA until contract proof and measure it.
  The window alone can wake the controller, never the converters.

### Regulated outputs

Use three independent [LMZ23610EVAL boards pp. 1–3, 7–8](https://www.ti.com/lit/pdf/SNVA460).
Each is 90 mm square. Allow a ventilated external tray. Place V and I
nearest J1 and verify cable resistance before accepting the tray.
Use standalone master mode, no sharing edges connected. Remove the EN
pull-up to VIN, add 10 kΩ down to each EN and drive the posts with
3.3 V logic. Check that the local bias circuit cannot override disable.
Remove all output selector shunts. Replace the feedback networks locally
from VOUT to FB to AGND, retaining compensation subject to loop tests.
Initial 0.1% divider values follow the 0.795 V typical reference.

| Board | Upper / lower Ω | Effective SS | Target before shunt |
| --- | --- | --- | --- |
| V | 4320 / 836 plus injection below | 5.4–8.2 µF | 4.00 V then 5.190 ±0.025 V |
| A | 3214 / 1000 | 0.54–0.82 µF | 3.350 ±0.025 V |
| I | 3277 / 1000 | 0.54–0.82 µF | 3.400 ±0.015 V |

For V, connect 12 kΩ from FB to a TLV9062 follower. Drive its input
capacitor (1 µF) from 3.3 V through a BSS84 and 1 kΩ, or to ground
through a 2N7002 and 27 kΩ. Both gates follow HIGH with 47 kΩ down.
LOW gives 5.189 − 3.3 × 4320/12000 = 4.001 V. HIGH discharges the
capacitor and raises the output. Require rising time constant 22–30 ms,
return 0.8–1.2 ms. Initial second ramp ≤1.25/22 = 0.057 V/ms.
Use a 22 Ω 3 W minimum load across V. Across I and A fit 4.7 Ω 5 W
pulse resistors switched to ground by AO3400A devices when disabled.
Use inverted EN with hardware pulldowns on EN. For ≤1.4 mF per output,
4.7 Ω × 1.4 mF × ln(3.465/0.2) = 18.8 ms. Check actual discharge and
TP104 separately.

[LMZ23610 pp. 5, 21](https://www.ti.com/lit/ds/symlink/lmz23610.pdf)
gives 40–60 µA charging current and 0.775–0.815 V feedback. Worst
initial slopes are 4.1/0.775 × 60/5400 = 0.059 V/ms and
3.465/0.775 × 60/540 = 0.497 V/ms. Slow corners take 167.1 and
16.71 ms. Converter capacitors are upstream of cable current sensing.
At 1.4 mF and those rates allow 0.083 A or 0.696 A local charging.
Only one stage ramps at a time. Check local charging plus bleeder
against the 4 W allocation.

**Unmet catalogue margin.** Unselected V can reach 5.32 V even
before resistor errors. Screen and trim dividers and injection over
temperature, line and load. Reject modules outside the table or with
unstable compensation. Require a precision regulation redesign before
14V if the screen cannot be guaranteed. Never rely on ADC polling to
protect a load from overshoot.

### Interlocks

Use 3.3 V control logic, 100 nF at each IC and a common star.
The following are circuit settings and acceptance limits. The assembly
is hand wired. Keep shunt Kelvin pairs short and sense at the regulator
posts. Use low-inductance power links, independent fusing and proper
bus bars for STORE. Avoid solderless breadboards.

- Use [INA301 pp. 5–6, 14, 16](https://www.ti.com/lit/ds/symlink/ina301.pdf)
  with RESET high and 0.1% shunts. At 80 µA nominal, A1 gain 20 with
  RsIn/V/I of 10/5/10 mΩ and LIMIT resistors 9.5/6.56/5.25 kΩ
  targets 3.80/5.248/2.10 A. A3 gain 100 with RsA 10 mΩ and
  2.125 kΩ targets 170 mA. Wire active-low ALERT outputs together
  with 10 kΩ up. Require measured trip ranges including uncertainty
  3.4–3.95, 5.20–5.30, 2.00–2.20 and 0.13–0.20 A respectively.
  The VCC window is particularly tight. Require calibrated LIMIT
  drive or redesign if resistor selection cannot meet it. Account
  for post-trip capacitor discharge into a short.
- Use [TPS3700 pp. 7, 10–11](https://www.ti.com/lit/ds/symlink/tps3700.pdf)
  pairs of inputs per output, 0.400 V reference, 10 kΩ bottoms,
  top = 10 kΩ × (target/0.4 − 1). Target V/A/I under and over
  5.00/5.24, 3.15/3.45 and 3.27/3.45 V at source. Trim and
  screen actual thresholds within rail limits including downstream
  losses. Treat all overvoltage and current outputs as asynchronous
  clear to a 74LVC74 SAFE latch. D high, clock from a delayed power-good
  edge after control stabilises, preset high, 10 kΩ clear pull-up.
  Use a TPS3808G33 with CT open and 10 kΩ pull-up for this edge.
  Hold SAFE low until then with the supervisor on clear as well,
  delaying the clock via 10 kΩ, 100 nF and a 74LVC1G17. Gate all EN and charge
  drivers by SAFE and heartbeat. Route SAFE to PB12. Feed lower
  thresholds directly to the release gate so they allow startup.
- Use 74LVC08 AND stages for RELEASE, SAFE, input window, three
  rail windows, clock and watchdog. Output drives a 2N7002 with
  47 kΩ gate pull-down sinking Qhold gate. Qhold is a BSS138 with
  gate pulled to VCC through 10 kΩ, source grounded and drain on J1.9.
  Thus even loss of controller bias clamps MR# as VCC rises.
  Keep SW1, JP1 and U187 in circuit. Any loss of permission must
  assert MR# without waiting for software. Use the other 74LVC74
  to remember the run grant. Clock D high on the RELEASE rising edge,
  tie preset high, asynchronously clear on any missing condition
  (including RELEASE) and include Q at the final gate. Feed Q to PB15
  so even a short trip forces shutdown at the next sample.
- Use two [SN74LVC1G123 one-shots pp. 1, 12](https://www.ti.com/lit/ds/symlink/sn74lvc1g123.pdf).
  A low, CLR high, rising trigger B, resistor to 3.3 V and capacitor
  between timing terminals. Start with 100 kΩ/100 nF for PA7 and
  10 kΩ/470 pF for TP21, target 3–8 ms and 1–5 µs respectively.
  Buffer TP21 locally before any lead. Use active probe heads with
  TTL thresholds and ≤1 pF, ≤1 µA input per tap. PB14 requires
  U189.19 and U190.1 high and TP10 low. Use separate buffers and
  invert only TP10. Keep drivers high impedance to the target even
  with the controller off. Confirm loading against all routed timing
  cases. TP21 checks presence only. Certify frequency and quality at
  all receivers separately.
- Select E5V on NUCLEO-F401RE, remove ST-LINK serial links, disconnect
  the PA5 LED and any other pin loads. Use the ST Morpho pins by
  MCU name. Keep debug USB disconnected in use. Fit 47 kΩ pull-downs
  on control requests and status inputs. Use 0.05% 70 kΩ/10 kΩ and
  10 kΩ/10 kΩ ADC dividers with 1 nF at the ADC and a buffered TP104.
  Calibrate and verify the assumed 3.300 V analog reference, sensor
  ground offset and total measurement error. Target ≤10 mV at the
  three outputs and ≤40 mV at PPHV and STORE. Test near every threshold.
  No RP2354B, ROM, host or U4 activity grants a power permit.

## Controller and simulation

Build `make power-controller` using Arm GNU tools. The independent
[F401 controller](../firmware/power/controller.c) boots from 0x08000000
using reset HSI and a 1 ms polling loop. Load `build/power/control.elf`
by SWD with power loads disconnected. Check the image, tick period,
ADC conversion, bus rate, pull-ups, watchdog and safe defaults before
enabling the fixture. The [policy](../firmware/power/policy.h)
requires 100 consecutive valid samples before precharge, a cold target
and discharged bank. After connecting the bank it holds VCC at the
plateau, enables AUX, requires clock by 8 ms after AUX qualification
and waits at least 14 ms. Then it raises VCC, checks isolation before
3V3 and holds reset through two additional samples. A trip opens
the input, asserts reset, checks bus isolation, removes 3V3, checks
TP104, lowers VCC, stops AUX then stops VCC. Critical faults and
expired discharge timers cut power immediately. Power-cycle to clear.

`make mechanical verify-candidate` includes the cross-build and
host execution of the same state logic. Test cases include bad offers,
missing contract, stale charge, precharge timeout, missing clock,
startup with the bus enabled, successful release, protection failure,
unplug, brownout, clock or rail failure during operation and recovery
inhibition. A netlist check confines J4 VBUS to J4 VBUS, D3.1, U5.2 and
R45.2. This checks topology only. The tests use synthetic samples.
They cannot establish regulator stability, analog protection response,
PD interoperability, ADC accuracy, clock quality or true ride-through.

## Bench checks open

No measurements exist. Record scope traces, instrument uncertainty,
temperatures, module revisions, trim settings and controller binary.
Start with insulated, fused dummy loads. Qualify every preceding gate
before connecting a CPU board. Repeat [rail checks](power.md#bench-checks--open)
and [standalone boot](bringup.md#bench-checks--open) only after approval.

| Procedure and probes | Pass limits |
| --- | --- |
| PD analyser at PD.J3, both orientations. Try 5 V, 15 V, 20 V 3 A, missing marker, no response, stuck SDA, then the rated pair. Scope PPHV, RsIn, STORE and J1.9. | Only valid fixed 20 V 4 A starts precharge. Off rails below 0.2 V, MR# clamped whenever target VCC rises. Correct direction, no reverse feed. Peak below 4 A. |
| Step each dummy load through both clock allocations and simultaneous SD and TX peaks. Scope posts, each J1 lead, TP2–4, TP21–24, TP10, U189.19, U190.1 and J1.9. Sweep temperature and line. Stall CTRL and each comparator in turn. | Meet all voltage, sharing, current, slew, watchdog, thermal and timing limits above and in 14D. No spurious release. Clock by 10 ms after AUX, before 4.75 V VCC. |
| Remove source during every phase. Force renegotiation, 17 V brownout, loss of clock, missing return and short on each protected dummy load. Capture STORE, rails, TP104, J1.9 and enables. | Immediate reset on permit loss. Normal loss completes ordered isolation and shutdown in ≤100 ms before STORE reaches 10 V. TP104 below 0.87 V before restart. Hard trips stay off. No component rating exceeded. |
| Repeat with JP2 fitted and JP1/3/4 open, first without U4, then with U4. Attach and remove a powered host at J4 in every state. Check VBUS, U5.2, GP47, J1, shell current and LED1. Remove JP2 only with power off for CDC tests. | Diagnostic starts on charger alone. J4 alone never powers the board. No backfeed, reset or latch-up from J4. Both serial ports operate simultaneously when enabled. |
