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
This wires the CA-MS-03 foundations together for verification.

CA-MS-05 (additive): a job whose approved manifest is a ``ca-adapter-protocol/0.2`` manifest is decoded with
``protocol_v2`` (a cluster-scope job only with a trusted ``ClusterGrant`` for its binding, from ``grants``),
run, and validated with the trusted provider profile for the binding's provider (``profiles``), against the
registry the manifest names (``registries``, by digest). Its event additionally counts observed and inferred
changes and relationship edges by basis; the identities of resources and changed objects are recorded.
Edges and changes are validated records only: no graph storage (CA-MS-08). A throttled failed acquisition is
retried no earlier than the adapter-reported ``Retry-After``. 0.1 jobs are processed exactly as before. No
real provider is activated: the approved Kubernetes entry points replay recorded synthetic fixtures.

CA5-GPT-003 (0.2 jobs): every retryable failure goes through the retry budget (``retry_policy``, default
``scheduler.RetryPolicy()``): the attempt count is the job's durable ``attempts`` and the elapsed time is
measured by the database clock from the job's ``created_at`` (``queue.job_age_ms``), so both hold across
worker restarts. A retry that would exceed either budget, including a ``Retry-After`` longer than the
remaining duration, is final with ``retry_budget_exhausted``; otherwise the job is requeued with the policy's
jittered delay, never earlier than ``Retry-After``. Failures that a retry cannot cure are final at once:
``permission_denied`` (``acquisition_not_authorized``), ``resource_type_unsupported``, and both together
(``acquisition_failed_final``); invalid jobs, manifests and bindings already were. The queue's own
``max_attempts`` still bounds every job, and stale leases are still refused.

CA-MS-05 final check (0.2 jobs): the budget is also a **retry-admission deadline**. A retry (a claim with
``attempts > 1``, whether requeued by the budget or reclaimed after a crashed lease) whose job is already
older than ``max_total_ms`` by the database clock, or whose attempt number exceeds ``max_attempts``, is failed
with ``retry_budget_exhausted`` **before the adapter starts**; nothing is acquired or published. Without it,
a retry scheduled inside the budget but claimed late (a delayed or restarted worker) ran after the budget had
expired. It is not a hard execution deadline: an attempt admitted inside the budget runs to its own
``max_runtime_ms`` and its result is accepted; a failure after that is final through the same budget. A
first attempt is not a retry and is admitted however long it waited in the queue.
"""

import math
import random
import time

from ..core import errors as E
from ..core import protocol as P
from ..core import protocol_v2 as P2
from ..core.errors import PlatformError
from ..core.observability import Observer
from ..db import queue, tenancy
from . import scheduler as SCH

ACQUIRE = "adapter.acquire"


def process_one(worker_db, tenant_id, worker_id, runtime, registry, manifests, entry_points, lease_seconds=60,
                observer=None, *, registries=None, profiles=None, grants=None, retry_policy=None):
    """Process at most one claimable ``adapter.acquire`` job of ``tenant_id``. Returns a summary dict or None.

    ``manifests`` maps approved manifest digests to decoded ``protocol.Manifest`` objects; ``entry_points``
    maps adapter IDs to approved runtime entry-point names. Nothing in a job payload selects either.
    ``observer`` (``core.observability.Observer``) is optional; instrumentation never changes the outcome.
    CA-MS-05: ``registries`` maps registry digests to registries (else ``registry`` is used), ``profiles`` maps
    providers to trusted ``protocol_v2.ProviderProfile`` objects, ``grants`` maps binding IDs to trusted
    ``protocol_v2.ClusterGrant`` objects. All three are trusted configuration, never read from a job.
    ``retry_policy`` (``scheduler.RetryPolicy``) bounds the retries of 0.2 jobs (default: the policy defaults).
    """
    obs = observer if observer is not None else Observer()
    jobs = queue.claim(worker_db, tenant_id, worker_id, [ACQUIRE], lease_seconds=lease_seconds, limit=1)
    if not jobs:
        return None
    claimed = jobs[0]
    start = time.monotonic()
    with obs.correlate(claimed.job_id), obs.span("worker.process_one", job_type=ACQUIRE, attempt=claimed.attempts):
        summary = _process(worker_db, claimed, tenant_id, runtime, registry, manifests, entry_points, obs,
                           registries or {}, profiles or {}, grants or {}, retry_policy or SCH.RetryPolicy())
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


# CA5-GPT-003: 0.2 gap reasons a retry cannot cure. 0.1 failed acquisitions keep their CA-MS-04 classes.
FINAL_V2_REASONS = {"permission_denied": "acquisition_not_authorized",
                    "resource_type_unsupported": "acquisition_resource_type_unsupported"}


def _failed_acquisition_code_v2(result):
    reasons = {reason for _, _, reason in result.gaps}
    if reasons and reasons <= set(FINAL_V2_REASONS):
        return FINAL_V2_REASONS[reasons.pop()] if len(reasons) == 1 else "acquisition_failed_final"
    return _failed_acquisition_code(result)


def _retry_v2(worker_db, claimed, error, policy, retry_after_ms=0):
    """Requeue a retryable 0.2 failure within the retry budget, or fail it (``retry_budget_exhausted``).

    Returns ``(state, recorded error code)``. Attempts and elapsed time come from the database, so the
    decision is the same for any worker, before or after a restart."""
    if claimed.attempts >= claimed.max_attempts:
        return _fail(worker_db, claimed, error, retryable=True), error  # the queue marks it failed
    try:
        elapsed = queue.job_age_ms(worker_db, claimed)
    except queue.QueueError:
        return "stale", error
    rng = random.Random(f"{claimed.job_id}/{claimed.attempts}")
    seconds = math.ceil(retry_after_ms / 1000) if retry_after_ms > 0 else None
    delay = SCH.retry_delay_seconds(policy, claimed.attempts, 0, elapsed, rng, retry_after=seconds)
    if delay is None:
        return _fail(worker_db, claimed, "retry_budget_exhausted", retryable=False), "retry_budget_exhausted"
    return _fail(worker_db, claimed, error, retryable=True, delay_seconds=delay), error


def _retry_admission_v2(worker_db, claimed, policy):
    """``None`` if this claim may run, else the summary of a retry refused before the adapter starts."""
    if claimed.attempts <= 1:
        return None  # a first attempt is not a retry
    try:
        elapsed = queue.job_age_ms(worker_db, claimed)
    except queue.QueueError:
        return _summary(claimed, "stale", state="stale")
    if claimed.attempts <= policy.max_attempts and elapsed <= policy.max_total_ms:
        return None
    state = _fail(worker_db, claimed, "retry_budget_exhausted", retryable=False)
    return _summary(claimed, "failed" if state != "stale" else "stale", error="retry_budget_exhausted",
                    state=state, retryable=False, admission="refused")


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


def _fail(worker_db, claimed, error, retryable, delay_seconds=None):
    try:
        if delay_seconds is None:
            return queue.fail(worker_db, claimed, error, retryable=retryable)
        return queue.fail(worker_db, claimed, error, retryable=retryable, delay_seconds=delay_seconds)
    except queue.StaleLease:
        return "stale"


def _event_v2(claimed, result):
    event = _event(claimed, result)
    event["protocol"] = P2.PROTOCOL_VERSION
    event["changes"] = {b: sum(1 for c in result.changes if c.basis == b) for b in P2.CHANGE_BASES}
    event["relationships"] = {b: sum(1 for e in result.relationships if e.basis == b) for b in P2.EDGE_BASES}
    return event


def _process(worker_db, claimed, tenant_id, runtime, registry, manifests, entry_points, obs, registries=None,
             profiles=None, grants=None, policy=None):
    registries, profiles, grants = registries or {}, profiles or {}, grants or {}
    policy = policy or SCH.RetryPolicy()
    v2, profile = False, None
    try:
        try:
            binding = tenancy.load_binding(worker_db, tenant_id, claimed.binding_id)
        except (LookupError, tenancy.TenantContextError):
            raise PlatformError(E.BINDING_INVALID, "the job's binding is missing or fails its digest") from None
        manifest = manifests.get(claimed.payload.get("manifest_digest"))
        if manifest is None:
            raise PlatformError(E.MANIFEST_DIGEST_MISMATCH, "job names a manifest that is not approved")
        registry = registries.get(manifest.document["registry"]["registry_digest"], registry)
        v2 = isinstance(manifest, P2.Manifest)
        if v2:
            profile = profiles.get(binding.provider)
            if profile is None:
                raise PlatformError(E.MANIFEST_INVALID, "no trusted provider profile for this binding's provider")
            bind = getattr(profile, "for_binding", None)  # CA-MS-06: binding-scoped checks (AWS region)
            if callable(bind):
                try:
                    profile = bind(binding)
                except ValueError:
                    raise PlatformError(E.BINDING_INVALID, "the binding does not fit its provider profile") from None
            job =P2.decode_job(claimed.payload, manifest, registry, binding, grant=grants.get(binding.binding_id))
        else:
            job = P.decode_job(claimed.payload, manifest, registry, binding)
        entry = entry_points[manifest.adapter_id]
    except PlatformError as exc:
        state = _fail(worker_db, claimed, exc.code, retryable=False)
        return _summary(claimed, "invalid", validation="invalid", error=exc.code, state=state, retryable=False)
    if v2:
        refused = _retry_admission_v2(worker_db, claimed, policy)
        if refused is not None:
            return refused
    report =runtime.run(entry, job, registry, binding, profile) if v2 else runtime.run(entry, job, registry, binding)
    obs.adapter_run(report, manifest.adapter_id)
    process = report.outcome.status if report.failure != "exit_nonzero" else "exit_nonzero"
    if report.failure is not None:
        rejected = report.failure == "rejected"
        error = report.rejection_code if rejected else report.failure
        retryable = report.failure in RETRYABLE_RUNTIME_FAILURES
        cause = error
        if v2 and retryable:
            state, error = _retry_v2(worker_db, claimed, error, policy)
        else:
            state = _fail(worker_db, claimed, error, retryable=retryable)
        extra = {"cause": cause} if error != cause else {}
        return _summary(claimed, "failed" if state != "stale" else "stale", process=process,
                        validation="rejected" if rejected else "not_run", error=error, state=state,
                        retryable=retryable and error == cause, **extra)
    result = report.result
    if result.status == "failed":
        # A valid result that reports a failed acquisition is not a successful job and publishes nothing.
        if not v2:
            error = _failed_acquisition_code(result)
            state = _fail(worker_db, claimed, error, retryable=True)
            return _summary(claimed, "failed" if state != "stale" else "stale", process=process,
                            validation="accepted", acquisition="failed", error=error, state=state, retryable=True)
        cause = _failed_acquisition_code_v2(result)
        if queue.ERROR_CODES[cause] == queue.FINAL:
            state, error = _fail(worker_db, claimed, cause, retryable=False), cause
        else:
            wait = result.diagnostics.get("retry_after_ms", 0) if cause == "acquisition_throttled" else 0
            state, error = _retry_v2(worker_db, claimed, cause, policy, retry_after_ms=wait)
        extra = {"cause": cause} if error != cause else {}
        return _summary(claimed, "failed" if state != "stale" else "stale", process=process, validation="accepted",
                        acquisition="failed", error=error, state=state,
                        retryable=queue.ERROR_CODES[error] == queue.RETRYABLE, **extra)
    identities = [r.identity for r in result.resources]
    if v2:
        known = {i.key() for i in identities}
        for change in result.changes:
            if change.identity.key() not in known:
                known.add(change.identity.key())
                identities.append(change.identity)
    event_type = COMPLETED_EVENT if result.status == "complete" else PARTIAL_EVENT
    event = _event_v2(claimed, result) if v2 else _event(claimed, result)
    added = []
    try:
        queue.complete(worker_db, claimed, [(event_type, event)],
                       extra=lambda db: added.append(tenancy.record_identities(db, identities)))
    except queue.StaleLease:
        return _summary(claimed, "stale", process=process, validation="accepted", acquisition=result.status,
                        state="stale")
    if v2:
        return _summary(claimed, result.status, process=process, validation="accepted", acquisition=result.status,
                        state="succeeded", resources=len(result.resources), new_identities=added[0],
                        gaps=len(result.gaps), changes=len(result.changes), relationships=len(result.relationships),
                        edges=result.relationships)
    return _summary(claimed, result.status, process=process, validation="accepted", acquisition=result.status,
                    state="succeeded", resources=len(identities), new_identities=added[0], gaps=len(result.gaps))
