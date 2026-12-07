"""The real pinned candidate (7796c08), from its own separate checkout.

Set CA_KIT_CANDIDATE to a clean checkout of the candidate commit (for example a ``git worktree``). Without it the
tests skip, unless CA_KIT_REQUIRE_CANDIDATE=1 (as in CI), when they fail. Optional CA_KIT_DB_SITE: the hash-locked
database driver tree. Investigations use the candidate's own developer example bundles at that commit.

INTERNAL VALIDATION — EXAMPLE, NOT HELD OUT. This checks the isolation boundary and the result format; it is not an
evaluation of the candidate.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from pk_fixtures import REPO, KitError  # sets the kit import path

import pk_candidate as C  # noqa: E402  (after pk_fixtures)
import pk_scoring as P  # noqa: E402

CANDIDATE = os.environ.get("CA_KIT_CANDIDATE")
REQUIRED = os.environ.get("CA_KIT_REQUIRE_CANDIDATE") == "1"
DB_SITE = os.environ.get("CA_KIT_DB_SITE") or None


@unittest.skipUnless(CANDIDATE or REQUIRED, "CA_KIT_CANDIDATE not set")
class RealCandidate(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not CANDIDATE:
            raise AssertionError("CA_KIT_REQUIRE_CANDIDATE=1 but CA_KIT_CANDIDATE is not set")
        cls.root = Path(CANDIDATE).resolve()
        cls.manifest = C.load_candidate_manifest()

    def test_manifest_matches_the_checkout(self):
        described = C.describe_candidate(self.root, sys.executable)
        self.assertEqual(described, self.manifest)

    def test_verifier_passes(self):
        try:
            report = C.verify_candidate(self.root, REPO, self.manifest, sys.executable, DB_SITE)
        except KitError as exc:
            problems = str(exc).split("candidate verification failed: ", 1)[-1].split("; ")
            dirty_only = all("toolkit checkout is not clean" in p for p in problems)
            if not dirty_only or os.environ.get("CA_KIT_REQUIRE_CLEAN") == "1":
                raise
            self.skipTest("toolkit checkout has uncommitted changes (CI runs this with CA_KIT_REQUIRE_CLEAN=1)")
        self.assertEqual(report["candidate_commit"], "7796c08af69be00c264e5a6f945af53eca03d76b")
        self.assertTrue(all(str(self.root) in m or Path(m).is_relative_to(self.root)
                            for m in C.probe_candidate(sys.executable, self.root)["modules"]))

    def test_candidate_runs_across_the_process_boundary(self):
        """An offline investigation by the candidate's own tool, then the adapter's T1 machine facts."""
        tmp = Path(tempfile.mkdtemp(prefix="ca-pk-real-"))
        self.addCleanup(shutil.rmtree, tmp, True)
        out = tmp / "res"
        argv = C.candidate_argv(sys.executable, self.root, "tools/create_investigation.py",
                                ["--offline", self.root / "examples/bundles/config-cause", "--out", out, "--json"])
        done = subprocess.run(argv, capture_output=True, env=C.candidate_env(), cwd=self.root, timeout=300)
        self.assertEqual(done.returncode, 0, done.stderr.decode("utf-8", "replace")[-500:])
        rows = json.loads(done.stdout)
        self.assertEqual(rows[0]["status"], "ok")
        docs = list(out.glob("*.offline.result.json"))
        self.assertEqual(len(docs), 1)
        result = P._json_no_dupes(docs[0].read_bytes(), "result")
        facts = P.citation_facts(result)
        self.assertEqual(facts["problems"], [])
        self.assertEqual(result["outcome"]["status"], "resolved")
        self.assertTrue(facts["confirmed_cause_cites"])
        self.assertEqual(C.tree_state(self.root)[2], [], "the candidate checkout must stay clean")

    def test_dirtying_the_real_checkout_is_detected_without_changing_it(self):
        bad = dict(self.manifest, candidate_tree="0" * 40)
        with self.assertRaisesRegex(KitError, "tree hash differs"):
            C.verify_candidate(self.root, REPO, bad, sys.executable)


if __name__ == "__main__":
    unittest.main()
