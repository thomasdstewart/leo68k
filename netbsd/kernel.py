"""Cross-build a leo68k kernel with the pinned tools and a private source view."""
import argparse
from hashlib import sha256
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from netbsd.source import PIN, SOURCE, verify
from netbsd.reference import OUT as REFERENCE

PORT = Path(__file__).resolve().with_name("leo68k")
OUT = SOURCE.parent / "leo68k"
SHELL_OUT = SOURCE.parent / "shell"
TOOLS = REFERENCE / "tools/bin"
KERNEL = OUT / "netbsd"
CARD = OUT / "sd.img"


def view(tree, source, port, registers):
    """Construct a fresh overlay. All writes go to new private directories."""
    for path, private in (("", "sys"), ("sys", "arch"), ("sys/arch", "m68k"),
                          ("sys/arch/m68k", "conf"), ("sys/arch/m68k/conf", "files.m68k")):
        base = tree / path
        base.mkdir()
        for item in (source / path).iterdir():
            if item.name not in (".git", private):
                (base / item.name).symlink_to(item)

    # Upstream config selects hardware FP for every M68030. Keep the
    # 68030 MMU dependency and use the shared FPU_NONE implementation.
    conf = "sys/arch/m68k/conf/files.m68k"
    text = (source / conf).read_text()
    old = "M68030: M68K_MMU_68030, M68K_FPCOPROC"
    if text.count(old) != 1:
        raise ValueError("unexpected m68k options")
    (tree / conf).write_text(text.replace(old, "M68030: M68K_MMU_68030"))

    machine = tree / "sys/arch/leo68k"
    shutil.copytree(port, machine)
    inc = machine / "include"
    shutil.copyfile(registers, inc / "leo68k_map.h")
    # Reuse the unchanged m68k header wrappers, never virt68k startup or drivers.
    for header in (source / "sys/arch/virt68k/include").glob("*.h"):
        if not (inc / header.name).exists():
            (inc / header.name).symlink_to(header)


def check_tools():
    pin = PIN.read_text().strip()
    verify(SOURCE, pin)
    versions = REFERENCE / "versions.txt"
    if not versions.exists() or versions.read_text().splitlines()[0] != f"NetBSD/src {pin}":
        raise SystemExit("Run make netbsd-reference for the pinned m68k tools first")
    return pin


def environment():
    env = dict(os.environ, LC_ALL="C", TZ="UTC", MAKECONF="/dev/null")
    for name in ("MAKEFLAGS", "MAKELEVEL", "MFLAGS", "CROSS_COMPILE"):
        env.pop(name, None)
    return env


def build(config="LEO68K"):
    revision = check_tools()
    jobs = int(os.getenv("NETBSD_JOBS", "5"))
    if jobs < 1:
        raise ValueError("NETBSD_JOBS must be positive")
    out = {"LEO68K": OUT, "SHELL": SHELL_OUT / "kernel", "SDROOT": SOURCE.parent / "sd/kernel",
           "NETWORK": SOURCE.parent / "network/kernel"}[config]
    kernel = out / "netbsd"
    out.mkdir(parents=True, exist_ok=True)
    manifest = out / "SHA256SUMS"
    manifest.unlink(missing_ok=True)
    env = environment()
    log = out / "kernel.log"
    print(f"Building {config} at {revision}, see {log}", flush=True)
    with TemporaryDirectory(dir=out) as work, log.open("w") as stream:
        tree, obj = Path(work) / "src", Path(work) / "obj"
        view(tree, SOURCE, PORT, SOURCE.parents[1] / "include/leo68k_map.h")
        obj.mkdir()
        # Reuse the reproducible cross-tool environment. Override the machine
        # on the make command line, including for recursive library builds.
        make = [TOOLS / "nbmake-virt68k", "MACHINE=leo68k", "MAKEWRAPPERMACHINE=leo68k",
                f"NETBSDSRCDIR={tree}", "-j", str(jobs)]
        configure = [TOOLS / "nbconfig", "-b", obj, "-s", tree / "sys",
                     tree / "sys/arch/leo68k/conf" / config]
        for cmd in (configure, [*make, "depend"], [*make, "all"]):
            result = subprocess.run(cmd, env=env, cwd=obj, stdout=stream, stderr=subprocess.STDOUT)
            if result.returncode:
                raise SystemExit(f"{config} build failed, see {log}")
        for name in ("netbsd", "netbsd.map", "assym.h", "opt_m68k_arch.h"):
            shutil.copyfile(obj / name, out / name)

    verify(SOURCE, revision)
    shutil.copyfile(REFERENCE / "versions.txt", out / "versions.txt")
    with (out / "elf.txt").open("w") as stream:
        subprocess.run([TOOLS / "m68k--netbsdelf-readelf", "-Whl", kernel], check=True, stdout=stream)
    manifest.write_text(f"{sha256(kernel.read_bytes()).hexdigest()}  netbsd\n")
    print(manifest.read_text(), end="")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("config", choices=("LEO68K", "SHELL", "SDROOT", "NETWORK"), nargs="?", default="LEO68K")
    build(parser.parse_args().config)
