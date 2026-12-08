"""CA-P2-007c R2 (decision D13): the engine on contract profile 5 (observation kinds 0.5), unchanged causal rules.

All evidence is synthetic, developer-authored internal validation. It stands in for what the recording 0.8 converter
derives: a ``configmap_change`` with a collector ``observed`` bracket, a pod that mounts the projection, and
``CONFIG_RELOADED`` / ``POOL_EXHAUSTED`` lines read through ``pods/log`` (log template catalog 0.2), each with its
own collector bracket. The existing ``config_limit_reduction`` mechanism is evaluated as it is.

Covers the D13 mandatory tests G1-G6 and G8-G12 at the engine level (G7 and G13 are recording and database tests):
- kinds 0.5 accepted under rule profiles 2 and 3, unsupported combinations refused (G1, G2);
- 0.1-0.4 records byte-identical under a 0.5 plan; 0.5 records refused under older plans (G3);
- no bracket, a bracket outside or crossing the plan window, overlapping brackets, a wrong digest, a wrong pod
  identity or a non-mounting pod, and a symptom before the change never confirm a cause (G4-G6, G8-G10);
- a valid change, its consumption and a later symptom resolve to ``config_limit_reduction`` (G11, offline);
- the same bundle twice gives byte-identical results (G12, offline).
"""

import hashlib
import shutil
import tempfile
import unittest
from pathlib import Path

import test_ordering_rules as T
from test_pod_log_engine import Fixture4
from cloud_autopsy.app import bundle as B
from cloud_autopsy.app import create as C
from cloud_autopsy.contracts import canonical
from cloud_autopsy.contracts import evidence as ev
from cloud_autopsy.contracts import plan as pl
from cloud_autopsy.contracts.errors import ContractError
from cloud_autopsy.engine import inputs as engine_inputs

V5 = ev.KIND_REGISTRY_VERSION_V5
RUNTIME = "k8s-container-runtime"
POD_UID = "uid-pod-a"
POD = "checkout-api-r2-a"
CM_NAME = "checkout-api-limits"
KEY = "pool.maxConnections"


def sha(text):
    return hashlib.sha256(text.encode()).hexdigest()


def cm_change(after="4", before="16", observed=("2026-11-12T10:02:00.000000000Z", 2_000_000_000), domain=T.COL,
              uid="uid-cm-a", rv="5001", name=CM_NAME, scope="a"):
    """As recording 0.8 derives it: the ``event`` time is the same collector bracket as ``observed``."""
    times = []
    if observed:
        times = [T.stamp("event", observed[0], domain, observed[1]), T.stamp("observed", observed[0], domain, observed[1])]
    else:
        times = [T.stamp("event", "2026-11-12T10:02:00Z", T.SRV)]
    return T.obs("configmap_change", f"k8s:configmap/ca-demo/{name}@{rv}#{KEY}", uid, rv, "ConfigMap", name, times,
                 {"data_key": KEY, "before_value": before, "after_value": after, "before_value_sha256": sha(before),
                  "after_value_sha256": sha(after), "previous_resource_version": "4990"}, scope)


def mounting_pod(name=POD, uid=POD_UID, mounts=(CM_NAME,), observed=None):
    times = [T.stamp("event", "2026-11-12T09:55:00Z", T.SRV)]
    if observed:
        times.append(T.stamp("observed", observed[0], T.COL, observed[1]))
    return T.obs("pod", f"k8s:pod/ca-demo/{name}@4001", uid, "4001", "Pod", name, times,
                 {"owner_replicaset": "checkout-api-r2", "node": "node-1", "restart_count": 0,
                  "configmap_volumes": [{"configmap": m, "mount_path": "/etc/ca-limits", "sub_path": False}
                                        for m in mounts]})


def log(template, seq, observed, pod=POD, uid=POD_UID, value="4", digest=None, boot="0a1b2c3d"):
    if template in ("CONFIG_LOADED", "CONFIG_RELOADED"):
        fields = {"config_key": KEY, "value": value, "value_sha256": digest or sha(value)}
    elif template == "POOL_EXHAUSTED":
        fields = {"pool": "checkout-db", "in_use": "8", "max": "4"}
    else:
        fields = {}
    times = [T.stamp("event", "2026-11-12T10:03:00.5Z", RUNTIME, None)]
    if observed:
        times.append(T.stamp("observed", observed[0], T.COL, observed[1]))
    return T.obs("log_line", f"k8s:pods/log/ca-demo/{pod}/checkout-api#{boot}.{seq}", uid, f"{boot}.{seq}", "Pod", pod,
                 times, {"pod": pod, "template": template, "fields": fields, "container": "checkout-api",
                         "boot": boot, "seq": seq})


def reload_(seq=30, observed=("2026-11-12T10:02:30.000000000Z", 1_000_000_000), **kw):
    return log("CONFIG_RELOADED", seq, observed, **kw)


def symptom(seq=40, observed=("2026-11-12T10:03:00.000000000Z", 1_000_000_000), **kw):
    return log("POOL_EXHAUSTED", seq, observed, **kw)


class Fixture5(Fixture4):
    """Profile 5: profile 4 plus the declared projection ConfigMap acquisition ``k8s.configmaps``."""

    def __init__(self, rule_profile=3, kinds=V5, **kw):
        super().__init__(rule_profile, **kw)
        self.kinds = kinds
        for source in self.registry_record["sources"]:
            if source["source_kind"] == "kubernetes_api":
                source["query_ids"] = sorted(source["query_ids"] + ["k8s.configmaps"])
        self.registry = T.SourceRegistry.from_record(self.registry_record)
        self.acquisitions = [(f"k8s-{s}", q) for s in T.SCOPES
                             for q in ("k8s.configmaps", "k8s.deployments", "k8s.pods", "k8s.pods.log")]
        self.plan_record.update(registry_digest=self.registry.digest, contract_versions=pl.required_contract_versions(kinds),
                                expected_acquisitions=[{"source_id": s, "query_id": q, "mandatory": True}
                                                       for s, q in self.acquisitions])
        self.plan = pl.RunPlan.from_record(self.plan_record, self.registry)


def spec5(change=None, pods=None, logs=None):
    return {("k8s-a", "k8s.configmaps"): [change or cm_change()],
            ("k8s-a", "k8s.pods"): pods if pods is not None else [mounting_pod()],
            ("k8s-a", "k8s.pods.log"): logs if logs is not None else [reload_(), symptom()]}


class Base5(unittest.TestCase):
    def run_case(self, observations, rule_profile=3, partial=(), **fixture):
        fx = Fixture5(rule_profile, **fixture)
        tmp = Path(tempfile.mkdtemp(prefix="ca-cm-engine-"))
        self.addCleanup(shutil.rmtree, tmp, True)
        B.write(tmp / "bundle", "ca-configmap-tests", fx.registry_record, fx.plan_record, fx.clocks,
                fx.batches(observations, partial))
        return C.investigate_offline(B.load(tmp / "bundle"))

    def outcome(self, observations, rule_profile=3, **kw):
        return self.run_case(observations, rule_profile, **kw).result["outcome"]

    def hypothesis(self, inv):
        return next(h for h in inv.result["hypotheses"] if h["mechanism"] == "config_limit_reduction"
                    and h["change_evidence_id"])

    def prereq(self, inv, key):
        return next(p for p in self.hypothesis(inv)["prerequisites"] if p["key"] == key)

    def assert_not_confirmed(self, inv):
        self.assertEqual(inv.result["outcome"]["status"], "abstained")
        self.assertNotEqual(self.hypothesis(inv)["status"], "supported")


class PositiveAttribution(Base5):
    def test_g11_change_consumption_symptom_resolve_under_rule_profile_3(self):
        inv = self.run_case(spec5())
        outcome = inv.result["outcome"]
        self.assertEqual((outcome["status"], outcome["mechanism"]), ("resolved", "config_limit_reduction"))
        cited = set(outcome["evidence_ids"])
        kinds = {e["evidence_id"]: e["observation_kind"] for e in inv.result["timeline"]["entries"]}
        self.assertEqual(sorted({kinds[e] for e in cited}), ["configmap_change", "log_line", "pod"])
        for key in ("change_observed", "limit_reduced", "loaded_by_mounting_pod_after_change", "symptom_after_load"):
            self.assertEqual(self.prereq(inv, key)["result"], "satisfied", key)

    def test_g1_kinds_0_5_accepted_under_rule_profiles_2_and_3(self):
        for profile in (2, 3):
            with self.subTest(rule_profile=profile):
                self.assertEqual(self.outcome(spec5(), profile)["status"], "resolved")

    def test_rule_profile_1_cannot_order_and_abstains(self):
        outcome = self.outcome(spec5(), 1)
        self.assertEqual(outcome["status"], "abstained")
        self.assertIn("ordering_unknown", outcome["reasons"])

    def test_g12_offline_replay_is_byte_identical(self):
        first, second = self.run_case(spec5()), self.run_case(spec5())
        self.assertEqual(first.result_bytes, second.result_bytes)


class VersionCompatibility(unittest.TestCase):
    """G2 and G3: exact versions only; earliest-compatible labelling; refusal of 0.5 records by older plans."""

    REGISTRY = Fixture5().registry

    def observe(self, observation, kinds, source="k8s-a"):
        return ev.observe(observation, source_id=source, registry=self.REGISTRY, kind_registry_version=kinds)

    def test_g3_every_older_record_is_byte_identical_and_keeps_its_label_under_0_5(self):
        samples = [(T.rollout(), ev.KIND_REGISTRY_VERSION_V3), (T.pod(), ev.KIND_REGISTRY_VERSION_V3),
                   (T.rollout(observed=None), ev.KIND_REGISTRY_VERSION), (log("POOL_EXHAUSTED", 3, None), None),
                   (reload_(), None), (cm_change(observed=None), ev.KIND_REGISTRY_VERSION),
                   (mounting_pod(), ev.KIND_REGISTRY_VERSION)]
        for observation, since in samples:
            with self.subTest(kind=observation["observation_kind"]):
                old_versions = [v for v in (ev.KIND_REGISTRY_VERSION, ev.KIND_REGISTRY_VERSION_V2,
                                            ev.KIND_REGISTRY_VERSION_V3, ev.KIND_REGISTRY_VERSION_V4)]
                accepted = []
                for version in old_versions:
                    try:
                        accepted.append(self.observe(observation, version))
                    except ContractError:
                        pass
                self.assertTrue(accepted)
                under5 = self.observe(observation, V5)
                for record in accepted:
                    self.assertEqual(canonical.canonical_bytes(record.to_record()),
                                     canonical.canonical_bytes(under5.to_record()))
                if since:
                    self.assertEqual(under5.kind_registry_version, since)
                self.assertNotEqual(under5.kind_registry_version, V5)

    def test_a_bracketed_configmap_change_is_labelled_0_5_and_refused_by_every_older_plan(self):
        record = self.observe(cm_change(), V5)
        self.assertEqual(record.kind_registry_version, V5)
        for version in (ev.KIND_REGISTRY_VERSION, ev.KIND_REGISTRY_VERSION_V2, ev.KIND_REGISTRY_VERSION_V3,
                        ev.KIND_REGISTRY_VERSION_V4):
            with self.subTest(plan=version):
                with self.assertRaises(ContractError):
                    self.observe(cm_change(), version)
                with self.assertRaises(ContractError):
                    ev.ObservedEvidence.from_record(record.to_record(), self.REGISTRY, version)
        self.assertEqual(ev.ObservedEvidence.from_record(record.to_record(), self.REGISTRY, V5).content_digest,
                         record.content_digest)

    def test_g2_unknown_and_unsupported_versions_are_refused(self):
        with self.assertRaises(ContractError):
            self.observe(cm_change(), "ca-observation-kinds/0.6-provisional")
        with self.assertRaises(ContractError):
            pl.required_contract_versions("ca-observation-kinds/0.6-provisional")
        record = Fixture5().plan_record
        record["contract_versions"] = {**record["contract_versions"],
                                       "observation-kinds": "ca-observation-kinds/0.6-provisional"}
        with self.assertRaises(ContractError):
            pl.RunPlan.from_record(record, Fixture5().registry)
        self.assertEqual(engine_inputs.OBSERVED_KIND_REGISTRY_VERSIONS,
                         (ev.KIND_REGISTRY_VERSION_V3, ev.KIND_REGISTRY_VERSION_V4, V5))

    def test_g2_rule_profiles_2_and_3_refuse_plans_without_observed_brackets(self):
        tmp = Path(tempfile.mkdtemp(prefix="ca-cm-versions-"))
        self.addCleanup(shutil.rmtree, tmp, True)
        for profile in (2, 3):
            fx = T.Fixture(profile, kinds=ev.KIND_REGISTRY_VERSION_V2)
            B.write(tmp / f"bundle-{profile}", "ca-configmap-tests", fx.registry_record, fx.plan_record, fx.clocks,
                    fx.batches({}))
            with self.subTest(rule_profile=profile), self.assertRaises(Exception) as ctx:
                C.investigate_offline(B.load(tmp / f"bundle-{profile}"))
            self.assertIn("rule_profile_unsupported", repr(ctx.exception) + repr(ctx.exception.__cause__))

    def test_mixed_collector_clock_domains_are_still_refused(self):
        tmp = Path(tempfile.mkdtemp(prefix="ca-cm-mixed-"))
        self.addCleanup(shutil.rmtree, tmp, True)
        fx = Fixture5(3, domains=(T.COL, T.COL2, T.SRV, RUNTIME))
        B.write(tmp / "bundle", "ca-configmap-tests", fx.registry_record, fx.plan_record, fx.clocks,
                fx.batches(spec5(change=cm_change(domain=T.COL2))))
        with self.assertRaises(Exception) as ctx:
            C.investigate_offline(B.load(tmp / "bundle"))
        self.assertIn("observed_clock_domains_mixed", repr(ctx.exception) + repr(ctx.exception.__cause__))


class NoConfirmation(Base5):
    def test_g4_a_change_without_an_observed_bracket_cannot_establish_the_cause(self):
        inv = self.run_case(spec5(change=cm_change(observed=None)))
        self.assert_not_confirmed(inv)
        self.assertEqual(self.prereq(inv, "change_observed")["reason"], "outside_plan_window")

    def test_g5_a_bracket_outside_or_crossing_the_plan_window_cannot_establish_the_cause(self):
        for name, bracket in (("before the window", ("2026-11-12T09:58:00.000000000Z", 1_000_000_000)),
                              ("crossing the start", ("2026-11-12T09:59:59.000000000Z", 2_000_000_000)),
                              ("crossing the end", ("2026-11-12T10:09:59.500000000Z", 1_000_000_000))):
            with self.subTest(case=name):
                inv = self.run_case(spec5(change=cm_change(observed=bracket)))
                self.assert_not_confirmed(inv)
                self.assertEqual(self.prereq(inv, "change_observed")["result"], "unsatisfied")

    def test_g6_overlapping_change_and_reload_brackets_stay_uncertain(self):
        for name, change, reload_bracket in (
                ("reload inside the change bracket", ("2026-11-12T10:02:00.000000000Z", 60_000_000_000),
                 ("2026-11-12T10:02:30.000000000Z", 1_000_000_000)),
                ("reload overlapping the end", ("2026-11-12T10:02:00.000000000Z", 2_000_000_000),
                 ("2026-11-12T10:02:01.000000000Z", 5_000_000_000))):
            with self.subTest(case=name):
                inv = self.run_case(spec5(change=cm_change(observed=change),
                                          logs=[reload_(observed=reload_bracket), symptom()]))
                self.assert_not_confirmed(inv)
                self.assertEqual(self.prereq(inv, "loaded_by_mounting_pod_after_change")["reason"], "ordering_unknown")
                self.assertIn("ordering_unknown", inv.result["outcome"]["reasons"])

    def test_g6_a_reload_without_a_bracket_is_never_ordered(self):
        inv = self.run_case(spec5(logs=[reload_(observed=None), symptom()]))
        self.assert_not_confirmed(inv)

    def test_g8_reloads_with_the_wrong_digest_or_value_do_not_confirm(self):
        for name, line in (("old value", reload_(value="16")),
                           ("another value", reload_(value="8")),
                           ("loaded the old value only", log("CONFIG_LOADED", 2, ("2026-11-12T10:02:30.000000000Z",
                                                                                   1_000_000_000), value="16"))):
            with self.subTest(case=name):
                inv = self.run_case(spec5(logs=[line, symptom()]))
                self.assert_not_confirmed(inv)
                self.assertEqual(self.prereq(inv, "loaded_by_mounting_pod_after_change")["reason"],
                                 "no_load_of_new_value_observed")

    def test_g8_a_reload_before_the_change_does_not_confirm(self):
        early = reload_(observed=("2026-11-12T10:01:00.000000000Z", 1_000_000_000))
        inv = self.run_case(spec5(logs=[early, symptom()]))
        self.assert_not_confirmed(inv)

    def test_g9_wrong_pod_identity_or_mount_does_not_confirm(self):
        cases = {
            "the pod does not mount the projection": dict(pods=[mounting_pod(mounts=("ca-incident-workload",))]),
            "the pod mounts nothing": dict(pods=[mounting_pod(mounts=())]),
            "no pod observed": dict(pods=[]),
            "logs bound to another pod UID": dict(logs=[reload_(uid="uid-pod-replacement"),
                                                        symptom(uid="uid-pod-replacement")]),
            "reload and symptom on a pod of another name": dict(logs=[reload_(pod="checkout-api-other"),
                                                                     symptom(pod="checkout-api-other")]),
        }
        for name, kw in cases.items():
            with self.subTest(case=name):
                self.assert_not_confirmed(self.run_case(spec5(**kw)))

    def test_g10_a_symptom_before_the_change_is_a_contradiction(self):
        early = symptom(seq=5, observed=("2026-11-12T10:01:00.000000000Z", 1_000_000_000))
        inv = self.run_case(spec5(logs=[early, reload_(), symptom()]))
        self.assert_not_confirmed(inv)
        self.assertEqual(self.hypothesis(inv)["status"], "contradicted")
        self.assertIn("contradicting_evidence_present", inv.result["outcome"]["reasons"])

    def test_no_reduction_or_unmapped_key_does_not_confirm(self):
        for name, change in (("raised", cm_change(before="4", after="16")), ("unchanged value", cm_change(after="16"))):
            with self.subTest(case=name):
                self.assert_not_confirmed(self.run_case(spec5(change=change, logs=[reload_(value=change["attributes"]
                                                                                           ["after_value"]), symptom()])))

    def test_no_symptom_abstains(self):
        outcome = self.outcome(spec5(logs=[reload_()]))
        self.assertEqual(outcome["status"], "abstained")
        self.assertIn("no_symptom_observed", outcome["reasons"])

    def test_g7_a_gap_on_the_configmap_acquisition_limits_the_mechanism(self):
        outcome = self.outcome(spec5(), partial=[("k8s-a", "k8s.configmaps")])
        self.assertEqual(outcome["status"], "abstained")
        self.assertIn("limiting_evidence_gaps", outcome["reasons"])

    @unittest.expectedFailure
    def test_b13_ambiguous_consumption_two_pods_reloading_different_values(self):
        """Pod a consumed the changed value and then exhausted its pool; pod b, which mounts the same projection,
        reported a different value in force after the change. R2 proposal B13: the engine must not confirm the cause.

        ENGINE FINDING R2-E1 (reported, not fixed). The unchanged ``config_limit_reduction`` mechanism
        (``engine/mechanisms.py``) is satisfied by pod a's chain alone and never considers a mounting pod that
        reports a different value in force, so this case resolves. Changing that is a causal-rule change, which
        decision D13 does not authorize; it needs a separate owner decision. This test states the requirement
        and is expected to fail until then."""
        other = "checkout-api-r2-b"
        pods = [mounting_pod(), mounting_pod(name=other, uid="uid-pod-b")]
        logs = [reload_(), symptom(), reload_(seq=31, pod=other, uid="uid-pod-b", value="8", boot="0b1c2d3e")]
        inv = self.run_case(spec5(pods=pods, logs=logs))
        self.assert_not_confirmed(inv)


if __name__ == "__main__":
    unittest.main()
