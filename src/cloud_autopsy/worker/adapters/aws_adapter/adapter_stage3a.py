"""AWS adapter, protocol 0.4 Stage 3A path: EBS volumes (CA-MS-06; adapter version 0.4.0). Synthetic only.

The B-1 acquisition (``adapter_v4``) for the eight earlier types, unchanged, plus ``aws.ec2.volume`` from
``DescribeVolumes`` (``specs_stage3a``) and volume ``attached_to`` instance edges (``relationships_stage3a``).

* **Listing.** One paginated ``DescribeVolumes`` listing that always asks for AWS-managed volumes
  (``specs_stage3a.LIST_PARAMETERS``): hidden managed volumes would otherwise be missing without any sign.
* **Relationships.** Complete only when every listed volume has consistent, fully identified attachment evidence.
  An AWS-managed attachment adds ``resource_type_unsupported``; every other missing, withheld or contradictory
  attachment adds ``invalid_response``. So does an attachment whose instance this job observed in another
  Availability Zone; it gives no edge. Valid edges are kept.
* **Health** and **changes** are declared without operations, so both are ``unsupported``. The official references do
  not state how CloudTrail names the volume of a ``CreateVolume``, ``DeleteVolume``, ``AttachVolume``, ``DetachVolume``
  or ``ModifyVolume`` event, so no such event is mapped: it stays outside the reviewed projection.

It is not called by the worker, the scheduler, an agent or the runtime entry-point table. ``acquire_selected`` is the
explicit, exact selection by protocol and adapter version, without upgrade, downgrade or substitution.
"""

from . import adapter as A
from . import adapter_stage2 as A2
from . import adapter_v4 as A4
from . import relationships_stage3a as RL3
from . import specs_stage3a as S3

PROTOCOL_VERSION = A4.PROTOCOL_VERSION
ADAPTER_ID, ADAPTER_VERSION = A4.ADAPTER_ID, "0.4.0"


class Caller(A2.Caller):
    """The Stage 2 caller over the Stage 3A catalogue (the earlier reads plus exactly ``DescribeVolumes``)."""

    CATALOGUE = S3.READ_OPERATIONS


class Context(A4.Context):
    """The parts of a Stage 3A job this adapter uses: the 0.4 checks under adapter version 0.4.0."""

    VERSION, LABEL = ADAPTER_VERSION, "Stage 3A"
    SPECS, ORDER, EXCLUDED_CODES, CALLER = S3.SPECS, S3.ORDER, S3.EXCLUDED_CODES, Caller

    def __init__(self, job):
        super().__init__(job)
        self.change_types -= {S3.VOLUME}  # declared without operations: reported as unsupported
        self.changes = bool(self.change_types)
        self.withheld = {}                # withheld-attachment code -> count (fixed codes only)
        self.zone_conflicts = frozenset()

    def project(self, type_key, item):
        if type_key != S3.VOLUME:
            return super().project(type_key, item)
        native, codes = S3.project_volume(item, self.scope)
        for code in codes:
            self.withheld[code] = self.withheld.get(code, 0) + 1
        return native

    def list_subject(self, spec):
        return S3.LIST_PARAMETERS if spec.type_key == S3.VOLUME else super().list_subject(spec)

    def relationship_gaps(self, stream):
        if stream.type_key != S3.VOLUME:
            return super().relationship_gaps(stream)
        gaps = ["resource_type_unsupported"] if S3.MANAGED in self.withheld else []
        if set(self.withheld) - {S3.MANAGED} or self.zone_conflicts or \
                not all(map(S3.attachments_consistent, stream.items.values())):
            gaps.append("invalid_response")
        return gaps


def _edges(objects, ctx):
    """Over everything acquired, not only the reported ``objects``: an instance that a resource bound left out of the
    result was still observed."""
    ctx.zone_conflicts = S3.zone_conflicts((s.type_key, n) for s in ctx.streams for n in s.items.values())
    return RL3.derive(objects, ctx.scope, ctx.zone_conflicts)


def acquire(job, transport, clock, sleep):
    """Acquire one Stage 3A job. ``clock()`` returns milliseconds; ``sleep(ms)`` waits (both injected)."""
    doc = A2._acquire(job, transport, clock, sleep, Context, _edges)
    doc["contract_version"] = PROTOCOL_VERSION  # as adapter_v4: same length, same field order
    return doc


def acquire_selected(job, transport, clock, sleep):
    """Exact selection across the AWS adapter paths (in-process only; not used by the runtime)."""
    if isinstance(job, dict) and (job.get("contract_version"), job.get("adapter_version")) == \
            (PROTOCOL_VERSION, ADAPTER_VERSION):
        return acquire(job, transport, clock, sleep)
    return A4.acquire_selected(job, transport, clock, sleep)


encode = A.encode
