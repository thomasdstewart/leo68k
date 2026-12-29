# Revision D review files

**HOLD · 499 open connections.** See the [power design](../../docs/integrated-power.md)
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

The generator overwrites the working D project. Save routing work
separately before regenerating. The CSV lists added placements only,
measured in mm from the top left. It is not a supplier CPL. J1 uses
the existing holes for testing only. Do not fit the C power harness.

The USB4105 footprint derives from the KiCad 9 Connector_USB library
`USB_C_Receptacle_GCT_USB4105-xx-A_16P_TopMnt_Horizontal`, © KiCad
Libraries contributors, [CC BY-SA 4.0 with library exception](https://www.kicad.org/libraries/license/).
The local variant retains that licence. Changes are the name and
corner radius of A1, A12, B1 and B12. Confirm fit before use.
