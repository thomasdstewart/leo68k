# Revision D electrical limits

**14T · Engineering hold.** The revised AUX route and the linked service
model meet their allocations. The unselected regulator and supervisor
ranges still overlap. Even a screened supply needs a safe response to
loss of input, clock or regulation. Keep 25 MHz disabled. The first
article target remains 16 MHz, JP2 only, with U4 reset or absent.

## Calculations

Run `make layout`, then `/usr/bin/python3 -m scripts.electrical`.
Use the exported divider values. Sweep independent ±0.1% total resistor
errors, both reference limits and both signs of input bias. The formula
is Vref × (1 + Rtop/Rbottom) ± Ibias × Rtop. Add the parallel shunt
conductance for Q302 on. Assume ideal switches. These are sensitivity
ranges, excluding noise, leakage, drift outside the resistor allowance,
trace loss and dynamic line/load error. See the [circuit and data sheet
links](integrated-power.md#14q--circuit).

| Node | Calculated V | Input to the calculation |
| --- | ---: | --- |
| U301 enable, OV, PG | 16.872–17.535, 21.355–22.195, 16.728–17.439 | TPS259474L pp. 8–10, 1.183–1.223 V, 100/100/300 nA |
| U302 VCC | 4.952–5.225 | LMZ23610 pp. 3–5, 0.775–0.815 V, 5 nA typical only |
| U305 I/O enable | 4.859–4.981 | TPS3700 pp. 6–7, 0.396–0.404 V, 25 nA |
| U305 veto without / with clock | 4.347–4.454 / 5.139–5.265 | Same rising range, 15 nA |
| U306 3V3 | 3.278–3.398 | TPS62130A pp. 5–6, initial 0.788–0.8128 V, 100 nA |
| U307 release / falling | 3.220–3.3002 / 3.147–3.268 | TPS3700 pp. 6–7, rising as above, falling 0.387–0.400 V, 25 nA |
| U307 upper trip | 3.383–3.46549 | Same rising range, 15 nA |

The comparator bias specifications use other test voltages. Confirm them
near the trip points. Do not combine independent worst cases into a
prediction for one specific device.

- **Cold attach.** Even 15 V +5% is below minimum enable. At 17.8 V
  there is 265 mV over maximum enable and at 21 V there is 355 mV
  below minimum OV. Both sink outputs, the correct RDO and PS_READY
  still need checking. Voltage alone cannot reject an under-rated 20 V
  source. Require [J10 programming and readback](rev-d-sourcing.md#j10-fixture-and-acceptance).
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
  unbounded. See [clock tap loading](rev-d-routing.md#clock-tap-calculation).
- **Voltage screening.** Low VCC can miss U187 or U305 release. High
  VCC can trip the clock veto. Specify 5.05–5.13 V at U302 including
  ripple and verify the actual veto threshold with margin. Low 3V3
  can miss release and high 3V3 can already trip U307. The upper trip
  can exceed 3.465 V. Match or revise the thresholds and regulation
  before release. A reset cannot protect against a shorted high-side
  switch.
- **Isolation.** As a design screen, allow 20 mV from monitor to R35
  including ground and uncertainty. Require 3.315–3.365 V at the
  monitor, release ≤3.30 V and upper trip 3.38–3.45 V. Falling trip
  must exceed 3.270 V even with zero propagation time. The present
  divider misses this screen even at 3.268 V. Simply increasing the
  ratio also raises release. Use earlier independent power-fail
  detection or revise the window and isolation path before 14V.
  `screen()` tests proposed measured limits. For example, even with
  a 3.29 V falling trip and 100 µF effective, the total detection and
  isolation delay must be below 0.91 µs at 2.2 A. A short can be faster.
- **Energy.** At 21 V the nominal 4.8 and 88.047 µF banks store
  1.058 and 19.414 mJ. A continuously connected 1 kΩ path alone would
  take 15.7 and 287.7 ms to reach 0.8 V. Verify the actual switched
  discharge and resistor pulse ratings. At 22.195 V a 1 kΩ load
  dissipates 0.493 W. Use derated parts. Neither RC calculation includes
  energy from the source. The [D301 hot clamp](rev-d-routing.md#inlet-protection)
  can exceed 28 V by 0.35 V even before parasitics. Define the surge
  envelope and change the protection if that corner is required.
  With ideal nominal capacitance and constant load, losing 250 mV
  on VCC at 5.3 A takes 54.6 µs. Losing 86 mV on 3V3 at 2.2 A takes
  5.0 µs. There is no shutdown reserve for an SD write.
- **Heat.** At 40 °C ambient and a 125 °C design ceiling, 37.345 W
  output at 90% efficiency dissipates 4.15 W in U302, requiring
  ≤20.5 K/W. Its 9.9 K/W example uses different copper. U306 loses
  0.847 W, about 38 K at 45 K/W. With 0.8 µH and typical 2.5 MHz,
  5.25 V to 3.3 V gives 0.61 A peak-to-peak and 2.51 A peak at 2.2 A.
  Qualify L300 saturation and losses hot, including minimum frequency.
  U303 at (5.25 − 3.135) × 0.2 W rises about 79 K at 187.1 K/W
  (TPS7A20 DBV pp. 5–6). That leaves only 6 K at 40 °C before
  neighbouring heat and bias losses. Verify the enclosure and L1 too.

## Simulations and linked code

The [hot plane solve](rev-d-routing.md#distribution-screen) includes
118.45 mA AUX startup. At 0.026 V/ms the logic budget leaves 591 mA at
16 MHz and 82 mA at the upper stress case. These calculations do not
establish converter stability. The [firmware sweep](firmware.md#contention-sensitivity)
charges up to three added waits on every memory instruction. It leaves
one cycle. Actual arbitration, GPIO latency and timer service still
need testing. Repeat `make verify-candidate indicators` on any change.

## Bench checks open

No measurements exist. After design and supplier review use isolated,
current-limited loads first. Follow the [PD, clock, fault and independent
boot matrix](integrated-power.md#open-validation), [routed probes](rev-d-routing.md#bench-checks-remain-open)
and [firmware procedure](firmware.md#bench-checks--open). In addition:

| Procedure | Pass limits |
| --- | --- |
| Kelvin probe U302 output, U305 inputs, U307 inputs and R35. Sweep hot/cold load and inject slow ramps and fast input loss. Deskew MR#, TP10, U189.19, U190.1 and TP104. | Meet the screening windows above with uncertainty. Reset and isolate before R35 falls below 3.25 V or VCC below 4.75 V. No simultaneous drive or false ACK. |
| With J4 attached both ways, remove J9 during negotiation, reset, SD upload and slot activation. Repeat with J4 only and with JP2 fitted and U4 absent. Monitor J4 VBUS, J9, IN20, TP2–4 and J5 CS/CLK. | No reverse feed or unsolicited bus activity. IN20 <0.2 V after discharge. Only a complete verified image may boot. Read back the old and new slots and check recovery. |
| Instrument U301–303, U306, L1 and L300 during load steps and enclosure soak. Log breaker current and both sides of D301 under approved stresses only. | Junction estimates below the lower of rated limits and 125 °C, no saturation, latch on overload, U300/301 below 28 V and all pins within ratings. |
