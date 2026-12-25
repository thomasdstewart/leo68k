"""Fetch the TI references for local development, outside the public site."""
from hashlib import sha256
from pathlib import Path
import re
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]


def fetch(name, digest, folder):
    if not re.fullmatch(r"[a-z0-9]+\.pdf", name):
        raise ValueError(f"Invalid part filename: {name}")
    path = folder / name
    if path.exists():
        data = path.read_bytes()
    else:
        with urlopen("https://www.ti.com/lit/ds/symlink/" + name, timeout=45) as response:
            data = response.read()
    if not data.startswith(b"%PDF-") or sha256(data).hexdigest() != digest:
        raise ValueError(f"Unexpected file or revision: {name}")
    if not path.exists():
        with path.open("xb") as stream:
            stream.write(data)


if __name__ == "__main__":
    folder = ROOT / "build/datasheets"
    folder.mkdir(parents=True, exist_ok=True)
    failures = []
    entries = (ROOT / "datasheets/ti.sha256").read_text().splitlines()
    for line in entries:
        digest, name = line.split()
        try:
            fetch(name, digest, folder)
        except (OSError, ValueError) as error:
            failures.append(f"{name}: {error}")
    if failures:
        raise SystemExit("\n".join(failures))
    print(f"Verified {len(entries)} TI PDFs in {folder}")
