"""Cold-boot real NetBSD pppd on a separate Linux PTY with an isolated uplink."""
import argparse
from contextlib import ExitStack
from hashlib import sha256
import os
import re
import select
import socket
import subprocess
import time
import tty

from sim.network.build import OUT, PEER
from sim.network.linux import LinuxPeer
from sim.network.packets import require, STATION, Uplink
from sim.shell.boot import ROM
from sim.shell.build import EMULATOR, PIN


def session(radio):
    mode = "uart" if radio else "usb"
    cpu = OUT/(mode+".cpu")
    with ExitStack() as stack:
        log = stack.enter_context((OUT/(mode+".log")).open("wb", buffering=0))
        errors = stack.enter_context(cpu.open("wb"))
        master, slave = os.openpty()
        tty.setraw(slave)
        stack.callback(os.close, master)
        stack.callback(os.close, slave)

        def start(args, **kw):
            child = stack.enter_context(subprocess.Popen(args, stderr=errors, bufsize=0, **kw))
            stack.callback(child.kill)
            return child

        if radio:
            uplink, end = socket.socketpair(socket.AF_UNIX, socket.SOCK_DGRAM)
            stack.enter_context(uplink)
            stack.enter_context(end)
            peer = start([PEER, str(end.fileno())], stdin=slave, stdout=slave,
                         pass_fds=(end.fileno(),))
            lab = Uplink(STATION)
            channel = uplink
        else:
            peer = LinuxPeer()
            lab = peer.lab
            channel = slave
        guest = start([EMULATOR, ROM, OUT/"sd.img", "--serial-fd", str(master)],
                      stdin=subprocess.PIPE, stdout=subprocess.PIPE, pass_fds=(master,))
        text = bytearray()

        def wait(target, timeout=120):
            deadline = time.monotonic()+timeout
            while target not in text:
                require(time.monotonic() < deadline, f"timeout waiting for {target!r}, see {log.name}")
                if radio:
                    require(peer.poll() is None, f"PPP peer failed, see {cpu}")
                for fd in select.select([guest.stdout, channel], [], [], 0.1)[0]:
                    if fd == guest.stdout:
                        data = os.read(fd.fileno(), 4096)
                        require(data, f"guest exit, see {cpu}")
                        text.extend(data)
                        log.write(data)
                        require(len(text) < 1024*1024 and b"panic:" not in text and b"Bad file descriptor" not in text, "guest failure")
                    elif radio:
                        pkt = uplink.recv(1600)
                        if len(pkt) == 1:
                            text.extend(b"online" if pkt[0] else b"offline")
                        else:
                            reply = lab.reply(pkt)
                            if reply:
                                uplink.sendall(reply)
                    else:
                        reply = peer.feed(os.read(slave, 4096))
                        if reply:
                            require(os.write(slave, reply) == len(reply), "short PTY write")
            del text[:text.index(target)+len(target)]

        def check_link(attempt):
            wait(b"local  IP address 10.68.0.2")
            wait(b"remote IP address 10.68.0.1")
            guest.stdin.write(b"echo $((6*7)) && netcheck && echo PASS\r")
            wait(b"\n42\r\n")
            wait(b"DNS 198.51.100.7")
            wait(f"UDP 256 bytes OK attempt {attempt}".encode())
            wait(b"\nPASS\r\n")
            wait(b"leo# ")

        wait(b"leo# ", 300)
        guest.stdin.write(b"pppd &\r")
        wait(b"Connect: ppp0 <--> /dev/ttyN0")
        check_link(2)
        if radio:
            uplink.sendall(b"\0")
            wait(b"offline")
            wait(b"Connection terminated")
            guest.stdin.write(b"echo $((20+3))\r")
            wait(b"\n23\r\n")
            uplink.sendall(b"\1")
            wait(b"online")
            check_link(1)
        require(lab.dns >= 1+radio and lab.echo == 2+radio, "wrong DNS or echo count")
        guest.stdin.close()
        require(guest.wait(timeout=20) == 0, "guest handoff or memory check")
    stats = cpu.read_text()
    require(re.search(r"network tx=[1-9]\d* rx=[1-9]\d*", stats) and "writes=0" in stats,
            "missing separate TTY counters or unexpected SD writes")
    return f"{mode} DNS={lab.dns} echo={lab.echo} dropped=1 reconnect={int(radio)}\n"+stats


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--usb-only", action="store_true")
    args = parser.parse_args()
    report = OUT/("usb.txt" if args.usb_only else "boot.txt")
    report.unlink(missing_ok=True)
    subprocess.run(["sha256sum", "-c", "SHA256SUMS"], cwd=OUT, check=True)
    result = (f"Hatari {PIN}\n{sha256(ROM.read_bytes()).hexdigest()}  monitor.bin\n" +
              (OUT/"SHA256SUMS").read_text() + session(False))
    if not args.usb_only:
        result += session(True)
    report.write_text(result)
    print(result, end="")


if __name__ == "__main__":
    main()
