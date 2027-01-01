# JLCPCB order worksheet

**Revision E · HOLD · Do not upload, order or reuse an earlier order.**
The files represent a five-board estimate. The onboard power qualification, supplier
approvals and [release checklist](../../docs/fabrication.md#release-checklist-in-dependency-order)
remain open. Only the [final release review](../../docs/fabrication.md#6--issue-a-new-reviewed-package)
can freeze these files.

## Upload fields after approval

| Field | Candidate file | Check before use |
| --- | --- | --- |
| PCB Gerber | `HOLD/HOLD-Gerbers.zip` | 11 X2 layers and two separate metric drill files at ZIP root. Inspect CAM and confirm production files before processing. |
| Assembly BOM | `HOLD/HOLD-BOM.csv` | Quantity per board. Select the exact MPN and code. Stop on any blank, mismatch, substitute or unapproved lot. |
| Pick and place | `HOLD/HOLD-CPL.csv` | One file for both faces, matching all 475 factory references, including the socket at U3. |
| **Never upload** | `design-bom.csv` | Full KiCad/Pages BOM, 577 schematic references including 98 test pads. Also keep quotes, drawings, settings and checksums outside the Gerber ZIP. |

The [assembly drawing](../leo68k-assembly.pdf), [copper](../leo68k-board.pdf),
[mounting pattern](../mounting.svg) and local `HOLD/U1-spacer.svg` are
review aids. The spacer, [J10 fixture](../../docs/sourcing.md#j10-fixture-and-acceptance)
and [other local hardware](../build-list.csv) are separate operations.
Use `HOLD/settings.json` for the design commit, tool version, input hashes,
settings and placement totals. From this directory run
`sha256sum -c SHA256SUMS`. From the repository root run
`python3 -m scripts.order verify` to check the sources as well.
A checksum match establishes file identity only.

## Fabrication

Reviewed the [ordering instructions](https://jlcpcb.com/help/article/instructions-for-ordering),
[KiCad 9 guide](https://jlcpcb.com/help/article/how-to-generate-gerber-and-drill-files-in-kicad-9)
and [PCB capabilities](https://jlcpcb.com/capabilities/pcb-capabilities)
on 2026-12-29 UTC. Numbers refer to the PCB order instructions.

| Item | Selection and review |
| --- | --- |
| 2–3, 5–6, 8, 11, 13, 15 | New KiCad order. One design. No native files or instructions inside ZIP. Accept base material marks. Compare actual production files to the drawings, including mirroring and inner pours. Use remarks below. The web preview alone is insufficient. |
| 7, 12, 14, 16–18 | Single rectangular 204 × 155 mm delivery. One closed GM1 profile, 0.05 mm plotted line on the nominal centreline. Confirm routing on centre instead of the suggested 0.15 mm line. No internal cutouts, edge plating, blind milling or customer panel. Neither the ≤50 × 50 nor >200 × 250 mm size case applies when rotated. |
| 10 | FR-4, 1.6 mm, ENIG. Select **1 oz finished on every layer** including both inner layers (default 0.5 oz). F.Cu, In1 ground, In2 supplies and crossings, B.Cu. Obtain dielectric, foil, impedance and tolerance approval against the [USB model](../../docs/layout.md#usb-pair). No three-layer processing. |
| 4, 7, 20 | Absolute metric decimal Excellon. Check four plated G85 slots per USB-C socket (0.60 × 1.40 or 1.70 mm). NPTH includes four Ø3.4 mounts, three J2 locators and two Ø0.65 locators per USB-C socket. Confirm finished holes and retention for U1, J2 and U3 before ordering. |
| 1, 19 | Green mask both sides, 1:1 openings, request ≥0.10 mm bridges. Inspect both masks, webs and via coverage. White legends clipped to openings. Supply top and bottom paste for SMT. Avoid paste on probes, sockets and hand-solder lands. |
| 9 | **HOLD**. Nominal text strokes ≥0.15 mm. 891 visible text entries in `HOLD/silk-review.csv` are 0.80–0.94 mm high against 1 mm guidance. Revise or approve printed samples, letter spacing, logo detail, mask clipping and 98 probe labels on both faces. |
| Capability and cancellation checks | 0.10 mm track/clearance against 0.09 mm multilayer. Select surcharge for 0.15/0.30 mm through vias, tent both sides pending CAM. **HOLD** for 0.22 mm QFN lands against 0.25 mm published minimum and 823 via [registration risks](../../docs/fabrication.md#via-edges-and-paste). Require CAM approval or redesign. Verify actual drill, annulus, stencil, mask and via fill/cap choices before acceptance. |

**Proposed remarks after resolution**

> Require solder mask bridges and the eight plated J4/J9 slots in PTH. Keep eleven
> NPTH holes unplated. Confirm four 35 µm copper layers, via treatment,
> QFN lands and finished holes against the approved drawings. Stop for
> deviations. Return panel, drill, stencil and production plots for approval.

## Assembly and inspection

Reviewed the [assembly guide](https://jlcpcb.com/blog/printed-circuit-board-assembly),
[Standard PCBA capabilities](https://jlcpcb.com/capabilities/pcb-assembly-capabilities),
[BOM](https://jlcpcb.com/help/article/bill-of-materials-for-pcb-assembly),
[CPL](https://jlcpcb.com/help/article/pick-place-file-for-pcb-assembly)
and [file preparation](https://jlcpcb.com/help/article/advice-for-bom-and-cpl-files-preparation)
on 2026-12-29 UTC. Use CSV as allowed by the file specifications.

1. Select **Standard PCBA, both sides**, five boards. Single size range
   70 × 70 to 460 × 500 mm, volume 2–80,000. Require supplier rails
   and fiducials on both faces. Approve the supplier panel drawing, tooling,
   datum transfer and depanelisation. Keep panel within 250 × 250 mm.
   Confirm 0201 handling and stencil registration for R70–85.
   Check the 0.4 mm QFN pitch against 0.35 mm Standard minimum.
2. Check the kit against `HOLD/purchasing.csv`, the [sockets](../sockets.csv)
   and [sourcing review](../../docs/sourcing.md). Resolve
   every line of `HOLD/HOLD-quote.csv` before allocation. No alternative
   parts. Confirm actual stock, traceability, consignment approval, losses,
   carrier orientation and quantities. Keep `HOLD/manual.csv` local.
3. Review both paste artworks and approve stencil thickness, apertures,
   QFN windows, panel orientation and fiducials. No standalone stencil
   order, custom frame, mixed designs or combined top/bottom stencil.
   Require solder paste inspection and approve first board before the lot.
4. Verify factory preview against `HOLD/pickups.csv`, `HOLD/origin-review.csv`
   and pin 1 on the assembly drawing. Check all 90 SMT bounding-box offsets.
   Use absolute mm, Y up, degrees CCW, no mirroring or vendor rotation
   corrections. Top 289, bottom 186. Same-face centre separation ≥0.76 mm.
   **HOLD** for the 0.2 mm guidance across faces. U165/U148, U192/U191 and
   U200/U190 coincide in XY on opposite sides. Obtain acceptance for the
   combined CPL. Never move a coordinate to defeat a parser check.
5. Confirm lead-free 240 ±5 °C Standard profile, moisture handling and
   second-pass retention with actual lots. SMT first, then 27 agreed
   through-hole placements including U3 socket. Review selective solder
   access and compatible cleaning. Request SPI, AOI, magnified inspection
   and X-ray of hidden joints including U4. No BGA. Record rework.
6. Agree bare-board electrical test and assembled continuity, shorts,
   polarity and solder criteria. Package ESD-safe, protect headers and
   return surplus parts. Complete local fitting and inspection before
   [staged first power](../../docs/fabrication.md). Specify fixture,
   functional test and any burn-in separately. No supplier tests or
   bench measurements have been performed. Start at 16 MHz, JP2 only.
