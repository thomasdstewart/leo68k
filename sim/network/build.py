"""Compile the ESP-IDF gateway and its actual PPPoS and NAPT sources for Linux."""
import os
from pathlib import Path
import subprocess

OUT = Path("build/netbsd/network")
PEER = OUT/"peer"


def build():
    sdk = Path(os.environ["IDF_PATH"])
    lwip = sdk/"components/lwip/lwip/src"
    gateway = Path("firmware/esp32c3/main")
    OUT.mkdir(exist_ok=True, parents=True)
    sources = [*sorted((lwip/"core").glob("*.c")), *sorted((lwip/"core/ipv4").glob("*.c")),
               *sorted((lwip/"netif/ppp").glob("*.c"))]
    subprocess.run(["cc", "-O2", "-Isim/network", f"-I{gateway}", f"-I{lwip}/include",
                    "sim/network/peer.c", gateway/"gateway.c", *sources, "-o", PEER], check=True)


if __name__ == "__main__":
    build()
