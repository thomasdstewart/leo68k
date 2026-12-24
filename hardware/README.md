# Hardware workflow

The project contains five empty child sheets and a provisional four-layer
160 × 100 mm outline. The board thickness and design rules are KiCad defaults.
Select a fabricator and confirm the stackup and clearances before routing.

| Sheet | Intended scope |
| --- | --- |
| Power | Rails, decoupling, power-on reset |
| CPU | MC68030, clock and processor bus |
| DRAM | SIMM, address multiplexing and byte lanes |
| Control | 74-series sequencing, refresh, overlay, flash, timeout and LED |
| IO | Level translation, RP2354B and peripherals |

Keep the core boot path independent of IO. Review the reset and refresh
paths with the RP2354B held in reset. Record data sheet pages and assumptions
in the [design record](../docs/README.md).

## Local checks

On Debian 13 install the same packages as CI with administrator privileges.

```sh
apt-get update
apt-get install --no-install-recommends make python3 kicad kicad-symbols kicad-footprints
```

From the repository root run `make -k check` to collect all available
diagnostics even if one check fails. The command fails on any failed target.
The Makefile uses Debian's system Python for the KiCad 9 pcbnew bindings
and keeps CLI preferences under build/home.

| Target | Output in build/review |
| --- | --- |
| make erc | Electrical rule report |
| make drc | Board rules, unconnected pads and schematic parity report |
| make review | Schematic and copper/outline PDFs, XML netlist and CSV BOM |
| make test | Regenerates review files and tests project metadata, sheet hierarchy, layer count and board envelope |

Update the tests alongside intentional changes to the proposed envelope or
sheet names. Keep custom libraries in the project using `${KIPRJMOD}` paths.
Commit project settings and library tables. Keep generated files under build/.

## GitHub Actions

Pushes, pull requests and manual runs execute the same checks in Debian 13.
Download the commit-specific review artifact from the Hardware run within
30 days. Failed runs may contain partial results. Inspect the reports before
using the exports. Document any rule exclusion with a reason and evidence.

A passing empty project verifies tooling only. The BOM initially contains
only column headings. Fabrication and release uploads are intentionally
absent. At layout review add Gerbers, drills, placement files and assembly
drawings after checking the manufacturer's requirements and inspecting
the plotted layers. Track bench results separately.
