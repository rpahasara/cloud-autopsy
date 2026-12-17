"""Reviewed AWS EC2 type specifications and projections (CA-MS-06 Tier 1 synthetic stage). Provisional.

One ``Spec`` per registered type of ``core/vectors/ca-resource-registry-0.2-aws-ec2.json``. Each spec names
the single read operation that lists the type, the SDK-shaped response field holding the items, the
identifier pattern and the **projection**: the only fields of a provider object that may leave the adapter.
Everything else (tags, key names, IP addresses, network interfaces, block devices, IAM instance profile ARNs,
security-group rules, descriptions, user data, ``CloudTrailEvent`` request parameters and identities) is
dropped and only counted.

``conforms(type_key, native)`` is the platform-side allowlist check (``app/aws_profile.py``): a native
object may hold only projected fields, each with its reviewed shape. It never trusts the adapter's output.

``READ_OPERATIONS`` is the adapter's closed catalogue of AWS API actions. Only Describe/Lookup actions are
in it; ``FORBIDDEN_ACTIONS`` lists write and secret-returning actions that must never appear in a manifest,
a permission template or a request (checked by tests). Nothing here is an IAM authorization test: real IAM
denial is verified only in a separately authorized sandbox account (CA-FEAT-PSEC-002, V3).
"""

import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

INSTANCE, VPC, SUBNET, SECURITY_GROUP = "aws.ec2.instance", "aws.ec2.vpc", "aws.ec2.subnet", "aws.ec2.securityGroup"

ACCOUNT = re.compile(r"[0-9]{12}", re.ASCII)
REGION = re.compile(r"[a-z]{2}(?:-gov)?-[a-z]+-[0-9]{1,2}", re.ASCII)
_HEX_ID = r"[0-9a-f]{8}(?:[0-9a-f]{9})?"
IDS = {INSTANCE: re.compile(r"i-" + _HEX_ID, re.ASCII), VPC: re.compile(r"vpc-" + _HEX_ID, re.ASCII),
       SUBNET: re.compile(r"subnet-" + _HEX_ID, re.ASCII), SECURITY_GROUP: re.compile(r"sg-" + _HEX_ID, re.ASCII)}
INSTANCE_TYPE = re.compile(r"[a-z][a-z0-9-]{0,15}\.[a-z0-9]{1,16}", re.ASCII)
CIDR = re.compile(r"(?:25[0-5]|2[0-4][0-9]|1?[0-9]?[0-9])(?:\.(?:25[0-5]|2[0-4][0-9]|1?[0-9]?[0-9])){3}/(?:3[0-2]|[12]?[0-9])",
                  re.ASCII)
GROUP_NAME = re.compile(r"[A-Za-z0-9 ._\-:/()#,@\[\]+=&;{}!$*]{1,255}", re.ASCII)
TIMESTAMP = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,6})?Z", re.ASCII)
INSTANCE_STATES = ("pending", "running", "shutting-down", "stopped", "stopping", "terminated")
VPC_STATES = ("available", "pending")
SUBNET_STATES = ("available", "pending", "unavailable", "failed", "failed-insufficient-capacity")
# Health: EC2 status-check values, plus ``unknown`` when no status evidence was obtained. Unknown is never healthy.
HEALTH_VALUES = ("impaired", "initializing", "insufficient-data", "not-applicable", "ok", "unknown")

# Closed catalogue: protocol operation -> (service, API action). Read-only actions only.
READ_OPERATIONS = {
    "aws.ec2_describe_instances": ("ec2", "DescribeInstances"),
    "aws.ec2_describe_instance_status": ("ec2", "DescribeInstanceStatus"),
    "aws.ec2_describe_vpcs": ("ec2", "DescribeVpcs"),
    "aws.ec2_describe_subnets": ("ec2", "DescribeSubnets"),
    "aws.ec2_describe_security_groups": ("ec2", "DescribeSecurityGroups"),
    "aws.cloudtrail_lookup_events": ("cloudtrail", "LookupEvents"),
}
EVENT_SOURCE = "aws.cloudtrail_lookup_events"
STATUS_OPERATION = "aws.ec2_describe_instance_status"
# Write and secret-returning actions. None may be represented in this adapter (tests check every artefact).
FORBIDDEN_ACTIONS = frozenset({
    "ec2:RunInstances", "ec2:TerminateInstances", "ec2:StopInstances", "ec2:StartInstances",
    "ec2:RebootInstances", "ec2:ModifyInstanceAttribute", "ec2:CreateSecurityGroup",
    "ec2:AuthorizeSecurityGroupIngress", "ec2:DeleteVpc", "ec2:CreateTags",
    "ec2:GetPasswordData",               # returns the (encrypted) Windows administrator password
    "ec2:DescribeInstanceAttribute",     # can return userData, which often holds secrets
    "ec2:GetConsoleOutput", "ec2:GetConsoleScreenshot", "ec2:GetLaunchTemplateData",
    "secretsmanager:GetSecretValue", "ssm:GetParameter", "ssm:GetParameters", "ssm:GetParametersByPath",
    "kms:Decrypt", "iam:CreateAccessKey", "sts:GetSessionToken", "sts:AssumeRole",
    "cloudtrail:StopLogging", "cloudtrail:DeleteTrail", "cloudtrail:UpdateTrail",
})


def permission(operation):
    service, action = READ_OPERATIONS[operation]
    return f"{service}:{action}"


@dataclass(frozen=True)
class Spec:
    type_key: str
    list_operation: str
    items_field: str        # SDK-shaped response field holding the page's items
    id_field: str
    max_items: int


SPECS = {s.type_key: s for s in (
    Spec(INSTANCE, "aws.ec2_describe_instances", "Reservations", "InstanceId", 1000),
    Spec(VPC, "aws.ec2_describe_vpcs", "Vpcs", "VpcId", 200),
    Spec(SUBNET, "aws.ec2_describe_subnets", "Subnets", "SubnetId", 500),
    Spec(SECURITY_GROUP, "aws.ec2_describe_security_groups", "SecurityGroups", "GroupId", 500),
)}
# Fixed processing order: network types first, so that instance projections can be cross-checked.
ORDER = (VPC, SUBNET, SECURITY_GROUP, INSTANCE)


class ItemInvalid(Exception):
    """A provider item that cannot be projected. ``code`` is a fixed identifier; no provider value is kept."""

    def __init__(self, code):
        super().__init__(code)
        self.code = code


def text(value, pattern):
    """``value`` if it is a string fully matching ``pattern``; checked before any use as a key."""
    return value if isinstance(value, str) and pattern.fullmatch(value) else None


_UNIX_EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)


@dataclass(frozen=True)
class Timestamp:
    """A provider UTC timestamp at its **stated** precision (AWS-GPT-001).

    ``micros`` is the stated instant in microseconds since the Unix epoch and ``unit`` the width, in
    microseconds, of its last stated digit (1 s for ``...:05Z``, 1 ms for ``...:05.123Z``). The timestamp
    denotes the interval ``[micros, micros + unit)``: missing digits are never filled in, so no precision is
    fabricated. Comparisons are numeric, never lexical, so ``10.5Z`` and ``10.500Z`` are the same instant.
    """
    micros: int
    unit: int

    def overlaps(self, start_us, end_us):
        """True when the stated interval meets the closed window ``[start_us, end_us]``."""
        return self.micros <= end_us and self.micros + self.unit > start_us

    def consistent(self, other):
        """True when two statements of one event's time can denote the same instant (intervals overlap)."""
        return self.micros < other.micros + other.unit and other.micros < self.micros + self.unit


def parse_timestamp(value):
    """``Timestamp`` for ``YYYY-MM-DDTHH:MM:SS[.f{1,6}]Z`` with a valid calendar date and time, else ``None``.

    Leap seconds (``:60``), hour 24, impossible dates and any offset other than ``Z`` are refused."""
    if not isinstance(value, str) or not TIMESTAMP.fullmatch(value):
        return None
    try:
        whole = datetime.strptime(value[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)
    except ValueError:
        return None
    fraction = value[20:-1] if value[19] == "." else ""
    micros = (whole - _UNIX_EPOCH) // timedelta(microseconds=1) + (int(fraction.ljust(6, "0")) if fraction else 0)
    return Timestamp(micros, 10 ** (6 - len(fraction)))


def valid_timestamp(value):
    return parse_timestamp(value) is not None


def az_in_region(az, region):
    return isinstance(az, str) and len(az) == len(region) + 1 and az.startswith(region) and az[-1].isalpha() \
        and az[-1].islower()


def _owner(item, account):
    owner = item.get("OwnerId")
    if not isinstance(owner, str) or not ACCOUNT.fullmatch(owner):
        raise ItemInvalid("owner_invalid")
    if owner != account:
        raise ItemInvalid("account_mismatch")


def _optional_id(item, field, type_key):
    if field not in item or item[field] is None:
        return None
    value = text(item[field], IDS[type_key])
    if value is None:
        raise ItemInvalid("reference_invalid")
    return value


def project_vpc(item, account, region):
    _owner(item, account)
    vpc_id = text(item.get("VpcId"), IDS[VPC])
    if vpc_id is None:
        raise ItemInvalid("id_invalid")
    cidr, state, default = item.get("CidrBlock"), item.get("State"), item.get("IsDefault")
    if text(cidr, CIDR) is None or state not in VPC_STATES or not isinstance(default, bool):
        raise ItemInvalid("field_invalid")
    return {"VpcId": vpc_id, "CidrBlock": cidr, "State": state, "IsDefault": default}


def project_subnet(item, account, region):
    _owner(item, account)
    subnet_id = text(item.get("SubnetId"), IDS[SUBNET])
    if subnet_id is None:
        raise ItemInvalid("id_invalid")
    vpc_id = _optional_id(item, "VpcId", VPC)
    az, cidr, state = item.get("AvailabilityZone"), item.get("CidrBlock"), item.get("State")
    if vpc_id is None or text(cidr, CIDR) is None or state not in SUBNET_STATES:
        raise ItemInvalid("field_invalid")
    if not az_in_region(az, region):
        raise ItemInvalid("region_mismatch")
    return {"SubnetId": subnet_id, "VpcId": vpc_id, "CidrBlock": cidr, "AvailabilityZone": az, "State": state}


def project_security_group(item, account, region):
    _owner(item, account)
    group_id = text(item.get("GroupId"), IDS[SECURITY_GROUP])
    if group_id is None:
        raise ItemInvalid("id_invalid")
    name, vpc_id = item.get("GroupName"), _optional_id(item, "VpcId", VPC)
    if text(name, GROUP_NAME) is None or vpc_id is None:
        raise ItemInvalid("field_invalid")
    return {"GroupId": group_id, "GroupName": name, "VpcId": vpc_id}


def project_instance(item, account, region, owner):
    """Project one ``Reservations[].Instances[]`` item; ``owner`` is its reservation's ``OwnerId``."""
    _owner({"OwnerId": owner}, account)
    instance_id = text(item.get("InstanceId"), IDS[INSTANCE])
    if instance_id is None:
        raise ItemInvalid("id_invalid")
    itype, state, placement = item.get("InstanceType"), item.get("State"), item.get("Placement")
    if text(itype, INSTANCE_TYPE) is None or not isinstance(state, dict) or \
            state.get("Name") not in INSTANCE_STATES or not isinstance(placement, dict):
        raise ItemInvalid("field_invalid")
    if not az_in_region(placement.get("AvailabilityZone"), region):
        raise ItemInvalid("region_mismatch")
    if not valid_timestamp(item.get("LaunchTime")):
        raise ItemInvalid("timestamp_invalid")
    out = {"InstanceId": instance_id, "InstanceType": itype, "State": {"Name": state["Name"]},
           "Placement": {"AvailabilityZone": placement["AvailabilityZone"]}, "LaunchTime": item["LaunchTime"]}
    for field, type_key in (("SubnetId", SUBNET), ("VpcId", VPC)):
        ref = _optional_id(item, field, type_key)
        if ref is not None:
            out[field] = ref
    groups = item.get("SecurityGroups", [])
    if not isinstance(groups, list) or len(groups) > 16:
        raise ItemInvalid("field_invalid")
    ids = []
    for group in groups:
        gid = text(group.get("GroupId") if isinstance(group, dict) else None, IDS[SECURITY_GROUP])
        if gid is None:
            raise ItemInvalid("reference_invalid")
        ids.append(gid)
    if len(set(ids)) != len(ids):
        raise ItemInvalid("field_invalid")
    out["SecurityGroups"] = [{"GroupId": g} for g in sorted(ids)]
    out["StatusChecks"] = {"InstanceStatus": "unknown", "SystemStatus": "unknown"}
    return out


PROJECTORS = {VPC: project_vpc, SUBNET: project_subnet, SECURITY_GROUP: project_security_group}


def _is_str(pattern):
    return lambda v: text(v, pattern) is not None


def _one_of(values):
    return lambda v: isinstance(v, str) and v in values


def _shape(native, fields):
    """True when ``native`` holds only ``fields`` (name -> check) and every present field passes."""
    if not isinstance(native, dict):
        return False
    for key, value in native.items():
        check = fields.get(key)
        if check is None or not check(value):
            return False
    return True


def _instance_state(v):
    return _shape(v, {"Name": _one_of(INSTANCE_STATES)}) and "Name" in v


def _placement(v):
    return _shape(v, {"AvailabilityZone": lambda z: isinstance(z, str) and len(z) <= 32}) and "AvailabilityZone" in v


def _groups(v):
    return isinstance(v, list) and len(v) <= 16 and all(
        _shape(g, {"GroupId": _is_str(IDS[SECURITY_GROUP])}) and "GroupId" in g for g in v)


def _status(v):
    return _shape(v, {"InstanceStatus": _one_of(HEALTH_VALUES), "SystemStatus": _one_of(HEALTH_VALUES)}) \
        and set(v) == {"InstanceStatus", "SystemStatus"}


ALLOWLIST = {
    INSTANCE: {"InstanceId": _is_str(IDS[INSTANCE]), "InstanceType": _is_str(INSTANCE_TYPE),
               "State": _instance_state, "Placement": _placement, "LaunchTime": valid_timestamp,
               "SubnetId": _is_str(IDS[SUBNET]), "VpcId": _is_str(IDS[VPC]), "SecurityGroups": _groups,
               "StatusChecks": _status},
    VPC: {"VpcId": _is_str(IDS[VPC]), "CidrBlock": _is_str(CIDR), "State": _one_of(VPC_STATES),
          "IsDefault": lambda v: isinstance(v, bool)},
    SUBNET: {"SubnetId": _is_str(IDS[SUBNET]), "VpcId": _is_str(IDS[VPC]), "CidrBlock": _is_str(CIDR),
             "AvailabilityZone": lambda z: isinstance(z, str) and len(z) <= 32, "State": _one_of(SUBNET_STATES)},
    SECURITY_GROUP: {"GroupId": _is_str(IDS[SECURITY_GROUP]), "GroupName": _is_str(GROUP_NAME),
                     "VpcId": _is_str(IDS[VPC])},
}


def conforms(type_key, native):
    """Platform check: ``native`` holds only the type's projected fields, with their reviewed shapes, and its
    identifier. A change may carry the identifier alone (CloudTrail evidence names the resource, not its
    state)."""
    spec = SPECS.get(type_key)
    if spec is None or not _shape(native, ALLOWLIST[type_key]):
        return False
    return spec.id_field in native


# Fields every inventory projection carries (AWS-GPT-003): a resource lacking any of them is not an inventory
# projection. ``SubnetId`` and ``VpcId`` of an instance stay optional, as in the projector (a terminated
# instance may report neither).
INVENTORY_FIELDS = {
    INSTANCE: frozenset({"InstanceId", "InstanceType", "State", "Placement", "LaunchTime", "SecurityGroups",
                         "StatusChecks"}),
    VPC: frozenset({"VpcId", "CidrBlock", "State", "IsDefault"}),
    SUBNET: frozenset({"SubnetId", "VpcId", "CidrBlock", "AvailabilityZone", "State"}),
    SECURITY_GROUP: frozenset({"GroupId", "GroupName", "VpcId"}),
}
# Coverage this adapter can truthfully claim: a consistent complete listing. CloudTrail never proves
# continuity, and nothing is sampled.
COVERAGE_BASES = ("full_scan",)


def is_inventory(type_key, operation, native):
    """Host check: a resource of ``type_key`` comes from the type's listing operation and is a full inventory
    projection (never an identifier-only CloudTrail change projection)."""
    spec = SPECS.get(type_key)
    return spec is not None and operation == spec.list_operation and isinstance(native, dict) and \
        INVENTORY_FIELDS[type_key] <= set(native)


def is_change(type_key, operation, native):
    """Host check: a change is CloudTrail evidence of an instance and names the instance only."""
    return type_key == INSTANCE and operation == EVENT_SOURCE and isinstance(native, dict) and \
        set(native) == {"InstanceId"}
