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
apt-get install --no-install-recommends make gcc-m68k-linux-gnu binutils-m68k-linux-gnu python3 kicad kicad-symbols kicad-footprints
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
| make map | Generates C and GNU assembler constants under build/include/ |
| make test | Regenerates review files and map, then checks the project, board envelope, parts and [bus](../docs/bus.md) |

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

## Project site and commit checks

Install Hugo (tested with Debian 13's 0.131), Node.js 22 with npm, and
pre-commit alongside the KiCad tools. Run these commands from the repo root.

```sh
pre-commit install
make check site
hugo server
```

Open the address printed by Hugo. Run `make site` again after editing
the design to refresh the downloads. Run `pre-commit run --all-files`
to check the whole checkout. The hooks check staged whitespace, run KiCad
checks on hardware changes and rebuild the site on documentation changes.

Edit README.md for the home page, PLAN.md for the build plan and
hardware/README.md for this guide. Add public design notes under docs/.
Hugo mounts those sources directly. Keep private notes elsewhere.
The site uses the Mermaid bundle from the npm lockfile for diagrams.

In GitHub Settings → Pages select **GitHub Actions** as the source.
The Hardware workflow builds the site on pull requests and deploys only
successful main builds. The site publishes the schematic and board PDFs,
XML netlist and CSV BOM from the same run. Keep generated files out of Git.

Dependabot checks GitHub Actions and npm weekly. Review Debian packages
including KiCad, Hugo and pre-commit when updating the CI image.
