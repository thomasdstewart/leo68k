"""Power legends in board-relative mm. Keep passive text linked to its footprint."""

import csv
from pathlib import Path
import pcbnew as k


def apply(board):
    with Path("hardware/rev-d/silk.csv").open() as stream:
        rows = list(csv.DictReader(stream))
    for row in rows:
        ref = row["ref"]
        fp = board.FindFootprintByReference(ref)
        back = fp.IsFlipped()
        layer = k.B_SilkS if back else k.F_SilkS
        x, y = 50 + float(row["x"]), 20 + float(row["y"])
        angle = int(row["angle"])
        style = row["legend"]

        def mark(item, along=0, down=0):
            dx, dy = (down, -along) if angle else (along, down)
            item.SetLayer(layer)
            item.SetMirrored(back)
            item.SetTextSize(k.VECTOR2I_MM(.64, .8))
            item.SetTextThickness(k.FromMM(.15))
            item.SetTextAngle(k.EDA_ANGLE(angle, k.DEGREES_T))
            item.SetPosition(k.VECTOR2I_MM(x+dx, y+dy))

        if ref.startswith("U"):
            text = k.PCB_TEXT(board)
            text.SetText(style.replace("|", "\n"))
            mark(text)
            board.Add(text)
            continue
        first, second = fp.Reference(), fp.Value()
        for field in (first, second):
            field.SetVisible(field == first or style != "ref")
            field.SetKeepUpright(False)
            mark(field)
        if style == "stack":
            mark(first, down=-.67)
            mark(second, down=.67)
        elif style == "line":
            def width(field):
                box = field.GetBoundingBox()
                return k.ToMM(box.GetHeight() if angle else box.GetWidth())
            sign = -1 if back else 1
            mark(first, along=-sign * (width(second) + .36) / 2)
            mark(second, along=sign * (width(first) + .36) / 2)
        else:
            assert style == "ref"
