"""Series clock sections shared by the PCB, load, and receiver screens."""
from xml.etree import ElementTree

# The label is the electrical section on pad 2. A single U2 output still
# drives every load on both sides of the split. R317 is a separate RC tap.
DAMPERS = {
    "R70": ("CLK.0", "CLK.0C", 12),
    "R71": ("CLK.0", "CLK.0F", 27),
    "R72": ("CLK.1S", "CLK.1", 10),
    "R73": ("CLK.2", "CLK.2F", 10),
    "R74": ("CLK.3", "CLK.3F", 10),
}
TAP_OHMS = 390
PAD_PF = .06
PACKAGE_NH = .23
SECTIONS = {
    "CLK.0": ("CLK.0", "CLK.0C", "CLK.0F"),
    "CLK.1": ("CLK.1S", "CLK.1"),
    "CLK.2": ("CLK.2", "CLK.2F"),
    "CLK.3": ("CLK.3", "CLK.3F"),
}


def branch(net):
    """Return the logical output name, preserving unrelated sheet prefixes."""
    short = net.split("/")[-1]
    return next((name for name, nets in SECTIONS.items() if short in nets), net)


def check_netlist(path):
    tree = ElementTree.parse(path)
    nodes = {(p.get("ref"), p.get("pin")): net.get("name").split("/")[-1]
             for net in tree.findall("nets/net") for p in net}
    for ref, (source, target, ohms) in {**DAMPERS, "R317": ("CLK.0", "CLK_TAP", TAP_OHMS)}.items():
        if (tree.findtext(f".//comp[@ref='{ref}']/value") != str(ohms)
                or (nodes[ref, "1"], nodes[ref, "2"]) != (source, target)):
            raise ValueError(f"Check clock damping and model for {ref}")
    return nodes


def aggregate(traces):
    """Sum routed lengths before applying the original per-output load limits."""
    result = traces.copy()
    for name, sections in SECTIONS.items():
        mm = sum(float(traces[n]["track_mm"]) for n in sections)
        vias = sum(int(traces[n]["vias"]) for n in sections)
        pads = 2 * (len(sections)-1)
        result[name] = dict(traces[name], track_mm=round(mm, 3), vias=vias,
                            trace_pF=round(mm*.12 + pads*PAD_PF, 4),
                            barrel_and_track_ps=round(6*(mm + 1.6*vias), 2))
    return result
