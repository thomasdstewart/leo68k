---
title: Design and build files
description: Review the leo68k Rev E schematic, PCB, assembly drawings, JLCPCB order files and prototype costs.
---

# Design and build files

**Rev E** · 204 × 155 mm · Four layers · 1.6 mm FR-4 · 1 oz copper on all layers · ENIG

> **Fabrication on hold.** Use these files for review only. Do not upload
> them to a manufacturer or place an order until the
> [release checklist](fabrication.md#release-checklist-in-dependency-order) is complete.

## Drawings and downloads

| File | What it shows |
| --- | --- |
| [Schematic (PDF)](../hardware/leo68k.pdf) | Circuit diagrams and component references |
| [Copper layers (PDF)](../hardware/leo68k-board.pdf) | Routing and planes on all four layers |
| [Assembly (PDF)](../hardware/leo68k-assembly.pdf) | Component positions and markings on both faces |
| 3D views · [Front (PNG)](../hardware/leo68k-3d-front.png) · [Back (PNG)](../hardware/leo68k-3d-back.png) | Board appearance with approximate component models |
| [Mounting drawing (SVG)](../hardware/mounting.svg) | Board outline and standoff positions |
| [Netlist (XML)](https://thomasdstewart.github.io/leo68k/hardware/netlist.xml) | Electrical connections by pin and net |
| [Design BOM (CSV)](../hardware/jlcpcb/design-bom.csv) | Full schematic parts list, including test pads |
| [Test points (CSV)](https://thomasdstewart.github.io/leo68k/hardware/test-points.csv) | Probe references, nets and locations |

To edit the design, open `hardware/leo68k.kicad_pro` in KiCad 9 from a
[checkout of the project](https://github.com/thomasdstewart/leo68k).
The [hardware guide](../hardware/README.md) explains how to regenerate the exports.

## PCB fabrication and assembly

The [JLCPCB order worksheet](../hardware/jlcpcb/README.md) records the board
settings and outstanding checks. Review the **HOLD files** together
in the [GitHub order folder](https://github.com/thomasdstewart/leo68k/tree/main/hardware/jlcpcb/HOLD).

| Order field | Review file | Contents |
| --- | --- | --- |
| PCB | [Gerbers and drills (ZIP)](https://github.com/thomasdstewart/leo68k/blob/main/hardware/jlcpcb/HOLD/HOLD-Gerbers.zip) | Fabrication layers and hole data |
| BOM | [Assembly BOM (CSV)](https://github.com/thomasdstewart/leo68k/blob/main/hardware/jlcpcb/HOLD/HOLD-BOM.csv) | Parts for factory fitting only |
| CPL | [Pick and place (CSV)](https://github.com/thomasdstewart/leo68k/blob/main/hardware/jlcpcb/HOLD/HOLD-CPL.csv) | Coordinates, rotation and side for all 475 placements |

Keep the full design BOM out of the assembly order. Check the
[part numbers and JLCPCB codes](../hardware/jlcpcb.csv),
[sockets](../hardware/sockets.csv) and [local build list](../hardware/build-list.csv)
against the [sourcing notes](sourcing.md).

## Prototype budget

Allow **about $1,035–1,530 USD** to finish one prototype. That buys five
PCBs, factory assembly of two and the parts to finish one locally. It leaves
one factory-assembled spare and three bare boards.

| Five-board order | Estimated batch cost (USD) |
| --- | ---: |
| Bare boards only | $100–250 |
| Two assembled, three bare | $885–1,180 |
| All five assembled | $1,304–1,664 |

The estimate for two assembled boards includes $270–350 in [assembly fees](https://jlcpcb.com/help/article/pcb-assembly-price)
and $515–580 in parts. Of the 475 placements per board, 451 had catalogue
prices. Spare parts and purchase minimums add about $205 per batch.
The remaining 24 placements have a provisional allowance.

[JLCPCB lists a two-board minimum](https://jlcpcb.com/capabilities/pcb-assembly-capabilities)
for double-sided Standard assembly. Confirm the split quantity with JLCPCB.
Finishing one board adds $150–350 for the 68030, socket contacts, spacer,
SIMM and socket, flash ROM and small hardware.

These Rev E estimates exclude shipping, taxes, tools and local labour.
Obtain a fresh quote once the fabrication and sourcing checks are complete.
