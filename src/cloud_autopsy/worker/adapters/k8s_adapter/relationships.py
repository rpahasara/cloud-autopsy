"""Kubernetes relationship normalization (CA-MS-05 P4, C3). Provisional, unreviewed.

Edges are derived only from projected objects acquired in the same result, and only within one cluster
(the job's binding) and one namespace, except Pod-to-Node (Nodes are cluster-scoped). Each edge records:

``basis``     ``declared``  stated by the source object itself (``ownerReferences``, an Ingress backend, an
                            HPA ``scaleTargetRef``, a volume's ``claimName``);
              ``observed``  a control-plane assignment reported on the source (``spec.nodeName``);
              ``inferred``  computed here (a Service selector matched against Pod labels).
``evidence``  the field the edge rests on.
``target``    the target type, plus its UID when the evidence names one (ownerReferences) or when exactly one
              acquired object of that type has the referenced name; otherwise the UID is null and the edge is
              an unresolved reference by name. Nothing is invented when evidence is missing.

A selector match is not evidence of network connectivity or of traffic delivery, and no edge, inferred or
not, is causal evidence. StatefulSet ``volumeClaimTemplates`` produce no edge (the claims' ordinals are not
evidence here). Graph storage, temporal reconstruction and queries are CA-MS-08 work.
"""

from . import specs as S

RULES = {
    # source type -> (relationship name, target type, basis, evidence)
    "k8s.core.pod": (("runs_on", "k8s.core.node", "observed", "spec.nodeName"),
                     ("owned_by_replicaset", "k8s.apps.replicaSet", "declared", "metadata.ownerReferences"),
                     ("owned_by_statefulset", "k8s.apps.statefulSet", "declared", "metadata.ownerReferences"),
                     ("owned_by_daemonset", "k8s.apps.daemonSet", "declared", "metadata.ownerReferences"),
                     ("owned_by_job", "k8s.batch.job", "declared", "metadata.ownerReferences"),
                     ("mounts_claim", "k8s.core.persistentVolumeClaim", "declared",
                      "spec.volumes.persistentVolumeClaim.claimName")),
    "k8s.apps.replicaSet": (("owned_by_deployment", "k8s.apps.deployment", "declared", "metadata.ownerReferences"),),
    "k8s.core.service": (("selects_pods", "k8s.core.pod", "inferred", "spec.selector"),),
    "k8s.networking.ingress": (("routes_to_service", "k8s.core.service", "declared", "spec.rules.http.paths.backend.service.name"),),
    "k8s.autoscaling.horizontalPodAutoscaler": (
        ("scales_deployment", "k8s.apps.deployment", "declared", "spec.scaleTargetRef"),
        ("scales_statefulset", "k8s.apps.statefulSet", "declared", "spec.scaleTargetRef"),
        ("scales_replicaset", "k8s.apps.replicaSet", "declared", "spec.scaleTargetRef")),
    **{t: (("template_claim", "k8s.core.persistentVolumeClaim", "declared",
            "spec.template.spec.volumes.persistentVolumeClaim.claimName"),)
       for t in ("k8s.apps.deployment", "k8s.apps.statefulSet", "k8s.apps.daemonSet", "k8s.batch.job")},
}
_BY_NAME = {(src, name): (target, basis, evidence) for src, rules in RULES.items() for name, target, basis, evidence in rules}
OWNER_RELATION = {"k8s.apps.replicaSet": "owned_by_replicaset", "k8s.apps.statefulSet": "owned_by_statefulset",
                  "k8s.apps.daemonSet": "owned_by_daemonset", "k8s.batch.job": "owned_by_job",
                  "k8s.apps.deployment": "owned_by_deployment"}
SCALE_RELATION = {"k8s.apps.deployment": "scales_deployment", "k8s.apps.statefulSet": "scales_statefulset",
                  "k8s.apps.replicaSet": "scales_replicaset"}


def rule(source_type, name):
    return _BY_NAME.get((source_type, name))


def _meta(obj):
    return obj.get("metadata", {})


def _claims(volumes):
    out = []
    for v in volumes or ():
        claim = (v.get("persistentVolumeClaim") or {}).get("claimName")
        if isinstance(claim, str) and claim:
            out.append(claim)
    return sorted(set(out))


def selector_matches(selector, labels):
    """Equality-based ``spec.selector`` of a Service: every pair must be present. Empty matches nothing."""
    return bool(selector) and all(labels.get(k) == v for k, v in selector.items())


def derive(objects):
    """All derivable edges for ``objects``: a list of (type_key, projected object). Deterministic order."""
    by_name = {}
    for type_key, obj in objects:
        meta = _meta(obj)
        by_name.setdefault((type_key, meta.get("namespace"), meta.get("name")), []).append(meta.get("uid"))

    def target_by_name(type_key, namespace, name):
        uids = by_name.get((type_key, namespace if S.SPECS[type_key].namespaced else None, name), [])
        uid = uids[0] if len(uids) == 1 else None
        return {"type": type_key, "uid": uid, "name": name,
                "namespace": namespace if S.SPECS[type_key].namespaced else None}

    edges = []

    def add(src_type, src, name, target):
        target_type, basis, evidence = _BY_NAME[(src_type, name)]
        edges.append({"name": name, "source": {"type": src_type, "uid": _meta(src)["uid"]}, "target": target,
                      "basis": basis, "evidence": evidence})

    pods_by_ns = {}
    for type_key, obj in objects:
        if type_key == "k8s.core.pod":
            pods_by_ns.setdefault(_meta(obj).get("namespace"), []).append(obj)

    for type_key, obj in objects:
        meta, spec = _meta(obj), obj.get("spec", {})
        ns = meta.get("namespace")
        for ref in meta.get("ownerReferences", ()):
            target_type = S.OWNER_KINDS.get((ref.get("apiVersion"), ref.get("kind")))
            name = OWNER_RELATION.get(target_type)
            if name and rule(type_key, name) and isinstance(ref.get("uid"), str):
                add(type_key, obj, name, {"type": target_type, "uid": ref["uid"], "name": ref.get("name"),
                                          "namespace": ns})
        if type_key == "k8s.core.pod":
            node = spec.get("nodeName")
            if isinstance(node, str) and node:
                add(type_key, obj, "runs_on", target_by_name("k8s.core.node", None, node))
            for claim in _claims(spec.get("volumes")):
                add(type_key, obj, "mounts_claim", target_by_name("k8s.core.persistentVolumeClaim", ns, claim))
        elif type_key == "k8s.core.service":
            selector = spec.get("selector") or {}
            for pod in pods_by_ns.get(ns, ()):
                if selector_matches(selector, _meta(pod).get("labels") or {}):
                    add(type_key, obj, "selects_pods", {"type": "k8s.core.pod", "uid": _meta(pod)["uid"],
                                                        "name": _meta(pod).get("name"), "namespace": ns})
        elif type_key == "k8s.networking.ingress":
            names = set()
            default = ((spec.get("defaultBackend") or {}).get("service") or {}).get("name")
            if isinstance(default, str) and default:
                names.add(default)
            for r in spec.get("rules", ()):
                for p in (r.get("http") or {}).get("paths", ()):
                    svc = ((p.get("backend") or {}).get("service") or {}).get("name")
                    if isinstance(svc, str) and svc:
                        names.add(svc)
            for svc in sorted(names):
                add(type_key, obj, "routes_to_service", target_by_name("k8s.core.service", ns, svc))
        elif type_key == "k8s.autoscaling.horizontalPodAutoscaler":
            ref = spec.get("scaleTargetRef") or {}
            target_type = S.SCALE_TARGETS.get((ref.get("apiVersion"), ref.get("kind")))
            if target_type and isinstance(ref.get("name"), str) and ref["name"]:
                add(type_key, obj, SCALE_RELATION[target_type], target_by_name(target_type, ns, ref["name"]))
        if rule(type_key, "template_claim"):
            volumes = ((spec.get("template") or {}).get("spec") or {}).get("volumes")
            for claim in _claims(volumes):
                add(type_key, obj, "template_claim", target_by_name("k8s.core.persistentVolumeClaim", ns, claim))

    def key(e):
        t = e["target"]
        return (e["source"]["type"], e["source"]["uid"], e["name"], t["type"], t["uid"] or "", t["name"] or "")
    unique = {}
    for e in edges:
        unique[key(e)] = e
    return [unique[k] for k in sorted(unique)]
