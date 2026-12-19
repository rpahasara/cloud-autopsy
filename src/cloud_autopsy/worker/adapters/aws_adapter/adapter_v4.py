"""AWS adapter, protocol 0.4 relationship-identity path (CA-MS-06, B-1; adapter version 0.3.0). Synthetic only.

This path is the Stage 2 acquisition (``adapter_stage2``), unchanged in requests, projections, coverage, events and
bounds, with one difference: relationships come from ``relationships_v4.derive``, which adds Auto Scaling group
``registers_with`` target group and target group ``attached_to`` load balancer with canonical (CAR) targets.
Results carry ``contract_version`` ``ca-adapter-protocol/0.4``.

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
