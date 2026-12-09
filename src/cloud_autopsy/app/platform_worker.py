"""One worker step for ``adapter.acquire`` jobs (CA-MS-03 composition root). Synthetic adapters only.

claim (queue) -> load the trusted binding (tenancy) -> re-validate the job against an approved manifest
(protocol) -> run the approved entry point (worker runtime) -> validate the result (protocol) -> one queue
transition. Four separate outcomes are recorded in every summary, and none is inferred from another:

* ``process``: how the adapter process ended (``runtime.ProcessOutcome.status``, or ``exit_nonzero``);
* ``validation``: ``accepted``, ``rejected`` (output violated the protocol or the job), ``invalid`` (the job or
  manifest itself was refused) or ``not_run``;
* ``acquisition``: the accepted result's status (``complete``, ``partial``, ``failed``), else None;
* ``state``: the job's queue state after this step.

Transitions:

| Case | Queue transition | Outbox event |
|---|---|---|
| complete acquisition | succeeded | ``acquisition.completed`` (coverage adapter-asserted) |
| partial acquisition with typed gaps | succeeded | ``acquisition.partial`` with every gap; never complete |
| valid failed acquisition | retry, else failed; ``acquisition_<reason>`` | none |
| malformed or unauthorized output | failed, not retried; the rejection code | none |
| output limit exceeded | failed, not retried | none |
| timeout, crash, spawn failure, orphaned output, cleanup failure | retry, else failed; the failure | none |
| invalid job or manifest, or a missing or digest-mismatched binding | failed, not retried; the error code | none |
| lease no longer valid at acknowledgement | unchanged (``stale``) | none |

A job that succeeds records the accepted identities in the same transaction as its event. Successful
processing of a partial result never asserts complete coverage, and no coverage here is verified coverage.
This wires the CA-MS-03 foundations together for verification. It is not the CA-MS-05 Kubernetes adapter
integration and activates no real provider.
"""

import time

from ..core import errors as E
from ..core import protocol as P
from ..core.errors import PlatformError
from ..core.observability import Observer
from ..db import queue, tenancy

ACQUIRE = "adapter.acquire"


def process_one(worker_db, tenant_id, worker_id, runtime, registry, manifests, entry_points, lease_seconds=60,
                observer=None):
    """Process at most one claimable ``adapter.acquire`` job of ``tenant_id``. Returns a summary dict or None.

    ``manifests`` maps approved manifest digests to decoded ``protocol.Manifest`` objects; ``entry_points``
    maps adapter IDs to approved runtime entry-point names. Nothing in a job payload selects either.
    ``observer`` (``core.observability.Observer``) is optional; instrumentation never changes the outcome.
    """
    obs = observer if observer is not None else Observer()
    jobs = queue.claim(worker_db, tenant_id, worker_id, [ACQUIRE], lease_seconds=lease_seconds, limit=1)
    if not jobs:
        return None
    claimed = jobs[0]
    start = time.monotonic()
    with obs.correlate(claimed.job_id), obs.span("worker.process_one", job_type=ACQUIRE, attempt=claimed.attempts):
        summary = _process(worker_db, claimed, tenant_id, runtime, registry, manifests, entry_points, obs)
        obs.job_outcome(ACQUIRE, summary["outcome"], int((time.monotonic() - start) * 1000))
        obs.log("info", "job_processed", job_id=claimed.job_id, outcome=summary["outcome"],
                error=summary.get("error"), tenant_id=tenant_id)
    if observer is not None:
        obs.guard(lambda: obs.queue_stats(tenant_id, queue.stats(worker_db, tenant_id)))
    return summary


# Runtime failures that a retry may cure; every other failure is final for the job.
RETRYABLE_RUNTIME_FAILURES = frozenset({"timeout", "exit_nonzero", "spawn_failed", "orphaned_output",
                                        "cleanup_failed"})
COMPLETED_EVENT = "acquisition.completed"
PARTIAL_EVENT = "acquisition.partial"


def _failed_acquisition_code(result):
    reasons = sorted({reason for _, _, reason in result.gaps})
    return "acquisition_" + reasons[0] if len(reasons) == 1 else "acquisition_failed_mixed"


def _event(claimed, result):
    gaps = sorted(({"type": t, "sub_scope": s, "reason": r} for t, s, r in result.gaps),
                  key=lambda g: (g["type"] or "", g["sub_scope"] or "", g["reason"]))
    return {"job_id": claimed.job_id, "status": result.status, "resources": len(result.resources), "gaps": gaps,
            "coverage_assertion": result.coverage_assertion,
            "complete_coverage_asserted": result.complete_coverage_asserted}


def _summary(claimed, outcome, *, process=None, validation="not_run", acquisition=None, error=None, state=None,
             retryable=None, **extra):
    return {"job_id": claimed.job_id, "attempts": claimed.attempts, "outcome": outcome, "process": process,
            "validation": validation, "acquisition": acquisition, "error": error, "state": state,
            "retryable": retryable, **extra}


def _fail(worker_db, claimed, error, retryable):
    try:
        return queue.fail(worker_db, claimed, error, retryable=retryable)
    except queue.StaleLease:
        return "stale"


def _process(worker_db, claimed, tenant_id, runtime, registry, manifests, entry_points, obs):
    try:
        try:
            binding = tenancy.load_binding(worker_db, tenant_id, claimed.binding_id)
        except (LookupError, tenancy.TenantContextError):
            raise PlatformError(E.BINDING_INVALID, "the job's binding is missing or fails its digest") from None
        manifest = manifests.get(claimed.payload.get("manifest_digest"))
        if manifest is None:
            raise PlatformError(E.MANIFEST_DIGEST_MISMATCH, "job names a manifest that is not approved")
        job = P.decode_job(claimed.payload, manifest, registry, binding)
        entry = entry_points[manifest.adapter_id]
    except PlatformError as exc:
        state = _fail(worker_db, claimed, exc.code, retryable=False)
        return _summary(claimed, "invalid", validation="invalid", error=exc.code, state=state, retryable=False)
    report = runtime.run(entry, job, registry, binding)
    obs.adapter_run(report, manifest.adapter_id)
    process = report.outcome.status if report.failure != "exit_nonzero" else "exit_nonzero"
    if report.failure is not None:
        rejected = report.failure == "rejected"
        error = report.rejection_code if rejected else report.failure
        retryable = report.failure in RETRYABLE_RUNTIME_FAILURES
        state = _fail(worker_db, claimed, error, retryable=retryable)
        return _summary(claimed, "failed" if state != "stale" else "stale", process=process,
                        validation="rejected" if rejected else "not_run", error=error, state=state,
                        retryable=retryable)
    result = report.result
    if result.status == "failed":
        # A valid result that reports a failed acquisition is not a successful job and publishes nothing.
        error = _failed_acquisition_code(result)
        state = _fail(worker_db, claimed, error, retryable=True)
        return _summary(claimed, "failed" if state != "stale" else "stale", process=process, validation="accepted",
                        acquisition="failed", error=error, state=state, retryable=True)
    identities = [r.identity for r in result.resources]
    event_type = COMPLETED_EVENT if result.status == "complete" else PARTIAL_EVENT
    added = []
    try:
        queue.complete(worker_db, claimed, [(event_type, _event(claimed, result))],
                       extra=lambda db: added.append(tenancy.record_identities(db, identities)))
    except queue.StaleLease:
        return _summary(claimed, "stale", process=process, validation="accepted", acquisition=result.status,
                        state="stale")
    return _summary(claimed, result.status, process=process, validation="accepted", acquisition=result.status,
                    state="succeeded", resources=len(identities), new_identities=added[0], gaps=len(result.gaps))
