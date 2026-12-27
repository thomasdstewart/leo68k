"""Exercise the pinning workflow offline, even when no NetBSD tree is installed."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from netbsd import probe, source


class SourceTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        # Do not let an enclosing commit's Git index or hooks enter the fixture.
        env = patch.dict(os.environ, {"HOME": tmp.name, "GIT_CONFIG_NOSYSTEM": "1"})
        env.start()
        self.addCleanup(env.stop)
        for key in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_OBJECT_DIRECTORY",
                    "GIT_CONFIG_GLOBAL", "GIT_COMMON_DIR", "XDG_CONFIG_HOME"):
            os.environ.pop(key, None)
        self.tree = Path(tmp.name) / "baseline"
        self.origin = Path(tmp.name) / "origin"
        self.origin.mkdir()
        source.git(self.origin, "init", "-q")
        self.first = self.commit("first")
        self.second = self.commit("second")

    def commit(self, value):
        (self.origin / "file").write_text(value)
        source.git(self.origin, "add", "file")
        source.git(self.origin, "-c", "user.name=Test", "-c", "user.email=test@example.org",
                   "-c", "commit.gpgSign=false", "commit", "-qm", value)
        return source.git(self.origin, "rev-parse", "HEAD")

    def test_exact_commit_and_offline_reuse(self):
        source.prepare(self.tree, self.first, True, self.origin)
        self.assertEqual((self.tree / "file").read_text(), "first")
        self.assertEqual(source.git(self.tree, "rev-parse", "--is-shallow-repository"), "true")
        source.prepare(self.tree, self.first)
        with self.assertRaisesRegex(ValueError, "not the pinned"):
            source.prepare(self.tree, self.second, True, self.origin)
        self.assertEqual(source.git(self.tree, "rev-parse", "HEAD"), self.first)

    def test_never_overwrite_local_work(self):
        source.prepare(self.tree, self.first, True, self.origin)
        for name in ("extra", "file"):
            path = self.tree / name
            path.write_text("local")
            with self.assertRaisesRegex(ValueError, "Local changes"):
                source.prepare(self.tree, self.first, True, self.origin)
            self.assertEqual(path.read_text(), "local")
            path.unlink()

    def test_pin_and_missing_source(self):
        self.assertRegex(source.PIN.read_text().strip(), r"^[0-9a-f]{40}$")
        with self.assertRaisesRegex(ValueError, "full NetBSD"):
            source.prepare(self.tree, "trunk", True, self.origin)
        with self.assertRaisesRegex(ValueError, "Source missing"):
            source.prepare(self.tree, self.first)
        self.assertFalse(self.tree.exists())


class ProbeTests(unittest.TestCase):
    def test_emulator_control(self):
        probe.run(probe.CONTROL)
        with self.assertRaisesRegex(RuntimeError, "expected readback"):
            probe.run(bytes.fromhex("4e71"))  # A skipped operation must fail too.
