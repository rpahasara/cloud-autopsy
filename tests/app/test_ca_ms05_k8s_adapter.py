"""CA-MS-05 P2/P5 (ING-005): resource discovery per type, request allowlist, projection and RBAC templates.

Recorded synthetic fixtures and mocks only; no cluster, managed service or kubeconfig is contacted.
"""

import json
import subprocess
import sys
import unittest

import ca_ms05_support as T
from cloud_autopsy.worker.adapters.k8s_adapter import permissions as PERM
from cloud_autopsy.worker.adapters.k8s_adapter import relationships as RL
from cloud_autopsy.worker.adapters.k8s_adapter import requests as RQ

F, S, A, C = T.F, T.S, T.A, T.C


class TypeSpecTests(unittest.TestCase):
    EXPECTED = {  # type: (apiVersion, kind, namespaced)
        T.POD: ("v1", "Pod", True), T.NODE: ("v1", "Node", False), T.SVC: ("v1", "Service", True),
        T.PVC: ("v1", "PersistentVolumeClaim", True), T.DEP: ("apps/v1", "Deployment", True),
        T.RS: ("apps/v1", "ReplicaSet", True), T.STS: ("apps/v1", "StatefulSet", True),
        T.DS: ("apps/v1", "DaemonSet", True), T.JOB: ("batch/v1", "Job", True),
        T.ING: ("networking.k8s.io/v1", "Ingress", True),
        T.HPA: ("autoscaling/v2", "HorizontalPodAutoscaler", True),
    }

    def test_exact_type_table(self):
        self.assertEqual({t: (s.api_version, s.kind, s.namespaced) for t, s in S.SPECS.items()}, self.EXPECTED)
        for t, s in S.SPECS.items():
            self.assertTrue(s.watch)
            self.assertGreater(s.max_items, 0)
            self.assertIn(t, S.SCHEMAS)
            entry = T.REGISTRY.entry(t)
            self.assertEqual(set(entry.operations), {s.list_operation, s.watch_operation})
            self.assertEqual({(n, tgt) for n, tgt, _ in entry.relationships},
                             {(n, tgt) for n, tgt, _b, _e in RL.RULES.get(t, ())})

    def test_describe_table_for_docs(self):
        rows = T.KP.describe()
        self.assertEqual(len(rows), 11)
        self.assertEqual([r["type"] for r in rows if r["scope"] == "cluster"], [T.NODE])


class RequestAllowlistTests(unittest.TestCase):
    def authz(self, types=(T.POD,), subs=("team-a",), scope="namespaced", ops=None):
        return RQ.Authorizer({"resource_types": list(types), "operations": ops or T.ops_for(types, "watch"),
                              "sub_scopes": list(subs), "acquisition_scope": scope})

    def test_paths(self):
        a = self.authz((T.POD, T.ING, T.HPA))
        self.assertEqual(RQ.list_path(a, "k8s.list_pods", "team-a", 100), "/api/v1/namespaces/team-a/pods?limit=100")
        self.assertEqual(RQ.list_path(a, "k8s.list_ingresses", "team-a", 5, "tok/1+x"),
                         "/apis/networking.k8s.io/v1/namespaces/team-a/ingresses?limit=5&continue=tok%2F1%2Bx")
        self.assertEqual(RQ.watch_path(a, "k8s.watch_horizontalpodautoscalers", "team-a", "77", 30),
                         "/apis/autoscaling/v2/namespaces/team-a/horizontalpodautoscalers?watch=1&resourceVersion=77"
                         "&allowWatchBookmarks=true&timeoutSeconds=30")
        n = self.authz((T.NODE,), subs=(), scope="cluster")
        self.assertEqual(RQ.list_path(n, "k8s.list_nodes", None, 50), "/api/v1/nodes?limit=50")

    def test_authorization_precedes_construction(self):
        a = self.authz()
        refusals = {
            ("k8s.list_secrets", "team-a"): "operation_not_allowlisted",
            ("k8s.list_configmaps", "team-a"): "operation_not_allowlisted",
            ("k8s.exec_pods", "team-a"): "operation_not_allowlisted",
            ("k8s.list_services", "team-a"): "operation_not_in_job",
            ("k8s.list_pods", "team-b"): "namespace_not_in_job",
            ("k8s.list_pods", "../kube-system"): "namespace_invalid",
            ("k8s.list_pods", None): "namespace_invalid",
        }
        for (op, ns), expected in refusals.items():
            with self.subTest(op=op, ns=ns):
                with self.assertRaises(RQ.RequestRefused) as cm:
                    RQ.list_path(a, op, ns, 10)
                self.assertEqual(cm.exception.code, expected)
        n = self.authz((T.NODE,), subs=(), scope="namespaced", ops=["k8s.list_nodes"])
        with self.assertRaises(RQ.RequestRefused) as cm:
            RQ.list_path(n, "k8s.list_nodes", None, 10)
        self.assertEqual(cm.exception.code, "cluster_scope_not_authorized")
        for bad in (0, 501, True, "5"):
            with self.assertRaises(RQ.RequestRefused):
                RQ.list_path(a, "k8s.list_pods", "team-a", bad)
        for rv in ("", "1 2", "a" * 129, "1&watch=0", None):
            with self.assertRaises(RQ.RequestRefused):
                RQ.watch_path(a, "k8s.watch_pods", "team-a", rv, 10)
        with self.assertRaises(RQ.RequestRefused):
            RQ.list_path(a, "k8s.list_pods", "team-a", 10, "tok\nX-Inject: 1")

    def test_no_forbidden_path_shape_exists(self):
        shapes = RQ.all_path_shapes()
        self.assertEqual(len(shapes), 22)
        for op, path in shapes:
            segments = path.split("?", 1)[0].strip("/").split("/")
            self.assertFalse(set(segments) & set(RQ.FORBIDDEN_SEGMENTS), path)
            self.assertTrue(path.startswith(("/api/v1/", "/apis/")))
            self.assertRegex(op, r"^k8s\.(list|watch)_[a-z]+$")

    def test_adapter_requests_only_allowlisted_paths(self):
        j = T.job(list(T.NAMESPACED_TYPES), subs=("team-a", "team-b"))
        _doc, tr = T.acquire(T.scenario("core_inventory"), j)
        bases = {F._base(spec, ns) for spec in S.SPECS.values() if spec.namespaced for ns in ("team-a", "team-b")}
        for path in tr.requests:
            base, _, query = path.partition("?")
            self.assertIn(base, bases)
            self.assertRegex(query, r"^limit=100(&continue=[A-Za-z0-9._%-]+)?$")
            self.assertNotIn("secret", path)
            self.assertNotIn("configmap", path)


class DiscoveryTests(unittest.TestCase):
    def test_c1_every_namespaced_type_with_pagination(self):
        j = T.job(list(T.NAMESPACED_TYPES), subs=("team-a", "team-b"))
        doc, tr = T.acquire(T.scenario("core_inventory"), j)
        res = T.validate(doc, j)
        self.assertEqual(res.status, "complete")
        counts = {}
        for r in res.resources:
            counts[r.type_key] = counts.get(r.type_key, 0) + 1
        self.assertEqual(counts, {T.DEP: 2, T.RS: 2, T.STS: 2, T.DS: 2, T.JOB: 2, T.POD: 10, T.SVC: 2, T.ING: 2,
                                  T.HPA: 2, T.PVC: 4})
        self.assertEqual({(t, s, b) for t, s, b in res.coverage},
                         {(t, ns, "full_scan") for t in T.NAMESPACED_TYPES for ns in ("team-a", "team-b")})
        self.assertEqual(sum(1 for p in tr.requests if "/pods?" in p), 6)  # 3 pages per namespace

    def test_c1_nodes_need_explicit_cluster_scope(self):
        j = T.job([T.NODE], subs=(), scope="cluster", grant=T.grant())
        doc, tr = T.acquire(T.scenario("cluster_nodes"), j)
        res = T.validate(doc, j)
        self.assertEqual((res.status, len(res.resources)), ("complete", 2))
        self.assertEqual(tr.requests, ["/api/v1/nodes?limit=100"])
        self.assertTrue(all(":" + T.CLUSTER[0] + ":" in r.identity.car for r in res.resources))

    def outcome(self, response, type_key=T.ING):
        b = F.Builder("probe", "probe")
        if response is not None:
            b.add(F.list_key(type_key, "team-a"), response)
        j = T.job([type_key])
        doc, _ = T.acquire(b.build(), j)
        return T.validate(doc, j)

    def test_unavailable_unsupported_denied_and_empty_are_distinct(self):
        empty = self.outcome({"status": 200, "body": {"apiVersion": "networking.k8s.io/v1", "kind": "IngressList",
                                                      "metadata": {"resourceVersion": "5"}, "items": []}})
        self.assertEqual((empty.status, empty.coverage, empty.gaps), ("complete", ((T.ING, "team-a", "full_scan"),), ()))
        cases = {"resource_type_unsupported": None,  # unscripted path: the API server answers 404
                 "permission_denied": {"status": 403, "body": {"kind": "Status", "code": 403}},
                 "api_unavailable": {"status": 503, "body": {}},
                 "timeout": {"fail": "timeout"}}
        for reason, response in cases.items():
            with self.subTest(reason=reason):
                res = self.outcome(response)
                self.assertEqual((res.status, res.gaps), ("failed", ((T.ING, "team-a", reason),)))
                self.assertEqual(res.resources, ())

    def test_unsupported_api_version_is_not_an_empty_inventory(self):
        res = self.outcome({"status": 200, "body": {"apiVersion": "networking.k8s.io/v1beta1", "kind": "IngressList",
                                                    "metadata": {"resourceVersion": "5"}, "items": []}})
        self.assertEqual(res.gaps, ((T.ING, "team-a", "resource_type_unsupported"),))
        res = self.outcome({"status": 200, "body": {"apiVersion": "autoscaling/v1", "kind": "HorizontalPodAutoscalerList",
                                                    "metadata": {"resourceVersion": "5"}, "items": []}}, T.HPA)
        self.assertEqual(res.gaps, ((T.HPA, "team-a", "resource_type_unsupported"),))

    def test_projection_drops_sensitive_and_unknown_fields(self):
        pod = T.team()[T.POD][0]
        pod["metadata"]["annotations"] = {"kubectl.kubernetes.io/last-applied-configuration": "CA-CANARY-ANN"}
        pod["metadata"]["managedFields"] = [{"manager": "CA-CANARY-MGR", "operation": "Update"}]
        pod["spec"]["containers"] = [{"name": "app", "image": "CA-CANARY-IMG",
                                      "env": [{"name": "TOKEN", "value": "CA-CANARY-ENV"}],
                                      "envFrom": [{"secretRef": {"name": "CA-CANARY-SECRETREF"}}]}]
        pod["spec"]["serviceAccountName"] = "CA-CANARY-SA"
        pod["status"]["podIP"] = "10.1.2.3"
        pod["status"]["message"] = "CA-CANARY-MSG"
        b = F.Builder("sens", "sensitive").list(T.POD, "team-a", [pod], "9")
        j = T.job([T.POD])
        doc, _ = T.acquire(b.build(), j)
        text = json.dumps(doc)
        self.assertNotIn("CA-CANARY", text)
        self.assertNotIn("10.1.2.3", text)
        self.assertGreater(doc["diagnostics"]["fields_dropped"], 0)
        res = T.validate(doc, j)
        self.assertEqual(res.status, "complete")
        self.assertEqual(res.resources[0].attributes["phase"], "Running")

    def test_malformed_labels_are_dropped_not_passed(self):
        pod = T.team()[T.POD][0]
        pod["metadata"]["labels"] = {"ok": "yes", "bad key!": "x", "v": "x" * 64, "n": 5}
        b = F.Builder("lbl", "labels").list(T.POD, "team-a", [pod], "9")
        j = T.job([T.POD])
        doc, _ = T.acquire(b.build(), j)
        self.assertEqual(doc["resources"][0]["native"]["metadata"]["labels"], {"ok": "yes"})
        T.validate(doc, j)

    def test_item_limits_and_job_resource_limit(self):
        pods = [F.obj(T.POD, f"p{i}", "team-a", f"uid-p{i}", "5", spec={}, status={}) for i in range(12)]
        b = F.Builder("many", "many").list(T.POD, "team-a", pods, "5")
        j = T.job([T.POD], limits={"max_resources": 10, "max_output_bytes": 1048576, "max_runtime_ms": 60000})
        doc, _ = T.acquire(b.build(), j)
        res = T.validate(doc, j)
        self.assertEqual((res.status, res.gaps), ("failed", ((T.POD, "team-a", "limit_reached"),)))

    def test_output_limit_degrades_to_typed_gap(self):
        j = T.job(list(T.NAMESPACED_TYPES), subs=("team-a", "team-b"),
                  limits={"max_resources": 5000, "max_output_bytes": 2000, "max_runtime_ms": 60000})
        doc, _ = T.acquire(T.scenario("core_inventory"), j)
        res = T.validate(doc, j)
        self.assertEqual(res.status, "failed")
        self.assertIn((None, None, "limit_reached"), res.gaps)


class PermissionTemplateTests(unittest.TestCase):
    def test_templates_are_exact_and_least_privilege(self):
        ns = PERM.namespaced("team-a")
        self.assertEqual(ns["kind"], "Role")
        granted = {(g, r, v) for rule in ns["rules"] for g in rule["apiGroups"] for r in rule["resources"]
                   for v in rule["verbs"]}
        expected = {(s.group, s.plural, v) for s in S.SPECS.values() if s.namespaced for v in ("list", "watch")}
        self.assertEqual(granted, expected)
        cl = PERM.cluster()
        self.assertEqual(cl["rules"], [{"apiGroups": [""], "resources": ["nodes"], "verbs": ["list", "watch"]}])
        self.assertEqual(PERM.logs("team-a")["rules"][0]["resources"], ["pods/log"])
        cm = PERM.projection_configmaps("team-a", ["ca-limits"])
        self.assertEqual(cm["rules"][0]["resourceNames"], ["ca-limits"])
        with self.assertRaises(ValueError):
            PERM.projection_configmaps("team-a", [])
        for t in (ns, cl, PERM.logs("team-a"), cm):
            self.assertEqual(PERM.check_template(t), [])

    def test_check_template_rejects_every_excluded_grant(self):
        bad_rules = [
            {"apiGroups": [""], "resources": ["secrets"], "verbs": ["list"]},
            {"apiGroups": [""], "resources": ["configmaps"], "verbs": ["list"]},
            {"apiGroups": [""], "resources": ["pods/exec"], "verbs": ["get"]},
            {"apiGroups": [""], "resources": ["pods/attach"], "verbs": ["get"]},
            {"apiGroups": [""], "resources": ["pods/portforward"], "verbs": ["get"]},
            {"apiGroups": [""], "resources": ["services/proxy"], "verbs": ["get"]},
            {"apiGroups": [""], "resources": ["pods"], "verbs": ["create"]},
            {"apiGroups": [""], "resources": ["pods"], "verbs": ["delete"]},
            {"apiGroups": [""], "resources": ["serviceaccounts/token"], "verbs": ["get"]},
            {"apiGroups": ["rbac.authorization.k8s.io"], "resources": ["rolebindings"], "verbs": ["list"]},
            {"apiGroups": [""], "resources": ["users"], "verbs": ["impersonate"]},
            {"apiGroups": ["*"], "resources": ["*"], "verbs": ["list"]},
            {"nonResourceURLs": ["/metrics"], "verbs": ["get"]},
        ]
        for rule in bad_rules:
            with self.subTest(rule=rule):
                self.assertNotEqual(PERM.check_template({"kind": "Role", "rules": [rule]}), [])

    def test_kind_rbac_templates_unchanged_and_separate(self):
        legacy = (T.REPO / "deploy" / "kind" / "rbac.yaml").read_text(encoding="utf-8")
        self.assertNotIn("ca-k8s-core", legacy)  # the historical kind RBAC is not modified by CA-MS-05
        templates = {"namespaced.yaml": PERM.namespaced("ca-ms05-a"), "cluster.yaml": PERM.cluster()}
        for name, template in templates.items():
            text = (T.REPO / "deploy" / "kind" / "ca-ms-05" / name).read_text(encoding="utf-8")
            body = "\n".join(line for line in text.splitlines() if not line.lstrip().startswith("#"))
            for word in ("secrets", "configmaps", "create", "delete", "patch", "update", "impersonate", "exec",
                         "nonResourceURLs", "*"):
                self.assertNotIn(word, body)
            resources = {r.strip() for line in body.splitlines() if "resources: [" in line
                         for r in line.split("[", 1)[1].rstrip("]").split(",")}
            self.assertEqual(resources, {r for rule in template["rules"] for r in rule["resources"]})
            self.assertEqual({line.strip() for line in body.splitlines() if "verbs:" in line}, {"verbs: [list, watch]"})


class FixtureTests(unittest.TestCase):
    def test_checked_in_fixtures_match_their_definitions(self):
        out = subprocess.run([sys.executable, "-I", str(T.REPO / "tools" / "k8s_fixtures.py"), "--check"],
                             capture_output=True, text=True)
        self.assertEqual(out.returncode, 0, out.stdout)

    def test_fixture_contract(self):
        for name in ("core_inventory", "cluster_nodes", "watch_changes", "continuity_gap", "permission_denied",
                     "throttled"):
            doc = F.load(name)
            self.assertTrue(doc["synthetic"])
            self.assertEqual(doc["fixture_id"], name)
        for bad in ("../x", "Core", "a/b", ""):
            with self.assertRaises(ValueError):
                F.load(bad)


if __name__ == "__main__":
    unittest.main()
