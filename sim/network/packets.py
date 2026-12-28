"""IPv4-only lab uplink. No host routing, external DNS or live radio."""
from socket import inet_aton
import struct

CLIENT, SERVER = map(inet_aton, ("10.68.0.2", "10.68.0.1"))
STATION = inet_aton("192.0.2.2")
DNS = inet_aton("1.1.1.1")
ECHO = inet_aton("198.51.100.7")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def checksum(data):
    if len(data) % 2:
        data += b"\0"
    total = sum(v for v, in struct.iter_unpack("!H", data))
    while total >> 16:
        total = (total & 65535) + (total >> 16)
    return 65535 - total


def packet(src, dst, sport, dport, payload):
    udp = struct.pack("!HHHH", sport, dport, 8+len(payload), 0) + payload
    pseudo = src+dst+struct.pack("!HH", 17, len(udp))
    udp = udp[:6]+struct.pack("!H", checksum(pseudo+udp) or 65535)+udp[8:]
    ip = struct.pack("!BBHHHBBH4s4s", 0x45, 0, len(udp)+20, 1, 0, 64, 17, 0, src, dst)
    return ip[:10]+struct.pack("!H", checksum(ip))+ip[12:]+udp


class Uplink:
    def __init__(self, source):
        self.source = source
        self.dns = self.echo = 0

    def reply(self, ip):
        require(len(ip) >= 28 and ip[0] == 0x45 and ip[9] == 17, "expected IPv4 UDP")
        require(checksum(ip[:20]) == 0 and int.from_bytes(ip[2:4], "big") == len(ip),
                "bad IP length or checksum")
        src, dst = ip[12:16], ip[16:20]
        require(src == self.source, f"wrong source {src!r}")
        sport, port, length, crc = struct.unpack_from("!HHHH", ip, 20)
        pseudo = src+dst+struct.pack("!HH", 17, length)
        require(length+20 == len(ip) and crc and not checksum(pseudo+ip[20:]), "bad UDP checksum")
        data = ip[28:]
        if (dst, port) == (DNS, 53):
            question = b"\x04echo\x04test\x00\x00\x01\x00\x01"
            require(data[12:].startswith(question) and data[4:6] == b"\x00\x01", "unexpected DNS")
            self.dns += 1
            data = (data[:2]+struct.pack("!HHHHH", 0x8180, 1, 1, 0, 0)+question+
                    struct.pack("!HHHIH", 0xc00c, 1, 1, 0, 4)+ECHO)
        else:
            require((dst, port, data) == (ECHO, 7007, bytes(range(256))), "unexpected UDP")
            self.echo += 1
            if self.echo == 1:
                return None
        return packet(dst, src, port, sport, data)
