# Revision D sourcing and programming

**14S · Offline review complete. Do not order.** The
[catalogue](https://github.com/thomasdstewart/leo68k/blob/main/hardware/jlcpcb.csv)
assigns each part by reference. Equal values in equal footprints can
require different grades. R307 and R318 are both 10 kΩ in 0603.
Only R307 sets a breaker threshold.

## Five-board estimate

On 2026-12-29 UTC the public JLCPCB detail pages linked in the catalogue
gave the following screen. Search results were incomplete, so a blank
code means unverified. No stock reservation, quotation, substitution
approval or lot inspection has taken place. Recheck manufacturer, order
suffix, drawing, orientation, quantity and losses against a dated cart.
Run `python3 -m scripts.sourcing` for the exceptions and target quantities.

| Per board | Disposition |
| --- | --- |
| 410 | Listed stock covers the [planning allowance](qualification.md#procurement), including J5. U302 has only seven listed for six required including loss. |
| 22 | Preorder or quote. Nineteen logic ICs plus R306, R312 and L300. Check minimum buys before accepting any reel. |
| 7 | Obtain exact SN74AS27D and SN74AHCT164PWR by global sourcing or consignment. Allow 22 and 17 respectively for the lot including two spare of each. |
| 1 | U4 requires RP2354B A3+ evidence before allocation. Never accept the catalogue code as stepping evidence. |
| 13 | No verified ordering code. Obtain selections and engineering approval for the seven lines below. |

The 453 factory placements include 426 SMT, 27 through-hole and the U3
socket within that through-hole count. The remaining two positions use
local U1 contacts and J2 socket. Install the CPU, SIMM and programmed
flash locally. Leave J1 and J10 empty. The 98 probes and four mounting
holes need no purchases. The schematic BOM includes the probes and bare
interfaces and omits the mounting holes.

## Drawing and rating checks

- **Missing selections.** R300/301 require 1 kΩ 2512, at least 0.5 W
  after derating (21.72² / 1000 = 0.472 W nominal). Request 1 W or
  higher and check fault pulses. Require 171 kΩ R308, 5.40 kΩ R315,
  31.7 kΩ R326 and 75.6 kΩ R330 in 0603. Do not round to the nearest
  stocked value. Require 0.1% **total** divider error per resistor.
  A ±0.1% part at 25 ppm/°C could reach ±0.25% over 60 °C before ageing.
  See the [14T screens](electrical.md). Divider precision alone cannot qualify the rails.
- **Capacitors.** C306–309 require 22 µF 50 V in 1210, retaining ≥30 µF
  together at working bias. C311–313 require 330 µF 10 V polymer in
  7343-31 case D. Reject 6.3 V or taller cases. Check surge, polarity,
  ESR and ripple. C305/321/323 propose 25 V X5R 1210 against a 10 V
  floor. Verify C305 retains 15–26 µF and confirm output stability.
  Check biased capacitance and temperature for all ceramics. C300 is
  1210, 50 V. C303 and C318 are C0G. See the
  [regulator limits and data sheet pages](integrated-power.md#startup-clock-and-reset).
- **Inlet.** Check J4 and J9 USB4105-GF-A shell stakes, cutout and plug access.
  Specify a certified C-to-C cable rated at least 60 W / 3 A and a source
  offering fixed 20 V at 3 A. Confirm both orientations under load.
  U300 requires QFN24 with exposed pad, U301 RPW0010A and U302 NDY0011A.
  Require the supplier to overlay the land, thermal pad and stencil
  drawings. D300 needs SMB (C98442). Reject SMA C8678.
  D301 uses DRV WSON6. D302/303 use DYA, listed as SOT-5X3 and identified
  as SOD523 in the [TI electrical table, pp. 3–5](https://www.ti.com/lit/ds/symlink/tpd1e10b06.pdf).
  Check [CC protection and return vias](rev-d-routing.md#inlet-protection).
- **Clock and output.** R317 is 220 Ω 0402 on the back beside TP21.
  Check U303 DBV, U304 DCU, U305/307 DDC and U306 RGT exposed pad.
  Preserve the TPS62130A suffix. L300 C553992 lists 1 µH, 20 mΩ and
  4.5 A with zero stock. Obtain hot saturation, ripple and rise limits.
  Keep [L1 and C26/27](qualification.md#supply-components) open too.
- **Manual work.** For five boards obtain 640 Mill-Max contacts, five
  spacers, five TE 5822021-4 sockets and five sets of removable parts.
  Review [fit and plating](mechanical.md), U1 usable depth, J2 retention,
  U3 finished holes and extraction access before solder. Continue the
  [lot checks](qualification.md#bench-checks--open) for U4 and L1.
  Qualify 91 placement origins, the three back-to-back pairs, 840 via
  risks and 881 small legends before 14V. Require written approval of any
  alternative after electrical, timing, thermal and mechanical review.

## J10 fixture and acceptance

**Bench open.** No programmed image, dump or PD trace has been measured.
Use [DS12499 pp. 4–9, 19–23](https://raw.githubusercontent.com/usb-c/STUSB4500/master/Doc/stusb4500_datasheet_v7.pdf),
[ST's sector API](https://github.com/usb-c/STUSB4500/blob/master/Firmware/Project/Src/USBPD_CUST_NVM_API.c)
and [UM2650 Rev 2 pp. 2–3, 39–42](https://raw.githubusercontent.com/usb-c/STUSB4500/master/Doc/User_manuals/um2650-the-stusb4500-software-programing-guide-stmicroelectronics_v2.pdf).

1. Key three spring pins on 2.54 mm centres to J10. Contact ground
   (3) first, SCL (1) and SDA (2) high impedance. Isolate J4 and J1.
   Supply only current-limited 5 V at J9. Require IN20 below 0.2 V.
   Enable open-drain 3.3 V I²C at 100 kHz with fixture pull-ups
   (start at 4.7 kΩ, verify rise ≤1 µs). Require ACK at 7-bit 0x28.
2. Read sectors 0–4 twice in order. Save identical 40-byte originals by
   serial and lot. Use the ST configuration tool to apply only the
   [specified fields](integrated-power.md#inlet-and-one-time-configuration) including
   both gate settings and source-current policy. Independently review
   decoded fields and unchanged bits, sign off and hash the binary.
   Use ST's erase, write, completion and exit sequence. Quarantine on
   timeout, interruption or mismatch. Never apply 20 V for recovery.
3. Dump immediately. Disable pulls and remove power until fully
   discharged. Reattach at 5 V, capture 0x70 then 0x85–0x8C before
   any writes and read the sectors again. Run
   `python3 -m scripts.pd_readback approved.bin immediate.bin cold.bin registers.bin`.
   Require exact binary matches and two fixed PDOs, 5 V / 0.5 A and
   20 V / 3 A. This checks neither the approved file's provenance nor
   actual negotiation. The automated tests use synthetic bytes only.
4. Disconnect the fixture. With a PD analyser, perform the
   [cold attach and rejection checks](integrated-power.md) before
   fitting removable parts. Archive dumps, hashes, decoded configuration,
   fixture version, analyser RDO and PS_READY traces and scope captures
   per board. Accept only the requested contract with both gates valid.
