"""CA-MS-03 ING-001: ``ca-adapter-protocol/0.1`` manifests, jobs and results. Synthetic data only."""

import copy
import json
import unittest

import _support
from cloud_autopsy.contracts import canonical
from cloud_autopsy.core import errors as E
from cloud_autopsy.core import identity as I
from cloud_autopsy.core import protocol as P
from cloud_autopsy.core import registry as R

VECTORS = _support.PACKAGE / "core" / "vectors"
TENANT_A = "11111111-1111-4111-8111-111111111111"
TENANT_B = "22222222-2222-4222-8222-222222222222"
JOB_ID = "0b000000-0000-4000-8000-000000000001"


def manifest_doc():
    return json.loads((VECTORS / "synthetic-k8s-adapter-manifest.json").read_bytes().decode("utf-8"))


def binding(tenant=TENANT_A, binding_id="aaaaaaaa-0000-4000-8000-000000000001", partition="kind-synthetic",
            sub_scopes=("default", "payments")):
    return I.Binding(tenant, binding_id, "k8s", partition, ("c0ffee00-0000-4000-8000-000000000001",),
                     frozenset(sub_scopes))


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.reg = R.load((VECTORS / "ca-resource-registry-0.1-synthetic.json").read_bytes())
        cls.manifest = P.decode_manifest(manifest_doc(), cls.reg)
        cls.binding = binding()

    def code(self, code, fn, *args, **kwargs):
        with self.assertRaises(E.PlatformError) as ctx:
            fn(*args, **kwargs)
        self.assertEqual(ctx.exception.code, code)

    def job(self, types=("k8s.core.pod", "k8s.core.configMap", "k8s.core.node"),
            ops=("k8s.list_pods", "k8s.list_configmaps", "k8s.list_nodes"), subs=("default", "payments"), **kw):
        return P.authorize_job(self.manifest, self.reg, self.binding, JOB_ID, types, ops, subs, **kw)


def result_for(job, status="complete", resources=None, coverage=None, gaps=None):
    d = job.document
    res = resources if resources is not None else [
        {"type": "k8s.core.pod", "operation": "k8s.list_pods",
         "native": {"metadata": {"uid": f"pod-{ns}", "namespace": ns, "name": "api-0"},
                    "spec": {"containers": [{"env": [{"name": "TOKEN", "value": "synthetic"}]}]}}}
        for ns in d["sub_scopes"]] + [
        {"type": "k8s.core.configMap", "operation": "k8s.list_configmaps",
         "native": {"metadata": {"uid": "cm-1", "namespace": "default"}, "data": {"memory": "64Mi"}}},
        {"type": "k8s.core.node", "operation": "k8s.list_nodes", "native": {"metadata": {"uid": "node-1"}}}]
    cov = coverage if coverage is not None else [
        {"type": t, "sub_scope": None if t == "k8s.core.node" else ns, "basis": "full_scan"}
        for t in d["resource_types"] for ns in ((None,) if t == "k8s.core.node" else d["sub_scopes"])]
    return {"contract_version": P.PROTOCOL_VERSION, "kind": "result", "job_id": d["job_id"],
            "tenant_id": d["tenant_id"], "binding_id": d["binding_id"], "adapter_id": d["adapter_id"],
            "adapter_version": d["adapter_version"], "manifest_digest": d["manifest_digest"], "status": status,
            "resources": res, "coverage": cov, "gaps": gaps or []}


class ManifestTests(Base):
    def test_synthetic_manifest_is_bound_to_its_digest(self):
        self.assertEqual(self.manifest.digest, canonical.digest(manifest_doc()))
        changed = manifest_doc()
        changed["adapter_version"] = "0.1.1"
        self.assertNotEqual(P.decode_manifest(changed, self.reg).digest, self.manifest.digest)
        self.code(E.MANIFEST_DIGEST_MISMATCH, self.job, expected_manifest_digest=P.decode_manifest(changed, self.reg).digest)
        self.assertEqual(self.job(expected_manifest_digest=self.manifest.digest).manifest_digest, self.manifest.digest)

    def test_exact_protocol_version(self):
        for version in ("ca-adapter-protocol/0.2", "ca-adapter-protocol/0.1-provisional", None):
            with self.subTest(version=version):
                d = manifest_doc()
                d["contract_version"] = version
                self.code(E.PROTOCOL_VERSION_MISMATCH, P.decode_manifest, d, self.reg)

    def test_registry_must_match(self):
        d = manifest_doc()
        d["registry"]["registry_digest"] = "ca-jcs-profile-sha256/0.1-provisional:" + "0" * 64
        self.code(E.REGISTRY_BINDING_MISMATCH, P.decode_manifest, d, self.reg)

    def test_invalid_manifests(self):
        cases = {
            "extra field": lambda d: d.update(extra=1),
            "bad version": lambda d: d.update(adapter_version="1.0"),
            "bad adapter id": lambda d: d.update(adapter_id="Synthetic K8s"),
            "unregistered type": lambda d: d["resource_types"].append("k8s.core.volume"),
            "other provider type": lambda d: d["resource_types"].append("aws.ec2.instance"),
            "operation not in registry": lambda d: d["operations"].append("k8s.list_secrets"),
            "event source not an operation": lambda d: d["event_sources"].append("k8s.watch_configmaps"),
            "limit above ceiling": lambda d: d["limits"].update(max_output_bytes=canonical.CEILING_BYTES + 1),
            "limit zero": lambda d: d["limits"].update(max_resources=0),
            "boolean limit": lambda d: d["limits"].update(max_runtime_ms=True),
            "third-party dependency": lambda d: d["dependencies"].append("requests"),
            "unknown sensitive field": lambda d: d["sensitive_fields"].append("k8s.core.pod#status"),
            "duplicate operation": lambda d: d["operations"].append("k8s.list_pods"),
            "empty partitions": lambda d: d.update(partitions=[]),
            "wrong kind": lambda d: d.update(kind="job"),
        }
        for name, mutate in cases.items():
            with self.subTest(name):
                d = manifest_doc()
                mutate(d)
                self.code(E.MANIFEST_INVALID, P.decode_manifest, d, self.reg)


class JobTests(Base):
    def test_authorized_job_is_bounded_by_manifest_and_binding(self):
        job = self.job()
        self.assertEqual(job.tenant_id, TENANT_A)
        self.assertEqual(job.document["scope"], ["c0ffee00-0000-4000-8000-000000000001"])
        self.assertEqual(job.limits, self.manifest.limits)
        self.assertEqual(P.decode_job(copy.deepcopy(job.document), self.manifest, self.reg, self.binding), job)

    def test_requests_outside_the_manifest_or_binding_are_refused(self):
        deny = E.JOB_NOT_AUTHORIZED
        self.code(deny, self.job, types=("k8s.apps.deployment",), ops=("k8s.list_deployments",))
        self.code(deny, self.job, types=("k8s.core.pod",), ops=("k8s.list_nodes",))
        self.code(deny, self.job, types=("k8s.core.pod",), ops=("k8s.watch_configmaps",))
        self.code(deny, self.job, subs=("kube-system",))
        self.code(deny, self.job, types=("k8s.core.pod",), ops=("k8s.list_pods",), subs=())
        self.code(deny, self.job, limits={**self.manifest.limits, "max_resources": 101})
        self.code(deny, P.authorize_job, self.manifest, self.reg, binding(partition="other-cluster"), JOB_ID,
                  ("k8s.core.node",), ("k8s.list_nodes",))
        aws = I.Binding(TENANT_A, "aaaaaaaa-0000-4000-8000-000000000002", "aws", "aws", ("0", "r"))
        self.code(deny, P.authorize_job, self.manifest, self.reg, aws, JOB_ID, ("k8s.core.node",), ("k8s.list_nodes",))

    def test_tampered_jobs_are_rejected(self):
        job = self.job()
        cases = {
            E.JOB_NOT_AUTHORIZED: [("tenant_id", TENANT_B), ("scope", ["other-cluster"]),
                                   ("binding_id", "bbbbbbbb-0000-4000-8000-000000000001"),
                                   ("sub_scopes", ["default", "kube-system"]),
                                   ("operations", ["k8s.list_pods", "k8s.watch_secrets"])],
            E.MANIFEST_DIGEST_MISMATCH: [("manifest_digest", "ca-jcs-profile-sha256/0.1-provisional:" + "1" * 64)],
            E.REGISTRY_BINDING_MISMATCH: [("registry_digest", "ca-jcs-profile-sha256/0.1-provisional:" + "2" * 64)],
            E.PROTOCOL_VERSION_MISMATCH: [("contract_version", "ca-adapter-protocol/0.2")],
            E.JOB_INVALID: [("job_id", "job-1"), ("adapter_version", "9.9.9")],
        }
        for code, changes in cases.items():
            for field, value in changes:
                with self.subTest(field=field):
                    doc = copy.deepcopy(job.document)
                    doc[field] = value
                    self.code(code, P.decode_job, doc, self.manifest, self.reg, self.binding)


class ResultTests(Base):
    def test_complete_result_is_accepted_with_identities_from_the_binding(self):
        job = self.job()
        accepted = P.validate_result(result_for(job), job, self.reg, self.binding)
        self.assertEqual(accepted.status, "complete")
        self.assertEqual(len(accepted.resources), 4)
        for r in accepted.resources:
            self.assertEqual(r.identity.tenant_id, TENANT_A)
            self.assertTrue(r.identity.car.startswith("car:k8s:kind-synthetic:c0ffee00-0000-4000-8000-000000000001"))
        pod = next(r for r in accepted.resources if r.type_key == "k8s.core.pod")
        self.assertNotIn("containers", pod.native.get("spec", {}))
        cm = next(r for r in accepted.resources if r.type_key == "k8s.core.configMap")
        self.assertTrue(cm.native["data"].startswith("ca-sensitive-sha256/0.1:"))

    def test_partial_and_failed_results_carry_typed_gaps(self):
        job = self.job()
        # The gapped scope carries no coverage claim (a claim and a gap for one scope are contradictory).
        covered = [c for c in result_for(job)["coverage"] if (c["type"], c["sub_scope"]) != ("k8s.core.configMap", "payments")]
        partial = result_for(job, "partial", coverage=covered,
                             gaps=[{"type": "k8s.core.configMap", "sub_scope": "payments", "reason": "throttled"}])
        self.assertEqual(P.validate_result(partial, job, self.reg, self.binding).gaps,
                         (("k8s.core.configMap", "payments", "throttled"),))
        failed = P.validate_result(P.failed_result(job, "permission_denied"), job, self.reg, self.binding)
        self.assertEqual((failed.status, failed.resources, failed.gaps),
                         ("failed", (), ((None, None, "permission_denied"),)))

    def test_results_outside_the_job_are_rejected(self):
        job = self.job(types=("k8s.core.pod",), ops=("k8s.list_pods",), subs=("default",))
        pod = lambda ns, uid="p": {"type": "k8s.core.pod", "operation": "k8s.list_pods",  # noqa: E731
                                   "native": {"metadata": {"uid": uid, "namespace": ns}}}
        cov = [{"type": "k8s.core.pod", "sub_scope": "default", "basis": "full_scan"}]
        cases = {
            "namespace outside binding": (E.RESULT_OUT_OF_SCOPE, result_for(job, resources=[pod("kube-system")], coverage=cov)),
            "namespace in binding, not in job": (E.RESULT_OUT_OF_SCOPE, result_for(job, resources=[pod("payments")], coverage=cov)),
            "type not requested": (E.RESULT_OUT_OF_SCOPE, result_for(job, resources=[
                {"type": "k8s.core.node", "operation": "k8s.list_nodes", "native": {"metadata": {"uid": "n"}}}], coverage=cov)),
            "operation not allowed": (E.RESULT_OUT_OF_SCOPE, result_for(job, resources=[
                dict(pod("default"), operation="k8s.watch_pods")], coverage=cov)),
            "coverage for unrequested type": (E.RESULT_OUT_OF_SCOPE, result_for(job, resources=[], coverage=cov + [
                {"type": "k8s.core.node", "sub_scope": None, "basis": "full_scan"}])),
            "coverage for unrequested sub-scope": (E.RESULT_OUT_OF_SCOPE, result_for(job, resources=[], coverage=[
                {"type": "k8s.core.pod", "sub_scope": "payments", "basis": "full_scan"}])),
            "gap for unrequested type": (E.RESULT_OUT_OF_SCOPE, result_for(job, "partial", resources=[], coverage=[], gaps=[
                {"type": "k8s.core.secret", "sub_scope": "default", "reason": "throttled"}])),
        }
        for name, (code, doc) in cases.items():
            with self.subTest(name):
                self.code(code, P.validate_result, doc, job, self.reg, self.binding)

    def test_results_for_another_job_tenant_or_binding_are_rejected(self):
        job = self.job()
        for field, value in (("job_id", "0b000000-0000-4000-8000-000000000002"), ("tenant_id", TENANT_B),
                             ("binding_id", "bbbbbbbb-0000-4000-8000-000000000001"), ("adapter_version", "0.1.1"),
                             ("manifest_digest", "ca-jcs-profile-sha256/0.1-provisional:" + "3" * 64)):
            with self.subTest(field=field):
                doc = result_for(job)
                doc[field] = value
                self.code(E.RESULT_JOB_MISMATCH, P.validate_result, doc, job, self.reg, self.binding)
        other = binding(tenant=TENANT_B, binding_id="bbbbbbbb-0000-4000-8000-000000000001")
        self.code(E.RESULT_JOB_MISMATCH, P.validate_result, result_for(job), job, self.reg, other)

    def test_limits_and_consistency(self):
        job = self.job(limits={**self.manifest.limits, "max_resources": 2})
        self.code(E.RESULT_LIMIT_EXCEEDED, P.validate_result, result_for(job), job, self.reg, self.binding)
        job = self.job()
        bad = E.RESULT_INVALID
        cases = {
            "complete with a gap": result_for(job, gaps=[{"type": None, "sub_scope": None, "reason": "throttled"}]),
            "complete with sampled coverage": result_for(job, coverage=[dict(c, basis="sampled") for c in result_for(job)["coverage"]]),
            "complete missing coverage": result_for(job, coverage=result_for(job)["coverage"][:-1]),
            "partial without gap": result_for(job, "partial"),
            "failed with resources": result_for(job, "failed", gaps=[{"type": None, "sub_scope": None, "reason": "timeout"}]),
            "unknown status": result_for(job, "done"),
            "unknown gap reason": result_for(job, "partial", gaps=[{"type": None, "sub_scope": None, "reason": "oops"}]),
            "unknown basis": result_for(job, coverage=[dict(c, basis="guess") for c in result_for(job)["coverage"]]),
            "duplicate identity": result_for(job, resources=result_for(job)["resources"] * 2),
            "adapter-supplied identity field": result_for(job, resources=[dict(r, car="car:k8s:x:y:k8s.core.node:z")
                                                                         for r in result_for(job)["resources"]]),
            "missing native id": result_for(job, resources=[{"type": "k8s.core.node", "operation": "k8s.list_nodes",
                                                             "native": {"metadata": {}}}]),
        }
        for name, doc in cases.items():
            with self.subTest(name):
                self.code(bad, P.validate_result, doc, job, self.reg, self.binding)

    def test_result_bytes_are_bounded_and_strict(self):
        job = self.job(limits={**self.manifest.limits, "max_output_bytes": 2048})
        big = result_for(job, resources=[{"type": "k8s.core.node", "operation": "k8s.list_nodes",
                                          "native": {"metadata": {"uid": "n", "name": "x" * 4096}}}])
        self.code(E.RESULT_LIMIT_EXCEEDED, P.decode_result, json.dumps(big).encode(), job, self.reg, self.binding)
        for data in (b"{", b'{"a": 1.5}', b'{"a": 1, "a": 2}', b"\xff"):
            with self.subTest(data=data):
                self.code(E.RESULT_INVALID, P.decode_result, data, job, self.reg, self.binding)
        good = json.dumps(result_for(self.job())).encode()
        self.assertEqual(P.decode_result(good, self.job(), self.reg, self.binding).status, "complete")


class DecodedJobAuthorizationTests(Base):
    """CA-MS-03 pre-integration finding A: every authorize_job invariant also holds for decoded jobs.

    A job document is untrusted when it is read back (for example from the queue), so decode_job must
    refuse it on its own, before any adapter runs, and never rely on result validation downstream.
    """

    def node_job(self):
        return self.job(types=("k8s.core.node",), ops=("k8s.list_nodes",), subs=())

    def test_incompatible_provider_binding_is_refused(self):
        job = self.node_job()
        aws = I.Binding(TENANT_A, self.binding.binding_id, "aws", "kind-synthetic", self.binding.scope, frozenset())
        self.code(E.JOB_NOT_AUTHORIZED, P.authorize_job, self.manifest, self.reg, aws, JOB_ID, ("k8s.core.node",),
                  ("k8s.list_nodes",))
        self.code(E.JOB_NOT_AUTHORIZED, P.decode_job, dict(job.document), self.manifest, self.reg, aws)

    def test_partition_not_served_by_the_manifest_is_refused(self):
        job = self.node_job()
        other = binding(partition="prod-cluster", sub_scopes=())
        self.code(E.JOB_NOT_AUTHORIZED, P.authorize_job, self.manifest, self.reg, other, JOB_ID, ("k8s.core.node",),
                  ("k8s.list_nodes",))
        self.code(E.JOB_NOT_AUTHORIZED, P.decode_job, dict(job.document, partition="prod-cluster"), self.manifest,
                  self.reg, other)

    def test_manifest_bound_to_another_registry_is_refused(self):
        job = self.node_job()
        doc = json.loads((VECTORS / "ca-resource-registry-0.1-synthetic.json").read_bytes().decode("utf-8"))
        doc["types"] = [t for t in doc["types"] if t["type"] != "gcp.storage.bucket"]
        other = R.from_document(doc)
        self.assertNotEqual(other.digest, self.reg.digest)
        self.code(E.REGISTRY_BINDING_MISMATCH, P.authorize_job, self.manifest, other, self.binding, JOB_ID,
                  ("k8s.core.node",), ("k8s.list_nodes",))
        self.code(E.REGISTRY_BINDING_MISMATCH, P.decode_job, dict(job.document, registry_digest=other.digest),
                  self.manifest, other, self.binding)

    def test_types_and_operations_outside_the_authorization_are_refused(self):
        job = self.node_job()
        for field, value in (("resource_types", ["k8s.core.secret"]), ("resource_types", ["aws.s3.bucket"]),
                             ("operations", ["k8s.watch_secrets"]), ("operations", ["k8s.list_pods"])):
            with self.subTest(field=field, value=value):
                self.code(E.JOB_NOT_AUTHORIZED, P.decode_job, dict(job.document, **{field: value}), self.manifest,
                          self.reg, self.binding)

    def test_untrusted_binding_objects_are_refused(self):
        job = self.node_job()
        self.code(E.JOB_NOT_AUTHORIZED, P.decode_job, dict(job.document), self.manifest, self.reg,
                  self.binding.to_record())

    def test_fresh_and_decoded_jobs_agree(self):
        """Every job authorize_job builds decodes to the same job; every decoded job could have been built."""
        cases = [(("k8s.core.node",), ("k8s.list_nodes",), ()),
                 (("k8s.core.pod",), ("k8s.list_pods", "k8s.watch_pods"), ("default",)),
                 (("k8s.core.pod", "k8s.core.configMap"), ("k8s.list_pods", "k8s.list_configmaps"),
                  ("default", "payments"))]
        for types, ops, subs in cases:
            with self.subTest(types=types):
                fresh = self.job(types=types, ops=ops, subs=subs)
                decoded = P.decode_job(copy.deepcopy(fresh.document), self.manifest, self.reg, self.binding)
                self.assertEqual(decoded, fresh)
                rebuilt = P.authorize_job(self.manifest, self.reg, self.binding, decoded.job_id, decoded.resource_types,
                                          decoded.operations, decoded.sub_scopes, limits=decoded.limits)
                self.assertEqual(rebuilt, decoded)


class CoverageClaimTests(Base):
    """Finding A: coverage claims cannot contradict gaps, and are adapter assertions, never verified coverage."""

    def node_result(self, status, coverage, gaps):
        job = self.job(types=("k8s.core.node",), ops=("k8s.list_nodes",), subs=())
        return job, result_for(job, status=status, resources=[], coverage=coverage, gaps=gaps)

    def test_coverage_and_a_gap_for_the_same_scope_are_contradictory(self):
        full = [{"type": "k8s.core.node", "sub_scope": None, "basis": "full_scan"}]
        for gaps in ([{"type": "k8s.core.node", "sub_scope": None, "reason": "throttled"}],
                     [{"type": None, "sub_scope": None, "reason": "timeout"}]):
            with self.subTest(gaps=gaps):
                job, doc = self.node_result("partial", full, gaps)
                self.code(E.RESULT_INVALID, P.validate_result, doc, job, self.reg, self.binding)

    def test_sub_scope_gap_contradicts_coverage_in_that_sub_scope(self):
        job = self.job(types=("k8s.core.pod",), ops=("k8s.list_pods",), subs=("default", "payments"))
        doc = result_for(job, status="partial", resources=[],
                         coverage=[{"type": "k8s.core.pod", "sub_scope": "default", "basis": "full_scan"}],
                         gaps=[{"type": None, "sub_scope": "default", "reason": "permission_denied"}])
        self.code(E.RESULT_INVALID, P.validate_result, doc, job, self.reg, self.binding)
        doc["coverage"][0]["sub_scope"] = "payments"
        accepted = P.validate_result(doc, job, self.reg, self.binding)
        self.assertEqual(accepted.status, "partial")

    def test_only_a_complete_result_asserts_complete_coverage_and_none_is_verified(self):
        full = [{"type": "k8s.core.node", "sub_scope": None, "basis": "full_scan"}]
        gap = [{"type": "k8s.core.node", "sub_scope": None, "reason": "throttled"}]
        cases = (("complete", full, [], True), ("partial", [], gap, False), ("failed", [], gap, False))
        for status, coverage, gaps, asserted in cases:
            with self.subTest(status=status):
                job, doc = self.node_result(status, coverage, gaps)
                accepted = P.validate_result(doc, job, self.reg, self.binding)
                self.assertIs(accepted.complete_coverage_asserted, asserted)
                self.assertEqual(accepted.coverage_assertion, "adapter_asserted")
                self.assertIs(accepted.coverage_verified, False)


if __name__ == "__main__":
    unittest.main()
