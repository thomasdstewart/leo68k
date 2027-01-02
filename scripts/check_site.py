"""Check the rendered project site and its download links without a web server."""
from hashlib import sha256
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlsplit
import tomllib

root = Path("build/site")
config = tomllib.loads(Path("hugo.toml").read_text())
base = config["baseURL"]
# Map each published KiCad export to its source.
exports = {mount["target"].removeprefix("static/"): Path(mount["source"])
           for mount in config["module"]["mounts"] if mount["source"].startswith("build/review/")}


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.targets = set()
        self.navigation = set()
        self.in_nav = False

    def handle_endtag(self, tag):
        if tag == "nav":
            self.in_nav = False

    def handle_starttag(self, tag, attrs):
        if tag == "nav":
            self.in_nav = True
        for name, value in attrs:
            if name not in {"href", "src"} or not value:
                continue
            url = urljoin(page_url, value)
            if urlsplit(url).netloc != urlsplit(base).netloc:
                continue
            if not url.startswith(base):
                raise SystemExit(f"{page}: link outside project path {value}")
            target = root / urlsplit(url.removeprefix(base)).path
            if target.is_dir():
                target /= "index.html"
            if not target.is_file() or not target.stat().st_size:
                raise SystemExit(f"{page}: broken link {value}")
            self.targets.add(target)
            if self.in_nav and tag == "a":
                self.navigation.add(target)


downloads = root / "docs/build-files/index.html"
pages = list(root.rglob("*.html"))
if root / "index.html" not in pages:
    raise SystemExit("Missing home page")
for page in pages:
    page_url = urljoin(base, page.relative_to(root).as_posix())
    links = Links()
    links.feed(page.read_text())
    if downloads not in links.navigation and 'http-equiv="refresh"' not in page.read_text():
        raise SystemExit(f"{page}: missing Build files menu link")
    if page == downloads:
        missing = {root / name for name in exports} - links.targets
        if missing:
            raise SystemExit(f"{page}: missing downloads {sorted(map(str, missing))}")
    if page == root / "docs/index.html":
        unlisted = set(root.glob("docs/*/index.html")) - links.targets
        if unlisted:
            raise SystemExit(f"docs/_index.md: missing pages {sorted(map(str, unlisted))}")
for name, source in exports.items():
    if (root / name).read_bytes() != source.read_bytes():
        raise SystemExit(f"Stale download {name}")
if len({(Path("build/review") / f"board-3d-{face}.png").read_bytes() for face in ("front", "back")}) != 2:
    raise SystemExit("Front and back renders are identical")
print(f"Checked {len(pages)} pages and {len(exports)} KiCad exports")

# Verify the exact reference files, including the nested SIMM drawings.
library = root / "datasheets"
records = (Path("datasheets") / "SHA256SUMS").read_text().splitlines()
for record in records:
    digest, name = record.split()
    if sha256((library / name).read_bytes()).hexdigest() != digest:
        raise SystemExit(f"Wrong datasheet revision: {name}")
print(f"Verified {len(records)} archived reference files")

for name in ("jlcpcb.csv", "sockets.csv", "footprints.csv", "build-list.csv", "mounting.svg"):
    if (root / "hardware" / name).read_bytes() != (Path("hardware") / name).read_bytes():
        raise SystemExit(f"Stale sourcing file {name}")
private_files = {"settings.json", "purchasing.csv", "manual.csv", "pickups.csv",
                 "origin-review.csv", "silk-review.csv", "U1-spacer.svg", "leo68k-HOLD-review.zip"}
if any(p.name.startswith("HOLD-") or p.name in private_files for p in root.rglob("*")):
    raise SystemExit("Engineering hold files must stay out of the public site")
