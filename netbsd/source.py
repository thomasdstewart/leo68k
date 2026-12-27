"""Prepare the pristine NetBSD tree. Keep port edits in a separate worktree."""
import argparse
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

PIN = Path(__file__).with_name("revision")
SOURCE = PIN.resolve().parents[1] / "build/netbsd/src"
UPSTREAM = "https://github.com/NetBSD/src.git"


def git(directory, *args):
    return subprocess.check_output(["git", "-C", directory, *args], text=True).strip()


def verify(directory, revision):
    if not (directory / ".git").exists() or git(directory, "rev-parse", "HEAD") != revision:
        raise ValueError(f"{directory} is not the pinned NetBSD checkout")
    if git(directory, "status", "--porcelain", "--untracked-files=normal", "--ignored"):
        raise ValueError(f"Local changes in {directory}. Keep builds and patches outside the baseline.")


def prepare(directory, revision, fetch=False, upstream=UPSTREAM):
    if not re.fullmatch("[0-9a-f]{40}", revision):
        raise ValueError("Expected a full NetBSD commit ID")
    if directory.exists():
        verify(directory, revision)
        return
    if not fetch:
        raise ValueError("Source missing. Run make netbsd-source first.")
    directory.parent.mkdir(parents=True, exist_ok=True)
    # A failed download must never look like a usable checkout on the next run.
    with TemporaryDirectory(dir=directory.parent) as tmp:
        tree = Path(tmp) / "src"
        subprocess.run(["git", "init", "-q", tree], check=True)
        git(tree, "fetch", "--no-tags", "--depth=1", upstream, revision)
        git(tree, "checkout", "--detach", revision)
        verify(tree, revision)
        tree.rename(directory)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fetch", action="store_true", help="download if missing")
    args = parser.parse_args()
    revision = PIN.read_text().strip()
    try:
        prepare(SOURCE, revision, args.fetch)
        print(f"Verified {SOURCE} at {revision}", flush=True)
        for machine in ("virt68k", "atari"):
            subprocess.run(["sh", "build.sh", "-m", machine, "-a", "m68k", "list-arch"],
                           cwd=SOURCE, check=True)
    except (ValueError, subprocess.CalledProcessError) as error:
        raise SystemExit(str(error)) from error


if __name__ == "__main__":
    main()
