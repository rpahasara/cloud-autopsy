"""CA-MS-06: the inherited protocol 0.3 partition boundary (security correction). Synthetic only.

``bound_scope`` carries an account and a region, never a partition. Before the correction the 0.3 host therefore
accepted a result under an ``aws`` binding with a trusted profile bound to ``aws-cn`` or ``aws-us-gov`` and the same
account and region, including native ARNs that contradict the binding. A trusted profile now reports the partition
it was bound to (``bound_partition``, ``None`` by default) and the host refuses any difference.

The approved manifests serve the ``aws`` partition only. The ``aws-cn`` and ``aws-us-gov`` positive cases use
test-only copies of those manifests, decoded in memory; nothing here approves another partition.
"""

import json
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
for extra in (REPO / "src", REPO / "tools", Path(__file__).resolve().parent):
    if str(extra) not in sys.path:
        sys.path.insert(0, str(extra))

import aws_stage2_fixtures as F  # noqa: E402
import test_aws_stage2 as M  # noqa: E402
import test_wp4a_aws_protocol_v3 as W  # noqa: E402
from cloud_autopsy.app import aws_profile as AP  # noqa: E402
from cloud_autopsy.app import aws_profile_v3 as AV  # noqa: E402
from cloud_autopsy.app import aws_profile_v4 as AP4  # noqa: E402
from cloud_autopsy.core import errors as E  # noqa: E402
from cloud_autopsy.core import identity as I  # noqa: E402
from cloud_autopsy.core import protocol_v2 as P2  # noqa: E402
from cloud_autopsy.core import protocol_v3 as P3  # noqa: E402
from cloud_autopsy.worker.adapters.aws_adapter import specs as S  # noqa: E402

PARTITIONS = ("aws", "aws-cn", "aws-us-gov")
ASG, TG, LB, INST = M.ASG, M.TG, M.LB, M.INST
MISMATCH = (E.RESULT_INVALID, "binding_inconsistent")


def bind(partition="aws", account=M.ACCOUNT, region=M.REGION):
    return I.Binding(M.TENANT, M.BINDING_ID, "aws", partition, (account, region), frozenset())


def move(value, partition):
    """The same synthetic document with every ARN (plain or CAR-encoded) in another partition."""
    text = json.dumps(value).replace("arn:aws:", f"arn:{partition}:")
    return json.loads(text.replace("arn%3Aaws%3A", f"arn%3A{partition}%3A"))


def result_of(fn, *args):
    """``None`` when accepted, else ``(code, reason)``."""
    exc = M.refusal(fn, *args)
    return None if exc is None else (exc.code, getattr(exc, "reason", None))


def pinned(profile, configuration):
    """Test-only: ``profile``'s rules for one other, exactly named configuration."""
    class Pinned(type(profile)):
        def trusted_configuration(self):
            return configuration
    return Pinned()


class Path03:
    """One 0.3 path (manifest, registry, profile, acquisition) under any partition. ``configuration`` is the
    exact one of its test-only manifest, which only the test-only profile of ``profiles`` names."""

    def __init__(self, manifest, registry, profile, acquire, configuration):
        self.registry, self.profile, self.acquire = registry, profile, acquire
        multi_profile = pinned(profile, configuration)
        self.profiles = {p: profile if p == "aws" else multi_profile for p in PARTITIONS}
        # The test-only manifest serves every partition: the profile is compared with the binding, not the manifest.
        served = dict(json.loads(json.dumps(manifest.document)), partitions=list(PARTITIONS))
        multi = P3.decode_manifest(served, registry)
        self.manifests = {p: manifest if p == "aws" else multi for p in PARTITIONS}

    def job(self, like, partition):
        """``like`` (an approved ``aws`` job) re-authorized under another partition's test-only manifest."""
        if partition == "aws":
            return like
        d, b = like.document, bind(partition)
        grant = P2.ClusterGrant(b.tenant_id, b.binding_id, frozenset(d["resource_types"]))
        return P3.authorize_job(self.manifests[partition], self.registry, b, d["job_id"], d["resource_types"],
                                d["operations"], d["requested_capabilities"], (), d["limits"],
                                acquisition_scope="cluster", mode=d["mode"], watch_window_ms=d["watch_window_ms"],
                                grant=grant, time_window=d["time_window"])

    def validate(self, doc, job, binding, profile):
        return P3.validate_result(json.loads(json.dumps(doc)), job, self.manifests[binding.partition],
                                  self.registry, binding, profile)


STAGE2 = Path03(M.MAN, M.REG, M.P.PROFILE, lambda src, j: M.produce(src, j.document)[0],
                ("aws-ec2", "0.2.0", "ca-jcs-profile-sha256/0.1-provisional:"
                 "05b04ad22b57d579c10ec1890c9585b576689902fad49e8aa2270c461d9ae1e3", M.P.APPROVED_REGISTRY_DIGEST))
WP4A = Path03(W.MANIFEST3, W.REGISTRY, AV.PROFILE, lambda src, j: W.produce(src, j.document)[0],
              ("aws-ec2", "0.1.0", "ca-jcs-profile-sha256/0.1-provisional:"
               "f2f48eb6cda2175c9f070c3675faef536951f168ff2d5bd46462ad3856fa2073", AP.APPROVED_REGISTRY_DIGEST))


def stage2_cases():
    """label -> (aws job, source, expected status)."""
    empty = F.responses(asgs=[], tgs=[], lbs=[])
    types = (ASG, TG, LB)
    event = F.event(F.guid(1), F.ELB, "ModifyLoadBalancerAttributes", resources=[(M.LB_T, F.lb_arn())])
    return {
        "complete, no relationships": (M.job(types=types, mode="scan", skip=("health", "relationships")),
                                       F.responses(), "complete"),
        "complete, legacy relationships": (M.job(types=(ASG, TG, LB, INST, S.SUBNET), mode="scan", skip=("health",)),
                                           F.responses(), "complete"),
        "complete, empty": (M.job(types=types, mode="scan", skip=("health", "relationships")), empty, "complete"),
        "partial, events and changes": (M.job(), F.responses(events=[event]), "partial"),
    }


def wp4a_cases():
    return {
        "complete, no relationships": (W.job3(mode="scan", health=False, relationships=False), W.AF.SCENARIOS["inventory"](),
                                       "complete"),
        "complete, legacy relationships": (W.job3(mode="scan", health=False), W.AF.SCENARIOS["inventory"](),
                                           "complete"),
        "partial, events and changes": (W.job3(), W.AF.SCENARIOS["watch_changes"](), "partial"),
        "failed acquisition": (W.job3(mode="scan"), W.AF.SCENARIOS["api_unavailable"](), "failed"),
    }


class MatrixTests(unittest.TestCase):
    """Every result shape, every binding partition, every profile partition: accepted exactly when they match."""

    def check(self, path, cases):
        for label, (like, source, status) in cases.items():
            for own in PARTITIONS:
                job = path.job(like, own)
                doc = path.acquire(move(source, own), job)
                self.assertEqual(doc["status"], status, (label, own))
                docs = {"adapter": doc, "platform failure": P3.failed_result(job, "timeout")}
                for bound in PARTITIONS:
                    profile = path.profiles[own].for_binding(bind(bound))  # only its partition can differ
                    self.assertEqual(profile.bound_scope(), (M.ACCOUNT, M.REGION))  # the old check saw no difference
                    for kind, candidate in docs.items():
                        # native ARNs of the binding's partition, and ARNs that fit only the mismatched profile
                        text = json.dumps(candidate)
                        for arns in {text, text.replace(f"arn:{own}:", f"arn:{bound}:")}:
                            got = result_of(path.validate, json.loads(arns), job, bind(own), profile)
                            self.assertEqual(got, None if bound == own else MISMATCH, (label, kind, own, bound))
                accepted = path.validate(doc, job, bind(own), path.profiles[own].for_binding(bind(own)))
                self.assertEqual(accepted.status, status)
                self.assertIs(accepted.coverage_verified, False)
                for r in accepted.resources:
                    self.assertEqual(I.parse_car(r.identity.car)[1], own)

    def test_stage2(self):
        self.check(STAGE2, stage2_cases())

    def test_wp4a(self):
        self.check(WP4A, wp4a_cases())

    def test_the_cases_cover_what_they_name(self):
        docs = {label: STAGE2.acquire(src, j) for label, (j, src, _s) in stage2_cases().items()}
        self.assertEqual(docs["complete, no relationships"]["relationships"], [])
        self.assertTrue(docs["complete, legacy relationships"]["relationships"])
        self.assertEqual(docs["complete, empty"]["resources"], [])
        for docs_ in (docs, {label: WP4A.acquire(src, j) for label, (j, src, _s) in wp4a_cases().items()}):
            self.assertTrue(docs_["partial, events and changes"]["events"])
            self.assertTrue(docs_["partial, events and changes"]["changes"])
            self.assertTrue(docs_["complete, legacy relationships"]["relationships"])
        self.assertIn("arn:aws:", json.dumps(docs["complete, no relationships"]))


class BoundaryTests(unittest.TestCase):
    def setUp(self):
        self.job, source, _status = stage2_cases()["complete, no relationships"]
        self.doc = STAGE2.acquire(source, self.job)

    def outcome(self, profile, doc=None, binding=None):
        return result_of(STAGE2.validate, doc or self.doc, self.job, binding or bind(), profile)

    def test_contradictory_native_arns_are_refused_by_the_correct_profile(self):
        good = M.P.PROFILE.for_binding(bind())
        self.assertIsNone(self.outcome(good))
        for partition in PARTITIONS[1:]:
            self.assertEqual(self.outcome(good, move(self.doc, partition)), (E.RESULT_FIELD_NOT_ALLOWED, None))
            one = json.loads(json.dumps(self.doc))  # a single contradictory resource is enough
            one["resources"][0] = move(one["resources"][0], partition)
            self.assertEqual(self.outcome(good, one), (E.RESULT_FIELD_NOT_ALLOWED, None))

    def test_the_byte_decoder_applies_the_same_boundary(self):
        raw = M.A2.encode(move(self.doc, "aws-cn"))
        self.assertEqual(result_of(P3.decode_result, raw, self.job, M.MAN, M.REG, bind(),
                                   M.P.PROFILE.for_binding(bind("aws-cn"))), MISMATCH)

    def test_unbound_profiles_are_refused(self):
        for path in (STAGE2, WP4A):
            self.assertIsNone(path.profile.bound_partition())
            self.assertEqual(path.profile.for_binding(bind("aws-us-gov")).bound_partition(), "aws-us-gov")
        self.assertIsNone(P3.ProviderProfileV3().bound_partition())  # deny by default
        self.assertEqual(self.outcome(M.P.PROFILE), MISMATCH)
        job, source, _status = wp4a_cases()["complete, no relationships"]
        doc = WP4A.acquire(source, job)
        self.assertIsNone(result_of(WP4A.validate, doc, job, bind(), AV.PROFILE.for_binding(bind())))
        for profile in (AV.PROFILE, AV.AwsProfileV3(AP.PROFILE.for_binding(bind()), bind().scope)):  # no partition
            self.assertEqual(result_of(WP4A.validate, doc, job, bind(), profile), MISMATCH)

    def test_a_profile_must_state_exactly_the_binding_partition(self):
        for stated in (None, "", "AWS", "aws ", "aws-cn", ("aws",), ["aws"], True):
            class Stated(M.P.AwsProfileStage2):
                def bound_partition(self, value=stated):
                    return value
            self.assertEqual(self.outcome(Stated(M.S2.Scope("aws", M.ACCOUNT, M.REGION))), MISMATCH, repr(stated))

    def test_a_scope_only_profile_is_refused(self):
        class ScopeOnly(M.P.AwsProfileStage2):  # written against the earlier interface: no partition declared
            bound_partition = P3.ProviderProfileV3.bound_partition
        self.assertEqual(self.outcome(ScopeOnly(M.S2.Scope("aws", M.ACCOUNT, M.REGION))), MISMATCH)

    def test_incompatible_profiles_are_refused(self):
        self.assertEqual(self.outcome(AP.PROFILE.for_binding(bind()))[0], E.RESULT_INVALID)   # a 0.2 profile
        self.assertEqual(self.outcome(AP4.PROFILE.for_binding(bind()))[0], E.RESULT_INVALID)  # 0.4 only
        # The WP4-A profile is refused for its configuration, before any resource is read.
        self.assertEqual(self.outcome(AV.PROFILE.for_binding(bind())), MISMATCH)
        for account, region in ((M.OTHER, M.REGION), (M.ACCOUNT, "eu-west-1")):
            self.assertEqual(self.outcome(M.P.PROFILE.for_binding(bind(account=account, region=region))), MISMATCH)

    def test_binding_job_and_manifest_still_agree_first(self):
        cn = bind("aws-cn")
        for profile in (M.P.PROFILE.for_binding(cn), M.P.PROFILE.for_binding(bind())):
            self.assertEqual(result_of(P3.validate_result, self.doc, self.job, M.MAN, M.REG, cn, profile),
                             (E.RESULT_JOB_MISMATCH, "binding_inconsistent"))
        self.assertEqual(M.MAN.partitions, ("aws",))  # the approved manifests serve one partition
        self.assertEqual(W.MANIFEST3.partitions, ("aws",))


class OtherPathTests(unittest.TestCase):
    """What the inventory found outside 0.3 (recorded, not changed)."""

    def test_wp4a_and_stage1_projections_cannot_carry_a_partition(self):
        for name in sorted(W.AF.SCENARIOS):
            for doc in (W.produce(name, W.job2().document, W.A.acquire)[0], W.produce(name, W.job3().document)[0]):
                self.assertNotIn("arn:", json.dumps(doc), name)
        native = next(r["native"] for r in W.produce("inventory", W.job3(mode="scan").document)[0]["resources"]
                      if r["type"] == INST)
        for profile in (AP.PROFILE.for_binding(bind()), AV.PROFILE.for_binding(bind())):
            self.assertTrue(profile.conforms(INST, native))
            self.assertFalse(profile.conforms(INST, dict(native, Arn=W.arn(M.ACCOUNT, M.REGION, M.I1, "aws-cn"))))

    def test_stage1_02_profiles_and_validation_are_untouched(self):
        # 0.2 relies on its caller passing the binding the job was authorized with (P3-GPT-009, increment-1).
        self.assertFalse(hasattr(P2.ProviderProfile, "bound_partition"))
        self.assertEqual(vars(AP.PROFILE.for_binding(bind("aws-cn"))), {"region": M.REGION})


if __name__ == "__main__":
    unittest.main()
