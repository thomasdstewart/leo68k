"""Apply the reviewed D copper artwork, in mm from the upper left of the PCB."""

import csv
from pathlib import Path

import pcbnew as k

SOURCE = Path("hardware/rev-d/routes.csv")
LAYERS = {"F": k.F_Cu, "B": k.B_Cu, "I": k.In2_Cu}


def point(x, y):
    return k.VECTOR2I_MM(50 + float(x), 20 + float(y))


def pour(board, net, priority, corners, layer=k.In2_Cu):
    zone = k.ZONE(board)
    zone.SetLayer(layer)
    zone.SetNet(net)
    zone.SetAssignedPriority(priority)
    zone.SetLocalClearance(k.FromMM(.15))
    zone.SetMinThickness(k.FromMM(.15))
    zone.SetPadConnection(k.ZONE_CONNECTION_FULL)
    polygon(zone, corners)
    board.Add(zone)


def polygon(zone, corners):
    outline = zone.Outline()
    outline.RemoveAllContours()
    outline.NewOutline()
    for x, y in corners:
        outline.Append(point(x, y))


def route(board):
    nets = {n.GetNetname().removeprefix("/Supply/"): n
            for n in board.GetNetInfo().NetsByNetcode().values()}
    # Extend the two continuous planes. Preserve the existing 3V3 cutouts.
    for zone in board.Zones():
        # Keep VCC outside the new islands, including their antipads.
        # Overlaid zones can otherwise leave small 5 V tongues near drills.
        if zone.GetNetname() == "VCC":
            polygon(zone, [(10.5, .6), (24.6, .6), (24.6, 19.9), (72.4, 19.9),
                           (72.4, 5.45), (108.6, 5.45), (108.6, 6.85), (145.7, 6.85),
                           (145.7, .6), (209.5, .6), (209.5, 11), (171.4, 11),
                           (171.4, 7.6), (160.6, 7.6), (160.6, 20.35), (164.6, 20.35),
                           (164.6, 21.4), (209.5, 21.4), (209.5, 154.5), (10.5, 154.5)])
        if zone.GetNetname() == "GND":
            edge = zone.Outline().Outline(0)
            for index in (0, 1):
                p = edge.CPoint(index)
                assert p.y == k.FromMM(40.5)
                edge.SetPoint(index, k.VECTOR2I(p.x, k.FromMM(20.6)))
    pour(board, nets["PD20"], 2, [(28, .6), (60, .6), (60, 13), (49, 13),
                                  (49, 17.5), (28, 17.5)])
    pour(board, nets["IN20"], 3, [(60, .6), (145, .6), (145, 5.6), (109, 5.6),
                                  (109, 5.1), (72, 5.1), (72, 19.5), (25, 19.5),
                                  (25, 15), (27.7, 15), (27.7, 17.8), (50, 17.8),
                                  (50, 13.3), (60, 13.3)])
    pour(board, nets["3V3"], 2, [(161, 8), (171, 8), (171, 11.8), (209, 11.8),
                                 (209, 21), (165, 21), (165, 20), (161, 20)])
    with SOURCE.open() as stream:
        for row in csv.DictReader(stream):
            start = point(row["x"], row["y"])
            end = point(row["end_x"], row["end_y"])
            layer = row["layer"]
            width = float(row["width"])
            if layer == "V":
                assert start == end
                item = k.PCB_VIA(board)
                item.SetViaType(k.VIATYPE_THROUGH)
                item.SetPosition(start)
                item.SetLayerPair(k.F_Cu, k.B_Cu)
                item.SetWidth(k.F_Cu, k.FromMM(width))
                item.SetDrill(k.FromMM(width / 2))
            else:
                assert start != end
                item = k.PCB_TRACK(board)
                item.SetLayer(LAYERS[layer])
                item.SetStart(start)
                item.SetEnd(end)
                item.SetWidth(k.FromMM(width))
            item.SetNet(nets[row["net"]])
            board.Add(item)
