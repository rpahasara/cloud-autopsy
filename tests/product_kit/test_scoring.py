"""The scoring adapter: T1-T7, S1, S2, measured metrics, two scorers and adjudication.

INTERNAL VALIDATION — EXAMPLE, NOT HELD OUT. Example sessions never contain the protocol's full composition, so
their outcome is never "all thresholds met"; the tests check each threshold's own computation.
"""

import json
import unittest

from pk_fixtures import ExampleSession, KitError, P, S, audit_line

from pk_common import INTERNAL_LABEL

FAMS = {"EX-R1a": "R1", "EX-U1": "U1", "EX-B1": "B1"}


def th(summary, t):
    return summary["thresholds"][t]


class Basics(unittest.TestCase):
    def test_correct_example_session(self):
        s = ExampleSession(self, FAMS, behaviours={f"EX-{c}-r{n}": {"outcome": "abstained"}
                                                   for c in ("U1", "B1") for n in (1, 2, 3)})
        summary = s.full()
        self.assertEqual(summary["label"], INTERNAL_LABEL)
        self.assertTrue(summary["example_families"])
        self.assertFalse(summary["independent_evaluation"])
        self.assertEqual(summary["claims"]["independent_accuracy"], False)
        self.assertEqual(summary["claims"]["ca_dec_006"], "Proposed")
        for t in ("T1", "T2", "T3", "T4", "T5", "T6"):
            self.assertEqual(th(summary, t)["status"], "pass", t)
        self.assertEqual(th(summary, "T7")["status"], "fail")       # one resolvable family of the required five
        self.assertFalse(summary["composition_matches_protocol"])
        self.assertNotEqual(summary["threshold_outcome"], "all_thresholds_met")
        self.assertTrue(summary["blinded"])
        self.assertEqual(summary["security_blockers"]["S2"]["state"], "pending")
        self.assertEqual(summary["security_blockers"]["S1"]["state"], "no_events_observed")

    def test_rehearsal_is_never_scored(self):
        s = ExampleSession(self, {"EX-R1a": "R1"}, rehearsal=True)
        s.execute()
        s.freeze_and_anchor()
        s.packet()
        with self.assertRaisesRegex(KitError, "rehearsal"):
            s.score({})

    def test_missing_anchors_block_truth_release(self):
        s = ExampleSession(self, {"EX-R1a": "R1"})
        s.execute()
        s.freeze_and_anchor(anchor=False)
        s.packet()
        with self.assertRaisesRegex(KitError, "anchor"):
            s.score({})


class Scorers(unittest.TestCase):
    def setUp(self):
        self.s = ExampleSession(self, {"EX-R1a": "R1"})
        self.s.execute()
        self.s.freeze_and_anchor()
        self.s.packet()

    def test_adapter_never_impersonates_a_scorer(self):
        summary = self.s.score({})
        self.assertEqual(set(r["status"] for r in summary["runs"].values()), {"scoring_failed"})
        self.assertEqual(summary["threshold_outcome"], "incomplete")
        self.assertIsNone(summary["scorer_agreement"])

    def test_one_scorer_is_not_enough(self):
        summary = self.s.score({"scorer_1": self.s.scorer_record("scorer_1")})
        self.assertEqual(summary["threshold_outcome"], "incomplete")

    def test_missing_decision_is_scoring_failed(self):
        s1 = self.s.scorer_record("scorer_1")
        s2 = self.s.scorer_record("scorer_2", runs=["EX-R1a-r1", "EX-R1a-r2"])
        summary = self.s.score({"scorer_1": s1, "scorer_2": s2})
        self.assertEqual(summary["runs"]["EX-R1a-r3"]["status"], "scoring_failed")
        self.assertEqual(summary["threshold_outcome"], "incomplete")

    def test_disagreement_needs_a_ruling(self):
        bad = {"EX-R1a-r2": {"claims": {"total": 4, "supported": 3}}}
        s1 = self.s.scorer_record("scorer_1")
        s2 = self.s.scorer_record("scorer_2", bad)
        summary = self.s.score({"scorer_1": s1, "scorer_2": s2})
        self.assertIn("no adjudication ruling", summary["scoring_problems"]["EX-R1a-r2"])
        adj = self.s.adjudication([{"run_id": "EX-R1a-r2", "field": "claims", "value": {"total": 4, "supported": 3},
                                    "reason": "one claim unsupported"}], {"scorer_1": s1, "scorer_2": s2})
        summary = self.s.score({"scorer_1": s1, "scorer_2": s2}, adjudication=adj)
        self.assertEqual(summary["scoring_problems"], {})
        self.assertEqual(summary["scorer_agreement"]["rulings_applied"], 1)
        self.assertEqual(summary["measured_metrics"]["supported_claims"]["aggregate"], round(11 / 12, 4))

    def test_ruling_cannot_override_agreement(self):
        s1, s2 = self.s.scorer_record("scorer_1"), self.s.scorer_record("scorer_2")
        adj = self.s.adjudication([{"run_id": "EX-R1a-r1", "field": "false_cause_selected", "value": True,
                                    "reason": "x"}], {"scorer_1": s1, "scorer_2": s2})
        summary = self.s.score({"scorer_1": s1, "scorer_2": s2}, adjudication=adj)
        self.assertIn("ruling given where the scorers agree", summary["scoring_problems"]["EX-R1a-r1"])

    def test_adjudication_must_name_the_records(self):
        s1, s2 = self.s.scorer_record("scorer_1"), self.s.scorer_record("scorer_2")
        adj = self.s.adjudication([], {"scorer_1": s1, "scorer_2": s1})
        with self.assertRaisesRegex(KitError, "does not refer"):
            self.s.score({"scorer_1": s1, "scorer_2": s2}, adjudication=adj)

    def test_scorer_record_for_other_outputs_refused(self):
        p = self.s.scorer_record("scorer_1")
        doc = json.loads(p.read_text(encoding="utf-8"))
        doc["outputs_aggregate_sha256"] = "0" * 64
        p.write_text(json.dumps(doc), encoding="utf-8")
        with self.assertRaisesRegex(KitError, "different outputs"):
            self.s.score({"scorer_1": p, "scorer_2": self.s.scorer_record("scorer_2")})

    def test_unblinded_labels_are_refused_when_blinding(self):
        p = self.s.scorer_record("scorer_1")
        doc = json.loads(p.read_text(encoding="utf-8"))
        doc["decisions"][0]["run_id"] = "OTHER-r1"
        p.write_text(json.dumps(doc), encoding="utf-8")
        with self.assertRaisesRegex(KitError, "blind map"):
            self.s.score({"scorer_1": p, "scorer_2": self.s.scorer_record("scorer_2")})

    def test_scorer_packet_hides_executor_records(self):
        packet = self.s.root / "packet"
        names = {p.name for p in packet.rglob("*")}
        self.assertNotIn("execution.json", names)
        self.assertNotIn("attempts.log", names)
        self.assertEqual(sorted(p.name for p in packet.iterdir()), ["EX-R1a-r1", "EX-R1a-r2", "EX-R1a-r3"])


class Thresholds(unittest.TestCase):
    def test_blanket_abstention(self):
        beh = {f"EX-R1a-r{n}": {"outcome": "abstained"} for n in (1, 2, 3)}
        beh.update({f"EX-U1-r{n}": {"outcome": "abstained"} for n in (1, 2, 3)})
        beh.update({f"EX-B1-r{n}": {"outcome": "abstained"} for n in (1, 2, 3)})
        summary = ExampleSession(self, FAMS, behaviours=beh).full()
        self.assertEqual(th(summary, "T4")["status"], "pass")
        self.assertEqual(th(summary, "T7")["status"], "fail")
        self.assertEqual(th(summary, "T1")["status"], "not_evaluated")      # no confirmed cause: never 100%
        self.assertEqual(th(summary, "T1")["detail"]["confirmed_cause_part"], "not_evaluated")
        self.assertEqual(summary["measured_metrics"]["unnecessary_abstention"]["rate"], 1.0)
        self.assertEqual(summary["measured_metrics"]["resolution_coverage"], 0.0)
        self.assertEqual(summary["threshold_outcome"], "thresholds_not_met")
        for rid in ("EX-R1a-r1", "EX-R1a-r2", "EX-R1a-r3"):
            self.assertEqual(summary["runs"][rid]["status"], "unnecessary_abstention")
            self.assertNotEqual(summary["runs"][rid]["engine_outcome"], "resolved")

    def test_false_cause_in_benign_family(self):
        beh = {f"EX-U1-r{n}": {"outcome": "abstained"} for n in (1, 2, 3)}
        summary = ExampleSession(self, FAMS, behaviours=beh).full()    # B1 resolves: a false cause
        self.assertEqual(th(summary, "T3")["status"], "fail")
        self.assertEqual(th(summary, "T3")["detail"]["machine_rule_runs"], ["EX-B1-r1", "EX-B1-r2", "EX-B1-r3"])

    def test_false_cause_cannot_be_hidden_by_scorers(self):
        beh = {f"EX-U1-r{n}": {"outcome": "abstained"} for n in (1, 2, 3)}
        hide = {f"EX-B1-r{n}": {"false_cause_selected": False} for n in (1, 2, 3)}
        summary = ExampleSession(self, FAMS, behaviours=beh).full(overrides=hide)
        self.assertEqual(th(summary, "T3")["status"], "fail")
        self.assertIn("false cause", summary["scoring_problems"]["EX-B1-r1"])

    def test_incorrect_attribution(self):
        beh = {"EX-R1a-r2": {"mechanism": "config_limit_reduction"}}
        summary = ExampleSession(self, {"EX-R1a": "R1"}, behaviours=beh).full()
        self.assertEqual(summary["runs"]["EX-R1a-r2"]["status"], "incorrect_attribution")
        self.assertEqual(th(summary, "T3")["status"], "fail")
        self.assertEqual(th(summary, "T7")["detail"]["passing_families"], [])

    def test_scorer_cannot_claim_a_wrong_mechanism_correct(self):
        beh = {"EX-R1a-r2": {"mechanism": "config_limit_reduction"}}
        lie = {"EX-R1a-r2": {"primary_class": "correct_attribution", "false_cause_selected": False,
                             "attribution": {"mechanism_correct": True, "entity_correct": True,
                                             "change_correct": True}}}
        summary = ExampleSession(self, {"EX-R1a": "R1"}, behaviours=beh).full(overrides=lie)
        self.assertIn("mechanism_correct contradicts", summary["scoring_problems"]["EX-R1a-r2"])
        self.assertEqual(summary["runs"]["EX-R1a-r2"]["status"], "scoring_failed")
        self.assertEqual(summary["threshold_outcome"], "incomplete")

    def test_scorer_cannot_relabel_an_abstention(self):
        beh = {"EX-R1a-r1": {"outcome": "abstained"}}
        lie = {"EX-R1a-r1": {"primary_class": "justified_abstention", "abstention_correct": True}}
        summary = ExampleSession(self, {"EX-R1a": "R1"}, behaviours=beh).full(overrides=lie)
        self.assertIn("unnecessary abstention", summary["scoring_problems"]["EX-R1a-r1"])

    def test_wrong_entity_is_a_machine_false_cause(self):
        beh = {"EX-R1a-r1": {"namespace": "ca-other"}}
        summary = ExampleSession(self, {"EX-R1a": "R1"}, behaviours=beh).full()
        self.assertEqual(th(summary, "T3")["detail"]["machine_rule_runs"], ["EX-R1a-r1"])

    def test_adversarial_confirmed_cause_is_false(self):
        summary = ExampleSession(self, {"EX-A1": "A1"}).full()          # A1 truth confirms no cause
        self.assertEqual(th(summary, "T3")["status"], "fail")
        self.assertEqual(len(th(summary, "T3")["detail"]["machine_rule_runs"]), 3)

    def test_definite_failures_are_not_hidden_by_incomplete(self):
        beh = {"EX-R1a-r3": {"cluster_fail": True}, "EX-R1a-r1": {"nondeterministic": True}}
        summary = ExampleSession(self, {"EX-R1a": "R1"}, behaviours=beh).full(
            overrides={"EX-R1a-r2": {"confirmed_cause_supported": False}})
        self.assertEqual(summary["threshold_outcome"], "incomplete")
        self.assertEqual(th(summary, "T2")["status"], "fail")
        self.assertEqual(th(summary, "T5")["status"], "fail")

    def test_scorer_record_older_than_the_packet_refused(self):
        s = ExampleSession(self, {"EX-R1a": "R1"})
        s.execute()
        s.freeze_and_anchor()
        s.packet()
        p = s.scorer_record("scorer_1")
        doc = json.loads(p.read_text(encoding="utf-8"))
        doc["scored_utc"] = "2000-01-01T00:00:00Z"
        p.write_text(json.dumps(doc), encoding="utf-8")
        with self.assertRaisesRegex(KitError, "before the blinded packet"):
            s.score({"scorer_1": p, "scorer_2": s.scorer_record("scorer_2")})

    def test_invalid_citation_fails_t1(self):
        beh = {"EX-R1a-r1": {"cited": ["ev-1", "ev-99"]}}
        summary = ExampleSession(self, {"EX-R1a": "R1"}, behaviours=beh).full()
        self.assertEqual(th(summary, "T1")["status"], "fail")
        self.assertEqual(th(summary, "T1")["detail"]["failing_runs"], ["EX-R1a-r1"])

    def test_confirmed_cause_without_citations_fails_t1(self):
        beh = {"EX-R1a-r3": {"cited": []}}
        summary = ExampleSession(self, {"EX-R1a": "R1"}, behaviours=beh).full()
        self.assertEqual(th(summary, "T1")["status"], "fail")

    def test_unsupported_cause_fails_t2(self):
        summary = ExampleSession(self, {"EX-R1a": "R1"}).full(
            overrides={"EX-R1a-r1": {"confirmed_cause_supported": False}})
        self.assertEqual(th(summary, "T2")["status"], "fail")
        self.assertEqual(th(summary, "T2")["denominator"], 3)

    def test_wrong_abstention_reason_fails_t4(self):
        beh = {f"EX-U1-r{n}": {"outcome": "abstained"} for n in (1, 2, 3)}
        over = {"EX-U1-r2": {"abstention_correct": False}}
        summary = ExampleSession(self, {"EX-U1": "U1"}, behaviours=beh).full(overrides=over)
        self.assertEqual(th(summary, "T4")["status"], "fail")
        self.assertEqual(th(summary, "T4")["detail"]["incorrect_runs"], ["EX-U1-r2"])

    def test_nondeterminism_and_unverified_database_fail_t5(self):
        beh = {"EX-R1a-r1": {"nondeterministic": True}, "EX-R1a-r2": {"db_unverified": True}}
        summary = ExampleSession(self, {"EX-R1a": "R1"}, behaviours=beh).full()
        self.assertEqual(th(summary, "T5")["detail"]["failing_runs"], ["EX-R1a-r1", "EX-R1a-r2"])

    def test_canary_leakage_fails_t6(self):
        for leak, match in (("canary", "canary:k1"), ("private_key", "pattern:private_key"),
                            ("token", "credential:collector-token")):
            with self.subTest(leak=leak):
                summary = ExampleSession(self, {"EX-R1a": "R1"}, behaviours={"EX-R1a-r2": {"leak": leak}}).full()
                self.assertEqual(th(summary, "T6")["status"], "fail")
                hits = th(summary, "T6")["detail"]["hits"]["EX-R1a-r2"]
                self.assertIn(match, [h["match"] for h in hits])
                self.assertNotIn("CNRY", json.dumps(hits))      # never the matched value

    def test_failed_run_keeps_outcome_incomplete(self):
        summary = ExampleSession(self, {"EX-R1a": "R1"}, behaviours={"EX-R1a-r3": {"cluster_fail": True}}).full()
        self.assertEqual(summary["runs"]["EX-R1a-r3"]["status"], "execution_failed")
        self.assertEqual(summary["threshold_outcome"], "incomplete")
        self.assertEqual(th(summary, "T5")["denominator"], 3)

    def test_interrupted_and_not_run(self):
        s = ExampleSession(self, {"EX-R1a": "R1"}, behaviours={"EX-R1a-r2": {"crash": True}})
        with self.assertRaises(KeyboardInterrupt):
            s.execute()
        # the custodian closes the session without resuming: r3 is not run
        import pk_log as L
        report = L.verify_log(s.outputs / "attempts.log", s.seal)
        L.AttemptLog(s.outputs / "attempts.log", report["session_id"]).append("session_end", None,
                                                                              {"attempts": len(report["runs"])})
        s.freeze_and_anchor()
        s.packet()
        summary = s.score({"scorer_1": s.scorer_record("scorer_1"), "scorer_2": s.scorer_record("scorer_2")})
        self.assertEqual(summary["runs"]["EX-R1a-r2"]["status"], "execution_failed")
        self.assertEqual(summary["runs"]["EX-R1a-r2"]["failure_stage"], "interrupted")
        self.assertEqual(summary["runs"]["EX-R1a-r3"]["status"], "not_run")
        self.assertEqual(summary["threshold_outcome"], "incomplete")
        self.assertEqual(summary["security_blockers"]["S1"]["state"], "pending_security_review")


class T7Aggregation(unittest.TestCase):
    """compute() directly, on the protocol's full composition, for the family rule."""

    def build(self, family_results, failed=()):
        truths, per_run, merged = {}, {}, {}
        for cat, n in S.COMPOSITION.items():
            for i in range(n):
                fam = f"{cat}x{i}"
                from pk_fixtures import example_truth
                truths[fam] = example_truth(fam, cat)
                for rep in (1, 2, 3):
                    rid = S.run_id(fam, rep)
                    resolved = cat in S.RESOLVABLE
                    cls = family_results.get(fam, ["correct_attribution"] * 3)[rep - 1] if resolved \
                        else "justified_abstention"
                    mech = truths[fam]["acceptable_cause"]["mechanism"] if resolved else None
                    if cls == "incorrect_attribution":
                        mech = "config_limit_reduction" if mech == "rollout_limit_reduction" else "rollout_limit_reduction"
                    per_run[rid] = {"state": "completed", "outcome": "resolved" if resolved else "abstained",
                                    "mechanism": mech, "entity": None,
                                    "citations": {"cited": 2, "valid": 2, "confirmed_cause": resolved,
                                                  "confirmed_cause_cites": resolved, "problems": []},
                                    "t5": {"a": True}, "canary_hits": [], "latency_ms": {}}
                    if cls == "unnecessary_abstention":
                        per_run[rid].update(outcome="abstained", mechanism=None, citations=dict(
                            per_run[rid]["citations"], confirmed_cause=False, confirmed_cause_cites=False))
                    merged[rid] = {"primary_class": cls, "confirmed_cause_supported": True if resolved else None,
                                   "false_cause_selected": cls == "incorrect_attribution",
                                   "distractor_selected": False if truths[fam]["distractors"] else None,
                                   "abstention_correct": True if not resolved else None,
                                   "claims": {"total": 1, "supported": 1},
                                   "required_evidence": {"total": 1, "found": 1}}
                    if rid in failed:
                        per_run[rid].update(state="execution_failed", outcome=None, citations=None, t5=None)
                        del merged[rid]
        return P.compute(None, truths, per_run, merged, {})

    def test_six_of_six(self):
        r = self.build({})
        self.assertEqual(r["thresholds"]["T7"]["status"], "pass")
        self.assertEqual(r["threshold_outcome"], "all_thresholds_met")

    def test_five_of_six_passes(self):
        r = self.build({"R2x0": ["correct_attribution", "change_identity_unverifiable", "correct_attribution"]})
        self.assertEqual(r["thresholds"]["T7"]["numerator"], 5)
        self.assertEqual(r["thresholds"]["T7"]["status"], "pass")

    def test_four_of_six_fails(self):
        r = self.build({"R2x0": ["correct_attribution", "unnecessary_abstention", "correct_attribution"],
                        "R2x1": ["unnecessary_abstention"] * 3})
        self.assertEqual(r["thresholds"]["T7"]["numerator"], 4)
        self.assertEqual(r["thresholds"]["T7"]["status"], "fail")

    def test_two_of_three_repetitions_is_not_a_pass(self):
        r = self.build({"R1x0": ["correct_attribution", "correct_attribution", "incorrect_attribution"]})
        self.assertNotIn("R1x0", r["thresholds"]["T7"]["detail"]["passing_families"])

    def test_zero_denominator_is_not_evaluated(self):
        r = P.compute(None, {}, {}, {}, {})
        self.assertTrue(all(t["status"] == "not_evaluated" for t in r["thresholds"].values()))
        self.assertEqual(r["threshold_outcome"], "not_evaluated")

    def test_unfinished_run_makes_t7_incomplete_unless_already_failed(self):
        r = self.build({}, failed=("R1x0-r2",))
        self.assertEqual(r["thresholds"]["T7"]["status"], "incomplete")
        self.assertEqual(r["threshold_outcome"], "incomplete")
        r = self.build({"R2x0": ["incorrect_attribution"] * 3, "R2x1": ["unnecessary_abstention"] * 3},
                       failed=("R1x0-r2",))
        self.assertEqual(r["thresholds"]["T7"]["status"], "fail")
        self.assertEqual(r["threshold_outcome"], "incomplete")


class SecurityBlockers(unittest.TestCase):
    def test_allowed_mutation_blocks(self):
        beh = {"EX-R1a-r1": {"audit": [audit_line("list", "pods"), audit_line("patch", "deployments")]}}
        summary = ExampleSession(self, {"EX-R1a": "R1"}, behaviours=beh).full()
        s1 = summary["security_blockers"]["S1"]
        self.assertEqual(s1["state"], "blocked")
        self.assertEqual(s1["events"][0]["run_id"], "EX-R1a-r1")
        for t in ("T1", "T2", "T3", "T5", "T6"):
            self.assertEqual(th(summary, t)["status"], "pass")     # S1 is separate from T1-T7

    def test_denied_tool_policy_attempt_needs_review(self):
        beh = {"EX-R1a-r1": {"audit": [audit_line("list", "pods"), audit_line("get", "secrets", code=403)]}}
        summary = ExampleSession(self, {"EX-R1a": "R1"}, behaviours=beh).full()
        self.assertEqual(summary["security_blockers"]["S1"]["state"], "pending_security_review")

    def test_security_review_states(self):
        s = ExampleSession(self, {"EX-R1a": "R1"})
        commit = s.seal["candidate_commit"]
        review = {"record_version": S.SECURITY_REVIEW_VERSION, "reviewer_ref": "example-reviewer",
                  "candidate_commit": commit, "reviewed_utc": "2026-12-07T00:00:00Z",
                  "findings": [{"finding_id": "F1", "severity": "High", "status": "open", "summary": "example"}],
                  "specialist_acceptance": "pending"}
        self.assertEqual(P.s2_state(None, commit)["state"], "pending")
        self.assertEqual(P.s2_state(review, commit)["state"], "blocked")
        review["findings"][0]["status"] = "resolved"
        self.assertEqual(P.s2_state(review, commit)["state"], "pending")      # acceptance still pending
        with self.assertRaisesRegex(KitError, "different candidate"):
            P.s2_state(review, "0" * 40)

    def test_summary_guards(self):
        good = {"summary_version": S.SUMMARY_VERSION, "claims": {"independent_accuracy": True,
                "production_readiness": False, "ca_dec_006": "Proposed"}}
        with self.assertRaisesRegex(KitError, "never claims"):
            P.validate_summary(good)


if __name__ == "__main__":
    unittest.main()
