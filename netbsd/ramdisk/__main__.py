"""Install a small big-endian FFS root in the SHELL kernel and package it for ROM."""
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

FILES = Path(__file__).parent
CROSS = str(TOOLS/"m68k--netbsdelf-")


def build():
    pin = check_tools()
    if not (SYSROOT/"revision").exists() or (SYSROOT/"revision").read_text().strip() != pin:
        raise SystemExit("Run make netbsd-userland for the current pin")
    kernel = OUT/"kernel"
    if (kernel/"versions.txt").read_text().splitlines()[0] != f"NetBSD/src {pin}":
        raise SystemExit("Run make netbsd-shell-kernel for the current pin")
    subprocess.run(["sha256sum", "-c", "SHA256SUMS"], cwd=kernel, check=True)
    timestamp = git(SOURCE, "log", "-1", "--format=%ct")
    env = environment()
    with TemporaryDirectory(dir=OUT) as work:
        tmp = Path(work)
        root = tmp/"root"
        for name in ("bin", "sbin", "dev", "tmp"):
            (root/name).mkdir(parents=True, mode=0o755)
        subprocess.run([CROSS+"strip", "-o", root/"bin/sh", SYSROOT/"bin/sh"], check=True)
        for directory, name in (("bin", "check"), ("sbin", "init")):
            subprocess.run([CROSS+"gcc", f"--sysroot={SYSROOT}", "-m68030", "-m68881", "-O2",
                            "-Wall", "-Wextra", "-Werror", "-static", "-s", "-o",
                            root/directory/name, FILES/(name+".c")], env=env, check=True)
        disk, image = tmp/"md.img", tmp/"netbsd"
        subprocess.run([TOOLS/"nbmakefs", "-t", "ffs", "-B", "be", "-T", timestamp,
                        "-s", "3m", "-o", "bsize=4096,fsize=512,version=1",
                        "-F", FILES/"devices", disk, root], check=True)
        shutil.copyfile(kernel/"netbsd", image)
        subprocess.run([CROSS+"mdsetimage", image, disk], check=True)
        elf = image.read_bytes()
        errors = problems(elf)
        if errors or elf.count(disk.read_bytes()) != 1:
            raise ValueError(f"Bad RAM disk or monitor ELF: {errors}")
        (tmp/"sd.img").write_bytes(pack(elf))
        names = ("md.img", "netbsd", "sd.img")
        hashes = "".join(f"{sha256((tmp/f).read_bytes()).hexdigest()}  {f}\n" for f in names)
        for name in names:
            (tmp/name).replace(OUT/name)
        (OUT/"SHA256SUMS").write_text(hashes)
        print(hashes, end="")


if __name__ == "__main__":
    build()
