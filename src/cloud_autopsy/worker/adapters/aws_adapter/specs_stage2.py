"""Reviewed AWS Stage 2 type specifications and projections (CA-MS-06 Stage 2 synthetic stage). Provisional.

Synthetic only, unreviewed. One ``Spec2`` per registered type of
``core/vectors/ca-resource-registry-0.2-aws-stage2.json``: the four EC2 types of ``specs`` (reused unchanged)
and four Stage 2 types:

``aws.autoscaling.group``   ``DescribeAutoScalingGroups`` (``NextToken``); identity ``AutoScalingGroupARN``
``aws.elbv2.loadBalancer``  ``DescribeLoadBalancers`` (``NextMarker``); identity ``LoadBalancerArn``
``aws.elbv2.targetGroup``   ``DescribeTargetGroups`` (``NextMarker``); identity ``TargetGroupArn``; instance
                            members from ``DescribeTargetHealth`` (one call per target group, no pagination)
``aws.rds.dbInstance``      ``DescribeDBInstances`` (``Marker``); identity ``DbiResourceId`` (D-S2-2)

**Identity and scope.** Every ARN a projection carries is parsed with a type-specific pattern and is in scope
only when partition, region and account equal the job's (``Scope``); otherwise the item is refused
(``partition_mismatch``, ``region_mismatch``, ``account_mismatch``). The Auto Scaling group ARN (with its group
UUID) and the ELBv2 ARNs (with their 16-hex suffix) are used as immutable identities under the synthetic
assumption ``ARN_IDENTITY_ASSUMPTION`` (not provider-verified). The RDS identity is ``DbiResourceId``, which AWS
documents as Region-unique and immutable; ``DBInstanceArn`` is projected only as a scope assertion and a
mutable, reusable alias (a recreated instance can reuse the name and ARN with a new ``DbiResourceId``), and
``DBInstanceIdentifier`` is checked against the ARN but never projected or used as identity.

**Projection.** Only the fields of ``ALLOWLIST`` leave the adapter. Never projected: DNS names, hosted-zone IDs,
load-balancer addresses, listeners, certificates, health-check paths and matchers, target descriptions, IP
and Lambda targets, RDS endpoints, master user names and secrets, KMS key IDs, monitoring roles, certificate
details, database names, ``PubliclyAccessible`` (deferred), tags, launch templates and configurations, warm
pools, scaling policies and activities, and every free-text field (``Reason``, ``Status``, descriptions).

**Enumerations** come from the AWS API references (recorded in ``docs/architecture/protocol-0.3/
aws-stage2-implementation.md``). An unknown value is never accepted by a permissive fallback: an unknown load
balancer state, RDS status or Auto Scaling lifecycle or health value refuses the item; an unknown target
health state or reason withholds that target. ``ENGINES`` is a conservative allowlist of official RDS
``Engine`` identifiers; Aurora, RDS Custom, Neptune and DocumentDB instances (``engine_excluded``) and any
other engine (``engine_unknown``) are not projected and make the inventory partial (``resource_type_unsupported``).
"""

import re
from dataclasses import dataclass

from . import specs as S

ASG, LOAD_BALANCER, TARGET_GROUP, DB_INSTANCE = ("aws.autoscaling.group", "aws.elbv2.loadBalancer",
                                                 "aws.elbv2.targetGroup", "aws.rds.dbInstance")
INSTANCE, VPC, SUBNET, SECURITY_GROUP = S.INSTANCE, S.VPC, S.SUBNET, S.SECURITY_GROUP
STAGE2_TYPES = (LOAD_BALANCER, TARGET_GROUP, ASG, DB_INSTANCE)

PARTITION = re.compile(r"aws(?:-[a-z]+){0,2}", re.ASCII)
_REGION = r"([a-z]{2}(?:-gov)?-[a-z]+-[0-9]{1,2})"
_HEAD = r"arn:(aws(?:-[a-z]+){0,2}):{service}:" + _REGION + r":([0-9]{12}):"
_ELB_NAME = r"([A-Za-z0-9](?:[A-Za-z0-9-]{0,30}[A-Za-z0-9])?)"
_UUID = r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"
ASG_NAME = re.compile(r"[A-Za-z0-9._-]{1,255}", re.ASCII)  # conservative subset of the documented name pattern
ARNS = {
    ASG: re.compile(_HEAD.replace("{service}", "autoscaling") + r"autoScalingGroup:(" + _UUID +
                    r"):autoScalingGroupName/([A-Za-z0-9._-]{1,255})", re.ASCII),
    LOAD_BALANCER: re.compile(_HEAD.replace("{service}", "elasticloadbalancing") + r"loadbalancer/(app|net|gwy)/" +
                              _ELB_NAME + r"/([0-9a-f]{16})", re.ASCII),
    TARGET_GROUP: re.compile(_HEAD.replace("{service}", "elasticloadbalancing") + r"targetgroup/" + _ELB_NAME +
                             r"/([0-9a-f]{16})", re.ASCII),
    DB_INSTANCE: re.compile(_HEAD.replace("{service}", "rds") + r"db:([a-z][a-z0-9-]{0,62})", re.ASCII),
}
DBI_RESOURCE_ID = re.compile(r"db-[A-Z0-9]{26}", re.ASCII)  # synthetic pattern; see DBI_PATTERN_ASSUMPTION
ARN_IDENTITY_ASSUMPTION = ("synthetic: an Auto Scaling group ARN (with its group UUID) and an ELBv2 ARN (with its "
                           "16-hex suffix) name one resource for its lifetime and are not reused by a recreated "
                           "resource of the same name")
DBI_PATTERN_ASSUMPTION = "synthetic: DbiResourceId is 'db-' followed by 26 upper-case letters or digits"

# Enumerations (AWS API references; see the module docstring).
LB_TYPES = {"application": "app", "network": "net", "gateway": "gwy"}
LB_SCHEMES = ("internal", "internet-facing")
LB_STATES = ("active", "active_impaired", "failed", "provisioning")
TG_TARGET_TYPES = ("alb", "instance", "ip", "lambda")
TG_PROTOCOLS = ("GENEVE", "HTTP", "HTTPS", "QUIC", "TCP", "TCP_QUIC", "TCP_UDP", "TLS", "UDP")
TARGET_REASONS = {  # TargetHealth State -> documented Reason values (healthy has none)
    "initial": ("Elb.InitialHealthChecking", "Elb.RegistrationInProgress"),
    "healthy": (),
    "unhealthy": ("Elb.InternalError", "Target.FailedHealthChecks", "Target.ResponseCodeMismatch",
                  "Target.Timeout"),
    "unused": ("Target.InvalidState", "Target.IpUnusable", "Target.NotInUse", "Target.NotRegistered"),
    "draining": ("Target.DeregistrationInProgress",),
    "unavailable": ("Elb.InternalError", "Target.HealthCheckDisabled"),
}
# ``unhealthy.draining`` is documented as a state without its own reasons: the unhealthy and draining reasons
# are admitted (UNHEALTHY_DRAINING_ASSUMPTION).
TARGET_REASONS["unhealthy.draining"] = TARGET_REASONS["unhealthy"] + TARGET_REASONS["draining"]
UNHEALTHY_DRAINING_ASSUMPTION = "synthetic: unhealthy.draining carries no reason or an unhealthy or draining reason"
ASG_LIFECYCLE_STATES = (
    "Detached", "Detaching", "EnteringStandby", "InService", "Pending", "Pending:Proceed", "Pending:Wait",
    "Quarantined", "ReplacingRootVolume", "ReplacingRootVolume:Proceed", "ReplacingRootVolume:Wait",
    "RootVolumeReplaced", "Standby", "Terminated", "Terminating", "Terminating:Proceed", "Terminating:Retained",
    "Terminating:Wait", "Warmed:Hibernated", "Warmed:Pending", "Warmed:Pending:Proceed", "Warmed:Pending:Retained",
    "Warmed:Pending:Wait", "Warmed:Running", "Warmed:Stopped", "Warmed:Terminated", "Warmed:Terminating",
    "Warmed:Terminating:Proceed", "Warmed:Terminating:Retained", "Warmed:Terminating:Wait")
ASG_HEALTH = ("Healthy", "Unhealthy")  # documented as descriptions, not as an enumeration (assumption recorded)
RDS_STATUSES = (
    "available", "backing-up", "configuring-enhanced-monitoring", "configuring-iam-database-auth",
    "configuring-log-exports", "converting-to-vpc", "creating", "delete-precheck", "deleting", "failed",
    "inaccessible-encryption-credentials", "inaccessible-encryption-credentials-recoverable", "incompatible-create",
    "incompatible-network", "incompatible-option-group", "incompatible-parameters", "incompatible-restore",
    "insufficient-capacity", "maintenance", "modifying", "moving-to-vpc", "rebooting",
    "replica-patched-pending-switchover", "renaming", "resetting-master-credentials", "restore-error", "starting",
    "stopped", "stopping", "storage-config-upgrade", "storage-full", "storage-initialization",
    "storage-optimization", "upgrade-failed", "upgrading")
# D-S2-3: official CreateDBInstance ``Engine`` identifiers of RDS for MySQL, PostgreSQL, MariaDB, Oracle, SQL
# Server and Db2. Nothing is inferred from a marketing name; nothing else is accepted.
ENGINES = ("db2-ae", "db2-ce", "db2-se", "mariadb", "mysql", "oracle-ee", "oracle-ee-cdb", "oracle-se2",
           "oracle-se2-cdb", "postgres", "sqlserver-dev-ee", "sqlserver-ee", "sqlserver-ex", "sqlserver-se",
           "sqlserver-web")
# Recognized but excluded (no documented engineering decision includes them): Aurora cluster topology, RDS
# Custom, Neptune and DocumentDB (DescribeDBInstances can return the last two).
EXCLUDED_ENGINES = re.compile(r"aurora(?:-[a-z]+)?|custom-[a-z0-9-]+|neptune|docdb", re.ASCII)
EXCLUDED_CODES = frozenset({"engine_excluded", "engine_unknown"})
ENGINE_VERSION = re.compile(r"[0-9A-Za-z][0-9A-Za-z._-]{0,63}", re.ASCII)
DB_CLASS = re.compile(r"db\.[a-z0-9]{1,16}\.[a-z0-9]{1,16}", re.ASCII)
MAX_MEMBERS = 1000          # PROVISIONAL: Auto Scaling group members per group
MAX_REFS = 16               # PROVISIONAL: subnets, security groups, target groups and load balancers per item
MAX_CAPACITY = 100_000      # PROVISIONAL: bound on min, max and desired capacity
MAX_TARGETS = 1000          # PROVISIONAL: targets per target group

# Closed catalogue: the reviewed EC2 operations plus exactly the five Stage 2 reads.
STAGE2_OPERATIONS = {
    "aws.autoscaling_describe_auto_scaling_groups": ("autoscaling", "DescribeAutoScalingGroups"),
    "aws.elbv2_describe_load_balancers": ("elasticloadbalancing", "DescribeLoadBalancers"),
    "aws.elbv2_describe_target_groups": ("elasticloadbalancing", "DescribeTargetGroups"),
    "aws.elbv2_describe_target_health": ("elasticloadbalancing", "DescribeTargetHealth"),
    "aws.rds_describe_db_instances": ("rds", "DescribeDBInstances"),
}
READ_OPERATIONS = dict(S.READ_OPERATIONS, **STAGE2_OPERATIONS)
TARGET_HEALTH_OPERATION = "aws.elbv2_describe_target_health"
EVENT_SOURCE = S.EVENT_SOURCE
# Write, connection, credential and secret-returning actions of the Stage 2 services. None may appear in a
# manifest, a permission template or a request (tests check every artefact).
FORBIDDEN_ACTIONS = S.FORBIDDEN_ACTIONS | frozenset({
    "autoscaling:CreateAutoScalingGroup", "autoscaling:UpdateAutoScalingGroup", "autoscaling:DeleteAutoScalingGroup",
    "autoscaling:SetDesiredCapacity", "autoscaling:AttachInstances", "autoscaling:DetachInstances",
    "autoscaling:DescribeLaunchConfigurations",     # launch configurations can return user data
    "ec2:DescribeLaunchTemplateVersions",            # launch template versions can return user data
    "elasticloadbalancing:CreateLoadBalancer", "elasticloadbalancing:DeleteLoadBalancer",
    "elasticloadbalancing:ModifyLoadBalancerAttributes", "elasticloadbalancing:RegisterTargets",
    "elasticloadbalancing:DeregisterTargets", "elasticloadbalancing:ModifyTargetGroup",
    "elasticloadbalancing:DescribeListenerCertificates",
    "rds:CreateDBInstance", "rds:DeleteDBInstance", "rds:ModifyDBInstance", "rds:RebootDBInstance",
    "rds:DownloadDBLogFilePortion", "rds:DownloadCompleteDBLogFile", "rds-db:connect", "rds-data:ExecuteStatement",
    "secretsmanager:DescribeSecret", "kms:GenerateDataKey",
})


def permission(operation):
    service, action = READ_OPERATIONS[operation]
    return f"{service}:{action}"


@dataclass(frozen=True)
class Spec2:
    type_key: str
    list_operation: str
    items_field: str
    token_field: str        # response field carrying the next pagination token
    id_field: str
    max_items: int


SPECS = {s.type_key: s for s in (
    *(Spec2(t.type_key, t.list_operation, t.items_field, "NextToken", t.id_field, t.max_items)
      for t in S.SPECS.values()),
    Spec2(ASG, "aws.autoscaling_describe_auto_scaling_groups", "AutoScalingGroups", "NextToken",
          "AutoScalingGroupARN", 500),
    Spec2(LOAD_BALANCER, "aws.elbv2_describe_load_balancers", "LoadBalancers", "NextMarker", "LoadBalancerArn", 500),
    Spec2(TARGET_GROUP, "aws.elbv2_describe_target_groups", "TargetGroups", "NextMarker", "TargetGroupArn", 1000),
    Spec2(DB_INSTANCE, "aws.rds_describe_db_instances", "DBInstances", "Marker", "DbiResourceId", 500),
)}
ORDER = S.ORDER + STAGE2_TYPES
ItemInvalid = S.ItemInvalid
text = S.text


@dataclass(frozen=True)
class Scope:
    """The trusted binding scope: partition, account and region (never taken from provider data)."""
    partition: str
    account: str
    region: str


def scoped(value, type_key, scope, invalid="reference_invalid"):
    """The ARN ``value`` of ``type_key`` when it is well formed and in ``scope``, else ``ItemInvalid``."""
    match = ARNS[type_key].fullmatch(value) if isinstance(value, str) else None
    if match is None:
        raise ItemInvalid(invalid)
    partition, region, account = match.group(1, 2, 3)
    if partition != scope.partition:
        raise ItemInvalid("partition_mismatch")
    if region != scope.region:
        raise ItemInvalid("region_mismatch")
    if account != scope.account:
        raise ItemInvalid("account_mismatch")
    return match


def arn_scope(value, type_key):
    """``(partition, region, account)`` of a well-formed ARN of ``type_key``, else ``None`` (no scope check)."""
    match = ARNS[type_key].fullmatch(value) if isinstance(value, str) else None
    return None if match is None else match.group(1, 2, 3)


def _int(value, lo, hi):
    return not isinstance(value, bool) and isinstance(value, int) and lo <= value <= hi


def _distinct(values):
    if len(set(values)) != len(values):
        raise ItemInvalid("field_invalid")
    return sorted(values)


def _ids(values, pattern, limit=MAX_REFS):
    if not isinstance(values, list) or len(values) > limit:
        raise ItemInvalid("field_invalid")
    out = []
    for value in values:
        if text(value, pattern) is None:
            raise ItemInvalid("reference_invalid")
        out.append(value)
    return _distinct(out)


def _subnet_list(value):
    """``VPCZoneIdentifier``: comma-separated subnet IDs, kept as the provider wrote them once validated."""
    if value is None or value == "":
        return None
    if not isinstance(value, str) or len(value) > 5000:
        raise ItemInvalid("field_invalid")
    parts = value.split(",")
    if len(parts) > MAX_REFS:
        raise ItemInvalid("field_invalid")
    _ids(parts, S.IDS[SUBNET])
    return value


def project_asg(item, scope):
    match = scoped(item.get("AutoScalingGroupARN"), ASG, scope, "id_invalid")
    if item.get("AutoScalingGroupName") != match.group(5):
        raise ItemInvalid("field_invalid")  # the group name must be the ARN's
    sizes = tuple(item.get(k) for k in ("MinSize", "MaxSize", "DesiredCapacity"))
    if not all(_int(v, 0, MAX_CAPACITY) for v in sizes) or not sizes[0] <= sizes[2] <= sizes[1]:
        raise ItemInvalid("field_invalid")
    members = item.get("Instances", [])
    if not isinstance(members, list) or len(members) > MAX_MEMBERS:
        raise ItemInvalid("field_invalid")
    out_members = []
    for member in members:
        if not isinstance(member, dict):
            raise ItemInvalid("field_invalid")
        iid = text(member.get("InstanceId"), S.IDS[INSTANCE])
        if iid is None:
            raise ItemInvalid("reference_invalid")
        if member.get("LifecycleState") not in ASG_LIFECYCLE_STATES or member.get("HealthStatus") not in ASG_HEALTH:
            raise ItemInvalid("state_unknown")
        if not S.az_in_region(member.get("AvailabilityZone"), scope.region):
            raise ItemInvalid("region_mismatch")
        out_members.append({"InstanceId": iid, "LifecycleState": member["LifecycleState"],
                            "HealthStatus": member["HealthStatus"]})
    _distinct([m["InstanceId"] for m in out_members])
    groups = item.get("TargetGroupARNs", [])
    if not isinstance(groups, list) or len(groups) > MAX_REFS:
        raise ItemInvalid("field_invalid")
    arns = _distinct([scoped(g, TARGET_GROUP, scope).group(0) for g in groups])
    out = {"AutoScalingGroupARN": match.group(0), "MinSize": sizes[0], "MaxSize": sizes[1],
           "DesiredCapacity": sizes[2], "Instances": sorted(out_members, key=lambda m: m["InstanceId"]),
           "TargetGroupARNs": arns}
    subnets = _subnet_list(item.get("VPCZoneIdentifier"))
    if subnets is not None:
        out["VPCZoneIdentifier"] = subnets
    return out


def project_load_balancer(item, scope):
    match = scoped(item.get("LoadBalancerArn"), LOAD_BALANCER, scope, "id_invalid")
    kind, scheme, state = item.get("Type"), item.get("Scheme"), item.get("State")
    if LB_TYPES.get(kind) != match.group(4) or scheme not in LB_SCHEMES or not isinstance(state, dict):
        raise ItemInvalid("field_invalid")
    if state.get("Code") not in LB_STATES:
        raise ItemInvalid("state_unknown")
    vpc = text(item.get("VpcId"), S.IDS[VPC])
    zones = item.get("AvailabilityZones")
    if vpc is None or not isinstance(zones, list) or not 1 <= len(zones) <= MAX_REFS:
        raise ItemInvalid("field_invalid")
    out_zones = []
    for zone in zones:
        if not isinstance(zone, dict):
            raise ItemInvalid("field_invalid")
        subnet = text(zone.get("SubnetId"), S.IDS[SUBNET])
        if subnet is None:
            raise ItemInvalid("reference_invalid")
        if not S.az_in_region(zone.get("ZoneName"), scope.region):
            raise ItemInvalid("region_mismatch")
        out_zones.append({"SubnetId": subnet, "ZoneName": zone["ZoneName"]})
    _distinct([z["SubnetId"] for z in out_zones])
    out = {"LoadBalancerArn": match.group(0), "Type": kind, "Scheme": scheme, "State": {"Code": state["Code"]},
           "VpcId": vpc, "AvailabilityZones": sorted(out_zones, key=lambda z: z["SubnetId"])}
    if "SecurityGroups" in item:
        out["SecurityGroups"] = _ids(item["SecurityGroups"], S.IDS[SECURITY_GROUP])
    return out


def project_target_group(item, scope):
    match = scoped(item.get("TargetGroupArn"), TARGET_GROUP, scope, "id_invalid")
    name, target_type = item.get("TargetGroupName"), item.get("TargetType")
    if name != match.group(4) or target_type not in TG_TARGET_TYPES:
        raise ItemInvalid("field_invalid")
    out = {"TargetGroupArn": match.group(0), "TargetType": target_type}
    if item.get("Protocol") is not None:
        if item["Protocol"] not in TG_PROTOCOLS:
            raise ItemInvalid("field_invalid")
        out["Protocol"] = item["Protocol"]
    if item.get("Port") is not None:
        if not _int(item["Port"], 1, 65535):
            raise ItemInvalid("field_invalid")
        out["Port"] = item["Port"]
    if item.get("VpcId") is not None:
        vpc = text(item["VpcId"], S.IDS[VPC])
        if vpc is None:
            raise ItemInvalid("reference_invalid")
        out["VpcId"] = vpc
    elif target_type != "lambda":
        raise ItemInvalid("field_invalid")  # every non-Lambda target group lives in a VPC
    balancers = item.get("LoadBalancerArns", [])
    if not isinstance(balancers, list) or len(balancers) > MAX_REFS:
        raise ItemInvalid("field_invalid")
    out["LoadBalancerArns"] = _distinct([scoped(b, LOAD_BALANCER, scope).group(0) for b in balancers])
    return out


def project_target(entry):
    """One ``TargetHealthDescriptions[]`` entry of an instance target group: ``{"Id", "State"[, "Port",
    "Reason"]}``, or ``ItemInvalid`` (the target is withheld). ``Description``, the health-check port, the
    target's zone and anomaly data are never projected."""
    if not isinstance(entry, dict) or not isinstance(entry.get("Target"), dict) or \
            not isinstance(entry.get("TargetHealth"), dict):
        raise ItemInvalid("target_invalid")
    target, health = entry["Target"], entry["TargetHealth"]
    iid = text(target.get("Id"), S.IDS[INSTANCE])
    if iid is None:
        raise ItemInvalid("target_invalid")
    state, reason = health.get("State"), health.get("Reason")
    if state not in TARGET_REASONS or (reason is not None and reason not in TARGET_REASONS[state]):
        raise ItemInvalid("target_state_unknown")
    out = {"Id": iid, "State": state}
    if target.get("Port") is not None:
        if not _int(target["Port"], 1, 65535):
            raise ItemInvalid("target_invalid")
        out["Port"] = target["Port"]
    if reason is not None:
        out["Reason"] = reason
    return out


def project_db_instance(item, scope):
    dbi = text(item.get("DbiResourceId"), DBI_RESOURCE_ID)
    if dbi is None:
        raise ItemInvalid("id_invalid")
    engine = item.get("Engine")
    if not isinstance(engine, str) or engine not in ENGINES:
        raise ItemInvalid("engine_excluded" if isinstance(engine, str) and EXCLUDED_ENGINES.fullmatch(engine)
                          else "engine_unknown")
    match = scoped(item.get("DBInstanceArn"), DB_INSTANCE, scope)
    ident = item.get("DBInstanceIdentifier")
    if not isinstance(ident, str) or ident.lower() != match.group(4):
        raise ItemInvalid("field_invalid")  # the identifier must be the ARN's (identifiers are stored lower-case)
    version, klass, status, multi = (item.get(k) for k in ("EngineVersion", "DBInstanceClass", "DBInstanceStatus",
                                                            "MultiAZ"))
    if text(version, ENGINE_VERSION) is None or text(klass, DB_CLASS) is None or not isinstance(multi, bool):
        raise ItemInvalid("field_invalid")
    if status not in RDS_STATUSES:
        raise ItemInvalid("state_unknown")
    out = {"DbiResourceId": dbi, "DBInstanceArn": match.group(0), "Engine": engine, "EngineVersion": version,
           "DBInstanceClass": klass, "DBInstanceStatus": status, "MultiAZ": multi}
    if item.get("AvailabilityZone") is not None:
        if not S.az_in_region(item["AvailabilityZone"], scope.region):
            raise ItemInvalid("region_mismatch")
        out["AvailabilityZone"] = item["AvailabilityZone"]
    group = item.get("DBSubnetGroup")
    if group is not None:
        if not isinstance(group, dict):
            raise ItemInvalid("field_invalid")
        vpc = text(group.get("VpcId"), S.IDS[VPC])
        subnets = group.get("Subnets", [])
        if vpc is None or not isinstance(subnets, list) or len(subnets) > MAX_REFS:
            raise ItemInvalid("field_invalid")
        ids = _ids([s.get("SubnetIdentifier") if isinstance(s, dict) else None for s in subnets], S.IDS[SUBNET])
        out["DBSubnetGroup"] = {"VpcId": vpc, "Subnets": [{"SubnetIdentifier": s} for s in ids]}
    groups = item.get("VpcSecurityGroups", [])
    if not isinstance(groups, list):
        raise ItemInvalid("field_invalid")
    ids = _ids([g.get("VpcSecurityGroupId") if isinstance(g, dict) else None for g in groups],
               S.IDS[SECURITY_GROUP])
    out["VpcSecurityGroups"] = [{"VpcSecurityGroupId": g} for g in ids]
    return out


PROJECTORS = {ASG: project_asg, LOAD_BALANCER: project_load_balancer, TARGET_GROUP: project_target_group,
              DB_INSTANCE: project_db_instance}


# --------------------------------------------------------------------------------------------- host allowlist

def _arn_of(type_key):
    return lambda v: isinstance(v, str) and ARNS[type_key].fullmatch(v) is not None


def _list_of(check, limit=MAX_REFS):
    return lambda v: isinstance(v, list) and len(v) <= limit and all(check(x) for x in v) and \
        len({repr(x) for x in v}) == len(v)


def _object(fields, required):
    return lambda v: S._shape(v, fields) and set(required) <= set(v)


def _cap(v):
    return _int(v, 0, MAX_CAPACITY)


def _port(v):
    return _int(v, 1, 65535)


def _zone(v):
    return isinstance(v, str) and len(v) <= 32


def _subnets_text(v):
    try:
        return _subnet_list(v) == v and v is not None
    except ItemInvalid:
        return False


def _target(v):
    if not _object({"Id": S._is_str(S.IDS[INSTANCE]), "State": S._one_of(tuple(TARGET_REASONS)), "Port": _port,
                    "Reason": lambda r: isinstance(r, str)}, ("Id", "State"))(v):
        return False
    return v.get("Reason") is None and "Reason" not in v or v.get("Reason") in TARGET_REASONS[v["State"]]


ALLOWLIST = dict(S.ALLOWLIST, **{
    ASG: {"AutoScalingGroupARN": _arn_of(ASG), "MinSize": _cap, "MaxSize": _cap, "DesiredCapacity": _cap,
          "Instances": _list_of(_object({"InstanceId": S._is_str(S.IDS[INSTANCE]),
                                         "LifecycleState": S._one_of(ASG_LIFECYCLE_STATES),
                                         "HealthStatus": S._one_of(ASG_HEALTH)},
                                        ("InstanceId", "LifecycleState", "HealthStatus")), MAX_MEMBERS),
          "TargetGroupARNs": _list_of(_arn_of(TARGET_GROUP)), "VPCZoneIdentifier": _subnets_text},
    LOAD_BALANCER: {"LoadBalancerArn": _arn_of(LOAD_BALANCER), "Type": S._one_of(tuple(LB_TYPES)),
                    "Scheme": S._one_of(LB_SCHEMES),
                    "State": _object({"Code": S._one_of(LB_STATES)}, ("Code",)), "VpcId": S._is_str(S.IDS[VPC]),
                    "AvailabilityZones": _list_of(_object({"SubnetId": S._is_str(S.IDS[SUBNET]), "ZoneName": _zone},
                                                          ("SubnetId", "ZoneName"))),
                    "SecurityGroups": _list_of(S._is_str(S.IDS[SECURITY_GROUP]))},
    TARGET_GROUP: {"TargetGroupArn": _arn_of(TARGET_GROUP), "TargetType": S._one_of(TG_TARGET_TYPES),
                   "Protocol": S._one_of(TG_PROTOCOLS), "Port": _port, "VpcId": S._is_str(S.IDS[VPC]),
                   "LoadBalancerArns": _list_of(_arn_of(LOAD_BALANCER)), "Targets": _list_of(_target, MAX_TARGETS)},
    DB_INSTANCE: {"DbiResourceId": S._is_str(DBI_RESOURCE_ID), "DBInstanceArn": _arn_of(DB_INSTANCE),
                  "Engine": S._one_of(ENGINES), "EngineVersion": S._is_str(ENGINE_VERSION),
                  "DBInstanceClass": S._is_str(DB_CLASS), "DBInstanceStatus": S._one_of(RDS_STATUSES),
                  "MultiAZ": lambda v: isinstance(v, bool), "AvailabilityZone": _zone,
                  "DBSubnetGroup": _object({"VpcId": S._is_str(S.IDS[VPC]),
                                            "Subnets": _list_of(_object({"SubnetIdentifier": S._is_str(S.IDS[SUBNET])},
                                                                        ("SubnetIdentifier",)))},
                                           ("VpcId", "Subnets")),
                  "VpcSecurityGroups": _list_of(_object({"VpcSecurityGroupId": S._is_str(S.IDS[SECURITY_GROUP])},
                                                        ("VpcSecurityGroupId",)))},
})
INVENTORY_FIELDS = dict(S.INVENTORY_FIELDS, **{
    ASG: frozenset({"AutoScalingGroupARN", "MinSize", "MaxSize", "DesiredCapacity", "Instances", "TargetGroupARNs"}),
    LOAD_BALANCER: frozenset({"LoadBalancerArn", "Type", "Scheme", "State", "VpcId", "AvailabilityZones"}),
    TARGET_GROUP: frozenset({"TargetGroupArn", "TargetType", "LoadBalancerArns"}),
    DB_INSTANCE: frozenset({"DbiResourceId", "DBInstanceArn", "Engine", "EngineVersion", "DBInstanceClass",
                            "DBInstanceStatus", "MultiAZ", "VpcSecurityGroups"}),
})
# Every ARN-valued field of a projection, for the host's scope check: (field, nested field or None, type).
SCOPED_FIELDS = {
    ASG: (("AutoScalingGroupARN", None, ASG), ("TargetGroupARNs", None, TARGET_GROUP)),
    LOAD_BALANCER: (("LoadBalancerArn", None, LOAD_BALANCER),),
    TARGET_GROUP: (("TargetGroupArn", None, TARGET_GROUP), ("LoadBalancerArns", None, LOAD_BALANCER)),
    DB_INSTANCE: (("DBInstanceArn", None, DB_INSTANCE),),
}
ZONE_FIELDS = {LOAD_BALANCER: ("AvailabilityZones", "ZoneName"), DB_INSTANCE: ("AvailabilityZone", None)}


def conforms(type_key, native):
    """Platform check: only the type's projected fields with their reviewed shapes, and the identifier. A
    change may carry the identifier alone."""
    spec = SPECS.get(type_key)
    if spec is None or not S._shape(native, ALLOWLIST[type_key]):
        return False
    if type_key == TARGET_GROUP and "Targets" in native and native.get("TargetType") != "instance":
        return False  # members are projected for instance target groups only
    return spec.id_field in native


def targets_observed(native):
    """Host check behind ``relationships_observed`` for a target group (B-2). False when the accepted projection
    itself shows that member discovery was incomplete: a non-instance target type (identities unsupported), no
    ``Targets`` (not acquired, failed or skipped: absence is never "no targets"), a list at the ``MAX_TARGETS``
    bound (a truncated list cannot be told from a full one), or two entries for one ``(Id, Port)`` with different
    readings (contradictory). An observed empty list passes. Structural only: an adapter that omits targets, or
    fabricates a well-formed list, is not detected here (``coverage_verified`` stays false)."""
    if native.get("TargetType") != "instance":
        return False
    targets = native.get("Targets")
    if not isinstance(targets, list) or len(targets) >= MAX_TARGETS:
        return False
    keys = [(t.get("Id"), t.get("Port", 0)) for t in targets if isinstance(t, dict)]
    return len(keys) == len(targets) == len(set(keys))


def in_scope(type_key, native, scope):
    """Host check: every ARN of a conforming projection is in the trusted scope, every zone in its region."""
    for field, _nested, target in SCOPED_FIELDS.get(type_key, ()):
        values = native.get(field)
        for value in values if isinstance(values, list) else ([] if values is None else [values]):
            if arn_scope(value, target) != (scope.partition, scope.region, scope.account):
                return False
    zones = ZONE_FIELDS.get(type_key)
    if zones is not None:
        value = native.get(zones[0])
        if value is None:
            values = []
        elif zones[1]:
            values = [z.get(zones[1]) for z in value]
        else:
            values = [value]
        if not all(S.az_in_region(z, scope.region) for z in values):
            return False
    return True


def is_inventory(type_key, operation, native):
    spec = SPECS.get(type_key)
    return spec is not None and operation == spec.list_operation and isinstance(native, dict) and \
        INVENTORY_FIELDS[type_key] <= set(native)


def is_change(type_key, operation, native):
    """Host check: a change is CloudTrail evidence (or, for an EC2 instance, an observed state) and names the
    resource's identifier only."""
    spec = SPECS.get(type_key)
    if spec is None or not isinstance(native, dict) or set(native) != {spec.id_field}:
        return False
    if type_key == INSTANCE:
        return operation in (EVENT_SOURCE, spec.list_operation)
    return type_key in STAGE2_TYPES and operation == EVENT_SOURCE
