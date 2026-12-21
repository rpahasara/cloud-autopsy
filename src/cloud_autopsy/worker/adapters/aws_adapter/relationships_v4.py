"""Relationship derivation for the AWS protocol 0.4 relationship-identity increment (CA-MS-06, B-1). Pure.

``derive(objects, scope)`` returns every Stage 2 edge (``relationships_stage2.derive``, unchanged, legacy target
form) plus the two associations that B-1 kept out of Stage 2, now with canonical (CAR) targets:

* Auto Scaling group ``registers_with`` target group, from the projected ``TargetGroupARNs``;
* target group ``attached_to`` load balancer, from the projected ``LoadBalancerArns``.

Both come from ARN attributes that the Stage 2 projection already acquires and scope-checks; no new provider
operation is involved. The adapter and the trusted 0.4 profile call this same function; the host rebuilds every
CAR from the trusted binding and refuses any edge it does not derive identically.

The edges are structural evidence only (basis ``declared``: the provider object names the target). They never
establish that the target exists, nor connectivity, reachability, traffic, health or causation. A target group
or load balancer named here but absent from the result is a dangling reference, never a resource.

**Supported subset.** Completeness stays relative to these rules: the Stage 2 subset plus the two edges above.
Classic load balancers, listeners, rules, warm pools and traffic sources are out of scope.

**Absent reference lists (F-1).** Both fields are optional in the AWS API reference (``Required: No``), and it
documents no meaning for an absent field. The Stage 2 0.3 projection reads an absent field as ``[]``, which
cannot be told from an observed empty list. ``project`` (0.4 only) keeps the difference: a field absent from the
provider item is left out of the projection instead of being read as "no references", and the adapter then
reports the type's relationships as not complete (the 0.4 adapter context's ``relationship_gaps``). An explicit ``[]``
is an observed empty list and stays ``[]``. A null, malformed, duplicated, over-bound or out-of-scope list keeps
the Stage 2 rule (the item is refused). The 0.3 projection and its pinned output are unchanged.
"""

from . import car as C
from . import relationships as RL
from . import relationships_stage2 as RL2
from . import specs_stage2 as S2

S = RL.S
CAR_RULES = {
    S2.ASG: (("registers_with", S2.TARGET_GROUP, "TargetGroupARNs", "autoScalingGroup.targetGroupARNs"),),
    S2.TARGET_GROUP: (("attached_to", S2.LOAD_BALANCER, "LoadBalancerArns", "targetGroup.loadBalancerArns"),),
}

REFERENCE_FIELDS = {t: field for t, rules in CAR_RULES.items() for _n, _t, field, _e in rules}


def project(type_key, item, scope):
    """The 0.4 projection: the Stage 2 projection, except that a reference list absent from the provider item
    is absent from the projection (never an observed empty list). Raises ``S.ItemInvalid`` as the Stage 2 one."""
    native = S2.PROJECTORS[type_key](item, scope)
    field = REFERENCE_FIELDS.get(type_key)
    if field is not None and field not in item:
        del native[field]
    return native


def target_car(scope, type_key, arn):
    """The CAR of an in-scope ARN of ``type_key`` (``S2.Scope``), else ``None``."""
    if S2.arn_scope(arn, type_key) != (scope.partition, scope.region, scope.account):
        return None
    return C.format_car("aws", scope.partition, (scope.account, scope.region), type_key, arn)


def _car_edge(name, source_type, source_uid, target_type, target, evidence):
    return {"name": name, "source": {"type": source_type, "uid": source_uid},
            "target": {"type": target_type, "car": target}, "basis": "declared", "evidence": evidence}


def derive(objects, scope):
    objects = list(objects)
    edges = RL2.derive(objects)
    for type_key, native in objects:
        if type_key not in CAR_RULES or not isinstance(native, dict):
            continue
        uid = native.get(S2.SPECS[type_key].id_field)
        if not isinstance(uid, str) or not uid:
            continue
        for name, target_type, field, evidence in CAR_RULES[type_key]:
            values = native.get(field)
            cars = {target_car(scope, target_type, v) for v in (values if isinstance(values, list) else [])}
            for target in sorted(c for c in cars if c is not None):
                edges.append(_car_edge(name, type_key, uid, target_type, target, evidence))
    edges.sort(key=lambda e: (e["source"]["type"], e["source"]["uid"], e["name"],
                              e["target"].get("uid") or e["target"].get("car")))
    return edges
