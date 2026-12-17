"""Relationship derivation for the AWS EC2 types (CA-MS-06 Tier 1 synthetic stage). Pure; provisional.

``derive(objects)`` returns every edge implied by the reference fields of accepted projections, in the
``ca-adapter-protocol/0.2`` relationship shape. The adapter and the platform profile call the same function,
and the platform rejects any adapter edge it does not derive identically.

Edges have basis ``declared``: the provider object names the target (``SubnetId``, ``VpcId``,
``SecurityGroups[].GroupId``). They are structural evidence only: an edge is not evidence of connectivity,
reachability or causation. A target that was not listed in the same job is still named by identifier (its
identity is derived from the trusted binding), so an edge never proves that the target exists.
"""

from . import specs as S

RULES = {
    S.INSTANCE: (("in_subnet", S.SUBNET, "SubnetId", "instance.subnetId"),
                 ("in_vpc", S.VPC, "VpcId", "instance.vpcId"),
                 ("uses_security_group", S.SECURITY_GROUP, "SecurityGroups", "instance.securityGroups")),
    S.SUBNET: (("in_vpc", S.VPC, "VpcId", "subnet.vpcId"),),
    S.SECURITY_GROUP: (("in_vpc", S.VPC, "VpcId", "securityGroup.vpcId"),),
}


def _edge(name, source_type, source_uid, target_type, target_uid, evidence):
    return {"name": name, "source": {"type": source_type, "uid": source_uid},
            "target": {"type": target_type, "uid": target_uid, "name": None, "namespace": None},
            "basis": "declared", "evidence": evidence}


def derive(objects):
    edges = []
    for type_key, native in objects:
        spec = S.SPECS.get(type_key)
        if spec is None or not isinstance(native, dict):
            continue
        uid = S.text(native.get(spec.id_field), S.IDS[type_key])
        if uid is None:
            continue
        for name, target_type, field, evidence in RULES.get(type_key, ()):
            value = native.get(field)
            if field == "SecurityGroups":
                targets = [S.text(g.get("GroupId"), S.IDS[target_type]) for g in value
                           if isinstance(g, dict)] if isinstance(value, list) else []
            else:
                targets = [S.text(value, S.IDS[target_type])]
            for target in sorted({t for t in targets if t is not None}):
                edges.append(_edge(name, type_key, uid, target_type, target, evidence))
    edges.sort(key=lambda e: (e["source"]["type"], e["source"]["uid"], e["name"], e["target"]["uid"]))
    return edges
