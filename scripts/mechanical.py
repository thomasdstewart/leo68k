"""Review drawing for a removable insulating spacer on the 68030 socket."""

from collections import Counter
from math import hypot
import re


# Absolute KiCad coordinates. The front upper left is (60, 20).
MOUNTS = {"H1": (64.6, 37.65), "H2": (259, 37.65), "H3": (64.6, 170), "H4": (259, 170)}


def spacer_svg(cpu):
    import pcbnew as k

    # Board top view. Each flange supports the sheet. Use the existing
    # asymmetric PGA pattern so it cannot be turned through 90 or 180°.
    holes = {}
    for pad in cpu.Pads():
        x, y = k.ToMM(pad.GetPosition() - cpu.GetPosition())
        holes[pad.GetNumber()] = (x + 17.5, y + 17.5)
    if len(holes) != 128 or hypot(*(v - 32.74 for v in holes["A1"])) > .001:
        raise ValueError("Check U1 pin count and orientation before drawing spacer")
    circles = "\n".join(
        f'<circle id="{name}" cx="{x:.3f}" cy="{y:.3f}" r="0.55"/>'
        for name, (x, y) in sorted(holes.items())
    )
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="100mm" height="51mm" viewBox="0 0 100 51">
<title>U1 spacer, component side, dimensions in mm</title>
<g fill="none" stroke="#122d46" stroke-width=".08" transform="translate(5 8)">
<rect width="35" height="35"/>
{circles}
<path d="M33.3 32.74 H38 M0 37 V39 M10 37 V39 M0 38 H10"/>
</g>
<g font-family="sans-serif" font-size="2.1" fill="#122d46">
<text x="5" y="5" font-weight="bold">U1   /   RC128   /   TOP VIEW</text>
<text x="17" y="47">10 mm</text>
<text x="44" y="12" font-weight="bold" fill="#a32823">HOLD   /   CHECK CONTACT DEPTH</text>
<text x="44" y="18">Insulator 35 × 35 × 1.65 ±0.05 thick</text>
<text x="44" y="23">128 clearance holes Ø1.10 ±0.05</text>
<text x="44" y="28">2.54 grid, outer centres 30.48 apart</text>
<text x="44" y="33">Centre on U1. Position error ≤0.10.</text>
<text x="44" y="41.4">A1   /   mark this corner</text>
</g></svg>
"""


def check_drills(kind, data):
    """Check the socket tools in KiCad's absolute metric decimal export."""
    tools = {}
    hits = Counter()
    tool = None
    for line in data.decode().splitlines():
        if match := re.fullmatch(r"T(\d+)C([\d.]+)", line):
            tools[int(match[1])] = float(match[2])
        elif match := re.fullmatch(r"T(\d+)", line):
            tool = tools[int(match[1])]
        elif match := re.fullmatch(r"X(-?[\d.]+)Y(-?[\d.]+)", line):
            hits[tool, float(match[1]), float(match[2])] += 1
    if kind == "NPTH":
        expected = Counter([(1.63, 73.12, -49), (1.63, 129, -49), (2.41, 184.88, -49)])
        expected.update((.65, x, -26.28) for x in (79.11, 84.89))
        expected.update((.65, x, -168.72) for x in (228.91, 234.69))
        expected.update((3.4, x, -y) for x, y in MOUNTS.values())
        if hits != expected:
            raise ValueError("Check J2 locating holes and M3 standoffs")
    else:
        counts = Counter(d for d, x, y in hits.elements())
        if (counts[.61], counts[1.02], counts[.85], data.count(b"G85")) != (128, 72, 32, 8):
            raise ValueError("Check U1, J2 and U3 plated holes and J4/J9 slots")
