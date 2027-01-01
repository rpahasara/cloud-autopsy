"""CA-MS-06 AWS Stage 3A: synthetic EBS volume inventory and relationships under ``ca-adapter-protocol/0.4``.

Synthetic fixtures and deterministic doubles only: no AWS account, SDK, endpoint, credential or database
connection. Results are produced in-process by ``aws_adapter.adapter_stage3a`` (adapter 0.4.0) and accepted or
refused by the ``core.protocol_v4`` host with the trusted Stage 3A profile bound to the binding.

Expected outcomes come from the owner's Stage 3A GO, the 0.3 and 0.4 rules and the AWS references recorded in
``docs/architecture/protocol-0.3/aws-stage3a-ebs-implementation.md``, not from implementation output.
"""

import copy
import hashlib
import itertools
import json
import sys
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parents[2]
for extra in (REPO / "src", REPO / "tools", Path(__file__).resolve().parent):
    if str(extra) not in sys.path:
        sys.path.insert(0, str(extra))

import aws_stage3a_fixtures as X  # noqa: E402
import test_relationship_identity as RI  # noqa: E402  (helpers only; its test classes are not re-exported)
from cloud_autopsy.app import aws_profile_stage2 as AP2  # noqa: E402
from cloud_autopsy.app import aws_profile_stage3a as AP  # noqa: E402
from cloud_autopsy.app import aws_profile_v4 as AP4  # noqa: E402
from cloud_autopsy.core import errors as E  # noqa: E402
from cloud_autopsy.core import identity as I  # noqa: E402
from cloud_autopsy.core import protocol_v2 as P2  # noqa: E402
from cloud_autopsy.core import protocol_v4 as P4  # noqa: E402
from cloud_autopsy.worker.adapters.aws_adapter import adapter_stage3a as A  # noqa: E402
from cloud_autopsy.worker.adapters.aws_adapter import adapter_v4 as A4  # noqa: E402
from cloud_autopsy.worker.adapters.aws_adapter import relationships_stage3a as RL3  # noqa: E402
from cloud_autopsy.worker.adapters.aws_adapter import specs as S  # noqa: E402
from cloud_autopsy.worker.adapters.aws_adapter import specs_stage3a as S3  # noqa: E402

F, T, M = X.F, RI.T, RI.M
VOL, INST = S3.VOLUME, S.INSTANCE
ACCOUNT, OTHER, REGION, I1, I2 = X.ACCOUNT, X.OTHER, X.REGION, X.I1, X.I2
MISSING, KEY = X.MISSING, X.KEY
REG = AP.load_registry()
MAN = AP.load_manifest(REG)
ALL = tuple(sorted(S3.SPECS))
SCOPE = S3.S2.Scope("aws", ACCOUNT, REGION)
INV, REL = (VOL, "inventory"), (VOL, "relationships")
refusal, binding, cov, forge = RI.refusal, RI.binding, RI.cov, M.forge_complete
CONTRADICTED = "contradicted by incomplete relationship evidence"


def job(types=(VOL,), mode="scan", skip=("health",), limits=None, watch_ms=20_000, b=None):
    b = b or binding()
    caps = [{"type": t, "capability": c} for t in sorted(types) for c in sorted(MAN.capabilities[t])
            if not (c == "changes" and mode != "watch" or c in skip or (t, c) in skip)]
    ops = {S3.SPECS[t].list_operation for t in types}
    for c in caps:
        ops.update(MAN.capabilities[c["type"]][c["capability"]])
    watch = mode == "watch"
    return P4.authorize_job(MAN, REG, b, M.JOB_ID, list(types), sorted(ops), caps, (), limits,
                            acquisition_scope="cluster", mode=mode, watch_window_ms=watch_ms if watch else 0,
                            grant=P2.ClusterGrant(b.tenant_id, b.binding_id, frozenset(types)),
                            time_window=M.WINDOW if watch else None)


def produce(resp, document, fn=None):
    clock = T.FakeClock()
    tr = T.FixtureTransport(F.fixture(resp, "stage3a"), clock)
    return (fn or A.acquire)(document, tr, clock, clock.sleep), tr


def validate(doc, j, b=None, profile=None):
    b = b or binding()
    return P4.validate_result(json.loads(json.dumps(doc)), j, MAN, REG, b, profile or AP.PROFILE.for_binding(b))


def run(volumes=None, j=None, **kw):
    """Adapter in-process, then the 0.4 byte decoder with the bound Stage 3A profile: (accepted, document)."""
    j = j or job()
    doc, _tr = produce(X.responses(volumes, **kw), j.document)
    b = binding()
    return P4.decode_result(A.encode(doc), j, MAN, REG, b, AP.PROFILE.for_binding(b)), doc


def natives(doc):
    return {r["native"]["VolumeId"]: r["native"] for r in doc["resources"] if r["type"] == VOL}


def edges(doc):
    return {(e["source"]["uid"], e["target"]["uid"]) for e in doc["relationships"] if e["source"]["type"] == VOL}


def gaps(doc, cap=None):
    return {g["reason"] for g in doc["gaps"] if g["type"] == VOL and cap in (None, g["capability"])}


def context(volumes, j=None):
    """The adapter context after projecting ``volumes`` (for the fixed review counters)."""
    ctx = A.Context((j or job()).document)
    codes = {}
    for item in volumes:
        try:
            ctx.project(VOL, item)
        except S.ItemInvalid as exc:
            codes[exc.code] = codes.get(exc.code, 0) + 1
    return ctx, codes


class Base(unittest.TestCase):
    def assert_refused_item(self, item, code, reason="invalid_response"):
        """The item is not projected, its inventory and relationships are partial, and the reason is exact."""
        good = X.volume(X.vol(9))
        acc, doc = run([item, good])
        self.assertEqual(set(natives(doc)), {X.vol(9)}, code)  # the valid neighbour and its edge survive
        self.assertEqual(edges(doc), {(X.vol(9), I1)}, code)
        self.assertEqual((cov(acc)[INV], cov(acc)[REL]), (("partial", "full_scan"),) * 2, code)
        self.assertEqual(gaps(doc), {reason}, code)
        self.assertEqual(context([item])[1], {code: 1})

    def assert_partial_relationships(self, volumes, expected_edges, reason="invalid_response"):
        """Inventory stays complete, valid edges stay, relationships are partial, and a forged claim is refused."""
        acc, doc = run(volumes)
        self.assertEqual(cov(acc)[INV][0], "complete")
        self.assertEqual(cov(acc)[REL], ("partial", "full_scan"))
        self.assertEqual(gaps(doc, "relationships"), {reason} if isinstance(reason, str) else set(reason))
        self.assertEqual(edges(doc), expected_edges)
        exc = refusal(validate, forge(doc, (REL,)), job())
        self.assertIsNotNone(exc, "the forged complete claim was accepted")
        self.assertEqual(exc.code, E.RESULT_INVALID)
        self.assertIn(CONTRADICTED, str(exc))
        return doc


# --------------------------------------------------------------------------------------------- artefacts

class ArtefactTests(unittest.TestCase):
    def test_registry_and_manifest_differ_from_b1_only_as_declared(self):
        r4 = json.loads(Path(AP4.REGISTRY_FILE).read_text(encoding="ascii"))
        r5 = json.loads(Path(AP.REGISTRY_FILE).read_text(encoding="ascii"))
        self.assertEqual(r5["registry_id"], "aws-stage3a-registry")
        self.assertEqual(r5["types"][:-1], r4["types"])
        entry = r5["types"][-1]
        self.assertEqual((entry["type"], entry["identity"]["native_id"]), (VOL, "VolumeId"))
        self.assertEqual(entry["relationships"], [{"name": "attached_to", "target": INST, "cardinality": "many"}])
        self.assertEqual(entry["acquisition"], [S3.LIST_OPERATION])
        m4 = json.loads(Path(AP4.MANIFEST_FILE).read_text(encoding="ascii"))
        m5 = json.loads(Path(AP.MANIFEST_FILE).read_text(encoding="ascii"))
        self.assertEqual(sorted(k for k in m4 if m4[k] != m5[k]),
                         ["adapter_version", "capabilities", "operation_permissions", "operations", "registry",
                          "required_permissions", "resource_types", "sensitive_fields"])
        self.assertEqual((m5["contract_version"], m5["adapter_id"], m5["adapter_version"]),
                         ("ca-adapter-protocol/0.4", "aws-ec2", "0.4.0"))
        for key, added in (("resource_types", {VOL}), ("operations", {S3.LIST_OPERATION}),
                           ("required_permissions", {"ec2:DescribeVolumes"}),
                           ("sensitive_fields", {f"{VOL}#{f}" for f in ("KmsKeyId", "Operator", "OutpostArn",
                                                                        "SnapshotId", "SourceVolumeId", "Tags")})):
            self.assertEqual(set(m5[key]) - set(m4[key]), added, key)
            self.assertLessEqual(set(m4[key]), set(m5[key]), key)
        self.assertEqual({t: c for t, c in m5["capabilities"].items() if t != VOL}, m4["capabilities"])
        self.assertEqual(m5["capabilities"][VOL], {"changes": [], "health": [], "inventory": [S3.LIST_OPERATION],
                                                   "relationships": [S3.LIST_OPERATION]})

    def test_pins_refuse_a_changed_document_and_earlier_pins_are_unchanged(self):
        self.assertEqual(AP4.load_manifest(AP4.load_registry()).digest, AP4.APPROVED_MANIFEST_DIGEST)
        self.assertEqual(AP2.load_manifest(AP2.load_registry()).digest, AP2.APPROVED_MANIFEST_DIGEST)
        with self.assertRaises(ValueError):
            AP.load_registry(expected_digest=AP4.APPROVED_REGISTRY_DIGEST)
        with self.assertRaises(ValueError):
            AP.load_manifest(REG, expected_digest=AP4.APPROVED_MANIFEST_DIGEST)
        with mock.patch.object(AP, "APPROVED_MANIFEST_BASE_DIGEST", AP4.APPROVED_MANIFEST_BASE_DIGEST), \
                self.assertRaises(ValueError):
            AP.load_manifest(REG)
        self.assertIsNotNone(refusal(P4.decode_manifest, MAN.document, AP4.load_registry()))

    def test_permissions_are_the_b1_reads_plus_describe_volumes_only(self):
        template = AP2.permission_template(MAN)
        actions = set(template["Statement"][0]["Action"])
        before = set(AP2.permission_template(AP4.load_manifest(AP4.load_registry()))["Statement"][0]["Action"])
        self.assertEqual(actions - before, {"ec2:DescribeVolumes"})
        self.assertEqual(before - actions, set())
        self.assertFalse(actions & S3.FORBIDDEN_ACTIONS)
        self.assertEqual(actions, {S3.permission(op) for op in S3.READ_OPERATIONS})
        self.assertLessEqual({"ec2:DescribeVolumeStatus", "ec2:DescribeSnapshots", "kms:DescribeKey",
                              "ec2:AttachVolume", "ec2:DetachVolume", "ec2:CreateVolume", "ec2:DeleteVolume",
                              "ec2:ModifyVolume"}, S3.FORBIDDEN_ACTIONS)

    def test_new_files_are_ascii_lf(self):
        for rel in ("src/cloud_autopsy/worker/adapters/aws_adapter/adapter_stage3a.py",
                    "src/cloud_autopsy/worker/adapters/aws_adapter/specs_stage3a.py",
                    "src/cloud_autopsy/worker/adapters/aws_adapter/relationships_stage3a.py",
                    "src/cloud_autopsy/app/aws_profile_stage3a.py",
                    "src/cloud_autopsy/core/vectors/ca-resource-registry-0.2-aws-stage3a.json",
                    "src/cloud_autopsy/core/vectors/aws-ec2-adapter-manifest-0.4-stage3a.json"):
            self.assertTrue((REPO / rel).read_bytes().isascii(), rel)


class DispatchTests(unittest.TestCase):
    def test_adapter_selection_is_exact(self):
        j5, j4 = job(), RI.job4()
        doc, _tr = produce(X.responses(), j5.document, A.acquire_selected)
        self.assertEqual((doc["contract_version"], doc["adapter_version"]), ("ca-adapter-protocol/0.4", "0.4.0"))
        self.assertEqual(A.encode(produce(F.responses(), j4.document, A.acquire_selected)[0]),
                         A.encode(produce(F.responses(), j4.document, A4.acquire)[0]))
        for bad in (dict(j5.document, adapter_version="0.4.1"), dict(j5.document, adapter_version="0.4"),
                    dict(j5.document, contract_version="ca-adapter-protocol/0.3"),
                    dict(j5.document, contract_version="ca-adapter-protocol/0.5"), None, []):
            with self.assertRaises(ValueError):
                A.acquire_selected(bad, None, None, None)
        for context_class, document in ((A.Context, j4.document), (A4.Context, j5.document)):
            with self.assertRaises(ValueError):
                context_class(document)
        with self.assertRaises(ValueError):
            A4.acquire_selected(j5.document, None, None, None)  # the B-1 path never serves 0.4.0

    def test_results_manifests_and_profiles_are_not_interchangeable(self):
        j = job()
        _acc, doc = run(j=j)
        b = binding()
        # EBS-1: refused for the configuration before any resource is read (RESULT_FIELD_NOT_ALLOWED before)
        self.assertEqual(refusal(validate, doc, j, b, AP4.PROFILE.for_binding(b)).code, E.RESULT_INVALID)
        reg4 = AP4.load_registry()
        man4 = AP4.load_manifest(reg4)
        self.assertEqual(refusal(P4.validate_result, doc, j, man4, reg4, b, AP.PROFILE.for_binding(b)).code,
                         E.RESULT_JOB_MISMATCH)
        self.assertEqual(refusal(validate, dict(doc, adapter_version="0.3.0"), j).code, E.RESULT_JOB_MISMATCH)
        self.assertIsNotNone(refusal(validate, doc, j, b, AP.PROFILE))  # unbound
        for other in (binding(account=OTHER), binding(region="eu-west-1"), binding(partition="aws-cn")):
            self.assertIsNotNone(refusal(validate, doc, j, b, AP.PROFILE.for_binding(other)))
            self.assertIsNotNone(refusal(validate, doc, j, other, AP.PROFILE.for_binding(other)))

    def test_the_earlier_types_keep_the_b1_output(self):
        for r, name in itertools.product(sorted(RI.RESPONSES), sorted(RI.JOBS)):
            kw = dict({"types": M.ALL, "mode": "watch", "skip": ()}, **RI.JOBS[name])
            j4 = RI.job4(**kw)
            document = dict(j4.document, adapter_version="0.4.0", manifest_digest=MAN.digest)
            doc4, tr4 = produce(RI.RESPONSES[r](), j4.document, A4.acquire)
            doc5, tr5 = produce(RI.RESPONSES[r](), document)
            self.assertEqual(dict(doc5, adapter_version="0.3.0", manifest_digest=j4.document["manifest_digest"]),
                             doc4, f"{r}/{name}")
            self.assertEqual(tr5.requests, tr4.requests)


class TrustedConfigurationTests(unittest.TestCase):
    """EBS-1: a 0.4 result is validated only under the profile, adapter, manifest and registry of its own job."""

    CODE, TEXT = E.RESULT_INVALID, "not one trusted configuration"

    def cases(self):
        """``(name, accepted status, document, job, own configuration, other configuration)``, both directions."""
        b = binding()
        s3a = (MAN, REG, AP.PROFILE.for_binding(b))
        b1 = (RI.MAN4, RI.REG4, AP4.PROFILE.for_binding(b))
        denied = (F.err(403, "UnauthorizedOperation"),)
        for name, j, resp, status in (
                ("empty", job(), X.responses([]), "complete"), ("nonempty", job(), X.responses(), "complete"),
                ("partial, nothing admitted", job(), X.responses([X.volume(OwnerId=OTHER)]), "partial"),
                ("partial, nonempty", job(), X.responses([X.volume(), X.volume(X.vol(2), OwnerId=OTHER)]), "partial"),
                ("failed", job(), X.responses(denied), "failed"),
                ("EC2 only", job((INST,), skip=()), X.responses(), "complete"),
                ("EC2 only, empty", job((INST,), skip=()), X.responses(instances=[]), "complete"),
                ("EC2 and no volume", job((VOL, INST)), X.responses([]), "complete"),
                ("earlier types, watch", job(RI.M.ALL, mode="watch", skip=()), X.responses(), "partial")):
            yield f"3A {name}", status, produce(resp, j.document)[0], j, s3a, b1
        yield "3A platform failure", "failed", P4.failed_result(job(), "timeout"), job(), s3a, b1
        ec2, every = RI.job4((INST,), mode="scan"), RI.job4(mode="scan", skip=("health",))
        for name, j, resp, status in (
                ("empty", every, RI.RESPONSES["empty"](), "complete"),
                ("nonempty", every, RI.RESPONSES["default"](), "complete"),
                ("partial", every, RI.RESPONSES["rds-denied"](), "partial"),
                ("failed", ec2, dict(F.responses(), **{"ec2:DescribeInstances": list(denied)}), "failed"),
                ("EC2 only", ec2, F.responses(), "complete"), ("watch", RI.job4(), F.responses(), "partial")):
            yield f"B-1 {name}", status, RI.produce4(resp, j.document), j, b1, s3a
        yield "B-1 platform failure", "failed", P4.failed_result(ec2, "timeout"), ec2, b1, s3a

    def test_only_the_jobs_own_configuration_is_accepted_in_both_directions(self):
        b, seen = binding(), set()
        for name, status, doc, j, (man, reg, own), (other_man, other_reg, other) in self.cases():
            seen.add((name.split()[0], status))
            with self.subTest(name):
                self.assertEqual(P4.validate_result(doc, j, man, reg, b, own).status, status)
                for registry, profile in ((reg, other), (other_reg, own), (other_reg, other)):
                    exc = refusal(P4.validate_result, doc, j, man, registry, b, profile)
                    self.assertEqual(getattr(exc, "code", None), self.CODE)
                    self.assertIn(self.TEXT, str(exc))
                for registry, profile in itertools.product((reg, other_reg), (own, other)):  # another manifest
                    exc = refusal(P4.validate_result, doc, j, other_man, registry, b, profile)
                    self.assertEqual(getattr(exc, "code", None), E.RESULT_JOB_MISMATCH)
        self.assertEqual(seen, set(itertools.product(("3A", "B-1"), ("complete", "partial", "failed"))))

    def test_the_byte_decoder_applies_the_same_rule(self):
        b = binding()
        raw = A.encode(produce(X.responses([]), job().document)[0])
        self.assertEqual(P4.decode_result(raw, job(), MAN, REG, b, AP.PROFILE.for_binding(b)).status, "complete")
        self.assertEqual(refusal(P4.decode_result, raw, job(), MAN, REG, b, AP4.PROFILE.for_binding(b)).code, self.CODE)

    def test_a_job_cannot_mix_registry_and_manifest(self):
        b, j = binding(), job()
        grant = P2.ClusterGrant(b.tenant_id, b.binding_id, frozenset((VOL,)))
        self.assertEqual(refusal(P4.decode_job, j.document, MAN, RI.REG4, b, grant).code, E.REGISTRY_BINDING_MISMATCH)
        self.assertIsNotNone(refusal(P4.decode_job, j.document, RI.MAN4, REG, b, grant))

    def test_a_profile_states_its_configuration_exactly_or_is_refused(self):
        good = (MAN.document["adapter_id"], MAN.document["adapter_version"], MAN.digest, REG.digest)
        self.assertEqual(AP.PROFILE.trusted_configuration(), good)
        self.assertEqual(AP4.PROFILE.trusted_configuration(),
                         (RI.MAN4.document["adapter_id"], RI.MAN4.document["adapter_version"], RI.MAN4.digest,
                          RI.REG4.digest))
        self.assertIsNone(P4.ProviderProfileV4().trusted_configuration())  # deny by default
        j = job()
        doc = produce(X.responses([]), j.document)[0]
        other = ("aws-other", "0.3.0", RI.MAN4.digest, RI.REG4.digest)
        wrong = [None, (), good[:3]] + [good[:n] + (other[n],) + good[n + 1:] for n in range(4)]
        for value in wrong:
            profile = type("P", (AP.AwsProfileStage3A,), {"trusted_configuration": lambda self, v=value: v})
            exc = refusal(validate, doc, j, None, profile(SCOPE))
            self.assertEqual(getattr(exc, "code", None), self.CODE, value)


# --------------------------------------------------------------------------------------------- inventory

class InventoryTests(Base):
    def test_a_volume_is_accepted_with_reviewed_fields_and_a_host_formed_identity(self):
        acc, doc = run()
        self.assertEqual(acc.status, "complete")
        self.assertEqual(natives(doc)[X.vol()], {
            "VolumeId": X.vol(), "OwnerId": ACCOUNT, "VolumeArn": X.vol_arn(), "AvailabilityZone": X.ZONE,
            "State": "in-use", "VolumeType": "gp3", "Size": 100, "Iops": 3000, "Throughput": 125, "Encrypted": True,
            "MultiAttachEnabled": False,
            "Attachments": [{"InstanceId": I1, "State": "attached", "DeleteOnTermination": False}]})
        self.assertEqual(acc.resources[0].identity.car, f"car:aws:aws:{ACCOUNT}/{REGION}:{VOL}:{X.vol()}")
        self.assertEqual({c: o for (_t, c), (o, _b) in cov(acc).items()},
                         {"inventory": "complete", "relationships": "complete"})

    def test_the_listing_always_asks_for_managed_volumes(self):
        j = job()
        doc, tr = produce(X.responses(X.pages([X.volume()], [X.volume(X.vol(2))])), j.document)
        self.assertEqual(tr.requests, [KEY, KEY + "#v1"])
        self.assertEqual(doc["status"], "complete")
        plain = dict(X.responses(), **{"ec2:DescribeVolumes": [F.ok({"Volumes": []})]})
        del plain[KEY]  # a transport that can only answer the parameterless request yields no inventory claim
        self.assertEqual(produce(plain, j.document)[0]["status"], "failed")

    def test_an_empty_listing_is_complete_and_empty(self):
        acc, doc = run([])
        self.assertEqual((acc.status, doc["resources"], doc["relationships"], doc["gaps"]), ("complete", [], [], []))

    def test_every_documented_state_and_type_is_accepted_and_others_are_not(self):
        for state in ("creating", "available", "in-use", "deleting", "deleted", "error"):
            acc, doc = run([X.volume(state=state, attachments=None if state == "in-use" else [])])
            self.assertEqual((natives(doc)[X.vol()]["State"], acc.status), (state, "complete"), state)
        for kind in ("standard", "io1", "io2", "gp2", "sc1", "st1", "gp3", "gp3a", "io2a"):
            _acc, doc = run([X.volume(kind=kind)])
            self.assertEqual(natives(doc)[X.vol()]["VolumeType"], kind)
        for state in ("recovering", "In-Use", "", None, 7, ["in-use"]):
            self.assert_refused_item(X.volume(state="in-use", State=state), "state_unknown")
        for kind in ("gp4", "GP3", ""):
            self.assert_refused_item(X.volume(kind=kind), "volume_type_unknown", "resource_type_unsupported")
        self.assert_refused_item(X.volume(kind=None), "field_invalid")

    def test_absent_optional_fields_stay_absent(self):
        for value in (MISSING, None):
            _acc, doc = run([X.volume(Encrypted=value, MultiAttachEnabled=value, Iops=value, Throughput=value)])
            self.assertFalse({"Encrypted", "MultiAttachEnabled", "Iops", "Throughput"} & set(natives(doc)[X.vol()]))

    def test_malformed_fields_refuse_the_item(self):
        for field, value in (("Size", 0), ("Size", True), ("Size", "100"), ("Size", MISSING),
                             ("Size", S3.MAX_SIZE_GIB + 1), ("Iops", -1), ("Iops", 3000.0), ("Throughput", "125"),
                             ("Encrypted", "true"), ("Encrypted", 1), ("MultiAttachEnabled", "false")):
            self.assert_refused_item(X.volume(**{field: value}), "field_invalid")

    def test_identifier_patterns(self):
        for ok in ("vol-1234abcd", "vol-1234567890abcdef0"):
            _acc, doc = run([X.volume(ok)])
            self.assertEqual(set(natives(doc)), {ok})
        for bad in ("vol-1234567", "vol-123456789", "vol-1234567890ABCDEF0", "vol-1234567890abcdef00", "vol-", I1,
                    X.vol_arn(), " vol-1234abcd", "vol-1234abcd\n", None, 7, [X.vol()], {"a": 1}):
            self.assert_refused_item(dict(X.volume(), VolumeId=bad), "id_invalid")
        self.assertIn("not provider-verified", S3.VOLUME_ID_ASSUMPTION)

    def test_repeated_and_conflicting_items_across_pages(self):
        acc, doc = run(X.pages([X.volume()], [X.volume()]))
        self.assertEqual((acc.status, doc["diagnostics"]["duplicates"], len(natives(doc))), ("complete", 1, 1))
        for order in ((0, 1), (1, 0)):
            items = [X.volume(), X.volume(Size=200)]
            acc, doc = run(X.pages(*[[items[i]] for i in order]))
            self.assertEqual((natives(doc), cov(acc)[INV][0], edges(doc)), ({}, "partial", set()))

    def test_unsupported_configurations_are_excluded_and_coverage_is_incomplete(self):
        for value in (X.MULTI_AZ, {}, None):  # the member is documented for Multi-AZ volumes only
            for kind in ("gp3", "io2"):
                self.assert_refused_item(X.volume(kind=kind, MultiAvailabilityZoneConfiguration=value),
                                         "multi_az_unsupported", "resource_type_unsupported")
        for zone in ("us-east-1-bos-1a", "us-east-1-wl1-bos-wlz-1"):
            self.assert_refused_item(X.volume(AvailabilityZone=zone), "zone_unsupported", "resource_type_unsupported")
        for kind in ("gp3", "gp2", "st1", "standard"):
            self.assert_refused_item(X.volume(kind=kind, MultiAttachEnabled=True), "field_invalid")


class ScopeTests(Base):
    def test_ownership_evidence_is_observed_never_synthesized(self):
        for kw, present in (({"OwnerId": MISSING}, {"VolumeArn"}), ({"VolumeArn": MISSING}, {"OwnerId"}),
                            ({"OwnerId": None}, {"VolumeArn"}), ({"VolumeArn": None}, {"OwnerId"}),
                            ({}, {"OwnerId", "VolumeArn"})):
            acc, doc = run([X.volume(**kw)])
            self.assertEqual(set(natives(doc)[X.vol()]) & S3.OWNERSHIP_FIELDS, present)
            self.assertEqual(acc.status, "complete")

    def test_missing_ownership_is_refused_and_distinct_from_a_contradiction(self):
        for value in (MISSING, None):
            self.assert_refused_item(X.volume(OwnerId=value, VolumeArn=value), "owner_missing")
        self.assert_refused_item(X.volume(OwnerId=OTHER), "account_mismatch")
        self.assert_refused_item(X.volume(OwnerId=OTHER, VolumeArn=MISSING), "account_mismatch")

    def test_contradictory_or_malformed_ownership_is_refused_even_beside_valid_evidence(self):
        arn = X.vol_arn
        for value, code in ((arn(account=OTHER), "account_mismatch"), (arn(region="eu-west-1"), "region_mismatch"),
                            (arn(partition="aws-cn"), "partition_mismatch"), (arn(X.vol(2)), "arn_volume_mismatch"),
                            (arn().replace("volume/", "snapshot/"), "arn_invalid"), ("arn:aws:ec2", "arn_invalid"),
                            (7, "arn_invalid")):
            self.assert_refused_item(X.volume(VolumeArn=value), code)
        for owner in ("12345", ACCOUNT + "0", int(ACCOUNT), [ACCOUNT], ""):
            self.assert_refused_item(X.volume(OwnerId=owner), "owner_invalid")

    def test_the_zone_must_be_a_standard_zone_of_the_region(self):
        for zone, code in (("eu-west-1a", "region_mismatch"), ("us-east-10a", "region_mismatch"),
                           ("us-east-1", "region_mismatch"), ("us-east-1A", "region_mismatch"),
                           (MISSING, "zone_missing"), (None, "zone_missing"), (7, "zone_missing")):
            self.assert_refused_item(X.volume(AvailabilityZone=zone), code)

    def test_the_host_checks_every_scope_assertion_independently(self):
        j = job()
        _acc, doc = run(j=j)
        for field, value in (("OwnerId", OTHER), ("VolumeArn", X.vol_arn(account=OTHER)),
                             ("VolumeArn", X.vol_arn(region="eu-west-1")), ("VolumeArn", X.vol_arn(X.vol(2))),
                             ("VolumeArn", X.vol_arn(partition="aws-cn")), ("AvailabilityZone", "eu-west-1a"),
                             ("AvailabilityZone", "us-east-1-bos-1a"), ("VolumeType", "gp4"), ("State", "gone"),
                             ("VolumeId", "vol-xyz"), ("Size", 0), ("MultiAttachEnabled", True)):
            forged = copy.deepcopy(doc)
            forged["resources"][0]["native"][field] = value
            forged["relationships"] = []
            self.assertEqual(refusal(validate, forged, j).code, E.RESULT_FIELD_NOT_ALLOWED, (field, value))

    def test_the_host_refuses_a_volume_without_ownership_or_required_fields(self):
        j = job()
        _acc, doc = run(j=j)
        for drop in (("OwnerId", "VolumeArn"), ("AvailabilityZone",), ("Size",), ("State",), ("VolumeType",)):
            forged = copy.deepcopy(doc)
            for field in drop:
                del forged["resources"][0]["native"][field]
            exc = refusal(validate, forged, j)
            self.assertEqual(exc.code, E.RESULT_FIELD_NOT_ALLOWED, drop)
        forged = copy.deepcopy(doc)
        forged["resources"][0]["operation"] = "aws.ec2_describe_instances"
        self.assertIsNotNone(refusal(validate, forged, j))


# --------------------------------------------------------------------------------------------- relationships

class AttachmentTests(Base):
    def test_every_current_state_gives_an_edge_and_detached_does_not(self):
        for state in ("attached", "attaching", "detaching", "busy"):
            acc, doc = run([X.volume(attachments=[X.attachment(state=state)])])
            self.assertEqual((edges(doc), acc.status), ({(X.vol(), I1)}, "complete"), state)
            self.assertEqual(natives(doc)[X.vol()]["Attachments"][0]["State"], state)  # the state is kept as evidence
        acc, doc = run([X.volume(attachments=[X.attachment(state="detached")], state="available")])
        self.assertEqual((edges(doc), acc.status), (set(), "complete"))
        self.assertEqual(natives(doc)[X.vol()]["Attachments"][0]["State"], "detached")

    def test_the_edge_is_a_declared_legacy_target_and_nothing_more(self):
        _acc, doc = run()
        self.assertEqual(doc["relationships"], [{
            "name": "attached_to", "source": {"type": VOL, "uid": X.vol()}, "basis": "declared",
            "target": {"type": INST, "uid": I1, "name": None, "namespace": None}, "evidence": "volume.attachments"}])

    def test_empty_missing_null_and_malformed_lists_are_four_different_things(self):
        acc, doc = run([X.volume(attachments=[])])
        self.assertEqual((natives(doc)[X.vol()]["Attachments"], acc.status), ([], "complete"))
        doc = self.assert_partial_relationships([X.volume(attachments=MISSING)], set())
        self.assertNotIn("Attachments", natives(doc)[X.vol()])  # never an observed empty list
        for value in (None, {}, "none", 0, [None], ["i-1"], [[X.attachment()]]):
            self.assert_refused_item(dict(X.volume(), Attachments=value), "attachments_invalid")

    def test_an_in_use_volume_with_an_empty_list_is_contradictory(self):
        self.assert_partial_relationships([X.volume(attachments=[], state="in-use")], set())
        self.assert_partial_relationships(
            [X.volume(attachments=[X.attachment(state="detached")], state="in-use")], set())
        self.assert_partial_relationships([X.volume(state="available")], {(X.vol(), I1)})

    def test_multi_attach_keeps_one_edge_per_instance(self):
        ids = [f"i-{n:017x}" for n in range(1, 17)]
        for kind in ("io1", "io2", "io2a"):
            acc, doc = run([X.multi_attach(ids, kind=kind)])
            self.assertEqual((acc.status, edges(doc)), ("complete", {(X.vol(), i) for i in ids}), kind)
        mixed = X.multi_attach([I1, I2])
        mixed["Attachments"][1]["State"] = "detaching"
        acc, doc = run([mixed])
        self.assertEqual((acc.status, len(edges(doc))), ("complete", 2))
        for flag in (False, MISSING):  # several current attachments without the flag contradict the reference
            volume = X.volume(attachments=[X.attachment(I1), X.attachment(I2)], kind="io2", MultiAttachEnabled=flag)
            self.assert_partial_relationships([volume], {(X.vol(), I1), (X.vol(), I2)})

    def test_a_list_above_the_documented_maximum_is_refused_never_truncated(self):
        ids = [f"i-{n:017x}" for n in range(1, 18)]
        self.assertEqual(S3.MAX_ATTACHMENTS, 16)
        self.assert_refused_item(X.multi_attach(ids), "attachments_invalid")
        j = job()
        _acc, doc = run([X.multi_attach(ids[:16])], j)
        doc["resources"][0]["native"]["Attachments"].append({"InstanceId": ids[16], "State": "attached"})
        self.assertEqual(refusal(validate, doc, j).code, E.RESULT_FIELD_NOT_ALLOWED)

    def test_aws_managed_attachments_are_withheld_but_stay_visible(self):
        doc = self.assert_partial_relationships([X.volume(attachments=[X.managed()])], set(),
                                                "resource_type_unsupported")
        self.assertEqual(natives(doc)[X.vol()]["Attachments"], [{"State": "attached"}])
        mixed = X.multi_attach([I1, I2])
        mixed["Attachments"].insert(0, X.managed())
        self.assert_partial_relationships([mixed], {(X.vol(), I1), (X.vol(), I2)}, "resource_type_unsupported")
        self.assert_partial_relationships(
            [X.volume(attachments=[X.managed()]), X.volume(X.vol(2), attachments=MISSING)], set(),
            ("resource_type_unsupported", "invalid_response"))

    def test_unusable_entries_are_withheld_and_the_valid_ones_kept(self):
        for bad, code, left in (
                (X.attachment(I2, X.vol(7)), "attachment_volume_mismatch", {"State": "attached"}),
                (X.attachment(I2, VolumeId=7), "attachment_volume_mismatch", {"State": "attached"}),
                (X.attachment(I2, AvailabilityZone=REGION + "b"), "attachment_zone_mismatch", {"State": "attached"}),
                (X.attachment(I2, AvailabilityZone="eu-west-1a"), "attachment_zone_mismatch", {"State": "attached"}),
                (X.attachment(None), "attachment_instance_missing", {"State": "attached"}),
                (X.attachment(MISSING), "attachment_instance_missing", {"State": "attached"}),
                (X.attachment("i-PLANTED"), "attachment_instance_invalid", {"State": "attached"}),
                (X.attachment([I2]), "attachment_instance_invalid", {"State": "attached"}),
                (X.managed(InstanceId=I2), "attachment_instance_invalid", {"State": "attached"}),
                (X.attachment(I2, state="pending"), "attachment_state_unknown", {}),
                (X.attachment(I2, state=None), "attachment_state_unknown", {}),
                (X.attachment(I2, DeleteOnTermination="no"), "attachment_field_invalid", {"State": "attached"}),
                ({}, "attachment_instance_missing", {})):
            if bad.get("InstanceId") is MISSING:
                del bad["InstanceId"]
            volume = X.multi_attach([I1])
            volume["Attachments"].insert(0, bad)
            doc = self.assert_partial_relationships([volume], {(X.vol(), I1)})
            kept = {"InstanceId": I1, "State": "attached", "DeleteOnTermination": False}
            self.assertEqual(natives(doc)[X.vol()]["Attachments"], [kept, left], code)
            self.assertEqual(context([volume])[0].withheld, {code: 1})

    def test_an_attachment_without_its_optional_volume_id_is_not_a_contradiction(self):
        acc, doc = run([X.volume(attachments=[X.attachment(VolumeId=MISSING, DeleteOnTermination=MISSING)])])
        self.assertEqual((acc.status, edges(doc)), ("complete", {(X.vol(), I1)}))
        self.assertEqual(natives(doc)[X.vol()]["Attachments"], [{"InstanceId": I1, "State": "attached"}])

    def test_duplicate_and_conflicting_entries(self):
        acc, doc = run([X.volume(attachments=[X.attachment(), X.attachment()])])
        self.assertEqual((acc.status, len(natives(doc)[X.vol()]["Attachments"])), ("complete", 1))
        for other in (X.attachment(state="detaching"), X.attachment(delete=True), X.attachment(Device="/dev/other")):
            for order in (1, -1):
                volume = X.multi_attach([I2])
                volume["Attachments"] += [X.attachment(), other][::order]
                doc = self.assert_partial_relationships([volume], {(X.vol(), I2)})  # neither copy of I1 is chosen
                self.assertEqual(natives(doc)[X.vol()]["Attachments"][1:], [{}])

    def test_entry_order_does_not_change_the_output(self):
        entries = [X.attachment(I1), X.attachment(I2, state="busy"), X.managed(), X.attachment("bad"),
                   X.attachment(I2, state="nope")]
        seen = set()
        for order in itertools.permutations(entries):
            volume = X.multi_attach([], state="in-use")
            volume["Attachments"] = list(order)
            volume["State"] = "in-use"
            seen.add(A.encode(run([volume])[1]))
        self.assertEqual(len(seen), 1)

    def test_dangling_and_resolved_instance_references(self):
        acc, _doc = run()  # instances not requested: a reference, never a resource
        self.assertEqual([e.target.car for e in P4.dangling(acc)], [f"car:aws:aws:{ACCOUNT}/{REGION}:{INST}:{I1}"])
        self.assertEqual({r.type_key for r in acc.resources}, {VOL})
        j = job((VOL, INST))
        acc, _doc = run([X.volume(), X.volume(X.vol(2), [X.attachment(X.I4, X.vol(2))])], j)
        dangling = [e for e in P4.dangling(acc) if e.source.car.endswith(X.vol(2))]
        self.assertEqual([e.target.car.rsplit(":", 1)[1] for e in dangling], [X.I4])
        self.assertFalse([e for e in P4.dangling(acc) if e.source.car.endswith(X.vol(1))])
        self.assertEqual(cov(acc)[REL][0], "complete")  # a dangling reference does not change coverage

    def test_without_the_relationships_capability_attachments_are_inventory_only(self):
        acc, doc = run([X.volume(attachments=MISSING), X.volume(X.vol(2))],
                       job(skip=("health", "relationships")))
        self.assertEqual((acc.status, doc["relationships"], doc["gaps"]), ("complete", [], []))


class ZoneConsistencyTests(Base):
    """EBS-2: a single-AZ volume and its instance share one Availability Zone."""

    JOB = job((VOL, INST))
    B = REGION + "b"

    @staticmethod
    def instances(*pairs):
        return [dict(F.AF.instance(i), Placement={"AvailabilityZone": zone}) for i, zone in pairs]

    def zoned(self, volumes, *pairs, j=None):
        return run(volumes, j or self.JOB, instances=self.instances(*pairs))

    def assert_conflict(self, doc, expected_edges):
        """Edges and coverage of the adapter, then every claim the host must refuse on its own."""
        self.assertEqual(edges(doc), expected_edges)
        self.assertEqual({c["outcome"] for c in doc["coverage"] if (c["type"], c["capability"]) == REL}, {"partial"})
        self.assertEqual({c["outcome"] for c in doc["coverage"] if (c["type"], c["capability"]) == INV}, {"complete"})
        self.assertEqual(gaps(doc, "relationships"), {"invalid_response"})
        exc = refusal(validate, forge(doc, (REL,)), self.JOB)
        self.assertEqual(getattr(exc, "code", None), E.RESULT_INVALID)
        self.assertIn("contradicted by another resource", str(exc))

    def test_both_resources_are_in_scope_and_still_contradict_each_other(self):
        acc, doc = self.zoned([X.volume()], (I1, self.B))
        self.assertEqual({r.type_key for r in acc.resources}, {VOL, INST})  # each passes its own regional check
        self.assertEqual(natives(doc)[X.vol()]["Attachments"][0]["InstanceId"], I1)  # the evidence stays visible
        self.assert_conflict(doc, set())
        acc, doc = self.zoned([X.volume(AvailabilityZone=self.B)], (I1, self.B))
        self.assertEqual((edges(doc), cov(acc)[REL][0]), ({(X.vol(), I1)}, "complete"))

    def test_the_host_refuses_a_contradicted_edge_even_in_a_partial_result(self):
        _acc, doc = self.zoned([X.volume()], (I1, self.B))
        edge = RL3.derive([(VOL, S3.project_volume(X.volume(), SCOPE)[0])], SCOPE)[0]
        for forged in (doc, forge(doc, (REL,))):
            forged = copy.deepcopy(forged)
            forged["relationships"].append(edge)
            self.assertEqual(refusal(validate, forged, self.JOB).code, E.RELATIONSHIP_REJECTED)

    def test_valid_targets_survive_beside_contradictory_ones_in_any_order(self):
        for order in itertools.permutations((I1, I2, X.I3, X.I4)):  # I4 is never acquired
            volumes = [X.multi_attach(order), X.volume(X.vol(2), [X.attachment(I2, X.vol(2))])]
            acc, doc = self.zoned(volumes, (I1, X.ZONE), (I2, self.B), (X.I3, X.ZONE))
            self.assert_conflict(doc, {(X.vol(), I1), (X.vol(), X.I3), (X.vol(), X.I4)})
            self.assertEqual({e.target.car.rsplit(":", 1)[1] for e in P4.dangling(acc) if e.source.type_key == VOL},
                             {X.I4})
        _acc, doc = self.zoned([X.multi_attach([I1, I2])], (I1, self.B), (I2, self.B))
        self.assert_conflict(doc, set())

    def test_edges_of_the_instance_itself_are_unaffected(self):
        instance = {(e["name"], e["target"]["uid"]) for zone in (X.ZONE, self.B)
                    for e in self.zoned([X.volume()], (I1, zone))[1]["relationships"] if e["source"]["type"] == INST}
        self.assertEqual({n for n, _t in instance}, {"in_subnet", "in_vpc", "uses_security_group"})
        per_zone = [[e for e in self.zoned([X.volume()], (I1, zone))[1]["relationships"]
                     if e["source"]["type"] == INST] for zone in (X.ZONE, self.B)]
        self.assertEqual(per_zone[0], per_zone[1])

    def test_an_instance_that_was_not_acquired_is_no_contradiction(self):
        for j, pairs in ((self.JOB, ((I2, self.B),)), (self.JOB, ()), (job(), ((I1, self.B),))):
            acc, doc = self.zoned([X.volume()], *pairs, j=j)
            self.assertEqual((edges(doc), cov(acc)[REL][0]), ({(X.vol(), I1)}, "complete"))
            self.assertEqual([e.target.car.rsplit(":", 1)[1] for e in P4.dangling(acc) if e.source.type_key == VOL],
                             [I1])
        refused = dict(self.instances((I1, self.B))[0], InstanceType=None)  # listed, but never admitted
        acc, doc = run([X.volume()], self.JOB, instances=[refused])
        self.assertEqual((edges(doc), cov(acc)[REL][0]), ({(X.vol(), I1)}, "complete"))
        self.assertEqual(cov(acc)[(INST, "inventory")][0], "partial")

    def test_a_detached_entry_in_another_zone_is_contradictory_too(self):
        volume = X.volume(attachments=[X.attachment(state="detached")], state="available")
        self.assert_conflict(self.zoned([volume], (I1, self.B))[1], set())
        acc, doc = self.zoned([volume], (I1, X.ZONE))
        self.assertEqual((edges(doc), cov(acc)[REL][0]), (set(), "complete"))

    def test_the_entrys_own_zone_is_optional_but_never_contradictory_or_malformed(self):
        for value in (MISSING, None, X.ZONE):
            acc, doc = self.zoned([X.volume(attachments=[X.attachment(AvailabilityZone=value)])], (I1, X.ZONE))
            self.assertEqual((edges(doc), cov(acc)[REL][0]), ({(X.vol(), I1)}, "complete"), value)
            _acc, doc = self.zoned([X.volume(attachments=[X.attachment(AvailabilityZone=value)])], (I1, self.B))
            self.assert_conflict(doc, set())  # an agreeing entry does not excuse the observed instance
        for value in (self.B, "us-east-1", "", 7, [X.ZONE], {"AvailabilityZone": X.ZONE}):
            for zone in (X.ZONE, self.B):
                acc, doc = self.zoned([X.volume(attachments=[X.attachment(AvailabilityZone=value)])], (I1, zone))
                self.assertEqual((edges(doc), cov(acc)[REL][0]), (set(), "partial"), value)
                self.assertEqual(natives(doc)[X.vol()]["Attachments"], [{"State": "attached"}])

    def test_without_the_relationships_capability_nothing_is_claimed(self):
        acc, doc = self.zoned([X.volume()], (I1, self.B), j=job((VOL, INST), skip=("health", "relationships")))
        self.assertEqual((acc.status, doc["relationships"], doc["gaps"]), ("complete", [], []))

    def test_an_observed_instance_left_out_by_a_bound_still_counts(self):
        specs = dict(S3.SPECS, **{INST: S.Spec(INST, S3.SPECS[INST].list_operation, "Reservations", "InstanceId", 1)})
        with mock.patch.object(A.Context, "SPECS", specs):
            _acc, doc = self.zoned([X.multi_attach([I1, I2])], (I1, X.ZONE), (I2, self.B))
        self.assertEqual([r["native"]["InstanceId"] for r in doc["resources"] if r["type"] == INST], [I1])
        self.assertEqual((edges(doc), gaps(doc, "relationships")), ({(X.vol(), I1)}, {"invalid_response"}))
        # Truthful acquisition: the host sees no instance I2 and could not refuse a complete claim here.
        self.assertEqual(S3.zone_conflicts((r["type"], r["native"]) for r in doc["resources"]), frozenset())

    def test_the_earlier_profile_has_no_rule_across_resources(self):
        self.assertTrue(P4.ProviderProfileV4().relationships_consistent(INST, []))
        _acc, doc = self.zoned([X.volume()], (I1, self.B))
        objects = [(r["type"], r["native"]) for r in doc["resources"]]
        self.assertTrue(AP4.PROFILE.for_binding(binding()).relationships_consistent(VOL, objects))
        bound = AP.PROFILE.for_binding(binding())
        self.assertEqual([bound.relationships_consistent(t, objects) for t in (INST, VOL)], [True, False])

    def test_malformed_objects_never_raise(self):
        for native in (None, [], {}, {"InstanceId": [I1], "Placement": {}}, {"InstanceId": I1, "Placement": None},
                       {"VolumeId": [1], "Attachments": []}, {"VolumeId": X.vol(), "Attachments": [None, {}]},
                       {"VolumeId": X.vol(), "Attachments": [{"InstanceId": [I1]}]}):
            self.assertEqual(S3.zone_conflicts([(VOL, native), (INST, native)]), frozenset())


class ContestedAttachmentTests(Base):
    """EBS-3: an instance that several different entries name is never settled by dropping one of them."""

    KEPT = {"InstanceId": I2, "State": "attached", "DeleteOnTermination": False}

    def unusable(self):
        """Entries that name the valid instance ``I1`` and are unusable: ``(entry, code, its own marker)``."""
        state = {"State": "attached"}
        missing = X.attachment()
        del missing["State"]
        yield missing, "attachment_state_unknown", {}
        for more, code, left in (
                ({"State": "pending"}, "attachment_state_unknown", {}),
                ({"State": None}, "attachment_state_unknown", {}), ({"State": 7}, "attachment_state_unknown", {}),
                ({"VolumeId": X.vol(7)}, "attachment_volume_mismatch", state),
                ({"VolumeId": 7}, "attachment_volume_mismatch", state),
                ({"AvailabilityZone": REGION + "b"}, "attachment_zone_mismatch", state),
                ({"AvailabilityZone": 7}, "attachment_zone_mismatch", state),
                ({"DeleteOnTermination": "no"}, "attachment_field_invalid", state),
                ({"DeleteOnTermination": 0}, "attachment_field_invalid", state),
                ({"AssociatedResource": "arn:PLANTED"}, "attachment_instance_invalid", state),
                ({"InstanceOwningService": "PLANTED"}, "attachment_instance_invalid", state)):
            yield dict(X.attachment(), **more), code, left

    def test_a_usable_entry_does_not_win_over_an_unusable_one(self):
        for bad, code, left in self.unusable():
            outputs = set()
            for order in itertools.permutations((X.attachment(), bad, X.attachment(I2))):
                volume = X.multi_attach([])
                volume.update(Attachments=list(order), State="in-use")
                doc = self.assert_partial_relationships([volume], {(X.vol(), I2)})  # the unrelated edge survives
                self.assertEqual(natives(doc)[X.vol()]["Attachments"], [self.KEPT, {}, left], code)
                self.assertEqual(context([volume])[0].withheld, {code: 1, "attachment_conflict": 1})
                self.assertNotIn("PLANTED", A.encode(doc).decode())
                outputs.add(A.encode(doc))
            self.assertEqual(len(outputs), 1, code)  # the response order decides nothing

    def test_two_usable_and_one_unusable_entry_leave_one_marker_each_way(self):
        volume = X.multi_attach([I2])
        volume["Attachments"] += [X.attachment(), X.attachment(state="busy"), X.attachment(state="pending")]
        doc = self.assert_partial_relationships([volume], {(X.vol(), I2)})
        self.assertEqual(natives(doc)[X.vol()]["Attachments"], [self.KEPT, {}, {}])
        self.assertEqual(context([volume])[0].withheld, {"attachment_conflict": 1, "attachment_state_unknown": 1})

    def test_exact_repetition_is_one_observation_and_any_difference_is_not(self):
        acc, doc = run([X.volume(attachments=[X.attachment()] * 3)])
        self.assertEqual((acc.status, len(natives(doc)[X.vol()]["Attachments"])), ("complete", 1))
        for more in ({"AttachTime": "2026-01-02T00:00:00.000Z"}, {"Device": "/dev/other"}, {"State": "detached"},
                     {"DeleteOnTermination": None}, {"Unreviewed": None}):
            volume = X.multi_attach([I2])
            volume["Attachments"] += [X.attachment(), dict(X.attachment(), **more)]
            doc = self.assert_partial_relationships([volume], {(X.vol(), I2)})
            self.assertEqual(natives(doc)[X.vol()]["Attachments"], [self.KEPT, {}], more)

    def test_an_entry_that_names_no_valid_instance_contests_none(self):
        for bad in (X.managed(), X.attachment("i-PLANTED"), X.attachment([I1]), X.attachment(I1.upper()), {}):
            volume = X.multi_attach([I1, I2])
            volume["Attachments"].append(bad)
            reason = "resource_type_unsupported" if bad == X.managed() else "invalid_response"
            self.assert_partial_relationships([volume], {(X.vol(), I1), (X.vol(), I2)}, reason)

    def test_a_contest_is_local_to_its_volume(self):
        contested = X.multi_attach([I1])
        contested["Attachments"].append(X.attachment(state="pending"))
        self.assert_partial_relationships([contested, X.volume(X.vol(2))], {(X.vol(2), I1)})


class HostRefusalTests(Base):
    """Results no reviewed adapter would send: the host refuses each one on its own evidence."""

    def forged(self, change, volumes=None, j=None):
        j = j or job()
        _acc, doc = run(volumes, j)
        doc = copy.deepcopy(doc)
        change(doc)
        return refusal(validate, doc, j)

    def test_forged_edges(self):
        edge = RL3.derive([(VOL, S3.project_volume(X.volume(), SCOPE)[0])], SCOPE)[0]

        def put(**kw):
            return lambda doc: doc["relationships"].__setitem__(slice(None), [dict(copy.deepcopy(edge), **kw)])
        target = edge["target"]
        for change in (put(target=dict(target, uid=I2)), put(name="has_member"), put(basis="observed"),
                       put(evidence="volume.state"), put(source={"type": VOL, "uid": X.vol(2)}),
                       put(target={"type": INST, "car": f"car:aws:aws:{ACCOUNT}/{REGION}:{INST}:{I1}"}),
                       put(target=dict(target, type=VOL, uid=X.vol(2))),
                       lambda doc: doc["relationships"].append(copy.deepcopy(edge))):
            self.assertEqual(self.forged(change).code, E.RELATIONSHIP_REJECTED)

    def test_a_dropped_edge_cannot_be_complete(self):
        exc = self.forged(lambda doc: doc["relationships"].clear())
        self.assertEqual(exc.code, E.RESULT_INVALID)
        self.assertIn("every derived edge", str(exc))

    def test_an_edge_from_a_detached_or_withheld_entry_is_refused(self):
        edge = RL3.derive([(VOL, S3.project_volume(X.volume(), SCOPE)[0])], SCOPE)[0]
        for volume in (X.volume(attachments=[X.attachment(state="detached")], state="available"),
                       X.volume(attachments=[X.managed()])):
            exc = self.forged(lambda doc: doc["relationships"].append(edge), [volume])
            self.assertEqual(exc.code, E.RELATIONSHIP_REJECTED)

    def test_forged_attachment_shapes(self):
        good = {"InstanceId": I1, "State": "attached"}
        for entries in ([dict(good, Device="/dev/sdf")], [dict(good, AssociatedResource="arn:aws:ecs:x")],
                        [{"InstanceId": I1}], [{"DeleteOnTermination": True}], [dict(good, State="gone")],
                        [dict(good, DeleteOnTermination=1)], [good, dict(good, State="busy")], [good, good], None, {},
                        [None], ["x"]):
            exc = self.forged(lambda doc: doc["resources"][0]["native"].__setitem__("Attachments", entries))
            self.assertEqual(exc.code, E.RESULT_FIELD_NOT_ALLOWED, entries)

    def test_every_forbidden_field_is_refused(self):
        for field in ("KmsKeyId", "SnapshotId", "SourceVolumeId", "OutpostArn", "Operator", "Tags", "CreateTime",
                      "MultiAvailabilityZoneConfiguration", "AvailabilityZoneId", "SseType", "FastRestored",
                      "TrimOnAttach", "VolumePlacement", "VolumeInitializationRate", "Unreviewed"):
            exc = self.forged(lambda doc: doc["resources"][0]["native"].__setitem__(field, "PLANTED"))
            self.assertEqual(exc.code, E.RESULT_FIELD_NOT_ALLOWED, field)
            self.assertNotIn("PLANTED", str(exc) + repr(exc), field)

    def test_health_and_changes_admit_only_unsupported(self):
        j = job((VOL, INST), mode="watch", skip=())
        acc, doc = run(j=j)
        self.assertEqual((cov(acc)[(VOL, "health")], cov(acc)[(VOL, "changes")]), (("unsupported", "none"),) * 2)
        self.assertFalse(gaps(doc, "changes") | gaps(doc, "health"))
        for cap, outcome, basis in (("health", "complete", "full_scan"), ("health", "unknown", "none"),
                                    ("changes", "complete", "event_continuity"), ("changes", "sampled", "sampled"),
                                    ("changes", "partial", "query_window"), ("changes", "unknown", "none")):
            forged = copy.deepcopy(doc)
            for c in forged["coverage"]:
                if (c["type"], c["capability"]) == (VOL, cap):
                    c.update(outcome=outcome, basis=basis)
            self.assertEqual(refusal(validate, forged, j).code, E.RESULT_INVALID, (cap, outcome))

    def test_what_the_host_cannot_detect_is_recorded(self):
        # Depends on truthful acquisition: an adapter that leaves an entry out, or reads an absent list as [], sends
        # a projection the host cannot tell from a fully observed one. A limitation, not hidden.
        for volume in (X.volume(attachments=[X.managed()]), X.volume(attachments=MISSING, state="available")):
            j = job()
            _acc, doc = run([volume], j)
            doc = forge(doc, (REL,))
            doc["resources"][0]["native"].update(Attachments=[], State="available")
            self.assertEqual(validate(doc, j).status, "complete")

    def test_coverage_is_never_marked_verified(self):
        acc, _doc = run()
        self.assertEqual(acc.coverage_assertion, RI.P3.COVERAGE_ASSERTION)
        self.assertFalse(getattr(acc, "coverage_verified", False))

    def test_a_volume_is_never_a_canonical_target(self):
        self.assertFalse(AP.PROFILE.for_binding(binding()).car_target_native(VOL, X.vol()))


# --------------------------------------------------------------------------------------------- change evidence

class DeferredChangeTests(Base):
    """The references do not state how CloudTrail names the volume of these events, so no mapping exists."""

    JOB = job((VOL, INST), mode="watch", skip=("health",))

    def test_volume_calls_produce_no_event_no_change_and_no_continuity_claim(self):
        events = [X.volume_event(n, name, error=err) for n, (name, err) in
                  enumerate(itertools.product(X.VOLUME_CALLS, (None, "Client.UnauthorizedOperation")), 1)]
        acc, doc = run(j=self.JOB, events=events)
        self.assertEqual((doc["events"], doc["changes"]), ([], []))
        self.assertEqual(cov(acc)[(VOL, "changes")], ("unsupported", "none"))
        self.assertEqual(cov(acc)[(INST, "changes")], ("partial", "query_window"))
        self.assertEqual(cov(acc)[INV][0], "complete")

    def test_instance_events_are_unaffected_by_the_volume_type(self):
        events = [F.event(F.guid(1), F.EC2, "StopInstances", resources=[("AWS::EC2::Instance", I1)]),
                  X.volume_event(2, "AttachVolume")]
        _acc, doc = run(j=self.JOB, events=events)
        self.assertEqual([(c["type"], c["change"], c["effect"]) for c in doc["changes"]], [(INST, "modified", "requested")])
        self.assertEqual(len(doc["events"]), 1)

    def test_the_host_refuses_forged_volume_changes_and_events(self):
        _acc, doc = run(j=self.JOB, events=[F.event(F.guid(1), F.EC2, "StopInstances",
                                                    resources=[("AWS::EC2::Instance", I1)])])
        for effect, op in itertools.product(("requested", "transitioned", "observed_state"),
                                            (S.EVENT_SOURCE, S3.LIST_OPERATION)):
            forged = copy.deepcopy(doc)
            forged["changes"][0].update(type=VOL, native={"VolumeId": X.vol()}, effect=effect, operation=op)
            self.assertIsNotNone(refusal(validate, forged, self.JOB), (effect, op))
        for name in X.VOLUME_CALLS:
            forged = copy.deepcopy(doc)
            forged["events"][0]["api"]["name"] = name
            forged["changes"] = []
            self.assertIsNotNone(refusal(validate, forged, self.JOB), name)
        bound = AP.PROFILE.for_binding(binding())
        for name in X.VOLUME_CALLS:
            self.assertFalse(bound.admits_event("aws.cloudtrail", S.EVENT_SOURCE, F.EC2, name, "accepted"), name)
            self.assertEqual(bound.change_semantics("aws.cloudtrail", F.EC2, name, "accepted"), frozenset())
        for op in (S.EVENT_SOURCE, S3.LIST_OPERATION):
            self.assertFalse(bound.admits_change(VOL, op, {"VolumeId": X.vol()}))

    def test_a_missing_volume_is_never_a_deletion(self):
        acc, doc = run([], self.JOB)
        self.assertEqual((doc["changes"], cov(acc)[INV][0]), ([], "complete"))


# --------------------------------------------------------------------------------------------- acquisition

class AcquisitionTests(Base):
    def outcome(self, *scripted, j=None):
        acc, doc = run(tuple(scripted), j)
        return acc, doc, gaps(doc) | {g["reason"] for g in doc["gaps"]}

    def test_pages_are_all_read_in_any_order_including_empty_ones(self):
        volumes = [X.volume(X.vol(n)) for n in (1, 2, 3)]
        seen = set()
        for order in itertools.permutations(volumes):
            acc, doc = run(X.pages([order[0]], [], [order[1], order[2]]))
            self.assertEqual((acc.status, set(natives(doc))), ("complete", {X.vol(n) for n in (1, 2, 3)}))
            seen.add(A.encode(doc))
        self.assertEqual(len(seen), 1)

    def test_repeated_and_malformed_tokens_make_the_listing_unknown(self):
        loop = {KEY: [F.ok({"Volumes": [X.volume()], "NextToken": "t"})],
                KEY + "#t": [F.ok({"Volumes": [], "NextToken": "t"})]}
        for script in (loop, *({KEY: [F.ok({"Volumes": [X.volume()], "NextToken": t})]} for t in ("", "a b", 7, ["t"]))):
            acc, doc = run(script)
            self.assertEqual((acc.status, doc["resources"]), ("failed", []))
            self.assertEqual({g["reason"] for g in doc["gaps"]}, {"invalid_response"})

    def test_an_expired_token_restarts_once(self):
        expired = F.err(400, "InvalidPaginationToken")
        first = F.ok({"Volumes": [X.volume()], "NextToken": "t"})
        acc, doc = run({KEY: [first, F.ok({"Volumes": [X.volume()]})], KEY + "#t": [expired]})
        self.assertEqual((acc.status, doc["diagnostics"]["list_restarts"]), ("complete", 1))
        acc, doc = run({KEY: [first, first], KEY + "#t": [expired, expired]})
        self.assertEqual({g["reason"] for g in doc["gaps"]}, {"resource_version_expired"})

    def test_too_many_pages_is_limit_reached(self):
        acc, doc = run(X.pages(*[[] for _ in range(51)]))
        self.assertEqual((acc.status, {g["reason"] for g in doc["gaps"]}), ("failed", {"limit_reached"}))

    def test_denial_throttling_and_failures(self):
        denied = F.err(403, "UnauthorizedOperation")
        acc, _doc, reasons = self.outcome(denied, F.ok({"Volumes": []}))
        self.assertEqual((acc.status, reasons), ("failed", {"permission_denied"}))  # never retried
        throttle = F.err(503, "RequestLimitExceeded")
        acc, _doc, reasons = self.outcome(throttle, throttle, F.ok({"Volumes": [X.volume()]}))
        self.assertEqual((acc.status, reasons), ("complete", set()))
        for script, reason in (((throttle,) * 4, "throttled"), ((F.err(500, "InternalError"),) * 4, "api_unavailable"),
                               (({"fail": "timeout"},) * 4, "timeout")):
            acc, _doc, reasons = self.outcome(*script)
            self.assertEqual((acc.status, reasons), ("failed", {reason}))

    def test_a_denied_volume_listing_does_not_affect_other_types(self):
        j = job((VOL, INST), skip=())
        acc, doc = run((F.err(403, "UnauthorizedOperation"),), j)
        self.assertEqual((cov(acc)[INV], cov(acc)[REL]), (("unknown", "none"),) * 2)
        self.assertEqual(cov(acc)[(INST, "inventory")][0], "complete")
        self.assertEqual(gaps(doc), {"permission_denied"})

    def test_malformed_and_oversized_responses(self):
        for spec, reason in (({"status": 200, "raw": "{"}, "invalid_response"),
                             ({"status": 200, "raw": '{"Volumes": [], "Volumes": []}'}, "invalid_response"),
                             ({"status": 200, "raw": '{"Volumes": [{"Size": NaN}]}'}, "invalid_response"),
                             ({"status": 200, "raw": '{"Volumes": [{"VolumeId": "\\ud800"}]}'}, "invalid_response"),
                             (F.ok({}), "invalid_response"), (F.ok({"Volumes": None}), "invalid_response"),
                             (F.ok({"Volumes": {}}), "invalid_response"),
                             ({"status": 200, "pad": 262_144, "body": {"Volumes": []}}, "limit_reached")):
            acc, _doc, reasons = self.outcome(spec)
            self.assertEqual((acc.status, reasons), ("failed", {reason}), spec)
        for item in (None, 7, "vol", []):
            acc, doc = run([item, X.volume()])
            self.assertEqual((cov(acc)[INV][0], set(natives(doc))), ("partial", {X.vol()}))

    def test_runtime_resource_and_output_limits(self):
        acc, doc = run(({"fail": "timeout"},) * 4, job(limits=dict(M.LIMITS, max_runtime_ms=2100)))
        self.assertEqual((acc.status, {g["reason"] for g in doc["gaps"]}), ("failed", {"timeout"}))
        many = [X.volume(X.vol(n)) for n in range(1, 6)]
        acc, doc = run(many, job(limits=dict(M.LIMITS, max_resources=3)))
        self.assertEqual((len(natives(doc)), gaps(doc)), (3, {"limit_reached"}))
        self.assertEqual((cov(acc)[INV][0], cov(acc)[REL][0]), ("partial", "partial"))
        acc, doc = run(many, job(limits=dict(M.LIMITS, max_output_bytes=1500)))
        self.assertEqual((acc.status, {g["reason"] for g in doc["gaps"]}), ("failed", {"limit_reached"}))

    def test_replay_is_byte_identical(self):
        volumes = [X.volume(), X.multi_attach([I2, I1], X.vol(2)), X.volume(X.vol(3), [X.managed(X.vol(3))])]
        outputs = {hashlib.sha256(A.encode(run(volumes)[1])).hexdigest() for _ in range(3)}
        self.assertEqual(len(outputs), 1)

    def test_a_job_that_does_not_authorize_the_listing_is_refused(self):
        document = dict(job((VOL, INST)).document)
        document["operations"] = [op for op in document["operations"] if op != S3.LIST_OPERATION]
        with self.assertRaises(ValueError):
            A.Context(document)


# --------------------------------------------------------------------------------------------- privacy

class PrivacyTests(unittest.TestCase):
    def scenarios(self):
        watch = job(ALL, mode="watch", skip=())
        yield "all types", X.responses(), watch
        yield "events", X.responses(events=[X.volume_event(n, c) for n, c in enumerate(X.VOLUME_CALLS, 1)]), watch
        bad = X.multi_attach([I1])
        bad["Attachments"] += [X.managed(), X.attachment("i-PLANTED"), X.attachment(I2, state="PLANTED")]
        yield "withheld attachments", X.responses([bad]), job()
        for n, more in enumerate(({"VolumeArn": "PLANTED"}, {"OwnerId": "PLANTED"}, {"State": "PLANTED"},
                                  {"AvailabilityZone": "PLANTED"}, {"VolumeId": "vol-PLANTED"}, {"Size": "PLANTED"},
                                  {"VolumeType": "PLANTED"}, {"Attachments": "PLANTED"},
                                  {"MultiAvailabilityZoneConfiguration": {"ConfigurationType": "PLANTED"}})):
            yield f"refused item {n}", X.responses([dict(X.volume(), **more)]), job()
        yield "denied", X.responses((F.err(403, "UnauthorizedOperation"),)), job()

    def assert_clean(self, text, where):
        for canary in X.CANARY_VALUES:
            self.assertNotIn(canary, text, where)

    def test_no_canary_reaches_bytes_identifiers_diagnostics_or_logs(self):
        b = binding()
        with self.assertNoLogs(level="DEBUG"):
            for name, resp, j in self.scenarios():
                self.assertIn("PLANTED", json.dumps(resp), name)  # the canaries were really planted
                doc, _tr = produce(resp, j.document)
                raw = A.encode(doc)
                self.assert_clean(raw.decode("utf-8"), name)
                self.assert_clean(repr(P4.decode_result(raw, j, MAN, REG, b, AP.PROFILE.for_binding(b))), name)

    def test_only_reviewed_field_names_are_projected(self):
        volume = X.multi_attach([I1])
        volume["Attachments"].append(X.managed())
        _acc, doc = run([volume])
        native = natives(doc)[X.vol()]
        self.assertEqual(set(native), {"VolumeId", "OwnerId", "VolumeArn", "AvailabilityZone", "State", "VolumeType",
                                       "Size", "Iops", "Throughput", "Encrypted", "MultiAttachEnabled", "Attachments"})
        for entry in native["Attachments"]:
            self.assertLessEqual(set(entry), {"InstanceId", "State", "DeleteOnTermination"})

    def test_errors_carry_fixed_codes_only(self):
        for more in ({"VolumeId": "PLANTED"}, {"OwnerId": "PLANTED"}, {"VolumeArn": "PLANTED"}, {"State": "PLANTED"},
                     {"AvailabilityZone": "PLANTED"}, {"VolumeType": "PLANTED"}, {"Attachments": "PLANTED"}):
            with self.assertRaises(S.ItemInvalid) as caught:
                S3.project_volume(dict(X.volume(), **more), SCOPE)
            self.assert_clean(repr(caught.exception), more)
        with self.assertRaises(ValueError) as caught:
            A.Context(dict(job().document, scope=["PLANTED", REGION]))
        self.assert_clean(str(caught.exception), "context")


# --------------------------------------------------------------------------------------------- activation

class ActivationTests(unittest.TestCase):
    def users(self, needle):
        return {p.relative_to(REPO / "src/cloud_autopsy").as_posix() for p in (REPO / "src").rglob("*.py")
                if needle in p.read_text(encoding="utf-8")}

    def test_stage3a_is_not_reachable_from_the_worker_scheduler_agent_or_runtime(self):
        base = "worker/adapters/aws_adapter/"
        self.assertEqual(self.users("adapter_stage3a"), set())
        self.assertEqual(self.users("aws_profile_stage3a"), set())
        self.assertEqual(self.users("relationships_stage3a"),
                         {"app/aws_profile_stage3a.py", base + "adapter_stage3a.py"})
        self.assertEqual(self.users("specs_stage3a"), {"app/aws_profile_stage3a.py", base + "adapter_stage3a.py",
                                                       base + "relationships_stage3a.py"})
        self.assertEqual(self.users("aws.ec2_describe_volumes"), {base + "specs_stage3a.py"})


if __name__ == "__main__":
    unittest.main()
