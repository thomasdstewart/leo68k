"""Build a headless 68030 board from a private copy of the pinned Hatari CPU."""
from pathlib import Path
import os
import shutil
import subprocess

from netbsd.source import prepare, verify

PIN = "7deb4ff4c41bfafcf0cd5f0da0281d5e10269ef1"
UPSTREAM = "https://github.com/hatari/hatari.git"
ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "build/netbsd/hatari"
EMULATOR = OUT / "obj/src/hatari"


def replace_once(text, old, new):
    if text.count(old) != 1:
        raise ValueError(f"unexpected Hatari source at {old}")
    return text.replace(old, new)


def adapt(text):
    # Level 2 uses the local autovector. The RP never drives IACK.
    ack = "static int iack_cycle(int nr)\n{"
    text = replace_once(text, ack, ack + "\n\treturn nr;")
    exc = "static void ExceptionX (int nr, uaecptr address, uaecptr oldpc)\n{"
    text = replace_once(text, exc, "static void leo_exception(int);\n" + exc + "\n\tleo_exception(nr);")
    loop = "static void m68k_run_mmu030 (void)\n{"
    text = replace_once(text, loop, "static void step_board(void);\n" + loop)
    # Keep instruction execution, PMMU, exception frames, retry and RTE.
    # Replace the post-instruction Atari video, DSP and interrupt scheduler.
    a = text.index("cpu_cycles = adjust_cycles (cpu_cycles);", text.index(loop))
    b = text.index("} CATCH (prb)", a)
    if "CycInt_Process_stop" not in text[a:b] or "DSP_Run" not in text[a:b]:
        raise ValueError("unexpected CPU scheduler")
    return text[:a] + """regs.instruction_cnt++;
                    step_board();
                }
            }
        """ + text[b:] + '\n#include "leo.c"\n'


def build():
    OUT.mkdir(parents=True, exist_ok=True)
    base, src, obj = OUT/"upstream", OUT/"src", OUT/"obj"
    prepare(base, PIN, fetch=True, upstream=UPSTREAM)
    shutil.copytree(base, src, dirs_exist_ok=True, ignore=shutil.ignore_patterns(".git"))
    cpu = src/"src/cpu"
    (cpu/"newcpu.c").write_text(adapt((base/"src/cpu/newcpu.c").read_text()))
    main = "src/sdl/main_sdl.c"
    (src/main).write_text(replace_once((base/main).read_text(), "int main(int argc, char *argv[])",
                                       "int unused_main(int, char **);\nint unused_main(int argc, char *argv[])"))
    shutil.copyfile(Path(__file__).with_name("leo.c"), cpu/"leo.c")
    shutil.copyfile(ROOT/"build/include/leo68k_map.h", cpu/"leo68k_map.h")
    # Link the same host firmware fixture as Step 15D. The mounted sector
    # callback supplies both CRCs in place of the fixture's canned card.
    cmake = "src/CMakeLists.txt"
    (src/cmake).write_text((base/cmake).read_text() + f'\ntarget_sources(hatari PRIVATE "{OUT}/rp.o")\n')
    log = OUT/"build.log"
    print(f"Building Hatari CPU {PIN}, see {log}", flush=True)
    with log.open("w") as stream:
        def run(*args):
            subprocess.run(args, cwd=ROOT, stdout=stream, stderr=subprocess.STDOUT, check=True)
        run("cc", "-O2", "-std=c11", "-Ibuild/include", "-Ifirmware/rp2354b",
            "-DCSD_CRC=0", "-DBLOCK_CRC=0", "-r", "-nostdlib", "tests/rp_fixture.c",
            "firmware/rp2354b/io.c", "firmware/rp2354b/devices.c", "firmware/rp2354b/upload.c", "firmware/rp2354b/serial.c",
            "-o", OUT/"rp.o")
        run("cmake", "-S", src, "-B", obj, "-DCMAKE_BUILD_TYPE=Debug",
            "-DENABLE_SDL3=OFF", "-DENABLE_HATARI=ON")
        run("cmake", "--build", obj, "--target", "hatari", "-j", os.getenv("NETBSD_JOBS", "4"))
    verify(base, PIN)


if __name__ == "__main__":
    build()
