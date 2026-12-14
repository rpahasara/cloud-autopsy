"""Generate or check the recorded synthetic Kubernetes fixtures of the CA-MS-05 adapter. Synthetic only.

    python -I tools/k8s_fixtures.py           # write src/cloud_autopsy/worker/adapters/k8s_adapter/fixtures/*.json
    python -I tools/k8s_fixtures.py --check   # exit 1 if a checked-in fixture differs from its definition

Every name, UID, label and resourceVersion below is invented. Namespaces ``team-a`` and ``team-b`` and nodes
``node-1``/``node-2`` belong to the synthetic partition ``fixture-synthetic``; nothing was recorded from a
real cluster, a managed Kubernetes service or a developer kubeconfig.
"""

import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

from cloud_autopsy.worker.adapters.k8s_adapter import fixtures as F  # noqa: E402

POD, NODE, SVC, PVC = "k8s.core.pod", "k8s.core.node", "k8s.core.service", "k8s.core.persistentVolumeClaim"
DEP, RS, STS, DS = "k8s.apps.deployment", "k8s.apps.replicaSet", "k8s.apps.statefulSet", "k8s.apps.daemonSet"
JOB, ING, HPA = "k8s.batch.job", "k8s.networking.ingress", "k8s.autoscaling.horizontalPodAutoscaler"
NAMESPACED = (DEP, HPA, ING, JOB, PVC, POD, RS, DS, STS, SVC)


def _uid(kind, ns, name):
    return f"uid-{kind}-{ns or 'cluster'}-{name}"


def team(ns, rv):
    """A coherent synthetic workload set in one namespace, as (type, object) pairs."""
    u = lambda k, n: _uid(k, ns, n)  # noqa: E731
    o = lambda t, n, **kw: F.obj(t, n, ns, u(t.rsplit(".", 1)[1].lower(), n), rv, **kw)  # noqa: E731
    sel = {"matchLabels": {"app": "web"}}
    tmpl_claims = {"spec": {"volumes": [{"name": "cache", "persistentVolumeClaim": {"claimName": "cache"}}]}}
    dep = o(DEP, "web", labels={"app": "web"}, spec={"replicas": 2, "selector": sel, "template": tmpl_claims},
            status={"observedGeneration": 1, "replicas": 2, "readyReplicas": 2},
            extra_meta={"generation": 1})
    rs = o(RS, "web-6d4f", labels={"app": "web"}, owners=[F.owner(DEP, "web", dep["metadata"]["uid"])],
           spec={"replicas": 2, "selector": sel}, status={"replicas": 2, "readyReplicas": 2})
    sts = o(STS, "db", labels={"app": "db"}, spec={"replicas": 1, "selector": {"matchLabels": {"app": "db"}},
                                                   "serviceName": "db",
                                                   "volumeClaimTemplates": [{"metadata": {"name": "data"}}]},
            status={"replicas": 1, "readyReplicas": 1})
    ds = o(DS, "agent", labels={"app": "agent"}, spec={"selector": {"matchLabels": {"app": "agent"}}},
           status={"desiredNumberScheduled": 2, "numberReady": 2})
    job = o(JOB, "nightly", labels={"app": "nightly"}, spec={"backoffLimit": 1, "completions": 1},
            status={"succeeded": 1})
    pods = [
        o(POD, "web-6d4f-a", labels={"app": "web"}, owners=[F.owner(RS, "web-6d4f", rs["metadata"]["uid"])],
          spec={"nodeName": "node-1", "volumes": [{"name": "cache", "persistentVolumeClaim": {"claimName": "cache"}}]},
          status={"phase": "Running"}),
        o(POD, "web-6d4f-b", labels={"app": "web"}, owners=[F.owner(RS, "web-6d4f", rs["metadata"]["uid"])],
          spec={"nodeName": "node-2"}, status={"phase": "Running"}),
        o(POD, "db-0", labels={"app": "db"}, owners=[F.owner(STS, "db", sts["metadata"]["uid"])],
          spec={"nodeName": "node-1", "volumes": [{"name": "data", "persistentVolumeClaim": {"claimName": "data-db-0"}}]},
          status={"phase": "Running"}),
        o(POD, "agent-x", labels={"app": "agent"}, owners=[F.owner(DS, "agent", ds["metadata"]["uid"])],
          spec={"nodeName": "node-2"}, status={"phase": "Running"}),
        o(POD, "nightly-q", labels={"app": "nightly"}, owners=[F.owner(JOB, "nightly", job["metadata"]["uid"])],
          spec={"nodeName": "node-1"}, status={"phase": "Succeeded"}),
    ]
    svc = o(SVC, "web", spec={"type": "ClusterIP", "selector": {"app": "web"},
                              "ports": [{"name": "http", "port": 80, "protocol": "TCP", "targetPort": "8080"}]})
    ing = o(ING, "web", spec={"ingressClassName": "synthetic", "rules": [{"host": "web.example.invalid", "http": {
        "paths": [{"path": "/", "pathType": "Prefix", "backend": {"service": {"name": "web",
                                                                               "port": {"number": 80}}}}]}}]})
    hpa = o(HPA, "web", spec={"scaleTargetRef": {"apiVersion": "apps/v1", "kind": "Deployment", "name": "web"},
                              "minReplicas": 2, "maxReplicas": 5}, status={"currentReplicas": 2})
    pvcs = [o(PVC, "cache", spec={"accessModes": ["ReadWriteOnce"], "storageClassName": "standard",
                                  "resources": {"requests": {"storage": "1Gi"}}}, status={"phase": "Bound"}),
            o(PVC, "data-db-0", spec={"accessModes": ["ReadWriteOnce"], "storageClassName": "standard",
                                      "resources": {"requests": {"storage": "5Gi"}}}, status={"phase": "Bound"})]
    out = {DEP: [dep], RS: [rs], STS: [sts], DS: [ds], JOB: [job], POD: pods, SVC: [svc], ING: [ing], HPA: [hpa],
           PVC: pvcs}
    return out


def nodes(rv):
    return [F.obj(NODE, n, None, _uid("node", None, n), rv, labels={"kubernetes.io/hostname": n},
                  spec={"unschedulable": False},
                  status={"nodeInfo": {"kubeletVersion": "v1.37.0", "architecture": "amd64",
                                       "operatingSystem": "linux"},
                          "conditions": [{"type": "Ready", "status": "True"}]}) for n in ("node-1", "node-2")]


def core_inventory():
    b = F.Builder("core_inventory", "Scan of every CA-MS-05 core type in team-a and team-b; pods paginated.")
    for ns, rv in (("team-a", "1000"), ("team-b", "2000")):
        objs = team(ns, rv)
        for t in NAMESPACED:
            b.list(t, ns, objs[t], rv, page_size=2 if t == POD else None)
    return b.build()


def cluster_nodes():
    b = F.Builder("cluster_nodes", "Cluster-scoped Node inventory under an explicit cluster-scope grant.")
    b.list(NODE, None, nodes("500"), "500")
    return b.build()


def watch_changes():
    b = F.Builder("watch_changes", "Pods in team-a: baseline, then added, modified, duplicate, bookmark, "
                                   "deleted, a clean close and a resumed watch; all observed.")
    pods = team("team-a", "1000")[POD]
    b.list(POD, "team-a", pods[:2], "1000")
    new = F.obj(POD, "web-6d4f-c", "team-a", _uid("pod", "team-a", "web-6d4f-c"), "1001", labels={"app": "web"},
                spec={"nodeName": "node-1"}, status={"phase": "Pending"})
    mod = json.loads(json.dumps(new))
    mod["metadata"]["resourceVersion"] = "1002"
    mod["status"]["phase"] = "Running"
    gone = json.loads(json.dumps(pods[1]))
    gone["metadata"]["resourceVersion"] = "1004"
    b.watch(POD, "team-a", "1000", [F.event("ADDED", new), F.event("MODIFIED", mod), F.event("MODIFIED", mod),
                                     F.bookmark(POD, "1003")], end="close")
    b.watch(POD, "team-a", "1003", [F.event("DELETED", gone)], end="idle")
    return b.build()


def continuity_gap():
    b = F.Builder("continuity_gap", "Pods in team-a: the watch expires (410); the relist differs; the "
                                    "differences are inferred, never observed.")
    pods = team("team-a", "1000")[POD]
    b.list(POD, "team-a", pods[:3], "1000")
    b.watch(POD, "team-a", "1000", [F.expired()], end="close")
    after = [json.loads(json.dumps(p)) for p in pods[1:3]]
    after[0]["metadata"]["resourceVersion"] = "1500"
    after[0]["status"]["phase"] = "Failed"
    recreated = F.obj(POD, "web-6d4f-a", "team-a", "uid-pod-team-a-web-6d4f-a-2", "1501", labels={"app": "web"},
                      spec={"nodeName": "node-2"}, status={"phase": "Running"})
    b.list(POD, "team-a", after + [recreated], "1600")
    return b.build()


def permission_denied():
    b = F.Builder("permission_denied", "team-a pods listed then the watch is denied (403) mid-stream; "
                                       "team-a services denied at list time.")
    pods = team("team-a", "1000")[POD]
    b.list(POD, "team-a", pods[:2], "1000")
    b.watch(POD, "team-a", "1000", [{"type": "ERROR", "object": {"kind": "Status", "code": 403}}], end="close")
    b.status(F.list_key(SVC, "team-a"), 403)
    return b.build()


def throttled():
    b = F.Builder("throttled", "team-a deployments answer 429 with Retry-After: 5 three times.")
    for _ in range(3):
        b.status(F.list_key(DEP, "team-a"), 429, headers={"retry-after": "5"})
    return b.build()


def api_unavailable():
    # CA5-GPT-003: a persistent transport failure (the API server answers 503 on every attempt).
    b = F.Builder("api_unavailable", "team-a services answer 503 on every attempt (a persistent failure).")
    for _ in range(3):
        b.status(F.list_key(SVC, "team-a"), 503)
    return b.build()


def throttled_partial():
    # CA5-GPT-003: one scope throttled, another acquired: a partial acquisition with a typed throttled gap.
    b = F.Builder("throttled_partial", "team-a pods listed; team-a deployments answer 429 with Retry-After: 5.")
    b.list(POD, "team-a", team("team-a", "1000")[POD], "1000")
    for _ in range(3):
        b.status(F.list_key(DEP, "team-a"), 429, headers={"retry-after": "5"})
    return b.build()


SCENARIOS = {f.__name__: f for f in (core_inventory, cluster_nodes, watch_changes, continuity_gap,
                                     permission_denied, throttled, api_unavailable, throttled_partial)}


def render(doc):
    return (json.dumps(doc, indent=1, sort_keys=True) + "\n").encode("utf-8")


def main(argv):
    check = argv[1:] == ["--check"]
    if argv[1:] not in ([], ["--check"]):
        print("usage: k8s_fixtures.py [--check]")
        return 2
    bad = 0
    for name, build in sorted(SCENARIOS.items()):
        path = os.path.join(F.FIXTURE_DIR, name + ".json")
        data = render(build())
        if check:
            current = open(path, "rb").read() if os.path.exists(path) else None
            if current != data:
                print(f"DIFFERS {name}")
                bad += 1
        else:
            with open(path, "wb") as fh:
                fh.write(data)
    print("k8s fixtures:", "check " + ("FAIL" if bad else "PASS") if check else f"wrote {len(SCENARIOS)}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
