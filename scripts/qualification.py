"""Step 14D. Screen Revision E candidates without granting purchasing approval."""
import csv
from hashlib import sha256
from pathlib import Path
import re
import subprocess


def supervisor(error):
    """Independent fractional errors, TPS389001 extremes from docs/local.md."""
    low, high = 1 - error, 1 + error
    top = 32400
    bottom = 10000
    return (1.15 * .99 * (1 + top * low / (bottom * high)) - 100e-9 * top * low,
            1.15 * 1.01 * 1.00825 * (1 + top * high / (bottom * low)) + 100e-9 * top * high)


def screen(xo):
    """Return one row per calculation. Limits exclude unmeasured effects."""
    # ASEDV LR, five-year allowance at 25 C, no peak jitter specification.
    fast, slow = (62.5 / (1 + ppm * 1e-6) for ppm in (30, -30))
    yield "X1", "period ns", fast, slow, "before jitter"
    yield "X1", "phase ns", fast * .45, slow * .55, "at half AUX before U2 and U6"
    load = 2 * 3 + float(xo["trace_pF"]) + .30 * int(xo["vias"])
    yield "X1", "estimated pF", load, load, "15 pF limit including pads and probe"
    yield "Y1", "load pF", 7.5 * .95 + 2.5, 7.5 * 1.05 + 2.5, "assume 2.5 pF stray"
    for ppm in (1000, 1000 + 25 * 45):
        yield "R1 R2", "trip V", *supervisor(ppm * 1e-6), f"+/-{ppm} ppm each"
    # Separate initial tolerance and a multiplicative X7R temperature corner.
    # No bias, ageing, AC amplitude or board stress included.
    for ref, nominal, limit in (("C26", 4.7, "3.76 to 5.64 uF"),
                                ("C27", 10, "at least 4.7 uF")):
        yield ref, "initial uF", nominal * .9, nominal * 1.1, limit
        yield ref, "temperature screen uF", nominal * .9 * .85, nominal * 1.1 * 1.15, limit
    # No minimum forward voltage guaranteed at the intended LED current.
    yield "14D", "extra LED mA", 0, (3 * 5.25 / .99 + 2 * 5.25 / (4.7 * .99)), "Vf and VOL zero"
    yield "L1", "initial uH", 3.3 * .8, 3.3 * 1.2, "verify at load and temperature"


def ti_part(part):
    """Translate the board's TI order suffixes into the corresponding family."""
    # The archived TI appendix set covers the original logic only.
    # Supply packages and their manufacturer drawings are tracked in 14S.
    if re.match(r"[UD]3[0-9]{2}\b", part.get("refs", "")):
        return None
    pn = part["mpn"]
    if pn == "CD74HCT221M96":
        return "CD74HCT221"
    if not pn.startswith(("SN74", "CDCV", "TPS", "TPD")):
        return None
    if pn == "TPD1E05U06DPYR":
        return "TPD1E05U06"
    base = re.sub(r"(DWR|PWR|DBVR|DR|DSER|PW|D)$", "", pn)
    return "TPS3890" if base == "TPS389001" else base


def ti_order(part, pages):
    """Check exact active order code, package drawing and pins, including wide SOIC."""
    package = part["package"]
    special = {"DPY0002A": ("DPY", "2"), "DBV0005A": ("DBV", "5"), "DSE0006A": ("DSE", "6")}
    if package in special:
        drawing, pins = special[package]
    else:
        style, pins = package.split("_")[0].split("-")
        drawing = {"TSSOP": "PW", "SOIC": "DW" if pins.endswith("W") else "D"}[style]
        pins = pins.rstrip("W")
    pn = part["mpn"]
    for number, page in enumerate(pages, 1):
        for line in page.splitlines():
            fields = " ".join(line.split())
            if re.match(re.escape(pn) + r" Active Production .+? \(" + drawing + r"\) \| "
                        + pins + r" ", fields):
                return number, fields.split(" Yes ")[0]
    raise ValueError(f"No active {pn} in {drawing} with {pins} pins")


def audit_ti():
    """Optional offline review after scripts/fetch_ti.py, outside normal CI."""
    hashes = {name: digest for digest, name in
              (s.split() for s in Path("datasheets/ti.sha256").read_text().splitlines())}
    with Path("hardware/jlcpcb.csv").open(newline="") as stream:
        for part in csv.DictReader(stream):
            family = ti_part(part)
            if not family:
                continue
            # TI groups the HCT221 order codes in the HC221 data sheet.
            sheet = "cd74hc221" if family == "CD74HCT221" else family.lower()
            path = Path("build/datasheets") / (sheet + ".pdf")
            if sha256(path.read_bytes()).hexdigest() != hashes[path.name]:
                raise ValueError(f"Unreviewed revision of {path}")
            pages = subprocess.check_output(["pdftotext", "-layout", path, "-"],
                                            encoding="utf-8").split("\f")
            number, row = ti_order(part, pages)
            print(f"{path.name} p. {number}  {row}")


if __name__ == "__main__":
    audit_ti()
