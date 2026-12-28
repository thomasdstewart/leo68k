# Leo68k board review — error log

Review of all 113 U references (40 part numbers) against the datasheets in
`datasheets/` and `build/datasheets/` (fetched on demand via
`scripts/fetch_ti.py`), the KiCad schematic/PCB and the project docs.
Method: symbol pin names/numbers and PCB pad→net data cross-checked against
datasheet pinouts; floating-input audit over every IC; pull-up audit on
open-drain nets; decoupling distance audit (footprint anchors).

Severity: **E** = error / broken claim, **W** = warning / verify intent,
**OK** = verified correct (recorded so the check is not repeated).

## U1 — MC68030RC25 (footprint Leo:RC128_MillMax_1001, 128 pads A1–N13)

- **OK** package geometry. Real RC package is a 128-lead PGA on a 13×13 grid
  with 41 empty positions (1991 datasheet "128-Lead Pin Grid Array (RC and RP
  Suffix)"; UM §14.2). Footprint pad names are grid positions; the 41 missing
  pads match the datasheet die-cavity region row-by-row (N/M/L full, K 6–9,
  J/H/G/E 4–10, F 5–9, D 6–9 missing; row E = 6 pins confirmed by cropping
  the UM diagram). Symbol pins are keyed by the same grid positions; address
  bus mapping (A0–A10) spot-checked against UM §14.2 and matches.
- **OK** floating inputs: the nine dangling signal pins (RMC B1, BG B2, OCS
  D3, IPEND E13, STATUS J12, REFILL J13, CBREQ K1, DBEN M1, ECS M2) are all
  **outputs** per UM Table 5-2; dangling outputs are electrically fine. The
  five NC positions (D5, E12, F4, F10, K5) are the datasheet "do not connect"
  pins, left open as `docs/parts.md` instructs.
- **W** STATUS chain claim: `docs/board-review.md:18` says "STATUS | Existing
  LED1, U180.5 → U170.6 → U145.4", but U1.STATUS (J12) is unconnected on the
  PCB, so the documented CPU-status LED path cannot work. See E-2.

## U2 — CDCV304PW (8-pin TSSOP)

- **OK** pinout. Real TI CDCV304 (PW TSSOP-8): 1 CLKIN, 2 OE, 3 1Y0, 4 GND,
  5 1Y1, 6 VDD, 7 1Y2, 8 1Y3 (datasheet §4). The design symbol uses exactly
  this arrangement — the "unusual" 8-pin order is the real one.

## U3 — SST39SF040-70-4C-PHE

- **OK** package. Ordering table: N=PLCC, P=PDIP, W=TSOP, so PHE = 32-pin
  PDIP; symbol pin numbers 1–32 match datasheet Figure 4 (PDIP) pin-for-pin.
  Socketed as a removable boot flash (README sockets table).
- **W** decoupling distance vs docs: see E-3.

## U4 — RP2354B (footprint Leo:RP2354B_QFN80)

- **OK** EPAD: pad 81 is tied to GND. The nine unnamed pads in the footprint
  are paste-only reliefs (F.Paste layer only), not electrical.
  (Count corrected 5→9 in pass 6; the later pass at "Hidden pins and
  multi-unit" already said 9.)
- **W** QSPI pins 70–74 (QSPI_SD0–3, QSPI_SCLK) carry explicit
  `unconnected-` nets; there is no QSPI flash on the board (the boot flash is
  the parallel SST39SF040 on the 68k bus). Boot must therefore rely on the
  BOOT# pin (75 → /IO/BOOT#) / USB bootrom. Verify intent and that /IO/BOOT#
  is driven to the required level at reset; otherwise the RP2350 has no
  default boot source.
- **OK** power: 3V3/1V1/GND pads all connected.
- **OK** full pinout: all 80 symbol pin numbers/names match datasheet
  Figure 3 (QFN-80) pin-for-pin, verified by extracting PDF word bounding
  boxes (`pdftotext -bbox`, page 17) and aligning each pin number to its
  label geometrically. Note: plain-text extraction of the pinout figure is
  unreliable (rotated vertical labels scramble); a visual read of the figure
  can also mis-order the top row — coordinate alignment is authoritative.
  Symbol/footprint/datasheet numbering agree (1 = GPIO4 … 80 = GPIO3,
  66/67 = USB_DM/DP, 75 = QSPI_SS, 33/34 = SWCLK/SWDIO).

## U5 — SN74LVC1G17DBV

- **OK** pin 1 is NC on the datasheet (SOT-23-5 DBV: 1 NC, 2 A, 3 GND, 4 Y,
  5 VCC). The dangling pad 1 is intended.

## U104 — SN74F74DR

- **OK** not an error despite "dangling" 1Q/2Q: ARM# (pad 6 = 1Q#) and ACK#
  (pad 8 = 2Q#) are the used signals per `docs/dram.md:171-172`; the
  non-inverting outputs (5, 9) are unused by design; D inputs tied to VCC,
  PRE#/CLR# tied as required (1, 13 = /DRAM/LIVE).

## U145 — SN74LS07DR (hex open-collector buffer)

- **OK** open-collector outputs in use (1Y→CPU_RESET#, 2Y/3Y/4Y→LED_K nets)
  all have their pull-ups / series limit resistors: R5 680Ω to VCC on
  CPU_RESET#, R34/R54/R55 4.7k in the LED cathode nets. Unused channels 5Y/6Y
  open is fine (open-collector).

## U187 — TPS389001DSER

- **OK** RESET# (open-drain) net SUP_OK has R3 10k pull-up to VCC.

## U204 — CD74HCT221M96

- **OK** symbol matches TI CD74HCT221 pinout (1 1A, 2 1B, 3 1R, 4 1Q, 5 2Q,
  6 2CX, 7 2CXRX, 8 GND, 9 2A, 10 2B, 11 2R, 12 2Q, 13 1Q̄, 14 1CX, 15 1CXRX,
  16 VCC); unused half channel output left open is fine.

## RN9 / RN18 (resistor arrays)

- **OK** isolated arrays used as pull-ups with common pin 1 to the rail
  (RN18→3V3 for RTC_SDA/SCL/INT#/SWITCH0/1; RN9→VCC for RW/FC0–2/S0/S1).
  Spare elements 7–9 open is fine.

## J7 (DS3231 RTC connector)

- **OK** RTC_SDA/SCL/INT# have 4.7k pull-ups via RN18; external DS3231 module
  sits on the header, so on-module pull-ups are not a board error.

## Global audits performed

- **Floating inputs:** swept every IC for input/open-collector/bidirectional
  pins with unconnected or missing nets. Result: only U4 QSPI 70–74 (intended,
  see W above) and U145 5Y/6Y (open-collector outputs, fine). No floating
  inputs on any 74-series part.
- **Floating passive pins on ICs:** none.
- **Decoupling:** see E-3.

## Consistency pass (docs ↔ schematic ↔ PCB)

- **OK** README parts table vs BOM: all 40 rows match exactly — quantities
  and every listed U reference agree with the PCB (113 U refs, 40 part
  numbers, no phantom or missing entries).
- **OK** Part numbers mentioned anywhere in docs/README all resolve to real
  fitted parts. Three look-alikes are intentional and explained in the docs:
  MC68030EC/D (Motorola *Electrical Specifications* document number, cited
  as a source), SN74AHCT244 SCLS228O (timing.md cites it explicitly as the
  "Original" reference while the board fits SN74ACT244PWR), CDCV304PWR
  (qualification.md JLC ordering code for the same CDCV304PW).
- **OK** All 159 `Uxx.pin` citations in the docs point to pads that exist
  on the referenced footprint.
- **OK** docs/parts.md 68030 RC grid table: all 169 cells match the symbol
  pin names and footprint pads (including the 41 dash positions and five NC).
- **OK** J2's 14 dangling pads (11, 29, 35–38, 46, 48, 66–71) are exactly
  the NC/PRD1–4 positions documented in docs/parts.md SIMM pinout; the
  presence-detect pattern is called out there. Not an error.
- **OK** hardware/jlcpcb.csv BOM vs PCB: every BOM value exists on the
  board and all U-part quantities match the fitted counts.
- **OK** All relative file links in docs/README resolve.
- **OK** docs/schematic.md sheet guide matches actual per-sheet instance
  placement (Power/CPU/DRAM/Control/IO), and its counts check out:
  475 footprints, 98 TP probe pads, C101–C200 all 100 nF paired 1:1 with
  U101–U200, and "1,694 pins of the 107 logic packages" equals exactly the
  74-series pin total excluding the 5-pin U5.
- **OK** U187 TPS389001DSER footprint DSE0006A matches the TI DSE (WSON-6)
  pinout 1 SENSE, 2 GND, 3 MR, 4 VDD, 5 CT, 6 RESET.
- **OK** board-review.md four-indicator table verified against the netlist
  (RESET: U197.8→U145.5/6 + R54; HALT: U144.2→U185.9/10→U185.8→U145.9/8 +
  R55; STATUS chain exists but doc pin numbers off one stage — see E-2;
  LED anode 1 k series R33/R51–53 and 4.7 k cathode shunts R34/R54/R55
  all as documented).
- **W** Test suite: 34 of 116 tests error out with FileNotFoundError for
  generated artifacts (`build/review/netlist.xml`, `build/review/bom.csv`,
  …). Environmental — the review artifacts have not been generated in this
  checkout; regenerate before relying on the suite.
- **W** Reference-name collision: docs/parts.md and docs/simm.md use
  U1–U16 for the DRAM chips *on the SIMM module*, while on the main board
  U1 is the 68030 and U8/U9/U16 do not exist. Confusing for readers;
  consider renaming the module chips (e.g. M1–M16) in the docs.
- **Observation** J4 (USB micro-B) ID pin 4 is intentionally unconnected
  (device-only port); no doc contradicts this.
- **OK** hardware/footprints.csv (59 rows) matches the PCB footprint of
  every listed reference exactly.
- **OK** datasheets/SHA256SUMS verifies clean against the stored PDFs
  (contrast E-4: datasheets/ti.sha256 has four stale digests).
- **OK** All local file references in datasheets/README.md resolve.
- **OK** U4 RP2354B symbol pinout: all 80 pins match datasheet Figure 3
  (QFN-80) pin-for-pin (verified via PDF word-coordinate extraction; the
  figure's rotated vertical top-row labels defeat plain-text extraction).
- **OK** sim/parts.py hard-codes no conflicting part numbers (propagation
  envelopes only); J/JP jumper references on the PCB match the sheet-guide
  descriptions (JP1 HOLD, JP2 RP HOLD, JP3 REMOTE, JP4 WRITE).

## Errors / warnings (consolidated)

### E-1 · U4 RP2354B: no QSPI boot flash fitted — verify boot source (W)
QSPI_SD0–3 and QSPI_SCLK (pads 70–74) are explicit `unconnected-` nets and
no QSPI flash exists on the board. The RP2350/40 bootrom's first boot option
is QSPI flash; with none fitted the part must boot via the BOOT# pin (pad 75 →
/IO/BOOT#) forcing USB/UART bootrom, or be programmed externally. If /IO/BOOT#
is not held at the required level at reset the RP2354B will hang trying to
read nonexistent flash. Confirm intent in the boot docs and that /IO/BOOT# is
driven correctly at power-on.

### E-2 · docs/board-review.md STATUS chain pin numbers wrong (W)
`docs/board-review.md:18` documents the STATUS LED chain as
"U180.5 → U170.6 → U145.4". On the PCB the chain is U180.5 (/Control/LED) →
U170.5 input → U170.6 output (/Control/LED#) → U145.3 input → U145.4 sink.
The doc skips the inverter/buffer input pins (U170.5, U145.3). Functionally
the chain exists, but the documented pin numbers do not match the PCB netlist.
Note also U1.STATUS (J12) is unconnected: the "STATUS" LED is driven by the
U180 latch (fed from D25), not by the 68030 STATUS pin.

### E-3 · Decoupling: docs claim contradicted by PCB (W)
`docs/layout.md:197` claims longest supply-pin→bypass-pad distance 4.409 mm
and `:251` max VCC bypass radius 5.347 mm. Audit of footprint positions shows
U3 (socketed SST39SF040) 18.5 mm from the nearest VCC/GND capacitor, and
U151/U152 (SN74F521) 8.8 mm, U155 6.5 mm, and a cluster of SOIC-14 logic
parts 6.2 mm (anchor-to-anchor Euclidean; pin offsets cannot close a 18.5 mm
gap). Either the doc numbers are stale or the bypass placement regressed.
Re-run the extraction (`bypass.csv` per docs/layout.md) and reconcile.

### E-4 · datasheets/ti.sha256 stale digests (E, tooling)
`scripts/fetch_ti.py` fails the digest check for sn74hc14.pdf,
sn74hc161.pdf, sn74lvc1g08.pdf, sn74lvc244a.pdf ("Unexpected file or
revision") — TI has republished these datasheets since the digests were
pinned. Update the four sha256 values in `datasheets/ti.sha256`.

## Verified-correct summary (no action)

U1 pinout/footprint/NC positions; U2 CDCV304 pinout; U3 SST39SF040 DIP-32
pinout; U4 EPAD=GND and paste reliefs; U5 NC pin 1; U104 ARM#/ACK# taken
from 1Q#/2Q# as documented; U145 open-collector pull-ups/limit resistors;
U187 RESET# pull-up; U204 pinout; RN9/RN18 pull-up arrays; J7 RTC bus
pull-ups; no floating inputs on any IC; no floating passive pins on any IC.
74-series power-pin placement audit (GND/VCC on pins 7/14, 8/16, 10/20):
all 74-series ICs correct; the only rail mismatches are the LVC parts
(U189–U192, U200) which are intentionally on 3V3.

## Power / ground audit — second pass (2026-12-28)

Scope: every IC's power and ground pins (incl. hidden and multi-unit
checks), rail voltages, decoupling count/values, bulk capacitance and
regulator headroom. Method: manual s-expression parsing (the KiCad 7
CLI cannot load the KiCad 9 project): hardware/*.kicad_sch (475
instances, 60 symbols), hardware/leo68k.kicad_sym,
hardware/leo68k.kicad_pcb (475 footprints, 708 nets). 475 schematic
instances ↔ 475 PCB footprints, 1:1; the only pin/pad count delta is
U4 (81 symbol pins vs 82 pad keys — the extra key is the F.Paste
aperture, see OK below).

### E-5 · docs/schematic.md:41 decoupling count stale (W)

Doc claims "C101–200 are 100 nF ceramics, one per matching U reference
including U187" — i.e. 100 caps. The board actually carries
**C101–C208 = 108 caps**, all 100 nF, paired 1:1 with U101–U208
(108 ICs, zero rail mismatches). The board is correct and a superset;
the doc range/count is stale. Update docs/schematic.md:41 (and any
mirror of it) to C101–208 / 108 packages.

### OK · Hidden pins and multi-unit (verified)

- Symbol library: **0 hidden pins**; all 475 instances are unit 1 (no
  multi-unit parts used). The `_0_1`/`_1_1` sub-forms in
  leo68k.kicad_sym (120 of them) are KiCad graphical storage
  artifacts, not functional units.
- All 263 power_in/power_out pins on U parts connect to a net; none
  float. U4's 9 unnumbered no-net pads are F.Paste-only stencil
  apertures (3×3 grid at package center) — footprint artifact, not
  electrical; EPAD is pad 81 → GND.

### OK · U-part power-pin pinouts vs datasheets (verified)

- 74-series U1xx: GND/VCC at 7/14, 8/16, 10/20 all match standard
  pinouts; spot-checked against local datasheets: SN74F112 (8/16),
  SN74F521 (10/20), SN74AHCT157 (8/16), SN74AS27 (7/14),
  SN74LVC245A (10/20), CD74HCT221M96 U204 (8/16). Rail distribution:
  103 parts on VCC, 5 LVC interface parts (U189–U192, U200) on 3V3 —
  intentional.
- U1 MC68030RC25: all 24 power balls match the UM §14.2 RC PGA grid
  (VCC: C6, D4, D10, F2, F11, H3, H11, K4, K10, L6; GND: C5, C7, C9,
  E3, E11, F3, G3, G11, J3, J11, L5, L7, L8, L9).
- U2 CDCV304PW: GND=4, VDD=6 → AUX ✓. U3 SST39SF040 TSOP-32:
  VSS=16, VDD=32 → VCC ✓ (footprint Leo:DS1009-32AT1WX-0A2 is the
  TSOP variant, not PLCC 8/24). U5 SN74LVC1G17 DBV: NC=1, GND=3,
  VCC=5 ✓.
- U4 RP2354B QFN-80: pinout fully reconstructed from
  datasheets/rp2350-2025-07-29.pdf p.17 — IOVDD 5/15/24/29/41/50/60/76
  → 3V3; DVDD 10/32/51 → /IO/1V1; ADC_AVDD 59 → 3V3; VREG_PGND 62 →
  GND; VREG_VIN 64 → 3V3; USB_OTP_VDD 68 → 3V3; QSPI_IOVDD 69 → 3V3;
  EP 81 → GND. All correct.
- U187 TPS389001: VDD (pin 4) → VCC = 5 V; within recommended
  operating 1.5–5.5 V (abs-max 7 V) ✓.
- J2 SIMM (MT16D832M-6, datasheets/simm/mt16d832.htm): Vss 1/39/72 →
  GND, VDD 10/30/59 → VCC = 5 V match datasheet; PRD1–4 are NC/VSS on
  the module side, fine unconnected; the 3 unnumbered pads are
  np_thru_hole mounting holes.

### OK · Rails, decoupling, bulk, headroom (verified)

- J1 (Power symbol): VCC pins 1,3; GND/RET 2,4,6,8,10; 3V3 pin 5;
  AUX pin 7; MR# pin 9 → /Power/MR#. Rails: VCC = 5 V, AUX = 3.3 V,
  3V3 = 3.3 V.
- Decoupling sums match docs/power.md:129–131 exactly: VCC 144.700 µF
  (121 caps) vs doc 144.7; AUX 11.200 µF (4 caps) vs 11.2; 3V3
  physical 92.000 µF (25 caps) + RP2350 core nets /IO/1V1 9.6 µF +
  /IO/AVREG 4.7 µF = 106.3 vs doc 106.3 (docs count the internal-
  regulator nets under 3V3 — accounting convention, board matches).
- C1xx ↔ U1xx pairing: 0 rail mismatches (each cap sits on its paired
  IC's rail; 103 VCC + 5 3V3).
- Headroom: scripts/power.py budget ceilings (VCC 5300, AUX 200, 3V3
  2200 mA) match J1's ratings (5.3 / 0.2 / 2.2 A); doc budgets
  (VCC 4,663–5,173 mA; AUX 100; 3V3 1,700) are all under ceiling.

### OK · RP2350 internal regulator passives vs §6.3.8.2 (verified)

- L1 = 3.3 µH ✓ (required: fully shielded, 3.3 µH ±20%, DCR ≤ 250 mΩ,
  saturation ≥ 1.5 A, polarity-marked; RPi recommends
  AOTA-B201610S3R3-101-T). Note: the polarity-mark/saturation spec is
  a BOM-selection requirement; hardware/jlcpcb.csv is positional (no
  Designator column), so the chosen MPN cannot be verified from the
  repo — confirm on the BOM.
- C26 = 4.7 µF COUT ✓ (required 4.7 µF ±20%, ESR ≤ 250 mΩ,
  ESL ≤ 6 nH). C27 = 10 µF CIN ✓ (datasheet minimum 4.7 µF; the
  increase to 10 µF is the documented Step 14D change,
  docs/schematic.md:23). C28 = 4.7 µF + R35 = 33 Ω form the
  VREG_AVDD RC filter ✓ (matches Figure 19/22; VREG_AVDD 3.135–3.63 V
  fed from 3.3 V through the filter).
- VREG_VIN (U4.64) → 3V3, within 2.7–5.5 V ✓; LX (U4.63) → L1 →
  /IO/1V1 ✓; FB (U4.65) from the output rail ✓; PGND (U4.62) → GND ✓.
- docs/schematic.md:18 "1,694 pins of the 107 logic packages" —
  verified exactly: U1xx excluding U187 (TPS389001 supervisor) = 107
  packages, 1,694 symbol pins.

### OK · Clock and misc power (verified)

- X1 (ASE oscillator) and Y1 (ABM8-272-T3 + C43/C44 + R36 1 k series
  between Y1.3 and U4.31): /IO/XTAL and /IO/XOUT are distinct nets by
  design (drive-limiting resistor), not a naming error. J6/J7/J1/Q1
  power pins fine.

## Independent floating-input / pull-up audit — third pass (2026-12-28)

Method: re-parsed `hardware/*.kicad_sch`, `leo68k.kicad_sym` and
`leo68k.kicad_pcb` straight from the s-expressions with a custom tokenizer
(the project is KiCad 9 / `version 20250114`; the installed KiCad CLI 7.0.11
cannot load it). Built pad→net from the PCB (475 footprints, 707 nets) and
cross-referenced every pin's electrical type from the symbol library. This
pass was run independently of the entries above, then reconciled against them.

### Floating inputs (independent sweep of every IC)

Swept all 475 instances for input / open_collector / bidirectional / power_in /
tri_state pins whose PCB net is missing or an explicit `unconnected-` net.
Result — exactly the sets already on record, nothing new:

- **U4 RP2354B** QSPI_SD0–3 + QSPI_SCLK (pads 70–74), bidirectional, all on
  `unconnected-` nets (no QSPI flash fitted). = E-1 / U4 W. Corroborated.
- **U145 SN74LS07** 5Y/6Y (pads 10/12), open-collector *outputs*, open. Benign.
- **U1 MC68030** nine dangling signal pins (RMC B1, BG B2, OCS D3, IPEND E13,
  STATUS J12, REFILL J13, CBREQ K1, DBEN M1, ECS M2). **Independently confirmed
  all nine are outputs**: the 1991 datasheet DC table groups RMC, CBREQ, IPEND,
  DBEN, ECS, OCS, STATUS and REFILL under the output V_OH / I_OL rows, and the
  UM §5 signal table lists BG and STATUS as "Output". Dangling outputs are
  electrically fine. Matches the U1 entry above — no contradiction.
- **No floating input on any 74-series part** (independently confirmed; the only
  74-series open pins are U145's OC outputs and unused 244 outputs, all outputs).
- The five U1 NC positions (D5/E12/F4/F10/K5) are symbol-typed `no_connect` and
  left open per `docs/parts.md`. Correct.

### Pull-ups / pull-downs on every used net

Every open-collector/open-drain net in use has a resistive pull-up to a rail
(independently confirmed): CPU_RESET# ← R5 680 Ω; /Power/MR# ← R4 10 k;
SUP_OK ← R3 10 k; /Control/LED_K ← R34; /Control/RESET_LED_K ← R54;
/Control/HALT_LED_K ← R55. /Power/MR_SINK (Q1 drain) has no local pull-up but
reaches MR# (which has R4) only through JP3 — with JP3 open Q1 is simply
disabled, benign. All nine 68030 control inputs are individually pulled to VCC:
BR# R10, BGACK# R11, STERM# R12, CBACK# R13, CDIS# R14, MMUDIS# R15, IPL0# R16,
IPL2# R17, IPL1# R18 (all 10 k) — no CPU input is left to float. Control/sense
nets are all biased: KEY_IN (R59 10 k down + R58 1 k series), ISP_LOCK (R63 10 k
up), POR_RC (R62 10 k up + C53), SENSE (R1/R2 divider), VBUS (R45 100 k down),
ESP_EN (R48 10 k down, driven by U4.GP45).

**Open item (already U4 W, corroborated):** /IO/BOOT# ↔ R38 1 k ↔ /IO/BS ↔ SW2
(BOOTSEL to GND) carries **no pull-up/pull-down of its own**; its level is set
only by SW2 and by U4.75 (QSPI_SS). Confirmed present in the netlist; remains a
"verify intent" item, not a new error.

### Unused gates, open-drain, NC/reserved

No multi-gate 74-series part has a gate whose inputs are all left floating
(grouped per channel and swept). Unused channels appear only as unused *outputs*
(U118/U192 2Y1–4, U145 5Y/6Y, U180/U184/U186/U188/U193/U194/U195/U197/U198),
which is fine; no floating-gate inputs exist. Open-drain outputs without a
pull-up: none beyond the MR_SINK note above. NC/reserved pins left open, all
consistent with the datasheets: U1 five NC positions, U5 pin 1, U4 QSPI 70–74
(E-1), J2 SIMM PRD1–4 + NC, J4 USB ID (pin 4, connector ID pin — benign for
device-only use), RN9/RN18 spare array elements.

### RUN pin (RP_RUN) — confirmed intentional, not an error

The RP2350 RUN pin (U4.35, net RP_RUN) carries an external 47 k pull-down (R61
to GND), and the datasheet gives RUN an internal pull-up (Table 1430: RUN/SWCLK/
SWDIO reset state = Pull-Up; "Reset when driven low, run when driven high … can
be tied directly to IOVDD"). This is deliberate, not a mistake: RP_RUN also goes
through R37 1 k to P_RESET# (driven by U192.12 buffering PERIPH_OK, 1OE# tied
low), JP2 can ground RUN directly, and U201.13 receives it — all specified in
`docs/management.md` ("R61 loads RUN lightly", "JP2 grounds RUN directly", and
the RUN bench-check row requiring ≥3.05 V / ≤0.20 V at U192). RUN therefore
never floats; the external network sets its default and JP2 provides forced reset.

### Conclusion

The independent pass found **no new floating inputs, no missing pull-up on any
used net, no unterminated unused-gate inputs, and no un-pulled open-drain
output**. Every dangling pin is an output, an NC/reserved pin, or an explicit
`unconnected-` net already on record. Existing entries E-1…E-5 and the OK
sections stand; no contradictions were found.

## 5 V ↔ 3.3 V boundary audit — fourth pass (2026-12-28)

Scope: logic-level compatibility between the 5 V 68k northbridge and the
3.3 V RP2354B southbridge — thresholds on every rail-crossing net, 5 V
tolerance of the level shifters, fan-out against datasheet limits, and
output contention on the shared buses. Method: same custom s-expression
parser as the third pass (475 footprints, pin electrical types), threshold
cross-checks against the datasheet dumps (68030 MC68030EC-04 DC table;
SN74LVC244A/245A/574A/14A/1G17; SN74AS10; SN74AHCT08; RP2350 Table 1436
and errata RP2350-E9). Rail map: U4 plus the shifters U189–U192, U200, U5
run on 3V3; every other U part runs on VCC (5 V); J1 carries VCC/3V3/
AUX/MR#.

### E-6 · RP2350-E9 on A2 silicon defeats the 47 k WD/REPLY pull-downs — the A3+ mandate is load-bearing (W)

Errata RP2350-E9 ("Affects RP2350 A2", "Fixed by RP2350 A3"): any Bank 0
GPIO (pads 0–47) configured as input with the pad inside the undefined
logic region sources ≈120 µA and is held at ≈2.2 V; the internal pull-down
"is significantly weaker than the leakage current" and an external pull-down
of ≤8.2 kΩ is required to drive the pad below the leakage region. The
design's WD0–7 (GP8–15) and REPLY0–7 (GP16–23) are all Bank 0 and rely on
the RN15/RN16 8×47 k arrays for their idle default. 47 kΩ > 8.2 kΩ, so on
A2 silicon the pull-downs cannot mask E9: whenever firmware enables input
capture on these pins while U189/U190 are tri-stated, the pads sit at
≈2.2 V in the undefined region instead of a solid low. docs/southbridge.md
already mandates "Use A3 or later silicon to avoid RP2350-E9" — that mandate
is what makes the 47 k pull-downs sufficient, so it is load-bearing and the
BOM must enforce A3+ (A3/A4 both report CHIP_ID.REVISION 0x3; the boot ROM
version byte at 0x00000013 reads 0x3 for A3, 0x4 for A4). Notes: the QSPI
and USB PHY pads use a different pad macro and are unaffected; the SWD pads
share the fault-tolerant macro but are pull-up by default; USB_SENSE (GP47)
is Bank 0 yet always driven by U5, so its pad never enters the undefined
region.

### OK · Rail-crossing boundary: no 5 V signal reaches U4 (verified)

23 nets cross the rail boundary: A0–7, D24–31, RW, OFFER, PENDING,
BUS_OE#, READ_OE#, WR8, PERIPH_OK. Every 5 V→3.3 V path terminates in an
LVC receiver (U189–U192, U200: inputs accept 5.5 V regardless of VCC, with
Ioff partial-power-down protection); every 3.3 V→5 V path drives a
TTL-threshold receiver (AHCT VIH 2.0 V; RP VOH ≥2.62 V at IOVDD 3.3 V
gives ≥0.62 V spare high). U4-section audit: every U4 signal net is driven
only by 3V3-domain parts; no 5 V net connects to U4 directly, so the docs
rule "Keep all RP pins behind 3.3 V drivers" (docs/southbridge.md) is
verified. The RP2350 FT-pad 5 V tolerance is conditional ("IOVDD must be
powered to tolerate input voltages above 3.63 V", Table 1436) — never
stressed here because no 5 V net reaches U4, and LVC Ioff covers 5 V-first
sequencing on the shifters (docs/schematic.md:62–82: MR# before VCC, 3V3
enabled only with VCC valid and bus idle in reset, reverse order on
shutdown).

### OK · Electrical-limits table (docs/southbridge.md:211–218): all six rows verified

- CPU to LVC ≥2.4/≤0.5 into 2.0/0.8: 68030 DC table (VIH 2.0/VIL 0.8,
  VOH ≥2.4, VOL ≤0.5) into LVC TTL thresholds. Spare 0.4/0.3 ✓.
- AS to LVC controls ≥2.5/≤0.5: AS10 VOH ≥ VCC−2 gives ≥2.75 V at the
  4.75 V design minimum; the doc's 2.5 V corresponds to the datasheet's
  4.5 V test condition — conservative, real spare high is 0.75 V.
- LVC output to TTL or RP ≥2.2/≤0.55 at 24 mA: LVC244A/245A EC table.
  Spare 0.2/0.25 ✓.
- RP to LVC574A ≥2.62/≤0.5: RP2350 Table 1436 VOH min 2.62 V / VOL max
  0.5 V at IOVDD 3.3 V (IOH/IOL 2–12 mA). Spare 0.62/0.3 ✓.
- RP to U200 ≥2.62/≤0.5 against worst switching points 2.0/0.6: LVC14A
  Schmitt VT+ max 2.0 V, VT– min 0.6 V at VCC 3 V (0.4 at 2.7 V, monotonic
  in VCC; the 3.3 V±5% rail 3.135–3.465 V is inside the characterized
  range). Spare 0.62/0.1 ✓ — the 0.1 V low margin is the tightest corner
  on the table; U200 hysteresis and the two-stage conditioning of
  RAW_ACK/RP_READY/RP_IRQ (each passes two inverting stages, internal
  N_ACK/N_READY/N_IRQ) are the mitigations.
- AHCT to LVC ≥3.8/≤0.44 at 8 mA: SN74AHCT08 EC table (VOH ≥3.8 V at
  −8 mA, VOL ≤0.44 V at 8 mA, VCC 4.5 V). Spare 1.8/0.36 ✓.

### OK · Fan-out / load budgets (verified; D24/D25 exactly at budget)

build/review/timing/fanout.csv (399 rows): 0 nets over limit. The
limit_pF column implements two budgets: 130 pF on A0–7/AS#/DS#/RW (the
68030 output limit, docs/timing.md:78 and docs/parts.md:112; measured
36–41 pF) and 50 pF on the docs' "new logic outputs including probes"
rule. D24/D25 sit exactly at 50/50 — the doc allocation ("20 CPU + 5 RAM
transceiver + 5 disabled flash output + 10 local logic + 6 U189 + 4
wiring") and the sim extraction (U124/U167/U182 AHCT 10 pF each + U189
6 pF + CPU 10 pF + 4 pF wiring) agree on the total; the docs themselves
flag these as "limits to verify by extraction". OPEN 45/50. /IO/OFFER is
absent from fanout.csv because the southbridge glue (U189–U198) is outside
the sim model, but the docs' own budget (4 AHCT inputs ×10 + 1 LVC input
×5 + 5 wiring = 50 pF) lands exactly at the rule; netlist confirms the
receiver set (U196.6 drives U192.4, U194.3, U196.9, U196.12, U198.1).
R45 100 k on /IO/VBUS loads the 5 V rail by ≤50 µA — negligible.

### OK · Multi-driver buses and contention (verified)

WD0–7 (U4 GP8–15, RN16 47 k pull-downs, U189.B, U190.Q) and D24–31
(U1, U124/U182 AHCT245, U189.A) are intentional multi-driver buses with
complementary enables, not a topology error. Gate equations re-derived from
the netlist match docs/southbridge.md:175–183: BUS_OE# = !(XFER & IO_REQ &
PASS_IO) (U195.12), READ_OE# = !(XFER & IO_REQ & RD8) (U195.6), direction
latched by U193. U189 drives the CPU data bus only after U144 synchronized
ACK and U171 committed IO_DONE; U190 clocks WD on F_ACK (RAW_ACK
conditioned through U200's two inverting stages). Worst ideal slope
13.52 ns/V vs 20 ns/V allowed by U197
(docs) — consistent. No contention scenario found in which two drivers
enable simultaneously.

### OK · VBUS sense path (verified)

J4.1/D3.1 (TPD1E05U06 TVS) → /IO/VBUS (5 V) → U5.2 (LVC1G17 Schmitt
input, 5.5 V-tolerant, Ioff protects the unpowered state) → U5.4 →
/IO/USB_SENSE (3.3 V) → U4.58 (GP47). R45 100 k defines VBUS when absent.
The docs' "power-safe 3.3 V detector" claim is backed by the LVC1G17 Ioff
spec ("supports live insertion, partial-power-down mode, and back-drive
protection"); GP47 is always driven by U5, so the E9 undefined-region
condition cannot arise on this net even on A2 silicon.

## Reset / clock / strap audit — fifth pass (2026-12-28)

Scope: reset, clock distribution and configuration straps traced end-to-end
against datasheets; designer-symbol pin intent cross-checked against the TI
package diagrams for the remaining 74-series parts; strap polarities resolved.
No new errors this pass — every open item from passes 1–4 closed as OK below.

### OK · U192 LVC244A pin assignment (resolves earlier suspicion)

Designer symbol matches TI PW (TSSOP-20) Table 4-1 exactly: 1=1OE#,
2/4/6/8=1A1–4, 18/16/14/12=1Y1–4, 11/13/15/17=2A1–4, 19=2OE#,
9/7/5/3=2Y1–4, 10=GND, 20=VCC. The "standard" 244 memory (1Y1=3) is wrong;
the scrambled-looking mapping is the real PW pinout. Bank 1 buffers
{RW, /IO/OFFER, /IO/PENDING, PERIPH_OK} → {/IO/P_RW, /IO/P_OFFER,
/IO/P_PENDING, /IO/P_RESET#} toward U4; bank 2 inputs grounded, outputs NC
(harmless). The apparent /IO/P_PENDING pin-6-input/pin-14-output loop does
not exist: pin 14 sits on a separate net.

### OK · Remaining symbol-vs-datasheet pin tables (all match)

- SN74AHCT273 (U144): symbol matches TI Table 4-1 on all 20 pins
  (1=CLR, 2=1Q, 3=1D, 4=2D, 5=2Q, 6=3Q, 7=3D, 8=4D, 9=4Q, 10=GND, 11=CLK,
  12=5Q, 13=5D, 14=6D, 15=6Q, 16=7Q, 17=7D, 18=8D, 19=8Q, 20=VCC).
- SN74F112 (U188): matches (1=1CLK, 2=1K, 3=1J, 4=1PRE#, 5=1Q, 6=1Q#,
  7=2Q#, 8=GND, 9=2Q, 10=2PRE#, 11=2J, 12=2K, 13=2CLK, 14=2CLR#,
  15=1CLR#, 16=VCC).
- CD74HCT221 (U204): symbol pin numbers match TI top view (1/2/3=A/B/R,
  4&13 and 5&12 the Q/Q# pairs, 6/7=2CX/2CXRX, 9/10/11=2A/2B/2R,
  14/15=1CX/1CXRX). Symbol appends # to a few names TI does not bar —
  cosmetic only, numbers agree.
- SN74F161A: standard 74161 arrangement (11=QD, 12=QC, 13=QB, 14=QA)
  matches TI top view.
- SN74AS27: symbol matches TI D-package top view (1=1A, 2=1B, 3=2A, 4=2B,
  5=2C, 6=2Y, 7=GND, 8=3Y, 9=3A, 10=3B, 11=3C, 12=1Y, 13=1C, 14=VCC).

### OK · Clock frequencies inside every device limit

X1 ASEDV 16 MHz → U2 CDCV304 (spec 0–200 MHz; OE active-high, tied to AUX
= enabled) → 16 MHz to U1. U1 is MC68030RC25 = 25 MHz grade; EC-04 clock
table gives 12.5–25 MHz operating range for that grade, so 16 MHz is valid
(below the 12.5 MHz minimum only for the 20 MHz grade would be a problem —
not applicable). 68030 reset requirement ≥520 clocks = 32.5 µs @16 MHz is
covered by the supervisor delay with ~300× margin.

### OK · Supervisor thresholds (TPS389001) and CT delay

TPS389001 is the adjustable-threshold variant (VITN 1.15 V, VITP 1.157 V).
Divider R1=32.4k from VCC (5 V) / R2=10k to GND into SENSE: falling trip
1.15×4.24 = 4.876 V, rising 1.157×4.24 = 4.906 V at nominal — inside the
docs/power.md:40 requirement (falling ≥4.8166 V, rising ≤4.9763 V). C7=10nF
is within the specified 0–22 µF CT range; tPD ≈ 10.7 ms per SLVSD65 formula
(tPD(sec) = C_CT(µF)×1.07 + 25 µs). MR# chain (J1.9/JP1/SW1/Q1 via R4 10k)
and SUP_OK pull-up R3 10k verified open-drain compatible.

### OK · ASEDV enable polarity (X1.1 tied to AUX = always enabled)

Datasheet electrical table: "1" (VIH ≥ 0.7×Vdd) or open = oscillation;
"0" (VIL < 0.3×Vdd) = no oscillation / Hi-Z. Tying pin 1 to AUX (3.3 V)
keeps the oscillator running at all times — correct.

### OK · BOOTSEL strap (U4.75 / /IO/BOOT#)

RP2350 datasheet: driving QSPI CSn (physical pin 75) low externally selects
BOOTSEL (USB/UART) boot. Board: U4.75 = /IO/BOOT#, R38 1k in series to SW2;
the RP internal pull-up holds the strap high with SW2 open (normal boot),
closing SW2 pulls it low → BOOTSEL on next reset. This closes E-1's strap
question: the strap hardware is correct; the absence of QSPI flash remains a
boot-source design fact (E-1 unchanged).

### OK · RN3 A16–A23 pull-ups

RN3 = 8×47k, common pin 1 to VCC (5 V), on A16–A23. These are driven 5 V
address outputs of U1 feeding U3 (flash) and the glue array; pull-ups on
driven outputs are harmless redundancy and define the lines while U1 is in
reset. No contention with any other driver on those nets.

## Pin / footprint / datasheet audit — sixth pass (2026-12-28)

Scope: every symbol's pin numbers checked 1:1 against its PCB footprint and,
where a local datasheet exists, against the package drawing; polarised parts,
connector orientation, SMD pitches, and the open J5 pad-9 question resolved.
Method note: KiCad 7 python bindings cannot read the KiCad 9 board file
(version 20241229 → "more recent version"), so all comparisons used a custom
S-expression reader over the raw files. Only real references (`^[A-Z]+[0-9]+$`)
were compared — bare single-letter refs are symbol-library template
definitions, not instances.

### OK · Symbol ↔ PCB pin correspondence, all 475 refs

- Every real reference has an identical pad-number set on schematic and PCB
  (475/475, 1:1); schematic Footprint property vs PCB footprint ID:
  0 mismatches.
- Empty-numbered pads fully explained: J2 = 3× `np_thru_hole` mechanical
  mounting holes (benign); U4 = 9× F.Paste-only 3×3 stencil grid at package
  centre (benign, not electrical).

### OK · J5 pad 9 resolved — card-detect switch terminal, not an artifact

Open question from the working notes: the KiCad footprint
`microSD_HC_Hirose_DM3AT-SF-PEJM5` carries 9 numbered signal pads while the
Hirose DM3 datasheet states "Number of contacts : 8". Resolved:

- The Hirose drawing (datasheets/hirose-dm3.pdf, DM3AT section) shows the
  8 signal contacts (#1 DAT2, #2 CD/DAT3, #3 CMD, #4 VDD, #5 CLK, #6 VSS,
  #7 DAT0, #8 DAT1; P=1.1) **plus a card detection switch** ("CARD
  DETECTION SWITCH(A)/(B)", Normally Open). The "8 contacts" spec counts
  the signal contacts only.
- The footprint's extra pads — 9 (signal row, irregular 0.95 mm gap vs the
  1.1 mm pitch) and 10 (side, isolated) — are the two switch terminals;
  the footprint `descr` links the official DM3AT-SF-PEJM5 drawing.
- Board wiring is the correct active-low detect: J5.9 = /IO/SD_CD# with
  RN17 pull-up → U4 GP44 (pad 55); J5.10 = GND. Card insertion closes the
  NO switch → SD_CD# low. Works whether the switch's far terminal is pad 10
  or the shield tabs (all GND-side on this board).
- SPI-mode mapping verified functionally: pad 2 (CD/DAT3) → SD_CS# → GP33,
  pad 3 (CMD) → SD_TX (MOSI) → GP35, pad 7 (DAT0) → SD_RX (MISO) → GP32,
  pad 5 (CLK) → SD_CLK → GP34; DAT1/DAT2 (pads 8, 1) pulled up via RN17
  only. TX/RX naming is the designer's choice; the function is correct.

### OK · Polarised parts (D1–D3, Q1, LED1–LED4)

- D1–D3 TPD1E05U06DPYR: TI Table 4-1 — DPY = 2-pin X1SON, pin 1 = I/O,
  pin 2 = GND (unidirectional). Board: pin 1 = clamped signal, pin 2 = GND.
  Leo:DPY0002A pad geometry is identical to KiCad's standard
  Package_SON:Texas_DPY0002A_0.6x1mm_P0.65mm (pads ±0.35 mm). Note: the
  library *name* says P0.65 while its pads are 0.70 mm apart — a KiCad
  naming quirk, not a board issue.
- Q1 2N7002 (SOT-23): symbol 1=G/2=S/3=D; board G = pin 1 (/Power/SINK),
  S = pin 2 (GND), D = pin 3 (/Power/MR_SINK). Matches the standard
  SOT-23 N-FET pinout.
- LED1–LED4 KT-0603R: all four carry the cathode net on pin 1 (LED1
  /Control/LED_K, LED2 GND, LED3 /Control/RESET_LED_K, LED4
  /Control/HALT_LED_K; anodes on pin 2). Footprint has the pin-1 marker
  dot; docs/mechanical.md:129 documents the convention ("local pad 1 is
  cathode, match the green cathode mark to pad 1"). The Kento PDF package
  drawing is graphical (no text layer), so physical mark orientation rests
  on that documented convention + the footprint marker — consistent; no
  change needed. Observation: LED2's anode net is /Control/POWER_LED_A —
  if that net is 3V3 the LED is an always-on power indicator (verify
  intent; polarity itself is correct).

### OK · Connector orientation / pin order (J1–J8, JP1–JP4)

All header pitches measured 2.54 mm from board geometry. Net orders match
hardware/build-list.csv:

- J1 (2x05): VCC GND VCC GND 3V3 GND AUX GND MR# GND ✓
- J3 (1x06): 3V3 SWCLK GND SWDIO RP_RUN GND ✓ (build-list line names only
  SWCLK GND SWDIO RUN GND; pin 1 = 3V3 is the "Sense VTREF only" pin)
- J6 (1x06): 3V3 GND ESP_RX ESP_TX ESP_EN GND ✓ (build-list: "3V3 GND RX
  TX EN GND")
- J7 (1x06): 3V3 GND RTC_SDA RTC_SCL RTC_INT# GND ✓
- J8 (1x06): SWITCH0 SWITCH1 GND LAMP0 LAMP1 GND ✓ (build-list: "SW0 SW1
  GND OUT0 OUT1 GND" — same order, generic names)
- JP1–JP4 (1x02): shunt jumpers at 2.54 ✓
- J4 (Amphenol 10118193 micro-B): board 1=VBUS 2=DM 3=DP 4=ID(nc) 5=GND =
  standard USB micro-B order. The local PDF has no text layer (image-only),
  so this was verified against the USB micro-B standard convention, not the
  datasheet text — method flagged, result correct. (ID pin 4 NC already
  noted above.)

### OK · SMD pitches from pad geometry

Measured from footprint pad coordinates, not just names: TSSOP-14/16/20
@0.65 mm, SOIC-14/16/20W @1.27 mm, RP2354B QFN80 @0.4 mm grid, pin
headers @2.54 mm. All match the package names and JEDEC/EIA standards.
(0603/0805/1206/1210/2220 passives are KiCad standard EIA footprints.)

### OK · Remaining 74-series symbol pin tables (all match datasheets)

- SN74AS32DR (U176): symbol == TI (1=1A 2=1B 3=1Y 4=2A 5=2B 6=2Y 7=GND
  8=3Y 9=3A 10=3B 11=4Y 12=4A 13=4B 14=VCC).
- SN74F21DR (U184): symbol == TI (1=1A 2=1B 3=NC 4=1C 5=1D 6=1Y 7=GND
  8=2Y 9=2A 10=2B 11=NC 12=2C 13=2D 14=VCC).
- SN74AHCT74PWR (U193): symbol == TI (1=1CLR# 2=1D 3=1CLK 4=1PRE# 5=1Q
  6=1Q# 7=GND 8=2Q# 9=2Q 10=2PRE# 11=2CLK 12=2D 13=2CLR# 14=VCC).
  Board control pins all tied to defined levels (1PRE#/2PRE#/1CLR# = VCC,
  2CLR# = /IO/LIVE_IO); no floating inputs on U193.
- SN74ABT273PWR (U178, U179): TI sn74abt273.pdf pinout is **identical** to
  SN74AHCT273 (1=CLR 2=1Q 3=1D 4=2D 5=2Q 6=3Q 7=3D 8=4D 9=4Q 10=GND
  11=CLK 12=5Q 13=5D 14=6D 15=6Q 16=7Q 17=7D 18=8D 19=8Q 20=VCC), so the
  same symbol ordering is correct for both. The "odd interleaved" D/Q
  ordering is the real TI pinout, not a symbol error. Board spot-check:
  U101/U178/U179 pin 1 = CLR# net, 10 = GND, 11 = CLK, 20 = VCC ✓.
- Observation: net "OPEN" (U177.6 = AHCT273 FF3 Q) drives U176.2,
  U178.11, U184.4, U193.3/11 + TP98; its data input is /Control/OPEN_D
  (U177.7). One driver, five receivers — consistent; the name is unusual
  but not an error.

### W · ERROR_LOG internal inconsistency (fixed in this pass)

- The U4 section said "five unnamed pads"; the "Hidden pins and multi-unit"
  section said "9 unnumbered no-net pads". Actual count: 9 (3×3 F.Paste-only
  stencil grid). The U4 section was corrected to nine.

## Bus / control logic audit — seventh pass (2026-12-28)

Scope: bit-order mapping of every parallel bus path, active-high/low
polarity of every active-low net, address-decode overlap analysis against
spec/map.json, multi-driver contention sweep, and worst-case timing
recomputation at 16 and 25 MHz with the arithmetic shown. Method: the
spec/*.csv pin tables (the generated wiring source of truth;
`make check-schematic` passes) checked against the cached TI datasheets
in build/datasheets and the 68030 EC/UM extracts; timing budgets
independently recomputed and matched against sim/results reproduced
byte-identical to the committed tables.

No new errors this pass and no new warnings — every check closed OK
below. The two zero-slack margins at 25 MHz are documented design
behaviour, noted under timing.

### OK · Bit order: every parallel path is straight (no swaps or reversals)

- Transceiver conventions verified against the datasheets first, because
  every bit-order verdict rests on them: LVC245A (1=DIR, 2–9=A1–A8,
  10=GND, 11–18=B8–B1, 19=OE#, 20=VCC), LVC574A (1=OE#, 2–9=D1–D8,
  11=CLK, 12–19=Q8–Q1, 20=VCC) and LVC244A (1=1OE#, 2/4/6/8=1A1–4,
  18/16/14/12=1Y1–4, 19=2OE#, 9/7/5/3=2Y1–4) all match the CSV column
  order, so CSV column order = physical pin order project-wide.
- U189 (LVC245A, southbridge write path): the reversed-looking B column
  is the straight logical pairing A_n↔B_n → D24↔WD0 … D31↔WD7. U182
  (AHCT245, flash data) uses the same convention → FD0↔D24 … FD7↔D31.
- U190 (LVC574A, reply latch): REPLY0↔WD0 … REPLY7↔WD7 straight.
- U191 (LVC244A): scrambled PW pinout decoded pin-by-pin → A0↔PA0 …
  A7↔PA7 straight. U192 closed in pass 5.
- U121–U124 (AHCT245, SIMM buffers): D_n↔DQ(n+1) on all four, exactly
  the rule docs/simm.md:46 states; the offset-0 lane D31–D24↔DQ32–DQ25
  matches the simm.md contact table (big-endian byte lanes preserved).
- No swapped or reversed bit order found on any path (CPU data bus,
  WD0–7, REPLY0–7, PA0–7, SIMM DQ lanes, flash FD0–7).

### OK · Polarity: every active-low net consistent end-to-end

- DSACK chain re-derived from the equations (docs/local.md:212–215:
  ACK8#=!(ROM_ACK|LOCAL_ACK|(IO_DONE&XFER)), DSACK1#=ACK#,
  DSACK0#=ACK#&ACK8#, BERR#=!(BAD|TC6)) and matched at every layer:
  docs/bus.md:29 port table ↔ spec/map.json dsack_encoding
  {"8":2,"32":0,"inactive":3} ↔ 68030 spec. 8-bit device cycle →
  DSACK1:0=10; 32-bit DRAM → 00; waiting → 11.
- CIIN#: High = cacheable DRAM, Low = inhibit on flash/device cycles;
  the 0x00000000–0x0007FFFF reset-alias shadow holds it Low while
  overlay is active (matches reset_alias and the bus.md table); U149.6
  drives CPU L1 directly (docs/local.md:124).
- Sweep of every #-net (SIZE1#, WINDOW#, HIT#, IO_ARM#, ARM#, IO_DONE#,
  FBUS#, SLOT#, OE#, CE#, WE#, RAS#, CAS#, DS#, AS#, MR#, HALT#, BERR#,
  AVEC#, DSACK0/1#, CIIN#, FLASH#, P_RESET# …): naming, drive and
  receive polarity consistent; no active-high/low inversion found.
  U192 PERIPH_OK→P_RESET# closed in pass 5.

### OK · Address decode: no overlaps; every region decoded or faulted

Recomputed the docs/local.md:104–119 equations against spec/map.json:

- FLASHDEC: exactly 0xF0000000–0xF007FFFF, plus the low 512 KiB
  0x00000000–0x0007FFFF while overlay is active (ROM_OFF=0).
- LOCALDEC: exactly 0xD0000000, write-only, supervisor byte
  (SUPBYTE&!RW).
- IODEC: 0xE0000000–0xE00000FF with !(A7&A6) excluding offsets
  0xC0–0xFF — matches map.json io_blocks reserved [192,255]; the
  reserved hole faults through INVALID as intended.
- VECTOR: (FC==7)&BYTE&RW&A0&(A31..4==0xFFFFFF)&(A3..1!=0) matches the
  iack rule (mask 0xFFFFFFF1, level=(addr>>1)&7, vectors 24+level);
  FC7 never satisfies MEM=FC1^FC0, so VECTOR cannot overlap a memory
  decode.
- INVALID=!(CIIN#|FLASHDEC|LOCALDEC|IODEC|VECTOR) → BERR# for every
  unmapped region (ram_reserve, expansion, io_unused, rom_unused).
  No pairwise overlap between any two decodes.

### OK · Contention sweep: only the two intentional multi-driver groups

Swept every net with more than one driver: exactly D24–31 (U1,
U124/U182 AHCT245, U189) and WD0–7 (U4 GP8–15, RN16 pull-downs,
U189.B, U190.Q) — both already ruled intentional in pass 4 (complementary
enables BUS_OE#=!(XFER&IO_REQ&PASS_IO), READ_OE#=!(XFER&IO_REQ&RD8),
direction latched by U193; U189 drives the CPU bus only after U144
synchronized ACK and U171 committed IO_DONE). No scenario found in
which two drivers enable simultaneously. verify.py additionally checks
EN0–EN3 against FLASH_OE/IO_READ overlap on every transaction; all pass.

### OK · Worst-case timing at 16/25 MHz (arithmetic shown)

T = 62.5 / 40 ns; worst case over all delay scenarios (max-delay columns
of the reproduced sim/results tables).

- CIIN# setup — the tightest path, 0.5 ns at 25 MHz. Budget
  (docs/local.md:256–260): 20 + 5.5 + 4.5 + 5.5 + 2 routing + 2 setup
  = 39.5 ns from launch; margin = T − 39.5 → 62.5−39.5 = 23.0 and
  40−39.5 = 0.5, matching the sim exactly at both speeds. The leading 20
  is the documented sim convention "Apply address and control 20 ns after
  launch" (docs/timing.md:142); the gate terms are U147 SN74AS27 (5.5)
  + U148 SN74AS10 (4.5) + U149 SN74F21 (5.5), matching the sim/parts.py
  DELAY envelopes. The 2 ns setup / 8 ns hold are the RC25 synchronous-
  input limits (docs/bus.md:99); the sim checks stability at every rising
  edge (verify.py:78).
- Flash data → ACK launch. Analytic latest-valid: 11 + 7.3 + 5.5 = 23.8
  to FLASH#, + 70 CE# access + 9.5 buffer + 6 routing = 109.3 ns against
  4T → 250−109.3 = 140.7 and 160−109.3 = 50.7 (docs/local.md:243). The
  sim measures 160.3/70.3 (verify.py:87–88: valid = max(oe,
  max(start+20+wire+70, ce+70, rom_oe+35)) + 9.5 + wire); the analytic
  budget is the conservative one, both positive.
- Timeout release from AS#: 4.5 + 7.5 + 13 + 4.5 + 4 = 33.5 ns against
  the fixed 40 ns response window → 6.5 ns at both speeds (T-independent;
  docs/local.md:248). Sim "Response release" minimum 4.5 ns at 25 MHz.
- Sim worst-case margins at 25 MHz (minimum column): CIIN# setup 0.5,
  BERR# first opportunity 0.0, Termination setup 0.0 (max-delay
  scenarios), Register hold 0.6, DSACK skew 2.0, Read data hold 2.3
  (min-delay), Flash deselect 1.6, Flash/RAM→CPU write 3.2, Response
  release 4.5, Register setup 4.5. Every check ≥ 0: the design meets
  every 68030 requirement at 25 MHz in all modeled worst cases. The two
  0.0 margins sit exactly on the 68030's 2 ns setup boundary by
  construction — the docs already state the model "makes no guarantee of
  first-edge recognition on a board" (docs/timing.md:181–182) and the
  bench-check section mandates measurement; not a new issue.
- docs/timing.md:164–177 results table re-verified row-by-row against
  the reproduced sim/results CSVs: all 12 selected minima match (register
  setup/hold 5/0.6 and 4.5/0.6, CIIN# 23/0.5, DSACK skew 2/2, RAM data
  before first ACK 58.1/13.1, read data setup 130.5/63, write data setup
  182/114.5, release-before-write 3.2/3.2, flash deselect 1.6/1.6,
  BERR# first/deferred 0/62.5 and 0/40, refresh 7625/10505).
- Observation: the static "Load headroom (pF)" check reports 0 — D24/D25
  sit exactly at the 50 pF limit (docs/timing.md:79: "D24 and D25 reach
  50 pF … Recalculate before adding any receiver"). Documented boundary,
  not new; the simulation's per-net load table enforces it.
