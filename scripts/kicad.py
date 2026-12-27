"""Small deterministic KiCad 9 writer for the leo68k pin tables.

Coordinates are in 50 mil grid steps. Pins are listed counterclockwise
around the package, except for the PGA where the caller groups by bus.
"""

from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
import re
from uuid import uuid5, NAMESPACE_URL

HW = Path("hardware")
ROOT = (HW / "leo68k.kicad_sch").read_text()
PROJECT = re.search(r'\(uuid "(.*?)"', ROOT)[1]
LIB = "leo68k"


def uid(key):
    return f'(uuid "{uuid5(NAMESPACE_URL, LIB + "/" + key)}")'


def pos(x, y):
    return f"{x * 1.27:g} {y * 1.27:g}"


def font(size=1.1, justify="", hidden=False):
    align = f" (justify {justify})" if justify else ""
    hide = " (hide yes)" if hidden else ""
    return f"(effects (font (size {size} {size})){align}{hide})"


def prop(key, value, x, y, hide=False):
    return f'(property "{key}" "{value}" (at {pos(x,y)} 0) {font(1.17,hidden=hide)})'


def line(points):
    pts = " ".join(f"(xy {pos(x,y)})" for x, y in points)
    return f"(polyline (pts {pts}) (stroke (width 0.254) (type default)) (fill (type none)))"


def bussed_resistors(pins, width):
    """Draw the eight IEC resistors between the numbered pins and pin 1."""
    common, *branches = pins
    bottom = -max(p.y for p in pins)
    graphics = [
        line([(common.x + 2, 0), (0, 0), (0, bottom)]),
        f'(text "COM" (at {pos(-5, 0.9)} 0) {font(1)})',
    ]
    for pin in branches:
        side = 1 if pin.x > 0 else -1
        y = -pin.y
        graphics.extend([
            line([(side * width, y), (side * 6, y)]),
            f"(rectangle (start {pos(side*6, y+0.5)}) (end {pos(side*2, y-0.5)}) "
            "(stroke (width 0.254) (type default)) (fill (type none)))",
            line([(side * 2, y), (0, y)]),
        ])
    for y in sorted({-pin.y for pin in branches}):
        if y != bottom:  # The final branch is a bend, not a junction.
            graphics.append(f"(circle (center {pos(0,y)}) (radius 0.32) "
                            "(stroke (width 0) (type default)) (fill (type outline)))")
    return "\n      ".join(graphics)


TYPES = dict(
    i="input",
    o="output",
    b="bidirectional",
    t="tri_state",
    p="passive",
    v="power_in",
    s="power_out",
    d="open_collector",
    n="no_connect",
)


@dataclass(frozen=True)
class Pin:
    number: str
    name: str
    kind: str
    x: int
    y: int
    net: str


class Drawing:
    def __init__(self):
        self.items = defaultdict(list)
        self.nets = defaultdict(set)
        self.parts = {}
        self.ends = {}
        self.linked = set()
        self.refs = set()
        self.pages = {}

    def page(self, name, paper, title):
        self.sheet = name
        self.pages[name] = paper
        self.note(17, 16, title, 2.8)

    def note(self, x, y, text, size=1.4):
        self.items[self.sheet].append(
            f'(text "{text}" (exclude_from_sim no) (at {pos(x,y)} 0) '
            f'{font(size,"left")} {uid(f"{self.sheet}/{x}/{y}")})'
        )

    def part(
        self, ref, value, x, y, names, kinds, nets, *, numbers=None, footprint="", symbol=None, width=8
    ):
        """x is the centre, y the top pin. All pads need a net or explicit NC."""
        assert ref not in self.refs, ref
        self.refs.add(ref)
        names = names.split() if isinstance(names, str) else names
        nets = nets.split() if isinstance(nets, str) else nets
        n = len(names)
        numbers = numbers or range(1, n + 1)
        assert len(numbers) == len(nets) == len(kinds) == n, ref
        symbol = symbol or value
        small = symbol in ("C", "R", "LED", "L", "SW", "JP", "TP")
        height = (n - 1) // 2
        if small:
            width = 2
        pins = []
        for j, (num, name, kind, net) in enumerate(zip(numbers, names, kinds, nets)):
            side = -1 if j <= height else 1
            dy = 2 * (j if side == -1 else n - j - 1)
            pins.append(Pin(str(num), name, kind, side * (width + 2), dy, net))
            if net != "NC":
                self.nets[net].add(self.sheet)
                self.ends[f"{ref}.{num}"] = (self.sheet, net, x + side * (width + 4), y + dy)
        shape = self.shape(symbol, re.match("[A-Z]+", ref)[0], pins, width, small)
        if self.parts.setdefault(symbol, shape) != shape:
            raise ValueError(f"{ref} has inconsistent pin definitions for {symbol}")
        self.items[self.sheet].append((ref, value, x, y, symbol, pins, footprint, small))

    @staticmethod
    def shape(name, prefix, pins, w, small):
        if name == "C":
            graphics = "".join(
                line([(s * 2, 0), (s * 0.5, 0)]) + line([(s * 0.5, -1.4), (s * 0.5, 1.4)]) for s in (-1, 1)
            )
        elif name == "Bus8":
            graphics = bussed_resistors(pins, w)
        elif name == "LED":
            graphics = line([(2, -1), (2, 1), (-2, 0), (2, -1)]) + line([(-2, -1), (-2, 1)])
            graphics += line([(0, 1), (1, 2), (0.5, 2)]) + line([(1, 1), (2, 2), (1.5, 2)])
        elif name in ("JP", "SW"):
            graphics = line([(-2, 0), (1.6, 1.4)])
            for s in (-2, 2):
                graphics += f"(circle (center {pos(s,0)}) (radius 0.35) (stroke (width 0) (type default)) (fill (type none)))"
        elif name == "TP":
            graphics = "(circle (center -1.905 0) (radius 0.635) (stroke (width 0) (type default)) (fill (type none)))"
        elif name == "L":
            graphics = line(
                [(-2, 0), (-1.5, 1), (-1, 0), (-0.5, 1), (0, 0), (0.5, 1), (1, 0), (1.5, 1), (2, 0)]
            )
        else:
            h = 1 if small else 2
            graphics = (
                f"(rectangle (start {pos(-w,h)}) (end {pos(w,-max(p.y for p in pins)-h)}) "
                "(stroke (width 0.254) (type default)) (fill (type background)))"
            )
        lines = [
            f'(pin_names (offset 0.635){" (hide yes)" if small or name == "Bus8" else ""})',
            "(exclude_from_sim no) (in_bom yes) (on_board yes)",
            prop("Reference", prefix, 0, 6),
            prop("Value", name, 0, 4),
            prop("Footprint", "", 0, 0, True),
            prop("Datasheet", "", 0, 0, True),
            f'(symbol "{name}_0_1" {graphics})',
            f'(symbol "{name}_1_1"',
        ]
        if small:
            lines.insert(0, "(pin_numbers (hide yes))")
        for p in pins:
            lines.append(
                f"  (pin {TYPES[p.kind]} line (at {pos(p.x,-p.y)} {180 if p.x>0 else 0}) "
                f'(length 2.54) (name "{p.name}" {font(1)}) (number "{p.number}" {font(0.9)}))'
            )
        return "\n    ".join(lines) + ")"

    def connect(self, first, second):
        """Join aligned stubs with a continuous wire and one label."""
        sheet, net, x, y = self.ends[first]
        other, target, u, v = self.ends[second]
        if (sheet, net) != (other, target) or sheet != self.sheet or (x != u and y != v):
            raise ValueError(f"Bad wire from {first} to {second}")
        self.linked.add(second)
        self.items[sheet].append(
            f"(wire (pts (xy {pos(x,y)}) (xy {pos(u,v)})) (stroke (width 0) (type default)) {uid(first+second)})"
        )

    def instance(self, path, item):
        ref, value, x, y, symbol, pins, footprint, small = item
        offset = 4 if small and symbol != "LED" else 6
        lines = [
            f'(symbol (lib_id "{LIB}:{symbol}") (at {pos(x,y)} 0) (unit 1)',
            "  (exclude_from_sim no) (in_bom yes) (on_board yes) (dnp no)",
            uid(ref),
            prop("Reference", ref, x, y - offset),
            prop("Value", value, x, y - offset + 2),
            prop("Footprint", footprint, x, y, True),
            prop("Datasheet", "", x, y, True),
        ]
        for p in pins:
            lines.append(f'(pin "{p.number}" {uid(ref+"/"+p.number)})')
        lines.append(f'(instances (project "{LIB}" (path "{path}" (reference "{ref}") (unit 1)))))')
        for p in pins:
            key = f"{ref}/{p.number}/"
            tip = pos(x + p.x, y + p.y)
            if p.net == "NC":
                if p.kind != "n":
                    lines.append(f'(no_connect (at {tip}) {uid(key+"nc")})')
                continue
            end = pos(x + p.x + (2 if p.x > 0 else -2), y + p.y)
            lines.append(
                f'(wire (pts (xy {tip}) (xy {end})) (stroke (width 0) (type default)) {uid(key+"wire")})'
            )
            if f"{ref}.{p.number}" in self.linked:
                continue
            angle = 0 if p.x > 0 else 180
            align = "left" if p.x > 0 else "right"
            if len(self.nets[p.net]) > 1:
                tag = "global_label"
                options = "(shape passive)"
            else:
                tag = "label"
                options = ""

            lines.append(
                f'({tag} "{p.net}" {options} (at {end} {angle}) {font(0.98,align)} {uid(key+"label")})'
            )
        return "\n  ".join(lines)

    def files(self):
        symbols = sorted(self.parts)
        library = [f'(symbol "{s}"\n    {self.parts[s]})' for s in symbols]
        yield HW / "leo68k.kicad_sym", "(kicad_symbol_lib (version 20241209) (generator leo68k)\n" + "\n".join(
            library
        ) + "\n)\n"
        for sheet, paper in self.pages.items():
            ident = re.search(r'\(uuid "([^"]+)"\)\s+\(property "Sheetname" "' + sheet + '"', ROOT)[1]
            path = f"/{PROJECT}/{ident}"
            items = self.items[sheet]
            used = {i[4] for i in items if isinstance(i, tuple)}
            lines = [
                "(kicad_sch (version 20250114) (generator leo68k)",
                uid(sheet),
                f'(paper "{paper}")',
                f'(title_block (title "leo68k / {sheet}") (rev "09"))',
                "(lib_symbols",
            ]
            lines += [f'(symbol "{LIB}:{s}"\n    {self.parts[s]})' for s in sorted(used)]
            lines.append(")")
            lines.extend(self.instance(path, i) if isinstance(i, tuple) else i for i in items)
            lines.append("(embedded_fonts no)\n)\n")
            yield HW / (sheet + ".kicad_sch"), "\n  ".join(lines)
