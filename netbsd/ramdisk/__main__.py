"""Build the big-endian FFS volume for SHELL, SDROOT or NETWORK and package it for ROM."""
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


def filesystem(tmp, env, timestamp, sd, network):
    root = tmp/"root"
    for name in ("bin", "sbin", "dev", "tmp"):
        (root/name).mkdir(parents=True, mode=0o755)
    subprocess.run([CROSS+"strip", "-o", root/"bin/sh", SYSROOT/"bin/sh"], check=True)
    programs = [("bin", "check"), ("sbin", "init")]
    if sd:
        programs.append(("bin", "persist"))
    if network:
        programs.append(("bin", "netcheck"))
        shutil.copyfile(SOURCE.parent/"network/pppd", root/"bin/pppd")
        (root/"etc/ppp").mkdir(parents=True)
        shutil.copyfile(FILES/"ppp.options", root/"etc/ppp/options")
        (root/"etc/resolv.conf").write_text("nameserver 1.1.1.1\n")
    manifest = tmp/"devices"
    with manifest.open("w") as mtree:
        for line in (FILES/"devices").read_text().splitlines(keepends=True):
            if network and line == "    sbin\n":
                mtree.write((FILES/"network.devices").read_text())
            mtree.write(line)
            if line == "    bin\n":
                if network:
                    mtree.write("        pppd type=file mode=0555\n        netcheck type=file mode=0555\n")
                if sd:
                    mtree.write("        persist type=file mode=0555\n")
            if line == "    dev\n":
                if network:
                    mtree.write("        ttyN0 type=char device=native,12,1 mode=0600\n")
                if sd:
                    mtree.write("        leosd0a type=block device=native,10,0 mode=0600\n")
    for directory, name in programs:
        subprocess.run([CROSS+"gcc", f"--sysroot={SYSROOT}", "-m68030", "-m68881", "-O2",
                        "-Wall", "-Wextra", "-Werror", "-static", "-s", "-o",
                        root/directory/name, FILES/(name+".c")], env=env, check=True)
    disk = tmp/"md.img"
    subprocess.run([TOOLS/"nbmakefs", "-t", "ffs", "-B", "be", "-T", timestamp,
                    "-s", str(BLOCKS*512) if sd else "3m", "-o", "bsize=4096,fsize=512,version=1",
                    "-F", manifest, disk, root], check=True)
    return disk


def build(sd=False, network=False):
    sd = sd or network
    out = SOURCE.parent / "sd" if sd else OUT
    pin = check_tools()
    if network:
        out = SOURCE.parent / "network"
        if (out/"pppd.revision").read_text().strip() != pin:
            raise SystemExit("Rebuild netbsd-pppd")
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
        disk = filesystem(tmp, env, timestamp, sd, network)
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
    parser.add_argument("--network", action="store_true")
    args = parser.parse_args()
    build(args.sd, args.network)
