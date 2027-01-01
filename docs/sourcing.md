# Parts sourcing and PD programming

**Offline review complete. Do not order.** The
[catalogue](../hardware/jlcpcb.csv)
assigns each part by reference. Equal values in equal footprints can
require different grades. R307 and R318 are both 10 kΩ in 0603.
Only R307 sets a breaker threshold. See [parts qualification](qualification.md)
for the electrical limits each part must meet.

## Procurement

Run `make jlc-review`. After changing the catalogue, refresh the Parts
column with `python3 -m scripts.jlcpcb --links`. The catalogue joins
each reference, value and footprint to its ordering code. In the [review pack](fabrication.md#reproduce-the-review),
`sourcing.csv` covers the schematic population, `purchasing.csv` aggregates
identical manufacturer numbers across values and `HOLD-quote.csv` is a
**subset** of purchasing. Never add those quantities a second time.
Run `python3 -m scripts.sourcing` for the exceptions and target quantities.

| Positions per board | Route | Disposition |
| ---: | --- | --- |
| 420 | Listed stock | Covers the planning allowance below, including J5. U302 has only seven listed for six required including loss. |
| 30 | Preorder or quote | R71–72, R74, R79–80, R83–85, U5, U107, U125, U143, U146, U148, U160–161, U168–169, U176, U185, U193–195, U201, U203, U206–207, R306, R312 and L300. Check minimum buys before accepting any reel. |
| 9 | Global sourcing or consignment | Exact SN74AS27D, SN74AHCT164PWR, TLV9024PWR and REF3425IDBVR. Allow 22, 17, 7 and 7 respectively including two spare of each. |
| 1 | Restricted lot | U4 [C39843328](https://jlcpcb.com/partdetail/C39843328). Requires RP2354B A3+ evidence before allocation. Never accept the catalogue code as stepping evidence. |
| 15 | No verified ordering code | R300–301, R308, R315, R326, R328, R330, R332, C306–309 and C311–313. Obtain selections and engineering approval. |

The 475 factory placements include 448 SMT, 27 through-hole and the U3
socket within that through-hole count. The remaining two positions use
local U1 contacts and J2 socket. Install the CPU, SIMM and programmed
flash locally. Leave J1 and J10 empty. The 98 probes and four mounting
holes need no purchases. The schematic BOM includes the probes and bare
interfaces and omits the mounting holes.

**Clock parts checked 2027-01-01 UTC.** Both buffers use C105237.
Fit C70 as a 100 nF bypass. The 0201 dampers are 1%, 50 mW.
See the [output table](clock-pairs.md#routed-calculations) for placement order.

| Ω | References | JLCPCB |
|---:|---|---|
| 27 | R70 | [C273268](https://jlcpcb.com/partdetail/C273268) |
| 30 | R73 | [C2094989](https://jlcpcb.com/partdetail/C2094989) |
| 51 | R77–78, R81–82 | [C163499](https://jlcpcb.com/partdetail/C163499) |
| 56 | R75–76 | [C2095240](https://jlcpcb.com/partdetail/C2095240) |
| 62 | R80 | [C2116017](https://jlcpcb.com/partdetail/C2116017) |
| 68 | R71–72, R79 | [C138127](https://jlcpcb.com/partdetail/C138127) |
| 75 | R74, R83–85 | [C2114195](https://jlcpcb.com/partdetail/C2114195) |

The last three values showed zero stock. Request cut tape or
consignment pricing and confirm TCR, placement, paste and pulse ratings.
R317 [390 Ω](https://jlcpcb.com/partdetail/C25109)
remains 0402, 1%. Check actual values and package codes against the
schematic at allocation.

**Earlier snapshot, 2026-12-29 UTC.** Checked the linked JLCPCB detail pages for
code, manufacturer, suffix, package and assembly mode. Searched the
[public parts index](https://jlcpcb.com/sitemap-index.xml) (148 English
parts maps) for unresolved numbers and packing variants. Search results
were incomplete, so a blank code means unverified. Absence from
that index cannot establish unavailability. Search links are leads only.
The manufacturer and package fields use catalogue wording, including
Jiangsu Changjing (JSCJ) for Q1 and SOT-23-5 for TI DBV at U5.
No stock reservation, quotation, substitution approval or lot inspection
has taken place. Recheck manufacturer, order suffix, drawing, orientation,
quantity and losses against a dated cart.

**Quantity calculation.** Assume five assembled boards for planning.
For each factory order code multiply total placements by five. Add the
published fixed loss (`lossNumber`) **plus** the large-use ratio times
the lot rounded up, then enforce `leastPatchNumber`. Compare this
conservative allowance with `overseasStockCount`. When short, budget
a fresh lot of at least `preMinPurchaseNum`. The presale balance
(`canPresaleNumber`) and packing count (`encapsulationNumber`) are
recorded separately. Confirm actual feed losses, cut quantities, order
multiples, presale eligibility and price.

- U117/U118 [C6930](https://jlcpcb.com/partdetail/C6930) is TI SN74ACT244PWR,
  PW TSSOP-20, 2,000 per reel (TI PDF p. 14). Stock field 96,479 against 10 plus one.
  U204 [C2863859](https://jlcpcb.com/partdetail/C2863859) is CD74HCT221M96,
  SOIC-16, 2,500 per reel, 762 against five plus one. Use the M96 grade
  (TI CD74HC221 PDF p. 11). Recheck [reset limits](management.md#calculations).
- U147, U181, U183 and U208 require [SN74AS27D](https://www.ti.com/product/SN74AS27/part-details/SN74AS27D),
  TI SOIC-14, 50 per tube (TI PDF p. 6). No verified code or reel
  equivalent. Request 22 including two spares or a full tube if required.
  U131–133 require [SN74AHCT164PWR](https://www.ti.com/product/SN74AHCT164/part-details/SN74AHCT164PWR),
  TSSOP-14, 3,000 per reel (TI PDF p. 15). Request 17 including two spares
  on an accepted carrier. TI pages confirm identity, live allocation is unconfirmed.
  Try [global sourcing](https://jlcpcb.com/help/article/how-to-use-jlcpcb-global-sourcing-parts-service)
  first, then [consignment](https://jlcpcb.com/help/article/how-to-consign-parts-to-jlcpcb).
  Get written agreement on tube or cut tape handling, losses, lot traceability
  and inspection. If declined, remove those refs from both supplier files,
  arrange local fitting and repeat verification before release. No substitutions
  without rechecking logic levels, timing, load, power, pinout and footprint.
- JLCPCB lists `manualWeld` for 18 bussed networks, J3, J6–8, JP1–4 and
  the U3 **socket** [C72122](https://jlcpcb.com/partdetail/C72122).
  Confirm access and selective or hand solder before releasing the order.
  Fit all three removable devices locally, including the programmed U3
  flash. The flash never takes the socket code. J2 [C3001926](https://jlcpcb.com/partdetail/C3001926)
  names TE 5822021-4 but says SMD for a through-hole socket. Withhold it
  pending drawing and finish confirmation. U1 requires a custom fixture.
- U2 and U6 use [C105237](https://jlcpcb.com/partdetail/C105237), CDCV304PWR.
  The tube [C1520045](https://jlcpcb.com/partdetail/C1520045)
  reported out of stock. [TI SCAS643I](https://www.ti.com/lit/ds/symlink/cdcv304.pdf)
  pp. 3–5 and PDF p. 10 cover the same CDCV304, PW eight-pin TSSOP,
  OE polarity, CMOS thresholds, four outputs, drive and timing. R changes
  150 per tube to 2,000 per reel. Retain the 0.65 mm lands and pin order.
  Verify feeder rotation at assembly.

## Drawing and rating checks

- **Missing selections.** R300/301 require 1 kΩ 2512, at least 0.5 W
  after derating (21.72² / 1000 = 0.472 W nominal). Request 1 W or
  higher and check fault pulses. Require 171 kΩ R308, 5.40 kΩ R315,
  31.7 kΩ R326, 3.24 kΩ R328, 3.65 kΩ R330 and 9.76 kΩ R332 in 0603. Do not round to the nearest
  stocked value. Require 0.1% **total** divider error per resistor.
  A ±0.1% part at 25 ppm/°C could reach ±0.25% over 60 °C before ageing.
  See the [voltage limits](usb-power.md#voltage-limits). Divider precision alone cannot qualify the rails.
- **Capacitors.** C306–309 require 22 µF 50 V in 1210, retaining ≥30 µF
  together at working bias. C311–313 require 330 µF 10 V polymer in
  7343-31 case D. Reject 6.3 V or taller cases. Check surge, polarity,
  ESR and ripple. C305/321/323/327/328 propose 25 V X5R 1210 against a 10 V
  floor. Verify C305 retains 15–26 µF. Screen direct 3V3 storage at 110–200 µF
  including removable modules, C311–313 together ≥750 µF and C326 ≥0.1 µF.
  Check stability over bias, ESR, load and temperature.
  Check biased capacitance and temperature for all ceramics. C300 is
  1210, 50 V. C303 and C318 are C0G. See the
  [regulator limits and data sheet pages](usb-power.md#startup-clock-and-reset).
- **Inlet.** Check J4 and J9 USB4105-GF-A shell stakes, cutout and plug access.
  Specify a certified C-to-C cable rated at least 60 W / 3 A and a source
  offering fixed 20 V at 3 A. Confirm both orientations under load.
  U300 requires QFN24 with exposed pad, U301 RPW0010A and U302 NDY0011A.
  Require the supplier to overlay the land, thermal pad and stencil
  drawings. D300 needs SMB (C98442). Reject SMA C8678.
  D301 uses DRV WSON6. D302/303 use DYA, listed as SOT-5X3 and identified
  as SOD523 in the [TI electrical table, pp. 3–5](https://www.ti.com/lit/ds/symlink/tpd1e10b06.pdf).
  Check [CC protection and return vias](usb-power.md#inlet-protection).
- **Clock and output.** R317 is 390 Ω 0402 on the back beside TP21.
  Check U303 DBV, U304 DCU, U305 DDC, U306 RGT exposed pad,
  U307 PW and U308 six-pin DBV. Reject REF3425T with different pinout.
  Require post-assembly [voltage screening](usb-power.md#voltage-limits).
  Search links for U307/308 do not establish stock or exact order codes.
  Preserve the TPS62130A suffix. L300 C553992 lists 1 µH, 20 mΩ and
  4.5 A with zero stock. Obtain hot saturation, ripple and rise limits.
  Keep [L1 and C26/27](qualification.md#supply-components) open too.
- **Manual work.** For five boards obtain 640 Mill-Max contacts, five
  spacers, five TE 5822021-4 sockets and five sets of removable parts,
  before local spares. See the [build list](../hardware/build-list.csv).
  Review [fit and plating](mechanical.md), U1 usable depth, J2 retention,
  U3 finished holes and extraction access before solder. Continue the
  [lot checks](qualification.md#bench-checks--open) for U4 and L1.
  Qualify 90 placement origins, the three back-to-back pairs, 823 via
  risks and 891 small legends before release. Require written approval of any
  alternative after electrical, timing, thermal and mechanical review.

## J10 fixture and acceptance

U300 negotiates the USB-C power contract and must be programmed once
through J10. **Bench open.** No programmed image, dump or PD trace has been measured.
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
   [specified fields](usb-power.md#pd-contract-and-one-time-configuration) including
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
   [cold attach and rejection checks](usb-power.md#bench-checks--open) before
   fitting removable parts. Archive dumps, hashes, decoded configuration,
   fixture version, analyser RDO and PS_READY traces and scope captures
   per board. Accept only the requested contract with both gates valid.
