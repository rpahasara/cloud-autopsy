"""Relationship derivation for the AWS Stage 2 types (CA-MS-06 Stage 2 synthetic stage). Pure; provisional.

``derive(objects)`` returns every edge implied by the reference fields of accepted projections, in the protocol
relationship shape. The adapter and the trusted Stage 2 profile call the same function, and the host rejects
any adapter edge it does not derive identically. The EC2 rules are ``relationships.RULES`` unchanged.

Edges have basis ``declared`` (the provider object names the target). They are structural evidence only, never
connectivity, reachability, health or causation, and a named target is never proof that it exists.

**Supported subset.** Relationship completeness is relative to these rules only:

* Auto Scaling group: ``has_member`` (``Instances[].InstanceId``) and ``in_subnet`` (``VPCZoneIdentifier``).
  Launch templates, classic load balancers, warm pools and policies are out of scope.
* Load balancer: ``in_vpc``, ``in_subnet`` (``AvailabilityZones[].SubnetId``), ``uses_security_group``.
  Listeners are out of scope.
* Target group: ``in_vpc`` and ``has_target`` (instance targets from ``DescribeTargetHealth``). IP, Lambda and
  ALB targets are withheld: the adapter never claims complete relationships for such a group.
* RDS DB instance: ``in_vpc`` and ``in_subnet`` (``DBSubnetGroup``), ``uses_security_group``
  (``VpcSecurityGroups``).

**Blocker B-1 (recorded, not worked around).** A relationship target ``uid`` must match the protocol pattern
``[A-Za-z0-9][A-Za-z0-9._:-]{0,127}``, which cannot hold an ARN (``/``). The associations Auto Scaling group to
target group and target group to load balancer therefore cannot be represented as edges; they are projected as
scope-checked ARN attributes (``TargetGroupARNs``, ``LoadBalancerArns``) and are outside the supported subset.
"""

from . import relationships as RL
from . import specs_stage2 as S2

S = RL.S
RULES = dict(RL.RULES, **{
    S2.ASG: (("has_member", S.INSTANCE, ("Instances", "InstanceId"), "autoScalingGroup.instances"),
             ("in_subnet", S.SUBNET, ("VPCZoneIdentifier", ","), "autoScalingGroup.vpcZoneIdentifier")),
    S2.LOAD_BALANCER: (("in_vpc", S.VPC, ("VpcId", None), "loadBalancer.vpcId"),
                       ("in_subnet", S.SUBNET, ("AvailabilityZones", "SubnetId"), "loadBalancer.availabilityZones"),
                       ("uses_security_group", S.SECURITY_GROUP, ("SecurityGroups", ""),
                        "loadBalancer.securityGroups")),
    S2.TARGET_GROUP: (("in_vpc", S.VPC, ("VpcId", None), "targetGroup.vpcId"),
                      ("has_target", S.INSTANCE, ("Targets", "Id"), "targetGroup.targetHealth")),
    S2.DB_INSTANCE: (("in_vpc", S.VPC, ("DBSubnetGroup", "VpcId"), "dbInstance.dbSubnetGroup.vpcId"),
                     ("in_subnet", S.SUBNET, ("DBSubnetGroup", "Subnets"), "dbInstance.dbSubnetGroup.subnets"),
                     ("uses_security_group", S.SECURITY_GROUP, ("VpcSecurityGroups", "VpcSecurityGroupId"),
                      "dbInstance.vpcSecurityGroups")),
})


def _values(native, path):
    """Candidate target identifiers at ``path`` (a Stage 2 rule path), unvalidated."""
    field, sub = path
    value = native.get(field)
    if sub is None:
        return [value]
    if sub == ",":
        return value.split(",") if isinstance(value, str) else []
    if sub == "":
        return value if isinstance(value, list) else []
    if field == "DBSubnetGroup":
        if not isinstance(value, dict):
            return []
        if sub == "VpcId":
            return [value.get("VpcId")]
        subnets = value.get("Subnets")
        return [s.get("SubnetIdentifier") for s in subnets if isinstance(s, dict)] if isinstance(subnets, list) else []
    return [v.get(sub) for v in value if isinstance(v, dict)] if isinstance(value, list) else []


def derive(objects):
    objects = list(objects)
    edges = RL.derive([(t, n) for t, n in objects if t in RL.RULES])
    for type_key, native in objects:
        if type_key not in S2.STAGE2_TYPES or not isinstance(native, dict):
            continue
        spec = S2.SPECS[type_key]
        uid = native.get(spec.id_field)
        if not isinstance(uid, str) or not uid:
            continue
        for name, target_type, path, evidence in RULES[type_key]:
            targets = {S.text(v, S.IDS[target_type]) for v in _values(native, path)}
            for target in sorted(t for t in targets if t is not None):
                edges.append(RL._edge(name, type_key, uid, target_type, target, evidence))
    edges.sort(key=lambda e: (e["source"]["type"], e["source"]["uid"], e["name"], e["target"]["uid"]))
    return edges
