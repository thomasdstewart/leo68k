# Revision D review files

**HOLD.** The [main project](../README.md) contains the editable board,
[schematic](../leo68k.pdf), [assembly](../leo68k-assembly.pdf), [copper](../leo68k-board.pdf)
and both 3D views. The [14R report](../../docs/rev-d-routing.md) covers
the layout. Use [14S](../../docs/rev-d-sourcing.md) for parts and J10.
Never fit the old power harness. J1 is for measurement only.

Edit the board directly in KiCad 9. Update [placement](placement.csv),
[routes](routes.csv) and [legend](silk.csv) records alongside changes.
The normal checks compare placement and routing with the power section
of the PCB. The original [C to D conversion](https://github.com/thomasdstewart/leo68k/tree/2402900/scripts)
is archived in Git. Do not apply it to the enlarged board a second time.

Run these from the root with the system KiCad Python bindings, NumPy,
SciPy and Pillow. The last two commands write local reports under
`build/rev-d/`.

```sh
make check snapshot
HOME="$PWD/build/home" /usr/bin/python3 -m scripts.integrated_review
HOME="$PWD/build/home" OPENBLAS_NUM_THREADS=1 /usr/bin/python3 -m scripts.integrated_drop
```

The RPW0010A footprint follows TI SLVSFC9C p. 73, drawing 4225183/A.
The four L-shaped lands each use two overlapping pads of the same
number. The merged openings were inspected in 14R. Obtain supplier stencil approval before 14V.

The USB4105 footprint derives from the KiCad 9 Connector_USB library
`USB_C_Receptacle_GCT_USB4105-xx-A_16P_TopMnt_Horizontal`, © KiCad
Libraries contributors, [CC BY-SA 4.0 with library exception](https://www.kicad.org/libraries/license/).
The local variant retains that licence. Changes are the name and
corner radius of A1, A12, B1 and B12. Confirm fit before use.

[Power legends](silk.csv), routes and placements use millimetres from KiCad (50, 20). Subtract 10 from X for the current left edge. Legends use text rotation
in degrees. The drawing places the reference and value together
(`line` or `stack`), the reference alone (`ref`), or a controller caption
with `|` separating lines. J9 and J10 have separate connector labels.

The front silk uses the open hardware gear from KiCad 9
`Symbol:OSHW-Symbol_6.7x6mm_SilkScreen` under the same KiCad library
licence. It is placed as artwork and does not add a BOM item.
