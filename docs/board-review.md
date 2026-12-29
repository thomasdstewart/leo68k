# Status LEDs and logic count

**Steps 14A and 14D · Revision C.** Keep LED1 for CPU
status. LED2–4 show 5V, RESET and HALT along the same visible edge using the
existing logic placement. Take RESET from **U197.8** and buffer HALT
through **U185.8**. Both CPU pins stay within their estimated load limits.

The [14D design](power.md) uses R51–53 for LED2–4, R54 for RESET
and R55 for HALT. R51–55 sit on the back. [Step 14E](monitor.md#status-heartbeat) implements the prompt heartbeat.

## Four indicators

| Legend | Selected circuit | Meaning |
| --- | --- | --- |
| 5V | VCC → R51 (1 kΩ) → LED2.2 → LED2.1 → GND | Rail present. Check voltage at TP2. |
| RESET | U197.8 PERIPH_OK → U145.5, sink U145.6 | F12 low, including a processor RESET instruction. |
| HALT | U144.2 HALT# → U185.9, U185.10 grounded, U185.8 HALT_LED# → U145.9, sink U145.8 | H2 low. The sequencer drives this input. It cannot diagnose a software hang. |
| STATUS | LED1, D25 → U180.4/5 → U170.5/6 → U145.3/4 | Independent 68030 diagnostic with JP2 fitted and no console. |

A local write latches D25. U1.STATUS at J12 is intentionally open.
Revision C removes the ground ties at U145.5, U145.9 and U185.9. Keep
U185.10 low so the OR gate passes HALT# without inversion. Connect each
new RESET or HALT LS07 sink to its own red LED cathode. Feed each anode from VCC
through 1 kΩ and shunt each cathode to VCC with 4.7 kΩ as on
[LED1](local.md#flash-and-local-outputs). Use ±1% resistors. This uses
three spare outputs, leaving 31 of 176 independent channels free.
Keep U145.1–4 and all existing loads connected.

U197.9 already senses CPU_RESET# and U197.10 is tied high. Its 5 V
output follows F12 even with U4 in reset or absent. RESET_ALLOW alone
would miss CPU-generated reset. Retain the [rail sequence](schematic.md#power-and-clock)
and fit the interface logic even when omitting U4. U192 receives
PERIPH_OK across the 3V3 boundary. No LED current flows through a CPU
pin or RP GPIO. Interpret indications only with valid rails.

### Visibility and placement

**Proposed enclosure drawing, top view.** Dimensions in mm from the
northwest board corner, Y increasing south. Keep the existing LED1 centre.
Use the same front 0603 footprint for all four. Reserve the following
clear top window and keep the new resistors outside it or on the back.

```text
        X=43                                 X=65
Y=129     +------------------------------------+
Y=131     |  5V        RESET     HALT    STATUS|
          |  45          51       57       63  |
Y=133     +------------------------------------+
Y=135   ---------------- south edge ---------------
```

[Kento PDF p. 2](../datasheets/kento-0603r.pdf) specifies 1.6 × 0.8 × 0.6
with ±0.10 tolerance. Allow a 1.70 × 0.90 body. At ±25° with the outer
aperture ≤2 above the emitter, allow 0.85 + 2 tan(25°) = 1.783 horizontally
and 1.383 vertically. The 2 mm minimum to the window edge leaves **0.21 mm**
combined registration allowance in both axes. With a 0.50 minimum lens top,
keep the local outer aperture at Z ≤2.50 and above the tallest fitted LED.
Verify solder height, cover thickness and offsets on samples.
The [J8 cable](mechanical.md#harness-and-enclosure) must rise over J7
before turning north. The window clears the other front footprint bounds.
Step 14F rechecked the routed indicator branches and window after
adding [component legends](layout.md#assembly-legends). Verify the
printed marks, resistor placement and clearances on the first article.

### Monitor heartbeat

Keep the [diagnostic flash codes](rom.md#led1-diagnostics) and steady RAM
pass unchanged. For the [monitor](monitor.md), keep the solid indication
before the first I/O access and in the offline fault loop. Once the
console is ready, briefly extinguish LED1 for about 100 ms each second
while servicing the prompt. A mostly lit LED distinguishes the prompt
from the diagnostic groups with long dark gaps.

Use nonblocking polling, writing supervisor bytes 01 then 03 to
D0000000 only at transitions. Both keep ROM_OFF set. Restore 03 before
long commands or handoff. Do not wait on the RP timer for startup.
A stopped heartbeat indicates that the prompt loop is no longer
advancing. It cannot distinguish a busy command from a crash.

### Indicator load check

Run `make indicators` to check the routed lengths and gate lists.
The simulation reads the same control and interface tables as the board.
The [full screen](fabrication.md#electrical-calculations) omits the
additional 2 pF reserve used below.

**Rejected direct connections.** The current F12 estimate is 45.943 pF.
An extra 5 pF LS07 input would already reach **50.943 pF** before wiring.
Before adding U185.9, H2 started at 37.529 pF. A direct branch from U144.2 to U145.9 spans
54.25 mm between opposite faces. With one via, 5 pF input and 2 pF
reserve it would reach 51.34 pF even on a straight path from that pad.

**Selected circuit.** Use the [receiver allowances](timing.md#fan-out-and-clock-skew),
0.12 pF/mm and 0.30 pF per through via on all existing and added track.
Include 2 pF per net for pads, coupling and probing. The table compares Revision B geometry
with the actual added copper in Revision C. The last column is spare to 50 pF.

| Net | Receiver pF | Existing mm / vias | Added mm / vias | Total pF | Spare pF |
| --- | ---: | ---: | ---: | ---: | ---: |
| CPU_RESET# | 30 | 105.357 / 11 | 0 / 0 | 47.943 | 2.057 |
| PERIPH_OK | 20 | 56.198 / 5 | 13.148 / 0 | 31.821 | 18.179 |
| HALT# | 35 | 50.242 / 5 | 19.913 / 2 | 47.519 | 2.481 |
| HALT_LED# | 5 | 0 / 0 | 43.970 / 2 | 12.876 | 37.124 |

F12 gains no new pin or stub. PERIPH_OK includes U192.8 (5 pF),
U196.1 (10 pF) and U145.5 (5 pF). HALT# includes the CPU (20 pF),
U144.4 (10 pF) and U185.9 (5 pF). Only U145.9 loads the buffered
HALT_LED# output. The pin-to-pin rectilinear spans for the three new
branches are 12.44, 22.80 and 41.65 mm respectively. They exclude
obstructions. Keep HALT# short. Recalculate with socket parasitics
and probe capacitance before release.

### Electrical estimates

Use 4.75–5.25 V and 0–70 °C. These are calculations using the component
test conditions below. They exclude switching spikes and board heating.

- **Drive.** U144.2 sinks up to 0.521 mA for H2, its feedback and the AS32
  input. U197.8 sinks 0.211 mA including the U192 power-off allowance.
  Both have 8 mA drive. U185.8 sinks 0.2 mA against 20 mA. At TTL test
  levels each bipolar input draws ≤20 µA high. Even allowing 1 mA per
  LS07 input and 0.1 mA for the AS32 at the higher voltage test points
  leaves positive drive margin. AHCT outputs guarantee ≥3.8 V and
  ≤0.44 V. AS32 guarantees ≥2.75 V at 4.75 V and ≤0.5 V. Both meet
  2.0/0.8 V inputs.
- **Leakage.** Allow 250 µA from the open collector, 20 µA from F12
  and 1 µA at U197.9. The 271 µA total fits the [300 µA allocation](local.md#reset-calculations).
  The 680 Ω pull-up at −1% gives 7.80 mA maximum. U145.2 sinks
  ≤7.82 mA against 16 mA. For CPU-generated reset allow 8.10 mA
  including the full leakage budget against 10.7 mA.
- **LEDs.** Assume red Vf 1.7–2.2 V. Each switched branch sinks
  ≤3.586 mA plus 1.129 mA shunt. Off leakage drops ≤1.187 V across
  the shunt. Verify off-state glow on samples. Allow 13.1 mA extra
  for the three new branches as a test target. [Step 14C](qualification.md#pull-networks-and-indicators)
  reserves 18.2 mA for supply sizing until low-current Vf is measured.
  Include logic consumption separately.
- **Heat.** Screen U145 at 45 mA ICC and 0.4 V on all four sinks,
  including LED1. Power is approximately 5.25 × 45 + 0.4 ×
  (7.82 + 3 × 4.715) = 245.0 mW. At 85.2 °C/W that gives 90.9 °C
  junction at 70 °C ambient against the 150 °C absolute maximum.
  Verify mixed-output current and actual thermal resistance. U185
  already exists. Include its full 26.6 mA ICCL in the supply budget.

### Release timing

Allow 1 ns per logic net for flight. U144.2 feeds U144.4 in the same
package. With 1–11 ns clock-to-Q, 5 ns setup and zero required hold,
setup spare is T − 17 ns and hold spare is ≥1 ns. HALT# reaches H2
at least 4T − 12 ns before the RESET_ALLOW launch. U185 adds ≤5.8 ns
on the indicator branch only. U197 retains its 9 ns allowance to
PERIPH_OK, including the existing [interface receivers](southbridge.md#electrical-limits)
within the 50 pF test load. Neither gate delays the CPU reset driver.

| Conditional margin, ns | 16 MHz | 25 MHz |
| --- | ---: | ---: |
| U144 feedback setup | 45.5 | 23.0 |
| H2 lead before RESET_ALLOW launch | 238 | 148 |
| U145.9 lead before RESET_ALLOW launch | 231.2 | 141.2 |
| F12 release against 1.5T | 62.83 | 29.08 |

At 686.8 Ω, 50 pF and 300 µA leakage, the final high is ≥4.544 V.
The ideal rise to 2 V takes 19.92 ns with slope 13.50 ns/V there
against U197's 20 ns/V limit. Add 1 ns flight and 10 ns LS07 turn-off
for the release estimate. **The LS07 delay is specified at 5 V, 25 °C,
15 pF and 110 Ω.** Verify actual transitions over temperature and load.
Use TP10/11 to resolve the four-clock separation and a 512-clock CPU
RESET pulse. Human vision cannot reliably detect either.

### Data sheet references

- [MC68030EC/D p. 5](../datasheets/mc68030ec-04-dc-electrical-specifications-clock-input.pdf)
  for input leakage and reset drive, [p. 7 spec 32](../datasheets/mc68030ec-05-ac-electrical-specifications-read-write.pdf)
  for RESET transition time.
- [SN74LS07 SDLS021D](https://www.ti.com/lit/ds/symlink/sn74ls07.pdf)
  pp. 3–5 for pinout, limits, thermal resistance, leakage and delays.
- [SN74AS32 SDAS113B](https://www.ti.com/lit/ds/symlink/sn74as32.pdf)
  pp. 1 and 3 for the OR gate pinout and AS family limits.
- [SN74AHCT273 SCLS375G](https://www.ti.com/lit/ds/symlink/sn74ahct273.pdf)
  pp. 3–6 and [SN74AHCT08 SCLS237P](https://www.ti.com/lit/ds/symlink/sn74ahct08.pdf)
  pp. 3–6 for drive, input capacitance, timing and transition rates.
- [SN74LVC244A SCAS414AG](https://www.ti.com/lit/ds/symlink/sn74lvc244a.pdf)
  pp. 6–7 for 5 V inputs, leakage and 4 pF typical input capacitance.

## Logic count

The [parts table](../README.md#parts) and placement export cover **113 U references**. Of these, 91 implement
the northbridge, 12 the interface and four the reset qualifier. The other six are U1 CPU, U2
clock buffer, U3 flash, U4 RP2354B, U5 USB sense buffer and U187 supervisor.
The SIMM and plug-in modules are counted as connectors. X1 is separate.

| Function | Packages | Scope |
| --- | ---: | --- |
| DRAM cycles and refresh isolation | 28 | U101–128, including U127–128 for refresh |
| Refresh and startup | 14 | U129–142 |
| Local decode, reset and bus control | 49 | U143–186, U188 and U205–208 |
| I/O interface | 12 | U189–200 |
| [Management reset](management.md#remote-reset) | 4 | U201–204 |

Run `make layout` then `python3 -m scripts.gate_review`. The script
uses the pin lists, existing logic functions and KiCad placement export.
Across 57 packages with independent gates or buffers, 163 of 195
outputs are used. The 32 spare channels include two on U145.
Count an unused output only when its actual gate output is NC.
Unused package pins, complementary outputs, mux channels with shared
selects and registers with common clocks or resets cannot be treated
as independent gates.

## Placement and consolidation

Only identical order codes qualify. The distances below are straight
lines between placement origins, projected onto the board. They exclude
via barrels, obstructions and branches. No alternative has been routed.

| Part and candidate | Used outputs | Separation | Decision |
| --- | --- | ---: | --- |
| AHCT32 U142 + U198 | 1 + 2 of 4 | 36.50 mm | Both on the back. Keep refresh PEND_D away from the optional I/O handshake. |
| AHCT32 U126 + U167 | 2 + 2 of 4 | 93.56 mm | Both on the front. Keep DRAM STOP and OFF local to bus control, separate from flash decode and overlay feedback. |
| AHCT32 U126 + U142 | 2 + 1 of 4 | 108.26 mm | Opposite faces. Both serve memory, but moving PEND_D changes routes from U141 to U135. Check setup and hold before accepting. |
| AHCT32 U126 + U198 | 2 + 2 of 4 | 112.87 mm | DRAM and optional I/O. Keep separate. |
| AHCT32 U142 + U167 | 1 + 2 of 4 | 75.85 mm | Refresh and flash feedback. Keep separate. |
| AHCT04 U140 + U170 | 2 + 4 of 6 | 43.00 mm | Keep refresh strobes local. U170 serves decode, LED and AVEC#. |
| AHCT32 U167 + U198 | 2 + 2 of 4 | 107.97 mm | Flash and I/O on opposite faces. Keep separate. |

The six AHCT08 quad AND packages use 21 of 24 gates. U141, U166 and
U197 each have one spare. Five packages would hold only 20 gates.
The five AHCT32 packages use 11 outputs, and the four AHCT04 packages
use 18. Ignoring location, three packages of each could suffice, saving
at most **three packages** across these two types. The seven candidate
pairs overlap. None fits entirely within one functional block. Do not
substitute AS, F, LVC or Schmitt parts on Boolean equivalence alone.
Any proposed change needs a new routing comparison, load and timing
checks, strict DRC and independent boot replay.

## Verification

**Revision C simulation.** The settled gate model lights RESET and HALT
through edge 3977. HALT goes dark on 3978, RESET on 3982. A simulated
CPU pull-down of F12 lights only RESET alongside a lit STATUS with
ROM_OFF set, with RP ready or offline. External reset clears the latch
and restores the overlay. The tests omit analog edges, optical behaviour
and the heartbeat. The 5V indication assumes a valid supply.

**Regression.** `make check`, `make indicators` and `make jlc-review`
check the gate count, spare outputs, placement and routed loads.
The [monitor simulation](monitor.md#simulation) checks the latch at rollover,
during input and after disconnect, faults, commands and handoff.

**Bench checks remain open.** No readings exist.

| Procedure | Pass limits for a revised board |
| --- | --- |
| With the panel and J8 cable installed, power from the sequenced supply and view each lit LED through the cover. | Each legend and light visible from normal incidence through ±25° in both axes. No cable shadow or visible glow when off. |
| With JP2 fitted and 5 V valid, compare TP10 to U197.8, U192.8 and U196.1, and TP11 to U185.9/.8, U144.4 and U145.9. Account for probe capacitance. Check each release at 16 MHz, then at the qualified upper rate. | Total ≤50 pF per net from extraction and measured loading. Logic low ≤0.8 V and high ≥2 V, no double crossings. U144.4 setup ≥5 ns and hold ≥0 ns. U197.9 transition ≤20 ns/V. No change to peripheral reset or independent boot. |
| Measure branch currents and shunt drops over 4.75–5.25 V while holding reset and after release. Check U145 supply current at pin 14, return at pin 7 and case temperature after stabilisation. | Added LED branches ≤13.1 mA total, shunt drop ≤1.19 V when off. Check steady package dissipation against the 245.1 mW allocation and thermal model. Requalify if exceeded. |
| Fit JP2, hold SW1 and ramp the rails per the [power procedure](schematic.md#bench-checks--open). Probe TP2 against TP1, TP10 at F12, TP11 at H2 and U185.8 and U145.6/.8. Release SW1 at 16 MHz. Repeat at the upper target only after qualification. | 5V visible at 4.75–5.25 V. RESET and HALT lit while asserted, sink lows ≤0.4 V, both off after release. HALT rises first. RESET transitions ≤1.5 periods. Meet all [startup limits](local.md#bench-checks--open). |
| With the alias removed, issue a supervisor RESET instruction from high ROM. Capture TP10, TP11, TP92, U197.8 and the RESET sink. | F12 and the RESET sink go low during peripheral reset. HALT# stays high, the alias stays off and RAM remains accessible. Use the capture to check the brief pulse. |
| Probe TP91 and TP95 with JP2 fitted. Power off, remove JP2 and repeat with the monitor online and idle for ten seconds. Run a command and hand off a valid image. | Steady diagnostic success and offline indication, no extra I/O dependency. Online dark pulses 80–120 ms every 0.9–1.1 s. No alias restoration, lost input or extra writes after handoff. |
