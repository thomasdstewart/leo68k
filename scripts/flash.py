"""Install a complete leo68k boot ROM through management CDC 1 (POSIX)."""
import argparse
import os
from pathlib import Path
import select
import struct
import termios
import time
import tty
import zlib


SIZE = 512 * 1024


def validate(image):
    if len(image) != SIZE:
        raise ValueError("Expected a complete 524288-byte ROM")
    sp, pc = struct.unpack_from(">II", image)
    if sp != 0x02000000 or pc & 1 or not 0xf0000008 <= pc < 0xf0080000:
        raise ValueError("Invalid leo68k reset vectors")
    return zlib.crc32(image)


def install(image, send, expect):
    crc = validate(image)
    send(b"FLASH 68030\n")
    expect(b"FLASH LINK\r\n")
    send(b"\nflash\n")
    expect(b"READY SF040 1\r\n")
    send(struct.pack(">III", 0x4c363801, SIZE, crc))
    for pos in range(0, SIZE, 512):
        expect(b"+", exact=True)
        send(image[pos:pos+512])
    expect(f"COMMIT {crc:08X}\r\n".encode(), timeout=120, exact=True)
    send(struct.pack(">4sI", b"BURN", crc))
    expect(b"!", exact=True)
    expect(b"K", timeout=1800, exact=True)


def transfer(fd, image):
    def send(data):
        deadline = time.monotonic() + 10
        while data:
            if not select.select([], [fd], [], max(0, deadline - time.monotonic()))[1]:
                raise TimeoutError("USB write timed out")
            data = data[os.write(fd, data):]

    def expect(token, timeout=30, exact=False):
        deadline = time.monotonic() + timeout
        buf = bytearray()
        while not buf.endswith(token):
            if not select.select([fd], [], [], max(0, deadline - time.monotonic()))[0]:
                raise TimeoutError(f"Timed out waiting for {token!r}")
            chunk = os.read(fd, 1)
            if not chunk:
                raise OSError("USB disconnected")
            buf.extend(chunk)
            if (exact and not token.startswith(buf)) or len(buf) > 256 or buf.endswith(b"busy\r\n"):
                raise OSError(f"Unexpected reply {bytes(buf)!r}")

    install(image, send, expect)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("port", help="management CDC 1, e.g. /dev/ttyACM1")
    parser.add_argument("image", type=Path)
    parser.add_argument("--program", required=True, action="store_true",
                        help="erase and rewrite U3, requires JP4 and a recovery programmer")
    args = parser.parse_args()
    image = args.image.read_bytes()
    print(f"Programming U3, CRC32 {validate(image):08X}. Keep power on.", flush=True)
    fd = os.open(args.port, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
    try:
        tty.setraw(fd)
        termios.tcflush(fd, termios.TCIOFLUSH)
        transfer(fd, image)
    except (OSError, KeyboardInterrupt) as exc:
        raise SystemExit(f"Unverified update ({exc}). Do not retry live. See docs/management.md.") from exc
    finally:
        os.close(fd)
    print("Readback passed. Power off, remove JP4, then cold boot.")


if __name__ == "__main__":
    main()
