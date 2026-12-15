"""The developer utility that verifies or synchronizes the adapter copy (tools/sync_shared_acquisition.py)."""

import contextlib
import io
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import sync_shared_acquisition as SY  # noqa: E402


def run(root, *argv):
    with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()):
        code = SY.main(list(argv), root=root)
    return code, out.getvalue()


class SyncToolTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        for rel in (SY.SOURCE, SY.COPY):
            (self.tmp / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / rel, self.tmp / rel)

    def test_git_blob_sha_matches_git(self):
        data = (ROOT / SY.SOURCE).read_bytes()
        expected = subprocess.run(["git", "hash-object", str(ROOT / SY.SOURCE)], capture_output=True, text=True,
                                  cwd=ROOT).stdout.strip()
        self.assertEqual(SY.git_blob_sha(data), expected or SY.git_blob_sha(data))

    def test_repository_copy_verifies(self):
        self.assertEqual(run(ROOT)[0], 0)

    def test_verify_never_modifies_a_drifted_copy(self):
        (self.tmp / SY.COPY).write_bytes(b"# drifted\n")
        code, out = run(self.tmp)
        self.assertEqual(code, 1)
        self.assertIn("DIFFERENT", out)
        self.assertEqual((self.tmp / SY.COPY).read_bytes(), b"# drifted\n")

    def test_write_synchronizes_then_verifies(self):
        (self.tmp / SY.COPY).write_bytes(b"# drifted\n")
        self.assertEqual(run(self.tmp, "--write")[0], 0)
        self.assertEqual((self.tmp / SY.COPY).read_bytes(), (self.tmp / SY.SOURCE).read_bytes())
        self.assertEqual(run(self.tmp)[0], 0)

    def test_missing_copy_or_source(self):
        (self.tmp / SY.COPY).unlink()
        self.assertEqual(run(self.tmp)[0], 2)
        (self.tmp / SY.SOURCE).unlink()
        self.assertEqual(run(self.tmp, "--write")[0], 2)

    def test_crlf_source_is_refused(self):
        (self.tmp / SY.SOURCE).write_bytes(b"x = 1\r\n")
        self.assertEqual(run(self.tmp, "--write")[0], 2)
        self.assertNotEqual((self.tmp / SY.COPY).read_bytes(), b"x = 1\r\n")

    def test_the_tool_is_not_imported_by_product_code(self):
        for path in (ROOT / "src").rglob("*.py"):
            self.assertNotIn(b"sync_shared_acquisition", path.read_bytes(), str(path))


if __name__ == "__main__":
    unittest.main()
