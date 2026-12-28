"""Static IPv4 pppd from the pinned NetBSD sources, for the direct UART only."""
import os
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory

from netbsd.kernel import TOOLS, REFERENCE, check_tools, environment
from netbsd.source import SOURCE, verify
from netbsd.userland import SYSROOT, STATIC

OUT = SOURCE.parent / "network"


def guard_closed_tty(source):
    # A timer can end LCP and close ttyfd inside handle_events(). The
    # unconditional read in this pin then exits with EBADF before persist.
    old = "handle_events();\n\t    get_input();"
    if source.count(old) != 1:
        raise ValueError("Recheck pppd event loop for this NetBSD pin")
    return source.replace(old, "handle_events();\n\t    if (phase != PHASE_DEAD) get_input();")


def build():
    pin = check_tools()
    if (SYSROOT/"revision").read_text().strip() != pin:
        raise SystemExit("Rebuild netbsd-userland")
    OUT.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=OUT) as tmp, (OUT/"pppd.log").open("w") as log:
        work = Path(tmp)
        obj = work/"obj"
        obj.mkdir()
        dest = work/"dest"
        shutil.copytree(SYSROOT, dest, symlinks=True)
        wrapper = (TOOLS/"nbmake-virt68k").read_text()
        for old, new in ((REFERENCE/"obj", obj), (REFERENCE/"dest", dest)):
            if str(old) not in wrapper:
                raise ValueError("Rebuild netbsd-reference")
            wrapper = wrapper.replace(str(old), str(new))
        make = work/"make"
        make.write_text(wrapper)

        def run(*args, cwd=work):
            subprocess.run(args, cwd=cwd, env=environment(), check=True,
                           stdout=log, stderr=subprocess.STDOUT)

        for lib in ("libutil", "libcrypt"):
            for target in ("obj", "dependall", "install"):
                run("sh", make, "-j", os.getenv("NETBSD_JOBS", "3"), *STATIC, target,
                    cwd=SOURCE/"lib"/lib)
        ppp = SOURCE/"external/bsd/ppp"
        port = ppp/"usr.sbin/pppd"
        dist = ppp/"dist/pppd"
        # Exclude optional plugins, compression libraries, PAM and TLS
        # on this private, unauthenticated point-to-point connection.
        for name in ("config.h", "pppdconf.h"):
            text = (ppp/"include"/name).read_text()
            (work/name).write_text(re.sub(r"^#define (PPP_WITH_|OPENSSL_HAVE_).*", "", text, flags=re.M))
        (work/"main.c").write_text(guard_closed_tty((dist/"main.c").read_text()))
        sources = """auth ccp chap-md5 chap crypto demand eap ecp event-handler fsm
                     ipcp lcp magic options ppp-des ppp-md4 ppp-md5 ppp-sha1
                     session tty upap utils""".split()
        run(TOOLS/"m68k--netbsdelf-gcc", f"--sysroot={dest}", "-m68030", "-m68881", "-Os",
            "-ffunction-sections", "-fdata-sections", "-Wl,--gc-sections", "-fno-strict-aliasing",
            "-static", "-s", "-DHAVE_CONFIG_H", '-DSYSCONFDIR="/etc"', "-I.", f"-I{dist}",
            f"-I{port}", "main.c", *(dist/(name+".c") for name in sources), port/"sys-bsd.c",
            "-lcrypt", "-lutil", "-o", "pppd")
        verify(SOURCE, pin)
        (work/"pppd").replace(OUT/"pppd")
        (OUT/"pppd.revision").write_text(pin+"\n")


if __name__ == "__main__":
    build()
