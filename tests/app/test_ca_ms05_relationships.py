"""CA-MS-05 P4 (C3): normalized Kubernetes relationships. Edge records only; no graph storage (CA-MS-08).

Every edge carries its basis (declared, observed, inferred), scope and evidence field. Nothing is invented:
a missing target stays an unresolved reference by name; a selector match is labelled inferred and is not
evidence of connectivity; the platform re-derives every edge and rejects any it does not derive itself.
"""

import unittest

import ca_ms05_support as T
from cloud_autopsy.core import errors as E
from cloud_autopsy.worker.adapters.k8s_adapter import relationships as RL

F = T.F


def code(fn, *args):
    try:
        fn(*args)
    except E.PlatformError as exc:
        return exc.code
    return None


def inventory():
    j = T.job(list(T.NAMESPACED_TYPES), subs=("team-a", "team-b"))
    doc, _ = T.acquire(T.scenario("core_inventory"), j)
    return j, doc


def edge_set(res):
    return {(e.name, e.source.car.rsplit(":", 1)[1], e.target.car.rsplit(":", 1)[1] if e.target else None,
             e.target_name, e.basis) for e in res.relationships}


class DerivationTests(unittest.TestCase):
    def test_every_required_relationship_in_one_namespace(self):
        j, doc = inventory()
        res = T.validate(doc, j)
        edges = {e for e in edge_set(res) if "team-a" in e[1]}
        u = lambda k, n: f"uid-{k}-team-a-{n}"  # noqa: E731
        expected = {
            ("owned_by_replicaset", u("pod", "web-6d4f-a"), u("replicaset", "web-6d4f"), "web-6d4f", "declared"),
            ("owned_by_deployment", u("replicaset", "web-6d4f"), u("deployment", "web"), "web", "declared"),
            ("owned_by_statefulset", u("pod", "db-0"), u("statefulset", "db"), "db", "declared"),
            ("owned_by_daemonset", u("pod", "agent-x"), u("daemonset", "agent"), "agent", "declared"),
            ("owned_by_job", u("pod", "nightly-q"), u("job", "nightly"), "nightly", "declared"),
            ("runs_on", u("pod", "web-6d4f-a"), None, "node-1", "observed"),  # nodes not in a namespaced job
            ("selects_pods", u("service", "web"), u("pod", "web-6d4f-a"), "web-6d4f-a", "inferred"),
            ("selects_pods", u("service", "web"), u("pod", "web-6d4f-b"), "web-6d4f-b", "inferred"),
            ("routes_to_service", u("ingress", "web"), u("service", "web"), "web", "declared"),
            ("scales_deployment", u("horizontalpodautoscaler", "web"), u("deployment", "web"), "web", "declared"),
            ("mounts_claim", u("pod", "web-6d4f-a"), u("persistentvolumeclaim", "cache"), "cache", "declared"),
            ("mounts_claim", u("pod", "db-0"), u("persistentvolumeclaim", "data-db-0"), "data-db-0", "declared"),
            ("template_claim", u("deployment", "web"), u("persistentvolumeclaim", "cache"), "cache", "declared"),
        }
        self.assertLessEqual(expected, edges)
        # no edge crosses a namespace
        for e in res.relationships:
            if e.target is not None and e.target_type != T.NODE:
                self.assertEqual(e.source.car.split(":")[3], e.target.car.split(":")[3])

    def test_selector_match_is_inferred_and_labelled(self):
        for name, target, basis, evidence in RL.RULES[T.SVC]:
            self.assertEqual((basis, evidence), ("inferred", "spec.selector"))
        self.assertFalse(RL.selector_matches({}, {"app": "web"}))  # an empty selector selects nothing here
        self.assertFalse(RL.selector_matches({"app": "web", "tier": "x"}, {"app": "web"}))
        self.assertTrue(RL.selector_matches({"app": "web"}, {"app": "web", "x": "y"}))

    def test_missing_target_is_unresolved_not_invented(self):
        pod = F.obj(T.POD, "lonely", "team-a", "u-lonely", "1", spec={"nodeName": "node-9", "volumes": [
            {"name": "v", "persistentVolumeClaim": {"claimName": "ghost"}}]}, status={})
        edges = RL.derive([(T.POD, T.S.project(T.POD, pod))])
        self.assertEqual({(e["name"], e["target"]["uid"], e["target"]["name"]) for e in edges},
                         {("runs_on", None, "node-9"), ("mounts_claim", None, "ghost")})

    def test_ambiguous_name_is_not_resolved(self):
        a = F.obj(T.SVC, "web", "team-a", "u-s1", "1", spec={"selector": {}})
        ing = F.obj(T.ING, "i", "team-a", "u-i", "1", spec={"rules": [{"http": {"paths": [
            {"backend": {"service": {"name": "web"}}}]}}]})
        objs = [(T.SVC, T.S.project(T.SVC, a)), (T.SVC, T.S.project(T.SVC, dict(a, metadata=dict(
            a["metadata"], uid="u-s2")))), (T.ING, T.S.project(T.ING, ing))]
        [edge] = RL.derive(objs)
        self.assertEqual((edge["target"]["uid"], edge["target"]["name"]), (None, "web"))

    def test_hpa_targets_and_unknown_kinds(self):
        hpa = lambda kind, api="apps/v1": F.obj(T.HPA, "h", "team-a", "u-h", "1", spec={  # noqa: E731
            "scaleTargetRef": {"apiVersion": api, "kind": kind, "name": "x"}})
        for kind, rel in (("Deployment", "scales_deployment"), ("StatefulSet", "scales_statefulset"),
                          ("ReplicaSet", "scales_replicaset")):
            [edge] = RL.derive([(T.HPA, T.S.project(T.HPA, hpa(kind)))])
            self.assertEqual(edge["name"], rel)
        self.assertEqual(RL.derive([(T.HPA, T.S.project(T.HPA, hpa("Rollout", "argoproj.io/v1alpha1")))]), [])

    def test_owner_reference_without_uid_or_of_unknown_kind_is_ignored(self):
        pod = F.obj(T.POD, "p", "team-a", "u-p", "1", owners=[
            {"apiVersion": "apps/v1", "kind": "ReplicaSet", "name": "rs"},
            {"apiVersion": "example.com/v1", "kind": "Custom", "name": "c", "uid": "u-c"}], spec={}, status={})
        self.assertEqual(RL.derive([(T.POD, T.S.project(T.POD, pod))]), [])

    def test_statefulset_claim_templates_produce_no_edge(self):
        sts = T.team()[T.STS][0]
        self.assertEqual(RL.derive([(T.STS, T.S.project(T.STS, sts))]), [])


class PlatformVerificationTests(unittest.TestCase):
    def test_invented_edge_is_rejected(self):
        j, doc = inventory()
        bad = T.clone(doc)
        edge = T.clone(next(e for e in bad["relationships"] if e["name"] == "routes_to_service"))
        edge["target"]["name"] = "other"
        edge["target"]["uid"] = None
        bad["relationships"].append(edge)
        self.assertEqual(code(T.validate, bad, j), E.RELATIONSHIP_REJECTED)

    def test_basis_upgrade_is_rejected(self):
        j, doc = inventory()
        bad = T.clone(doc)
        for e in bad["relationships"]:
            if e["basis"] == "inferred":
                e["basis"] = "declared"  # a selector match may not pose as a declaration
                break
        self.assertEqual(code(T.validate, bad, j), E.RELATIONSHIP_REJECTED)

    def test_cross_namespace_and_out_of_job_targets_are_rejected(self):
        j, doc = inventory()
        bad = T.clone(doc)
        e = next(e for e in bad["relationships"] if e["name"] == "routes_to_service" and "team-a" in e["source"]["uid"])
        e["target"]["namespace"] = "team-b"
        self.assertEqual(code(T.validate, bad, j), E.RELATIONSHIP_REJECTED)
        ja = T.job(list(T.NAMESPACED_TYPES), subs=("team-a",))
        doc_a, _ = T.acquire(T.scenario("core_inventory"), ja)
        bad = T.clone(doc_a)
        bad["relationships"][0]["source"]["uid"] = "uid-pod-team-b-web-6d4f-a"  # not a resource of this result
        self.assertEqual(code(T.validate, bad, ja), E.RELATIONSHIP_REJECTED)

    def test_undeclared_relationship_and_cluster_target_namespace(self):
        j, doc = inventory()
        bad = T.clone(doc)
        bad["relationships"][0]["name"] = "connects_to"
        self.assertEqual(code(T.validate, bad, j), E.RELATIONSHIP_REJECTED)
        bad = T.clone(doc)
        e = next(e for e in bad["relationships"] if e["name"] == "runs_on")
        e["target"]["namespace"] = "team-a"
        self.assertEqual(code(T.validate, bad, j), E.RELATIONSHIP_REJECTED)

    def test_duplicate_edge_is_rejected(self):
        j, doc = inventory()
        bad = T.clone(doc)
        bad["relationships"].append(T.clone(bad["relationships"][0]))
        self.assertEqual(code(T.validate, bad, j), E.RELATIONSHIP_REJECTED)

    def test_edges_carry_trusted_identities(self):
        j, doc = inventory()
        res = T.validate(doc, j)
        for e in res.relationships:
            self.assertTrue(e.source.car.startswith(f"car:k8s:fixture-synthetic:{T.CLUSTER[0]}/"))
            if e.target is not None:
                self.assertEqual(e.target.tenant_id, T.TENANT)


if __name__ == "__main__":
    unittest.main()
