"""Shared, read-only KiCad board for checks on the same committed layout."""
from functools import cache

import pcbnew


@cache
def board():
    return pcbnew.LoadBoard("hardware/leo68k.kicad_pcb")
