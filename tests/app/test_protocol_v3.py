"""Adapter protocol 0.3, first increment (``restricted-1``): executable vectors and host rules.

Synthetic only: no adapter run, no AWS account, SDK, endpoint or credential. Every expected outcome below is
taken from ``docs/architecture/protocol-0.3/conformance-vectors.md`` and ``reconciliation.md`` (reconciled
2026-12-17), not from implementation output. ``VECTOR_MATRIX`` classifies all 58 design vectors; a deferred
vector is never reported as passed.
"""

import copy
import itertools
import json
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
if str(REPO / "src") not in sys.path:
    sys.path.insert(0, str(REPO / "src"))

from cloud_autopsy.app import aws_profile as AP  # noqa: E402
from cloud_autopsy.app import aws_profile_v3 as AV  # noqa: E402
from cloud_autopsy.contracts import canonical  # noqa: E402
from cloud_autopsy.contracts import timeinterval as T  # noqa: E402
from cloud_autopsy.core import errors as E  # noqa: E402
from cloud_autopsy.core import identity as I  # noqa: E402
from cloud_autopsy.core import protocol as P1  # noqa: E402
from cloud_autopsy.core import protocol_v2 as P2  # noqa: E402
from cloud_autopsy.core import protocol_v3 as P3  # noqa: E402
from cloud_autopsy.worker.adapters.aws_adapter import specs as S  # noqa: E402

TENANT = "11111111-1111-4111-8111-111111111111"
OTHER_TENANT = "99999999-9999-4999-8999-999999999999"
BINDING_ID = "22222222-2222-4222-8222-222222222222"
JOB_ID = "33333333-3333-4333-8333-333333333333"
OTHER_JOB = "44444444-4444-4444-8444-444444444444"
ACCOUNT, OTHER_ACCOUNT, REGION, OTHER_REGION = "123456789012", "210987654321", "eu-west-1", "eu-central-1"
I_A, I_B, I_C = "i-0123456789abcdef0", "i-0123456789abcdef1", "i-0123456789abcdef2"
SUBNET, VPC, SG = "subnet-0123456789abcdef0", "vpc-0123456789abcdef0", "sg-0123456789abcdef0"
LIST, STATUS, EVENTS = S.SPECS[S.INSTANCE].list_operation, S.STATUS_OPERATION, S.EVENT_SOURCE
WINDOW = {"start_raw": "2026-01-01T08:00:00Z", "end_raw": "2026-01-01T10:00:00Z"}
T0 = 1767258000000  # 2026-01-01T09:00:00Z in Unix epoch milliseconds
REGISTRY = AP.load_registry()
MANIFEST = AV.load_manifest(REGISTRY)
BASE_CAPS = ("changes", "health", "inventory")


def binding(tenant=TENANT, account=ACCOUNT, region=REGION):
    return I.Binding(tenant, BINDING_ID, "aws", "aws", (account, region), frozenset())


def caps(*names, t=S.INSTANCE):
    return [{"type": t, "capability": c} for c in names]


def job(names=BASE_CAPS, ops=(LIST, STATUS, EVENTS), b=None, manifest=None, job_id=JOB_ID, limits=None,
        window=WINDOW, mode="watch", **kw):
    b = b or binding()
    return P3.authorize_job(manifest or MANIFEST, REGISTRY, b, job_id, [S.INSTANCE], list(ops), caps(*names),
                            (), limits, acquisition_scope="cluster", mode=mode,
                            watch_window_ms=60_000 if mode == "watch" else 0,
                            grant=P2.ClusterGrant(b.tenant_id, b.binding_id, frozenset({S.INSTANCE})),
                            time_window=window if mode == "watch" else None, **kw)


def guid(n):
    return f"{n:08x}-0000-4000-8000-000000000000"


def inst(iid, state="running", health=("ok", "ok"), launch="2026-01-01T08:00:00.000Z"):
    return {"type": S.INSTANCE, "operation": LIST,
            "native": {"InstanceId": iid, "InstanceType": "t3.micro", "State": {"Name": state},
                       "Placement": {"AvailabilityZone": "eu-west-1a"}, "LaunchTime": launch, "SubnetId": SUBNET,
                       "VpcId": VPC, "SecurityGroups": [{"GroupId": SG}],
                       "StatusChecks": {"InstanceStatus": health[0], "SystemStatus": health[1]}}}


def actor(availability="withheld"):
    return {"availability": availability, "attribution": None if availability == "unavailable" else
            "provider_recorded", "kind": "unknown", "principal": None, "issuer": None, "via_service": False}


def event(key, name, n, outcome="accepted", occurred="2026-01-01T09:00:10Z", page=1, pos=0, observed=None,
          scope=None, act="withheld", scheme="aws.cloudtrail.event_id", status="present"):
    lo = T0 + 300_000 if observed is None else observed
    return {"event_key": key, "operation": EVENTS,
            "provider_event": {"id_scheme": scheme, "id": guid(n) if status == "present" else None,
                               "status": status},
            "scope": scope or [ACCOUNT, REGION],
            "api": {"service": "ec2.amazonaws.com", "name": name, "outcome": outcome},
            "time": {"occurred": None if occurred is None else {"raw": occurred,
                                                                 "timestamp_kind": "aws.cloudtrail.event_time"},
                     "recorded": None, "observed": {"lower_ms": lo, "upper_ms": lo + 400}},
            "actor": actor(act), "provenance": {"page": page, "position": pos}, "native": {}}


def change(iid, kind, effect="requested", key=None, seq=1, segment=0, basis="observed", op=None):
    return {"type": S.INSTANCE, "operation": op or (EVENTS if key else LIST), "event_key": key, "change": kind,
            "effect": effect, "basis": basis, "segment": segment, "sequence": seq, "state_version": None,
            "native": {"InstanceId": iid}}


def cov(capability, outcome, basis, t=S.INSTANCE):
    return {"type": t, "sub_scope": None, "capability": capability, "outcome": outcome, "basis": basis}


def gap(reason, capability=None, t=S.INSTANCE):
    return {"type": t, "sub_scope": None, "capability": capability, "reason": reason}


def result(j=None, status="partial", resources=None, events=None, changes=None, coverage=None, gaps=None,
           relationships=None):
    d = (j or job()).document
    return {"contract_version": P3.PROTOCOL_VERSION, "kind": "result", "job_id": d["job_id"],
            "tenant_id": d["tenant_id"], "binding_id": d["binding_id"], "adapter_id": d["adapter_id"],
            "adapter_version": d["adapter_version"], "manifest_digest": d["manifest_digest"], "status": status,
            "resources": [inst(I_A), inst(I_B, "terminated", ("not-applicable", "not-applicable"))]
            if resources is None else resources,
            "events": [event("e1", "RunInstances", 1), event("e2", "TerminateInstances", 2)]
            if events is None else events,
            "changes": [change(I_A, "added", key="e1", seq=1), change(I_B, "deleted", key="e2", seq=2),
                        change(I_B, "deleted", "observed_state", seq=3)] if changes is None else changes,
            "coverage": [cov("inventory", "complete", "full_scan"), cov("health", "complete", "full_scan"),
                         cov("changes", "partial", "query_window")] if coverage is None else coverage,
            "gaps": [] if gaps is None else gaps, "relationships": [] if relationships is None else relationships,
            "diagnostics": {k: 0 for k in P3.DIAGNOSTICS}, "principals": [],
            "refusals": {k: 0 for k in P3.REFUSAL_CODES}}


def validate(doc, j=None, b=None, profile=None, manifest=None):
    b = b or binding()
    return P3.validate_result(json.loads(json.dumps(doc)), j or job(b=b, manifest=manifest), manifest or MANIFEST,
                              REGISTRY, b, profile or AV.PROFILE.for_binding(b))


def outcome(fn, *args, **kwargs):
    """``(code, reason)`` of a refusal, or ``None``. A non-contract exception fails the test."""
    try:
        fn(*args, **kwargs)
    except E.PlatformError as exc:
        return exc.code, getattr(exc, "reason", None)
    return None


def manifest_doc():
    with open(AV.MANIFEST_FILE, "rb") as fh:
        return canonical.loads(fh.read())


def variant_manifest(edit):
    doc = manifest_doc()
    edit(doc)
    return P3.decode_manifest(doc, REGISTRY)


# Exact test-only configurations: each synthetic variant manifest below has one literal digest and one profile that
# names it. The approved profile refuses all three (test_trusted_configuration_v3).
def variant_configuration(digest):
    return "aws-ec2", "0.1.0", "ca-jcs-profile-sha256/0.1-provisional:" + digest, AP.APPROVED_REGISTRY_DIGEST


NOID_CONFIGURATION = variant_configuration("89debf586201c6af8be383dcfbe64fc227d229134902bcc368a062415bad8b38")
CONT_CONFIGURATION = variant_configuration("f40b2a245460bd6c481c556fb1a51a9f7628508c4c2b0412dff9c9885af59c8e")
NOHEALTH_CONFIGURATION = variant_configuration("2a9f9515abf23b70bba674467876d538ec52e0bfe8655dc76f56cbc2e0d87abf")


class NoIdSourceProfile(AV.AwsProfileV3):
    """Synthetic source without provider event IDs or actors (V07, V10). Not a real provider profile."""

    def trusted_configuration(self):
        return NOID_CONFIGURATION

    def records_actors(self, source):
        return False

    def event_id_pattern(self, id_scheme):
        return None


NOID_MANIFEST = variant_manifest(lambda d: d["evidence_sources"][0].update(id_scheme="unavailable"))


class ContinuousProfile(AV.AwsProfileV3):
    """Synthetic trusted profile declaring continuity and a recording invariant (D-3: fixtures only)."""

    def trusted_configuration(self):
        return CONT_CONFIGURATION

    def clock_domains(self, source):
        return {"aws.cloudtrail": T.clock_domain("aws.cloudtrail", T.UNKNOWN, continuity=T.CONTINUOUS)}

    def time_invariants(self, source):
        return ("recorded_not_before_occurred",)

    def recording_kinds(self, source):
        return ("synthetic.recorded",)


class NoHealthProfile(AV.AwsProfileV3):
    """The approved rules for the synthetic manifest that declares health without operations (V33)."""

    def trusted_configuration(self):
        return NOHEALTH_CONFIGURATION


CONT_MANIFEST = variant_manifest(lambda d: d["evidence_sources"][0].update(
    timestamp_kinds=["aws.cloudtrail.event_time", "synthetic.recorded"]))
NOHEALTH_MANIFEST = variant_manifest(lambda d: d["capabilities"]["aws.ec2.instance"].update(health=[]))

# --------------------------------------------------------------------------------------------- vector matrix
IMPLEMENTED, WP3, PERSISTENCE, MIGRATION, SPECIALIST = (
    "implemented", "deferred_wp3", "deferred_persistence", "deferred_provider_migration",
    "deferred_specialist_or_sandbox")
VECTOR_MATRIX = {
    "V01": (IMPLEMENTED, "test_v01_one_event_several_resources"),
    "V02": (IMPLEMENTED, "test_v02_identical_claim_citing_same_event_twice"),
    "V03": (IMPLEMENTED, "test_v03_out_of_scope_resource_refuses_host_side"),  # adapter side: WP4-A tests
    "V04": (IMPLEMENTED, "test_v04_duplicate_delivery_collapses"),
    "V05": (IMPLEMENTED, "test_v05_conflicting_duplicates_are_quarantined"),  # adapter side: WP4-A tests
    "V06": (PERSISTENCE, "cross-result conflict ledger (CA-MS-08)"),
    "V07": (IMPLEMENTED, "test_v07_unavailable_identity_from_unavailable_scheme"),
    "V08": (IMPLEMENTED, "test_v08_cloudtrail_identity_cannot_be_unavailable"),
    "V09": (MIGRATION, "Kubernetes object state versions; Kubernetes stays on 0.2 (D-14)"),
    "V10": (IMPLEMENTED, "test_v10_unavailable_actor_from_source_without_actors"),
    "V11": (IMPLEMENTED, "test_v11_withheld_actor_under_withhold_policy"),
    "V12": (IMPLEMENTED, "test_v12_v14_principal_channel_must_be_empty"),
    "V13": (IMPLEMENTED, "test_v13_inferred_attribution_refused"),
    "V14": (IMPLEMENTED, "test_v12_v14_principal_channel_must_be_empty"),
    "V15": (WP3, "principal canonicalization and keyed references"),
    "V16": (IMPLEMENTED, "test_v16_present_actor_refused"),
    "V17": (IMPLEMENTED, "test_v17_v41_event_scope_must_equal_binding"),
    "V18": (IMPLEMENTED, "test_v18_pei_is_tenant_and_scope_separated"),  # principal references: WP3
    "V19": (IMPLEMENTED, "test_v19_precision_overlap_is_unordered"),
    "V20": (IMPLEMENTED, "test_v20_order_needs_declared_continuity"),
    "V21": (IMPLEMENTED, "test_v21_v47_apparent_clock_discrepancy"),
    "V22": (IMPLEMENTED, "test_v22_invalid_instant_refused_leap_second_kept"),
    "V23": (IMPLEMENTED, "test_v23_adapter_cannot_send_derived_interval"),
    "V24": (IMPLEMENTED, "test_v24_v26_requested_and_observed_termination"),
    "V25": (IMPLEMENTED, "test_v25_termination_request_is_not_transition"),
    "V26": (IMPLEMENTED, "test_v24_v26_requested_and_observed_termination"),
    "V27": (IMPLEMENTED, "test_v27_failed_operation_supports_no_change"),
    "V28": (MIGRATION, "Azure Started/Succeeded semantics (CA-MS-07, D-12)"),
    "V29": (IMPLEMENTED, "test_v29_complete_inventory_with_partial_health"),
    "V30": (IMPLEMENTED, "test_v30_v31_lookup_events_never_complete"),
    "V31": (IMPLEMENTED, "test_v30_v31_lookup_events_never_complete"),
    "V32": (IMPLEMENTED, "test_v32_complete_health_needs_every_reading"),
    "V33": (IMPLEMENTED, "test_v33_unsupported_health"),
    "V34": (IMPLEMENTED, "test_v34_lone_surrogate_refused"),
    "V35": (IMPLEMENTED, "test_v35_non_integer_number_refused"),
    "V36": (IMPLEMENTED, "test_v36_event_limit"),
    "V37": (IMPLEMENTED, "test_v37_unknown_refusal_code"),
    "V38": (IMPLEMENTED, "test_v38_v02_documents_stay_with_v02"),
    "V39": (IMPLEMENTED, "test_v39_exact_version_refusals"),
    "V40": (PERSISTENCE, "replay of persisted 0.2 changes after 0.3 adoption (CA-MS-08)"),
    "V41": (IMPLEMENTED, "test_v17_v41_event_scope_must_equal_binding"),
    "V42": (IMPLEMENTED, "test_v42_event_cannot_carry_tenant"),
    "V43": (IMPLEMENTED, "test_v43_identities_stable_on_replay"),
    "V44": (IMPLEMENTED, "test_v44_distinct_acquisitions_are_not_merged"),
    "V45": (IMPLEMENTED, "test_v45_identical_unidentified_events_keep_multiplicity"),
    "V46": (IMPLEMENTED, "test_v46_state_change_anchored_on_resource_observation"),
    "V47": (IMPLEMENTED, "test_v21_v47_apparent_clock_discrepancy"),
    "V48": (IMPLEMENTED, "test_v48_proven_contradiction_needs_declared_invariant"),
    "V49": (IMPLEMENTED, "test_v49_occurrence_outside_job_window"),
    "V50": (IMPLEMENTED, "test_v50_projection_difference_is_conflict_within_result"),
    "V51": (IMPLEMENTED, "test_v51_three_or_more_conflicting_copies_any_order"),
    "V52": (IMPLEMENTED, "test_v52_missing_unit_refused"),
    "V53": (IMPLEMENTED, "test_v53_whole_stream_gap_contradicts_complete"),
    "V54": (IMPLEMENTED, "test_v54_unrequested_unit_refused"),
    "V55": (IMPLEMENTED, "test_v55_partial_needs_gap"),
    "V56": (IMPLEMENTED, "test_v56_running_state_cannot_support_deleted"),
    "V57": (IMPLEMENTED, "test_v57_inferred_changes_refused"),
    "V58": (IMPLEMENTED, "test_v58_added_observed_state_unsupported"),
    # Implementation-review findings (2026-12-17): P3-GPT-007 to 009
    "V59": (IMPLEMENTED, "test_v59_discrepancy_flag_aggregates_every_delivery"),
    "V60": (IMPLEMENTED, "test_v60_unidentified_observations_bind_to_deliveries_deterministically"),
    "V61": (IMPLEMENTED, "test_v61_substituted_binding_or_profile_refused"),
}
# Host-side-only or partial verification inside IMPLEMENTED (never reported as the full vector). V03 and V05
# left this table with WP4-A: their adapter-side withholding is executable in test_wp4a_aws_protocol_v3.py
# (ADAPTER_SIDE there), which also asserts this table.
PARTIAL = {"V18": "provider event identity separation only; principal-reference separation is WP3"}


class VectorMatrixTests(unittest.TestCase):
    def test_every_vector_is_classified_and_implemented_ones_have_tests(self):
        self.assertEqual(sorted(VECTOR_MATRIX), [f"V{n:02d}" for n in range(1, 62)])
        names = {n for cls in (EventTests, TimeTests, LifecycleTests, CoverageTests, MalformedTests,
                               CompatibilityTests, DeterminismTests, ReviewFindingTests)
                 for n in dir(cls) if n.startswith("test_")}
        self.assertTrue(all(VECTOR_MATRIX[v][0] == IMPLEMENTED for v in PARTIAL))
        for vid, (status, ref) in VECTOR_MATRIX.items():
            self.assertIn(status, (IMPLEMENTED, WP3, PERSISTENCE, MIGRATION, SPECIALIST), vid)
            if status == IMPLEMENTED:
                self.assertIn(ref, names, vid)
            else:
                self.assertNotIn(ref, names, vid)  # a deferred vector never points at a passing test
        counts = {s: sum(1 for v in list(VECTOR_MATRIX.values())[:40] if v[0] == s) for s in
                  (IMPLEMENTED, WP3, PERSISTENCE, MIGRATION, SPECIALIST)}
        self.assertEqual(counts, {IMPLEMENTED: 35, WP3: 1, PERSISTENCE: 2, MIGRATION: 2, SPECIALIST: 0})


# --------------------------------------------------------------------------------------------- manifest / job

class ManifestJobTests(unittest.TestCase):
    def test_manifest_is_pinned_and_shares_the_approved_v02_fields(self):
        self.assertEqual(MANIFEST.digest, AV.APPROVED_MANIFEST_DIGEST)
        self.assertEqual(MANIFEST.base.digest, AP.APPROVED_MANIFEST_DIGEST)
        self.assertEqual(MANIFEST.capabilities[S.INSTANCE]["changes"], (EVENTS,))

    def test_manifest_refuses_actor_schemes_and_mismatched_sources(self):
        def schemes(d):
            d["evidence_sources"][0]["actor_schemes"] = ["aws.iam.arn"]
        self.assertEqual(outcome(variant_manifest, schemes), (E.MANIFEST_INVALID, "actor_schemes_unsupported"))
        self.assertEqual(outcome(variant_manifest, lambda d: d.update(evidence_sources=[])),
                         (E.MANIFEST_INVALID, "evidence_source_invalid"))

    def test_manifest_capabilities_are_closed(self):
        def unknown(d):
            d["capabilities"]["aws.ec2.vpc"]["telemetry"] = []
        def no_inventory(d):
            del d["capabilities"]["aws.ec2.vpc"]["inventory"]
        def events_for_health(d):
            d["capabilities"]["aws.ec2.instance"]["health"] = [EVENTS]
        for edit in (unknown, no_inventory, events_for_health):
            self.assertEqual(outcome(variant_manifest, edit), (E.MANIFEST_INVALID, "capability_invalid"))

    def test_job_refuses_actor_policies_requiring_principals(self):
        self.assertEqual(outcome(job, actor_policy="project"), (E.JOB_NOT_AUTHORIZED, "actor_policy_unsupported"))
        self.assertEqual(outcome(job, actor_policy="raw"), (E.JOB_INVALID, "actor_policy_unsupported"))

    def test_job_time_window_rules(self):
        self.assertEqual(outcome(job, window=None), (E.JOB_INVALID, "time_window_invalid"))
        for bad in ({"start_raw": "2026-01-01T10:00:00Z", "end_raw": "2026-01-01T08:00:00Z"},
                    {"start_raw": "2026-12-31T23:59:60Z", "end_raw": "2027-01-01T00:00:00Z"},
                    {"start_raw": "x" * 300, "end_raw": "2026-01-01T08:00:00Z"},
                    {"start_raw": "2026-01-01T08:00:00Z"}):
            self.assertEqual(outcome(job, window=bad), (E.JOB_INVALID, "time_window_invalid"))
        self.assertEqual(outcome(job, names=("inventory",), ops=(LIST,), mode="scan"), None)

    def test_job_capability_rules(self):
        self.assertEqual(outcome(job, names=("health", "changes")), (E.JOB_NOT_AUTHORIZED, "capability_invalid"))
        self.assertEqual(outcome(job, names=("inventory", "changes"), ops=(LIST,), mode="scan"),
                         (E.JOB_NOT_AUTHORIZED, "capability_invalid"))
        b = binding()
        doc = copy.deepcopy(job().document)
        doc["requested_capabilities"] = [{"type": [S.INSTANCE], "capability": "inventory"}]
        self.assertEqual(outcome(P3.decode_job, doc, MANIFEST, REGISTRY, b,
                                 grant=P2.ClusterGrant(TENANT, BINDING_ID, frozenset({S.INSTANCE}))),
                         (E.JOB_INVALID, "capability_invalid"))

    def test_decode_job_rechecks_the_trusted_binding(self):
        doc = copy.deepcopy(job().document)
        doc["tenant_id"] = OTHER_TENANT
        self.assertEqual(outcome(P3.decode_job, doc, MANIFEST, REGISTRY, binding(),
                                 grant=P2.ClusterGrant(TENANT, BINDING_ID, frozenset({S.INSTANCE})))[0],
                         E.JOB_NOT_AUTHORIZED)


# --------------------------------------------------------------------------------------------- events, identity

class EventTests(unittest.TestCase):
    def test_baseline_vector_is_accepted(self):
        accepted = validate(result())
        self.assertEqual(accepted.status, "partial")
        self.assertEqual(accepted.acceptance_profile, "restricted-1")
        self.assertEqual(len(accepted.events), 2)
        self.assertEqual(sorted((c.change, c.effect) for c in accepted.changes),
                         [("added", "requested"), ("deleted", "observed_state"), ("deleted", "requested")])
        self.assertFalse(accepted.coverage_verified)

    def test_v01_one_event_several_resources(self):
        doc = result(resources=[inst(i) for i in (I_A, I_B, I_C)], events=[event("e1", "RunInstances", 1)],
                     changes=[change(i, "added", key="e1", seq=n + 1) for n, i in enumerate((I_A, I_B, I_C))])
        accepted = validate(doc)
        self.assertEqual(len(accepted.events), 1)
        self.assertEqual(len({c.rci for c in accepted.changes}), 3)
        self.assertEqual({c.anchor for c in accepted.changes}, {accepted.events[0].provider_event_id})

    def test_v02_identical_claim_citing_same_event_twice(self):
        doc = result(events=[event("e1", "RunInstances", 1)],
                     changes=[change(I_A, "added", key="e1", seq=1), change(I_A, "added", key="e1", seq=2)])
        self.assertEqual(outcome(validate, doc), (E.CHANGE_REJECTED, "duplicate_change"))

    def test_v03_out_of_scope_resource_refuses_host_side(self):
        doc = result(changes=[dict(change(VPC, "added", key="e1"), type=S.VPC, native={"VpcId": VPC})])
        self.assertEqual(outcome(validate, doc)[0], E.RESULT_OUT_OF_SCOPE)
        other_zone = inst(I_C)
        other_zone["native"]["Placement"]["AvailabilityZone"] = "eu-central-1a"
        self.assertEqual(outcome(validate, result(resources=[inst(I_A), inst(I_B, "terminated"), other_zone])),
                         (E.RESULT_FIELD_NOT_ALLOWED, None))

    def test_v04_duplicate_delivery_collapses(self):
        doc = result(events=[event("e1", "RunInstances", 1, page=1, pos=3),
                             event("e9", "RunInstances", 1, page=2, pos=0, observed=T0 + 360_000),
                             event("e2", "TerminateInstances", 2)],
                     changes=[change(I_A, "added", key="e1", seq=1), change(I_A, "added", key="e9", seq=2),
                              change(I_B, "deleted", key="e2", seq=3)])
        accepted = validate(doc)
        self.assertEqual(len(accepted.events), 2)
        self.assertEqual(accepted.host_counters["events_collapsed"], 1)
        run = [e for e in accepted.events if e.record["api"]["name"] == "RunInstances"][0]
        self.assertEqual(len(run.deliveries), 2)
        added = [c for c in accepted.changes if c.change == "added"][0]
        self.assertEqual(added.citations, 2)
        self.assertEqual(accepted.host_counters["changes_collapsed"], 1)

    def test_v05_conflicting_duplicates_are_quarantined(self):
        doc = result(events=[event("e1", "RunInstances", 1), event("e9", "StartInstances", 1),
                             event("e2", "TerminateInstances", 2)],
                     changes=[change(I_A, "added", key="e1", seq=1), change(I_A, "modified", key="e9", seq=2),
                              change(I_B, "deleted", key="e2", seq=3)])
        accepted = validate(doc)
        self.assertEqual(len(accepted.quarantined_events), 2)
        self.assertEqual({c.change for c in accepted.quarantined_changes}, {"added", "modified"})
        self.assertEqual([c.change for c in accepted.changes], ["deleted"])
        self.assertEqual(accepted.host_counters["quarantined_events"], 2)

    def test_v07_unavailable_identity_from_unavailable_scheme(self):
        b = binding()
        j = job(manifest=NOID_MANIFEST)
        ev = event("e1", "RunInstances", 1, act="unavailable", scheme="unavailable", status="unavailable")
        accepted = validate(result(j, events=[ev], changes=[change(I_A, "added", key="e1")]), j, b,
                            NoIdSourceProfile().for_binding(b), NOID_MANIFEST)
        self.assertIsNone(accepted.events[0].provider_event_id)
        self.assertTrue(accepted.changes[0].anchor.startswith(P3.OBSERVATION_ALGORITHM + ":"))

    def test_v08_cloudtrail_identity_cannot_be_unavailable(self):
        ev = event("e1", "RunInstances", 1, status="unavailable")
        doc = result(events=[ev], changes=[change(I_A, "added", key="e1")])
        self.assertEqual(outcome(validate, doc), (E.RESULT_INVALID, "event_identity_invalid"))
        for bad_id in ("3F1C0000-0000-4000-8000-000000000000", "x" * 600, {"id": 1}, 7):
            ev = event("e1", "RunInstances", 1)
            ev["provider_event"]["id"] = bad_id
            self.assertEqual(outcome(validate, result(events=[ev], changes=[change(I_A, "added", key="e1")])),
                             (E.RESULT_INVALID, "event_identity_invalid"))

    def test_v10_unavailable_actor_from_source_without_actors(self):
        b = binding()
        j = job(manifest=NOID_MANIFEST)
        prof = NoIdSourceProfile().for_binding(b)
        for act, expected in (("unavailable", None), ("withheld", (E.RESULT_INVALID, "actor_invalid"))):
            ev = event("e1", "RunInstances", 1, act=act, scheme="unavailable", status="unavailable")
            doc = result(j, events=[ev], changes=[change(I_A, "added", key="e1")])
            self.assertEqual(outcome(validate, doc, j, b, prof, NOID_MANIFEST), expected)

    def test_v11_withheld_actor_under_withhold_policy(self):
        for act in ("withheld", "unknown"):
            doc = result(events=[event("e1", "RunInstances", 1, act=act)], changes=[change(I_A, "added", key="e1")])
            self.assertEqual(validate(doc).events[0].record["actor"]["availability"], act)
        doc = result(events=[event("e1", "RunInstances", 1, act="unavailable")],
                     changes=[change(I_A, "added", key="e1")])
        self.assertEqual(outcome(validate, doc), (E.RESULT_INVALID, "actor_invalid"))

    def test_v12_v14_principal_channel_must_be_empty(self):
        doc = result()
        doc["principals"] = [{"key": "p1", "scheme": "aws.iam.arn", "value": "arn:aws:iam::123456789012:user/x"}]
        self.assertEqual(outcome(validate, doc), (E.RESULT_INVALID, "principal_channel_not_empty"))
        doc["principals"] = [{}] * 257
        self.assertEqual(outcome(validate, doc), (E.RESULT_LIMIT_EXCEEDED, "limit_exceeded"))

    def test_v13_inferred_attribution_refused(self):
        ev = event("e1", "RunInstances", 1)
        ev["actor"]["attribution"] = "inferred"
        self.assertEqual(outcome(validate, result(events=[ev], changes=[change(I_A, "added", key="e1")])),
                         (E.RESULT_INVALID, "actor_invalid"))

    def test_v16_present_actor_refused(self):
        ev = event("e1", "RunInstances", 1)
        ev["actor"].update(availability="present", kind="role_session", principal="p1")
        self.assertEqual(outcome(validate, result(events=[ev], changes=[change(I_A, "added", key="e1")])),
                         (E.RESULT_INVALID, "actor_present_unsupported"))

    def test_non_present_actor_carries_nothing(self):
        for field, value in (("principal", "p1"), ("issuer", "p2"), ("via_service", True), ("kind", "role_session"),
                             ("kind", "user_account"), ("via_service", 0)):
            ev = event("e1", "RunInstances", 1)
            ev["actor"][field] = value
            self.assertEqual(outcome(validate, result(events=[ev], changes=[change(I_A, "added", key="e1")])),
                             (E.RESULT_INVALID, "actor_invalid"), (field, value))

    def test_v17_v41_event_scope_must_equal_binding(self):
        for scope in ([OTHER_ACCOUNT, REGION], [ACCOUNT, OTHER_REGION], [ACCOUNT], [ACCOUNT, REGION, "x"]):
            doc = result(events=[event("e1", "RunInstances", 1, scope=scope)],
                         changes=[change(I_A, "added", key="e1")])
            self.assertEqual(outcome(validate, doc), (E.RESULT_OUT_OF_SCOPE, "event_scope_mismatch"))

    def test_v18_pei_is_tenant_and_scope_separated(self):
        args = ("aws.cloudtrail", "aws.cloudtrail.event_id", guid(1))
        same = P3.provider_event_id(binding(), *args)
        self.assertEqual(same, P3.provider_event_id(binding(), *args))
        self.assertNotEqual(same, P3.provider_event_id(binding(tenant=OTHER_TENANT), *args))
        self.assertNotEqual(same, P3.provider_event_id(binding(region=OTHER_REGION), *args))
        self.assertTrue(same.startswith(P3.PEI_ALGORITHM + ":"))

    def test_v42_event_cannot_carry_tenant(self):
        ev = event("e1", "RunInstances", 1)
        ev["tenant_id"] = OTHER_TENANT
        self.assertEqual(outcome(validate, result(events=[ev], changes=[change(I_A, "added", key="e1")])),
                         (E.RESULT_INVALID, "event_invalid"))

    def test_v43_identities_stable_on_replay(self):
        a, b = validate(result()), validate(result())
        self.assertEqual(a, b)
        self.assertEqual([c.rci for c in a.changes], [c.rci for c in b.changes])

    def test_v44_distinct_acquisitions_are_not_merged(self):
        j1, j2 = job(), job(job_id=OTHER_JOB)
        a, b = validate(result(j1), j1), validate(result(j2), j2)
        self.assertEqual([e.provider_event_id for e in a.events], [e.provider_event_id for e in b.events])
        self.assertTrue(set(e.observation_id for e in a.events).isdisjoint(e.observation_id for e in b.events))
        self.assertTrue(set(r.observation_id for r in a.resources).isdisjoint(r.observation_id for r in b.resources))
        # event-anchored claims recognize each other across acquisitions; observation-anchored ones do not
        self.assertEqual(sorted(c.rci for c in a.changes if c.effect == "requested"),
                         sorted(c.rci for c in b.changes if c.effect == "requested"))
        self.assertNotEqual([c.rci for c in a.changes if c.effect == "observed_state"],
                            [c.rci for c in b.changes if c.effect == "observed_state"])

    def test_v45_identical_unidentified_events_keep_multiplicity(self):
        b = binding()
        j = job(manifest=NOID_MANIFEST)
        prof = NoIdSourceProfile().for_binding(b)
        evs = [event(k, "RunInstances", 1, act="unavailable", scheme="unavailable", status="unavailable")
               for k in ("e1", "e2")]
        chs = [change(I_A, "added", key="e1", seq=1), change(I_B, "added", key="e2", seq=2)]
        res = [inst(I_A), inst(I_B)]
        first = validate(result(j, resources=res, events=evs, changes=chs), j, b, prof, NOID_MANIFEST)
        swapped = validate(result(j, resources=res, events=evs[::-1], changes=chs[::-1]), j, b, prof, NOID_MANIFEST)
        self.assertEqual(len(first.events), 2)
        self.assertEqual(len({e.observation_id for e in first.events}), 2)
        self.assertEqual(first, swapped)

    def test_v46_state_change_anchored_on_resource_observation(self):
        a = validate(result())
        state = [c for c in a.changes if c.effect == "observed_state"][0]
        terminated = [r for r in a.resources if r.native["State"]["Name"] == "terminated"][0]
        self.assertEqual(state.anchor, terminated.observation_id)
        moved = result(resources=[inst(I_A), inst(I_B, "terminated", ("not-applicable", "not-applicable"),
                                                  launch="2026-01-01T07:00:00.000Z")])
        other = [c for c in validate(moved).changes if c.effect == "observed_state"][0]
        self.assertNotEqual(state.rci, other.rci)

    def test_event_must_be_admitted_and_native_allowlisted(self):
        for name, out in (("DescribeInstances", "accepted"), ("RunInstances", "unknown"),
                          ("RunInstances", "in_progress")):
            ev = event("e1", name, 1, outcome=out)
            self.assertEqual(outcome(validate, result(events=[ev], changes=[])), (E.RESULT_INVALID, "event_invalid"))
        ev = event("e1", "RunInstances", 1)
        ev["native"] = {"userIdentity": {"arn": "arn:aws:iam::123456789012:user/x"}}
        self.assertEqual(outcome(validate, result(events=[ev], changes=[]))[0], E.RESULT_FIELD_NOT_ALLOWED)

    def test_change_must_cite_an_event_of_this_result(self):
        doc = result(changes=[change(I_A, "added", key="e7")])
        self.assertEqual(outcome(validate, doc), (E.CHANGE_REJECTED, "event_unknown"))


# --------------------------------------------------------------------------------------------- time

class TimeTests(unittest.TestCase):
    def _events(self, *raws, profile=None, manifest=None, recorded=None):
        evs = []
        for n, raw in enumerate(raws):
            ev = event(f"e{n}", "StartInstances", n + 1, occurred=raw)
            if recorded is not None:
                ev["time"]["recorded"] = {"raw": recorded[n], "timestamp_kind": "synthetic.recorded"}
            evs.append(ev)
        b = binding()
        j = job(manifest=manifest)
        return validate(result(j, events=evs, changes=[]), j, b, profile, manifest)

    def test_v19_precision_overlap_is_unordered(self):
        a = self._events("2026-01-01T09:00:10Z", "2026-01-01T09:00:10.500Z")
        by_raw = {e.occurred.raw: e.occurred for e in a.events}
        whole, milli = by_raw["2026-01-01T09:00:10Z"], by_raw["2026-01-01T09:00:10.500Z"]
        self.assertEqual((whole.local_lower_ms - T0, whole.local_upper_ms - T0), (10000, 10999))
        self.assertEqual((milli.local_lower_ms - T0, milli.local_upper_ms - T0), (10500, 10500))
        self.assertEqual(T.compare(whole, milli, {}).order, T.UNORDERED)
        self.assertEqual(a.quarantined_events, ())

    def test_v20_order_needs_declared_continuity(self):
        default = self._events("2026-01-01T09:00:10.100Z", "2026-01-01T09:00:10.300Z")
        e = sorted((x.occurred for x in default.events), key=lambda t: t.raw)
        self.assertEqual(T.compare(e[0], e[1], AV.PROFILE.clock_domains("aws.cloudtrail")).order, T.UNORDERED)
        b = binding()
        cont = ContinuousProfile().for_binding(b)
        self.assertEqual(T.compare(e[0], e[1], cont.clock_domains("aws.cloudtrail")).order, T.BEFORE)

    def test_v21_v47_apparent_clock_discrepancy(self):
        for occurred, flagged in (("2026-01-01T09:20:00Z", True), ("2026-01-01T09:14:59Z", False),
                                  ("2026-01-01T09:15:02Z", True)):
            ev = event("e1", "StartInstances", 1, occurred=occurred, observed=T0 + 600_000 - 400)
            a = validate(result(events=[ev], changes=[]))
            self.assertEqual(a.events[0].apparent_clock_discrepancy, flagged, occurred)
            self.assertEqual(a.host_counters["apparent_clock_discrepancies"], int(flagged))
            self.assertEqual(a.events[0].occurred.raw, occurred)  # never rewritten
        # 299 s versus 301 s past the observation bracket's upper bound (09:10:00.000 exactly)
        for seconds, flagged in ((299, False), (301, True)):
            raw = f"2026-01-01T09:{(600 + seconds) // 60:02d}:{(600 + seconds) % 60:02d}Z"
            ev = event("e1", "StartInstances", 1, occurred=raw, observed=T0 + 600_000 - 400)
            self.assertEqual(validate(result(events=[ev], changes=[])).events[0].apparent_clock_discrepancy,
                             flagged)

    def test_v22_invalid_instant_refused_leap_second_kept(self):
        ev = event("e1", "StartInstances", 1, occurred="2026-02-30T00:00:00Z")
        self.assertEqual(outcome(validate, result(events=[ev], changes=[])),
                         (E.RESULT_INVALID, "event_time_invalid"))
        ev = event("e1", "StartInstances", 1, occurred="2026-12-31T23:59:60Z")
        a = validate(result(events=[ev], changes=[]))
        self.assertEqual(a.events[0].occurred.parse_status, T.LEAP_SECOND)
        self.assertEqual(a.events[0].occurred.raw, "2026-12-31T23:59:60Z")

    def test_v23_adapter_cannot_send_derived_interval(self):
        ev = event("e1", "StartInstances", 1)
        ev["time"]["occurred"]["local_lower_ms"] = T0
        self.assertEqual(outcome(validate, result(events=[ev], changes=[])),
                         (E.RESULT_INVALID, "event_time_invalid"))
        ev = event("e1", "StartInstances", 1)
        ev["time"]["recorded"] = {"raw": "2026-01-01T09:00:11Z", "timestamp_kind": "aws.cloudtrail.event_time"}
        self.assertEqual(outcome(validate, result(events=[ev], changes=[])),
                         (E.RESULT_INVALID, "event_time_invalid"))  # LookupEvents states no recording time
        ev = event("e1", "StartInstances", 1, occurred=None)
        self.assertEqual(outcome(validate, result(events=[ev], changes=[])),
                         (E.RESULT_INVALID, "event_time_invalid"))

    def test_v48_proven_contradiction_needs_declared_invariant(self):
        b = binding()
        cont = ContinuousProfile().for_binding(b)
        args = ("2026-01-01T09:00:10Z",)
        self.assertEqual(outcome(self._events, *args, profile=cont, manifest=CONT_MANIFEST,
                                 recorded=["2026-01-01T09:00:05Z"]), (E.RESULT_INVALID, "time_contradiction"))
        self.assertIsNone(outcome(self._events, *args, profile=cont, manifest=CONT_MANIFEST,
                                  recorded=["2026-01-01T09:00:10.500Z"]))  # overlap: not provable

        class Unknown(ContinuousProfile):
            def clock_domains(self, source):
                return {}
        self.assertIsNone(outcome(self._events, *args, profile=Unknown().for_binding(b),
                                  manifest=CONT_MANIFEST, recorded=["2026-01-01T09:00:05Z"]))

    def test_v49_occurrence_outside_job_window(self):
        for raw in ("2026-01-01T10:00:01Z", "2026-01-01T07:59:59Z"):
            ev = event("e1", "StartInstances", 1, occurred=raw)
            self.assertEqual(outcome(validate, result(events=[ev], changes=[])),
                             (E.RESULT_OUT_OF_SCOPE, "event_outside_window"))
        ev = event("e1", "StartInstances", 1, occurred="2026-01-01T10:00:00Z")
        self.assertIsNone(outcome(validate, result(events=[ev], changes=[])))

    def test_observation_bracket_is_bounded(self):
        for obs in ({"lower_ms": 5, "upper_ms": 4}, {"lower_ms": -1, "upper_ms": 4}, {"lower_ms": True, "upper_ms": 4},
                    {"lower_ms": 0, "upper_ms": 2**60}, {"lower_ms": 0}):
            ev = event("e1", "StartInstances", 1)
            ev["time"]["observed"] = obs
            self.assertEqual(outcome(validate, result(events=[ev], changes=[])),
                             (E.RESULT_INVALID, "event_time_invalid"))


# --------------------------------------------------------------------------------------------- lifecycle

class LifecycleTests(unittest.TestCase):
    def test_v24_v26_requested_and_observed_termination(self):
        a = validate(result())
        self.assertIn(("deleted", "requested"), [(c.change, c.effect) for c in a.changes])
        self.assertIn(("deleted", "observed_state"), [(c.change, c.effect) for c in a.changes])

    def test_v25_termination_request_is_not_transition(self):
        for effect in ("transitioned", "transition_started", "observed_state"):
            doc = result(changes=[change(I_B, "deleted", effect, key="e2")])
            self.assertEqual(outcome(validate, doc), (E.CHANGE_REJECTED, "change_semantics_unsupported"), effect)

    def test_reviewed_table_for_every_ec2_operation(self):
        table = {"RunInstances": "added", "StartInstances": "modified", "StopInstances": "modified",
                 "ModifyInstanceAttribute": "modified", "TerminateInstances": "deleted"}
        for name, kind in table.items():
            for candidate in ("added", "modified", "deleted"):
                doc = result(events=[event("e1", name, 1)], changes=[change(I_A, candidate, key="e1")])
                expected = None if candidate == kind else (E.CHANGE_REJECTED, "change_semantics_unsupported")
                self.assertEqual(outcome(validate, doc), expected, (name, candidate))

    def test_v27_failed_operation_supports_no_change(self):
        doc = result(events=[event("e1", "TerminateInstances", 1, outcome="failed")],
                     changes=[change(I_B, "deleted", key="e1")])
        self.assertEqual(outcome(validate, doc), (E.CHANGE_REJECTED, "change_semantics_unsupported"))
        accepted = validate(result(events=[event("e1", "TerminateInstances", 1, outcome="failed")], changes=[]))
        self.assertEqual(accepted.events[0].record["api"]["outcome"], "failed")
        self.assertEqual(accepted.changes, ())

    def test_v56_running_state_cannot_support_deleted(self):
        for state in ("running", "shutting-down", "stopped", "pending"):
            doc = result(resources=[inst(I_A), inst(I_B, state)], events=[],
                         changes=[change(I_B, "deleted", "observed_state")])
            self.assertEqual(outcome(validate, doc), (E.CHANGE_REJECTED, "state_not_supported"), state)

    def test_state_change_needs_same_result_observation(self):
        doc = result(resources=[inst(I_A)], events=[], changes=[change(I_B, "deleted", "observed_state")])
        self.assertEqual(outcome(validate, doc), (E.CHANGE_REJECTED, "state_not_supported"))
        doc = result(events=[], changes=[change(I_B, "deleted", "requested")])
        self.assertEqual(outcome(validate, doc), (E.CHANGE_REJECTED, "state_not_supported"))

    def test_v57_inferred_changes_refused(self):
        j = job()
        for basis, effect in (("inferred", "inferred"), ("inferred", "observed_state"), ("observed", "inferred")):
            doc = result(j, events=[], changes=[change(I_B, "deleted", effect, basis=basis, segment=1)],
                         coverage=[cov("inventory", "complete", "full_scan"), cov("health", "complete", "full_scan"),
                                   cov("changes", "partial", "query_window")],
                         gaps=[gap("continuity_gap", "changes")])
            self.assertEqual(outcome(validate, doc, j), (E.CHANGE_REJECTED, "inferred_unsupported"))

    def test_v58_added_observed_state_unsupported(self):
        for kind in ("added", "modified"):
            doc = result(events=[], changes=[change(I_A, kind, "observed_state")])
            self.assertEqual(outcome(validate, doc), (E.CHANGE_REJECTED, "state_not_supported"))

    def test_changes_need_the_changes_capability_and_per_stream_order(self):
        j = job(names=("inventory", "health"), ops=(LIST, STATUS, EVENTS))
        doc = result(j, coverage=[cov("inventory", "complete", "full_scan"), cov("health", "complete", "full_scan")],
                     status="complete")
        self.assertEqual(outcome(validate, doc, j)[1], "coverage_unit_unrequested")
        doc = result(changes=[change(I_A, "added", key="e1", seq=2), change(I_B, "deleted", key="e2", seq=2)])
        self.assertEqual(outcome(validate, doc), (E.CHANGE_REJECTED, "shape_invalid"))
        doc = result(changes=[change(I_A, "added", key="e1", seq=1, segment=2),
                              change(I_B, "deleted", key="e2", seq=2, segment=1)])
        self.assertEqual(outcome(validate, doc), (E.CHANGE_REJECTED, "shape_invalid"))


# --------------------------------------------------------------------------------------------- P-2 coverage

class CoverageTests(unittest.TestCase):
    def _cov(self, coverage, gaps=(), status="partial", j=None, **kw):
        return outcome(validate, result(j, status=status, coverage=coverage, gaps=list(gaps), **kw), j)

    def test_v29_complete_inventory_with_partial_health(self):
        coverage = [cov("inventory", "complete", "full_scan"), cov("health", "partial", "full_scan"),
                    cov("changes", "partial", "query_window")]
        self.assertIsNone(self._cov(coverage, [gap("throttled", "health")]))
        coverage[1] = cov("health", "unknown", "none")
        self.assertIsNone(self._cov(coverage, [gap("permission_denied", "health")]))

    def test_v30_v31_lookup_events_never_complete(self):
        for basis in ("query_window", "event_continuity", "full_scan"):
            coverage = [cov("inventory", "complete", "full_scan"), cov("health", "complete", "full_scan"),
                        cov("changes", "complete", basis)]
            self.assertEqual(self._cov(coverage, status="complete"), (E.RESULT_INVALID, "coverage_outcome_invalid"))

    def test_file_integrity_is_never_an_event_completeness_basis(self):
        coverage = [cov("inventory", "complete", "full_scan"), cov("health", "complete", "full_scan"),
                    cov("changes", "complete", "digest_chain")]
        self.assertEqual(self._cov(coverage, status="complete"), (E.RESULT_INVALID, "coverage_outcome_invalid"))

    def test_v32_complete_health_needs_every_reading(self):
        res = [inst(I_A), inst(I_B, "terminated", ("unknown", "unknown"))]
        self.assertEqual(self._cov(result()["coverage"], resources=res),
                         (E.RESULT_INVALID, "coverage_outcome_invalid"))
        health_partial = [cov("inventory", "complete", "full_scan"), cov("health", "partial", "full_scan"),
                          cov("changes", "partial", "query_window")]
        self.assertIsNone(self._cov(health_partial, [gap("api_unavailable", "health")], resources=res))

    def test_complete_health_needs_the_status_operation_and_complete_inventory(self):
        j = job(ops=(LIST, EVENTS))
        self.assertEqual(self._cov(result()["coverage"], j=j), (E.RESULT_INVALID, "coverage_outcome_invalid"))
        coverage = [cov("inventory", "partial", "full_scan"), cov("health", "complete", "full_scan"),
                    cov("changes", "partial", "query_window")]
        self.assertEqual(self._cov(coverage, [gap("throttled", "inventory")]),
                         (E.RESULT_INVALID, "coverage_outcome_invalid"))

    def test_v33_unsupported_health(self):
        b = binding()
        j = job(manifest=NOHEALTH_MANIFEST, ops=(LIST, EVENTS))
        coverage = [cov("inventory", "complete", "full_scan"), cov("health", "unsupported", "none"),
                    cov("changes", "partial", "query_window")]
        self.assertIsNone(outcome(validate, result(j, coverage=coverage), j, b, NoHealthProfile().for_binding(b),
                                  NOHEALTH_MANIFEST))
        coverage[1] = cov("health", "unsupported", "none")
        self.assertEqual(self._cov(coverage), (E.RESULT_INVALID, "coverage_outcome_invalid"))  # ops declared

    def test_v52_missing_unit_refused(self):
        coverage = [cov("inventory", "complete", "full_scan"), cov("changes", "partial", "query_window")]
        self.assertEqual(self._cov(coverage), (E.RESULT_INVALID, "coverage_unit_missing"))
        self.assertEqual(self._cov([]), (E.RESULT_INVALID, "coverage_unit_missing"))

    def test_duplicate_unit_refused(self):
        coverage = result()["coverage"] + [cov("health", "partial", "full_scan")]
        self.assertEqual(self._cov(coverage, [gap("throttled", "health")]),
                         (E.RESULT_INVALID, "coverage_unit_duplicate"))

    def test_v53_whole_stream_gap_contradicts_complete(self):
        self.assertEqual(self._cov(result()["coverage"], [gap("throttled")]),
                         (E.RESULT_INVALID, "coverage_gap_contradiction"))
        self.assertEqual(self._cov(result()["coverage"], [gap("throttled", t=None)]),
                         (E.RESULT_INVALID, "coverage_gap_contradiction"))
        coverage = [cov("inventory", "partial", "full_scan"), cov("health", "unknown", "none"),
                    cov("changes", "partial", "query_window")]
        self.assertIsNone(self._cov(coverage, [gap("timeout")]))

    def test_v54_unrequested_unit_refused(self):
        coverage = result()["coverage"] + [cov("relationships", "complete", "full_scan")]
        self.assertEqual(self._cov(coverage), (E.RESULT_INVALID, "coverage_unit_unrequested"))
        self.assertEqual(self._cov(result()["coverage"], [gap("throttled", "relationships")]),
                         (E.RESULT_INVALID, "coverage_unit_unrequested"))
        self.assertEqual(self._cov(result()["coverage"] + [cov("inventory", "complete", "full_scan", t=S.VPC)])[0],
                         E.RESULT_OUT_OF_SCOPE)

    def test_v55_partial_needs_gap(self):
        coverage = [cov("inventory", "complete", "full_scan"), cov("health", "partial", "full_scan"),
                    cov("changes", "partial", "query_window")]
        self.assertEqual(self._cov(coverage), (E.RESULT_INVALID, "coverage_gap_contradiction"))
        coverage[1] = cov("health", "unknown", "none")
        self.assertEqual(self._cov(coverage), (E.RESULT_INVALID, "coverage_gap_contradiction"))

    def test_sampled_is_never_admitted_for_aws(self):
        coverage = [cov("inventory", "sampled", "sampled"), cov("health", "unknown", "none"),
                    cov("changes", "partial", "query_window")]
        self.assertEqual(self._cov(coverage, [gap("throttled", "health")]),
                         (E.RESULT_INVALID, "coverage_outcome_invalid"))

    def test_continuity_gap_is_a_changes_gap(self):
        coverage = result()["coverage"]
        self.assertIsNone(self._cov(coverage, [gap("continuity_gap", "changes")]))
        self.assertEqual(self._cov(coverage, [gap("continuity_gap")]),
                         (E.RESULT_INVALID, "coverage_gap_contradiction"))

    def test_result_status_consistency(self):
        j = job(names=("inventory", "health"), ops=(LIST, STATUS), mode="scan")
        complete = [cov("inventory", "complete", "full_scan"), cov("health", "complete", "full_scan")]
        self.assertIsNone(self._cov(complete, status="complete", j=j, events=[], changes=[]))
        self.assertEqual(self._cov(complete, status="partial", j=j, events=[], changes=[]),
                         (E.RESULT_INVALID, "status_inconsistent"))
        self.assertEqual(self._cov(result()["coverage"], status="complete"),
                         (E.RESULT_INVALID, "status_inconsistent"))
        failed = P3.failed_result(job(), "timeout")
        accepted = validate(failed)
        self.assertEqual((accepted.status, accepted.coverage, accepted.gaps),
                         ("failed", (), ((None, None, None, "timeout"),)))
        failed["coverage"] = [cov("inventory", "unknown", "none")]
        self.assertEqual(outcome(validate, failed), (E.RESULT_INVALID, "status_inconsistent"))

    def test_relationships_complete_needs_every_derived_edge(self):
        j = job(names=("inventory", "health", "relationships"), ops=(LIST, STATUS), mode="scan")
        res = [inst(I_A), inst(I_B, "terminated", ("not-applicable", "not-applicable"))]
        derived = AV.PROFILE.derive([(r["type"], r["native"]) for r in res])
        self.assertTrue(derived)
        coverage = [cov("inventory", "complete", "full_scan"), cov("health", "complete", "full_scan"),
                    cov("relationships", "complete", "full_scan")]
        self.assertIsNone(self._cov(coverage, status="complete", j=j, resources=res, events=[], changes=[],
                                    relationships=derived))
        self.assertEqual(self._cov(coverage, status="complete", j=j, resources=res, events=[], changes=[],
                                   relationships=derived[1:]), (E.RESULT_INVALID, "coverage_outcome_invalid"))
        j2 = job(ops=(LIST, STATUS, EVENTS))
        self.assertEqual(outcome(validate, result(j2, relationships=derived), j2),
                         (E.RESULT_OUT_OF_SCOPE, "coverage_unit_unrequested"))


# --------------------------------------------------------------------------------------------- malformed input

class MalformedTests(unittest.TestCase):
    def _bytes(self, doc):
        return canonical.canonical_bytes(json.loads(json.dumps(doc)))

    def _decode(self, data, j=None):
        b = binding()
        return P3.decode_result(data, j or job(), MANIFEST, REGISTRY, b, AV.PROFILE.for_binding(b))

    def test_valid_bytes_decode(self):
        self.assertEqual(self._decode(self._bytes(result())), validate(result()))

    def test_v34_lone_surrogate_refused(self):
        data = self._bytes(result()).replace(b'"RunInstances"', b'"Run\\ud800Instances"')
        self.assertIn(b"\\ud800", data)
        self.assertEqual(outcome(self._decode, data), (E.RESULT_INVALID, "shape_invalid"))
        doc = result(events=[event("e1", "StartInstances", 1, occurred="2026-01-01T09:00:10\ud800Z")], changes=[])
        self.assertEqual(outcome(validate, doc), (E.RESULT_INVALID, "event_time_invalid"))

    def test_v35_non_integer_number_refused(self):
        for number in (b"1.5", b"1e400"):
            data = self._bytes(result()).replace(b'"duplicates":0', b'"duplicates":' + number)
            self.assertIn(number, data)
            self.assertEqual(outcome(self._decode, data), (E.RESULT_INVALID, "shape_invalid"))

    def test_v36_event_limit(self):
        limits = {"max_resources": 2, "max_output_bytes": 1_048_576, "max_runtime_ms": 120_000}
        j = job(limits=limits)
        evs = [event(f"e{n}", "StartInstances", n + 1) for n in range(3)]
        self.assertEqual(outcome(validate, result(j, events=evs, changes=[]), j),
                         (E.RESULT_LIMIT_EXCEEDED, "limit_exceeded"))

    def test_output_byte_limit(self):
        limits = {"max_resources": 100, "max_output_bytes": 1024, "max_runtime_ms": 120_000}
        j = job(limits=limits)
        self.assertEqual(outcome(self._decode, self._bytes(result(j)), j),
                         (E.RESULT_LIMIT_EXCEEDED, "limit_exceeded"))

    def test_v37_unknown_refusal_code(self):
        doc = result()
        doc["refusals"]["event_guessed"] = 1
        self.assertEqual(outcome(validate, doc), (E.RESULT_INVALID, "refusal_code_unknown"))
        doc = result()
        del doc["refusals"]["event_unresolved"]
        self.assertEqual(outcome(validate, doc), (E.RESULT_INVALID, "refusal_code_unknown"))
        doc = result()
        doc["refusals"]["event_unresolved"] = -1
        self.assertEqual(outcome(validate, doc), (E.RESULT_INVALID, "shape_invalid"))
        doc = result()
        doc["refusals"]["event_scope_mismatch"] = 2
        self.assertEqual(validate(doc).refusals["event_scope_mismatch"], 2)

    def test_unknown_fields_refused(self):
        doc = result()
        doc["actors"] = []
        self.assertEqual(outcome(validate, doc), (E.RESULT_INVALID, "shape_invalid"))
        ch = change(I_A, "added", key="e1")
        ch["actor"] = None
        self.assertEqual(outcome(validate, result(changes=[ch])), (E.CHANGE_REJECTED, "shape_invalid"))

    def test_oversized_timestamp_and_identifiers(self):
        ev = event("e1", "StartInstances", 1, occurred="2" * 300)
        self.assertEqual(outcome(validate, result(events=[ev], changes=[])),
                         (E.RESULT_INVALID, "event_time_invalid"))
        ev = event("e1" + "x" * 20, "StartInstances", 1)
        self.assertEqual(outcome(validate, result(events=[ev], changes=[])), (E.RESULT_INVALID, "event_invalid"))

    def test_malformed_and_unhashable_identifiers_never_raise(self):
        def ev_key(d):
            d["events"][0]["event_key"] = ["e1"]

        def ev_op(d):
            d["events"][0]["operation"] = [EVENTS]

        def ev_kind(d):
            d["events"][0]["time"]["occurred"]["timestamp_kind"] = ["k"]

        def ch_type(d):
            d["changes"][0]["type"] = [S.INSTANCE]

        def ch_key(d):
            d["changes"][0]["event_key"] = {"k": 1}

        def cov_cap(d):
            d["coverage"][0]["capability"] = ["inventory"]

        def gap_cap(d):
            d["gaps"] = [gap("throttled", ["health"])]

        def res_op(d):
            d["resources"][0]["operation"] = [LIST]

        def edge_type(d):
            d["relationships"] = [{"name": "in_vpc", "source": {"type": [S.INSTANCE], "uid": I_A},
                                   "target": {"type": S.VPC, "uid": VPC, "name": None, "namespace": None},
                                   "basis": "declared", "evidence": "VpcId"}]

        def api_name(d):
            d["events"][0]["api"]["name"] = ["RunInstances"]

        for edit in (ev_key, ev_op, ev_kind, ch_type, ch_key, cov_cap, gap_cap, res_op, edge_type, api_name):
            doc = result()
            edit(doc)
            got = outcome(validate, doc)
            self.assertIsNotNone(got, edit.__name__)


# --------------------------------------------------------------------------------------------- determinism

class DeterminismTests(unittest.TestCase):
    def test_delivery_order_does_not_change_the_accepted_result(self):
        base = result(resources=[inst(I_A), inst(I_B, "terminated", ("not-applicable", "not-applicable")),
                                 inst(I_C)],
                      events=[event("e1", "RunInstances", 1), event("e2", "TerminateInstances", 2),
                              event("e3", "RunInstances", 1, page=2), event("e4", "StopInstances", 4)],
                      changes=[change(I_A, "added", key="e1", seq=1), change(I_B, "deleted", key="e2", seq=2),
                               change(I_A, "added", key="e3", seq=3), change(I_C, "modified", key="e4", seq=4),
                               change(I_B, "deleted", "observed_state", seq=5)])
        reference = validate(base)
        for perm in itertools.permutations(range(4)):
            doc = copy.deepcopy(base)
            doc["events"] = [base["events"][i] for i in perm]
            doc["changes"] = [base["changes"][i] for i in perm] + [base["changes"][4]]
            doc["resources"] = doc["resources"][::-1]
            doc["coverage"] = doc["coverage"][::-1]
            self.assertEqual(validate(doc), reference, perm)

    def test_delivery_metadata_changes_deliveries_not_identities(self):
        a = validate(result())
        moved = result(events=[event("e1", "RunInstances", 1, page=5, pos=9, observed=T0 + 900_000),
                               event("e2", "TerminateInstances", 2, page=6)])
        b = validate(moved)
        self.assertNotEqual(a, b)
        self.assertEqual([(e.identity, e.projection_digest, e.core_digest) for e in a.events],
                         [(e.identity, e.projection_digest, e.core_digest) for e in b.events])
        self.assertEqual([c.rci for c in a.changes], [c.rci for c in b.changes])
        self.assertNotEqual([e.deliveries for e in a.events], [e.deliveries for e in b.events])

    def test_v51_three_or_more_conflicting_copies_any_order(self):
        copies = [event("e1", "RunInstances", 1), event("e2", "StartInstances", 1),
                  event("e3", "StopInstances", 1), event("e4", "RunInstances", 1, page=3)]
        changes = [change(I_A, "added", key="e1", seq=1), change(I_A, "modified", key="e2", seq=2),
                   change(I_A, "modified", key="e3", seq=3), change(I_A, "added", key="e4", seq=4)]
        dispositions = []
        for perm in itertools.permutations(range(4)):
            doc = result(events=[copies[i] for i in perm], changes=[changes[i] for i in perm])
            a = validate(doc)
            self.assertEqual(a.events, ())
            self.assertEqual(a.changes, ())
            dispositions.append((a.quarantined_events, a.quarantined_changes))
        self.assertTrue(all(d == dispositions[0] for d in dispositions))
        quarantined_events, quarantined_changes = dispositions[0]
        self.assertEqual(len(quarantined_events), 3)  # three distinct variants; the two RunInstances collapse
        self.assertEqual(len({e.identity for e in quarantined_events}), 1)
        self.assertEqual(len(quarantined_changes), 3)

    def test_v50_projection_difference_is_conflict_within_result(self):
        doc = result(events=[event("e1", "RunInstances", 1, act="withheld"),
                             event("e9", "RunInstances", 1, act="unknown")],
                     changes=[change(I_A, "added", key="e1", seq=1), change(I_A, "added", key="e9", seq=2)])
        a = validate(doc)
        self.assertEqual(len(a.quarantined_events), 2)
        self.assertEqual(len({e.core_digest for e in a.quarantined_events}), 1)  # provider core is equal
        self.assertEqual(len({e.projection_digest for e in a.quarantined_events}), 2)


# --------------------------------------------------------------------------------------------- review findings

class ReviewFindingTests(unittest.TestCase):
    """P3-GPT-007 to 009 (increment-1.md section 7). Expected outcomes follow from the reconciled identity and
    binding rules (reconciliation sections 3, 4 and 6), not from implementation output."""

    LATE = T0 + 600_000 - 400    # bracket ends 09:10:00.000; an occurrence at 09:20:00 lies 600 s beyond it
    EARLY = T0 + 1_200_000       # bracket after the occurrence: not flagged

    def _copy(self, key, observed, page, name="StartInstances"):
        return event(key, name, 1, occurred="2026-01-01T09:20:00Z", observed=observed, page=page)

    def test_v59_discrepancy_flag_aggregates_every_delivery(self):
        copies = [self._copy("e1", self.LATE, 1), self._copy("e2", self.EARLY, 2), self._copy("e3", self.EARLY, 3),
                  self._copy("e4", self.LATE, 4)]
        for size in (2, 3, 4):
            seen = []
            for perm in itertools.permutations(copies[:size]):
                a = validate(result(events=list(perm), changes=[]))
                e = a.events[0]
                seen.append(a)
                self.assertEqual(len(a.events), 1)
                self.assertTrue(e.apparent_clock_discrepancy)  # any flagged delivery flags the event
                self.assertEqual([d[4] for d in e.deliveries], [d[1] in (1, 4) for d in sorted(
                    (c["provenance"]["page"], c["provenance"]["page"]) for c in copies[:size])])
                self.assertEqual(a.host_counters["apparent_clock_discrepancies"], 1)  # affected events
                self.assertEqual(a.host_counters["apparent_clock_discrepancy_deliveries"],
                                 sum(1 for c in copies[:size] if c["provenance"]["page"] in (1, 4)))
                self.assertEqual(e.occurred.raw, "2026-01-01T09:20:00Z")  # never rewritten
                self.assertEqual(a.quarantined_events, ())               # never a conflict or contradiction
            self.assertTrue(all(x == seen[0] for x in seen), size)
        unflagged = validate(result(events=[self._copy("e2", self.EARLY, 2), self._copy("e3", self.EARLY, 3)],
                                    changes=[]))
        self.assertFalse(unflagged.events[0].apparent_clock_discrepancy)
        self.assertEqual(unflagged.host_counters["apparent_clock_discrepancy_deliveries"], 0)

    def test_v59_conflicting_variants_keep_their_own_flags(self):
        variants = [self._copy("e1", self.LATE, 1), self._copy("e2", self.EARLY, 2),
                    self._copy("e3", self.EARLY, 3, "StopInstances"), self._copy("e4", self.EARLY, 4, "StopInstances")]
        seen = []
        for perm in itertools.permutations(variants):
            a = validate(result(events=list(perm), changes=[]))
            flags = {e.record["api"]["name"]: e.apparent_clock_discrepancy for e in a.quarantined_events}
            self.assertEqual(flags, {"StartInstances": True, "StopInstances": False})
            self.assertEqual(a.host_counters["apparent_clock_discrepancies"], 1)
            seen.append(a)
        self.assertTrue(all(x == seen[0] for x in seen))

    def _unidentified(self, key, page, pos, observed, name="StartInstances"):
        return event(key, name, 1, act="unavailable", scheme="unavailable", status="unavailable", page=page,
                     pos=pos, observed=observed)

    def test_v60_unidentified_observations_bind_to_deliveries_deterministically(self):
        b = binding()
        prof = NoIdSourceProfile().for_binding(b)
        evs = [self._unidentified("e1", 1, 0, T0 + 300_000), self._unidentified("e2", 3, 7, T0 + 900_000),
               self._unidentified("zz", 1, 5, T0 + 300_000)]
        reference = None
        for job_id in (JOB_ID, OTHER_JOB):
            j = job(manifest=NOID_MANIFEST, job_id=job_id)
            runs = [validate(result(j, events=list(perm), changes=[]), j, b, prof, NOID_MANIFEST)
                    for perm in itertools.permutations(evs)]
            self.assertTrue(all(r == runs[0] for r in runs))      # identity-to-delivery binding is order-free
            pairs = {e.observation_id: e.deliveries for e in runs[0].events}
            self.assertEqual(len(pairs), 3)                       # distinct observations stay distinct
            self.assertTrue(all(e.provider_event_id is None for e in runs[0].events))  # no fabricated PEI
            if reference is None:
                reference = pairs
            else:
                self.assertTrue(set(pairs).isdisjoint(reference))  # separate acquisitions never merge
        # Exact duplicates (equal in everything but the result-local handle) keep their multiplicity.
        j = job(manifest=NOID_MANIFEST)
        dup = [self._unidentified("e1", 2, 2, T0 + 300_000), self._unidentified("e2", 2, 2, T0 + 300_000)]
        a = validate(result(j, events=dup, changes=[]), j, b, prof, NOID_MANIFEST)
        self.assertEqual(len({e.observation_id for e in a.events}), 2)
        self.assertEqual(a, validate(result(j, events=dup[::-1], changes=[]), j, b, prof, NOID_MANIFEST))
        # Delivery metadata may change which delivery an ordinal names, never the set of identities.
        moved = [self._unidentified("e1", 9, 0, T0 + 300_000), self._unidentified("e2", 1, 0, T0 + 300_000)]
        c = validate(result(j, events=moved, changes=[]), j, b, prof, NOID_MANIFEST)
        self.assertEqual({e.observation_id for e in a.events}, {e.observation_id for e in c.events})
        self.assertNotEqual(a, c)

    def test_v61_substituted_binding_or_profile_refused(self):
        trusted = binding()
        j = job(b=trusted)
        doc = result(j)

        def check(b, prof):
            return outcome(P3.validate_result, json.loads(json.dumps(doc)), j, MANIFEST, REGISTRY, b, prof)

        self.assertIsNone(check(trusted, AV.PROFILE.for_binding(trusted)))
        for b in (binding(account=OTHER_ACCOUNT), binding(region=OTHER_REGION),
                  I.Binding(TENANT, BINDING_ID, "aws", "aws-us-gov", (ACCOUNT, REGION), frozenset())):
            self.assertEqual(check(b, AV.PROFILE.for_binding(b) if b.partition == "aws" else
                                   AV.PROFILE.for_binding(trusted)),
                             (E.RESULT_JOB_MISMATCH, "binding_inconsistent"), b.scope + (b.partition,))
        self.assertEqual(check(trusted, AV.PROFILE.for_binding(binding(region=OTHER_REGION))),
                         (E.RESULT_INVALID, "binding_inconsistent"))
        self.assertEqual(check(trusted, AV.PROFILE), (E.RESULT_INVALID, "binding_inconsistent"))
        # A job decoded under another binding with the same identifiers does not fit the trusted binding.
        other = binding(account=OTHER_ACCOUNT)
        j_other = job(b=other)
        self.assertEqual(outcome(P3.validate_result, result(j_other), j_other, MANIFEST, REGISTRY, trusted,
                                 AV.PROFILE.for_binding(trusted)), (E.RESULT_JOB_MISMATCH, "binding_inconsistent"))
        # A manifest other than the job's is refused before any evidence is read.
        self.assertEqual(outcome(P3.validate_result, doc, j, NOHEALTH_MANIFEST, REGISTRY, trusted,
                                 AV.PROFILE.for_binding(trusted))[0], E.RESULT_JOB_MISMATCH)


# --------------------------------------------------------------------------------------------- compatibility

class CompatibilityTests(unittest.TestCase):
    def test_v38_v02_documents_stay_with_v02(self):
        m2 = AP.load_manifest(REGISTRY)
        self.assertEqual(m2.digest, AP.APPROVED_MANIFEST_DIGEST)
        self.assertIs(P3.select_protocol(m2.document), P2)
        self.assertIs(P3.select_protocol({"contract_version": P1.PROTOCOL_VERSION}), P1)
        self.assertIs(P3.select_protocol(MANIFEST.document), P3)
        self.assertEqual(outcome(P3.select_protocol, {"contract_version": "ca-adapter-protocol/0.4"}),
                         (E.PROTOCOL_VERSION_MISMATCH, None))
        self.assertEqual(P2.PROTOCOL_VERSION, "ca-adapter-protocol/0.2")
        self.assertIsInstance(AP.PROFILE, P2.ProviderProfile)
        self.assertNotIsInstance(AV.PROFILE, P2.ProviderProfile)

    def test_v39_exact_version_refusals(self):
        m2 = AP.load_manifest(REGISTRY)
        self.assertEqual(outcome(P3.decode_manifest, m2.document, REGISTRY)[0], E.PROTOCOL_VERSION_MISMATCH)
        self.assertEqual(outcome(P2.decode_manifest, MANIFEST.document, REGISTRY)[0], E.PROTOCOL_VERSION_MISMATCH)
        b = binding()
        grant = P2.ClusterGrant(TENANT, BINDING_ID, frozenset({S.INSTANCE}))
        j2 = P2.authorize_job(m2, REGISTRY, b, JOB_ID, [S.INSTANCE], [LIST], (), acquisition_scope="cluster",
                              grant=grant)
        self.assertEqual(outcome(P3.decode_job, j2.document, MANIFEST, REGISTRY, b, grant)[0],
                         E.PROTOCOL_VERSION_MISMATCH)
        self.assertEqual(outcome(P2.decode_job, job().document, m2, REGISTRY, b, grant)[0],
                         E.PROTOCOL_VERSION_MISMATCH)
        r2 = P2.failed_result(j2, "timeout")
        self.assertEqual(outcome(validate, r2)[0], E.PROTOCOL_VERSION_MISMATCH)
        self.assertEqual(outcome(P2.validate_result, result(), j2, REGISTRY, b, AP.PROFILE.for_binding(b))[0],
                         E.PROTOCOL_VERSION_MISMATCH)
        self.assertEqual(P2.validate_result(r2, j2, REGISTRY, b, AP.PROFILE.for_binding(b)).status, "failed")

    def test_v03_is_not_activated_in_the_worker_or_runtime(self):
        # AWS Stage 2 GO (D-S2-1): the separate trusted Stage 2 profile is the one addition; still an exact set.
        # B-1 GO: the restricted 0.4 module reuses the 0.3 internals (exact versions; never activated, see
        # test_relationship_identity.ActivationTests); still an exact set.
        allowed = {Path("src/cloud_autopsy/core/protocol_v3.py"), Path("src/cloud_autopsy/app/aws_profile_v3.py"),
                   Path("src/cloud_autopsy/app/aws_profile_stage2.py"), Path("src/cloud_autopsy/core/protocol_v4.py"),
                   # Stage 3B-1 GO: the inactive 0.5 module reuses the same internals (test_protocol_v5.ActivationTests).
                   Path("src/cloud_autopsy/core/protocol_v5.py")}
        users = {p.relative_to(REPO) for p in (REPO / "src").rglob("*.py")
                 if "protocol_v3" in p.read_text(encoding="utf-8")}
        self.assertEqual(users, allowed)


if __name__ == "__main__":
    unittest.main()
