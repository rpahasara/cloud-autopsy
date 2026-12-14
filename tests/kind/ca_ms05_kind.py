"""CA-MS-05 receiving gate G2: the Kubernetes adapter against a disposable kind cluster.

Run only by the ``k8s-adapter-kind`` job of .github/workflows/spike-ci.yml, inside a cluster that job creates
and deletes. Synthetic workloads (deploy/kind/ca-ms-05/), ephemeral ServiceAccount tokens, the API server on
127.0.0.1 only. Nothing here contacts a real, shared or existing cluster.

``acquire``  runs the **adapter's own acquisition path** (``k8s_adapter.adapter.acquire`` over the agent's
             ``CollectorTransport`` on the collector's verified, loopback-only ``HttpsTransport``) and validates
             every result with ``protocol_v2`` and the trusted profile, as the platform does. It never runs the
             legacy collector. Checks: inventory of all eleven types, universal identities, projections (and
             that planted canaries never appear), declared/observed/inferred relationships, a complete empty
             inventory, permission gaps, explicit cluster-scope authorization for Nodes, and observed changes for
             every type during watch windows while the cluster is changed.
``rbac``     real-token authorization tests with **valid** requests against synthetic resources: each denied
             request is paired with a positive control (the same request by the disposable cluster's admin, as a
             server-side dry run where the API supports it) and a SelfSubjectAccessReview by the token itself.

Results hold only on the tested kind/Kubernetes version (v1.37.0 node image pinned by digest).
"""

import argparse
import http.client
import json
import os
import ssl
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path
from urllib.parse import urlsplit

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))

from cloud_autopsy.app import k8s_agent as AG  # noqa: E402
from cloud_autopsy.app import k8s_profile as KP  # noqa: E402
from cloud_autopsy.collector import client as CC  # noqa: E402
from cloud_autopsy.core import identity as I  # noqa: E402
from cloud_autopsy.core import protocol_v2 as P2  # noqa: E402
from cloud_autopsy.core.errors import PlatformError  # noqa: E402
from cloud_autopsy.worker.adapters.k8s_adapter import adapter as A  # noqa: E402
from cloud_autopsy.worker.adapters.k8s_adapter import specs as S  # noqa: E402

TENANT = "c0ffee00-0000-4000-8000-0000000000a5"
BINDING_ID = "c0ffee00-0000-4000-8000-0000000000b5"
CLUSTER = "c0ffee00-0000-4000-8000-0000000000c5"
PARTITION = "kind-synthetic"
NS_A, NS_EMPTY, NS_B = "ca-ms05-a", "ca-ms05-empty", "ca-ms05-b"
NODE, POD, SVC, PVC = "k8s.core.node", "k8s.core.pod", "k8s.core.service", "k8s.core.persistentVolumeClaim"
DEP, RS, STS, DS = "k8s.apps.deployment", "k8s.apps.replicaSet", "k8s.apps.statefulSet", "k8s.apps.daemonSet"
JOB, ING, HPA = "k8s.batch.job", "k8s.networking.ingress", "k8s.autoscaling.horizontalPodAutoscaler"
NAMESPACED = tuple(sorted(t for t, s in S.SPECS.items() if s.namespaced))
PLANTED = ("PLANTED-ANNOTATION-ms05", "PLANTED-ENV-VALUE-ms05", "PLANTED-SECRET-VALUE-ms05",
           "PLANTED-CONFIG-VALUE-ms05", "managedFields", "annotations", "CA_MS05_PLANTED", "last-applied")
IMAGE = "registry.k8s.io/pause:3.9@sha256:7031c1b283388d2c2e09b57badb803c05ebed362dc88d84b480cc47f72a21097"
SA_NS = "system:serviceaccount:ca-ms05-agent:ca-k8s-core"
WINDOW_MS = 12_000

REG = KP.load_registry()
MAN = KP.load_manifest(REG)
BINDING = I.Binding(TENANT, BINDING_ID, "k8s", PARTITION, (CLUSTER,), frozenset({NS_A, NS_EMPTY, NS_B}))
GRANT = P2.ClusterGrant(TENANT, BINDING_ID, frozenset({NODE}))

failures, report = [], {"checks": []}


def check(ok, what):
    report["checks"].append({"ok": bool(ok), "check": what})
    print(("ok   " if ok else "FAIL ") + what, flush=True)
    if not ok:
        failures.append(what)


def clock():
    return time.monotonic_ns() // 1_000_000


def sleep(ms):
    time.sleep(ms / 1000.0)


def transport(args, token_file):
    https = CC.HttpsTransport(args.server, args.ca_file, token_file, timeout=20.0)
    return AG.CollectorTransport(https, idle_timeout_s=10.0)


def run_job(args, token_file, types, subs, mode="scan", window=0, scope="namespaced", grant=None):
    """The adapter's acquisition path, then the platform's validation (protocol_v2 + trusted profile)."""
    ops = [op for t in types for op in ((S.SPECS[t].list_operation, S.SPECS[t].watch_operation)
                                        if mode == "watch" else (S.SPECS[t].list_operation,))]
    job = P2.authorize_job(MAN, REG, BINDING, str(uuid.uuid4()), list(types), ops, list(subs),
                           acquisition_scope=scope, mode=mode, watch_window_ms=window, grant=grant)
    doc = A.acquire(job.document, transport(args, token_file), clock, sleep)
    data = A.encode(doc)
    result = P2.decode_result(data, job, REG, BINDING, KP.PROFILE)  # raises on any protocol violation
    return job, doc, data, result


def kubectl(*argv):
    out = subprocess.run([os.environ["KUBECTL"], *argv], check=True, capture_output=True, text=True, timeout=120)
    return out.stdout


# ---------------------------------------------------------------- acquisition

def inventory(args):
    _job, doc, data, res = run_job(args, args.token_file, NAMESPACED, [NS_A])
    check(res.status == "complete" and not res.gaps, f"inventory of {len(NAMESPACED)} namespaced types: complete, no gaps")
    by_type = {}
    for r in res.resources:
        by_type.setdefault(r.type_key, []).append(r)
    for t in NAMESPACED:
        check(len(by_type.get(t, ())) >= 1, f"inventory holds at least one {t}")
    prefix = f"car:k8s:{PARTITION}:{CLUSTER}/{NS_A}:"
    check(all(r.identity.car.startswith(prefix + r.type_key + ":") and r.identity.tenant_id == TENANT
              for r in res.resources), "every identity is car:k8s:kind-synthetic:<cluster>/ca-ms05-a:<type>:<uid>")
    check(len({r.identity.key() for r in res.resources}) == len(res.resources), "identities are distinct")
    check(all(r.identity.car.endswith(":" + r.native["metadata"]["uid"]) for r in res.resources),
          "every identity ends with the object's own UID")
    check(all(S.conforms(r.type_key, r.native) for r in res.resources), "every object conforms to its type's projection")
    text = data.decode("utf-8")
    for canary in PLANTED:
        check(canary not in text, f"result never carries {canary!r}")
    report["projection_fields"] = {t: sorted(_paths(by_type[t][0].native)) for t in sorted(by_type)}
    web_pods = [r for r in by_type.get(POD, ()) if r.native["metadata"].get("labels", {}).get("app") == "web"]
    check(bool(web_pods) and all(r.native.get("spec", {}).get("nodeName") for r in web_pods),
          "pod projections carry spec.nodeName (resource-specific field)")
    report["inventory"] = {t: len(v) for t, v in sorted(by_type.items())}
    relationships(doc, res)


def _paths(obj, prefix=""):
    out = set()
    for k, v in obj.items():
        p = f"{prefix}.{k}" if prefix else k
        out.add(p)
        if isinstance(v, dict) and k not in ("labels",):
            out |= _paths(v, p)
    return out


def relationships(doc, res):
    edges = doc["relationships"]
    names = {e["name"] for e in edges}
    expected = {"owned_by_replicaset": "declared", "owned_by_deployment": "declared",
                "owned_by_statefulset": "declared", "owned_by_daemonset": "declared", "owned_by_job": "declared",
                "runs_on": "observed", "selects_pods": "inferred", "routes_to_service": "declared",
                "scales_deployment": "declared", "mounts_claim": "declared", "template_claim": "declared"}
    for name, basis in sorted(expected.items()):
        check(name in names, f"relationship {name} derived from live objects")
        check(all(e["basis"] == basis for e in edges if e["name"] == name), f"every {name} edge has basis {basis}")
    uids = {r.native["metadata"]["uid"] for r in res.resources}
    for name in ("owned_by_replicaset", "owned_by_deployment", "routes_to_service", "scales_deployment",
                 "mounts_claim", "template_claim"):
        check(all(e["target"]["uid"] in uids for e in edges if e["name"] == name),
              f"{name} targets resolve to acquired objects")
    selects = [e for e in edges if e["name"] == "selects_pods"]
    web = {r.native["metadata"]["uid"] for r in res.resources
           if r.type_key == POD and r.native["metadata"].get("labels", {}).get("app") == "web"}
    check({e["target"]["uid"] for e in selects} == web, "selects_pods (inferred) matches exactly the app=web pods")
    check(all(e["target"]["uid"] is None and e["target"]["name"] for e in edges if e["name"] == "runs_on"),
          "runs_on stays an unresolved reference by node name in a namespaced result (no Node acquired)")
    report["relationships"] = {n: sum(1 for e in edges if e["name"] == n) for n in sorted(names)}
    report["relationship_bases"] = {b: sum(1 for e in edges if e["basis"] == b) for b in P2.EDGE_BASES}


def empty_and_gaps(args):
    _j, doc, _d, res = run_job(args, args.token_file, NAMESPACED, [NS_EMPTY])
    check(res.status == "complete" and not res.resources and not res.gaps,
          "empty namespace: complete result with zero resources and no gaps")
    cov = {(c["type"], c["sub_scope"], c["basis"]) for c in doc["coverage"]}
    check(cov == {(t, NS_EMPTY, "full_scan") for t in NAMESPACED},
          "empty namespace: full_scan coverage for every type (an empty inventory, not missing coverage)")
    _j, doc, _d, res = run_job(args, args.token_file, [POD, SVC], [NS_A, NS_B])
    gaps = {(t, s, r) for t, s, r in res.gaps}
    check(res.status == "partial", "unbound namespace: partial result")
    check(gaps == {(POD, NS_B, "permission_denied"), (SVC, NS_B, "permission_denied")},
          "unbound namespace: typed permission_denied gaps for both types")
    check({c["sub_scope"] for c in doc["coverage"]} == {NS_A}, "no coverage is asserted for the denied namespace")
    check(all(r.native["metadata"]["namespace"] == NS_A for r in res.resources), "no resources from the denied namespace")
    report["empty"] = {"resources": 0, "coverage": len(cov)}


def nodes(args):
    try:
        run_job(args, args.cluster_token_file, [NODE], [], scope="cluster")
        check(False, "a cluster-scope job without a grant is refused before acquisition")
    except PlatformError as exc:
        check(exc.code == "cluster_scope_not_granted", f"no grant: refused with {exc.code}")
    _j, _doc, _d, res = run_job(args, args.cluster_token_file, [NODE], [], scope="cluster", grant=GRANT)
    check(res.status == "complete" and len(res.resources) >= 1, "Nodes under an explicit grant: complete")
    check(all(r.identity.car.startswith(f"car:k8s:{PARTITION}:{CLUSTER}:{NODE}:") for r in res.resources),
          "Node identities have no namespace segment")
    report["nodes"] = len(res.resources)
    _j, _doc, _d, res = run_job(args, args.token_file, [NODE], [], scope="cluster", grant=GRANT)
    check(res.status == "failed" and {g[2] for g in res.gaps} == {"permission_denied"},
          "Nodes with the namespaced token: permission_denied (grant is not RBAC)")
    _j, _doc, _d, res = run_job(args, args.cluster_token_file, [POD], [NS_A])
    check(res.status == "failed" and {g[2] for g in res.gaps} == {"permission_denied"},
          "namespaced pods with the Nodes-only token: permission_denied")


def node_name():
    return kubectl("get", "nodes", "-o", "jsonpath={.items[0].metadata.name}").strip()


WATCHES = (  # (type, scope, mutation, change kinds that must be observed)
    (DEP, "namespaced", ("-n", NS_A, "scale", "deployment/web", "--replicas=2"), {"modified"}),
    (RS, "namespaced", ("-n", NS_A, "scale", "deployment/web", "--replicas=3"), {"modified"}),
    (POD, "namespaced", ("-n", NS_A, "delete", "pod", "-l", "app=web", "--grace-period=0", "--force", "--wait=false"),
     {"added", "deleted"}),
    (STS, "namespaced", ("-n", NS_A, "patch", "statefulset", "db", "--type=merge", "-p", '{"spec":{"replicas":2}}'),
     {"modified"}),
    (DS, "namespaced", ("-n", NS_A, "patch", "daemonset", "agent", "--type=merge", "-p",
                        '{"spec":{"template":{"metadata":{"labels":{"rev":"2"}}}}}'), {"modified"}),
    (JOB, "namespaced", ("-n", NS_A, "create", "job", "extra", "--image=" + IMAGE), {"added"}),
    (HPA, "namespaced", ("-n", NS_A, "patch", "hpa", "web", "--type=merge", "-p", '{"spec":{"maxReplicas":3}}'),
     {"modified"}),
    (SVC, "namespaced", ("-n", NS_A, "label", "service", "web", "ca-ms05-touch=1"), {"modified"}),
    (PVC, "namespaced", ("-n", NS_A, "label", "pvc", "cache", "ca-ms05-touch=1"), {"modified"}),
    (ING, "namespaced", ("-n", NS_A, "delete", "ingress", "web", "--wait=false"), {"deleted"}),
    (NODE, "cluster", None, {"modified"}),
)


def watches(args):
    observed = {}
    for type_key, scope, mutation, kinds in WATCHES:
        if mutation is None:
            mutation = ("label", "node", node_name(), "ca-ms05-touch=1", "--overwrite")
        errors = []

        def mutate(m=mutation):
            time.sleep(3)
            try:
                kubectl(*m)
            except subprocess.SubprocessError as exc:
                errors.append(type(exc).__name__)
        thread = threading.Thread(target=mutate)
        thread.start()
        if scope == "cluster":
            _j, doc, _d, res = run_job(args, args.cluster_token_file, [type_key], [], mode="watch", window=WINDOW_MS,
                                       scope="cluster", grant=GRANT)
        else:
            _j, doc, _d, res = run_job(args, args.token_file, [type_key], [NS_A], mode="watch", window=WINDOW_MS)
        thread.join(60)
        check(not errors, f"{type_key}: synthetic mutation applied")
        got = {(c.change, c.basis) for c in res.changes if c.type_key == type_key}
        check(all(b == "observed" for _c, b in got), f"{type_key}: changes are observed, none inferred")
        check(kinds <= {c for c, _b in got}, f"{type_key}: observed {sorted(kinds)} during the watch window")
        check(not res.gaps, f"{type_key}: watch stream without gaps")
        observed[type_key] = {"changes": sorted(f"{c}/{b}" for c, b in got), "status": res.status,
                              "coverage": sorted(c["basis"] for c in doc["coverage"])}
    report["watches"] = observed


def acquire(args):
    inventory(args)
    empty_and_gaps(args)
    nodes(args)
    watches(args)


# ---------------------------------------------------------------- authorization

class Api:
    """Test-only raw HTTPS client for the loopback API server: a bearer token or the admin client cert."""

    def __init__(self, server, ca_file, token_file=None, cert=None):
        parts = urlsplit(server)
        if parts.hostname != "127.0.0.1":
            raise SystemExit("the API server must be on 127.0.0.1")
        self.host, self.port = parts.hostname, parts.port
        self.ctx = ssl.create_default_context(cafile=str(ca_file))
        self.headers = {"Accept": "application/json"}
        if token_file:
            self.headers["Authorization"] = "Bearer " + Path(token_file).read_text(encoding="ascii").strip()
        if cert:
            self.ctx.load_cert_chain(cert[0], cert[1])

    def __repr__(self):
        return f"Api({self.host}:{self.port})"  # never the token

    def call(self, method, path, body=None, headers=None):
        con = http.client.HTTPSConnection(self.host, self.port, context=self.ctx, timeout=30)
        h = dict(self.headers, **(headers or {}))
        data = None
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            h["Content-Type"] = "application/merge-patch+json" if method == "PATCH" else "application/json"
        try:
            con.request(method, path, body=data, headers=h)
            r = con.getresponse()
            payload = r.read(2_097_152)
            return r.status, payload
        finally:
            con.close()


def _base(type_key, ns=NS_A):
    s = S.SPECS[type_key]
    prefix = "/api/v1" if not s.group else f"/apis/{s.group}/{s.version}"
    return f"{prefix}/namespaces/{ns}/{s.plural}" if s.namespaced else f"{prefix}/{s.plural}"


def _template(name):
    return {"metadata": {"labels": {"app": name}},
            "spec": {"automountServiceAccountToken": False, "containers": [{"name": "c", "image": IMAGE}]}}


def minimal(type_key):
    """A minimal valid object of each namespaced type, for server-side dry-run creates."""
    s, n = S.SPECS[type_key], "ca-ms05-dry"
    head = {"apiVersion": s.api_version, "kind": s.kind, "metadata": {"name": n}}
    sel = {"selector": {"matchLabels": {"app": n}}, "template": _template(n)}
    spec = {POD: {"containers": [{"name": "c", "image": IMAGE}], "automountServiceAccountToken": False},
            SVC: {"ports": [{"port": 80}]},
            PVC: {"accessModes": ["ReadWriteOnce"], "resources": {"requests": {"storage": "1Mi"}}},
            DEP: sel, RS: sel, DS: sel, STS: dict(sel, serviceName=n),
            JOB: {"template": dict(_template(n), spec=dict(_template(n)["spec"], restartPolicy="Never"))},
            HPA: {"scaleTargetRef": {"apiVersion": "apps/v1", "kind": "Deployment", "name": "web"}, "maxReplicas": 2},
            ING: {"defaultBackend": {"service": {"name": "web", "port": {"number": 80}}}}}[type_key]
    return dict(head, spec=spec)


def ssar(api, verb, resource, group="", ns=NS_A, sub=None, name=None):
    attrs = {"verb": verb, "resource": resource, "group": group}
    if ns:
        attrs["namespace"] = ns
    if sub:
        attrs["subresource"] = sub
    if name:
        attrs["name"] = name
    body = {"apiVersion": "authorization.k8s.io/v1", "kind": "SelfSubjectAccessReview",
            "spec": {"resourceAttributes": attrs}}
    status, data = api.call("POST", "/apis/authorization.k8s.io/v1/selfsubjectaccessreviews", body)
    return status == 201 and json.loads(data)["status"].get("allowed") is True


def denied_pair(admin, token, method, path, body=None, headers=None, what="", dry_run=True, admin_ok=None):
    """The token must get 403 for a request whose positive control (the admin's identical request) passes
    authorization. With ``dry_run`` both requests carry dryRun=All, so nothing is persisted."""
    if dry_run:
        path += ("&" if "?" in path else "?") + "dryRun=All"
    a_status, _ = admin.call(method, path, body, headers)
    t_status, _ = token.call(method, path, body, headers)
    ok_admin = a_status in admin_ok if admin_ok else 200 <= a_status < 300
    check(ok_admin, f"positive control {what}: admin {method} answered {a_status}")
    check(t_status == 403, f"denied {what}: token {method} answered {t_status} (403 expected)")
    return t_status == 403 and ok_admin


def rbac(args):
    admin = Api(args.server, args.ca_file, cert=(args.admin_cert, args.admin_key))
    ns_api = Api(args.server, args.ca_file, token_file=args.token_file)
    cl_api = Api(args.server, args.ca_file, token_file=args.cluster_token_file)
    pairs = 0
    for t in NAMESPACED:
        s, base = S.SPECS[t], _base(t)
        status, body = ns_api.call("GET", base + "?limit=5")
        check(status == 200, f"positive control: {t} list with the namespaced token answered {status}")
        status, _ = ns_api.call("GET", base + "?watch=1&timeoutSeconds=1")
        check(status == 200, f"positive control: {t} watch with the namespaced token answered {status}")
        check(ssar(ns_api, "list", s.plural, s.group or ""), f"SSAR: token may list {t}")
        items = json.loads(admin.call("GET", base + "?limit=1")[1])["items"]
        if not items:
            check(False, f"{t}: no object to probe")
            continue
        name = items[0]["metadata"]["name"]
        obj = json.loads(admin.call("GET", f"{base}/{name}")[1])
        pairs += denied_pair(admin, ns_api, "GET", f"{base}/{name}", what=f"get {t}", dry_run=False)
        pairs += denied_pair(admin, ns_api, "POST", base, minimal(t), what=f"create {t}")
        pairs += denied_pair(admin, ns_api, "PUT", f"{base}/{name}", obj, what=f"update {t}")
        pairs += denied_pair(admin, ns_api, "PATCH", f"{base}/{name}", {"metadata": {"labels": {"ca-ms05-dry": "1"}}},
                             what=f"patch {t}")
        pairs += denied_pair(admin, ns_api, "DELETE", f"{base}/{name}", what=f"delete {t}")
        for verb in ("get", "create", "update", "patch", "delete"):
            check(not ssar(ns_api, verb, s.plural, s.group or ""), f"SSAR: token may not {verb} {t}")
    for kind in ("secrets", "configmaps"):
        base = f"/api/v1/namespaces/{NS_A}/{kind}"
        pairs += denied_pair(admin, ns_api, "GET", f"{base}/planted", what=f"get {kind}", dry_run=False)
        pairs += denied_pair(admin, ns_api, "GET", base, what=f"list {kind}", dry_run=False)
        check(not ssar(ns_api, "list", kind), f"SSAR: token may not list {kind}")
    pod = json.loads(admin.call("GET", f"/api/v1/namespaces/{NS_A}/pods?labelSelector=app%3Dweb&limit=1")[1])["items"][0]
    pbase = f"/api/v1/namespaces/{NS_A}/pods/{pod['metadata']['name']}"
    # Upgrade subresources: authorization is decided before the handler, so the admin's request reaching the
    # handler (any status but 401/403) is the positive control; the token must be refused before it.
    passed = set(range(200, 600)) - {401, 403}
    for method, sub, query in (("POST", "exec", "?command=true&stdout=true"), ("POST", "attach", "?stdout=true"),
                               ("POST", "portforward", "?ports=80"), ("GET", "proxy/", "")):
        pairs += denied_pair(admin, ns_api, method, f"{pbase}/{sub}{query}", what=f"pods/{sub.rstrip('/')}",
                             dry_run=False, admin_ok=passed)
        check(not ssar(ns_api, "create" if method == "POST" else "get", "pods", sub=sub.rstrip("/")),
              f"SSAR: token may not use pods/{sub.rstrip('/')}")
    pairs += denied_pair(admin, ns_api, "GET", f"{pbase}/log", what="pods/log", dry_run=False)
    token_req = {"apiVersion": "authentication.k8s.io/v1", "kind": "TokenRequest", "spec": {"expirationSeconds": 600}}
    pairs += denied_pair(admin, ns_api, "POST", "/api/v1/namespaces/ca-ms05-agent/serviceaccounts/ca-k8s-core/token",
                         token_req, what="serviceaccounts/token", admin_ok=passed)
    check(not ssar(ns_api, "create", "serviceaccounts", ns="ca-ms05-agent", sub="token"), "SSAR: token may not create tokens")
    status, _ = admin.call("GET", f"/api/v1/namespaces/{NS_A}/pods?limit=1", headers={"Impersonate-User": SA_NS})
    check(status == 200, f"positive control impersonation: admin as the ServiceAccount answered {status}")
    status, _ = ns_api.call("GET", f"/api/v1/namespaces/{NS_A}/pods?limit=1", headers={"Impersonate-User": "kubernetes-admin"})
    check(status == 403, f"denied impersonation: token answered {status}")
    pairs += status == 403
    check(not ssar(ns_api, "impersonate", "users", ns=None), "SSAR: token may not impersonate")
    for path, what in (("/api/v1/nodes", "nodes"), ("/api/v1/namespaces", "namespaces"),
                       ("/api/v1/persistentvolumes", "persistentvolumes"),
                       ("/apis/rbac.authorization.k8s.io/v1/clusterroles", "clusterroles"),
                       ("/apis/storage.k8s.io/v1/storageclasses", "storageclasses"), ("/api/v1/pods", "pods in all namespaces")):
        pairs += denied_pair(admin, ns_api, "GET", path + "?limit=1", what=f"namespaced token lists {what}", dry_run=False)
    status, _ = cl_api.call("GET", "/api/v1/nodes?watch=1&timeoutSeconds=1")
    check(status == 200, f"positive control: Nodes watch with the cluster token answered {status}")
    for t in NAMESPACED:
        pairs += denied_pair(admin, cl_api, "GET", _base(t) + "?watch=1&timeoutSeconds=1",
                             what=f"cluster token watches {t}", dry_run=False)
    pairs += denied_pair(admin, cl_api, "GET", "/api/v1/namespaces?limit=1", what="cluster token lists namespaces",
                         dry_run=False)
    report["denied_with_positive_control"] = pairs


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=("acquire", "rbac"))
    parser.add_argument("--server", required=True)
    parser.add_argument("--ca-file", required=True)
    parser.add_argument("--token-file", required=True)
    parser.add_argument("--cluster-token-file", required=True)
    parser.add_argument("--admin-cert")
    parser.add_argument("--admin-key")
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    CC.check_server(args.server)  # the loopback boundary
    (acquire if args.command == "acquire" else rbac)(args)
    report["failures"] = failures
    report["passed"] = sum(1 for c in report["checks"] if c["ok"])
    Path(args.out).write_text(json.dumps(report, indent=1, sort_keys=True), encoding="utf-8")
    print(f"{args.command}: {report['passed']} checks passed, {len(failures)} failed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
