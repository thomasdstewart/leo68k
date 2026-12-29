# Parts qualification

See [14S](rev-d-sourcing.md) for Revision D, including the current factory allocation and unresolved selections. The figures below describe Revision C.

**Steps 14C and 14N · Design review complete. Purchasing and fabrication remain on hold.**
The board still starts independently at 16 MHz with JP2 fitted and JP1, JP3 and JP4 open.
Figures below include [Revision C changes](power.md) unless marked historical.

## Key findings

- **374 of 377 positions proposed for factory assembly.** Of 347 SMT
  placements, 340 have exact codes. All 27 proposed through-hole parts
  have codes. Seven chips need exact-part sourcing. The [quote](#procurement)
  covers these, 20 short placements and U4.
- The old 4.7 µF C27 failed at initial tolerance alone. Revision C
  uses 10 µF. Require [lot evidence](power.md#regulator-and-reset)
  for both regulator capacitors, L1 and the divider.

- U1 depth, J2 plating thickness, exact capacitor drawings, U4 stepping,
  module drawings and actual lots require supplier evidence. No parts have
  been reserved, ordered or measured.

## Procurement

Run `make jlc-review`. After changing the catalogue, refresh the Parts
column with `python3 -m scripts.jlcpcb --links`. The [catalogue](../hardware/jlcpcb.csv) joins
each reference, value and footprint to its ordering code. In the [review pack](fabrication.md#reproduce-the-review),
`sourcing.csv` covers the schematic population, `purchasing.csv` aggregates
identical manufacturer numbers across values and `HOLD-quote.csv` is a
**subset** of purchasing. Never add those quantities a second time.

| Route | Positions per board | Disposition |
| --- | ---: | --- |
| Snapshot covers estimate | 346 | Recheck availability and assembly at quote |
| Preorder or source externally | 20 | J5, U5, U107, U125, U143, U148, U169, U176, U185, U193–195, U201, U203, U206–207, U146, U160–161, U168 |
| Customer supply to assembler | 7 | Exact TI devices below, subject to acceptance |
| Restricted lot | 1 | U4 [C39843328](https://jlcpcb.com/partdetail/C39843328). Withhold allocation until A3+ evidence, RP data sheet pp. 1359–1360 |
| Local work | 3 | J1 captive loom, J2 SIMM connector and U1 contact array |
| Do not fit | 0 | 98 test pads and four mounting holes are features, outside the count |

**Snapshot, 2026-12-29 UTC.** Checked the linked JLCPCB detail pages for
code, manufacturer, suffix, package and assembly mode. Searched the
[public parts index](https://jlcpcb.com/sitemap-index.xml) (148 English
parts maps) for unresolved numbers and packing variants. Absence from
that index cannot establish unavailability. Search links are leads only.
The manufacturer and package fields use catalogue wording, including
Jiangsu Changjing (JSCJ) for Q1 and SOT-23-5 for TI DBV at U5.

**Quantity calculation.** Assume five assembled boards for planning.
For each factory order code multiply total placements by five. Add the
published fixed loss (`lossNumber`) **plus** the large-use ratio times
the lot rounded up, then enforce `leastPatchNumber`. Compare this
conservative allowance with `overseasStockCount`. When short, budget
a fresh lot of at least `preMinPurchaseNum`. The presale balance
(`canPresaleNumber`) and packing count (`encapsulationNumber`) are
recorded separately. Confirm actual feed losses, cut quantities, order
multiples, presale eligibility and price. No stock or preorder is reserved.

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
  arrange local fitting and repeat verification in 14V. No substitutions
  without rechecking logic levels, timing, load, power, pinout and footprint.
- JLCPCB lists `manualWeld` for 18 bussed networks, J3, J6–8, JP1–4 and
  the U3 **socket** [C72122](https://jlcpcb.com/partdetail/C72122).
  Confirm access and selective or hand solder before releasing the order.
  Fit all three removable devices locally, including the programmed U3
  flash. The flash never takes the socket code. For five boards provide
  five of each removable device, five looms, five J2 sockets and 640
  U1 contacts before local spares. See the [build list](../hardware/build-list.csv).
  J2 [C3001926](https://jlcpcb.com/partdetail/C3001926) names TE 5822021-4
  but says SMD for a through-hole socket. Withhold it pending drawing and
  finish confirmation. U1 requires a custom fixture.

**U2 packing change.** The tube [C1520045](https://jlcpcb.com/partdetail/C1520045)
reported out of stock. Use [C105237](https://jlcpcb.com/partdetail/C105237),
CDCV304PWR. [TI SCAS643I](https://www.ti.com/lit/ds/symlink/cdcv304.pdf)
pp. 3–5 and PDF p. 10 cover the same CDCV304, PW eight-pin TSSOP,
OE polarity, CMOS thresholds, four outputs, drive and timing. R changes
150 per tube to 2,000 per reel. Retain the 0.65 mm lands and pin order.
Verify feeder rotation at assembly.

### Sockets and equipment

Use the [socket list](../hardware/sockets.csv) **and** the separate
[removable devices](parts.md#working-selections). Require a full MMU
MC68030RC25. Reject the Mill-Max 510 pattern. Hold the 128 individual
1001 contacts and spacer until Mill-Max reconciles **3.71 vs 0.371 mm**
and specifies usable engagement and force. The [conditional stack](mechanical.md#u1-processor)
needs 2.62–3.35 mm insertion. No safe release from the drawing alone.

The [Micron FPM table](../datasheets/simm/mt16d832.htm) confirms M means
tin/lead and G means gold. Require MT16D832M-6 with no X, 32 MiB,
60 ns, two banks. Obtain the actual finish certificate against
[TE sheet 1, notes 4 and 6](../datasheets/te-5822021.pdf), including
tin/lead over nickel and plating thickness. Check compliance and
[locator fit](mechanical.md#j2-memory). Use the 32-pin PH flash in the
CONNFLY socket. Program off board with the [specified adapter](../hardware/build-list.csv).

The same list separates board items, I/O assemblies and reusable tools.
J6–8 purchase codes supply headers only. Require carrier and harness
drawings against the [envelopes](mechanical.md#harness-and-enclosure)
before closing 14F qualification. Check J6 antenna clearance and 3.3 V peaks, J7 backup
isolation and bus rise time, and J8 cable bend above J7. See
[DS3231 pp. 2–5, 9](../datasheets/ds3231.pdf) for voltage, I²C and VBAT.
Use a noncharging holder for the proposed primary cell. Never feed power
through J3 or J4. Require the [J1 loom](power.md#harness-and-thermal-limits).

## Calculations

### Clock and crystal

[X1 ASEDV pp. 1, 4–5](../datasheets/abracon-asedv.pdf) gives L for
−40 to 85 °C, R for ±25 ppm, plus ±5 ppm five-year ageing at 25 °C.
At 16 MHz this gives 62.4981–62.5019 ns and 28.124–34.376 ns phases at
45–55% duty before jitter. Pins 1 and 4 share AUX, as does U2 OE.
Output ≥0.9 or ≤0.1 AUX meets U2's 0.7/0.3 thresholds with ≥0.627 V
static margin over 3.135–3.465 V. Typical input 3 pF plus 9.315 mm
at 0.12 pF/mm and two 0.30 pF vias gives 4.718 pF against 15 pF.
Include pads and probe. Allow 10 ms startup before the 4.75 V crossing
and verify valid clocks before releasing the interlock.

The 8 ns edge limit applies at X1. Verify the CPU's 4 ns limit after U2.
The 5 ps RMS period jitter figure at 25 °C cannot bound the shortest
cycle. U2's 100 ps skew applies at equal 10 pF loads. Actual branches
model 32.23–44.78 pF. At 24.9 MHz a 45% phase is only 18.07 ns against
19 ns. Require tighter duty and measured margin for the upper speed.
The 25 MHz simulation is a timing limit only.

[Y1 drawing 456603 p. 1](../datasheets/abracon-abm8-272.pdf) gives
12 MHz fundamental, 10 pF load, ESR ≤50 Ω, shunt ≤3 pF and drive
≤200 µW. C43 and C44 are 15 pF ±5% C0G. Series combination plus
assumed 2.5 pF stray gives 9.625–10.375 pF. Budget ±65 ppm for initial,
temperature and first-year ageing before pulling. Keep R36 at 1 kΩ
pending startup, USB and drive checks. [RP2350 release 9](../datasheets/rp2350-release-9.pdf)
p. 470 allows 1,000 ppm for maximum system clock operation.

### Supply components

- **R1/R2.** [C861323](https://jlcpcb.com/partdetail/C861323) and
  [C95204](https://jlcpcb.com/partdetail/C95204) specify 0.1% and
  25 ppm/°C. The [divider calculation](fabrication.md#electrical-calculations)
  leaves 15.2 mV startup margin before ageing. Require **total**
  error ≤1,000 ppm per element. One possible allocation is 200 ppm initial,
  450 ppm over 45 °C at 10 ppm/°C and 350 ppm for stress and ageing.
  Recheck the [supervisor limits](local.md#reset-calculations) if this
  cannot be guaranteed.
- **C26 and C27.** [RP pp. 410–413](../datasheets/rp2350-release-9.pdf)
  require COUT 3.76–5.64 µF, ESR ≤250 mΩ and ESL ≤6 nH. CIN needs
  ≥4.7 µF and ESR ≤50 mΩ. [Yageo pp. 3, 6, 21](../datasheets/yageo-mlcc.pdf)
  gives 4.7 µF ±10%, 25 V X7R. Initial range 4.23–5.17 µF already
  fails CIN at minimum. Multiplying by the X7R envelope of 0.85–1.15
  gives 3.5955–5.9455 µF before bias and ageing. This also fails to
  guarantee COUT. These screening corners still require measurement.
- **Revision C, C27 only.** [C326595](https://jlcpcb.com/partdetail/C326595)
  is CC0805KKX7R7BB106, 10 µF ±10%, 16 V X7R in 0805. Initial and
  temperature minimum 7.65 µF needs ≥61.44% retention under all other
  effects. Obtain DC bias curves to 3.465 V, impedance, height and
  inrush approval before release. Keep C26 within the
  two-sided range to 1.16 V. Do not copy the 10 µF change to C26.
  Review the same 4.7 µF parts at C28 and C41 for filter and remote
  bypass performance. Neither counts towards local C26 or C27.
- **Other capacitors.** Obtain guaranteed effective capacitance and
  impedance at the rail extremes for bulk and local bypasses. Use
  5.25 V for VCC and 3.465 V for AUX and 3V3. Require the exact TDK
  T000E and Samsung KAH drawings against the [height limits](mechanical.md#remaining-assignments).
  Verify C7 remains 9–11 nF in circuit. A voltage rating alone cannot
  establish retention.
- **L1.** [Abracon pp. 1, 4](../datasheets/abracon-aota-b201610s3r3.pdf)
  specifies shielded 3.3 µH ±20% and DCR ≤140 mΩ against 250 mΩ.
  The 30% drop Isat entries read 2.8 A typical and 2.4 A under **Max**.
  Do not infer a guaranteed minimum from that heading. Obtain written
  ≥1.5 A minimum at temperature and verify hot DCR and rise. White dot
  at pad 2, 1V1. See [layout review](power.md#layout-and-stencil).

### Pull networks and indicators

[Fenghua pp. 63–64](../datasheets/fh-a09.pdf) and the [network sheet
pp. 1–2](../datasheets/fh-network.pdf) show circuit A. Each SIP has
eight ±5% branches sharing pin 1 at the dot. RN1–14 use 47 kΩ to VCC,
RN15–16 use 47 kΩ to GND, RN17 uses 10 kΩ and RN18 4.7 kΩ to 3V3.
Reject isolated or reversed packs.

Revision C adds three more [C2286](https://jlcpcb.com/partdetail/C2286),
three [C21190](https://jlcpcb.com/partdetail/C21190) and two
[C23162](https://jlcpcb.com/partdetail/C23162). Board totals are
4, 8 and 9 respectively including R58 across all uses. [Uniroyal pp. 2–4](../datasheets/uniroyal-chip.pdf)
gives 0603, F ±1%, 100 mW. Worst 1 kΩ dissipation is 5.25²/990 =
27.85 mW. [Kento pp. 2–3](../datasheets/kento-0603r.pdf) specifies
1.8–2.4 V **at 20 mA**. The [14A target](board-review.md#indicator-load-check)
of 13.1 mA extra depends on Vf at lower current. For supply sizing assume
zero LED and sink drops. Three series paths plus two shunts draw at most
3 × 5.25/990 + 2 × 5.25/4653 = **18.17 mA** rounded up.
Each sink stays below 6.44 mA. The [supply budget](power.md#supply-calculations) includes this and the logic.
Match the cathode mark to pad 1.

## Verification and simulation

Run `python3 scripts/fetch_ti.py` then `python3 -m scripts.qualification`
to check 38 exact TI order codes against the [pinned PDFs](../datasheets/README.md).
The check reads the active production rows, package drawing and pin count.
Page numbers under procurement count PDF pages. Normal checks require no TI downloads.
`make check` reconciles the placement and quote totals, fitted LED quantities, network
commons and harness pinouts. `make jlc-review` exports the calculation rows.
The [routed timing sweep](fabrication.md#simulation-and-software-review)
uses the same logic. It does not simulate crystal startup, regulator
transients or measured jitter.

## Bench checks — open

No measurements exist. Record lot, temperature, supply, probe loading
and captures. Repeat across the agreed operating corners. Run the
[mechanical checks](mechanical.md#bench-checks--open) and
[independent boot](bringup.md#bench-checks--open) before I/O work.

| Procedure and probe points | Pass limits |
| --- | --- |
| With JP2 fitted and JP1, JP3 and JP4 open, ramp J1. Capture TP2, TP4, X1.1/.3, U2.1/.2, U1.E1 and the other [clock receivers](schematic.md#bench-checks--open). | X1 stable within 10 ms of valid AUX and before VCC reaches 4.75 V. CPU period 40–80 ns, phases 19–61 ns, edges ≤4 ns and skew ≤0.5 ns. |
| Sweep TP2 and temperature, measure TP5 and TP8 on both ramps with MR# released. Check C7 at TP6. | With selected divider, falling ≥4.8166 V, rising ≤4.9763 V, CT 9–11 nF. Verify reset sequence per [local checks](local.md#bench-checks--open). |
| Measure C26/27 on a biased impedance fixture over operating voltage and temperature. Capture TP3, TP104 and L1 current on load steps. | Meet capacitance, ESR, ESL and inductor limits above. DVDD 1.05–1.16 V, peak below guaranteed hot saturation, no excursion beyond 125 °C winding temperature. |
| Inspect U4 lot label. With power off open JP1–4. Apply sequenced power, verify RUN high and read CHIP_ID.REVISION and ROM byte 0x13 twice over J3. | Require [A3 or later](southbridge.md#pins-and-pio). Accept documented pairs (3,3) or (3,4) per RP pp. 1349–1350 and 1358–1359. Reject A2. Hold unknown pairs pending errata review. The [C39843328 listing](https://jlcpcb.com/partdetail/C39843328) alone gives no stepping guarantee. |
| With U4 running, use an independent counter on a buffered XOSC output or a de-embedded low-capacitance probe at Y1.3. Measure Y1 current with a calibrated low-loading fixture and calculate RMS current squared times motional ESR. | Reliable cold starts, 12 MHz within ±1,000 ppm against an independent reference, ≤200 µW drive and successful USB enumeration. |
| Before fitting, probe each SIP from pin 1 to 2–9, check LED polarity and read U3 twice in the programmer. After fitting, continuity-check every harness end to end with supplies removed. | Each branch within ±5%, cathode on 1, both 512 KiB reads byte-identical to image. Harnesses match the table and netlist, no shorts, no VBAT charging. Repeat [indicator checks](board-review.md#verification) on the revised assembly. |
