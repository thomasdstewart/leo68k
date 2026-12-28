"""Host build of the RP2354B firmware with the Step 13 peripheral fixture."""
import binascii
import ctypes
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory


def host_firmware():
    # A unique shared object gives each simulated board private static state.
    with TemporaryDirectory() as directory:
        out = Path(directory)
        library = out / "host.so"
        crc = binascii.crc_hqx
        subprocess.run([
            "cc", "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror", "-pedantic",
            "-fPIC", "-shared", "-Ibuild/include", "-Ifirmware/rp2354b",
            f"-DCSD_CRC={crc(bytes([0x40])+bytes(15), 0)}",
            f"-DBLOCK_CRC={crc(bytes(range(256))*2, 0)}",
            "tests/rp_fixture.c", "firmware/rp2354b/serial.c", "firmware/rp2354b/io.c", "firmware/rp2354b/devices.c", "firmware/rp2354b/upload.c",
            "-o", str(library),
        ], check=True)
        dev = ctypes.CDLL(str(library))
        for name in ("reset_fixture", "reset_conditions", "sample", "set_ticks", "rtc_online", "rtc_reg",
                     "block_token", "poll_bus", "devices", "link_up", "media", "advance", "inject", "pump_serial", "usb"):
            getattr(dev, name).restype = None
        return dev
