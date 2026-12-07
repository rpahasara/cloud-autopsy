"""The independent-mode lock (protocol section 11.5, D12).

Independent sealing, execution, truth release and scoring are refused while D9 (trusted database provisioning)
and S2 (specialist acceptance) are unresolved, even with a gate that is not synthetic test material. Internal
validation stays available. No environment variable or command-line option lifts the lock.
"""

import os
import re
import subprocess
import sys
import unittest
from unittest import mock

from pk_fixtures import CANDIDATE_MANIFEST, KIT, TOOLKIT_MANIFEST, ExampleSession, K, KitError, P, S, X

from pk_common import HELD_OUT_LABEL, digest

LOCKED = "independent mode is locked"
# A gate dictionary shaped as if real, authentic appointments had passed. It is never written to disk and is not
# an appointment: it only shows that a passed gate alone does not unlock independent mode.
NOT_TEST_GATE = {"test_only": False, "appointments_sha256": "3" * 64, "anchor_auth": None}
# pk_custody never touches the process environment, so nothing there can reach the lock.
ENVIRONMENT_ACCESS = (r"\bos\.environ\b", r"\bgetenv\b", r"^import os\b", r"^from os\b")


def held_out_commitments():
    out = []
    for group, count in S.COMPOSITION.items():
        for i in range(count):
            out.append({"commitment_version": S.COMMITMENT_VERSION, "family_id": f"LOCK-{group}-{i}",
                        "scheme": "x", "spec_commitment": "1" * 64, "truth_commitment": "2" * 64,
                        "created_utc": "2026-12-07T00:00:00Z"})
    return out


class Lock(unittest.TestCase):
    def test_lock_is_active_for_d9_and_s2(self):
        self.assertEqual(K.independent_mode_lock_status(), {"locked": True, "unresolved_prerequisites": ["D9", "S2"]})
        with self.assertRaisesRegex(KitError, LOCKED + r".*D9.*S2"):
            K.independent_mode_lock("test")

    def test_passed_gate_alone_does_not_unlock(self):
        with self.assertRaisesRegex(KitError, LOCKED):
            K.require_mode("independent", NOT_TEST_GATE)

    def test_independent_seal_refused(self):
        with self.assertRaisesRegex(KitError, LOCKED + r" \(seal\)"):
            K.make_seal(held_out_commitments(), CANDIDATE_MANIFEST, TOOLKIT_MANIFEST, "independent", HELD_OUT_LABEL,
                        "lock-test", "3" * 64)

    def test_independent_execution_refused(self):
        s = ExampleSession(self, {"EX-R1a": "R1"})
        with self.assertRaisesRegex(KitError, LOCKED + r" \(execution\)"):
            X.Executor(s.cfg, s.runner, dict(s.seal, mode="independent"), s.opened_specs(), s.outputs,
                       CANDIDATE_MANIFEST, s.verify)

    def test_independent_truth_release_refused_even_with_authenticated_anchors(self):
        s = ExampleSession(self, {"EX-R1a": "R1"})
        s.execute()
        s.freeze_and_anchor()
        seal = dict(s.seal, mode="independent")
        auth = {"anchors_authenticated": True, "seal_sha256": seal["seal_sha256"],
                "anchor_digests": sorted(digest(a) for a in s.anchors)}
        with self.assertRaisesRegex(KitError, LOCKED + r" \(truth release\)"):
            K.release_truth(seal, s.outputs, s.freeze, s.anchors, K.DirectoryTruthStore(s.store), auth)

    def test_independent_scoring_refused(self):
        s = ExampleSession(self, {"EX-R1a": "R1"})
        s.execute()
        s.freeze_and_anchor()
        s.packet()
        seal = dict(s.seal, mode="independent")
        with self.assertRaisesRegex(KitError, LOCKED):
            P.score(seal, s.outputs, s.freeze, s.anchors, K.DirectoryTruthStore(s.store), {}, {}, gate=NOT_TEST_GATE)

    def test_internal_mode_unaffected(self):
        self.assertEqual(K.require_mode("internal", None), "internal")
        s = ExampleSession(self, {"EX-R1a": "R1"})
        s.execute()
        s.freeze_and_anchor()
        truths, _, _ = K.release_truth(s.seal, s.outputs, s.freeze, s.anchors, K.DirectoryTruthStore(s.store))
        self.assertIn("EX-R1a", truths)

    def test_environment_does_not_unlock(self):
        env = {name: "1" for name in ("CA_PK_INDEPENDENT_UNLOCK", "CA_PK_UNLOCK", "CA_PK_D9_RESOLVED",
                                      "CA_PK_S2_ACCEPTED", "CA_PK_LOCK", "CA_PK_INDEPENDENT")}
        with mock.patch.dict(os.environ, env):
            with self.assertRaisesRegex(KitError, LOCKED):
                K.require_mode("independent", NOT_TEST_GATE)

    def test_no_configuration_path_reads_the_lock(self):
        source = (KIT / "pk_custody.py").read_text(encoding="utf-8")
        for pattern in ENVIRONMENT_ACCESS:
            self.assertIsNone(re.search(pattern, source, re.M), pattern)
        self.assertEqual(len(re.findall(r"UNRESOLVED_INDEPENDENT_PREREQUISITES\s*=", source)), 1)
        for name in ("kit.py", "pk_executor.py", "pk_scoring.py", "pk_sign.py"):
            text = (KIT / name).read_text(encoding="utf-8")
            self.assertNotIn("UNRESOLVED_INDEPENDENT_PREREQUISITES", text, name)
            self.assertIsNone(re.search(r"--[a-z-]*(unlock|lock|prerequisite)", text), name)

    def test_command_line_offers_no_unlock(self):
        done = subprocess.run([sys.executable, "-I", str(KIT / "kit.py"), "seal", "--help"], capture_output=True,
                              env=dict(os.environ, CA_PK_INDEPENDENT_UNLOCK="1"))
        self.assertEqual(done.returncode, 0)
        self.assertNotRegex(done.stdout.decode("utf-8", "replace").lower(), r"unlock|prerequisite")


if __name__ == "__main__":
    unittest.main()
