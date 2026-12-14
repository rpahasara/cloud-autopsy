"""CA-MS-05 P1/P8: the Kubernetes adapter through the worker runtime, and adversarial security tests.

The adapter runs as a child process from the approved entry-point table, replaying a recorded synthetic
fixture (no socket). Under the CA-MS-04 isolation prototype (restricted synthetic use only; D-01 remains
outstanding) it runs unchanged where the host provides the mechanisms, and is reported as skipped, not
passed, where it does not. Nothing here contacts a cluster.
"""

import json
import os
import sys
import unittest

import ca_ms05_support as T
from cloud_autopsy.core import errors as E
from cloud_autopsy.core import protocol as P1
from cloud_autopsy.core import protocol_v2 as P2
from cloud_autopsy.worker import isolation as ISO
from cloud_autopsy.worker import runtime as RT
from cloud_autopsy.worker.adapters.k8s_adapter import requests as RQ

F = T.F
DEV = {"allow_unsupported_platform": True}
ISO_REPORT = ISO.check()


def code(fn, *args, **kwargs):
    try:
        fn(*args, **kwargs)
    except E.PlatformError as exc:
        return exc.code
    return None


class EntryPointTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rt = RT.AdapterRuntime(**DEV)

    def test_entry_points_are_fixed_and_name_only_recorded_fixtures(self):
        k8s = {n: e for n, e in RT.APPROVED_ENTRY_POINTS.items() if e.adapter_id == "k8s-core"}
        self.assertEqual(set(k8s), {"k8s-core-fixture-" + f.replace("_", "-") for f in RT.K8S_FIXTURES})
        for e in k8s.values():
            self.assertEqual(os.path.basename(e.script), "k8s_core_adapter.py")
            self.assertEqual(e.args[0], "fixture")
            self.assertIn(e.args[1], RT.K8S_FIXTURES)
        self.assertEqual(sorted(RT.K8S_FIXTURES), sorted(p.stem for p in (T.REPO / "src" / "cloud_autopsy" / "worker" /
                                                                          "adapters" / "k8s_adapter" / "fixtures").glob("*.json")))

    def test_child_process_result_is_validated_with_protocol_02(self):
        j = T.job(list(T.NAMESPACED_TYPES), subs=("team-a", "team-b"))
        report = self.rt.run("k8s-core-fixture-core-inventory", j, T.REGISTRY, T.binding(), T.PROFILE)
        self.assertIsNone(report.failure, report.rejection_code)
        self.assertEqual(report.result.status, "complete")
        self.assertEqual(len(report.result.resources), 30)
        self.assertGreater(len(report.result.relationships), 30)

    def test_wrong_fixture_for_the_job_is_a_typed_gap_not_a_crash(self):
        j = T.job([T.HPA], subs=("team-b",))
        report = self.rt.run("k8s-core-fixture-throttled", j, T.REGISTRY, T.binding(), T.PROFILE)
        self.assertIsNone(report.failure)
        self.assertEqual(report.result.gaps, ((T.HPA, "team-b", "resource_type_unsupported"),))

    def test_entry_point_for_another_adapter_is_refused(self):
        j = T.job([T.POD])
        with self.assertRaises(RT.RuntimeConfigError) as cm:
            self.rt.run("synthetic-k8s", j, T.REGISTRY, T.binding(), T.PROFILE)
        self.assertEqual(cm.exception.code, "entry_point_mismatch")

    def test_legacy_synthetic_entry_points_unchanged(self):
        self.assertEqual(RT.APPROVED_ENTRY_POINTS["synthetic-k8s"].args, ("ok",))
        self.assertEqual(sum(1 for e in RT.APPROVED_ENTRY_POINTS.values() if e.adapter_id == "synthetic-k8s"), 16)

    @unittest.skipUnless(ISO_REPORT.get("available"),
                         f"isolation prerequisites missing on this host: {ISO_REPORT.get('missing')} (NOT verified here)")
    def test_runs_unchanged_under_the_isolation_prototype(self):
        rt = RT.AdapterRuntime(isolation=ISO.DEFAULT_POLICY)
        j = T.job([T.POD, T.SVC], subs=("team-a",), mode="watch", window=5000)
        report = rt.run("k8s-core-fixture-watch-changes", j, T.REGISTRY, T.binding(), T.PROFILE)
        self.assertIsNone(report.failure, report.rejection_code)
        self.assertTrue(report.result.changes)


class SecurityTests(unittest.TestCase):
    def test_tenant_substitution_in_job_and_result(self):
        j = T.job([T.POD])
        doc, _ = T.acquire(F.load("core_inventory"), j)
        self.assertEqual(code(P2.validate_result, doc, j, T.REGISTRY, T.binding(tenant=T.OTHER_TENANT), T.PROFILE),
                         E.RESULT_JOB_MISMATCH)
        forged = dict(j.document, tenant_id=T.OTHER_TENANT)
        self.assertEqual(code(P2.decode_job, forged, T.MANIFEST, T.REGISTRY, T.binding()), E.JOB_NOT_AUTHORIZED)

    def test_cluster_identity_comes_only_from_the_binding(self):
        j = T.job([T.POD])
        doc, _ = T.acquire(F.load("core_inventory"), j)
        bad = T.clone(doc)
        bad["resources"][0]["native"]["metadata"]["clusterName"] = "prod"
        self.assertEqual(code(T.validate, bad, j), E.RESULT_FIELD_NOT_ALLOWED)
        res = T.validate(doc, j)
        self.assertTrue(all(T.CLUSTER[0] in r.identity.car for r in res.resources))

    def test_malformed_native_data(self):
        j = T.job([T.POD])
        doc, _ = T.acquire(F.load("core_inventory"), j)
        for mutate, expected in ((lambda n: n["metadata"].pop("uid"), E.RESULT_INVALID),
                                 (lambda n: n["metadata"].__setitem__("uid", 5.5), E.RESULT_FIELD_NOT_ALLOWED),
                                 (lambda n: n["metadata"].__setitem__("labels", {"a": ["x"]}), E.RESULT_FIELD_NOT_ALLOWED),
                                 (lambda n: n["status"].__setitem__("phase", {"nested": 1}), E.RESULT_FIELD_NOT_ALLOWED)):
            bad = T.clone(doc)
            mutate(bad["resources"][0]["native"])
            with self.subTest(expected=expected):
                self.assertEqual(code(T.validate, bad, j), expected)

    def test_malformed_api_responses_never_crash_the_adapter(self):
        bodies = ["", "null", "[]", '{"items": 5}', '{"apiVersion":"v1","kind":"PodList","metadata":{},"items":[]}',
                  '{"apiVersion":"v1","kind":"PodList","metadata":{"resourceVersion":"1"},"items":[{"metadata":5}]}',
                  "{" * 5000, '{"apiVersion":"v1","kind":"PodList","metadata":{"resourceVersion":"1"},'
                                '"items":[{"metadata":{"uid":"u","namespace":"team-a"},"kind":"Secret"}]}']
        j = T.job([T.POD])
        for body in bodies:
            with self.subTest(body=body[:40]):
                b = F.Builder("m", "malformed").add(F.list_key(T.POD, "team-a"), {"status": 200, "raw": body})
                doc, _ = T.acquire(b.build(), j)
                res = T.validate(doc, j)
                self.assertEqual(res.status, "failed")
                self.assertEqual(res.gaps[0][2], "invalid_response")

    def test_oversized_response(self):
        b = F.Builder("o", "oversize").add(F.list_key(T.POD, "team-a"), {
            "status": 200, "pad": 1_100_000,
            "body": {"apiVersion": "v1", "kind": "PodList", "metadata": {"resourceVersion": "1"}, "items": []}})
        j = T.job([T.POD])
        doc, _ = T.acquire(b.build(), j)
        self.assertEqual(T.validate(doc, j).gaps, ((T.POD, "team-a", "limit_reached"),))

    def test_oversized_result_bytes_are_refused_by_the_platform(self):
        j = T.job([T.POD], limits={"max_resources": 5000, "max_output_bytes": 1000, "max_runtime_ms": 60000})
        data = json.dumps(dict(P2.failed_result(j, "timeout"), padding="x" * 2000)).encode()
        self.assertEqual(code(P2.decode_result, data, j, T.REGISTRY, T.binding(), T.PROFILE), E.RESULT_LIMIT_EXCEEDED)

    def test_unauthorized_types_and_operations(self):
        a = RQ.Authorizer(T.job([T.POD]).document)
        for op in ("k8s.list_secrets", "k8s.list_configmaps", "k8s.list_services", "k8s.watch_pods",
                   "k8s.list_customresourcedefinitions", "k8s.get_pods", "k8s.delete_pods"):
            with self.assertRaises(RQ.RequestRefused):
                RQ.list_path(a, op, "team-a", 10)
        j = T.job([T.POD])
        doc, _ = T.acquire(F.load("core_inventory"), j)
        bad = T.clone(doc)
        bad["resources"].append({"type": "k8s.core.secret", "operation": "k8s.list_secrets",
                                 "native": {"metadata": {"uid": "s", "namespace": "team-a"}}})
        self.assertEqual(code(T.validate, bad, j), E.RESULT_OUT_OF_SCOPE)

    def test_unsupported_protocol_and_registry_versions(self):
        j = T.job([T.POD])
        doc, _ = T.acquire(F.load("core_inventory"), j)
        self.assertEqual(code(T.validate, dict(doc, contract_version="ca-adapter-protocol/0.3"), j),
                         E.PROTOCOL_VERSION_MISMATCH)
        self.assertEqual(code(P1.validate_result, dict(doc), j, T.REGISTRY, T.binding()), E.PROTOCOL_VERSION_MISMATCH)

    def test_canaries_never_reach_results(self):
        pod = T.team()[T.POD][0]
        pod["metadata"]["annotations"] = {"a": "CANARY-ANNOTATION"}
        pod["spec"]["containers"] = [{"name": "c", "env": [{"name": "PASSWORD", "value": "CANARY-ENV"}],
                                      "args": ["--token=CANARY-ARG"]}]
        pod["spec"]["imagePullSecrets"] = [{"name": "CANARY-PULL"}]
        svc = T.team()[T.SVC][0]
        svc["spec"]["clusterIP"] = "10.96.0.10"
        svc["status"] = {"loadBalancer": {"ingress": [{"ip": "203.0.113.7"}]}}
        ing = T.team()[T.ING][0]
        ing["spec"]["tls"] = [{"secretName": "CANARY-TLS-SECRET", "hosts": ["x"]}]
        b = F.Builder("c", "canaries").list(T.POD, "team-a", [pod], "1").list(T.SVC, "team-a", [svc], "1")
        b.list(T.ING, "team-a", [ing], "1")
        j = T.job([T.POD, T.SVC, T.ING])
        doc, _ = T.acquire(b.build(), j)
        text = json.dumps(doc)
        for canary in ("CANARY", "10.96.0.10", "203.0.113.7", "PASSWORD"):
            self.assertNotIn(canary, text)
        T.validate(doc, j)

    def test_relist_loop_and_runtime_are_bounded(self):
        b = F.Builder("x", "every page restarts")
        for _ in range(10):
            b.list(T.POD, "team-a", [T.team()[T.POD][0]] * 2, None, page_size=1, page_rvs=["1", "2"])
        doc, tr = T.acquire(b.build(), T.job([T.POD]))
        self.assertLessEqual(len(tr.requests), 2 * (T.C.Limits().max_list_restarts + 1))

    def test_no_kubeconfig_or_cluster_credentials_are_read(self):
        src = "\n".join(p.read_text(encoding="utf-8") for p in
                        (T.REPO / "src" / "cloud_autopsy" / "worker" / "adapters" / "k8s_adapter").glob("*.py"))
        src += (T.REPO / "src" / "cloud_autopsy" / "app" / "k8s_agent.py").read_text(encoding="utf-8")
        for needle in ("kubeconfig", ".kube", "KUBECONFIG", "/var/run/secrets", "os.environ", "getenv"):
            self.assertNotIn(needle, src)


if __name__ == "__main__":
    unittest.main()
