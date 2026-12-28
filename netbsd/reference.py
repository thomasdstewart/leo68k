"""Cross-build the unmodified NetBSD virt68k reference kernel as an ordinary user."""
from hashlib import sha256
import os
import subprocess

from netbsd.source import PIN, SOURCE, git, verify

OUT = SOURCE.parent / "virt68k"
KERNEL = OUT / "obj/sys/arch/virt68k/compile/GENERIC/netbsd"
PREFIX = str(OUT / "tools/bin/m68k--netbsdelf-")


def build():
    revision = PIN.read_text().strip()
    verify(SOURCE, revision)
    timestamp = git(SOURCE, "log", "-1", "--format=%ct")
    jobs = int(os.getenv("NETBSD_JOBS", "5"))
    if jobs < 1:
        raise ValueError("NETBSD_JOBS must be positive")
    OUT.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, LC_ALL="C", TZ="UTC", MAKECONF="/dev/null")
    # Keep the host make's flags and any ROM cross prefix out of NetBSD make.
    for name in ("MAKEFLAGS", "MFLAGS", "MAKELEVEL", "CROSS_COMPILE"):
        env.pop(name, None)
    args = ["sh", "build.sh", "-U", "-m", "virt68k", "-a", "m68k", "-j", str(jobs),
            "-O", OUT / "obj", "-T", OUT / "tools", "-D", OUT / "dest",
            "-V", "MKREPRO=yes", "-V", f"MKREPRO_TIMESTAMP={timestamp}",
            "-V", "NOGCCISL=yes", "-V", "MKCROSSGDB=no", "-V", "HOST_CXXFLAGS=-O0"]
    # No -u. Let build.sh clean both stages even on a previously used tree.
    manifest = OUT / "SHA256SUMS"
    manifest.unlink(missing_ok=True)
    for name, operation in (("tools", "tools"), ("kernel", "kernel=GENERIC")):
        log = OUT / f"{name}.log"
        print(f"Building {operation} at {revision}, see {log}", flush=True)
        with log.open("w") as stream:
            result = subprocess.run([*args, operation], cwd=SOURCE, env=env,
                                    stdout=stream, stderr=subprocess.STDOUT)
        if result.returncode:
            raise SystemExit(f"Build failed, see {log}")
    verify(SOURCE, revision)
    versions = [f"NetBSD/src {revision}", f"MKREPRO_TIMESTAMP={timestamp}"]
    for tool in ("cc", "c++", PREFIX + "gcc", PREFIX + "as", PREFIX + "ld", PREFIX + "readelf"):
        versions.append(subprocess.check_output([tool, "--version"], env=env, text=True).splitlines()[0])
    (OUT / "versions.txt").write_text("\n".join(versions) + "\n")
    with (OUT / "elf.txt").open("w") as stream:
        subprocess.run([PREFIX + "readelf", "-Whl", KERNEL], env=env, stdout=stream, check=True)
    manifest.write_text(f"{sha256(KERNEL.read_bytes()).hexdigest()}  {KERNEL.relative_to(OUT)}\n")
    print(manifest.read_text(), end="")


if __name__ == "__main__":
    build()
