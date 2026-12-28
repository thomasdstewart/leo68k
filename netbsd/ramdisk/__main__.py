"""Build the big-endian FFS volume for SHELL or SDROOT and package it for ROM."""
import argparse
from hashlib import sha256
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from netbsd.elf import problems
from netbsd.source import SOURCE, git
from netbsd.kernel import check_tools, environment, SHELL_OUT as OUT, TOOLS
from netbsd.userland import SYSROOT
from rom.mkimage import pack
from rom.sdcard import BLOCKS, provision

FILES = Path(__file__).parent
CROSS = str(TOOLS/"m68k--netbsdelf-")


def publish(out, tmp, names):
    hashes = "".join(f"{sha256((tmp/f).read_bytes()).hexdigest()}  {f}\n" for f in names)
    for name in names:
        (tmp/name).replace(out/name)
    (out/"SHA256SUMS").write_text(hashes)
    print(hashes, end="")


def filesystem(tmp, env, timestamp, sd):
    root = tmp/"root"
    for name in ("bin", "sbin", "dev", "tmp"):
        (root/name).mkdir(parents=True, mode=0o755)
    subprocess.run([CROSS+"strip", "-o", root/"bin/sh", SYSROOT/"bin/sh"], check=True)
    programs = [("bin", "check"), ("sbin", "init")]
    manifest = FILES/"devices"
    if sd:
        programs.append(("bin", "persist"))
        manifest = tmp/"devices"
        manifest.write_text((FILES/"devices").read_text().replace(
            "    bin\n", "    bin\n        persist type=file mode=0555\n").replace(
            "    dev\n", "    dev\n        leosd0a type=block device=native,10,0 mode=0600\n"))
    for directory, name in programs:
        subprocess.run([CROSS+"gcc", f"--sysroot={SYSROOT}", "-m68030", "-m68881", "-O2",
                        "-Wall", "-Wextra", "-Werror", "-static", "-s", "-o",
                        root/directory/name, FILES/(name+".c")], env=env, check=True)
    disk = tmp/"md.img"
    subprocess.run([TOOLS/"nbmakefs", "-t", "ffs", "-B", "be", "-T", timestamp,
                    "-s", str(BLOCKS*512) if sd else "3m", "-o", "bsize=4096,fsize=512,version=1",
                    "-F", manifest, disk, root], check=True)
    return disk


def build(sd=False):
    out = SOURCE.parent / "sd" if sd else OUT
    pin = check_tools()
    if not (SYSROOT/"revision").exists() or (SYSROOT/"revision").read_text().strip() != pin:
        raise SystemExit("Run make netbsd-userland for the current pin")
    kernel = out/"kernel"
    if (kernel/"versions.txt").read_text().splitlines()[0] != f"NetBSD/src {pin}":
        raise SystemExit("Rebuild the kernel for the current pin")
    subprocess.run(["sha256sum", "-c", "SHA256SUMS"], cwd=kernel, check=True)
    timestamp = git(SOURCE, "log", "-1", "--format=%ct")
    env = environment()
    with TemporaryDirectory(dir=out) as work:
        tmp = Path(work)
        disk = filesystem(tmp, env, timestamp, sd)
        image = tmp/"netbsd"
        if sd:
            boot = pack((kernel/"netbsd").read_bytes())
            (tmp/"boot.img").write_bytes(boot)
            provision(tmp/"sd.img", boot, disk.read_bytes())
            disk.rename(tmp/"root.ffs")
            publish(out, tmp, ("boot.img", "root.ffs", "sd.img"))
            return
        shutil.copyfile(kernel/"netbsd", image)
        subprocess.run([CROSS+"mdsetimage", image, disk], check=True)
        elf = image.read_bytes()
        errors = problems(elf)
        if errors or elf.count(disk.read_bytes()) != 1:
            raise ValueError(f"Bad RAM disk or monitor ELF: {errors}")
        (tmp/"sd.img").write_bytes(pack(elf))
        names = ("md.img", "netbsd", "sd.img")
        publish(out, tmp, names)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--sd", action="store_true")
    build(parser.parse_args().sd)
