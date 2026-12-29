"""Check the proposed mechanical envelope and the exported schematic hierarchy."""
import json
from pathlib import Path
import unittest
import board_fixture
import xml.etree.ElementTree as ET

import pcbnew


class HardwareTests(unittest.TestCase):
    def test_project(self):
        path = Path("hardware/leo68k.kicad_pro")
        self.assertEqual(json.loads(path.read_text())["meta"]["filename"], path.name)

    def test_subsystems(self):
        netlist = ET.parse("build/review/netlist.xml")
        names = {sheet.attrib["name"] for sheet in netlist.findall("./design/sheet")}
        required = {"/", "/Power/", "/CPU/", "/DRAM/", "/Control/", "/IO/", "/Supply/"}
        self.assertFalse(required - names, f"Missing sheets: {required - names}")

    def test_board(self):
        board = board_fixture.board()
        self.assertEqual(board.GetCopperLayerCount(), 4)
        outline = pcbnew.SHAPE_POLY_SET()
        self.assertTrue(board.GetBoardPolygonOutlines(outline))
        box = outline.BBox()
        self.assertAlmostEqual(pcbnew.ToMM(box.GetWidth()), 220, places=2)
        self.assertAlmostEqual(pcbnew.ToMM(box.GetHeight()), 155, places=2)
