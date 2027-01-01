"""Reviewed AWS Stage 3A type specification and projection: EBS volumes (CA-MS-06 Stage 3A). Provisional.

Synthetic only, unreviewed. ``aws.ec2.volume`` from one read, ``DescribeVolumes`` (``NextToken``), next to the eight
types of ``specs_stage2``, which are reused unchanged. Provider facts, sources and assumptions are recorded in
``docs/architecture/protocol-0.3/aws-stage3a-ebs-implementation.md``.

**Identity.** ``VolumeId`` is the provisional native identifier (``VOLUME_ID_ASSUMPTION``). AWS documents 17-character
identifiers and shows 8- and 17-character examples; it does not state the character set, immutability or
that identifiers are never reused, and none of these is claimed as verified.

**Ownership.** ``OwnerId`` and ``VolumeArn`` are optional in the AWS reference. An item needs at least one of them
(null counts as absent); each one present must agree with the job's partition, region, account and
``VolumeId``. Missing evidence (``owner_missing``) and contradictory evidence (``account_mismatch``,
``partition_mismatch``, ``region_mismatch``, ``arn_volume_mismatch``) are distinct refusals. Only observed fields are
projected: an owner is never filled in from the binding.

**Zone.** Only standard Availability Zones of the job's region. Local and Wavelength Zone volumes and Multi-AZ
volumes (``MultiAvailabilityZoneConfiguration``) are outside the subset: not projected, and the inventory is partial
(``resource_type_unsupported``), as for an unknown volume type.

**Attachments.** ``Attachments`` keeps three cases apart: absent (or not acquired) stays absent, an explicit ``[]`` is
an observed empty list, and a null, malformed or over-bound list refuses the item. Each entry is either
identified (``InstanceId``, ``State`` and optionally ``DeleteOnTermination``) or **withheld**: an entry without
``InstanceId``, holding at most its documented ``State``. An entry is withheld when it is AWS-managed (no
instance ID), names another volume, zone or a malformed instance, has an unknown state, or is **contested**: another,
different entry names the same instance, whether or not that other entry is usable itself. Only entries equal in
every provider member are one observation made twice. The withheld entry stays visible so that the trusted host can
refuse a complete relationships claim on its own (``attachments_observed``).

**Zones across resources.** A single-AZ volume and its instance share one Availability Zone. ``zone_conflicts`` finds
the attachments whose named instance was observed in another zone. An instance that was not observed is no conflict.

**Never projected:** KMS, snapshot and source-volume identifiers, Outpost ARNs, device paths, tags, AWS-managed
resource ARNs, owning services, operator metadata, creation and attachment times and every other field.
"""

import json
import re

from . import specs as S
from . import specs_stage2 as S2

VOLUME = "aws.ec2.volume"
INSTANCE = S.INSTANCE
LIST_OPERATION = "aws.ec2_describe_volumes"
# DescribeVolumes leaves out volumes managed by AWS services when the account's managed-resource visibility is hidden
# (the documented default for many accounts), without saying so. The listing therefore always asks for them; a listing
# without this parameter could not support a complete inventory. No further IAM action is documented for it.
LIST_PARAMETERS = "IncludeManagedResources=true"

VOLUME_ID = re.compile(r"vol-[0-9a-f]{8}(?:[0-9a-f]{9})?", re.ASCII)
VOLUME_ID_ASSUMPTION = ("synthetic: a VolumeId is 'vol-' and 8 or 17 lower-case hexadecimal digits, names one volume of "
                        "one account and region for its lifetime and is not reused; not provider-verified")
ATTACHMENT_SCOPE_ASSUMPTION = ("synthetic: an instance ID in an attachment of an in-scope volume names an instance of the "
                               "volume's account and region; AWS documents only that both are in one Availability Zone")
VOLUME_ARN = re.compile(r"arn:(aws(?:-[a-z]+){0,2}):ec2:([a-z]{2}(?:-gov)?-[a-z]+-[0-9]{1,2}):([0-9]{12}):"
                        r"volume/(vol-[0-9a-f]{8}(?:[0-9a-f]{9})?)", re.ASCII)
VOLUME_STATES = ("available", "creating", "deleted", "deleting", "error", "in-use")
VOLUME_TYPES = ("gp2", "gp3", "gp3a", "io1", "io2", "io2a", "sc1", "st1", "standard")
MULTI_ATTACH_TYPES = ("io1", "io2", "io2a")
ATTACHMENT_STATES = ("attached", "attaching", "busy", "detached", "detaching")
ENDED = "detached"                  # the only state in which the entry states no current attachment
MAX_ATTACHMENTS = 16                # documented Multi-Attach maximum; a longer list contradicts the reference
MAX_SIZE_GIB = 1_048_576            # PROVISIONAL sanity bounds, not AWS limits
MAX_IOPS = 10_000_000
MAX_THROUGHPUT = 1_000_000
_OTHER_ZONE = re.compile(r"-[a-z0-9]+(?:-[a-z0-9]+)*-[0-9]{1,2}[a-z]?", re.ASCII)

READ_OPERATIONS = dict(S2.READ_OPERATIONS, **{LIST_OPERATION: ("ec2", "DescribeVolumes")})
# Actions this increment must never name: volume writes, snapshot and KMS access, and the deferred health read.
FORBIDDEN_ACTIONS = S2.FORBIDDEN_ACTIONS | frozenset({
    "ec2:AttachVolume", "ec2:CopySnapshot", "ec2:CopyVolumes", "ec2:CreateSnapshot", "ec2:CreateSnapshots",
    "ec2:CreateVolume", "ec2:DeleteSnapshot", "ec2:DeleteVolume", "ec2:DescribeSnapshotAttribute",
    "ec2:DescribeSnapshots", "ec2:DescribeVolumeAttribute", "ec2:DescribeVolumeStatus",
    "ec2:DescribeVolumesModifications", "ec2:DetachVolume", "ec2:EnableVolumeIO", "ec2:FailoverVolumes",
    "ec2:ModifySnapshotAttribute", "ec2:ModifyVolume", "ec2:ModifyVolumeAttribute", "ebs:GetSnapshotBlock",
    "ebs:ListChangedBlocks", "ebs:ListSnapshotBlocks", "ebs:PutSnapshotBlock", "ebs:StartSnapshot",
    "kms:CreateGrant", "kms:DescribeKey", "kms:Encrypt", "kms:ListAliases", "kms:ListKeys", "kms:ReEncryptFrom",
})
SPECS = dict(S2.SPECS, **{VOLUME: S2.Spec2(VOLUME, LIST_OPERATION, "Volumes", "NextToken", "VolumeId", 1000)})
ORDER = S2.ORDER + (VOLUME,)
UNSUPPORTED_CODES = frozenset({"multi_az_unsupported", "volume_type_unknown", "zone_unsupported"})
EXCLUDED_CODES = S2.EXCLUDED_CODES | UNSUPPORTED_CODES
MANAGED = "attachment_managed"      # the one withheld-entry code that is an unsupported kind, not a bad response
ItemInvalid = S.ItemInvalid


def permission(operation):
    service, action = READ_OPERATIONS[operation]
    return f"{service}:{action}"


def _check_owner(item, volume_id, scope):
    """The observed ownership fields (at least one), each checked against the job's scope, or ``ItemInvalid``."""
    out = {}
    owner, arn = item.get("OwnerId"), item.get("VolumeArn")
    if owner is not None:
        if S.text(owner, S.ACCOUNT) is None:
            raise ItemInvalid("owner_invalid")
        if owner != scope.account:
            raise ItemInvalid("account_mismatch")
        out["OwnerId"] = owner
    if arn is not None:
        match = VOLUME_ARN.fullmatch(arn) if isinstance(arn, str) else None
        if match is None:
            raise ItemInvalid("arn_invalid")
        for value, expected, code in zip(match.groups(), (scope.partition, scope.region, scope.account, volume_id),
                                         ("partition_mismatch", "region_mismatch", "account_mismatch",
                                          "arn_volume_mismatch")):
            if value != expected:
                raise ItemInvalid(code)
        out["VolumeArn"] = arn
    if not out:
        raise ItemInvalid("owner_missing")
    return out


def _check_zone(zone, region):
    if not isinstance(zone, str):
        raise ItemInvalid("zone_missing")
    if S.az_in_region(zone, region):
        return zone
    if zone.startswith(region) and _OTHER_ZONE.fullmatch(zone[len(region):]):
        raise ItemInvalid("zone_unsupported")
    raise ItemInvalid("region_mismatch")


def _project_attachment(entry, volume_id, zone):
    """``(projected entry, code)`` of one ``Attachments[]`` object; ``code`` is ``None`` for an identified entry."""
    state = entry.get("State")
    known = isinstance(state, str) and state in ATTACHMENT_STATES
    withheld = {"State": state} if known else {}
    named, instance = entry.get("VolumeId"), entry.get("InstanceId")
    if named is not None and named != volume_id:
        return withheld, "attachment_volume_mismatch"
    if entry.get("AvailabilityZone") is not None and entry["AvailabilityZone"] != zone:
        return withheld, "attachment_zone_mismatch"
    managed = entry.get("AssociatedResource") is not None or entry.get("InstanceOwningService") is not None
    if instance is None:
        return withheld, MANAGED if managed else "attachment_instance_missing"
    if managed or S.text(instance, S.IDS[INSTANCE]) is None:
        return withheld, "attachment_instance_invalid"  # an instance ID beside a managed resource is contradictory
    if not known:
        return withheld, "attachment_state_unknown"
    delete = entry.get("DeleteOnTermination")
    if delete is not None and not isinstance(delete, bool):
        return withheld, "attachment_field_invalid"
    out = {"InstanceId": instance, "State": state}
    if delete is not None:
        out["DeleteOnTermination"] = delete
    return out, None


def _project_attachments(entries, volume_id, zone):
    """``(projected list, withheld-entry codes)``. Identical entries count once. An instance that several different
    entries name is contested, even when only one of them is usable: no usable entry for it is kept, one withheld
    entry stands for those, and each unusable entry stays withheld on its own. Order does not matter: AWS documents
    none."""
    if not isinstance(entries, list) or len(entries) > MAX_ATTACHMENTS or \
            not all(isinstance(e, dict) for e in entries):
        raise ItemInvalid("attachments_invalid")
    unique = list({json.dumps(e, sort_keys=True): e for e in entries}.values())
    named = [S.text(e.get("InstanceId"), S.IDS[INSTANCE]) for e in unique]  # None: names no instance, contests none
    identified, withheld, codes = {}, [], []
    for entry in unique:
        out, code = _project_attachment(entry, volume_id, zone)
        if code is None:
            identified[out["InstanceId"]] = out
        else:
            withheld.append(out)
            codes.append(code)
    kept = []
    for instance in sorted(identified):
        if named.count(instance) == 1:
            kept.append(identified[instance])
        else:
            withheld.append({})
            codes.append("attachment_conflict")
    return kept + sorted(withheld, key=lambda e: e.get("State", "")), codes


def project_volume(item, scope):
    """``(projection, withheld-attachment codes)`` of one ``Volumes[]`` item, or ``ItemInvalid``."""
    volume_id = S.text(item.get("VolumeId"), VOLUME_ID)
    if volume_id is None:
        raise ItemInvalid("id_invalid")
    out = {"VolumeId": volume_id}
    out.update(_check_owner(item, volume_id, scope))
    out["AvailabilityZone"] = _check_zone(item.get("AvailabilityZone"), scope.region)
    if "MultiAvailabilityZoneConfiguration" in item:
        raise ItemInvalid("multi_az_unsupported")
    state, kind = item.get("State"), item.get("VolumeType")
    if not isinstance(state, str) or state not in VOLUME_STATES:
        raise ItemInvalid("state_unknown")
    if not isinstance(kind, str):
        raise ItemInvalid("field_invalid")
    if kind not in VOLUME_TYPES:
        raise ItemInvalid("volume_type_unknown")
    out.update({"State": state, "VolumeType": kind, "Size": item.get("Size")})
    for field in ("Iops", "Throughput", "Encrypted", "MultiAttachEnabled"):
        if item.get(field) is not None:  # absent stays absent: never read as unencrypted or single-attach
            out[field] = item[field]
    codes = []
    if "Attachments" in item:
        out["Attachments"], codes = _project_attachments(item["Attachments"], volume_id, out["AvailabilityZone"])
    if not conforms(VOLUME, out):
        raise ItemInvalid("field_invalid")
    return out, codes


# --------------------------------------------------------------------------------------------- host checks

def _attachment(value):
    if not S._shape(value, {"InstanceId": S._is_str(S.IDS[INSTANCE]), "State": S._one_of(ATTACHMENT_STATES),
                            "DeleteOnTermination": lambda v: isinstance(v, bool)}):
        return False
    return "State" in value if "InstanceId" in value else "DeleteOnTermination" not in value


def _attachments(value):
    if not isinstance(value, list) or len(value) > MAX_ATTACHMENTS or not all(_attachment(a) for a in value):
        return False
    named = [a["InstanceId"] for a in value if "InstanceId" in a]
    return len(set(named)) == len(named)


def _bool(value):
    return isinstance(value, bool)


ALLOWLIST = {
    "VolumeId": S._is_str(VOLUME_ID), "OwnerId": S._is_str(S.ACCOUNT), "VolumeArn": S._is_str(VOLUME_ARN),
    "AvailabilityZone": lambda v: isinstance(v, str) and len(v) <= 32, "State": S._one_of(VOLUME_STATES),
    "VolumeType": S._one_of(VOLUME_TYPES), "Size": lambda v: S2._int(v, 1, MAX_SIZE_GIB),
    "Iops": lambda v: S2._int(v, 1, MAX_IOPS), "Throughput": lambda v: S2._int(v, 1, MAX_THROUGHPUT),
    "Encrypted": _bool, "MultiAttachEnabled": _bool, "Attachments": _attachments,
}
INVENTORY_FIELDS = frozenset({"AvailabilityZone", "Size", "State", "VolumeId", "VolumeType"})
OWNERSHIP_FIELDS = frozenset({"OwnerId", "VolumeArn"})


def conforms(type_key, native):
    """Platform check: a volume projection holds only the reviewed fields and shapes, and its identifier."""
    if type_key != VOLUME or not S._shape(native, ALLOWLIST) or "VolumeId" not in native:
        return False
    return native.get("MultiAttachEnabled") is not True or native.get("VolumeType") in MULTI_ATTACH_TYPES


def in_scope(native, scope):
    """Host check: every ownership and zone assertion of a conforming projection is the trusted scope's."""
    if "OwnerId" in native and native["OwnerId"] != scope.account:
        return False
    if "VolumeArn" in native and VOLUME_ARN.fullmatch(native["VolumeArn"]).groups() != \
            (scope.partition, scope.region, scope.account, native["VolumeId"]):
        return False
    return "AvailabilityZone" not in native or S.az_in_region(native["AvailabilityZone"], scope.region)


def is_inventory(type_key, operation, native):
    """Host check: a listed volume with its required fields and at least one observed ownership field."""
    return type_key == VOLUME and operation == LIST_OPERATION and isinstance(native, dict) and \
        INVENTORY_FIELDS <= set(native) and bool(OWNERSHIP_FIELDS & set(native))


def attachments_consistent(native):
    """False when the projection itself shows missing or contradictory attachment evidence: no ``Attachments``
    list; an ``in-use`` volume without, or an ``available`` volume with, a current attachment (AWS documents these
    states as attached and not attached); or several current attachments without ``MultiAttachEnabled``."""
    entries = native.get("Attachments")
    if not isinstance(entries, list):
        return False
    current = [a for a in entries if a.get("State") != ENDED]
    if native.get("State") == "in-use" and not current or native.get("State") == "available" and current:
        return False
    return len(current) <= 1 or native.get("MultiAttachEnabled") is True


def attachments_observed(native):
    """Host check behind ``relationships_observed`` for a volume (the B-2 pattern): consistent evidence and no
    withheld entry. Structural only: an adapter that leaves an entry out, or reads an absent list as ``[]``, is
    not detected here (``coverage_verified`` stays false)."""
    return attachments_consistent(native) and all("InstanceId" in a for a in native["Attachments"])


def zone_conflicts(objects):
    """The ``(VolumeId, InstanceId)`` pairs of ``(type, native)`` objects whose attachment, in any state, names an
    instance observed in another Availability Zone than the volume. Zone names are comparable: both are of one
    account and region. Used by the adapter and, independently, by the trusted host."""
    objects, zones = [(t, n) for t, n in objects if isinstance(n, dict)], {}
    for type_key, native in objects:
        placement, instance = native.get("Placement"), S.text(native.get("InstanceId"), S.IDS[INSTANCE])
        if type_key == INSTANCE and instance is not None and isinstance(placement, dict):
            zones[instance] = placement.get("AvailabilityZone")
    out = set()
    for type_key, native in objects:
        volume, entries = S.text(native.get("VolumeId"), VOLUME_ID), native.get("Attachments")
        if type_key != VOLUME or volume is None or not isinstance(entries, list):
            continue
        ids = {S.text(a.get("InstanceId"), S.IDS[INSTANCE]) for a in entries if isinstance(a, dict)}
        out |= {(volume, i) for i in ids if i in zones and zones[i] != native.get("AvailabilityZone")}
    return frozenset(out)
