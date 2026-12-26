"""Check the rendered project site and its download links without a web server."""
from hashlib import sha256
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlsplit
import tomllib

root = Path("build/site")
base = tomllib.loads(Path("hugo.toml").read_text())["baseURL"]


pdf = Path("build/review/schematic.pdf")
version = sha256(pdf.read_bytes()).hexdigest()[:12]
schematic = urljoin(base, "downloads/schematic.pdf")


class Links(HTMLParser):
    has_schematic = False

    def handle_starttag(self, tag, attrs):
        for name, value in attrs:
            if name not in {"href", "src"} or not value:
                continue
            url = urljoin(page_url, value)
            if url.split("?")[0] == schematic:
                if url != f"{schematic}?v={version}":
                    raise SystemExit(f"{page}: stale schematic URL {url}")
                self.has_schematic = True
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
    if not links.has_schematic:
        raise SystemExit(f"{page}: missing schematic download")
downloads = ("board.pdf", "schematic.pdf", "layout/placement.pdf", "netlist.xml", "bom.csv")
for name in downloads:
    if (root / "downloads" / name).read_bytes() != (Path("build/review") / name).read_bytes():
        raise SystemExit(f"Stale download {name}")
print(f"Checked {len(pages)} pages and {len(downloads)} KiCad exports")

# Verify the exact reference files, including the nested SIMM drawings.
library = root / "datasheets"
records = (Path("datasheets") / "SHA256SUMS").read_text().splitlines()
for record in records:
    digest, name = record.split()
    if sha256((library / name).read_bytes()).hexdigest() != digest:
        raise SystemExit(f"Wrong datasheet revision: {name}")
print(f"Verified {len(records)} archived reference files")

for name in ("jlcpcb.csv", "sockets.csv"):
    if (root / "downloads" / name).read_bytes() != (Path("hardware") / name).read_bytes():
        raise SystemExit(f"Stale sourcing file {name}")
if any((root / "downloads").rglob("HOLD-*")) or any(root.rglob("leo68k-HOLD-review.zip")):
    raise SystemExit("Engineering hold files must stay out of the public site")
