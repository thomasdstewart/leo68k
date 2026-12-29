"""Revision D per-position source audit. No alternate selection or ordering."""

from collections import Counter, defaultdict
from pathlib import Path
from scripts.jlcpcb import purchase, read

SOURCE = Path("hardware/rev-d")
BARE = {"J1": ("RAIL TEST", "PD:Rail_Test_2x05"),
        "J10": ("PD NVM", "Connector_PinHeader_2.54mm:PinHeader_1x03_P2.54mm_Vertical")}


def index(parts):
    result = {}
    for row in parts:
        for ref in row["refs"].split():
            if ref in result or ref in BARE or ref.startswith("TP"):
                raise ValueError(f"Invalid or duplicate assignment {ref}")
            result[ref] = row
    return result


def audit(bom, parts, sockets):
    catalog = index(parts)
    inserts = {s["ref"]: s for s in sockets}
    if set(inserts) != {"U1", "J2", "U3"}:
        raise ValueError("Review socket selection")
    materials, groups, codes = {}, defaultdict(list), {}
    for row in bom:
        ref = row["Refs"]
        key = row["Value"], row["Footprint"]
        if row["Qty"] != "1" or row["DNP"]:
            raise ValueError(ref)
        if ref in BARE:
            if key != BARE[ref]:
                raise ValueError(ref)
            continue
        if ref.startswith("TP") and key[1].startswith("TestPoint:"):
            continue
        part = catalog.pop(ref)
        if (part["value"], part["package"]) != (key[0], key[1].split(":")[-1]):
            raise ValueError(f"Check part at {ref}")
        if ref in inserts:
            s = inserts[ref]
            if part["fit"] != "socket" or s["package"] != part["package"]:
                raise ValueError(ref)
            if ref != "U3":
                continue
            part = dict(s, fit="tht", mpn=s["socket_mpn"])
        code, mpn = part["lcsc"], part["mpn"]
        if code and (not mpn or codes.setdefault(code, mpn) != mpn):
            raise ValueError(f"Check code {code}")
        name = mpn or (part["value"] + " " + part["package"])
        prior = materials.setdefault(name, part)
        if any(prior[k] != part[k] for k in part if k not in ("value", "refs")):
            raise ValueError(f"Inconsistent listing {name}")
        groups[name].append(ref)
    if catalog or not BARE.keys() <= {b["Refs"] for b in bom}:
        raise ValueError(f"Missing BOM positions {list(catalog)}")
    result = {}
    for name, refs in sorted(groups.items()):
        part = materials[name]
        flag, _, _, target = purchase(part, refs)
        if not part["mpn"]:
            flag, target = "select and quote", None
        result[name] = (flag, refs, target)
    return result


def review():
    bom = read(Path("hardware/jlcpcb/design-bom.csv"))
    bom = [row for row in bom if row["Refs"] != "J1"]
    bom.append(dict(Refs="J1", Value=BARE["J1"][0], Footprint=BARE["J1"][1], Qty="1", DNP=""))
    bom.extend(dict(Refs=p["ref"], Value=p["value"], Footprint=p["footprint"], Qty="1", DNP="")
               for p in read(SOURCE / "placement.csv"))
    return audit(bom, read(SOURCE / "catalogue.csv"), read(SOURCE / "sockets.csv"))


if __name__ == "__main__":
    totals = Counter()
    for name, (flag, refs, target) in review().items():
        totals[flag] += len(refs)
        if flag != "stock":
            print(flag, name, " ".join(refs), target or "TBD")
    print("HOLD", dict(totals))
