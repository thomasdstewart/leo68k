"""Check the rendered project site and its download links without a web server."""
from hashlib import sha256
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlsplit
import tomllib

root = Path("build/site")
base = tomllib.loads(Path("hugo.toml").read_text())["baseURL"]


renders = ("board-3d-front.png", "board-3d-back.png")
versioned = ("schematic.pdf", "board.pdf", "layout/placement.pdf", "layout/test-points.csv", *renders)
versions = {urljoin(base, "downloads/" + name): sha256((Path("build/review") / name).read_bytes()).hexdigest()[:12]
            for name in versioned}


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.missing = set(versions)

    def handle_starttag(self, tag, attrs):
        for name, value in attrs:
            if name not in {"href", "src"} or not value:
                continue
            url = urljoin(page_url, value)
            path_key = url.split("?")[0]
            if path_key in versions:
                if url != f"{path_key}?v={versions[path_key]}":
                    raise SystemExit(f"{page}: stale export URL {url}")
                self.missing.discard(path_key)
            if urlsplit(url).netloc != urlsplit(base).netloc:
                continue
            if not url.startswith(base):
                raise SystemExit(f"{page}: link outside project path {value}")
            target = root / urlsplit(url.removeprefix(base)).path
            if target.is_dir():
                target /= "index.html"
            if not target.is_file() or not target.stat().st_size:
                raise SystemExit(f"{page}: broken link {value}")


pages = list(root.rglob("*.html"))
if root / "index.html" not in pages:
    raise SystemExit("Missing home page")
for page in pages:
    page_url = urljoin(base, page.relative_to(root).as_posix())
    links = Links()
    links.feed(page.read_text())
    if links.missing and 'http-equiv="refresh"' not in page.read_text():
        raise SystemExit(f"{page}: missing downloads {sorted(links.missing)}")
downloads = (*versioned, "netlist.xml", "bom.csv")
for name in downloads:
    if (root / "downloads" / name).read_bytes() != (Path("build/review") / name).read_bytes():
        raise SystemExit(f"Stale download {name}")
if len({versions[urljoin(base, "downloads/" + name)] for name in renders}) != 2:
    raise SystemExit("Front and back renders are identical")
print(f"Checked {len(pages)} pages and {len(downloads)} KiCad exports")

# Verify the exact reference files, including the nested SIMM drawings.
library = root / "datasheets"
records = (Path("datasheets") / "SHA256SUMS").read_text().splitlines()
for record in records:
    digest, name = record.split()
    if sha256((library / name).read_bytes()).hexdigest() != digest:
        raise SystemExit(f"Wrong datasheet revision: {name}")
print(f"Verified {len(records)} archived reference files")

for name in ("jlcpcb.csv", "sockets.csv", "footprints.csv", "build-list.csv", "pd-wiring.csv", "J1-guide.scad", "mounting.svg"):
    if (root / "downloads" / name).read_bytes() != (Path("hardware") / name).read_bytes():
        raise SystemExit(f"Stale sourcing file {name}")
private_files = {"settings.json", "purchasing.csv", "manual.csv", "pickups.csv",
                 "origin-review.csv", "silk-review.csv", "U1-spacer.svg", "leo68k-HOLD-review.zip"}
if any(p.name.startswith("HOLD-") or p.name in private_files for p in root.rglob("*")):
    raise SystemExit("Engineering hold files must stay out of the public site")
