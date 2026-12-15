"""Kubernetes resource specifications for the first-party adapter (CA-MS-05 P2). Provisional, unreviewed.

Each ``Spec`` states, for one resource type: the registry type key, the native API group, version and
kind, whether it is namespaced or cluster-scoped, the list and watch operation IDs, the exact RBAC
permission each operation needs, the per-type item limit, the safe projection schema, whether change
observation (watch) is supported, and which relationship rules apply to it.

Projection schemas are allowlists. A schema node is one of:

``"str"`` / ``"int"`` / ``"bool"``   a scalar of that JSON type (strings bounded by ``MAX_TEXT``)
``"labels"``                        a map of label keys to label values, bounded (``MAX_LABELS``)
``{key: node, ...}``                an object; any key not listed is dropped
``("list", node, max_items)``       an array of nodes, truncated to ``max_items``

``project`` copies only what a schema allows and counts what it drops; ``conforms`` is the platform-side
check that an object contains nothing a schema does not allow. Secrets, arbitrary ConfigMaps, container
specifications (images, commands, arguments, environment), annotations, ``managedFields``, IP addresses,
TLS secret references and status messages are never in any schema.

Cluster identity is never taken from a response: a native object contributes only its UID, its namespace
(checked against the job's sub-scopes) and the fields below. Versions tested: the API shapes below were
written against Kubernetes v1.37 stable APIs and verified only with recorded synthetic fixtures and mock
APIs in this milestone (no other version or distribution is claimed).
"""

import re
from dataclasses import dataclass

MAX_TEXT = 1024
MAX_LABELS = 64
MAX_LABEL_KEY = 317
MAX_LABEL_VALUE = 63
LABEL_KEY = re.compile(r"([a-z0-9]([-a-z0-9.]{0,251}[a-z0-9])?/)?[A-Za-z0-9]([-A-Za-z0-9_.]{0,61}[A-Za-z0-9])?", re.ASCII)
LABEL_VALUE = re.compile(r"(|[A-Za-z0-9]([-A-Za-z0-9_.]{0,61}[A-Za-z0-9])?)", re.ASCII)

OWNER_REFS = ("list", {"apiVersion": "str", "kind": "str", "name": "str", "uid": "str", "controller": "bool"}, 16)
_META_BASE = {"uid": "str", "name": "str", "resourceVersion": "str", "generation": "int",
              "creationTimestamp": "str", "deletionTimestamp": "str", "labels": "labels",
              "ownerReferences": OWNER_REFS}
META_NAMESPACED = dict(_META_BASE, namespace="str")
META_CLUSTER = dict(_META_BASE)
SELECTOR = {"matchLabels": "labels",
            "matchExpressions": ("list", {"key": "str", "operator": "str", "values": ("list", "str", 64)}, 32)}
VOLUMES = ("list", {"name": "str", "persistentVolumeClaim": {"claimName": "str", "readOnly": "bool"}}, 64)
TEMPLATE = {"spec": {"volumes": VOLUMES}}

SCHEMAS = {
    "k8s.core.pod": {"metadata": META_NAMESPACED,
                     "spec": {"nodeName": "str", "volumes": VOLUMES, "restartPolicy": "str"},
                     "status": {"phase": "str", "startTime": "str"}},
    "k8s.core.node": {"metadata": META_CLUSTER,
                      "spec": {"unschedulable": "bool"},
                      "status": {"conditions": ("list", {"type": "str", "status": "str"}, 16),
                                 "nodeInfo": {"kubeletVersion": "str", "architecture": "str",
                                              "operatingSystem": "str"}}},
    "k8s.core.service": {"metadata": META_NAMESPACED,
                         "spec": {"type": "str", "selector": "labels",
                                  "ports": ("list", {"name": "str", "port": "int", "protocol": "str",
                                                     "targetPort": "str"}, 64)}},
    "k8s.core.persistentVolumeClaim": {"metadata": META_NAMESPACED,
                                       "spec": {"storageClassName": "str", "volumeName": "str",
                                                "accessModes": ("list", "str", 8),
                                                "resources": {"requests": {"storage": "str"}}},
                                       "status": {"phase": "str", "capacity": {"storage": "str"}}},
    "k8s.apps.deployment": {"metadata": META_NAMESPACED,
                            "spec": {"replicas": "int", "selector": SELECTOR, "template": TEMPLATE},
                            "status": {"observedGeneration": "int", "replicas": "int", "readyReplicas": "int",
                                       "updatedReplicas": "int", "availableReplicas": "int"}},
    "k8s.apps.replicaSet": {"metadata": META_NAMESPACED,
                            "spec": {"replicas": "int", "selector": SELECTOR},
                            "status": {"observedGeneration": "int", "replicas": "int", "readyReplicas": "int"}},
    "k8s.apps.statefulSet": {"metadata": META_NAMESPACED,
                             "spec": {"replicas": "int", "selector": SELECTOR, "serviceName": "str",
                                      "template": TEMPLATE,
                                      "volumeClaimTemplates": ("list", {"metadata": {"name": "str"}}, 16)},
                             "status": {"observedGeneration": "int", "replicas": "int", "readyReplicas": "int",
                                        "currentRevision": "str", "updateRevision": "str"}},
    "k8s.apps.daemonSet": {"metadata": META_NAMESPACED,
                           "spec": {"selector": SELECTOR, "template": TEMPLATE},
                           "status": {"observedGeneration": "int", "desiredNumberScheduled": "int",
                                      "numberReady": "int", "numberAvailable": "int",
                                      "updatedNumberScheduled": "int"}},
    "k8s.batch.job": {"metadata": META_NAMESPACED,
                      "spec": {"parallelism": "int", "completions": "int", "backoffLimit": "int",
                               "selector": SELECTOR, "template": TEMPLATE},
                      "status": {"active": "int", "succeeded": "int", "failed": "int", "startTime": "str",
                                 "completionTime": "str"}},
    "k8s.networking.ingress": {"metadata": META_NAMESPACED,
                               "spec": {"ingressClassName": "str",
                                        "defaultBackend": {"service": {"name": "str",
                                                                       "port": {"number": "int", "name": "str"}}},
                                        "rules": ("list", {"host": "str", "http": {"paths": ("list", {
                                            "path": "str", "pathType": "str",
                                            "backend": {"service": {"name": "str",
                                                                    "port": {"number": "int", "name": "str"}}}},
                                            64)}}, 64)}},
    "k8s.autoscaling.horizontalPodAutoscaler": {
        "metadata": META_NAMESPACED,
        "spec": {"scaleTargetRef": {"apiVersion": "str", "kind": "str", "name": "str"},
                 "minReplicas": "int", "maxReplicas": "int"},
        "status": {"currentReplicas": "int", "desiredReplicas": "int"}},
}


@dataclass(frozen=True)
class Spec:
    type_key: str
    group: str           # "" for the core group
    version: str
    kind: str
    plural: str
    namespaced: bool
    max_items: int        # per type and sub-scope in one job (PROVISIONAL)
    watch: bool           # change observation supported

    @property
    def api_version(self):
        return self.version if not self.group else f"{self.group}/{self.version}"

    @property
    def list_kind(self):
        return self.kind + "List"

    @property
    def list_operation(self):
        return f"k8s.list_{self.plural}"

    @property
    def watch_operation(self):
        return f"k8s.watch_{self.plural}"

    def permission(self, verb):
        """The RBAC permission string a manifest declares for ``verb`` on this type."""
        return f"k8s:{verb}:{self.plural}" if not self.group else f"k8s:{verb}:{self.plural}.{self.group}"


SPECS = {s.type_key: s for s in (
    Spec("k8s.core.pod", "", "v1", "Pod", "pods", True, 2000, True),
    Spec("k8s.core.node", "", "v1", "Node", "nodes", False, 500, True),
    Spec("k8s.core.service", "", "v1", "Service", "services", True, 1000, True),
    Spec("k8s.core.persistentVolumeClaim", "", "v1", "PersistentVolumeClaim", "persistentvolumeclaims", True,
         1000, True),
    Spec("k8s.apps.deployment", "apps", "v1", "Deployment", "deployments", True, 1000, True),
    Spec("k8s.apps.replicaSet", "apps", "v1", "ReplicaSet", "replicasets", True, 2000, True),
    Spec("k8s.apps.statefulSet", "apps", "v1", "StatefulSet", "statefulsets", True, 500, True),
    Spec("k8s.apps.daemonSet", "apps", "v1", "DaemonSet", "daemonsets", True, 500, True),
    Spec("k8s.batch.job", "batch", "v1", "Job", "jobs", True, 1000, True),
    Spec("k8s.networking.ingress", "networking.k8s.io", "v1", "Ingress", "ingresses", True, 500, True),
    Spec("k8s.autoscaling.horizontalPodAutoscaler", "autoscaling", "v2", "HorizontalPodAutoscaler",
         "horizontalpodautoscalers", True, 500, True),
)}
BY_OPERATION = {op: s for s in SPECS.values() for op in (s.list_operation, s.watch_operation)}
OWNER_KINDS = {("apps/v1", "ReplicaSet"): "k8s.apps.replicaSet", ("apps/v1", "Deployment"): "k8s.apps.deployment",
               ("apps/v1", "StatefulSet"): "k8s.apps.statefulSet", ("apps/v1", "DaemonSet"): "k8s.apps.daemonSet",
               ("batch/v1", "Job"): "k8s.batch.job"}
SCALE_TARGETS = {("apps/v1", "Deployment"): "k8s.apps.deployment", ("apps/v1", "StatefulSet"): "k8s.apps.statefulSet",
                 ("apps/v1", "ReplicaSet"): "k8s.apps.replicaSet"}


def spec_for_operation(operation):
    spec = BY_OPERATION.get(operation)
    if spec is None:
        raise KeyError("operation is not allowlisted")
    return spec


def _labels(value, counts):
    if not isinstance(value, dict):
        counts["dropped"] = counts.get("dropped", 0) + 1
        return None
    out = {}
    for k in sorted(value):
        v = value[k]
        if len(out) >= MAX_LABELS:
            counts["labels_truncated"] = counts.get("labels_truncated", 0) + 1
            break
        if (isinstance(k, str) and isinstance(v, str) and len(k) <= MAX_LABEL_KEY and len(v) <= MAX_LABEL_VALUE
                and LABEL_KEY.fullmatch(k) and LABEL_VALUE.fullmatch(v)):
            out[k] = v
        else:
            counts["dropped"] = counts.get("dropped", 0) + 1
    return out


def _project(node, value, counts):
    if node == "str":
        if isinstance(value, str) and len(value) <= MAX_TEXT and all(0x20 <= ord(c) for c in value):
            return value
        if isinstance(value, int) and not isinstance(value, bool):  # e.g. targetPort given as a number
            return str(value)
    elif node == "int":
        if isinstance(value, int) and not isinstance(value, bool) and -2**53 < value < 2**53:
            return value
    elif node == "bool":
        if isinstance(value, bool):
            return value
    elif node == "labels":
        return _labels(value, counts)
    elif isinstance(node, dict):
        if isinstance(value, dict):
            out = {}
            for key in sorted(value):
                if key not in node:
                    counts["dropped"] = counts.get("dropped", 0) + 1
                    continue
                projected = _project(node[key], value[key], counts)
                if projected is not None:
                    out[key] = projected
            return out
    elif isinstance(node, tuple) and node[0] == "list":
        if isinstance(value, list):
            out = []
            for item in value:
                if len(out) >= node[2]:
                    counts["list_truncated"] = counts.get("list_truncated", 0) + 1
                    break
                projected = _project(node[1], item, counts)
                if projected is not None:
                    out.append(projected)
            return out
    counts["dropped"] = counts.get("dropped", 0) + 1
    return None


def project(type_key, obj, counts=None):
    """The allowlisted projection of one native object; ``counts`` receives drop counts (no values)."""
    counts = {} if counts is None else counts
    if isinstance(obj, dict):  # the envelope's apiVersion and kind are checked by the caller, not projected
        obj = {k: v for k, v in obj.items() if k not in ("apiVersion", "kind")}
    out = _project(SCHEMAS[type_key], obj, counts)
    return out if isinstance(out, dict) else None


def conforms(type_key, obj):
    """True when ``obj`` holds only what the type's projection schema allows (platform-side check)."""
    def check(node, value):
        if node == "str":
            return isinstance(value, str) and len(value) <= MAX_TEXT
        if node == "int":
            return isinstance(value, int) and not isinstance(value, bool)
        if node == "bool":
            return isinstance(value, bool)
        if node == "labels":
            return (isinstance(value, dict) and len(value) <= MAX_LABELS and
                    all(isinstance(k, str) and isinstance(v, str) and LABEL_KEY.fullmatch(k)
                        and LABEL_VALUE.fullmatch(v) and len(k) <= MAX_LABEL_KEY and len(v) <= MAX_LABEL_VALUE
                        for k, v in value.items()))
        if isinstance(node, dict):
            return isinstance(value, dict) and all(k in node and check(node[k], v) for k, v in value.items())
        if isinstance(node, tuple):
            return isinstance(value, list) and len(value) <= node[2] and all(check(node[1], v) for v in value)
        return False
    schema = SCHEMAS.get(type_key)
    return schema is not None and check(schema, obj)
