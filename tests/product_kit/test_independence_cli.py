"""Mode gate, independence gate (negative only) and the command line.

INTERNAL VALIDATION — EXAMPLE, NOT HELD OUT. No independence declaration is fabricated here: independent mode is
tested only for refusal. Appointments records below reference declarations that do not exist.
"""

import json
import subprocess
import sys
import unittest

from pk_fixtures import KIT, ExampleSession, K, KitError, S, tmpdir

from pk_common import digest

RESTRICTIONS = json.loads((KIT / "author-restrictions.json").read_text(encoding="utf-8"))


def kit(*args):
    done = subprocess.run([sys.executable, "-I", str(KIT / "kit.py"), *map(str, args)], capture_output=True)
    return done.returncode, done.stdout.decode("utf-8", "replace"), done.stderr.decode("utf-8", "replace")


class ModeGate(unittest.TestCase):
    def test_mode_is_explicit(self):
        with self.assertRaisesRegex(KitError, "explicitly"):
            K.require_mode(None, None)

    def test_independent_mode_without_gate_refused(self):
        with self.assertRaisesRegex(KitError, "independence gate has not passed"):
            K.require_mode("independent", None)

    def test_no_appointments_refused(self):
        with self.assertRaisesRegex(KitError, "appointments pending"):
            K.independence_gate(None, {}, RESTRICTIONS)

    def test_appointments_without_authenticated_custody_refused(self):
        # Signed synthetic fixtures for every other gate refusal are in test_signatures.py.
        d = tmpdir(self)
        p = d / "appointments.json"
        p.write_text("{}", encoding="utf-8")
        with self.assertRaisesRegex(KitError, "no authenticated custody"):
            K.independence_gate(p, {}, RESTRICTIONS)

    def test_independent_scoring_without_gate_refused(self):
        s = ExampleSession(self, {"EX-R1a": "R1"})
        s.execute()
        s.freeze_and_anchor()
        s.packet()
        s.seal = dict(s.seal, mode="independent")
        with self.assertRaisesRegex(KitError, "independence gate"):
            s.score({})


class Restrictions(unittest.TestCase):
    def test_manifest_extends_pr14_with_the_protocol_paths(self):
        S.validate_restrictions(RESTRICTIONS)
        for p in ("src/cloud_autopsy/", "tools/eval/", "tests/engine/", "tests/collector/", "deploy/kind/",
                  "docs/phase2/", "prototype/ca_spike/", "docs/spikes/"):
            self.assertIn(p, RESTRICTIONS["restricted_paths"])

    def test_declarations_bind_the_current_manifest(self):
        self.assertEqual(len(digest(RESTRICTIONS)), 64)


class CommandLine(unittest.TestCase):
    def test_help(self):
        code, out, _ = kit("--help")
        self.assertEqual(code, 0)
        self.assertIn("score", out)

    def test_independent_seal_refused_without_appointments(self):
        d = tmpdir(self)
        code, _, err = kit("seal", "--mode", "independent", "--label", "HELD OUT — SEALED", "--commitment",
                           d / "c.json", "--sealed-by", "x", "--out", d / "seal.json")
        self.assertEqual(code, 1)
        self.assertIn("independent mode refused", err)
        self.assertFalse((d / "seal.json").exists())

    def test_independence_gate_command_fails_closed(self):
        code, _, err = kit("independence-gate")
        self.assertEqual(code, 1)
        self.assertIn("appointments pending", err)

    def test_mode_is_required(self):
        d = tmpdir(self)
        code, _, err = kit("seal", "--label", "x", "--commitment", d / "c", "--sealed-by", "x", "--out", d / "s")
        self.assertEqual(code, 2)
        self.assertIn("--mode", err)

    def test_commit_refuses_truth_in_git(self):
        d = tmpdir(self)
        code, _, err = kit("commit", "--spec", KIT / "kit.py", "--truth", KIT / "kit.py", "--salt-dir", d,
                           "--out", d / "c.json")
        self.assertEqual(code, 1)
        self.assertIn("Git", err)


if __name__ == "__main__":
    unittest.main()
