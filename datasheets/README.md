# Datasheets

Use the printed page numbers in the [design record](../docs/design-record.md).
The Motorola files are individual manual sections. The 32 MiB SIMM
uses a separate HTML sheet. Third-party documents retain their original
notices and licences. [SHA-256 checksums](SHA256SUMS) cover the archived PDFs,
the SIMM sheet and its 19 figures.

## Processor

Motorola [MC68030 technical summary](mc68030-1991.pdf)
([scan](https://github.com/jeffsponaugle/roscoe/blob/1dead2d2367684a1cf149bd26867151e26fbdab7/V2/datasheets/MC68030_Data_Sheet_1991.pdf)).
The electrical specifications and manual sections below come from the
[section archive](https://github.com/MelkhiorVintageComputing/MC68030_Doc_More_Readable/tree/21a185570d8b4e251a2aafbfd1c3cf4419bd0701).

| Electrical specifications (MC68030EC/D) | User’s manual (MC68030UM) |
| --- | --- |
| [Front matter](mc68030ec-00-front-matter.pdf) | [§4 Processing states](mc68030um-06-section-04-processing-states.pdf) |
| [Ratings and thermal characteristics](mc68030ec-01-maximum-ratings-thermal-characteristics.pdf) | [§5 Signals](mc68030um-07-section-05-signal-description.pdf) |
| [Power](mc68030ec-02-power-considerations.pdf) | [§6 Caches](mc68030um-08-section-06-on-chip-cache-memories.pdf) |
| [AC definitions](mc68030ec-03-ac-electrical-specifications-definitions.pdf) | [§7 Bus operation](mc68030um-09-section-07-bus-operation.pdf) |
| [DC and clock](mc68030ec-04-dc-electrical-specifications-clock-input.pdf) | [§8 Exceptions](mc68030um-10-section-08-exception-processing.pdf) |
| [Reads and writes](mc68030ec-05-ac-electrical-specifications-read-write.pdf) | [§13 Electrical characteristics](mc68030um-15-section-13-electrical-characteristics.pdf) |
| [Timing diagrams](mc68030ec-06-timing-diagrams.pdf) | [§14 Ordering, pinout and dimensions](mc68030um-16-section-14-ordering-info-and-mechanical-data.pdf) |

See also [§9 Memory management unit](mc68030um-11-section-09-memory-management-unit.pdf).

## Memory and I/O

- **J2** — [Micron MT8D432(X) and MT16D832(X)](simm/mt16d832.htm).
  Use the **32 MB, FPM, −6** entries. The [PJRC archive](https://www.pjrc.com/mp3/simm/datasheet.html)
  is unpaginated. The local copy includes the tables and diagrams with
  site navigation removed and the character encoding converted to UTF-8.
- **U3** — [Microchip SST39SF040, DS20005022C](sst39sf040-ds20005022c.pdf)
  ([source](https://github.com/Bobrowicz/Sega-Genesis-Flash-Cart/blob/3598f372e31f9b72d80b61538f7c51d9f6e89b2b/Docs/Flash%20Memory%20SST39SF040.pdf)).
- **U4** — [Raspberry Pi RP2350, Release 9](rp2350-release-9.pdf)
  covers RP2354B. Use this edition for all firmware citations.
  [Publisher](https://datasheets.raspberrypi.com/rp2350/rp2350-datasheet.pdf)
  · [Earlier July 2025 edition](rp2350-2025-07-29.pdf).
  Both PDFs are unmodified, © Raspberry Pi Ltd,
  [CC BY-ND 4.0](https://creativecommons.org/licenses/by-nd/4.0/).
- **J7** — [Maxim DS3231, 19-5170 Rev 10](ds3231.pdf)
  ([scan](https://github.com/martin-eden/doc.ds3231/blob/195280afd0949fb2ccc5a436c08513acd182d425/DS3231.pdf),
  [publisher](https://www.analog.com/media/en/technical-documentation/data-sheets/DS3231.pdf)).
  See pp. 11–12, 14 and 16–17 for the clock and bus protocol.

## Texas Instruments

TI restricts reproduction and display. Follow the original TI links in
the [DRAM](../docs/dram.md#ti-pin-and-timing-references),
[refresh](../docs/refresh.md), [local bus](../docs/local.md),
[timing](../docs/timing.md), [I/O](../docs/southbridge.md#sources),
[schematic](../docs/schematic.md), [clock spine](../docs/clock-mesh.md),
[USB-C supply](../docs/usb-power.md), [USB data protection](../docs/power.md#usb-hot-plug) and [remote reset](../docs/management.md#remote-reset) notes. For local development, the
[TI list](ti.sha256) pins one download for each of 95 parts researched,
including alternatives. Use the order codes in the design for part selection.

From the repository root, run the commands below to check the archive
and retrieve the TI sheets into the ignored `build/datasheets/` folder.

```sh
(cd datasheets && sha256sum -c SHA256SUMS)
python3 scripts/fetch_ti.py
```

The downloader checks each file against the recorded digest. If TI
revises a file, compare the new revision and cited pages before
updating the digest. Move an older verified copy aside before refreshing. Normal builds require no downloads from TI.

## Comparison parts

The [Micron DM53](micron-dm53.pdf) and [MT8D132 scan](micron-mt8d132.pdf)
cover smaller modules. The [Hitachi HB56A1636B](hitachi-hb56a1636b.pdf)
has a different organisation. None qualifies J2. The Nexperia
[74AHC/AHCT138](nexperia-74ahc-ahct138.pdf) and
[74AHC/AHCT157](nexperia-74ahc-ahct157.pdf) were alternatives considered
during logic selection. Use the TI timing tables for the specified parts.
The [Amphenol 10118193 Micro-B socket](amphenol-10118193.pdf)
([C132562](https://datasheet.lcsc.com/datasheet/pdf/e66f53a99cd8329977b73e801769fa25.pdf))
and [XFCN PZ254V-12 header](xfcn-pz254v-12.pdf)
([C492422](https://datasheet.lcsc.com/datasheet/pdf/50ec9710cee52ae98bff43fbb8887c5b.pdf))
are not fitted. J4 is USB-C and J1 is a bare test bank.

## Mechanical drawings

| Reference | Drawing and pages | Source |
| --- | --- | --- |
| U3 socket | [Connfly DS1009 Rev E, sheet 1](connfly-ds1009.pdf) | [C72122](https://datasheet.lcsc.com/datasheet/pdf/cb94649168049d5a90f7149b00f487b4.pdf) |
| L1 | [Abracon Rev A, pp. 1, 4](abracon-aota-b201610s3r3.pdf) | [C42411119](https://datasheet.lcsc.com/datasheet/pdf/0ca6a1bbc70fd13a89f7695ff7dd8558.pdf) |
| J5 | [Hirose DM3AT, pp. 2–4](hirose-dm3.pdf) | [C114218](https://datasheet.lcsc.com/datasheet/pdf/ed7c38214cbd45158a701879217600e9.pdf) |
| U1 | [Mill-Max 1001-0-15-15-32-14-04-0, pp. 1–5](mill-max-1001.pdf) | [Publisher](https://www.mill-max.com/products/datasheet/1001015153214040?ds=4k3xxAY6r1_MIzO5IOFVThFAllJXwI2I04dysFGjlrs) |
| U1 comparison | [Mill-Max 510-93-128-13-041001, pp. 2–4](mill-max-510-128.pdf) | [Publisher](https://www.mill-max.com/products/datasheet/5109312813041001?ds=w1iVhIPMf_oydvZlnRp9NPFBBgtt9mEdVimD0BRmWW8) |
| J2 | [TE 5822021 Rev B1, sheet 1](te-5822021.pdf) | [Publisher](https://www.te.com/commerce/DocumentDelivery/DDEController?Action=srchrtrv&DocNm=5822021&DocType=Customer%20Drawing&DocLang=English&DocFormat=pdf&PartCntxt=5822021-4) |
| J2 family | [AMP 114-1061, pp. 2–5](amp-114-1061.pdf) | [Publisher](https://www.te.com/commerce/DocumentDelivery/DDEController?Action=srchrtrv&DocNm=114-1061&DocType=Specification%20Or%20Standard&DocLang=English&DocFormat=pdf&PartCntxt=822021-4) |
| J2 family | [AMP 408-9413, pp. 1–3](amp-408-9413.pdf) | [Publisher](https://www.te.com/commerce/DocumentDelivery/DDEController?Action=srchrtrv&DocNm=408-9413&DocType=Specification%20Or%20Standard&DocLang=English&DocFormat=pdf&PartCntxt=822113-3) |
| J3, J6–8, JP1–4 | [XFCN PZ254V-11, sheet 1](xfcn-pz254v-11.pdf) | [C492401](https://datasheet.lcsc.com/datasheet/pdf/3b85a1cdf6ed945f2e278f00c1e42442.pdf) |
| RN17–18 | [Fenghua thick film networks, pp. 1–2](fh-network.pdf) | [C8692](https://datasheet.lcsc.com/datasheet/pdf/c4ad87eee28cc2de8fee1fd4a2bd5111.pdf) |
| RN1–16 | [Fenghua A series, pp. 63–64](fh-a09.pdf) | [C61263](https://datasheet.lcsc.com/datasheet/pdf/a7858e86ac4546671e8d35c7118d7354.pdf) |
| X1 | [Abracon ASEDV, p. 5](abracon-asedv.pdf) | [C1857764](https://datasheet.lcsc.com/datasheet/pdf/747b1bf6458d45a6575784ede5329957.pdf) |
| Y1 | [Abracon 456603, p. 2](abracon-abm8-272.pdf) | [C20625731](https://datasheet.lcsc.com/datasheet/pdf/d5520a242c89eeaef42f6496027f72da.pdf) |
| SW1–2 | [C&K PTS810, p. B–32](ck-pts810.pdf) | [C221895](https://datasheet.lcsc.com/datasheet/pdf/9ac992ed606e32e1a05ee92be38006dd.pdf) |
| Q1 | [JSCJ 2N7002, pp. 1–3](jscj-2n7002.pdf) | [C8545](https://datasheet.lcsc.com/datasheet/pdf/a141b8bd86b14475955ac8c4d3eea0a8.pdf) |
| LED1–4 | [Kento 0603 red, PDF p. 2](kento-0603r.pdf) | [C2286](https://datasheet.lcsc.com/datasheet/pdf/011ec3e8cb1e825f6961d29bc4db4c7a.pdf) |
| C1 | [TDK C series, PDF pp. 3, 46](tdk-c-series.pdf) | [C76692](https://datasheet.lcsc.com/datasheet/pdf/38af89a3abb50324a7de8b759d1fdf7e.pdf) |
| C2 | [Murata GRM32ER61C476KE15, p. 1](murata-grm32er61c476.pdf) | [C77101](https://datasheet.lcsc.com/datasheet/pdf/d16239f2cae693194fc433424e400214.pdf) |
| C3, C20, C24, C49–50 | [Samsung CL series, PDF pp. 4–5, 28](samsung-cl.pdf) | [C14860](https://datasheet.lcsc.com/datasheet/pdf/02336ea48ea44ca18c72517dd3cb7b47.pdf) |
| C26–28, C41 | [Yageo MLCC, PDF pp. 3, 6](yageo-mlcc.pdf) | [C354262](https://datasheet.lcsc.com/datasheet/pdf/23ccee80ee542e7cf156a772bb589942.pdf) |
| R33–34 and R51–55 | [Uniroyal thick film chip resistors, pp. 2–4](uniroyal-chip.pdf) | [C21190 and C23162](https://datasheet.lcsc.com/datasheet/pdf/0a975aaa49b7c97f38a963127be4a823.pdf) |

The [mechanical review](../docs/mechanical.md) records revisions, differences
and fit limits. The older AMP instructions describe family practice.
Use the specific TE drawing for the 72-contact pattern and plating.
