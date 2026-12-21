"""AWS adapter, protocol 0.4 relationship-identity path (CA-MS-06, B-1; adapter version 0.3.0). Synthetic only.

This path is the Stage 2 acquisition (``adapter_stage2``), unchanged in requests, events and bounds, with two
differences: relationships come from ``relationships_v4.derive``, which adds Auto Scaling group ``registers_with``
target group and target group ``attached_to`` load balancer with canonical (CAR) targets; and a reference list
(``TargetGroupARNs``, ``LoadBalancerArns``) absent from the provider item stays absent from the projection
(``relationships_v4.project``), and its type's relationships unit is then ``partial`` with an
``invalid_response`` gap, never ``complete`` (F-1: absence is not an observed empty list). Results carry
``contract_version`` ``ca-adapter-protocol/0.4``.

It is not called by the worker, the scheduler, an agent or the runtime entry-point table. ``acquire_selected`` is
the explicit, exact selection by protocol and adapter version; a version pair it does not list is refused, never
upgraded, downgraded or substituted. The Stage 2 selection (``adapter_stage2.acquire_selected``) is unchanged and
still refuses 0.4.
"""

from . import adapter as A
from . import adapter_stage2 as A2
from . import relationships_v4 as RL4

PROTOCOL_VERSION = "ca-adapter-protocol/0.4"
ADAPTER_ID, ADAPTER_VERSION = A2.ADAPTER_ID, "0.3.0"


class Context(A2.Context):
    """The parts of a 0.4 job this adapter uses: the Stage 2 checks under the 0.4 version and adapter 0.3.0."""

    PROTOCOL, VERSION, LABEL = PROTOCOL_VERSION, ADAPTER_VERSION, "relationship-identity"

    def project(self, type_key, item):
        return RL4.project(type_key, item, self.scope)

    def relationship_gaps(self, stream):
        """``invalid_response`` when an accepted item of ``stream`` has no reference list: the response did not
        carry the evidence a complete relationships claim needs. The resource itself stays in the inventory."""
        field = RL4.REFERENCE_FIELDS.get(stream.type_key)
        if field is None or all(field in native for native in stream.items.values()):
            return []
        return ["invalid_response"]


def _edges(objects, ctx):
    return RL4.derive(objects, ctx.scope)


def acquire(job, transport, clock, sleep):
    """Acquire one 0.4 job. ``clock()`` returns milliseconds; ``sleep(ms)`` waits (both injected)."""
    doc = A2._acquire(job, transport, clock, sleep, Context, _edges)
    doc["contract_version"] = PROTOCOL_VERSION  # the only envelope difference; same length, same field order
    return doc


def acquire_selected(job, transport, clock, sleep):
    """Exact selection across the AWS adapter paths (in-process only; not used by the runtime)."""
    version = job.get("contract_version") if isinstance(job, dict) else None
    if version == PROTOCOL_VERSION and job.get("adapter_version") == ADAPTER_VERSION:
        return acquire(job, transport, clock, sleep)
    if version == PROTOCOL_VERSION:
        raise ValueError("unsupported protocol or adapter version")
    return A2.acquire_selected(job, transport, clock, sleep)


encode = A.encode
