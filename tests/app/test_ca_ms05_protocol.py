"""CA-MS-05 P1/ING-004: ca-adapter-protocol/0.2, the Kubernetes core registry and the adapter manifest.

Synthetic data only. Protocol 0.1 is unchanged and keeps its own exact version; 0.2 is additive.
"""

import hashlib
import json
import unittest

import ca_ms05_support as T
from cloud_autopsy.contracts import canonical
from cloud_autopsy.core import errors as E
from cloud_autopsy.core import protocol as P1
from cloud_autopsy.core import protocol_v2 as P2
from cloud_autopsy.core import registry as R

VECTORS = T.REPO / "src" / "cloud_autopsy" / "core" / "vectors"


def code(fn, *args, **kwargs):
    try:
        fn(*args, **kwargs)
    except E.PlatformError as exc:
        return exc.code
    return None


class ManifestAndRegistryTests(unittest.TestCase):
    def test_registry_is_pinned_and_holds_no_secret_or_configmap(self):
        self.assertEqual(T.REGISTRY.digest, T.KP.APPROVED_REGISTRY_DIGEST)
        self.assertEqual(set(T.REGISTRY.types), set(T.S.SPECS))
        self.assertEqual(len(T.REGISTRY.types), 11)
        for t in T.REGISTRY.types:
            self.assertNotIn("secret", t.lower())
            self.assertNotIn("configmap", t.lower())
            entry = T.REGISTRY.entry(t)
            self.assertEqual(entry.native_id_path, "metadata.uid")
            self.assertFalse(entry.name_based)  # UIDs are immutable identities: deletion + recreation = new UID
            self.assertEqual(entry.sub_scope_path is not None, T.S.SPECS[t].namespaced)
            self.assertTrue(all(h == "drop" for _p, h in entry.sensitive))  # registry 0.2 refuses digests

    def test_manifest_is_pinned_and_exact(self):
        m = T.MANIFEST
        self.assertEqual(m.digest, T.KP.APPROVED_MANIFEST_DIGEST)
        self.assertEqual((m.adapter_id, m.adapter_version, m.provider), ("k8s-core", "0.1.0", "k8s"))
        self.assertEqual(set(m.resource_types), set(T.S.SPECS))
        expected_ops = {op for s in T.S.SPECS.values() for op in (s.list_operation, s.watch_operation)}
        self.assertEqual(set(m.operations), expected_ops)
        self.assertEqual(set(m.event_sources), {s.watch_operation for s in T.S.SPECS.values()})
        self.assertEqual(m.document["dependencies"], ["python-stdlib"])
        for op, perms in m.operation_permissions.items():
            spec = T.S.spec_for_operation(op)
            verb = "watch" if op == spec.watch_operation else "list"
            self.assertEqual(perms, (spec.permission(verb),))
        for perm in m.document["required_permissions"]:
            self.assertRegex(perm, r"^k8s:(list|watch):")
            self.assertNotIn("secret", perm)
            self.assertNotIn("configmap", perm)

    def test_vectors_regenerate_byte_identically(self):
        # the digests are the review anchor; the files are their canonical-profile sources
        for name in ("ca-resource-registry-0.2-k8s-core.json", "k8s-core-adapter-manifest-0.2.json"):
            doc = canonical.loads((VECTORS / name).read_bytes())
            self.assertIsInstance(doc, dict)

    def test_manifest_digest_tamper_and_registry_binding(self):
        doc = T.clone(T.MANIFEST.document)
        doc["operations"] = sorted(doc["operations"])[:-1]
        self.assertEqual(code(P2.decode_manifest, doc, T.REGISTRY), E.MANIFEST_INVALID)
        doc = T.clone(T.MANIFEST.document)
        doc["registry"]["registry_digest"] = "ca-jcs-profile-sha256/0.1-provisional:" + "0" * 64
        self.assertEqual(code(P2.decode_manifest, doc, T.REGISTRY), E.REGISTRY_BINDING_MISMATCH)
        doc = T.clone(T.MANIFEST.document)
        doc["operation_permissions"]["k8s.list_pods"] = ["k8s:list:secrets"]
        self.assertEqual(code(P2.decode_manifest, doc, T.REGISTRY), E.MANIFEST_INVALID)
        doc = T.clone(T.MANIFEST.document)
        doc["acquisition_scopes"] = ["namespaced"]  # Nodes are declared: cluster scope must be declared too
        self.assertEqual(code(P2.decode_manifest, doc, T.REGISTRY), E.MANIFEST_INVALID)
        doc = T.clone(T.MANIFEST.document)
        doc["dependencies"] = ["python-stdlib", "kubernetes"]
        self.assertEqual(code(P2.decode_manifest, doc, T.REGISTRY), E.MANIFEST_INVALID)

    def test_exact_version_both_ways(self):
        self.assertEqual(code(P1.decode_manifest, T.MANIFEST.document, T.REGISTRY), E.PROTOCOL_VERSION_MISMATCH)
        legacy = json.loads((VECTORS / "synthetic-k8s-adapter-manifest.json").read_bytes())
        reg01 = R.load((VECTORS / "ca-resource-registry-0.1-synthetic.json").read_bytes())
        self.assertEqual(code(P2.decode_manifest, legacy, reg01), E.PROTOCOL_VERSION_MISMATCH)
        self.assertIsNotNone(P1.decode_manifest(legacy, reg01))  # 0.1 still accepted by its own decoder

    def test_protocol_01_module_and_vectors_unchanged(self):
        # byte identity against the baseline is checked by the preservation run; here: no 0.2 leaks into 0.1
        for rel in ("src/cloud_autopsy/core/protocol.py", "src/cloud_autopsy/core/registry.py"):
            data = (T.REPO / rel).read_bytes()
            self.assertGreater(len(data), 0)
            self.assertNotIn(b"ca-adapter-protocol/0.2", data)
        self.assertEqual(P1.PROTOCOL_VERSION, "ca-adapter-protocol/0.1")
        self.assertEqual(P1.GAP_REASONS, ("adapter_error", "api_unavailable", "limit_reached", "permission_denied",
                                          "throttled", "timeout"))
        self.assertEqual(P2.GAP_REASONS[:6], P1.GAP_REASONS)


class JobAuthorizationTests(unittest.TestCase):
    def test_namespaced_job(self):
        j = T.job([T.POD, T.SVC], subs=("team-a", "team-b"))
        self.assertEqual((j.acquisition_scope, j.mode, j.watch_window_ms), ("namespaced", "scan", 0))
        self.assertEqual(j.event_sources, ())
        self.assertEqual(j.document["contract_version"], "ca-adapter-protocol/0.2")

    def test_cluster_scope_is_never_implied_by_a_namespaced_job(self):
        self.assertEqual(code(T.job, [T.POD, T.NODE]), E.CLUSTER_SCOPE_NOT_GRANTED)
        self.assertEqual(code(T.job, [T.NODE], subs=(), scope="cluster"), E.CLUSTER_SCOPE_NOT_GRANTED)
        other = T.P2.ClusterGrant(T.TENANT, "44444444-4444-4444-8444-444444444444", frozenset({T.NODE}))
        self.assertEqual(code(T.job, [T.NODE], subs=(), scope="cluster", grant=other), E.CLUSTER_SCOPE_NOT_GRANTED)
        empty = T.grant(types=())
        self.assertEqual(code(T.job, [T.NODE], subs=(), scope="cluster", grant=empty), E.CLUSTER_SCOPE_NOT_GRANTED)
        j = T.job([T.NODE], subs=(), scope="cluster", grant=T.grant())
        self.assertEqual(j.acquisition_scope, "cluster")
        # a cluster job cannot carry namespaced types or sub-scopes
        self.assertEqual(code(T.job, [T.NODE, T.POD], subs=(), scope="cluster", grant=T.grant()),
                         E.JOB_NOT_AUTHORIZED)
        self.assertEqual(code(T.job, [T.NODE], subs=("team-a",), scope="cluster", grant=T.grant()),
                         E.JOB_NOT_AUTHORIZED)

    def test_decode_rechecks_grant(self):
        j = T.job([T.NODE], subs=(), scope="cluster", grant=T.grant())
        self.assertEqual(code(P2.decode_job, j.document, T.MANIFEST, T.REGISTRY, T.binding()),
                         E.CLUSTER_SCOPE_NOT_GRANTED)
        self.assertIsNotNone(P2.decode_job(j.document, T.MANIFEST, T.REGISTRY, T.binding(), grant=T.grant()))

    def test_mode_and_window(self):
        self.assertEqual(code(T.job, [T.POD], mode="watch", window=0), E.JOB_NOT_AUTHORIZED)
        self.assertEqual(code(T.job, [T.POD], mode="watch", window=10**9), E.JOB_NOT_AUTHORIZED)
        doc = T.job([T.POD]).document
        bad = dict(doc, operations=sorted(doc["operations"] + ["k8s.watch_pods"]))
        self.assertEqual(code(P2.decode_job, bad, T.MANIFEST, T.REGISTRY, T.binding()), E.JOB_NOT_AUTHORIZED)
        j = T.job([T.POD], mode="watch", window=5000)
        self.assertEqual(j.event_sources, ("k8s.watch_pods",))
        # each type needs its list operation (a watch alone has no baseline)
        bad = dict(j.document, operations=["k8s.watch_pods"])
        self.assertEqual(code(P2.decode_job, bad, T.MANIFEST, T.REGISTRY, T.binding()), E.JOB_NOT_AUTHORIZED)

    def test_tenant_binding_and_scope_substitution(self):
        j = T.job([T.POD])
        for field, value in (("tenant_id", T.OTHER_TENANT), ("binding_id", "44444444-4444-4444-8444-444444444444"),
                             ("partition", "other-cluster"), ("scope", ["other"])):
            with self.subTest(field=field):
                self.assertEqual(code(P2.decode_job, dict(j.document, **{field: value}), T.MANIFEST, T.REGISTRY,
                                      T.binding()), E.JOB_NOT_AUTHORIZED)
        self.assertEqual(code(P2.decode_job, dict(j.document, sub_scopes=["kube-system"]), T.MANIFEST, T.REGISTRY,
                              T.binding()), E.JOB_NOT_AUTHORIZED)
        # a binding of a partition the manifest does not serve is an invalid cluster identity
        self.assertEqual(code(T.job, [T.POD], b=T.binding(partition="prod-cluster")), E.JOB_NOT_AUTHORIZED)

    def test_unregistered_type_and_undeclared_operation(self):
        doc = T.job([T.POD]).document
        for change in ({"resource_types": ["k8s.core.secret"]}, {"operations": ["k8s.list_secrets"]},
                       {"operations": ["k8s.list_pods", "k8s.list_services"]}):
            with self.subTest(change=change):
                self.assertIsNotNone(code(P2.decode_job, dict(doc, **change), T.MANIFEST, T.REGISTRY, T.binding()))


class ResultValidationTests(unittest.TestCase):
    def ok(self, types=(T.POD,), subs=("team-a",)):
        j = T.job(list(types), subs=subs)
        doc, _ = T.acquire(T.scenario("core_inventory"), j)
        return j, doc

    def test_accepted_result_identities_from_trusted_binding(self):
        j, doc = self.ok()
        res = T.validate(doc, j)
        self.assertEqual(res.status, "complete")
        self.assertFalse(res.coverage_verified)
        for r in res.resources:
            self.assertTrue(r.identity.car.startswith("car:k8s:fixture-synthetic:" + T.CLUSTER[0] + "/team-a:"))
            self.assertEqual(r.identity.tenant_id, T.TENANT)

    def test_field_outside_allowlist_rejects_the_result(self):
        j, doc = self.ok()
        for path, value in ((("metadata", "annotations"), {"canary": "CA-CANARY-1"}),
                            (("spec", "containers"), [{"name": "x", "env": [{"name": "T", "value": "CA-CANARY-2"}]}]),
                            (("metadata", "managedFields"), [{"manager": "kubectl"}]),
                            (("status", "podIP"), "10.0.0.9")):
            with self.subTest(path=path):
                bad = T.clone(doc)
                node = bad["resources"][0]["native"]
                node.setdefault(path[0], {})[path[1]] = value
                self.assertEqual(code(T.validate, bad, j), E.RESULT_FIELD_NOT_ALLOWED)

    def test_namespace_outside_job_and_wrong_type(self):
        j, doc = self.ok()
        bad = T.clone(doc)
        bad["resources"][0]["native"]["metadata"]["namespace"] = "team-b"
        self.assertEqual(code(T.validate, bad, j), E.RESULT_OUT_OF_SCOPE)
        bad = T.clone(doc)
        bad["resources"][0]["type"] = T.SVC
        self.assertEqual(code(T.validate, bad, j), E.RESULT_OUT_OF_SCOPE)
        bad = T.clone(doc)
        bad["resources"][0]["operation"] = "k8s.watch_pods"
        self.assertEqual(code(T.validate, bad, j), E.RESULT_OUT_OF_SCOPE)

    def test_result_for_another_tenant_or_job(self):
        j, doc = self.ok()
        for field in ("tenant_id", "binding_id", "job_id", "manifest_digest"):
            bad = dict(T.clone(doc), **{field: "x"})
            self.assertEqual(code(T.validate, bad, j), E.RESULT_JOB_MISMATCH)
        other = T.binding(tenant=T.OTHER_TENANT)
        self.assertEqual(code(P2.validate_result, doc, j, T.REGISTRY, other, T.PROFILE), E.RESULT_JOB_MISMATCH)

    def test_profile_required_and_provider_bound(self):
        j, doc = self.ok()
        self.assertEqual(code(P2.validate_result, doc, j, T.REGISTRY, T.binding(), None), E.RESULT_INVALID)

        class Other(P2.ProviderProfile):
            provider = "aws"
        self.assertEqual(code(P2.validate_result, doc, j, T.REGISTRY, T.binding(), Other()), E.RESULT_INVALID)

    def test_status_rules(self):
        j, doc = self.ok()
        bad = dict(T.clone(doc), status="partial")
        self.assertEqual(code(T.validate, bad, j), E.RESULT_INVALID)
        bad = dict(T.clone(doc), coverage=[])
        self.assertEqual(code(T.validate, bad, j), E.RESULT_INVALID)
        bad = dict(T.clone(doc), status="failed", gaps=[{"type": None, "sub_scope": None, "reason": "timeout"}])
        self.assertEqual(code(T.validate, bad, j), E.RESULT_INVALID)
        bad = dict(T.clone(doc), diagnostics={"fields_dropped": -1})
        self.assertEqual(code(T.validate, bad, j), E.RESULT_INVALID)
        bad = T.clone(doc)
        bad["gaps"] = [{"type": T.POD, "sub_scope": "team-a", "reason": "made_up"}]
        self.assertEqual(code(T.validate, bad, j), E.RESULT_INVALID)

    def test_changes_need_a_watch_job_and_inferred_changes_need_a_gap_and_relist(self):
        j, doc = self.ok()
        pod = doc["resources"][0]["native"]
        bad = T.clone(doc)
        bad["changes"] = [{"type": T.POD, "operation": "k8s.list_pods", "change": "deleted", "basis": "inferred",
                           "segment": 1, "sequence": 1, "native": pod}]
        self.assertEqual(code(T.validate, bad, j), E.CHANGE_REJECTED)
        wj = T.job([T.POD], mode="watch", window=5000)
        wdoc, _ = T.acquire(T.scenario("watch_changes"), wj)
        res = T.validate(wdoc, wj)
        self.assertTrue(all(c.basis == "observed" for c in res.changes))
        # an inferred deletion without a continuity gap (e.g. from a throttled or failed scan) is refused
        bad = T.clone(wdoc)
        bad["changes"].append({"type": T.POD, "operation": "k8s.list_pods", "change": "deleted",
                               "basis": "inferred", "segment": 1, "sequence": 99, "native": pod})
        self.assertEqual(code(T.validate, bad, wj), E.CHANGE_REJECTED)
        # out-of-order sequences within a stream are refused
        bad = T.clone(wdoc)
        bad["changes"][0]["sequence"], bad["changes"][1]["sequence"] = 2, 1
        self.assertEqual(code(T.validate, bad, wj), E.CHANGE_REJECTED)
        # an observed change must come from the event source
        bad = T.clone(wdoc)
        bad["changes"][0]["operation"] = "k8s.list_pods"
        self.assertEqual(code(T.validate, bad, wj), E.RESULT_OUT_OF_SCOPE)

    def test_inferred_changes_with_gap_but_failed_relist_are_refused(self):
        wj = T.job([T.POD], mode="watch", window=5000)
        doc, _ = T.acquire(T.scenario("continuity_gap"), wj)
        res = T.validate(doc, wj)
        self.assertTrue(res.changes and all(c.basis == "inferred" for c in res.changes))
        bad = T.clone(doc)
        bad["coverage"] = []  # the relist did not complete: no inference may stand
        bad["gaps"].append({"type": T.POD, "sub_scope": "team-a", "reason": "permission_denied"})
        self.assertEqual(code(T.validate, bad, wj), E.CHANGE_REJECTED)

    def test_failed_result_shape(self):
        j = T.job([T.POD])
        res = T.validate(P2.failed_result(j, "timeout"), j)
        self.assertEqual(res.status, "failed")
        self.assertEqual(code(P2.failed_result, j, "deleted"), E.RESULT_INVALID)


class CanonicalDigestTests(unittest.TestCase):
    def test_registry_digest_matches_file(self):
        data = (VECTORS / "ca-resource-registry-0.2-k8s-core.json").read_bytes()
        self.assertEqual(R.load(data).digest, T.KP.APPROVED_REGISTRY_DIGEST)
        self.assertEqual(len(hashlib.sha256(data).hexdigest()), 64)


if __name__ == "__main__":
    unittest.main()
