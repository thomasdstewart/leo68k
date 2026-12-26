# Status LEDs and logic count

**Recommendation for the next board revision.** Keep LED1 for CPU status
and add three indicators along the visible edge near it. Keep the current
logic placement. This review leaves the routed board, monitor and test ROM
unchanged.

**Revision B status.** The gate and placement review is complete. LED1
is the only indicator on the schematic. The [build plan](../PLAN.md#before-fabrication)
tracks load qualification in 14A, circuit changes in 14D and the monitor
change in 14E. The original direct RESET tap exceeds the load budget.

## Four indicators

| Legend | Proposed source | What it tells you |
| --- | --- | --- |
| 5V | VCC through its own resistor and LED to ground | The CPU rail is present. Use TP2 to check voltage. This light alone cannot establish power good. |
| RESET | Sense CPU_RESET# via a qualified buffer into spare U145.5 → .6 | Active low at F12, including a processor RESET instruction. RESET_ALLOW alone would miss that case. |
| HALT | HALT# at U144.2, sensed through spare U145.9 → .8 | Active low at H2. On this board HALT is an input driven by the startup sequencer. It cannot diagnose a software hang. |
| STATUS | Existing LED1, U180.5 → U170.6 → U145.4 | An independent 68030 indication, available even with JP2 fitted and no console. |

After qualification, use two non-inverting open-collector channels as sinks. Disconnect
the existing ground ties on their inputs and give each output its own
LED, series resistor and leakage shunt as on [LED1](local.md#flash-and-local-outputs).
Keep LED current off the CPU pins. U145 is on the back, about 57 mm
from LED1. Route HALT past the CPU only after checking its added load.
Keep clear of J8 and confirm line of sight with the panel cable fitted.

RESET and HALT should both light while external reset is held. Four
clocks separate their releases, only 250 ns at 16 MHz or 160 ns at
25 MHz. The 512-clock peripheral reset is also too short to see reliably.
Use TP10 and TP11 to resolve these events. Add pulse stretching only
on isolated indicator outputs if transient capture becomes a requirement.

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

### Electrical estimates

- For the same red LEDs as LED1, assume 1.7–2.2 V forward drop,
  4.75–5.25 V supply and 1 kΩ ±1% series resistance. The power LED
  takes roughly 2.5–3.6 mA. The two switched branches each take up to
  3.6 mA plus 1.13 mA shunt current. Allow 13.1 mA extra with all lit.
  Recalculate for different colours.
- [SN74LS07 SDLS021D](https://www.ti.com/lit/ds/symlink/sn74ls07.pdf)
  pp. 3–5 give pinout, 0.4 V at 16 mA, 0.2 mA low input current
  magnitude and 20 µA high input current. The original direct tap
  would add 0.20 mA to the reset pull-up's 7.80 mA bound, giving
  8.00 mA before other loads.
  The [reset budget](local.md#reset-calculations) allows 10.7 mA at
  the CPU. Recheck total leakage, the 50 pF allowance, release time
  and simultaneous sink dissipation.

### Indicator load check

**Calculation for Step 14A.** Run `make jlc-review` on Revision B and
read `build/jlcpcb/loads.csv`. The [routed calculation](fabrication.md#electrical-calculations)
counts 0.12 pF/mm and 0.30 pF per via. Add the [5 pF bipolar input
allowance](timing.md#fan-out-and-clock-skew) for one spare LS07 input
on each net. These are engineering estimates, before any new wiring.

| Net | Track, vias | Existing pF | With input pF | Spare to 50 pF |
| --- | --- | ---: | ---: | ---: |
| CPU_RESET# | 105.357 mm, 11 | 45.943 | 50.943 | −0.943 |
| HALT# | 50.242 mm, 5 | 37.529 | 42.529 | 7.471 |

Do not connect U145.2 directly to U145.5 on the current route. Evaluate
U197.8 (PERIPH_OK) first. U197.9 already senses F12 and U197.10 is tied
high, so its output follows external and CPU-generated reset. This 5 V
gate operates with U4 held in reset. Check its fan-out to U192 and U196,
added delay, power sequencing and isolation before selecting it. The
boundary load report omits PERIPH_OK. Include it in the revised checks.

For this alternative, the existing `/IO/PERIPH_OK` row in
`build/review/layout/routing.csv` gives 56.198 mm and five vias. Using
the [interface allowances](southbridge.md#electrical-limits), estimate
5 pF at U192.8, 10 pF at U196.1 and 5 pF at the proposed U145.5.
That gives 20 + 56.198 × 0.12 + 5 × 0.30 ≈ **28.244 pF** before the new
branch. This leaves 21.756 pF for routing, pads, coupling and probes
without another input on F12.

For HALT#, 7.471 pF allows at most 62.26 mm of additional track with no
vias or other parasitics. A new via consumes the equivalent of 2.5 mm.
Measure the actual branch from the existing net, including pads, coupling
and probe allowance. Recheck U144.4 feedback and the CPU input at H2.
Keep both nets within budget and verify the [reset limits](local.md#reset-calculations)
before accepting a route. No new tap or buffer has been qualified.

## Logic count

The placement export has **105 U references**. Of these, 87 implement
the northbridge and 12 the interface. The other six are U1 CPU, U2
clock buffer, U3 flash, U4 RP2354B, U5 USB sense buffer and U187 supervisor.
The SIMM and plug-in modules are counted as connectors. X1 is separate.

| Function | Packages | Scope |
| --- | ---: | --- |
| DRAM cycles and refresh isolation | 28 | U101–128, including U127–128 for refresh |
| Refresh and startup | 14 | U129–142 |
| Local decode, reset and bus control | 45 | U143–186 and U188 |
| I/O interface | 12 | U189–200 |

Run `make layout` then `python3 -m scripts.gate_review`. The script
uses the pin lists, existing logic functions and KiCad placement export.
Across 52 packages with independent gates or buffers, 142 of 176
outputs are used. The 34 spare channels include four on U145.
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

**Calculation only.** Counts, positions and loads use Revision B. No
revised circuit or heartbeat has been simulated.

**Required simulation.** Test external reset and the CPU RESET instruction
separately. Only external reset may restore the overlay. Repeat `make check`,
`make timing bringup` and `make jlc-review` with revised pin and load models.
Check the new gate count, spare outputs and placement. Exercise the
monitor with a controllable time source across rollover, delayed console
attachment, offline faults, commands during a dark pulse and payload
handoff. Check the latch trace and preserve all standalone ROM codes.

**Bench checks remain open.** No readings exist.

| Procedure | Pass limits for a revised board |
| --- | --- |
| Fit JP2, hold SW1 and ramp the rails per the [power procedure](schematic.md#bench-checks--open). Probe TP2 against TP1, TP10 at F12, TP11 at H2 and the two sink outputs. Release SW1 at 16 MHz. Repeat at the upper target only after qualification. | 5V visible at 4.75–5.25 V. RESET and HALT lit while asserted, sink lows ≤0.4 V, both off after release. HALT rises first. RESET transitions ≤1.5 periods. Meet all [startup limits](local.md#bench-checks--open). |
| With the alias removed, issue a supervisor RESET instruction from high ROM. Capture TP10, TP11, TP92, U197.8 and the RESET sink. | F12 and the RESET sink go low during peripheral reset. HALT# stays high, the alias stays off and RAM remains accessible. Use the capture to check the brief pulse. |
| Probe TP91 and TP95 with JP2 fitted. Power off, remove JP2 and repeat with the monitor online and idle for ten seconds. Run a command and hand off a valid image. | Steady diagnostic success and offline indication, no extra I/O dependency. Proposed online dark pulses 80–120 ms every 0.9–1.1 s. No alias restoration, lost input or extra writes after handoff. |
