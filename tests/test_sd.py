"""SD register, CDC 1 and interrupted publication tests using the C firmware."""
import hashlib
from pathlib import Path
import tempfile
import unittest

from rom.mkimage import pack
from rom.sdcard import BLOCKS, LABEL, RECORDS, ROOT, SLOTS, provision, record, validate
from scripts.sd import frame, install, request
from sim.firmware import host_firmware
from sim.sd import Card

PAYLOAD = Path("build/review/monitor/payload.elf")


def sectors(image, slot=0, generation=1):
    return {0: LABEL, RECORDS[slot]: record(image, slot, generation),
            **{SLOTS[slot]+i//512: image[i:i+512] for i in range(0, len(image), 512)}}


class SDTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dev = host_firmware()
        cls.old = pack(PAYLOAD.read_bytes())
        cls.new = pack(PAYLOAD.read_bytes()+b"Step 17")
        cls.digest = hashlib.sha256(cls.new).digest()
        cls.n = len(cls.new)//512

    def setUp(self):
        self.card = Card({**sectors(self.old), ROOT: b"R"*512}, self.dev)
        self.r = self.card.reg
        self.send = self.card.exchange

    def begin(self, image=None):
        image = image or self.new
        self.card.park()
        _, token, generation, slot = request(self.send, "Q")
        self.assertEqual((generation, slot), (1, 0))
        self.assertEqual(request(self.send, "B", token, len(image)//512,
                                 hashlib.sha256(image).digest())[0], "NEXT")
        return token

    def data(self, token, image=None):
        image = image or self.new
        for n in range(len(image)//512):
            self.assertEqual(request(self.send, "D", token, n, image[512*n:512*n+512])[2], n+1)

    def discover(self):
        self.card.reset()
        self.card.park()
        return install(self.send)

    def test_format_and_provisioning(self):
        with tempfile.TemporaryDirectory() as work:
            path = Path(work)/"card.img"
            provision(path, self.old, bytes(BLOCKS*512))
            self.assertEqual(path.stat().st_size, 512*(ROOT+BLOCKS))
            with path.open("rb") as f:
                for n, data in sectors(self.old).items():
                    f.seek(n*512)
                    self.assertEqual(f.read(512), data)
            with self.assertRaises(FileExistsError):
                provision(path, self.old, bytes(BLOCKS*512))
        for bad in (self.old[:-1], self.old+b"\0"*512, b"X"+self.old[1:], self.new[:-1]+b"x"):
            with self.assertRaises(ValueError):
                validate(bad)

    def test_no_grant_and_exclusive_mount(self):
        for state in (0, 3):
            self.r(0x69, state)
            self.assertRaisesRegex(OSError, "BUSY", install, self.send, self.new)
            self.assertEqual(self.r(0x6a), state)
        self.r(0x69, 1)
        self.assertEqual(self.r(0x6a), 3)
        self.assertEqual(self.send(b"RESET 68030\n"), b"busy\r\n")
        self.assertEqual(self.dev.pulses(), 0)
        self.assertEqual(self.card.writes, [])

    def test_conflicts_and_release(self):
        token = self.begin()
        self.assertEqual(self.r(0x6a), 2)
        generation = self.r(0x6b)
        for reg, value in ((0x60, 1), (0x60, 2), (0x60, 3), (0x63, 23), (0x63, None),
                           (0x68, 1), (0x69, 3), (0x67, 55)):
            self.r(reg, value)
            self.assertEqual((self.r(0x61), self.r(0x62)), (12, 6))
        for command in (b"RESET 68030\n", b"FLASH 68030\n"):
            self.assertEqual(self.send(command), b"busy\r\n")
        self.r(3, 0xaa)
        self.assertEqual(self.r(3), 0xaa)
        self.assertEqual(request(self.send, "X", token)[0], "CANCEL")
        self.assertEqual(self.r(0x6a), 0)
        self.assertNotEqual(self.r(0x6b), generation)
        self.assertEqual(self.r(0x67), 0)
        self.assertEqual(self.dev.pulses(), 0)
        self.assertEqual(self.discover(), (1, 0))

    def test_busy_unread_partial_and_overflow(self):
        self.r(0x60, 1)
        self.r(0x69, 1)
        self.assertEqual(self.r(0x6a), 0)
        self.card.poll()
        self.r(0x61, 6)
        self.r(0x69, 1)
        self.assertEqual(self.r(0x6a), 0)
        self.r(0x68, 1)
        self.r(0x63, 1)
        self.r(0x69, 1)
        self.assertEqual(self.r(0x6a), 0)
        for _ in range(512):
            self.r(0x63, 0)
        self.assertEqual(self.r(0x62), 5)
        self.r(0x60, 2)
        self.assertEqual(self.r(0x61), 12)
        self.assertEqual(self.card.writes, [])

    def test_mounted_writes_and_bounds(self):
        self.r(0x60, 1)
        self.card.poll()
        self.assertEqual(bytes(self.r(0x63) for _ in range(512)), LABEL)
        self.r(0x68, 1)
        self.r(0x69, 3)
        for lba in (0, RECORDS[1], SLOTS[1], ROOT-1, ROOT, ROOT+BLOCKS-1, ROOT+BLOCKS):
            self.r(0x68, 1)
            for i, b in enumerate(lba.to_bytes(4, "big")):
                self.r(0x64+i, b)
            for _ in range(512):
                self.r(0x63, 0x55)
            self.r(0x60, 2)
            self.assertEqual(self.r(0x61), 9)
            self.r(0x68, 1)
            self.card.poll()
            self.assertEqual(self.r(0x62), 0 if ROOT <= lba < ROOT+BLOCKS else 2)
        self.assertEqual(self.card.writes, [ROOT, ROOT+BLOCKS-1])
        self.assertEqual(self.card.data[ROOT], b"U"*512)
        self.r(0x60, 3)
        self.card.poll()
        self.assertEqual(self.r(0x61), 10)
        self.assertEqual(self.dev.flush_count(), 3)
        self.dev.media(0)
        self.dev.media(1)
        self.card.poll()
        self.card.poll()
        self.r(0x60, 1)
        self.card.poll()
        self.assertEqual(self.r(0x62), 7)

    def test_order_crc_duplicates_and_commit(self):
        t = self.begin()
        self.assertIn(b"FRAME", self.send(b"SD"+b"1"*1200+b"RESET 68030\n"))
        self.assertEqual(self.dev.pulses(), 0)
        bad = frame("D", t, 0, self.new[:512])
        self.assertIn(b"CRC", self.send(bad[:-4]+b"123\n" if bad[-4:-1] != b"123" else bad[:-4]+b"456\n"))
        self.assertRaisesRegex(OSError, "SESSION", request, self.send, "C", t+1, self.n, self.digest)
        self.assertRaisesRegex(OSError, "ORDER", request, self.send, "C", t, self.n, self.digest)
        self.assertRaisesRegex(OSError, "ORDER", request, self.send, "D", t, 1, self.new[:512])
        self.assertIn(b"NEXT", self.send(bad))
        self.data(t)
        self.assertEqual(self.card.writes.count(SLOTS[1]), 1)
        self.assertEqual(request(self.send, "Q")[2], self.n)
        self.assertEqual(request(self.send, "V", t, self.n)[0], "VERIFIED")
        self.assertEqual(self.card.reads[-self.n:], list(range(SLOTS[1], SLOTS[1]+self.n)))
        self.assertEqual(self.card.data[RECORDS[1]], bytes(512))
        self.assertEqual(request(self.send, "C", t, self.n, self.digest)[0], "COMMITTED")
        self.assertEqual(self.card.data[ROOT], b"R"*512)
        self.assertEqual(self.card.data[RECORDS[1]], record(self.new, 1, 2))
        self.assertEqual(self.discover(), (2, 1))
        self.card.park()
        self.assertEqual(install(self.send, self.old), (3, 0))

    def test_host_retries_only_lost_data_ack(self):
        lost = set()

        def drop(line):
            reply = self.send(line)
            for status in (b"SD NEXT", b"SD COMMITTED"):
                if status not in lost and reply.startswith(status) and line[:4] in (b"SD44", b"SD43"):
                    lost.add(status)
                    raise TimeoutError
            return reply

        self.card.park()
        self.assertRaises(TimeoutError, install, drop, self.new)
        self.assertEqual(len(lost), 2)
        self.assertEqual(self.card.writes, [RECORDS[1], *range(SLOTS[1], SLOTS[1]+self.n), RECORDS[1]])
        self.assertEqual(self.discover(), (2, 1))

    def test_duplicate_with_different_bytes_aborts(self):
        t = self.begin()
        request(self.send, "D", t, 0, self.new[:512])
        self.assertRaisesRegex(OSError, "FAILED", request, self.send, "D", t, 0, bytes(512))
        self.assertEqual(self.discover(), (1, 0))

    def test_unconfirmed_commit_requires_rediscovery(self):
        # The fixture stores a sector before the busy and CMD13 phases.
        # Failure after that point can leave a valid new record on card.
        for mode, expected in ((3, (1, 0)), (5, (1, 0)), (6, (2, 1)), (7, (2, 1))):
            self.card.data = sectors(self.old)
            t = self.begin()
            self.data(t)
            request(self.send, "V", t, self.n)
            self.dev.media(mode)
            self.assertRaisesRegex(OSError, "FAILED", request, self.send, "C", t, self.n, self.digest)
            self.assertEqual(self.r(0x6a), 0)
            if mode in (5, 6, 7):
                self.dev.media(1)
                self.r(0x60, 1)
                self.card.poll()
                self.assertEqual(self.r(0x62), 7)
            self.assertEqual(self.discover(), expected)

    def test_publication_readback_and_verification_flush(self):
        def damage(op, lba, block):
            if op == "read" and lba == RECORDS[1] and lba in self.card.writes:
                return b"!" + block[1:]
            return block

        self.card.callback = damage
        self.card.park()
        self.assertRaisesRegex(OSError, "FAILED", install, self.send, self.new)
        self.assertEqual(self.card.writes, [RECORDS[1]])
        self.assertEqual(self.discover(), (1, 0))
        token = self.begin()
        self.data(token)
        self.dev.media(7)
        self.assertRaisesRegex(OSError, "FAILED", request, self.send, "V", token, self.n)
        self.assertEqual(self.discover(), (1, 0))
        token = self.begin()
        self.data(token)
        request(self.send, "V", token, self.n)
        self.card.callback = damage
        self.assertRaisesRegex(OSError, "FAILED", request, self.send, "C", token, self.n, self.digest)
        self.assertEqual(self.discover(), (2, 1))

    def test_disconnect_inside_spi_operation(self):
        def disconnect(op, lba, block):
            if op == "write" and lba == SLOTS[1]:
                self.dev.usb(1)
                self.dev.pump_serial()
            return block

        token = self.begin()
        self.card.callback = disconnect
        self.assertEqual(self.send(frame("D", token, 0, self.new[:512])), b"")
        self.assertEqual(self.r(0x6a), 0)
        self.assertEqual(self.discover(), (1, 0))

    def test_interrupted_publication(self):
        # Reboot on every sector boundary and after a torn prefix of
        # each write, including invalidation and final publication.
        snapshots = []
        def capture(op, lba, block):
            if op == "write":
                before = self.card.data.copy()
                old = before.get(lba, bytes(512))
                for n in (0, 1, 32, 256, 511):
                    snapshots.append({**before, lba: block[:n]+old[n:]})
            return block
        self.card.callback = capture
        self.card.park()
        self.assertEqual(install(self.send, self.new), (2, 1))
        self.assertEqual(len(snapshots), (self.n+2)*5)
        for state in snapshots:
            self.card.data = state
            self.assertEqual(self.discover(), (1, 0))
            self.assertEqual(self.card.data[ROOT], b"R"*512)
        self.assertEqual(self.dev.pulses(), 0)

    def test_disconnect_timeout_removal_and_stale_session(self):
        for event in ("disconnect", "timeout", "remove"):
            token = self.begin()
            self.data(token)
            request(self.send, "V", token, self.n)
            if event == "disconnect":
                self.dev.usb(1)
                self.dev.pump_serial()
            elif event == "timeout":
                self.dev.advance(60000001)
            else:
                self.dev.media(0)
            self.card.poll()
            self.assertEqual(self.r(0x6a), 0)
            self.assertEqual(self.discover(), (1, 0))
            self.card.park()
            self.assertRaisesRegex(OSError, "SESSION", request, self.send, "C", token, self.n, self.digest)
            self.card.reset()

    def test_readback_and_spi_failures(self):
        for mode in (3, 5, 6, 7):
            token = self.begin()
            self.dev.media(mode)
            if mode == 3:
                self.data(token)
                self.assertRaisesRegex(OSError, "FAILED", request, self.send, "V", token, self.n)
            else:
                self.assertRaisesRegex(OSError, "FAILED", request, self.send, "D", token, 0, self.new[:512])
            self.assertEqual(self.discover(), (1, 0))
        t = self.begin()
        self.data(t)
        self.card.data[SLOTS[1]+2] = bytes(512)
        self.assertRaisesRegex(OSError, "FAILED", request, self.send, "V", t, self.n)
        self.assertEqual(self.discover(), (1, 0))

    def test_bad_elf_and_padding_with_matching_digest(self):
        for bad in (self.new[:-1]+b"x", self.new[:512]+b"X"+self.new[513:],
                    self.new[:8]+bytes(4)+self.new[12:]):
            t = self.begin(bad)
            self.data(t, bad)
            self.assertRaisesRegex(OSError, "FAILED", request, self.send, "V", t, self.n)
            self.assertEqual(self.discover(), (1, 0))

    def test_corrupt_newest_protects_older_slot(self):
        self.card.data.update(sectors(self.new, 1, 2))
        self.card.data[SLOTS[1]] = bytes(512)
        self.assertEqual(self.discover(), (1, 0))
        self.begin()
        self.assertEqual(self.card.writes, [RECORDS[1]])

    def test_legacy_capacity_and_no_media(self):
        for capacity, label in ((1024, LABEL), (ROOT+BLOCKS, self.old[:512]),
                                (ROOT+BLOCKS, bytes(512))):
            card = Card({0: label}, self.dev, capacity)
            card.park()
            self.assertRaisesRegex(OSError, "FAILED", install, card.exchange, self.old)
            self.assertFalse(card.writes)
        self.dev.media(0)
        card.reg(0x69, 1)
        self.assertIn(b"ABSENT", card.exchange(frame("Q")))
