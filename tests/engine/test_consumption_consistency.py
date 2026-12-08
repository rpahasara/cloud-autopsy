"""CA-P2-007c R2, decision D14: rule profile 4 (timeline rules 0.3, mechanism catalog 0.2), consumption consistency.

Synthetic, developer-authored internal validation. The engine fixtures of ``test_configmap_engine`` (contract
profile 5): a ``configmap_change`` 16 -> 4 observed in [10:02:00, 10:02:02], a mounting pod ``a`` reloading 4 in
[10:02:30, 10:02:31] and logging POOL_EXHAUSTED in [10:03:00, 10:03:01]. The plan window is the fixture's.

Mandatory regression list (D14 GO, section C):
 C1 positive single-pod attribution; C2 several pods consuming the same changed value; C3 mounting pods
 consuming conflicting values (the former R2-E1 expected failure, now passing); C4 the affected pod reloading
 another value before the symptom; C5 conflicting or incomparable reload ordering; C6 unrelated pods and keys;
 C7 historical reloads before the change; C8 ambiguous pod identity; C9 missing evidence and gaps;
 C10 rule profiles 1-3 byte-identical (pinned digests computed before D14 was implemented); C11 unknown rule
 versions refused. C12 (offline and PostgreSQL equivalence) is in tests/collector/test_configmap_session.py and
 tests/integration/test_configmap_db.py.

D14 amendment (causal correctness closeout): A1-A9 sequence/time conflicts, agreement, missing and overlapping
brackets, conflicts never hidden by filtering or by another chain; B1-B9 convergence before, during and after
the symptom, history never replaced, several symptoms, several pods with their own chains; citations of
superseded and conflicting lines. Sequence gaps and conflicting duplicates through the complete profile-4
pipeline are in tests/collector/test_configmap_session.py.
"""

import shutil
import tempfile
import unittest
from unittest import mock
from pathlib import Path

import test_ordering_rules as T
from test_configmap_engine import (KEY, POD, POD_UID, Base5, Fixture5, cm_change, log, mounting_pod, reload_,
                                   sha, spec5, symptom)
from cloud_autopsy import engine
from cloud_autopsy.app import bundle as B
from cloud_autopsy.app import create as C
from cloud_autopsy.contracts import evidence as ev
from cloud_autopsy.contracts import plan as pl
from cloud_autopsy.engine import mechanisms as M

POD_B, UID_B, BOOT_B = "checkout-api-r2-b", "uid-pod-b", "0b1c2d3e"


def at(second, width=1_000_000_000):
    """An observed bracket starting at 10:0m:ss on the fixture day (``second`` counts from 10:00:00)."""
    m, s = divmod(second, 60)
    return (f"2026-11-12T10:{m:02d}:{s:02d}.000000000Z", width)


def pod_b(mounts=("checkout-api-limits",), uid=UID_B):
    return mounting_pod(name=POD_B, uid=uid, mounts=mounts)


def reload_b(value, second, seq=31, uid=UID_B, **kw):
    return reload_(seq=seq, observed=at(second), pod=POD_B, uid=uid, value=value, boot=BOOT_B, **kw)


def reload_a(value, second, seq=35):
    return reload_(seq=seq, observed=at(second), value=value)


def other_key_reload(second, pod=POD_B, uid=UID_B, boot=BOOT_B):
    observation = log("CONFIG_RELOADED", 33, at(second), pod=pod, uid=uid, value="8", boot=boot)
    observation["attributes"]["fields"] = {"config_key": "pool.minConnections", "value": "8", "value_sha256": sha("8")}
    return observation


# C10: result digests of these cases under rule profiles 1-3, computed on 4b31563 (before D14 changed any code).
PINNED = {
    ("single", 1): "ca-investigation-result-sha256/0.2-provisional:65ff494c4dfcc2025ff44f05f1239ddf64d60da66aeba3a6f1ee5a6c587339b5",
    ("single", 2): "ca-investigation-result-sha256/0.2-provisional:3ad0fcb68b9014885b0553c99f7032639263e153f10c6ea093a10e6f928db488",
    ("single", 3): "ca-investigation-result-sha256/0.2-provisional:619dec7e7d15f3b8c296c705181d9db25adc8b619bb91faaee69f0f315b9226d",
    ("mixed", 1): "ca-investigation-result-sha256/0.2-provisional:d11a28160a4a0c12eb3cb2aae578548ab25d0eb40979fe4e25496e0ee787d905",
    ("mixed", 2): "ca-investigation-result-sha256/0.2-provisional:55ed647a8578a72d2c9f669cbdb6663c206771dd182e17a3064d430377238ff7",
    ("mixed", 3): "ca-investigation-result-sha256/0.2-provisional:c6270e61e7fb6932aaffce2bb16f8252e386af5f200de24bdbd28ac43108d688",
}


def mixed_spec():
    """The R2-E1 case: pod a's chain is complete; pod b, which mounts the same projection, reports 8 in force."""
    return spec5(pods=[mounting_pod(), pod_b()],
                 logs=[reload_(), symptom(), reload_(seq=31, pod=POD_B, uid=UID_B, value="8", boot=BOOT_B)])


class Base4(Base5):
    def run4(self, spec, **kw):
        return self.run_case(spec, 4, **kw)

    def consistency(self, inv):
        return self.prereq(inv, "consumption_consistent")

    def assert_resolved(self, inv):
        outcome = inv.result["outcome"]
        self.assertEqual((outcome["status"], outcome["mechanism"]), ("resolved", "config_limit_reduction"),
                         outcome["reasons"])
        self.assertEqual(self.consistency(inv)["result"], "satisfied")

    def assert_ambiguous(self, inv, reason):
        self.assert_not_confirmed(inv)
        h = self.hypothesis(inv)
        self.assertEqual(h["status"], "unresolved")
        self.assertEqual(h["contradictions"], [])          # ambiguity is never a contradiction
        p = self.consistency(inv)
        self.assertEqual((p["result"], p["reason"]), ("unknown", reason))
        self.assertIn(reason, inv.result["outcome"]["reasons"])
        for key in ("change_observed", "limit_reduced", "loaded_by_mounting_pod_after_change", "symptom_after_load"):
            self.assertEqual(self.prereq(inv, key)["result"], "satisfied", key)   # the chain itself still holds
        return p


class C1PositiveSinglePod(Base4):
    def test_single_pod_chain_resolves_under_rule_profile_4(self):
        inv = self.run4(spec5())
        self.assert_resolved(inv)
        self.assertEqual(inv.result["rule_versions"]["mechanism-catalog"], engine.CATALOG_VERSION_V2)
        self.assertEqual(inv.result["mechanism_catalog"]["version"], engine.CATALOG_VERSION_V2)
        p = self.consistency(inv)
        self.assertTrue(p["evidence_ids"] and p["orderings"])
        self.assertLessEqual(set(p["evidence_ids"]), set(inv.result["outcome"]["evidence_ids"]))

    def test_profile_4_results_are_deterministic(self):
        self.assertEqual(self.run4(spec5()).result_bytes, self.run4(spec5()).result_bytes)


class C2SameValueEverywhere(Base4):
    def test_several_pods_consuming_the_changed_value_resolve(self):
        inv = self.run4(spec5(pods=[mounting_pod(), pod_b()], logs=[reload_(), symptom(), reload_b("4", 140)]))
        self.assert_resolved(inv)

    def test_another_pod_that_converges_on_the_new_value_is_not_mixed(self):
        inv = self.run4(spec5(pods=[mounting_pod(), pod_b()],
                              logs=[reload_(), symptom(), reload_b("16", 125, seq=31), reload_b("4", 150, seq=32)]))
        self.assert_resolved(inv)


class C3ConflictingValues(Base4):
    def test_r2_e1_mixed_consumption_is_ambiguous_under_rule_profile_4(self):
        p = self.assert_ambiguous(self.run4(mixed_spec()), "mixed_configuration_consumption")
        cited = set(p["evidence_ids"])
        inv = self.run4(mixed_spec())
        kinds = {e["evidence_id"]: (e["observation_kind"], e["entity"]["name"]) for e in inv.result["timeline"]["entries"]}
        self.assertIn(("log_line", POD_B), {kinds[e] for e in cited})      # b's conflicting reload is cited
        self.assertIn(("pod", POD_B), {kinds[e] for e in cited})           # with the pod it is bound to
        self.assertIn(("log_line", POD), {kinds[e] for e in cited})        # and a's supporting chain

    def test_another_pod_that_moves_away_from_the_new_value_is_mixed(self):
        self.assert_ambiguous(self.run4(spec5(pods=[mounting_pod(), pod_b()],
                                              logs=[reload_(), symptom(), reload_b("4", 140, seq=31),
                                                    reload_b("8", 170, seq=32)])),
                              "mixed_configuration_consumption")


class C4ValueSupersededOnTheAffectedPod(Base4):
    def test_another_value_reloaded_between_load_and_symptom_breaks_the_chain(self):
        inv = self.run4(spec5(logs=[reload_(), reload_a("16", 160), symptom()]))
        self.assert_not_confirmed(inv)
        p = self.consistency(inv)
        self.assertEqual((p["result"], p["reason"]), ("unsatisfied", "value_superseded_before_symptom"))
        self.assertEqual(self.hypothesis(inv)["status"], "not_supported")

    def test_another_value_after_the_symptom_does_not_break_it(self):
        self.assert_resolved(self.run4(spec5(logs=[reload_(), symptom(), reload_a("16", 200, seq=45)])))

    def test_same_instance_sequence_orders_a_line_without_a_bracket(self):
        """D14 ordering: on one container instance, a conflicting line with no ``observed`` time between the
        load and the symptom by sequence number breaks the chain; before the load it is superseded."""
        inv = self.run4(spec5(logs=[reload_(), reload_(seq=35, observed=None, value="16"), symptom()]))
        p = self.consistency(inv)
        self.assertEqual((p["result"], p["reason"]), ("unsatisfied", "value_superseded_before_symptom"))
        self.assertIn(M.SEQUENCE_BASIS, {o["basis"] for o in p["orderings"]})
        self.assert_resolved(self.run4(spec5(logs=[reload_(seq=25, observed=None, value="16"), reload_(),
                                                    symptom()])))


class C5IncomparableOrdering(Base4):
    """Lines of another container instance of the chain pod (another ``boot``) are never sequence-ordered
    against the chain: only their brackets can order them."""
    OTHER_BOOT = "0f0e0d0c"

    def test_a_conflicting_reload_overlapping_the_symptom_is_unknown(self):
        inv = self.run4(spec5(logs=[reload_(), reload_(seq=5, observed=at(179, 3_000_000_000), value="16",
                                                       boot=self.OTHER_BOOT), symptom()]))
        self.assert_ambiguous(inv, "consumption_order_unknown")

    def test_a_conflicting_reload_without_a_bracket_is_unknown(self):
        inv = self.run4(spec5(logs=[reload_(), reload_(seq=5, observed=None, value="16", boot=self.OTHER_BOOT),
                                    symptom()]))
        self.assert_ambiguous(inv, "consumption_order_unknown")

    def test_sequence_numbers_never_order_two_instances(self):
        """seq 5 of another boot is not 'before' seq 30 of this one."""
        inv = self.run4(spec5(logs=[reload_(), reload_(seq=5, observed=None, value="16", boot=self.OTHER_BOOT),
                                    symptom()]))
        self.assertNotIn(M.SEQUENCE_BASIS, {o["basis"] for o in self.consistency(inv)["orderings"]})


class C6UnrelatedPodsAndKeys(Base4):
    def test_a_pod_that_does_not_mount_the_projection_is_not_relevant(self):
        self.assert_resolved(self.run4(spec5(pods=[mounting_pod(), pod_b(mounts=("other-limits",))],
                                             logs=[reload_(), symptom(), reload_b("8", 140)])))

    def test_another_configuration_key_is_not_relevant(self):
        self.assert_resolved(self.run4(spec5(pods=[mounting_pod(), pod_b()],
                                             logs=[reload_(), symptom(), other_key_reload(140),
                                                   other_key_reload(150, pod=POD, uid=POD_UID, boot="0a1b2c3d")])))


class C7HistoricalReloads(Base4):
    def test_a_start_up_load_written_before_collection_is_history(self):
        """The live R2 shape: CONFIG_LOADED of the old value at start-up (no ``observed`` time, written before
        the collector attached), then the reload of the new value on the same instance."""
        startup = log("CONFIG_LOADED", 2, None, value="16")
        self.assert_resolved(self.run4(spec5(logs=[startup, reload_(), symptom()])))

    def test_reloads_before_the_change_and_replaced_before_the_symptom_are_history(self):
        self.assert_resolved(self.run4(spec5(pods=[mounting_pod(), pod_b()],
                                             logs=[reload_a("16", 60, seq=20), reload_b("16", 70, seq=2), reload_(),
                                                   reload_b("4", 140, seq=31), symptom()])))

    def test_a_value_loaded_before_the_change_and_never_replaced_is_in_force(self):
        """D14 amendment: pod b loaded 16 before the change and never reloaded, so 16 was in force on b at a's
        symptom. That is mixed consumption, not history (it was 'history' in the first version of D14)."""
        self.assert_ambiguous(self.run4(spec5(pods=[mounting_pod(), pod_b()],
                                              logs=[reload_a("16", 60, seq=20), reload_b("16", 70), reload_(),
                                                    symptom()])),
                              "mixed_configuration_consumption")


class C8AmbiguousIdentity(Base4):
    def test_a_conflicting_reload_on_an_ambiguous_mounting_pod_is_unknown(self):
        pods = [mounting_pod(), pod_b(), pod_b(uid="uid-pod-b-2")]   # one name, two pod instances
        self.assert_ambiguous(self.run4(spec5(pods=pods, logs=[reload_(), symptom(), reload_b("8", 140)])),
                              "pod_identity_ambiguous")


class C9MissingEvidenceAndGaps(Base4):
    def test_no_reload_never_confirms(self):
        inv = self.run4(spec5(logs=[symptom()]))
        self.assert_not_confirmed(inv)
        self.assertEqual(self.consistency(inv)["reason"], "no_consumption_chain")

    def test_a_gap_on_the_configmap_or_log_acquisition_limits_the_mechanism(self):
        for query in ("k8s.configmaps", "k8s.pods.log"):
            with self.subTest(query=query):
                outcome = self.outcome(spec5(), 4, partial=[("k8s-a", query)])
                self.assertEqual(outcome["status"], "abstained")
                self.assertIn("limiting_evidence_gaps", outcome["reasons"])

    def test_a_change_without_a_bracket_or_outside_the_window_never_confirms(self):
        for change in (cm_change(observed=None), cm_change(observed=("2026-11-12T09:50:00.000000000Z", 1_000_000_000))):
            with self.subTest(change=change["times"][0]["raw"]):
                self.assert_not_confirmed(self.run4(spec5(change=change)))

    def test_a_symptom_before_the_change_is_still_a_contradiction(self):
        inv = self.run4(spec5(logs=[symptom(seq=10, observed=at(60)), reload_(), symptom()]))
        self.assertEqual(self.hypothesis(inv)["status"], "contradicted")


class C10HistoricalProfiles(Base5):
    def test_rule_profiles_1_to_3_are_byte_identical_to_before_d14(self):
        for (case, profile), digest in sorted(PINNED.items()):
            spec = spec5() if case == "single" else mixed_spec()
            with self.subTest(case=case, rule_profile=profile):
                self.assertEqual(self.run_case(spec, profile).result["result_digest"], digest)

    def test_rule_profile_3_keeps_its_historical_r2_e1_behaviour(self):
        """Profile 3 is unchanged: R2-E1 still resolves there. Only profile 4 changes the outcome."""
        self.assertEqual(self.run_case(mixed_spec(), 3).result["outcome"]["status"], "resolved")
        prereqs = {p["key"] for p in self.hypothesis(self.run_case(mixed_spec(), 3))["prerequisites"]}
        self.assertNotIn("consumption_consistent", prereqs)

    def test_profiles_1_to_3_still_pin_catalog_0_1(self):
        for profile in (1, 2, 3):
            self.assertEqual(engine.required_rule_versions(profile)["mechanism-catalog"], engine.CATALOG_VERSION)
        self.assertEqual(M.catalog_record(engine.CATALOG_VERSION), M.CATALOG)
        self.assertNotIn("added_prerequisites", M.CATALOG)


class C11UnknownVersionsRefused(unittest.TestCase):
    def bundle(self, fx, name):
        tmp = Path(tempfile.mkdtemp(prefix="ca-d14-versions-"))
        self.addCleanup(shutil.rmtree, tmp, True)
        B.write(tmp / name, "ca-configmap-tests", fx.registry_record, fx.plan_record, fx.clocks, fx.batches(spec5()))
        return B.load(tmp / name)

    def refused(self, fx, code):
        with self.assertRaises(Exception) as ctx:
            C.investigate_offline(self.bundle(fx, "b"))
        self.assertIn(code, repr(ctx.exception) + repr(ctx.exception.__cause__))

    def test_unknown_catalog_and_profile_versions_are_refused(self):
        for catalog in ("ca-mechanism-catalog/0.3-provisional", "ca-mechanism-catalog/0.2"):
            fx = Fixture5(4)
            fx.plan_record["rule_versions"] = {**fx.plan_record["rule_versions"], "mechanism-catalog": catalog}
            fx.plan = pl.RunPlan.from_record(fx.plan_record, fx.registry)   # batches bind the mutated plan
            with self.subTest(catalog=catalog):
                self.refused(fx, "rule_versions_mismatch")
        with self.assertRaises(ValueError):
            engine.required_rule_versions(5)
        self.assertIsNone(engine.rule_profile({**engine.required_rule_versions(4),
                                               "timeline-rules": engine.TIMELINE_RULES_VERSION_V2}))

    def test_rule_profile_4_needs_contract_profile_5(self):
        fx = Fixture5(4, kinds=ev.KIND_REGISTRY_VERSION_V4)
        tmp = Path(tempfile.mkdtemp(prefix="ca-d14-kinds-"))
        self.addCleanup(shutil.rmtree, tmp, True)
        B.write(tmp / "b", "ca-configmap-tests", fx.registry_record, fx.plan_record, fx.clocks,
                fx.batches({("k8s-a", "k8s.pods"): [mounting_pod()], ("k8s-a", "k8s.pods.log"): [symptom()]}))
        with self.assertRaises(Exception) as ctx:
            C.investigate_offline(B.load(tmp / "b"))
        self.assertIn("rule_profile_unsupported", repr(ctx.exception) + repr(ctx.exception.__cause__))



# ----------------------------------------------------------------------------------- D14 amendment
OTHER_BOOT = "0f0e0d0c"


def mark(observation, n):
    """Give a line a unique ``event`` stamp (runtime clock, continuity unknown: it never orders anything) so a
    test can find its evidence ID in the result's timeline."""
    observation["times"][0]["raw"] = f"2026-11-12T10:03:00.{n:03d}Z"
    return observation


def symptom_at(second, seq, **kw):
    return symptom(seq=seq, observed=at(second), **kw)


def symptom_b(second, seq):
    return symptom(seq=seq, observed=at(second), pod=POD_B, uid=UID_B, boot=BOOT_B)


class AmendmentBase(Base4):
    def eid(self, inv, n):
        ids = {e["evidence_id"] for e in inv.result["timeline"]["entries"]
               if e["timestamp_kind"] == "event" and e["raw"] == f"2026-11-12T10:03:00.{n:03d}Z"}
        self.assertEqual(len(ids), 1)
        return ids.pop()

    def bases(self, inv):
        return {(o["order"], o["basis"]) for o in self.consistency(inv)["orderings"]}

    def assert_cited(self, inv, n, basis=None):
        """The marked line is cited by ``consumption_consistent`` with at least one ordering (of ``basis``)."""
        eid = self.eid(inv, n)
        p = self.consistency(inv)
        self.assertIn(eid, p["evidence_ids"])
        mine = [o for o in p["orderings"] if eid in (o["a"], o["b"])]
        self.assertTrue(mine)
        if basis is not None:
            self.assertIn(basis, {o["basis"] for o in mine})


class A1SequenceTimeConflicts(AmendmentBase):
    CONFLICT = ("unordered", M.SEQUENCE_TIME_CONFLICT)

    def test_probe_1_lower_sequence_but_strictly_between_load_and_symptom_in_time(self):
        """Reported probe 1: seq 25 < load seq 30, but its bracket is strictly after the load and before the
        symptom. It resolved before the amendment; now the conflict is unknown and cited."""
        inv = self.run4(spec5(logs=[reload_(), mark(reload_(seq=25, observed=at(160), value="16"), 1), symptom()]))
        self.assert_ambiguous(inv, "consumption_order_unknown")
        self.assertIn(self.CONFLICT, self.bases(inv))
        self.assert_cited(inv, 1, M.SEQUENCE_TIME_CONFLICT)

    def test_probe_2_sequence_between_but_strictly_before_the_load_in_time(self):
        """Reported probe 2: seq 35 between load and symptom, but its bracket is strictly before the load (and
        after the change). It was rejected without uncertainty before the amendment."""
        inv = self.run4(spec5(logs=[reload_(), mark(reload_(seq=35, observed=at(140), value="16"), 2), symptom()]))
        self.assert_ambiguous(inv, "consumption_order_unknown")
        self.assertIn(self.CONFLICT, self.bases(inv))
        self.assert_cited(inv, 2, M.SEQUENCE_TIME_CONFLICT)

    def test_a_conflict_between_the_chain_load_and_symptom_is_unknown(self):
        """The chain itself: time orders load < symptom, but the symptom's sequence number is lower."""
        inv = self.run4(spec5(logs=[reload_(seq=30), symptom(seq=20)]))
        self.assert_ambiguous(inv, "consumption_order_unknown")
        self.assertIn(self.CONFLICT, self.bases(inv))

    def test_a_conflict_is_not_hidden_by_the_after_symptom_filter(self):
        """Strictly after the symptom in time but lower in sequence than the load: never filtered out."""
        inv = self.run4(spec5(logs=[reload_(), symptom(), mark(reload_(seq=25, observed=at(200), value="16"), 3)]))
        self.assert_ambiguous(inv, "consumption_order_unknown")
        self.assert_cited(inv, 3, M.SEQUENCE_TIME_CONFLICT)

    def test_a_conflict_is_not_hidden_by_another_clean_chain(self):
        """Two loads of 4 on pod a (seq 30 at 10:02:30, seq 36 at 10:02:45). The line 16 (seq 25 at 10:02:35)
        is consistent with the second load (superseded) but contradicts the first: the clean second chain
        must not hide it."""
        inv = self.run4(spec5(logs=[reload_(), mark(reload_(seq=25, observed=at(155), value="16"), 4),
                                    reload_(seq=36, observed=at(165)), symptom()]))
        self.assert_ambiguous(inv, "consumption_order_unknown")
        self.assert_cited(inv, 4, M.SEQUENCE_TIME_CONFLICT)


class A2AgreementAndMissingBrackets(AmendmentBase):
    def test_sequence_and_time_agree_before_the_load_superseded_and_cited(self):
        inv = self.run4(spec5(logs=[mark(reload_(seq=25, observed=at(140), value="16"), 5), reload_(), symptom()]))
        self.assert_resolved(inv)
        self.assert_cited(inv, 5, "same_domain")     # time decides when it agrees with the sequence
        self.assertNotIn(M.SEQUENCE_TIME_CONFLICT, {b for _, b in self.bases(inv)})

    def test_sequence_and_time_agree_after_the_symptom_cited(self):
        inv = self.run4(spec5(logs=[reload_(), symptom(), mark(reload_(seq=45, observed=at(200), value="16"), 6)]))
        self.assert_resolved(inv)
        self.assert_cited(inv, 6, "same_domain")

    def test_a_line_without_a_bracket_is_ordered_by_sequence_and_cited(self):
        inv = self.run4(spec5(logs=[mark(reload_(seq=25, observed=None, value="16"), 7), reload_(), symptom()]))
        self.assert_resolved(inv)
        self.assert_cited(inv, 7, M.SEQUENCE_BASIS)

    def test_an_overlapping_bracket_is_ordered_by_sequence(self):
        """Overlapping the load in time (unordered), lower in sequence: superseded, by sequence."""
        inv = self.run4(spec5(logs=[mark(reload_(seq=25, observed=at(149, 3_000_000_000), value="16"), 8),
                                    reload_(), symptom()]))
        self.assert_resolved(inv)
        self.assert_cited(inv, 8, M.SEQUENCE_BASIS)

    def test_an_overlapping_bracket_between_by_sequence_breaks_the_chain(self):
        inv = self.run4(spec5(logs=[reload_(), mark(reload_(seq=35, observed=at(179, 3_000_000_000), value="16"), 9),
                                    symptom()]))
        p = self.consistency(inv)
        self.assertEqual((p["result"], p["reason"]), ("unsatisfied", "value_superseded_before_symptom"))
        self.assert_cited(inv, 9, M.SEQUENCE_BASIS)

    def test_another_boot_is_never_sequence_ordered(self):
        inv = self.run4(spec5(logs=[reload_(), mark(reload_(seq=5, observed=None, value="16", boot=OTHER_BOOT), 10),
                                    symptom()]))
        self.assert_ambiguous(inv, "consumption_order_unknown")
        self.assert_cited(inv, 10)
        self.assertNotIn(M.SEQUENCE_BASIS, {b for _, b in self.bases(inv)})


class B1Convergence(AmendmentBase):
    """Pod b mounts the projection and runs 8 from 10:02:20; pod a's symptom is at [10:03:00, 10:03:01]."""

    def run_b(self, second, width=1_000_000_000):
        return self.run4(spec5(pods=[mounting_pod(), pod_b()],
                               logs=[reload_(), symptom(), mark(reload_b("8", 140, seq=31), 11),
                                     mark(reload_(seq=32, observed=at(second, width), pod=POD_B, uid=UID_B, value="4",
                                                  boot=BOOT_B), 12)]))

    def test_convergence_before_the_symptom_supersedes_and_is_cited(self):
        inv = self.run_b(170)
        self.assert_resolved(inv)
        self.assert_cited(inv, 11)          # the superseded value
        self.assert_cited(inv, 12)          # the replacement, ordered before the symptom

    def test_convergence_during_the_symptom_is_unknown(self):
        """The replacement's bracket overlaps the symptom: it cannot be shown to precede it."""
        inv = self.run_b(179, 3_000_000_000)
        self.assert_ambiguous(inv, "consumption_order_unknown")
        self.assert_cited(inv, 11)

    def test_convergence_after_the_symptom_is_mixed(self):
        """Reported probe 3: b converges only at 10:04:00. It resolved before the amendment."""
        inv = self.run_b(240)
        self.assert_ambiguous(inv, "mixed_configuration_consumption")
        self.assert_cited(inv, 11)

    def test_moving_away_after_the_symptom_is_not_mixed(self):
        """b runs 4 before the symptom and loads 8 only after it: not in force at the symptom."""
        inv = self.run4(spec5(pods=[mounting_pod(), pod_b()],
                              logs=[reload_(), symptom(), reload_b("4", 140, seq=31),
                                    mark(reload_b("8", 200, seq=32), 13)]))
        self.assert_resolved(inv)
        self.assert_cited(inv, 13)

    def test_a_start_up_value_never_replaced_is_never_confirmed(self):
        """b's start-up load of 16 has no bracket and b never reloads: unknown, not confirmed."""
        startup_b = mark(log("CONFIG_LOADED", 2, None, pod=POD_B, uid=UID_B, value="16", boot=BOOT_B), 14)
        inv = self.run4(spec5(pods=[mounting_pod(), pod_b()], logs=[reload_(), symptom(), startup_b]))
        self.assert_ambiguous(inv, "consumption_order_unknown")
        self.assert_cited(inv, 14)

    def test_a_start_up_value_replaced_before_the_symptom_is_history(self):
        startup_b = mark(log("CONFIG_LOADED", 2, None, pod=POD_B, uid=UID_B, value="16", boot=BOOT_B), 15)
        inv = self.run4(spec5(pods=[mounting_pod(), pod_b()],
                              logs=[reload_(), symptom(), startup_b, reload_b("4", 140, seq=31)]))
        self.assert_resolved(inv)
        self.assert_cited(inv, 15, M.SEQUENCE_BASIS)


class B2SeveralChains(AmendmentBase):
    def test_a_value_change_between_two_symptoms_of_one_pod_is_mixed(self):
        """Pod a: load 4, symptom at 10:03:00 under 4, reload of 16 at 10:03:15, symptom at 10:03:30 under 16."""
        inv = self.run4(spec5(logs=[reload_(), symptom(), mark(reload_a("16", 195, seq=42), 16),
                                    symptom_at(210, 45)]))
        self.assert_ambiguous(inv, "mixed_configuration_consumption")
        self.assert_cited(inv, 16)

    def test_a_later_clean_chain_does_not_hide_an_earlier_unknown_symptom(self):
        """Symptom 1 (10:03:00) cannot be ordered against a 16 from another boot overlapping it; a second load of 4
        at 10:03:15 makes symptom 2 (10:03:30) clean. The earlier ambiguity stays."""
        inv = self.run4(spec5(logs=[reload_(), symptom(),
                                    mark(reload_(seq=5, observed=at(179, 3_000_000_000), value="16",
                                                 boot=OTHER_BOOT), 17),
                                    reload_a("4", 195, seq=43), symptom_at(210, 45)]))
        self.assert_ambiguous(inv, "consumption_order_unknown")
        self.assert_cited(inv, 17)

    def test_another_pod_with_its_own_chain_still_counts_at_this_symptom(self):
        """b has its own complete chain (4 at 10:03:10, symptom at 10:03:20), but ran 8 at a's symptom."""
        inv = self.run4(spec5(pods=[mounting_pod(), pod_b()],
                              logs=[reload_(), symptom(), mark(reload_b("8", 140, seq=31), 18),
                                    reload_b("4", 190, seq=33), symptom_b(200, 35)]))
        self.assert_ambiguous(inv, "mixed_configuration_consumption")
        self.assert_cited(inv, 18)

    def test_two_pods_with_clean_chains_resolve(self):
        inv = self.run4(spec5(pods=[mounting_pod(), pod_b()],
                              logs=[reload_(), symptom(), reload_b("4", 140, seq=31), symptom_b(200, 35)]))
        self.assert_resolved(inv)



# ------------------------------------------------------------------------- D14 final correctness amendment
PROBE_6_VARIANTS = [(seq, second) for seq in range(20, 31) for second in (145, 150, 155)]   # 33 variants


def probe_5():
    """A conflicting 16 on the chain pod whose bracket [10:01:30, 10:01:31] is strictly before the change but whose
    seq 35 lies between the reload's 30 and the symptom's 40."""
    return spec5(logs=[reload_(), mark(reload_(seq=35, observed=at(90), value="16"), 51), symptom()])


def probe_6(seq, second, reverse=False):
    """Pod b loads 8 (seq 31, 10:02:20). Replacement R1 = 4 (seq 40, at ``second``) supersedes it before a's
    symptom; replacement R2 = 4 (seq ``seq`` <= 30, 10:02:40) is later in time but lower in sequence than the 8."""
    logs = [reload_(), symptom(), mark(reload_b("8", 140, seq=31), 61), reload_b("4", second, seq=40),
            mark(reload_b("4", 160, seq=seq), 62)]
    return spec5(pods=[mounting_pod(), pod_b()], logs=list(reversed(logs)) if reverse else logs)


def _reversed_context(original):
    """A ``_Context.__init__`` that iterates every per-pod evidence list in reverse order."""
    def init(self, inp):
        original(self, inp)
        for table in (self.logs_by_key, self.pods_by_key):
            for key in table:
                table[key] = list(reversed(table[key]))
    return init


class A3FinalCorrections(AmendmentBase):
    CONFLICT = ("unordered", M.SEQUENCE_TIME_CONFLICT)

    def test_probe_5_a_line_before_the_change_is_never_filtered_out(self):
        """Reported defect 1 (final verification of 5fa6c60): ``_not_before`` dropped this line on the chain pod,
        so its sequence/time conflict was never seen and the case resolved."""
        inv = self.run4(probe_5())
        self.assert_ambiguous(inv, "consumption_order_unknown")
        self.assertIn(self.CONFLICT, self.bases(inv))
        self.assert_cited(inv, 51, M.SEQUENCE_TIME_CONFLICT)

    def test_probe_6_no_replacement_conceals_a_conflict_in_any_variant(self):
        """Reported defect 2: the loop stopped at the first superseding replacement; 21 of these 33 variants
        resolved. Now every variant is unknown, with the 8 and the conflicting replacement cited."""
        for seq, second in PROBE_6_VARIANTS:
            with self.subTest(r2_seq=seq, r1_second=second):
                inv = self.run4(probe_6(seq, second))
                self.assert_ambiguous(inv, "consumption_order_unknown")
                self.assertIn(self.CONFLICT, self.bases(inv))
                self.assert_cited(inv, 61, M.SEQUENCE_TIME_CONFLICT)
                self.assert_cited(inv, 62, M.SEQUENCE_TIME_CONFLICT)

    def test_evidence_iteration_order_never_changes_the_result(self):
        """With every per-pod list the rule iterates reversed, the result is byte-identical. With the input
        observations reversed, the bundle (and so the result's ``inputs`` binding and digest) differs, but every
        hypothesis (prerequisites, citations, orderings) and the outcome are identical."""
        cases = [("probe 5", probe_5(), probe_5()), ("mixed", mixed_spec(), mixed_spec()),
                 ("single", spec5(), spec5())]
        cases += [(f"probe 6 {seq}/{second}", probe_6(seq, second), probe_6(seq, second, reverse=True))
                  for seq, second in PROBE_6_VARIANTS]
        for name, spec, reversed_input in cases:
            with self.subTest(case=name):
                base = self.run4(spec)
                other = self.run4(reversed_input).result
                self.assertEqual((other["hypotheses"], other["outcome"]),
                                 (base.result["hypotheses"], base.result["outcome"]))
                with mock.patch.object(M._Context, "__init__", _reversed_context(M._Context.__init__)):
                    self.assertEqual(self.run4(spec).result_bytes, base.result_bytes)


if __name__ == "__main__":
    unittest.main()
