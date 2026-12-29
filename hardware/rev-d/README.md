# Revision D review files

**HOLD · 192 open connections.** See the [power design](../../docs/integrated-power.md)
for limits, circuit details, placement and outstanding work. The root
hardware project remains the routed C reference. Generate the complete
editable D project under `build/rev-d/` with the following commands
from the repository root, using KiCad 9 and its packaged Python bindings.

```sh
python3 -m scripts.integrated
kicad-cli sch erc --exit-code-violations -o build/rev-d/erc.rpt build/rev-d/leo68k.kicad_sch
/usr/bin/python3 -m scripts.integrated_layout
cmp hardware/rev-d/placement.csv build/rev-d/placement.csv
```

The 220 × 155 mm outline has a 20 mm power strip. Edit the placement
and rotation tables in `scripts/integrated_layout.py` to change it.
The generator overwrites the working D project. Save routing work
separately before regenerating. The CSV lists added placements only,
measured in mm from the top left with KiCad angles in degrees.
The supplier CPL remains open for 14U. J1 uses
the existing holes for testing only. Do not fit the C power harness.
Leave J10 unpopulated for programming the STUSB4500. The board needs
the two-profile NVM configuration before it can request 20 V at 3 A.
There is no STM32 or sequencer firmware on D.

The RPW0010A footprint follows TI SLVSFC9C p. 73, drawing 4225183/A.
The four L-shaped lands each use two overlapping pads of the same
number. Check the merged paste openings and the supplier stencil in 14R.

The USB4105 footprint derives from the KiCad 9 Connector_USB library
`USB_C_Receptacle_GCT_USB4105-xx-A_16P_TopMnt_Horizontal`, © KiCad
Libraries contributors, [CC BY-SA 4.0 with library exception](https://www.kicad.org/libraries/license/).
The local variant retains that licence. Changes are the name and
corner radius of A1, A12, B1 and B12. Confirm fit before use.
