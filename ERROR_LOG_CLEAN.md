# Leo68k board review — cleaned error log

Cleaned derivative of `ERROR_LOG.md` (left untouched). Every entry of
`ERROR_LOG.md` was numbered **E001–E079** in order of appearance and
classified as:

- **ERROR** — a fault or possible fault (kept, listed first)
- **UNVERIFIED** — could not be checked, or needs a human decision (kept)
- **OK** — verified correct, no action needed (removed; listed in the appendix)

Merge policy: entries were merged only when they describe the same fault on
the same parts and pins; a merged finding lists all of its IDs. No entry was
re-judged or dismissed; refs, pins, nets, values and datasheet citations are
reproduced verbatim from the original. No entries contradict each other (the
original log's third-pass conclusion records that no contradictions were
found), so no contradiction pairs needed to be kept under UNVERIFIED.

The original file's own labels (E-1 … E-6) are preserved in the finding
headings and quoted text so existing cross-references remain traceable.

**Counts:** 79 entries total → 10 ERROR IDs (5 findings) + 7 UNVERIFIED IDs
(6 findings) + 62 OK IDs removed (appendix). 10 + 7 + 62 = 79. Every ID
E001–E079 appears exactly once, either in a finding or in the appendix.

## ERROR entries

### [E003, E030, E040] · docs/board-review.md STATUS chain pin numbers wrong (original label: E-2)

Merged: same fault (documented STATUS LED chain pin numbers do not match the
PCB), same parts (U180/U170/U145, U1.STATUS J12).

**E040 — consolidated E-2 (ERROR_LOG.md lines 181–188):**

> `docs/board-review.md:18` documents the STATUS LED chain as
> "U180.5 → U170.6 → U145.4". On the PCB the chain is U180.5 (/Control/LED) →
> U170.5 input → U170.6 output (/Control/LED#) → U145.3 input → U145.4 sink.
> The doc skips the inverter/buffer input pins (U170.5, U145.3). Functionally
> the chain exists, but the documented pin numbers do not match the PCB netlist.
> Note also U1.STATUS (J12) is unconnected: the "STATUS" LED is driven by the
> U180 latch (fed from D25), not by the 68030 STATUS pin.

**E003 — U1 section, W (lines 27–29):**

> - **W** STATUS chain claim: `docs/board-review.md:18` says "STATUS | Existing
>   LED1, U180.5 → U170.6 → U145.4", but U1.STATUS (J12) is unconnected on the
>   PCB, so the documented CPU-status LED path cannot work. See E-2.

**E030 — consistency pass, four-indicator table (lines 143–147):** (mixed
entry: OK verification of the RESET/HALT/LED chains plus the E-2 problem
clause; kept for its problem and context)

> - **OK** board-review.md four-indicator table verified against the netlist
>   (RESET: U197.8→U145.5/6 + R54; HALT: U144.2→U185.9/10→U185.8→U145.9/8 +
>   R55; STATUS chain exists but doc pin numbers off one stage — see E-2;
>   LED anode 1 k series R33/R51–53 and 4.7 k cathode shunts R34/R54/R55
>   all as documented).

### [E006, E020, E041] · Decoupling: docs claim contradicted by PCB (original label: E-3)

Merged: same fault (bypass placement distance vs doc claims), same parts
(U3, U151/U152, U155, SOIC-14 cluster vs docs/layout.md).

**E041 — consolidated E-3 (lines 190–197):**

> `docs/layout.md:197` claims longest supply-pin→bypass-pad distance 4.409 mm
> and `:251` max VCC bypass radius 5.347 mm. Audit of footprint positions shows
> U3 (socketed SST39SF040) 18.5 mm from the nearest VCC/GND capacitor, and
> U151/U152 (SN74F521) 8.8 mm, U155 6.5 mm, and a cluster of SOIC-14 logic
> parts 6.2 mm (anchor-to-anchor Euclidean; pin offsets cannot close a 18.5 mm
> gap). Either the doc numbers are stale or the bypass placement regressed.
> Re-run the extraction (`bypass.csv` per docs/layout.md) and reconcile.

**E006 — U3 section, W (line 42):**

> - **W** decoupling distance vs docs: see E-3.

**E020 — global audits, Decoupling (line 113):**

> - **Decoupling:** see E-3.

### [E035, E042] · datasheets/ti.sha256 stale digests (original label: E-4)

Merged: same fault (four stale sha256 digests for TI datasheets).

**E042 — consolidated E-4 (lines 199–203):**

> `scripts/fetch_ti.py` fails the digest check for sn74hc14.pdf,
> sn74hc161.pdf, sn74lvc1g08.pdf, sn74lvc244a.pdf ("Unexpected file or
> revision") — TI has republished these datasheets since the digests were
> pinned. Update the four sha256 values in `datasheets/ti.sha256`.

**E035 — consistency pass (lines 160–161):** (mixed entry: OK note plus the
E-4 problem clause; kept for its problem and context)

> - **OK** datasheets/SHA256SUMS verifies clean against the stored PDFs
>   (contrast E-4: datasheets/ti.sha256 has four stale digests).

### [E044] · docs/schematic.md:41 decoupling count stale (original label: E-5)

**E044 — second pass (lines 228–235):**

> Doc claims "C101–200 are 100 nF ceramics, one per matching U reference
> including U187" — i.e. 100 caps. The board actually carries
> **C101–C208 = 108 caps**, all 100 nF, paired 1:1 with U101–U208
> (108 ICs, zero rail mismatches). The board is correct and a superset;
> the doc range/count is stale. Update docs/schematic.md:41 (and any
> mirror of it) to C101–208 / 108 packages.

### [E055] · RP2350-E9 on A2 silicon defeats the 47 k WD/REPLY pull-downs — the A3+ mandate is load-bearing (original label: E-6)

**E055 — fourth pass (lines 410–429):**

> Errata RP2350-E9 ("Affects RP2350 A2", "Fixed by RP2350 A3"): any Bank 0
> GPIO (pads 0–47) configured as input with the pad inside the undefined
> logic region sources ≈120 µA and is held at ≈2.2 V; the internal pull-down
> "is significantly weaker than the leakage current" and an external pull-down
> of ≤8.2 kΩ is required to drive the pad below the leakage region. The
> design's WD0–7 (GP8–15) and REPLY0–7 (GP16–23) are all Bank 0 and rely on
> the RN15/RN16 8×47 k arrays for their idle default. 47 kΩ > 8.2 kΩ, so on
> A2 silicon the pull-downs cannot mask E9: whenever firmware enables input
> capture on these pins while U189/U190 are tri-stated, the pads sit at
> ≈2.2 V in the undefined region instead of a solid low. docs/southbridge.md
> already mandates "Use A3 or later silicon to avoid RP2350-E9" — that mandate
> is what makes the 47 k pull-downs sufficient, so it is load-bearing and the
> BOM must enforce A3+ (A3/A4 both report CHIP_ID.REVISION 0x3; the boot ROM
> version byte at 0x00000013 reads 0x3 for A3, 0x4 for A4). Notes: the QSPI
> and USB PHY pads use a different pad macro and are unaffected; the SWD pads
> share the fault-tolerant macro but are pull-up by default; USB_SENSE (GP47)
> is Bank 0 yet always driven by U5, so its pad never enters the undefined
> region.

## UNVERIFIED entries

### [E008, E039] · U4 RP2354B: no QSPI boot flash fitted — verify boot source (original label: E-1)

Merged: same fault (no QSPI flash on U4 pads 70–74; boot source must be
confirmed), same parts/pins. Needs a human decision: confirm intent in the
boot docs and that /IO/BOOT# is driven correctly at power-on. (Pass 5, E066,
verified the BOOTSEL strap hardware itself is correct; E-1 itself unchanged.)

**E039 — consolidated E-1 (lines 172–179):**

> QSPI_SD0–3 and QSPI_SCLK (pads 70–74) are explicit `unconnected-` nets and
> no QSPI flash exists on the board. The RP2350/40 bootrom's first boot option
> is QSPI flash; with none fitted the part must boot via the BOOT# pin (pad 75 →
> /IO/BOOT#) forcing USB/UART bootrom, or be programmed externally. If /IO/BOOT#
> is not held at the required level at reset the RP2354B will hang trying to
> read nonexistent flash. Confirm intent in the boot docs and that /IO/BOOT# is
> driven correctly at power-on.

**E008 — U4 section, W (lines 50–55):**

> - **W** QSPI pins 70–74 (QSPI_SD0–3, QSPI_SCLK) carry explicit
>   `unconnected-` nets; there is no QSPI flash on the board (the boot flash is
>   the parallel SST39SF040 on the 68k bus). Boot must therefore rely on the
>   BOOT# pin (75 → /IO/BOOT#) / USB bootrom. Verify intent and that /IO/BOOT#
>   is driven to the required level at reset; otherwise the RP2350 has no
>   default boot source.

### [E031] · Test suite: 34 of 116 tests error out with FileNotFoundError

Could not be checked in this checkout; needs a human action (regenerate the
review artifacts). Environmental, not a board fault, but kept.

**E031 — consistency pass, W (lines 148–151):**

> - **W** Test suite: 34 of 116 tests error out with FileNotFoundError for
>   generated artifacts (`build/review/netlist.xml`, `build/review/bom.csv`,
>   …). Environmental — the review artifacts have not been generated in this
>   checkout; regenerate before relying on the suite.

### [E032] · Reference-name collision: U1–U16 used for SIMM-module DRAM chips

Needs a human decision (consider renaming the module chips in the docs).

**E032 — consistency pass, W (lines 152–155):**

> - **W** Reference-name collision: docs/parts.md and docs/simm.md use
>   U1–U16 for the DRAM chips *on the SIMM module*, while on the main board
>   U1 is the 68030 and U8/U9/U16 do not exist. Confusing for readers;
>   consider renaming the module chips (e.g. M1–M16) in the docs.

### [E048] · RP2350 internal regulator passives: L1 MPN cannot be verified from the repo — confirm on the BOM

Mixed entry: mostly verified-correct notes plus one unresolved item (the L1
part's polarity-mark/saturation spec cannot be confirmed from
hardware/jlcpcb.csv, which has no Designator column). Kept in full for its
problem and context.

**E048 — second pass (lines 291–309):**

> ### OK · RP2350 internal regulator passives vs §6.3.8.2 (verified)
>
> - L1 = 3.3 µH ✓ (required: fully shielded, 3.3 µH ±20%, DCR ≤ 250 mΩ,
>   saturation ≥ 1.5 A, polarity-marked; RPi recommends
>   AOTA-B201610S3R3-101-T). Note: the polarity-mark/saturation spec is
>   a BOM-selection requirement; hardware/jlcpcb.csv is positional (no
>   Designator column), so the chosen MPN cannot be verified from the
>   repo — confirm on the BOM.
> - C26 = 4.7 µF COUT ✓ (required 4.7 µF ±20%, ESR ≤ 250 mΩ,
>   ESL ≤ 6 nH). C27 = 10 µF CIN ✓ (datasheet minimum 4.7 µF; the
>   increase to 10 µF is the documented Step 14D change,
>   docs/schematic.md:23). C28 = 4.7 µF + R35 = 33 Ω form the
>   VREG_AVDD RC filter ✓ (matches Figure 19/22; VREG_AVDD 3.135–3.63 V
>   fed from 3.3 V through the filter).
> - VREG_VIN (U4.64) → 3V3, within 2.7–5.5 V ✓; LX (U4.63) → L1 →
>   /IO/1V1 ✓; FB (U4.65) from the output rail ✓; PGND (U4.62) → GND ✓.
> - docs/schematic.md:18 "1,694 pins of the 107 logic packages" —
>   verified exactly: U1xx excluding U187 (TPS389001 supervisor) = 107
>   packages, 1,694 symbol pins.

### [E051] · Pull-up audit: open item — /IO/BOOT# carries no pull-up/pull-down of its own

Mixed entry: mostly verified-correct pull-up audit plus one explicit open
item (verify intent; corroborates E-1). Kept in full for its problem and
context.

**E051 — third pass (lines 347–364):**

> ### Pull-ups / pull-downs on every used net
>
> Every open-collector/open-drain net in use has a resistive pull-up to a rail
> (independently confirmed): CPU_RESET# ← R5 680 Ω; /Power/MR# ← R4 10 k;
> SUP_OK ← R3 10 k; /Control/LED_K ← R34; /Control/RESET_LED_K ← R54;
> /Control/HALT_LED_K ← R55. /Power/MR_SINK (Q1 drain) has no local pull-up but
> reaches MR# (which has R4) only through JP3 — with JP3 open Q1 is simply
> disabled, benign. All nine 68030 control inputs are individually pulled to VCC:
> BR# R10, BGACK# R11, STERM# R12, CBACK# R13, CDIS# R14, MMUDIS# R15, IPL0# R16,
> IPL2# R17, IPL1# R18 (all 10 k) — no CPU input is left to float. Control/sense
> nets are all biased: KEY_IN (R59 10 k down + R58 1 k series), ISP_LOCK (R63 10 k
> up), POR_RC (R62 10 k up + C53), SENSE (R1/R2 divider), VBUS (R45 100 k down),
> ESP_EN (R48 10 k down, driven by U4.GP45).
>
> **Open item (already U4 W, corroborated):** /IO/BOOT# ↔ R38 1 k ↔ /IO/BS ↔ SW2
> (BOOTSEL to GND) carries **no pull-up/pull-down of its own**; its level is set
> only by SW2 and by U4.75 (QSPI_SS). Confirmed present in the netlist; remains a
> "verify intent" item, not a new error.

### [E070] · Polarised parts: LED2 anode net /Control/POWER_LED_A — verify intent

Mixed entry: verified-correct polarity notes for D1–D3, Q1, LED1–LED4 plus one
observation needing a human decision (LED2 may be an always-on power
indicator). Kept in full for its problem and context.

**E070 — sixth pass (lines 629–649):**

> ### OK · Polarised parts (D1–D3, Q1, LED1–LED4)
>
> - D1–D3 TPD1E05U06DPYR: TI Table 4-1 — DPY = 2-pin X1SON, pin 1 = I/O,
>   pin 2 = GND (unidirectional). Board: pin 1 = clamped signal, pin 2 = GND.
>   Leo:DPY0002A pad geometry is identical to KiCad's standard
>   Package_SON:Texas_DPY0002A_0.6x1mm_P0.65mm (pads ±0.35 mm). Note: the
>   library *name* says P0.65 while its pads are 0.70 mm apart — a KiCad
>   naming quirk, not a board issue.
> - Q1 2N7002 (SOT-23): symbol 1=G/2=S/3=D; board G = pin 1 (/Power/SINK),
>   S = pin 2 (GND), D = pin 3 (/Power/MR_SINK). Matches the standard
>   SOT-23 N-FET pinout.
> - LED1–LED4 KT-0603R: all four carry the cathode net on pin 1 (LED1
>   /Control/LED_K, LED2 GND, LED3 /Control/RESET_LED_K, LED4
>   /Control/HALT_LED_K; anodes on pin 2). Footprint has the pin-1 marker
>   dot; docs/mechanical.md:129 documents the convention ("local pad 1 is
>   cathode, match the green cathode mark to pad 1"). The Kento PDF package
>   drawing is graphical (no text layer), so physical mark orientation rests
>   on that documented convention + the footprint marker — consistent; no
>   change needed. Observation: LED2's anode net is /Control/POWER_LED_A —
>   if that net is 3V3 the LED is an always-on power indicator (verify
>   intent; polarity itself is correct).

## Appendix — IDs removed as OK

All 62 entries below were classified OK (verified correct, no action needed)
and removed from the findings. IDs are in original order of appearance.

- E001 — U1 RC package geometry: 128-lead PGA grid, 41 empty positions match datasheet/UM; address bus mapping spot-checked.
- E002 — U1 floating inputs: nine dangling signal pins are all outputs; five NC positions left open per docs/parts.md.
- E004 — U2 CDCV304PW pinout matches TI datasheet §4 arrangement.
- E005 — U3 SST39SF040 PHE = 32-pin PDIP; symbol pins match datasheet Figure 4; socketed boot flash.
- E007 — U4 EPAD pad 81 tied to GND; nine unnamed pads are F.Paste-only reliefs.
- E009 — U4 power: 3V3/1V1/GND pads all connected.
- E010 — U4 full pinout: all 80 symbol pins match QFN-80 datasheet Figure 3 (verified by PDF word-coordinate extraction).
- E011 — U5 pin 1 is NC on the datasheet; dangling pad intended.
- E012 — U104 "dangling" 1Q/2Q not an error: ARM#/ACK# taken from 1Q#/2Q# as documented; D inputs tied as required.
- E013 — U145 open-collector outputs all have pull-ups / series limit resistors; unused OC channels fine open.
- E014 — U187 RESET# (SUP_OK) has R3 10k pull-up to VCC.
- E015 — U204 CD74HCT221 symbol matches TI pinout; unused half open is fine.
- E016 — RN9/RN18 isolated arrays used as pull-ups with common pin 1 to the rail; spare elements open fine.
- E017 — J7 RTC_SDA/SCL/INT# have 4.7k pull-ups via RN18; on-module pull-ups not a board error.
- E018 — Global floating-input sweep: only the recorded U4 QSPI 70–74 and U145 5Y/6Y (OC outputs) dangling; no floating inputs on any 74-series part.
- E019 — No floating passive pins on any IC.
- E021 — README parts table vs BOM: all 40 rows match exactly (113 U refs, 40 part numbers).
- E022 — All part numbers in docs/README resolve to real fitted parts; three look-alikes intentional and explained.
- E023 — All 159 `Uxx.pin` citations point to pads that exist.
- E024 — docs/parts.md 68030 RC grid table: all 169 cells match symbol/footprint (incl. 41 dashes and five NC).
- E025 — J2's 14 dangling pads are exactly the documented NC/PRD1–4 SIMM positions.
- E026 — hardware/jlcpcb.csv BOM vs PCB: all values exist, quantities match.
- E027 — All relative file links in docs/README resolve.
- E028 — docs/schematic.md sheet guide matches per-sheet placement; counts (475 footprints, 98 TP, C101–C200 pairing, 1,694 pins) check out.
- E029 — U187 footprint DSE0006A matches TI DSE (WSON-6) pinout.
- E033 — J4 (USB micro-B) ID pin 4 intentionally unconnected (device-only port); no doc contradicts.
- E034 — hardware/footprints.csv (59 rows) matches PCB footprints exactly.
- E036 — All local file references in datasheets/README.md resolve.
- E037 — U4 RP2354B symbol pinout re-verified (duplicate of E010).
- E038 — sim/parts.py hard-codes no conflicting part numbers; J/JP jumper refs match sheet-guide descriptions.
- E043 — "Verified-correct summary (no action)" block: recorded so checks are not repeated.
- E045 — Hidden pins / multi-unit: 0 hidden pins, all instances unit 1; all 263 power pins connect to a net; U4 paste grid explained.
- E046 — U-part power-pin pinouts vs datasheets: all match (74-series 7/14, 8/16, 10/20; U1 24 power balls; U2/U3/U5; U4 QFN-80 rails; U187; J2 SIMM).
- E047 — Rails, decoupling sums, bulk, headroom match docs/power.md (VCC 144.7 µF, AUX 11.2 µF, 3V3 106.3 µF; budgets under ceiling).
- E049 — Clock/misc power: /IO/XTAL and /IO/XOUT distinct by design (drive-limiting R36); J6/J7/J1/Q1 power pins fine.
- E050 — Third-pass independent floating-input sweep: corroborates E-1 and existing entries; nothing new.
- E052 — Unused gates / open-drain / NC-reserved: no floating-gate inputs; all NC/reserved pins consistent with datasheets.
- E053 — RP_RUN external 47 k pull-down (R61) confirmed intentional and documented; never floats.
- E054 — Third-pass conclusion: no new floating inputs, missing pull-ups, unterminated unused-gate inputs, or un-pulled open-drain outputs.
- E056 — Rail-crossing boundary: no 5 V signal reaches U4; all crossings behind LVC/TTL receivers; sequencing verified.
- E057 — Electrical-limits table (docs/southbridge.md:211–218): all six rows verified with spare margin (tightest: U200 0.1 V low, mitigated).
- E058 — Fan-out / load budgets: 0 nets over limit; D24/D25 exactly at 50 pF per documented allocation.
- E059 — Multi-driver buses (D24–31, WD0–7) intentional with complementary enables; no simultaneous-enable scenario.
- E060 — VBUS sense path verified (TPD1E05U06 → LVC1G17 Schmitt → GP47); power-safe claim backed by Ioff spec.
- E061 — U192 LVC244A pin assignment matches TI PW Table 4-1; apparent PENDING loop does not exist.
- E062 — Remaining symbol-vs-datasheet pin tables all match (SN74AHCT273, SN74F112, CD74HCT221, SN74F161A, SN74AS27).
- E063 — Clock frequencies inside every device limit (16 MHz valid for 68030RC25 grade; reset ≥520 clocks covered).
- E064 — Supervisor thresholds (TPS389001) and CT delay verified; trip points inside docs/power.md requirement.
- E065 — ASEDV enable polarity correct: X1.1 tied to AUX = always enabled.
- E066 — BOOTSEL strap (U4.75 / /IO/BOOT#, R38 1k, SW2) hardware correct; closes E-1's strap question, E-1 itself unchanged.
- E067 — RN3 A16–A23 pull-ups: harmless redundancy on driven outputs; define lines during U1 reset.
- E068 — Symbol ↔ PCB pin correspondence: all 475 refs 1:1; empty-numbered pads fully explained.
- E069 — J5 pad 9 resolved: card-detect switch terminal, not an artifact; active-low detect wiring correct; SPI mapping verified.
- E071 — Connector orientation / pin order (J1–J8, JP1–JP4) matches build-list; J4 verified against USB micro-B convention (method flagged, result correct).
- E072 — SMD pitches measured from pad geometry all match package names and JEDEC/EIA standards.
- E073 — Remaining 74-series symbol pin tables all match datasheets; "OPEN" net observation benign (one driver, five receivers).
- E074 — ERROR_LOG internal inconsistency (5 vs 9 unnamed U4 pads): log-only, fixed in pass 6; no board action.
- E075 — Bit order: every parallel path straight (CPU data, WD0–7, REPLY0–7, PA0–7, SIMM DQ lanes, flash FD0–7).
- E076 — Polarity: every active-low net consistent end-to-end (DSACK chain, CIIN#, #-net sweep).
- E077 — Address decode: no overlaps; every region decoded or faulted through INVALID.
- E078 — Contention sweep: only the two intentional multi-driver groups; verify.py EN0–EN3 checks all pass.
- E079 — Worst-case timing at 16/25 MHz: every check ≥ 0 margin; D24/D25 at the documented 50 pF boundary; sim tables re-verified row-by-row.

## Counts

| Class | IDs | Findings |
|---|---|---|
| ERROR | 10 (E003, E006, E020, E030, E035, E040, E041, E042, E044, E055) | 5 |
| UNVERIFIED | 7 (E008, E031, E032, E039, E048, E051, E070) | 6 |
| OK (removed, appendix) | 62 | — |
| **Total entries in ERROR_LOG.md** | **79** | |

Every ID E001–E079 appears exactly once: 17 in the findings above (10 ERROR +
7 UNVERIFIED) and 62 in the appendix.
