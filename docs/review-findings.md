# Revision C error log review

**Step 14I · Offline review complete. Fabrication remains on hold.**
The [original log][original] and [cleaned log][log] are archived at the
review baseline `da4dd04`. The cleaned log groups 17 IDs into the 11
findings below. The other 62 IDs were already classified OK. The checks
apply to this revision only.

## Key findings

| IDs | Disposition and evidence | Remaining release action |
| --- | --- | --- |
| E003, E030, E040 | Corrected the [STATUS description](board-review.md#four-indicators). D25 enters U180.4, Q at .5 drives U170.5, .6 drives U145.3 and .4 sinks LED1. U1.J12 is intentionally open. The claimed broken diagnostic does not follow. | No circuit change. Retain the independent LED test. |
| E006, E020, E041 | The long distances are footprint origins. [Pad extraction](layout.md) below disproves those distances for the actual supplies. Added the missing U3 pair and updated the maximum for U101–208. | High-frequency impedance and return paths still require 14G qualification. |
| E035, E042 | Compared four revised TI downloads with the previous pinned copies and updated the local download manifest. See the page audit below. | Recheck all parts against actual order suffixes in 14N. |
| E044 | Corrected the generator, Power sheet, schematic PDF and [description](schematic.md). C101–208 are 108 matching 100 nF rail-to-ground capacitors including the supervisor. | No missing component. |
| E055 | Confirmed an A2 incompatibility. RN15 pulls REPLY down and RN16 pulls WD down. Added a mandatory stepping exception to the U4 quote and withheld automatic BOM allocation. | **Block** until the assembler establishes A3+ lot traceability. Reject A2. |
| E008, E039 | Disproved missing flash. U4 is RP2354B with 2 MB in-package QSPI flash. Pins 70–74 are unused externally. U3 is the separate CPU flash. | Require the exact U4 variant. Check an actual programmed device at bring-up. |
| E031 | Reproduced the dependency by tracing test inputs to Make targets. Raw unittest discovery on a fresh checkout lacks generated files. Use `make check` at the repository root. It exports netlist, BOM, placements and test images before discovery. | No board fault. Keep project checks mandatory in CI. |
| E032 | Qualified both banks as SIMM U1–U8 and SIMM U9–U16 in the [part](parts.md#simm) and [mapping](simm.md) notes. These references belong to the Micron drawing. | No board reference changes. |
| E048 | Verified L1 through the BOM value and footprint join. The exported row is Abracon AOTA-B201610S3R3-101-T, C42411119. Pad 1 is LX, dot at pad 2 is 1V1. | **Block** on guaranteed hot saturation current. See [Abracon pp. 1, 4](../datasheets/abracon-aota-b201610s3r3.pdf) and [lot limits](qualification.md). |
| E051 | The default pull-up on U4.75 biases QSPI_SS. SW2 grounds it through R38 (1 kΩ) at RUN release to select BOOTSEL. With default boot policy and a valid image, leave SW2 open for normal flash boot. | Confirm boot policy, internal bias and switch action on the sample. |
| E070 | Confirmed [5V indicator](board-review.md#four-indicators). R51.1 is VCC, R51.2 feeds LED2.2, LED2.1 returns to GND. No 3V3 connection. | Check cathode mark in placement preview and illumination on the sample. |

## Calculations and source checks

- `make layout` writes 119 pairs in `build/review/layout/bypass.csv`.
  U3.32 (87.240, 98.000) and C25.1 (89.725, 98.000) give 2.485 mm.
  U151, U152 and U155 each give 2.150 mm. U1 peaks at 4.409 mm
  and U206 at 3.212 mm. The separate 5.347 mm figure in
  `build/jlcpcb/transitions.csv` measures CLK.0 via to farther C13 pad.
  These planar distances exclude loop impedance.
- [RP2350 release 9](../datasheets/rp2350-release-9.pdf), pp. 338,
  340, 1328 and 1334 describe the boot path, shared flash pins and
  chip select pull-up. Pages 1359–1360 give 8.2 kΩ maximum for the
  A2 workaround. Even 47 kΩ minus 5% is 44.65 kΩ. Keep the existing
  networks only with qualified silicon. Pages 413–415 specify shielded
  3.3 µH ±20%, DCR ≤250 mΩ and ≥1.5 A saturation for L1.
- Compared `pdftotext -layout` output for the old and new PDFs from
  TI's data sheet links. The first changed pages below are in the
  package appendices. The preceding text and the document revision
  identifiers match. SN74LVC244APWR remains active on p. 20.

| Part | TI document | First changed PDF page |
| --- | --- | ---: |
| SN74HC14 | SCLS085L | 19 |
| SN74HC161 | SCLS297D | 14 |
| SN74LVC1G08 | SCES217AA | 27 |
| SN74LVC244A | SCAS414AG | 22 |

If a verified old copy remains in `build/datasheets/`, move it aside
before refreshing. Keep the downloader's rejection of unknown files.
`python3 scripts/fetch_ti.py` verified 81 digests and
`python3 -m scripts.qualification` found 38 active TI order codes.

## Regression tests and simulation

Run `make check snapshot jlc-review`. The XML tests cover STATUS, LED2,
BOOTSEL, the networks and all 108 values. Layout checks include U3.
Assembly tests reject a flashless substitution and verify the U4 hold
and L1 order code. Existing independent boot simulations still apply.
No model here simulates A2 leakage, flash silicon or converter stability.

## Bench checks open

No measurements exist. Follow the [lot and regulator checks](qualification.md#bench-checks--open)
and [LED procedure](board-review.md#verification). On an approved fixture
with JP1–4 open, capture TP106, U4.75 and J4 enumeration during two cold
starts using a programmed U4 with default boot policy. Use a low-capacitance
probe. Require CSn high at sampling and both CDC interfaces with SW2 open.
Hold SW2 through RUN release and require CSn low at sampling and the RP
USB boot volume. Release SW2 and reset. Require the original firmware to
return. Check levels against the actual QSPI supply and input limits.
Repeat the independent 32 MiB diagnostic with JP2 fitted and JP1/3/4 open.

[original]: https://github.com/thomasdstewart/leo68k/blob/da4dd047f6babcb5951ed1927fdd57b012c7f85d/ERROR_LOG.md
[log]: https://github.com/thomasdstewart/leo68k/blob/da4dd047f6babcb5951ed1927fdd57b012c7f85d/ERROR_LOG_CLEAN.md
