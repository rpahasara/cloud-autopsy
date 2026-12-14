"""Least-privilege RBAC templates for the Kubernetes adapter (CA-MS-05 P5). Data only; nothing is applied.

Four separate templates, each the exact rules one acquisition kind needs and nothing else:

``namespaced``           a ``Role`` per authorized namespace: ``list`` and ``watch`` on the namespaced core
                         types. Never ``get`` on a collection-wide name, never a write verb.
``cluster``              a ``ClusterRole`` for explicitly granted cluster-scoped acquisition: ``list`` and
                         ``watch`` on ``nodes`` only. It is never implied by a namespaced job and is bound only
                         when the binding carries a trusted cluster-scope grant.
``logs``                 optional, separate: ``get`` on ``pods/log`` in one namespace, for the legacy typed
                         pod-log collector (CA-P2-004g). Not used by this adapter.
``projection_configmaps`` the legacy collector's projection ConfigMap reads: ``get`` on named ConfigMaps
                         only (``resourceNames``). Never list or watch on ConfigMaps, never Secrets.

Excluded everywhere (checked by ``check_template`` and by the tests): Secrets, unrestricted ConfigMaps,
``pods/exec``, ``pods/attach``, ``pods/portforward``, ``*/proxy``, ``serviceaccounts/token``, any create,
update, patch or delete verb, ``impersonate``, ``bind``, ``escalate``, RBAC resources, wildcards and
non-resource URLs.
"""

from . import specs as S

READ_VERBS = ("list", "watch")
FORBIDDEN_RESOURCES = frozenset({"secrets", "pods/exec", "pods/attach", "pods/portforward", "pods/proxy",
                                 "services/proxy", "nodes/proxy", "serviceaccounts/token", "serviceaccounts",
                                 "roles", "rolebindings", "clusterroles", "clusterrolebindings",
                                 "certificatesigningrequests", "tokenreviews", "subjectaccessreviews",
                                 "customresourcedefinitions", "pods/ephemeralcontainers", "pods/eviction",
                                 "pods/binding", "nodes/status", "pods/status"})
FORBIDDEN_VERBS = frozenset({"create", "update", "patch", "delete", "deletecollection", "impersonate", "bind",
                             "escalate", "approve", "sign", "*"})


def _rules(specs, verbs):
    groups = {}
    for spec in specs:
        groups.setdefault(spec.group, set()).add(spec.plural)
    return [{"apiGroups": [g], "resources": sorted(r), "verbs": list(verbs)} for g, r in sorted(groups.items())]


def namespaced(namespace, name="ca-k8s-core-reader"):
    return {"apiVersion": "rbac.authorization.k8s.io/v1", "kind": "Role",
            "metadata": {"name": name, "namespace": namespace},
            "rules": _rules([s for s in S.SPECS.values() if s.namespaced], READ_VERBS)}


def cluster(name="ca-k8s-core-cluster-reader"):
    return {"apiVersion": "rbac.authorization.k8s.io/v1", "kind": "ClusterRole", "metadata": {"name": name},
            "rules": _rules([s for s in S.SPECS.values() if not s.namespaced], READ_VERBS)}


def logs(namespace, name="ca-k8s-pod-log-reader"):
    return {"apiVersion": "rbac.authorization.k8s.io/v1", "kind": "Role",
            "metadata": {"name": name, "namespace": namespace},
            "rules": [{"apiGroups": [""], "resources": ["pods/log"], "verbs": ["get"]}]}


def projection_configmaps(namespace, names, name="ca-projection-configmap-reader"):
    if not names:
        raise ValueError("projection ConfigMap names must be declared")
    return {"apiVersion": "rbac.authorization.k8s.io/v1", "kind": "Role",
            "metadata": {"name": name, "namespace": namespace},
            "rules": [{"apiGroups": [""], "resources": ["configmaps"], "resourceNames": sorted(names),
                       "verbs": ["get"]}]}


def check_template(doc):
    """Problems (fixed strings) if a template grants anything outside the read-only allowlist."""
    problems = []
    if doc.get("kind") not in ("Role", "ClusterRole"):
        problems.append("kind must be Role or ClusterRole")
    for rule in doc.get("rules", ()):
        if "nonResourceURLs" in rule:
            problems.append("non-resource URLs are not allowed")
        resources = set(rule.get("resources", ()))
        verbs = set(rule.get("verbs", ()))
        if "*" in resources or "*" in set(rule.get("apiGroups", ())):
            problems.append("wildcards are not allowed")
        if resources & FORBIDDEN_RESOURCES:
            problems.append("a forbidden resource is granted")
        if verbs & FORBIDDEN_VERBS:
            problems.append("a forbidden verb is granted")
        if not verbs <= {"get", "list", "watch"}:
            problems.append("only get, list and watch are allowed")
        if "configmaps" in resources and (not rule.get("resourceNames") or verbs != {"get"}):
            problems.append("ConfigMaps only by declared name with get")
        if "pods/log" in resources and verbs != {"get"}:
            problems.append("pods/log only with get")
        if "get" in verbs and not ({"configmaps", "pods/log"} >= resources):
            problems.append("get only for declared ConfigMaps or pod logs")
    return problems
