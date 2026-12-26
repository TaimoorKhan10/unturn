import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from demo import CLI


class Turns(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        self.env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
        self.git("init", "-q")
        self.git("config", "core.autocrlf", "false")
        self.a = self.root / "file name.txt"
        self.b = self.root / "src" / "two"
        self.b.parent.mkdir()
        self.a.write_bytes(b"1\n2\n3\n4\n5\n")
        self.b.write_bytes(b"stable\n")
        self.git("add", ".")
        self.paths = [self.a.name, "src/two"]

    def git(self, *args, data=None):
        return subprocess.check_output(["git", *args], input=data, cwd=self.root, env=self.env)

    def cli(self, *args, fail=False):
        p = subprocess.run([sys.executable, CLI, *args], cwd=self.root, env=self.env,
                           capture_output=True)
        if fail:
            self.assertNotEqual(p.returncode, 0)
            self.assertFalse(p.stdout)
        else:
            self.assertEqual(p.returncode, 0, p.stderr)
        return p.stdout

    def turn(self):
        self.cli("before", "t", *self.paths)
        self.a.write_bytes(b"new\n2\n3\n4\n5\n")
        self.b.write_bytes(b"changed\n")
        self.cli("after", "t")

    def test_later_edits_and_dirty_baseline(self):
        index = self.git("ls-files", "-s")
        self.a.write_bytes(b"mine\n2\n3\n4\n5\n")
        self.turn()
        current = b"new\n2\n3\n4\nlater\n"
        self.a.write_bytes(current)
        patch = self.cli("undo", "t")
        self.assertEqual(self.a.read_bytes(), current)
        self.git("apply", "-", data=patch)
        self.assertEqual(self.a.read_bytes(), b"mine\n2\n3\n4\nlater\n")
        self.assertEqual(self.b.read_bytes(), b"stable\n")
        self.assertEqual(self.git("ls-files", "-s"), index)
        self.assertEqual(self.cli("undo", "t"), b"")

    def test_conflict_prevents_partial_output(self):
        self.turn()
        self.b.write_bytes(b"conflict\n")
        self.cli("undo", "t", "-o", "bad.patch", fail=True)
        self.assertFalse((self.root / "bad.patch").exists())
        self.cli("undo", "t", fail=True)
        self.assertTrue(self.a.read_bytes().startswith(b"new"))
        self.assertEqual(self.b.read_bytes(), b"conflict\n")

    def test_selected_path(self):
        self.turn()
        self.cli("undo", "t", "missing", fail=True)
        self.git("apply", "-", data=self.cli("undo", "t", "src/two"))
        self.assertTrue(self.a.read_bytes().startswith(b"new"))
        self.assertEqual(self.b.read_bytes(), b"stable\n")

    def test_exact_bytes(self):
        for i, baseline in enumerate([b"", b"last", b"a\r\nb\r\n", "café\n".encode()]):
            self.a.write_bytes(baseline)
            self.cli("before", str(i), self.a.name)
            self.a.write_bytes(b"other\n" if i != 1 else b"")
            self.cli("after", str(i))
            self.git("apply", "-", data=self.cli("undo", str(i)))
            self.assertEqual(self.a.read_bytes(), baseline)

    def test_no_clobber(self):
        self.turn()
        self.cli("before", "t", self.a.name, fail=True)
        self.cli("after", "t", fail=True)
        self.cli("undo", "t", "-o", "src/two", fail=True)
        self.assertEqual(self.b.read_bytes(), b"changed\n")

    def test_missing_file(self):
        self.turn()
        self.a.unlink()
        self.cli("undo", "t", fail=True)
        self.assertFalse(self.a.exists())

    def test_untracked_invalid_and_large(self):
        (self.root / "other").touch()
        for path in ("other", "../outside", ".git/config", "src/../src/two"):
            self.cli("before", "t", path, fail=True)
        for data in (b"\0", b"\xff", b"a" * (2**21 + 1)):
            self.a.write_bytes(data)
            self.cli("before", "t", self.a.name, fail=True)
        self.cli("before", "../x", self.a.name, fail=True)

    @unittest.skipIf(os.name == "nt", "symlink privileges vary on Windows")
    def test_symlink_after_snapshot(self):
        self.turn()
        self.a.unlink()
        self.a.symlink_to(self.b)
        self.cli("undo", "t", fail=True)

    def test_unchanged_interval(self):
        self.cli("before", "t", *self.paths)
        self.cli("after", "t")
        self.a.write_bytes(b"post\n")
        self.assertEqual(self.cli("undo", "t"), b"")


if __name__ == "__main__":
    unittest.main()
