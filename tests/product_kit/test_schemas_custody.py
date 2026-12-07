"""Schemas, commitments, seals, truth custody and the hash-chained attempt log.

INTERNAL VALIDATION — EXAMPLE, NOT HELD OUT.
"""

import copy
import json
import unittest
from pathlib import Path

from pk_fixtures import (CANDIDATE_MANIFEST, LABEL, REPO, TOOLKIT_MANIFEST, ExampleSession, K, KitError, L, S,
                         example_spec, example_truth, tmpdir)

from pk_common import HELD_OUT_LABEL


class SpecSchema(unittest.TestCase):
    def test_example_spec_is_valid(self):
        S.validate_spec(example_spec("EX-R1a"))

    def test_unknown_field_rejected(self):
        spec = example_spec("EX-R1a")
        spec["note"] = "x"
        with self.assertRaisesRegex(KitError, "unknown"):
            S.validate_spec(spec)

    def test_malformed_identifier_rejected(self):
        with self.assertRaises(KitError):
            S.validate_spec(example_spec("../escape"))

    def test_spec_never_carries_truth(self):
        for key, value in (("family_id", "R1"), ("family_id", "rollout_limit_reduction")):
            spec = example_spec("EX-R1a")
            spec[key] = value
            with self.assertRaisesRegex(KitError, "disclose truth"):
                S.validate_spec(spec)
        spec = example_spec("EX-R1a")
        spec["canaries"][0]["canary_id"] = "expected-cause"
        with self.assertRaisesRegex(KitError, "disclose truth"):
            S.validate_spec(spec)

    def test_workload_outside_reviewed_catalog_rejected(self):
        spec = example_spec("EX-R1a")
        spec["workload"]["catalog_id"] = "other/0.1"
        with self.assertRaisesRegex(KitError, "reviewed workload catalog"):
            S.validate_spec(spec)

    def test_action_order_and_namespace(self):
        spec = example_spec("EX-R1a")
        spec["actions"].append(dict(spec["actions"][0]))
        with self.assertRaisesRegex(KitError, "increasing"):
            S.validate_spec(spec)
        spec = example_spec("EX-R1a")
        spec["actions"][0]["namespace"] = "ca-other"      # second namespace not enabled
        with self.assertRaises(KitError):
            S.validate_spec(spec)

    def test_spec_needs_a_canary(self):
        with self.assertRaisesRegex(KitError, "canaries"):
            S.validate_spec(example_spec("EX-R1a", canaries=[]))


class TruthSchema(unittest.TestCase):
    def test_every_category_example_is_valid(self):
        for cat in S.COMPOSITION:
            S.validate_truth(example_truth(f"EX-{cat}", cat))

    def test_invalid_category_rejected(self):
        t = example_truth("EX-R1a", "R1")
        t["category"] = "R9"
        with self.assertRaisesRegex(KitError, "category"):
            S.validate_truth(t)

    def test_inconsistent_references_rejected(self):
        cases = []
        t = example_truth("EX-R1a", "R1")
        t["acceptable_cause"]["mechanism"] = "config_limit_reduction"
        cases.append((t, "rollout_limit_reduction"))
        t = example_truth("EX-X1", "X1")
        t["out_of_catalog_mechanism"] = None
        cases.append((t, "X1"))
        t = example_truth("EX-B1", "B1")
        t["expected_outcome"] = "resolved"
        cases.append((t, "acceptable_cause"))
        t = example_truth("EX-R3", "R3")
        t["distractors"] = []
        cases.append((t, "distractor"))
        t = example_truth("EX-U1", "U1")
        t["expected_abstention"]["gap_required"] = False
        cases.append((t, "gap"))
        t = example_truth("EX-X1", "X1")
        t["out_of_catalog_mechanism"] = "config_limit_reduction"
        cases.append((t, "catalog"))
        for doc, msg in cases:
            with self.subTest(msg=msg), self.assertRaisesRegex(KitError, msg):
                S.validate_truth(doc)

    def test_duplicate_keys_and_floats_refused(self):
        from pk_common import strict_json
        with self.assertRaisesRegex(KitError, "duplicate"):
            strict_json(b'{"a": 1, "a": 2}', "x")
        with self.assertRaisesRegex(KitError, "float"):
            strict_json(b'{"a": 1.5}', "x")


class Commitments(unittest.TestCase):
    def setUp(self):
        self.d = tmpdir(self)

    def write(self, name, doc):
        p = self.d / name
        p.write_text(json.dumps(doc), encoding="utf-8")
        return p

    def test_truth_leaking_into_spec_is_refused(self):
        spec = example_spec("EX-R3")
        spec["canaries"][0]["canary_id"] = "dx1"          # the truth's distractor id
        truth = example_truth("EX-R3", "R3")
        with self.assertRaisesRegex(KitError, "leaks"):
            K.commit_family(self.write("s.json", spec), self.write("t.json", truth), self.d)

    def test_spec_and_truth_inside_git_refused(self):
        inside = REPO / "tools" / "product_kit" / "kit.py"
        with self.assertRaisesRegex(KitError, "Git"):
            K.commit_family(inside, self.write("t.json", example_truth("EX-R1a", "R1")), self.d)

    def test_salts_never_overwritten(self):
        sp, tp = self.write("s.json", example_spec("EX-R1a")), self.write("t.json", example_truth("EX-R1a", "R1"))
        K.commit_family(sp, tp, self.d)
        with self.assertRaises(KitError):
            K.commit_family(sp, tp, self.d)

    def test_open_spec_detects_tampering(self):
        sp, tp = self.write("EX-R1a.spec.json", example_spec("EX-R1a")), self.write("t.json",
                                                                                   example_truth("EX-R1a", "R1"))
        c = K.commit_family(sp, tp, self.d)
        seal = K.make_seal([c], CANDIDATE_MANIFEST, TOOLKIT_MANIFEST, "internal", LABEL, "example")
        K.open_spec(seal, sp, self.d / "EX-R1a.spec.salt")
        spec = example_spec("EX-R1a")
        spec["actions"][0]["env"]["DB_POOL_MAX"] = "2"
        sp.write_text(json.dumps(spec), encoding="utf-8")
        with self.assertRaisesRegex(KitError, "does not match the seal"):
            K.open_spec(seal, sp, self.d / "EX-R1a.spec.salt")


class Seals(unittest.TestCase):
    def seal_body(self, **over):
        c = {"commitment_version": S.COMMITMENT_VERSION, "family_id": "EX-R1a", "scheme": "x",
             "spec_commitment": "1" * 64, "truth_commitment": "2" * 64, "created_utc": "2026-12-07T00:00:00Z"}
        return K.make_seal([c], CANDIDATE_MANIFEST, TOOLKIT_MANIFEST, over.get("mode", "internal"),
                           over.get("label", LABEL), "example", over.get("appointments"))

    def test_internal_example_seal(self):
        seal = self.seal_body()
        self.assertEqual(seal["composition_declared"], S.COMPOSITION)
        self.assertIsNone(seal["appointments_sha256"])

    def test_independent_seal_needs_appointments(self):
        with self.assertRaisesRegex(KitError, "appointments"):
            self.seal_body(mode="independent", label=HELD_OUT_LABEL)

    def test_independent_seal_refuses_examples_and_partial_composition(self):
        with self.assertRaisesRegex(KitError, "held-out"):
            self.seal_body(mode="independent", label=LABEL, appointments="3" * 64)
        with self.assertRaisesRegex(KitError, "exactly 12"):
            self.seal_body(mode="independent", label=HELD_OUT_LABEL, appointments="3" * 64)

    def test_composition_cannot_change(self):
        seal = self.seal_body()
        bad = copy.deepcopy(seal)
        bad["composition_declared"]["R1"] = 3
        with self.assertRaisesRegex(KitError, "composition"):
            S.validate_seal(bad)

    def test_seal_digest_checked_on_load(self):
        d = tmpdir(self)
        seal = self.seal_body()
        seal["sealed_by"] = "someone-else"
        p = d / "seal.json"
        p.write_text(json.dumps(seal), encoding="utf-8")
        with self.assertRaisesRegex(KitError, "own digest"):
            K.load_seal(p)


class AttemptLog(unittest.TestCase):
    """Missing, altered and reordered attempt records; interrupted runs; anchors."""

    def session(self):
        s = ExampleSession(self, {"EX-R1a": "R1"})
        s.execute()
        return s

    def lines(self, s):
        return (s.outputs / "attempts.log").read_bytes().splitlines(keepends=True)

    def write(self, s, lines):
        (s.outputs / "attempts.log").write_bytes(b"".join(lines))

    def test_clean_log_verifies(self):
        s = self.session()
        report = L.verify_log(s.outputs / "attempts.log", s.seal)
        self.assertTrue(report["session_ended"])
        self.assertEqual({r["state"] for r in report["runs"].values()}, {"completed"})
        self.assertEqual(len(report["runs"]), 3)

    def test_altered_entry_detected(self):
        s = self.session()
        lines = self.lines(s)
        lines[2] = lines[2].replace(b'"completed"', b'"execution_failed"', 1) if b'"completed"' in lines[2] \
            else lines[2].replace(b'"utc":"2', b'"utc":"1', 1)
        self.write(s, lines)
        with self.assertRaisesRegex(KitError, "chain broken|attempt entry"):
            L.verify_log(s.outputs / "attempts.log", s.seal)

    def test_missing_entry_detected(self):
        s = self.session()
        lines = self.lines(s)
        del lines[3]
        self.write(s, lines)
        with self.assertRaisesRegex(KitError, "chain broken"):
            L.verify_log(s.outputs / "attempts.log", s.seal)

    def test_reordered_entries_detected(self):
        s = self.session()
        lines = self.lines(s)
        lines[1], lines[3] = lines[3], lines[1]
        self.write(s, lines)
        with self.assertRaisesRegex(KitError, "chain broken"):
            L.verify_log(s.outputs / "attempts.log", s.seal)

    def test_truncated_last_line_detected(self):
        s = self.session()
        data = (s.outputs / "attempts.log").read_bytes()
        (s.outputs / "attempts.log").write_bytes(data[:-10])
        with self.assertRaisesRegex(KitError, "incomplete"):
            L.verify_log(s.outputs / "attempts.log", s.seal)

    def test_consistent_rewrite_caught_only_by_anchor(self):
        """A whole-chain rewrite verifies on its own (the chain is not tamper-proof); the anchor catches it."""
        s = self.session()
        s.freeze_and_anchor()
        entries = L.read_log(s.outputs / "attempts.log")
        log2 = s.root / "rewritten.log"
        new = L.AttemptLog(log2, entries[0]["session_id"])
        for e in entries:
            data = dict(e["data"])
            if e["kind"] == "attempt_end" and e["run_id"].endswith("r2"):
                data["status"], data["failure_stage"] = "execution_failed", "collector"
            new.append(e["kind"], e["run_id"], data)
        L.verify_log(log2, s.seal)                          # internally consistent
        report = L.verify_log(log2, s.seal)
        with self.assertRaisesRegex(KitError, "does not match the attempt log"):
            L.check_anchors(report, s.anchors, s.freeze["aggregate_sha256"])

    def test_missing_anchors_refused(self):
        s = self.session()
        report = L.verify_log(s.outputs / "attempts.log", s.seal)
        with self.assertRaisesRegex(KitError, "no custodian anchors"):
            L.check_anchors(report, [], None)
        with self.assertRaisesRegex(KitError, "seq 1"):
            L.check_anchors(report, [L.make_anchor(report, "c", "0" * 64)], "0" * 64)

    def test_tail_after_last_anchor_is_unverified(self):
        s = self.session()
        report = L.verify_log(s.outputs / "attempts.log", s.seal)
        first = dict(L.make_anchor(report, "c"), seq=1, entry_sha256=report["by_seq"][1])
        mid = dict(L.make_anchor(report, "c"), seq=3, entry_sha256=report["by_seq"][3])
        with self.assertRaisesRegex(KitError, "unverified"):
            L.check_anchors(report, [first, mid], "0" * 64)

    def test_anchor_consistency(self):
        s = self.session()
        s.freeze_and_anchor()
        report = L.verify_log(s.outputs / "attempts.log", s.seal)
        agg = s.freeze["aggregate_sha256"]
        two = [s.anchors[0], dict(s.anchors[1], custodian_ref="someone-else")]
        with self.assertRaisesRegex(KitError, "more than one custodian"):
            L.check_anchors(report, two, agg)
        early = [dict(s.anchors[0], anchored_utc="2000-01-01T00:00:00Z"), s.anchors[1]]
        with self.assertRaisesRegex(KitError, "predates the session"):
            L.check_anchors(report, early, agg)
        backwards = [dict(s.anchors[0], anchored_utc="2999-01-01T00:00:00Z"), s.anchors[1]]
        with self.assertRaisesRegex(KitError, "time order"):
            L.check_anchors(report, backwards, agg)

    def test_second_attempt_of_a_run_refused(self):
        s = self.session()
        entries = L.read_log(s.outputs / "attempts.log")
        log2 = s.root / "retry.log"
        new = L.AttemptLog(log2, entries[0]["session_id"])
        for e in entries[:-1]:
            new.append(e["kind"], e["run_id"], e["data"])
        new.append("attempt_start", entries[1]["run_id"], entries[1]["data"])
        with self.assertRaisesRegex(KitError, "more than once"):
            L.verify_log(log2, s.seal)


class TruthRelease(unittest.TestCase):
    def test_truth_released_only_after_freeze_and_anchor(self):
        s = ExampleSession(self, {"EX-R1a": "R1"})
        s.execute()
        s.freeze_and_anchor()
        store = K.DirectoryTruthStore(s.store)
        truths, _, _ = K.release_truth(s.seal, s.outputs, s.freeze, s.anchors, store)
        self.assertEqual(truths["EX-R1a"]["category"], "R1")
        with self.assertRaisesRegex(KitError, "anchor"):
            K.release_truth(s.seal, s.outputs, s.freeze, [], store)
        (s.outputs / "runs" / "EX-R1a-r1" / "collector.log").write_bytes(b"changed")
        with self.assertRaisesRegex(KitError, "changed after freezing"):
            K.release_truth(s.seal, s.outputs, s.freeze, s.anchors, store)

    def test_freeze_needs_session_end(self):
        s = ExampleSession(self, {"EX-R1a": "R1"})
        s.execute()
        lines = (s.outputs / "attempts.log").read_bytes().splitlines(keepends=True)
        (s.outputs / "attempts.log").write_bytes(b"".join(lines[:-1]))
        with self.assertRaisesRegex(KitError, "session_end"):
            K.freeze_outputs(s.outputs, s.seal)

    def test_altered_truth_refused(self):
        s = ExampleSession(self, {"EX-R1a": "R1"})
        s.execute()
        s.freeze_and_anchor()
        p = s.store / "EX-R1a.truth.json"
        t = json.loads(p.read_text(encoding="utf-8"))
        t["acceptable_cause"]["deployment"] = "other"
        p.write_text(json.dumps(t), encoding="utf-8")
        with self.assertRaisesRegex(KitError, "does not match the sealed commitment"):
            K.release_truth(s.seal, s.outputs, s.freeze, s.anchors, K.DirectoryTruthStore(s.store))

    def test_truth_store_inside_git_refused(self):
        with self.assertRaisesRegex(KitError, "Git"):
            K.DirectoryTruthStore(Path(REPO) / "docs")


if __name__ == "__main__":
    unittest.main()
