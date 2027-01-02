# Hardware

**Revision E · engineering hold.** Run `make jlc-review` for a local engineering package. See the [fabrication checklist](../docs/fabrication.md) before using any plots or parts lists.

## Motherboard

Open `leo68k.kicad_pro`. J9 takes [USB-C power](../docs/usb-power.md).
Leave J1 and J10 unpopulated. [Sourcing and programming](../docs/sourcing.md)
specifies the J10 fixture. `pd-wiring.csv`, `J1-guide.scad` and
`firmware/power/` belong to a retired external supply. Never use them with
this board.

The [schematic](../docs/schematic.md) has six populated child sheets.
The [routed board](../docs/layout.md) uses four layers in a 204 × 155 mm
outline. Edit placement and tracks directly in `hardware/leo68k.kicad_pcb`.
The [mechanical review](../docs/mechanical.md) records socket and process limits.
Work through the [release checklist](../docs/fabrication.md#release-checklist-in-dependency-order)
before fabrication. See also the [four indicators](../docs/board-review.md#four-indicators)
and [board power](../docs/power.md). The 3D views use
generic 0603 LED models. Missing bodies and approximate package models
make them unsuitable for fit checks. Use the drawings and assembly PDFs.

| Sheet | Contents |
| --- | --- |
| Supply | J9 input, PD negotiation, converters and clock protection |
| Power | Rails, decoupling, power-on reset |
| CPU | MC68030, clock and processor bus |
| DRAM | SIMM, address multiplexing and byte lanes |
| Control | 74-series sequencing, refresh, overlay, flash, timeout and LED |
| IO | Level translation, RP2354B and peripherals |

Keep the core boot path independent of IO. Review the reset and refresh
paths with the RP2354B held in reset. Record data sheet pages and assumptions
in the [design record](../docs/design-record.md).

The [leo68k artwork](../docs/leo68k.svg) is embedded in the root schematic
and drawn as a single colour on the front silkscreen. The board title block
and silkscreen carry the design's revision letter and date. Keep these in sync when
issuing a new one. The date identifies the design, independent of the plot
or fabrication date. Both pages of the assembly PDF include the
[corresponding silkscreen](../docs/layout.md#assembly-legends). The back
view is mirrored for reading from the underside. Use the [test point
map](../docs/layout.md#finding-a-test-point) and [header and control guide](../docs/layout.md#external-controls-and-pin-legends) to locate the 98 numbered
probe pads. Keep their reference fields visible on the same side as the pad.

Run `make jlc-review` for the quote subset, component limits and
rail budgets. The separate build list covers equipment, harnesses
and modules. Only the candidate lists and drawings are published on Pages.

## Local checks

On Debian 13 install the same packages as CI with administrator privileges.

```sh
apt-get update
apt-get install --no-install-recommends make gcc libc6-dev gcc-m68k-linux-gnu binutils-m68k-linux-gnu python3 python3-unicorn poppler-utils kicad kicad-symbols kicad-footprints kicad-packages3d
```

From the repository root run `make -k check` to collect all available
diagnostics even if one check fails. The command fails on any failed target.
The Makefile uses Debian's system Python for the KiCad 9 pcbnew bindings
and keeps CLI preferences under build/home.

| Target | Output in build/review |
| --- | --- |
| make erc | Electrical rule report |
| make drc | Board rules, connectivity and mandatory schematic parity in layout/drc.json |
| make parity | Same strict checks as make drc |
| make check-schematic | Verify the committed sheets and symbol library against the source tables |
| make review | Schematic and four-page copper PDFs, XML netlist and CSV BOM |
| make layout | Review exports plus assembly drawings, positions, routed lengths, spans and bypass distances in layout/ |
| make verify-candidate | [Candidate verification](../docs/fabrication.md#reproduce-the-review) including DC meshes, contention and checksummed evidence under `build/verification/`. Requires SciPy and Pillow in the KiCad Python environment, both cross toolchains and the site tools. |
| make order-snapshot | Refresh the drawings and [HOLD files](jlcpcb/README.md) after committing design inputs. Requires full Git history. |
| make order-check | Compare a fresh review against the tracked candidate without updating it. |
| make jlc-review | Local engineering archive under `build/jlcpcb/`, including routed loads and timing, return paths, supply necks, USB and via registration screens. Never submit the HOLD archive. |
| make mechanical | Check the 56 footprint assignments, contact geometry, locator drills, switch and support clearances |
| make indicators | Print routed load and timing estimates and test the fitted indicators and viewing window against the current layout |
| make plots | Strict DRC then local Gerber and drill review files under build/plots/ |
| make render | Ray-trace missing views. Refresh both when the board differs from the hash in `leo68k-3d.sha256`. Needs `kicad-packages3d` |
| make snapshot | Refresh all three PDFs and both 3D renders in `hardware/` |
| make map | Generates C and GNU assembler constants under build/include/ |
| make rom | Cross-build the 512 KiB [test ROM](../docs/rom.md), ELF, map, disassembly and checksum under rom/ |
| make rom-test | Build the ROM and run its image, execution and diagnostic tests |
| make bringup | Run [core bring-up](../docs/bringup.md) and save CPU traces, fault results and timed captures under bringup/ |
| make monitor | Build the [monitor](../docs/monitor.md), test ELF and raw card image under monitor/ |
| make monitor-test | Drive the built ROM over a simulated console and save monitor/console.log |
| make firmware-test | Host C register handlers, simulated devices and handshake tests |
| make pico-sdk firmware | [Pico SDK setup](../docs/firmware.md#build-and-check), Arm ELF, binary, disassembly and instruction counts under firmware/ |
| make test | Regenerates review files, ROM and map, then checks the project, board envelope, parts and [bus](../docs/bus.md) |

Run `python3 -m scripts.gate_review` after `make layout` to compare spare gates with placement.
Update the tests alongside intentional changes to the board envelope or
sheet names. Keep custom libraries in the project using `${KIPRJMOD}` paths.
Commit project settings and library tables. Keep intermediate exports under build/.

## Editing the schematic

The [footprint assignments](../hardware/footprints.csv) provide 59
part-specific choices to the generator. Project patterns live in
`hardware/Leo.pretty`. Edit the mapping, board and
[socket requirements](../hardware/sockets.csv) together. Distinguish
U1’s 128 loose contacts from the single removable CPU. The local HOLD
archive includes the derived spacer template. Rerun parity and fit checks.

Edit the root sheet in KiCad. The six child sheets and project-local
symbol library are checked in so KiCad opens them directly. To change
their wiring, update the pin tables in docs/parts.md and spec/ or the
support circuits in scripts/schematic.py and scripts/integrated.py. The writer is scripts/kicad.py.
Run `make schematic` to replace the six child sheets and symbol library.
Move any manual child-sheet edits into the source first. Review the diff
and run `make check`. Checks never regenerate the committed design.
The XML tests compare the exported connectivity independently of the writer.

## GitHub Actions

Pushes, pull requests and manual runs regenerate the six child sheets
and local symbol library with `make schematic` before running
`make -k check site order-snapshot` in Debian 13. Only the root sheet is
hand-edited. Update the generator for any child-sheet edits or the next
build will replace them.

Each build exports the design once. The following files are available in
Git, the review artifact and Pages with identical contents.

| Git file | Contents |
| --- | --- |
| [Design BOM](jlcpcb/design-bom.csv) | Full schematic, including probes. Never use as an assembly order. |
| [Schematic](leo68k.pdf) | Root and six child sheets |
| [Routed PCB](leo68k-board.pdf) | F.Cu, In1.Cu, In2.Cu and B.Cu, each with the board outline |
| [Assembly](leo68k-assembly.pdf) | Front and mirrored back with component references |
| [3D front](leo68k-3d-front.png) | Front of the board, viewed from the top |
| [3D back](leo68k-3d-back.png) | Back of the board, viewed from underneath |

The build removes KiCad's variable schematic creation time and the
random file IDs added when merging PCB pages. The site publishes these
files at the same paths as in Git.

Only a successful build of the current `main` can write back. A separate
job uses the Actions token to commit changed sheets, the library and all
three PDFs, both renders, their shared board hash and the JLCPCB snapshot
before deploying Pages. Only the full design BOM is shared with Pages.
The [worksheet](jlcpcb/README.md) links to the review drawings.
The order files stay in Git under `hardware/jlcpcb/HOLD/`.

The source commit is the most recent change to design and procurement
inputs listed in `scripts/order.py`. A generated-file sync alone leaves
this ID unchanged. The manifest also binds the exact generated sheets,
drawings and exporter sources by hash. Verify with
`python3 -m scripts.order verify` in a full checkout.
A repeat build with no changes skips the commit. Unrelated files stay untouched. Pull requests
and other branches have read-only access. The bot push does not trigger
another push workflow. If a branch rule rejects that push, check the
`sync` job. Run the same commands locally to include the generated files
in a reviewed change.

Download the commit-specific review artifact from the Hardware run within
30 days. Failed runs may contain partial results. Inspect the reports before
using the exports. Document any rule exclusion with a reason and evidence.

The BOM includes probe pads and unqualified parts. The site has separate
copper and assembly PDFs. The layout tests require zero unconnected
items and a clean parity report. Keep manufacturing plots local until
the fabricator and assembly checks in the design record are complete.

## Project site and commit checks

Install Hugo extended 0.160 or newer (Debian 13's package is too old), Go,
Node.js 22 with npm, and pre-commit alongside the KiCad tools. Run these commands from the repo root.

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
hardware/README.md for this guide. Add public design notes under docs/
and list them in docs/_index.md.
Hugo mounts those sources directly. Keep private notes elsewhere.
The site uses the Ananke theme as a Hugo module (see go.mod), so the first
build needs network access to fetch it. The green palette is in
assets/ananke/css/custom.css and the menu is in hugo.toml.
Edit [Design and build files](../docs/build-files.md) to update the download
list and prototype budget. Update the theme with `hugo mod get -u`.
The site uses the Mermaid bundle from the npm lockfile for diagrams.

In GitHub Settings → Pages select **GitHub Actions** as the source.
The Hardware workflow builds the site on pull requests and deploys only
successful main builds. The site publishes the schematic, copper and
assembly PDFs, both 3D views, XML netlist, design BOM and test points from
the same run. The netlist and test point list stay out of Git.

The workflow also runs `make pico-sdk firmware`. The Makefile pins the
Pico SDK revision and the SDK pins TinyUSB. Review both pins manually.
Dependabot checks GitHub Actions, Go modules and npm weekly. Review Debian packages
including KiCad, Hugo and pre-commit when updating the CI image.
