"""Cross-build a static m68k NetBSD shell and the sysroot for PID 1."""
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from netbsd.kernel import TOOLS, REFERENCE, SHELL_OUT as OUT, check_tools, environment
from netbsd.source import SOURCE, verify

SYSROOT = OUT / "dest"
STATIC = """
    MKPROFILE=no LDSTATIC=-static MKPIC=no MKLINT=no MKMAN=no MKHTML=no MKSHARE=no
    MKDOC=no MKCTF=no MKDEBUG=no MKUPDATE=yes MKFORTIFY=no MKSSP=no MKPIE=no
    MKYP=no MKHESIOD=no MKPAM=no MKLDAP=no MKMDNS=no MKGCCCMDS=no
""".split()


def build():
    pin = check_tools()
    jobs = int(os.environ.get("NETBSD_JOBS", "5"))
    if jobs < 1:
        raise ValueError("NETBSD_JOBS must be positive")
    OUT.mkdir(exist_ok=True)
    log = OUT / "userland.log"
    print(f"Building static /bin/sh from {pin}, see {log}", flush=True)
    with TemporaryDirectory(dir=OUT) as tmp, log.open("w") as stream:
        work = Path(tmp)
        src, obj, dest = work/"src", work/"obj", work/"dest"
        obj.mkdir()
        dest.mkdir()

        def run(*args, cwd=src):
            subprocess.run(args, cwd=cwd, env=environment(), check=True,
                           stdout=stream, stderr=subprocess.STDOUT)

        # The includes targets create files in some source directories.
        # Give them an expendable checkout and private object tree.
        run("git", "clone", "--no-local", "--quiet", SOURCE, src, cwd=work)
        verify(src, pin)
        wrapper = (TOOLS/"nbmake-virt68k").read_text()
        for old, new in ((SOURCE, src), (REFERENCE/"obj", obj), (REFERENCE/"dest", dest)):
            if str(old) not in wrapper:
                raise ValueError("Regenerate the reference wrapper in this checkout")
            wrapper = wrapper.replace(str(old), str(new))
        make = work/"make"
        make.write_text(wrapper)
        command = ["sh", make, "-j", str(jobs), *STATIC]
        for target in ("do-distrib-dirs", "includes"):
            run(*command, target)
        for directory in ("lib/csu", "external/gpl3/gcc/lib/libgcc", "lib/libc",
                          "lib/libterminfo", "lib/libedit", "bin/sh"):
            for target in ("obj", "dependall", "install"):
                run(*command, target, cwd=src/directory)
        verify(SOURCE, pin)
        (dest/"revision").write_text(pin+"\n")
        if SYSROOT.exists():
            SYSROOT.rename(work/"previous")
        dest.rename(SYSROOT)


if __name__ == "__main__":
    build()
