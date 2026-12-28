"""Small fixed-address Linux test peer for a raw PTY. No kernel /dev/ppp required."""
import struct

from sim.network.packets import CLIENT, SERVER, Uplink, require

LCP, IPCP, IP = 0xc021, 0x8021, 0x21


def fcs(data):
    crc = 65535
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = (crc >> 1) ^ (0x8408 if crc & 1 else 0)
    return crc ^ 65535


def frame(proto, payload):
    raw = b"\xff\x03" + struct.pack("!H", proto) + payload
    wire = bytearray(b"\x7e")
    for byte in raw + struct.pack("<H", fcs(raw)):
        if byte < 32 or byte in (125, 126):
            wire.extend((125, byte ^ 32))
        else:
            wire.append(byte)
    wire.append(126)
    return bytes(wire)


def control(proto, code, ident, options):
    return frame(proto, struct.pack("!BBH", code, ident, 4+len(options))+options)


class LinuxPeer:
    """One trusted guest with fixed IPv4 addresses and no header compression."""
    def __init__(self):
        self.lab = Uplink(CLIENT)
        self.data = bytearray()
        self.escaped = False
        self.requests = {LCP: b"", IPCP: b"\x03\x06"+SERVER}
        self.acked = set()
        self.accepted = set()

    def feed(self, chunk):
        out = bytearray()
        for byte in chunk:
            if byte == 126:
                raw = bytes(self.data)
                self.data.clear()
                if len(raw) >= 6 and not self.escaped and fcs(raw) == 0x0f47:
                    require(raw[:2] == b"\xff\x03", "unexpected header compression")
                    out += self.handle(int.from_bytes(raw[2:4], "big"), raw[4:-2])
                self.escaped = False
            elif self.escaped:
                self.data.append(byte ^ 32)
                self.escaped = False
            elif byte == 125:
                self.escaped = True
            else:
                self.data.append(byte)
            require(len(self.data) <= 1506, "oversize frame")
        return out

    def handle(self, proto, payload):
        if proto == IP:
            require(self.acked == self.accepted == {LCP, IPCP}, "IP before negotiation")
            reply = self.lab.reply(payload)
            return frame(IP, reply) if reply else b""
        require(proto in self.requests and len(payload) >= 4, "unexpected protocol")
        code, ident, length = struct.unpack_from("!BBH", payload)
        require(4 <= length <= len(payload), "control length")
        info = payload[4:length]
        if code == 1:
            reject = bytearray()
            pos = 0
            while pos < len(info):
                require(pos+2 <= len(info), "truncated option")
                size = info[pos+1]
                require(2 <= size <= len(info)-pos, "option length")
                option = info[pos:pos+size]
                if not (proto == LCP and option[0] in (2, 5) and size == 6 or
                        proto == IPCP and option == b"\x03\x06"+CLIENT):
                    reject += option
                pos += size
            if reject:
                return control(proto, 4, ident, reject)
            self.accepted.add(proto)
            answer = control(proto, 2, ident, info)
            if proto not in self.acked:
                answer += control(proto, 1, 42, self.requests[proto])
            return answer
        if code == 2:
            require(ident == 42 and info == self.requests[proto], "wrong ACK")
            self.acked.add(proto)
        elif code == 9 and proto == LCP:
            return control(proto, 10, ident, bytes(4)+info[4:])
        elif code == 5:
            return control(proto, 6, ident, b"")
        else:
            raise ValueError(f"unhandled control {proto:04x} {code}")
        return b""
