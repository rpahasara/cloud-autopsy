"""Reviewed AWS Stage 3B specification and projection: S3 general purpose buckets (CA-MS-06 Stage 3B-2). Provisional.

Synthetic only, unreviewed. ``aws.s3.bucket`` from one read, paginated and region-filtered ``ListBuckets``. Provider
facts, sources and assumptions A-1 to A-12 are in ``docs/architecture/protocol-0.3/aws-stage3b-s3-design.md``; A-13 is
in ``aws-stage3b2-s3-implementation.md``. The adapter and the trusted host profile both use these pure functions.

**Projection.** ``Name`` and ``BucketRegion``. ``CreationDate``, ``BucketArn``, ``Owner``, tokens and every other
member never leave the adapter.

**Identity.** The name, in the scope of partition and account. The region is metadata and no part of any identifier.
The generation is the host's. A name shows neither who owns a bucket nor that it is the same bucket as before.

**Names.** Only names that follow the current rules and carry no reserved prefix or suffix. A name that ends in
``-<account>-<region>-an`` must agree with the job: a contradiction refuses the item, and agreement proves nothing.
Names are compared exactly, without case folding.

**Repeated names.** All raw items of a listing are grouped by name before any of them is checked. Equal items count
once; items that differ in any member, or of which one is unusable, are all left out. Either way the inventory is not
complete. Nothing is concluded about why a name was repeated.
"""

import json
import re
from dataclasses import dataclass

from . import specs as S

BUCKET = "aws.s3.bucket"
LIST_OPERATION = "aws.s3_list_buckets"
READ_OPERATIONS = {LIST_OPERATION: ("s3", "ListBuckets")}
PERMISSIONS = {LIST_OPERATION: "s3:ListAllMyBuckets"}  # the IAM action of ListBuckets has another name
PARTITION = "aws"
OTHER_PARTITION_REGIONS = ("cn-", "us-gov-")  # region codes that do not belong to the partition ``aws``
MAX_BUCKETS = 1000              # sent as ``max-buckets`` with every request
PROJECTED = ("BucketRegion", "Name")

CURRENT_NAME = re.compile(r"[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]", re.ASCII)
OLD_NAME = re.compile(r"[A-Za-z0-9._-]{3,255}", re.ASCII)  # US East (N. Virginia) before March 2018
OLD_NAME_REGION = "us-east-1"
IP_FORM = re.compile(r"[0-9]{1,3}(?:\.[0-9]{1,3}){3}", re.ASCII)
RESERVED_PREFIXES = ("amzn-s3-demo-", "sthree-", "xn--")
RESERVED_SUFFIXES = ("--ol-s3", "--table-s3", "--x-s3", "-s3alias", ".mrap")
ACCOUNT_NAME_SUFFIX = "-an"
ACCOUNT_NAME = re.compile(r".+-([0-9]{12})-([a-z]{2,4}(?:-[a-z]+)+-[0-9]{1,2})-an", re.ASCII)
OWNER_ID = re.compile(r"[!-~]{1,256}", re.ASCII)           # A-13: AWS states no form; never kept or shown

INVALID, UNSUPPORTED = "invalid_response", "resource_type_unsupported"
# Why an item is left out, and the gap it causes. Fixed identifiers; no provider value is ever kept with them.
REASONS = {
    "item_invalid": INVALID, "name_missing": INVALID, "name_invalid": INVALID, "name_contradicts_scope": INVALID,
    "region_missing": INVALID, "region_mismatch": INVALID, "name_repeated": INVALID, "name_conflict": INVALID,
    "name_old_form": UNSUPPORTED, "name_reserved": UNSUPPORTED, "bucket_arn_present": UNSUPPORTED,
}
ItemInvalid = S.ItemInvalid


@dataclass(frozen=True)
class Scope:
    partition: str
    account: str
    region: str


def scope_of(partition, scope):
    """The ``Scope`` of one partition and ``(account, region)``, or ``None`` when S3 buckets cannot be listed there."""
    if partition != PARTITION or not isinstance(scope, (list, tuple)) or len(scope) != 2 or \
            S.text(scope[0], S.ACCOUNT) is None or S.text(scope[1], S.REGION) is None or \
            scope[1].startswith(OTHER_PARTITION_REGIONS):
        return None
    return Scope(partition, scope[0], scope[1])


def name_problem(name, scope):
    """``None`` for a name this increment supports, otherwise the fixed reason."""
    if not isinstance(name, str):
        return "name_missing"
    if CURRENT_NAME.fullmatch(name) is None or ".." in name or IP_FORM.fullmatch(name):
        old = scope.region == OLD_NAME_REGION and OLD_NAME.fullmatch(name) and \
            (len(name) > 63 or "_" in name or name != name.lower())
        return "name_old_form" if old else "name_invalid"
    if name.endswith(ACCOUNT_NAME_SUFFIX):
        stated = ACCOUNT_NAME.fullmatch(name)
        if stated is None:
            return "name_reserved"
        if stated.groups() != (scope.account, scope.region):
            return "name_contradicts_scope"
    if name.startswith(RESERVED_PREFIXES) or name.endswith(RESERVED_SUFFIXES):
        return "name_reserved"
    return None


def project(item, scope):
    """The projection of one ``Buckets[]`` item, or ``ItemInvalid`` with a fixed code."""
    if not isinstance(item, dict):
        raise ItemInvalid("item_invalid")
    if item.get("BucketArn") is not None:  # directory buckets only
        raise ItemInvalid("bucket_arn_present")
    problem = name_problem(item.get("Name"), scope)
    if problem is not None:
        raise ItemInvalid(problem)
    region = item.get("BucketRegion")
    if region is None:
        raise ItemInvalid("region_missing")
    if not isinstance(region, str) or region != scope.region:
        raise ItemInvalid("region_mismatch")
    return {"BucketRegion": region, "Name": item["Name"]}


def admit(items, scope):
    """``(projections by name, fixed reasons with counts)`` of all raw items of one finished listing. The order of
    ``items`` has no effect."""
    groups, reasons, admitted = {}, {}, {}

    def note(code, count=1):
        reasons[code] = reasons.get(code, 0) + count

    for item in items:
        name = item.get("Name") if isinstance(item, dict) else None
        if isinstance(name, str):
            groups.setdefault(name, []).append(item)
            continue
        try:
            project(item, scope)
        except ItemInvalid as exc:
            note(exc.code)
    for name, group in groups.items():
        projections = []
        for item in group:
            try:
                projections.append(project(item, scope))
            except ItemInvalid as exc:
                note(exc.code)
        if len({json.dumps(item, sort_keys=True) for item in group}) > 1:
            note("name_conflict", len(group))
            continue
        if len(group) > 1:
            note("name_repeated", len(group) - 1)
        if projections:  # the entries are equal, so all of them are usable or none is
            admitted[name] = projections[0]
    return admitted, reasons


# --------------------------------------------------------------------------------------------- host checks

def conforms(type_key, native, scope):
    """Host check: exactly the two reviewed fields, a supported name, and the region of the trusted binding."""
    return type_key == BUCKET and isinstance(native, dict) and set(native) == set(PROJECTED) and \
        name_problem(native["Name"], scope) is None and isinstance(native["BucketRegion"], str) and \
        native["BucketRegion"] == scope.region


def is_inventory(type_key, operation, native):
    return type_key == BUCKET and operation == LIST_OPERATION and isinstance(native, dict) and \
        set(native) == set(PROJECTED)
