# Revision D review files

**HOLD · routed engineering review.** See the [14R inspection](../../docs/rev-d-routing.md)
and [power design](../../docs/integrated-power.md)
for limits, circuit details, placement and outstanding work. The root
hardware project remains the routed C reference. Generate the complete
editable D project under `build/rev-d/` with the following commands
from the repository root, using KiCad 9, its footprints and Python bindings,
NumPy, SciPy, Pillow and Poppler. The checked-in [schematic](schematic.pdf)
has seven sheets, [placement](placement.pdf) shows the front and mirrored
back and [board](board.pdf) shows F.Cu, In1.Cu, In2.Cu and B.Cu in order.

```sh
python3 -m scripts.integrated
kicad-cli sch erc --exit-code-violations -o build/rev-d/erc.rpt build/rev-d/leo68k.kicad_sch
/usr/bin/python3 -m scripts.integrated_layout
cmp hardware/rev-d/placement.csv build/rev-d/placement.csv
/usr/bin/python3 -m scripts.integrated_review
OPENBLAS_NUM_THREADS=1 /usr/bin/python3 -m scripts.integrated_drop
python3 -m scripts.integrated_plots
python3 -m unittest discover -s tests -p test_integrated.py
```

The 220 × 155 mm outline has a 20 mm power strip. Edit the placement
and rotation tables in `scripts/integrated_layout.py` to change it.
[placement.csv](placement.csv) lists only added footprints, side and
KiCad angle in degrees. [routes.csv](routes.csv) is the editable D copper
source. Both use mm from the top left with Y down. Each track has a net,
layer (F front, B back or I In2), width and endpoints. V denotes a
through via with coincident endpoints, land diameter in the width field
and drill half that diameter. Plane outlines are in
`scripts/integrated_copper.py`. Changes made only under `build/rev-d/`
will be overwritten. Refresh the three review PDFs and placement CSV
from there after inspection. Keep `process.pdf`, ERC, DRC, `review.json`,
`origin-review.csv`, `silk-review.csv`, `via-*.csv`, `references.csv` and
`inlet.csv` there for local review.

The supplier CPL remains open for 14U. J1 uses
the existing holes for testing only. Do not fit the C power harness.
Leave J10 unpopulated for programming the STUSB4500. The board needs
the two-profile NVM configuration before it can request 20 V at 3 A.
There is no STM32 or sequencer firmware on D.

The RPW0010A footprint follows TI SLVSFC9C p. 73, drawing 4225183/A.
The four L-shaped lands each use two overlapping pads of the same
number. The merged openings were inspected in 14R. Obtain supplier stencil approval in 14U.

The USB4105 footprint derives from the KiCad 9 Connector_USB library
`USB_C_Receptacle_GCT_USB4105-xx-A_16P_TopMnt_Horizontal`, © KiCad
Libraries contributors, [CC BY-SA 4.0 with library exception](https://www.kicad.org/libraries/license/).
The local variant retains that licence. Changes are the name and
corner radius of A1, A12, B1 and B12. Confirm fit before use.

[Power legends](silk.csv) use board-relative millimetres and text rotation
in degrees. The layout generator places the reference and value together
(`line` or `stack`), the reference alone (`ref`), or a controller caption
with `|` separating lines. J9 and J10 have separate connector labels.
