"""One worker step for ``adapter.acquire`` jobs (CA-MS-03 composition root). Synthetic adapters only.

claim (queue) -> load the trusted binding (tenancy) -> re-validate the job against an approved manifest
(protocol) -> run the approved entry point (worker runtime) -> in one transaction: record the accepted
resource identities, mark the job succeeded and write its ``acquisition.completed`` outbox event; or record
a failed attempt with a typed error code. A job is retried until its attempts are exhausted.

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
COMPLETED_EVENT = "acquisition.completed"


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


def _process(worker_db, claimed, tenant_id, runtime, registry, manifests, entry_points, obs):
    try:
        binding = tenancy.load_binding(worker_db, tenant_id, claimed.binding_id)
        manifest = manifests.get(claimed.payload.get("manifest_digest"))
        if manifest is None:
            raise PlatformError(E.MANIFEST_DIGEST_MISMATCH, "job names a manifest that is not approved")
        job = P.decode_job(claimed.payload, manifest, registry, binding)
        entry = entry_points[manifest.adapter_id]
    except PlatformError as exc:
        state = queue.fail(worker_db, claimed, exc.code)
        return {"job_id": claimed.job_id, "outcome": "invalid", "error": exc.code, "state": state}
    report = runtime.run(entry, job, registry, binding)
    obs.adapter_run(report, manifest.adapter_id)
    if report.failure is not None:
        error = report.rejection_code or report.failure
        state = queue.fail(worker_db, claimed, error)
        return {"job_id": claimed.job_id, "outcome": "failed", "error": error, "state": state,
                "attempts": claimed.attempts}
    identities = [r.identity for r in report.result.resources]
    event = {"job_id": claimed.job_id, "status": report.result.status, "resources": len(identities),
             "gaps": len(report.result.gaps)}
    added = []
    queue.complete(worker_db, claimed, [(COMPLETED_EVENT, event)],
                   extra=lambda db: added.append(tenancy.record_identities(db, identities)))
    return {"job_id": claimed.job_id, "outcome": report.result.status, "resources": len(identities),
            "new_identities": added[0], "attempts": claimed.attempts}
