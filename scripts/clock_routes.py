"""Series clock sections shared by the PCB, load, and receiver screens."""
from xml.etree import ElementTree

from sim.clock import DAMPERS, GROUPS

TAP_OHMS = 390
PAD_PF = .07
PACKAGE_NH = .23
SECTIONS = {f"CLK.{i}": (f"CLK.{i}", *(leg for source, leg, _ in DAMPERS.values()
                                      if source == f"CLK.{i}")) for i in range(len(GROUPS))}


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
    """Sum routed lengths before applying the per-output load limits."""
    result = traces.copy()
    for name, sections in SECTIONS.items():
        mm = sum(float(traces[n]["track_mm"]) for n in sections)
        vias = sum(int(traces[n]["vias"]) for n in sections)
        pads = 2 * (len(sections)-1)
        result[name] = dict(traces[name], track_mm=round(mm, 3), vias=vias,
                            trace_pF=round(mm*.12 + pads*PAD_PF, 4),
                            barrel_and_track_ps=round(6*(mm + 1.6*vias), 2))
    return result


# Per-section bounds of the approved artwork. Moving a resistor may keep
# the branch totals unchanged while altering the receiver waveform.
APPROVED = {
    "CK00": (8.253, 1),
    "CK01": (9.788, 0),
    "CK02": (7.443, 0),
    "CK03": (21.44, 3),
    "CK04": (17.614, 3),
    "CK05": (14.72, 3),
    "CK06": (18.848, 2),
    "CK07": (14.42, 1),
    "CK08": (17.921, 1),
    "CK09": (13.943, 2),
    "CK10": (17.205, 1),
    "CK11": (19.037, 1),
    "CK12": (17.423, 0),
    "CK13": (1.807, 0),
    "CK14": (11.887, 0),
    "CK15": (22.479, 4),
    "CLK.0": (2.99, 1),
    "CLK.1": (2.366, 0),
    "CLK.2": (2.307, 0),
    "CLK.3": (2.897, 0),
    "CLK.4": (2.366, 0),
    "CLK.5": (3.773, 0),
    "CLK.6": (2.424, 0),
    "CLK.7": (3.583, 0),
    "CLK_TAP": (100.873, 14),
    "XO": (13.112, 3),
}


def check_sections(rows):
    sections = {r["net"].split("/")[-1]: (float(r["track_mm"]), int(r["vias"]))
                for r in rows if r["net"].split("/")[-1] in APPROVED}
    if sections != APPROVED:
        raise ValueError("Recheck section lengths and clock model after rerouting")
