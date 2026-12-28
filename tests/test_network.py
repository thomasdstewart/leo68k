"""Offline checks for Step 18. The two guest boots are explicit Make targets."""
import struct
import unittest

from netbsd.pppd import guard_closed_tty
from sim.network.linux import IP, IPCP, LCP, LinuxPeer, control, fcs, frame
from sim.network.packets import CLIENT, SERVER, DNS, ECHO, STATION, Uplink, checksum, packet

ECHO_DATA = bytes(range(256))


class NetworkTests(unittest.TestCase):
    def test_ppp_fcs_and_escaping(self):
        self.assertEqual(fcs(b"123456789"), 0x906e)
        msg = frame(IP, ECHO_DATA)
        self.assertEqual(msg.count(b"\x7e"), 2)
        for special in (0x00, 0x11, 0x13, 0x7d, 0x7e):
            self.assertIn(bytes((125, special ^ 32)), msg)
        self.assertFalse(any(c < 32 for c in msg))

    def test_corrupt_frame_then_bytewise_recovery(self):
        peer = LinuxPeer()
        good = control(LCP, 1, 23, b"")
        bad = bytearray(good)
        bad[-2] ^= 1
        self.assertFalse(peer.feed(bad))
        self.assertFalse(peer.accepted)
        out = b"".join(peer.feed(bytes([b])) for b in good)
        self.assertEqual(out, control(LCP, 2, 23, b"")+control(LCP, 1, 42, b""))

    def test_options_and_control_lengths(self):
        peer = LinuxPeer()
        for proto, option in ((LCP, b"\x07\x02"), (IPCP, b"\x03\x06"+ECHO)):
            self.assertEqual(peer.feed(control(proto, 1, 7, option)), control(proto, 4, 7, option))
        self.assertFalse(peer.accepted)
        for payload in (b"", b"\x01\x00\x00\x03", b"\x01\x00\x00\x06\x01\x00"):
            with self.assertRaises(ValueError):
                peer.feed(frame(LCP, payload))
        with self.assertRaisesRegex(ValueError, "oversize"):
            peer.feed(b"A"*1507)

    def test_link_must_negotiate_both_directions(self):
        peer = LinuxPeer()
        udp = packet(CLIENT, ECHO, 12345, 7007, ECHO_DATA)
        for proto, mine, theirs in ((LCP, b"", b""), (IPCP, b"\x03\x06"+CLIENT, b"\x03\x06"+SERVER)):
            peer.feed(control(proto, 1, 7, mine))
            with self.assertRaisesRegex(ValueError, "before negotiation"):
                peer.feed(frame(IP, udp))
            peer.feed(control(proto, 2, 42, theirs))
        self.assertFalse(peer.feed(frame(IP, udp)))
        self.assertEqual(peer.feed(frame(IP, udp)), frame(IP, packet(ECHO, CLIENT, 7007, 12345, ECHO_DATA)))

    def test_napt_loss_and_checksums(self):
        lab = Uplink(STATION)
        with self.assertRaisesRegex(ValueError, "wrong source"):
            lab.reply(packet(CLIENT, ECHO, 12345, 7007, ECHO_DATA))
        data = packet(STATION, ECHO, 12345, 7007, ECHO_DATA)
        for index in (8, 24, 57):
            bad = bytearray(data)
            bad[index] ^= 1
            with self.assertRaisesRegex(ValueError, "checksum"):
                lab.reply(bad)
        self.assertIsNone(lab.reply(data))
        self.assertEqual(lab.reply(data), packet(ECHO, STATION, 7007, 12345, ECHO_DATA))
        self.assertEqual(lab.echo, 2)

    def test_only_local_fixture_dns(self):
        lab = Uplink(STATION)
        query = struct.pack("!6H", 0x8241, 256, 1, 0, 0, 0)+b"\x04echo\x04test\0\0\1\0\1"
        pkt = packet(STATION, DNS, 54321, 53, query)
        self.assertEqual(checksum(pkt[:20]), 0)
        answer = lab.reply(pkt)
        self.assertEqual(answer[28:32], bytes.fromhex("8241 8180"))
        self.assertEqual(answer[-4:], ECHO)
        with self.assertRaises(ValueError):
            lab.reply(packet(STATION, DNS, 54321, 53, query.replace(b"echo", b"else")))

    def test_timeout_guard_requires_exactly_one_match(self):
        original = "handle_events();\n\t    get_input();"
        self.assertIn("if (phase != PHASE_DEAD)", guard_closed_tty(original))
        for changed in ("", original * 2):
            with self.assertRaises(ValueError):
                guard_closed_tty(changed)
