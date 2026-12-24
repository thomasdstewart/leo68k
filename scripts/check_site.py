"""Check the rendered project site and its download links without a web server."""
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlsplit
import tomllib

root = Path("build/site")
base = tomllib.loads(Path("hugo.toml").read_text())["baseURL"]


class Links(HTMLParser):
    def handle_starttag(self, tag, attrs):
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


pages = list(root.rglob("*.html"))
if root / "index.html" not in pages:
    raise SystemExit("Missing home page")
for page in pages:
    page_url = urljoin(base, page.relative_to(root).as_posix())
    Links().feed(page.read_text())
for name in ("board.pdf", "schematic.pdf", "netlist.xml", "bom.csv"):
    if (root / "downloads" / name).read_bytes() != (Path("build/review") / name).read_bytes():
        raise SystemExit(f"Stale download {name}")
print(f"Checked {len(pages)} pages and four KiCad exports")
