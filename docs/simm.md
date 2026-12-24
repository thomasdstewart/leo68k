# SIMM address and byte mapping

**Step 3 · Proposed wiring.** Use the [MT16D832G-6](parts.md#simm) as a
32-bit port with two 16 MiB banks. Keep the CPU clock, DRAM selection,
refresh and response logic local to the 74-series northbridge. The
RP2354B can remain in reset throughout these transfers.

## Address wiring and capacity

Apply the [Step 2 decode](bus.md) first on every cycle. Only a selected
DRAM cycle uses the following mapping. In particular, the first 512 KiB
cannot select this SIMM while the flash overlay is active.

| CPU address | Function | Connection |
| --- | --- | --- |
| A31–A25 | DRAM window | All zero, subject to function code and overlay |
| A24 | Bank | 0 selects U1–U8, 1 selects U9–U16 |
| A23–A13 | Row | SIMM A10–A0 at falling RAS# |
| A12–A2 | Column | SIMM A10–A0 at falling CAS# |
| A1–A0 | Starting byte | Combine with SIZ1–SIZ0 below |

For each SIMM address input numbered i = 0…10, connect CPU A(13+i)
to the row input and A(2+i) to the column input of a 74AHCT157 channel.
Use three quad muxes, with defined levels on unused inputs. Drive the
eleven address nets through the proposed 74AHCT244 buffers. SIMM A0–A10
are contacts 12–18, 28, 31, 32 and 19 in that order. Pin 29 is NC.

| Inclusive range after overlay removal | Normal RAS# pair | Contacts | RAS3#…RAS0# levels |
| --- | --- | --- | --- |
| 00000000–00FFFFFF | RAS0#, RAS2# | 44, 34 | 1010 |
| 01000000–01FFFFFF | RAS1#, RAS3# | 45, 33 | 0101 |

Pulse both halves of the selected bank even for a byte transfer. CAS#
chooses the active bytes. Keep the other bank inactive. These levels
apply during normal row access only. Idle is 1111. Refresh sequencing
belongs to Step 5.

**Calculation.** Each row holds 2¹¹ columns × 4 bytes = 8192 bytes.
Each bank holds 2048 rows × 8192 bytes = 16 MiB. The two banks cover
exactly 32 MiB. The inverse mapping for a physical byte address is
`(bank << 24) | (row << 13) | (column << 2) | byte_offset`.
Consecutive aligned longwords increment the column within a row.

## Big-endian data wiring

Connect CPU Dn to Micron DQ(n+1), preserving bit order across any
buffers. At offset zero the processor's most significant byte uses
CAS3#. Module contacts below run from the high bit to the low bit
of each byte. Each CAS# applies to the same lane in either bank.

| Offset | CPU | Micron | DQ contacts, high to low | CAS# | Contact |
| ---: | --- | --- | --- | --- | ---: |
| 0 | D31–D24 | DQ32–DQ25 | 64 62 60 58 56 54 52 50 | CAS3# | 42 |
| 1 | D23–D16 | DQ24–DQ17 | 27 25 23 21 9 7 5 3 | CAS2# | 41 |
| 2 | D15–D8 | DQ16–DQ9 | 65 63 61 57 55 53 51 49 | CAS1# | 43 |
| 3 | D7–D0 | DQ8–DQ1 | 26 24 22 20 8 6 4 2 | CAS0# | 40 |

The bank select and CPU bit assignments are board choices. The chip
groups, module contacts and CAS associations follow Micron's [1998 sheet][pjrc],
Pin Assignment (Front View), General Description and the [32 MB block
diagram][block]. The archived sheet has no page numbers.

## Deriving the enables

The [MC68030 manual][bus], pp. 7-9–7-11, Tables 7-2 through 7-5,
defines the size, byte position and data routing. The CPU can drive
duplicate data on unused lanes. Only the lanes marked **L** in Table 7-7
(pp. 7-22–7-23) may write a 32-bit port.

Let **a** be A1:A0 as an integer, and **n** be the bytes remaining
(SIZ 00 means four). One cycle consumes `min(n, 4 - a)` bytes. For
each byte position j from 0 to 3, enable bit 3−j exactly when
`a <= j < a + n`. No byte wraps within a longword.

| SIZ1:0 | Bytes remaining | A1:0 = 00 | 01 | 10 | 11 |
| --- | ---: | --- | --- | --- | --- |
| 01 | 1 | 1000 | 0100 | 0010 | 0001 |
| 10 | 2 | 1100 | 0110 | 0011 | 0001 |
| 11 | 3 | 1110 | 0111 | 0011 | 0001 |
| 00 | 4 | 1111 | 0111 | 0011 | 0001 |

Each cell is **active-high E3…E0**, from D31–D24 to D7–D0. To implement
the interval with gates, decode the three length thresholds below.
S1 and S0 mean SIZ1 and SIZ0. The operators !, &, | and == mean NOT,
AND, OR and equality (XNOR).

```text
T2 = S1 | !S0
T3 = (S1 == S0)
T4 = !S1 & !S0

E3 = !A1 & !A0
E2 = !A1 & (A0 | T2)
E1 = (A1 & !A0) | (!A1 & (T3 | (A0 & T2)))
E0 = (A1 & A0) | (A1 & T2) | (A0 & T3) | T4
```

These terms can use standard AHCT inverters, AND, OR and XOR gates
with inversion for equality. Qualify the settled terms with the
controller's column strobe. The equations specify selection only.
Step 4 must check the gate count, delays, glitches and pin assignments.

- **Writes and inhibited reads** use `CASi# = !(column_strobe & Ei)`.
  Assert WE# before CAS# for early writes. Leave WE# high for reads.
- **Potentially cacheable reads** assert all four CAS# lines during
  the strobe, including byte reads. Return the entire aligned longword.
  Only E3…E0 count toward the operand. The mask still determines whether
  another cycle is needed. Use the narrow read mask only when cache
  inhibition is explicit, for example when CIOUT# is low. Disabling
  software caches alone need not change the pins.
- **Outside the normal column strobe** all four normal-access CAS#
  outputs are high. Never use the full-read override on a write.

See UM pp. 7-24–7-26 for cache filling and [the bus policy](bus.md#cache-policy)
for CIIN#. An extra read lane must never be treated as an extra write.

## Split cycles

The CPU supplies the next address and remaining size. Decode them again,
including chip select and overlay. Do not increment a SIMM-only counter.
For a longword write of `12 34 56 78` starting at `00FFFFFF`, the CPU uses two cycles.

| Address | Bank | Row | Column | SIZ | E3…E0 | CAS3#…CAS0# | Bytes written |
| --- | ---: | ---: | ---: | --- | --- | --- | --- |
| 00FFFFFF | 0 | 2047 | 2047 | 00 | 0001 | 1110 | 12 |
| 01000000 | 1 | 0 | 0 | 11 | 1110 | 0001 | 34 56 78 |

The same read with caching permitted drives CAS# levels 0000 twice.
A word at offset 1 uses the two middle lanes in one cycle. A word at
offset 3 splits into two single-byte contributions. At `01FFFFFF` the
first byte can complete, then `02000000` selects reserved space and
raises BERR#. There is no rollback or wrap. See UM p. 7-19 Table 7-6
and pp. 7-20–7-22 Figs. 7-15–7-17.

## Functional model and tests

Run `python3 -m unittest discover -s tests -p test_simm.py -v`.
The normal `make check` also runs these tests. In `scripts/simm.py`,
`byte_enables` takes the raw two-bit fields. `transfer` takes a Step 2
Bus, byte address and remaining byte count, then yields one result
per successful DRAM beat. Three bytes can occur as the remainder of
a longword. Non-DRAM selections stop the iterator with an error.
The model assumes completed, sequential accesses with a stable cache
policy. The tests use independent Motorola table entries, exercise both
banks, and compare writes and reads against a byte array with guard bytes.

No gate timing or signal integrity simulation has been run. In particular,
the [zero guaranteed write-high margin](parts.md#key-findings), address
loading, data buffer direction and precharge between beats remain open.

## Bench checks — open

Use a logic analyzer at the CPU and SIMM contacts above and a scope at
the receiving pins. Hold the RP2354B in reset. Start at 16 MHz after
RAM initialization and overlay removal. Repeat at the upper target
only after timing review. Record the board, module and clock with each
capture. Keep the test image, stack and exception vectors outside the
scratch locations.

| Procedure and probe points | Pass limits |
| --- | --- |
| With power off, trace each data bit through the buffer pads and compare CAS#, RAS# and mux input nets to the tables. | All 32 data paths, 22 mux inputs and eight strobes match. No shorts between lanes. |
| Write distinct patterns to scratch addresses differing by one address bit. Probe CPU A24–A0, module A10–A0 and RAS#/CAS# at the active edges. Include a row and bank transition. | Every readback matches. No aliasing. Row, column and bank agree with the address table. No simultaneous normal bank selection. |
| Capture AS#, DS#, SIZ, R/W, WE#, CIOUT#, CAS#, D31–D0 and DSACK during byte, word and longword accesses at all four offsets. Include a longword at offset 3 to generate a three-byte remainder. | Requested lanes match the enable table. Potentially cacheable reads supply four lanes per beat. Writes change only requested bytes. DSACK1:0 = 00 for completed DRAM beats. |
| Capture the bank-crossing example and, with a working bus error handler, a word at the final byte. Probe RAS#, CAS#, DSACK and BERR#. | Two beats for the bank crossing with the values above. At the RAM limit the second beat asserts BERR# without DRAM select or DSACK. Address zero is unchanged. |

Some SIZ=11 and nonzero offset combinations may require a bus fixture.
Leave those physical cases open unless a capture exists. The functional
tests cover all 16 pin combinations.

[bus]: https://github.com/MelkhiorVintageComputing/MC68030_Doc_More_Readable/blob/21a185570d8b4e251a2aafbfd1c3cf4419bd0701/MC68030UM_split/09-section-07-bus-operation.pdf
[pjrc]: https://www.pjrc.com/mp3/simm/datasheet.html
[block]: https://www.pjrc.com/mp3/simm/blk_diag_32.gif
