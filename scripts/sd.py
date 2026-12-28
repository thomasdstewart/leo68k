"""Install a LEO68K01 boot image via management CDC 1 on a parked v2 card."""
import argparse
from hashlib import sha256
import os
from pathlib import Path
import re
import select
import struct
import termios
import time
import tty
import zlib

from rom.sdcard import validate


def frame(op, session=0, seq=0, payload=b""):
    body = struct.pack(">cII", op.encode(), session, seq) + payload
    data = body + struct.pack(">I", zlib.crc32(body))
    return b"SD" + data.hex().upper().encode() + b"\n"


def request(exchange, op, session=0, seq=0, payload=b""):
    response = exchange(frame(op, session, seq, payload))
    match = re.fullmatch(rb"SD ([A-Z]+) ([0-9A-F]{8}) ([0-9A-F]{8}) ([0-9A-F]{8})\r\n", response)
    if not match:
        raise OSError(f"Invalid SD reply {response!r}")
    token, count, slot = (int(x, 16) for x in match.groups()[1:])
    status = match[1].decode()
    if status not in ("READY", "NEXT", "VERIFIED", "COMMITTED", "CANCEL"):
        raise OSError(f"SD {status}")
    if not token or session and token != session or slot not in (0, 1):
        raise OSError("Stale SD reply")
    return status, token, count, slot


def install(exchange, image=None):
    if image is not None:
        validate(image)
    state, token, generation, slot = request(exchange, "Q")
    if state != "READY":
        raise OSError(f"Session already in progress ({state})")
    if image is None:
        if request(exchange, "X", token)[0] != "CANCEL":
            raise OSError("Failed to release card")
        return generation, slot
    blocks, digest = len(image)//512, sha256(image).digest()
    if request(exchange, "B", token, blocks, digest) != ("NEXT", token, 0, slot):
        raise OSError("Begin failed")
    for n in range(blocks):
        data = image[512*n:512*(n+1)]
        try:
            ack = request(exchange, "D", token, n, data)
        except TimeoutError:
            # Retry only this block. Do not retry an uncertain commit.
            ack = request(exchange, "D", token, n, data)
        if ack != ("NEXT", token, n+1, slot):
            raise OSError(f"Wrong ACK for block {n}")
    if request(exchange, "V", token, blocks) != ("VERIFIED", token, blocks, slot):
        raise OSError("Readback failed")
    if request(exchange, "C", token, blocks, digest) != ("COMMITTED", token, generation+1, slot^1):
        raise OSError("Commit failed")
    return generation+1, slot^1


def transfer(fd, data):
    timeout = 5 if data.startswith(b"SD44") else 180
    deadline = time.monotonic() + 10
    while data:
        if not select.select([], [fd], [], max(0, deadline-time.monotonic()))[1]:
            raise TimeoutError("CDC write timed out")
        sent = os.write(fd, data)
        if not sent:
            raise OSError("USB disconnected")
        data = data[sent:]
    line = bytearray()
    deadline = time.monotonic() + timeout
    while len(line) < 64:
        if not select.select([fd], [], [], max(0, deadline-time.monotonic()))[0]:
            raise TimeoutError("CDC response timed out")
        c = os.read(fd, 1)
        if not c:
            raise OSError("USB disconnected")
        line.extend(c)
        if c == b"\n":
            return bytes(line)
    raise OSError("Oversize SD reply")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("port", help="management CDC 1, e.g. /dev/ttyACM1")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--status", action="store_true", help="verify current image and release")
    group.add_argument("--put", type=Path, help="replace inactive slot and commit after readback")
    args = parser.parse_args()
    image = args.put.read_bytes() if args.put else None
    if image is not None:
        validate(image)
        print(f"Uploading {len(image)} bytes, SHA-256 {sha256(image).hexdigest()}", flush=True)
    fd = os.open(args.port, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
    try:
        tty.setraw(fd)
        termios.tcflush(fd, termios.TCIOFLUSH)
        generation, slot = install(lambda data: transfer(fd, data), image)
    except (OSError, KeyboardInterrupt) as exc:
        raise SystemExit(f"Unconfirmed ({exc}). Park again and use --status before retrying.") from exc
    finally:
        os.close(fd)
    print(f"Verified slot {'AB'[slot]} generation {generation}")


if __name__ == "__main__":
    main()
