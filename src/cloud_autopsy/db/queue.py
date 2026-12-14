"""PostgreSQL job queue and transactional outbox behind a small stable interface (CA-MS-03, FND-008).

Semantics: **at-least-once**. A job may be handed to a worker more than once (a lease can expire while the
worker is still running, or a worker can crash after doing its work but before completing). Exactly-once
execution is not provided and not claimed. What the database does guarantee (migration 0011):

* ``enqueue`` is idempotent per ``(tenant, job_type, idempotency_key)``. The idempotent request is that key
  plus its immutable parameters ``(binding_id, payload_digest, max_attempts)``: an identical request returns
  the existing job; reusing the key with any other parameter is refused (``QueueError``), never answered with
  an unrelated job;
* ``claim`` hands each claimable job to one worker at a time (``FOR UPDATE SKIP LOCKED``), counts an attempt,
  and issues a fresh lease token; expired leases are reclaimable, and expired leases whose attempts are
  exhausted are marked failed. A job whose stored payload no longer matches its ``payload_digest`` is never
  handed out: it is failed with ``payload_digest_mismatch``;
* ``complete`` and ``fail`` succeed only with the current lease token on a lease that is still valid at the
  **linearization point**: the job-row trigger of migration 0011, which runs while the acknowledging
  transaction holds the row lock, after any lock wait, against ``clock_timestamp()``. A stale or expired
  acknowledgement is refused (``StaleLease``) and its whole transaction, including any ``extra`` effects and
  outbox events, rolls back. Once that check has passed, the row lock keeps every other worker out until
  the transaction ends, so a lease that expires during the remaining statements cannot be reclaimed;
* outbox events are written in the same transaction that completes the job (a trigger enforces this),
  so an event exists if and only if its job completed; at most one event per (job, event type);
* ``relay`` hands unpublished events to a publisher and marks them published in one transaction; a publisher
  failure leaves all of that batch unpublished, so delivery to the publisher is at-least-once as well.

Consumers must therefore be idempotent (event IDs and job IDs are stable for that purpose). Every call is
tenant-scoped through ``tenancy.tenant_transaction``; the payload of an ``adapter.acquire`` job must name the
same tenant and binding as the job row, so a payload cannot substitute another tenant.
"""

import re
from contextlib import contextmanager
from dataclasses import dataclass

from ..contracts import canonical
from ..contracts.errors import ContractError
from ..core import errors as E
from ..core.protocol import GAP_REASONS
from ..core.protocol_v2 import GAP_REASONS as GAP_REASONS_V2
from .tenancy import tenant_transaction

MAX_PAYLOAD_BYTES = 1_048_576
MAX_EVENT_BYTES = 65_536
MAX_LEASE_SECONDS = 3600
MAX_BACKOFF_SECONDS = 3600
MAX_ATTEMPTS = 20          # matches the CHECK in migration 0011
MAX_CLAIM_BATCH = 100
MAX_RELAY_BATCH = 1000
LEASE_EXPIRED_SQLSTATE = "CAL01"  # raised by the job-row trigger of migration 0011
IDEMPOTENCY_KEY = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}", re.ASCII)
WORKER_ID = re.compile(r"[a-z0-9][a-z0-9._-]{0,63}", re.ASCII)
ERROR_CODE = re.compile(r"[a-z][a-z0-9_]{0,63}", re.ASCII)

# CA-MS-04 P1 (QUEUE-01, AT-30): the closed vocabulary of job error codes and each code's retry class.
# ``fail()`` refuses an unregistered code, and a ``retryable`` flag that differs from the code's class, before
# any statement runs. "retryable" codes are retried while attempts remain; "final" codes never are.
# A new code needs an entry here (and a review of its class); the database still checks only the format.
RETRYABLE, FINAL = "retryable", "final"
ERROR_CODES = {
    **{code: FINAL for code in E.ALL_CODES},                       # platform contract rejections
    # worker runtime failures (worker.runtime.FAILURE_GAPS; "rejected" is reported by its contract code)
    "timeout": RETRYABLE, "exit_nonzero": RETRYABLE, "spawn_failed": RETRYABLE, "orphaned_output": RETRYABLE,
    "cleanup_failed": RETRYABLE, "output_limit": FINAL, "isolation_unavailable": FINAL, "workdir_limit": FINAL,
    # a valid adapter result that reports a failed acquisition (platform_worker._failed_acquisition_code)
    **{"acquisition_" + reason: RETRYABLE for reason in GAP_REASONS}, "acquisition_failed_mixed": RETRYABLE,
    # CA-MS-05: the additional ca-adapter-protocol/0.2 gap reasons, and the scheduler's retry budget
    **{"acquisition_" + reason: RETRYABLE for reason in GAP_REASONS_V2 if reason not in GAP_REASONS},
    "retry_budget_exhausted": FINAL,
    # CA5-GPT-003: ca-adapter-protocol/0.2 failures that a retry cannot cure (0.1 classes are unchanged)
    "acquisition_resource_type_unsupported": FINAL, "acquisition_not_authorized": FINAL,
    "acquisition_failed_final": FINAL,
    # queue-internal codes
    "payload_digest_mismatch": FINAL, "worker_crashed": RETRYABLE,
    # synthetic test codes used by the queue and process test suites (synthetic data only)
    "synthetic_error": RETRYABLE, "late_acknowledgement": RETRYABLE,
}
# Set by the claim-time recovery only (migration 0011 trigger); never accepted from ``fail()``.
SYSTEM_ERROR_CODES = frozenset({"lease_expired_attempts_exhausted"})


class QueueError(ValueError):
    """A request the queue refuses (bad type, payload, lease or tenant substitution)."""


class StaleLease(RuntimeError):
    """The lease token is not current (expired, reclaimed or already acknowledged). Nothing changed."""


def _bounded_int(value, low, high, what):
    if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
        raise QueueError(f"{what} must be an integer in {low}..{high}")
    return value


@contextmanager
def _acknowledgement():
    """Map the trigger's lease-expiry refusal to ``StaleLease``; the transaction has already rolled back."""
    try:
        yield
    except Exception as exc:  # noqa: BLE001 - only the driver error with the lease SQLSTATE is translated
        if getattr(exc, "sqlstate", None) == LEASE_EXPIRED_SQLSTATE:
            raise StaleLease("lease expired before the acknowledgement; nothing was changed") from None
        raise


def _validate_acquire(payload, tenant_id, binding_id):
    if not isinstance(payload, dict) or payload.get("kind") != "job":
        raise QueueError("adapter.acquire payload must be a ca-adapter-protocol job document")
    if (payload.get("tenant_id"), payload.get("binding_id")) != (tenant_id, binding_id):
        raise QueueError("job payload names another tenant or binding")


def _validate_echo(payload, tenant_id, binding_id):
    if not isinstance(payload, dict) or set(payload) != {"n"} or not isinstance(payload["n"], int):
        raise QueueError("synthetic.echo payload must be {\"n\": <integer>}")


# Typed jobs: the only job types the queue accepts, each with its payload validator.
JOB_TYPES = {"adapter.acquire": _validate_acquire, "synthetic.echo": _validate_echo}


@dataclass(frozen=True)
class ClaimedJob:
    tenant_id: str
    job_id: str
    job_type: str
    binding_id: str
    payload: dict
    attempts: int
    max_attempts: int
    lease_token: str


def _s(value):
    return None if value is None else str(value)


def enqueue(db, tenant_id, binding_id, job_type, idempotency_key, payload, max_attempts=5):
    """Insert a job once per idempotency key. Returns ``(job_id, created)``."""
    validator = JOB_TYPES.get(job_type)
    if validator is None:
        raise QueueError("job type is not registered")
    if not isinstance(idempotency_key, str) or not IDEMPOTENCY_KEY.fullmatch(idempotency_key):
        raise QueueError("idempotency key is malformed")
    _bounded_int(max_attempts, 1, MAX_ATTEMPTS, "max_attempts")
    validator(payload, tenant_id, binding_id)
    try:
        data = canonical.canonical_bytes(payload)
        digest = canonical.digest(payload)
    except ContractError:
        raise QueueError("payload is not canonical-profile JSON") from None
    if len(data) > MAX_PAYLOAD_BYTES:
        raise QueueError("payload is too large")
    with tenant_transaction(db, tenant_id):
        rows = db.run(
            "INSERT INTO ca_platform.job (tenant_id, binding_id, job_type, idempotency_key, payload, payload_digest, "
            "max_attempts) VALUES (CAST(:t AS uuid), CAST(:b AS uuid), :y, :k, :p, :d, :m) "
            "ON CONFLICT (tenant_id, job_type, idempotency_key) DO NOTHING RETURNING job_id",
            t=tenant_id, b=binding_id, y=job_type, k=idempotency_key, p=data, d=digest, m=max_attempts)
        if rows:
            return _s(rows[0][0]), True
        existing = db.one("SELECT job_id, binding_id::text, payload_digest, max_attempts FROM ca_platform.job "
                          "WHERE job_type = :y AND idempotency_key = :k", y=job_type, k=idempotency_key)
    if existing is None:
        raise QueueError("idempotency conflict could not be resolved")
    for name, stored, requested in (("binding", existing[1], binding_id), ("payload", existing[2], digest),
                                    ("max_attempts", existing[3], max_attempts)):
        if stored != requested:
            raise QueueError(f"idempotency key reused with a different request ({name} differs)")
    return _s(existing[0]), False


def claim(db, tenant_id, worker_id, job_types, lease_seconds=30, limit=1):
    """Lease up to ``limit`` claimable jobs of ``job_types`` to ``worker_id``; returns ``ClaimedJob``s."""
    _bounded_int(lease_seconds, 1, MAX_LEASE_SECONDS, "lease_seconds")
    _bounded_int(limit, 1, MAX_CLAIM_BATCH, "limit")
    if not isinstance(worker_id, str) or not WORKER_ID.fullmatch(worker_id):
        raise QueueError("worker_id is malformed")
    if not job_types or not set(job_types) <= set(JOB_TYPES):
        raise QueueError("job type is not registered")
    with tenant_transaction(db, tenant_id):
        # Recovery: an expired lease whose attempts are exhausted can never run again.
        db.run("UPDATE ca_platform.job SET state = 'failed', last_error = 'lease_expired_attempts_exhausted', "
               "lease_owner = NULL, lease_token = NULL, lease_expires_at = NULL, updated_at = now(), "
               "completed_at = now() WHERE state = 'leased' AND lease_expires_at <= clock_timestamp() "
               "AND attempts >= max_attempts")
        rows = db.run(
            "WITH picked AS (SELECT job_id FROM ca_platform.job WHERE job_type = ANY(CAST(:jt AS text[])) "
            "AND attempts < max_attempts AND ((state = 'queued' AND available_at <= now()) "
            "OR (state = 'leased' AND lease_expires_at <= clock_timestamp())) "
            "ORDER BY available_at, created_at, job_id LIMIT :n FOR UPDATE SKIP LOCKED) "
            "UPDATE ca_platform.job j SET state = 'leased', attempts = j.attempts + 1, lease_owner = :w, "
            "lease_token = gen_random_uuid(), lease_expires_at = clock_timestamp() + make_interval(secs => CAST(:s AS double precision)), "
            "updated_at = now() FROM picked WHERE j.job_id = picked.job_id "
            "RETURNING j.tenant_id, j.job_id, j.job_type, j.binding_id, j.payload, j.attempts, j.max_attempts, "
            "j.lease_token, j.payload_digest",
            jt=sorted(job_types), n=limit, w=worker_id, s=lease_seconds)
    claimed, corrupt = [], []
    for r in rows:
        job = ClaimedJob(_s(r[0]), _s(r[1]), r[2], _s(r[3]), None, r[5], r[6], _s(r[7]))
        if job.tenant_id != tenant_id:  # defensive: row-level security already guarantees this
            raise QueueError("claimed a job of another tenant")
        try:
            payload = canonical.loads(bytes(r[4]))
            intact = canonical.digest(payload) == r[8]
        except ContractError:
            intact = False
        if not intact:  # the stored payload is not the one that was enqueued: never hand it out
            corrupt.append(job)
            continue
        claimed.append(ClaimedJob(job.tenant_id, job.job_id, job.job_type, job.binding_id, payload, job.attempts,
                                  job.max_attempts, job.lease_token))
    for job in corrupt:
        fail(db, job, "payload_digest_mismatch", retryable=False)
    return sorted(claimed, key=lambda j: j.job_id)


def complete(db, job, events=(), extra=None):
    """Mark ``job`` succeeded and write its outbox events in one transaction; ``StaleLease`` if not current.

    ``extra(db)``, when given, runs inside the same transaction before completion (for example to record
    resource identities), so the job's effects, its completion and its events commit or roll back together.
    """
    encoded = []
    for event_type, payload in events:
        try:
            data = canonical.canonical_bytes(payload)
        except ContractError:
            raise QueueError("event payload is not canonical-profile JSON") from None
        if len(data) > MAX_EVENT_BYTES:
            raise QueueError("event payload is too large")
        encoded.append((event_type, data))
    with _acknowledgement(), tenant_transaction(db, job.tenant_id):
        if extra is not None:
            extra(db)
        rows = db.run(
            "UPDATE ca_platform.job SET state = 'succeeded', lease_owner = NULL, lease_token = NULL, "
            "lease_expires_at = NULL, last_error = NULL, updated_at = now(), completed_at = now() "
            "WHERE job_id = CAST(:j AS uuid) AND state = 'leased' AND lease_token = CAST(:l AS uuid) "
            "AND lease_expires_at > clock_timestamp() RETURNING job_id", j=job.job_id, l=job.lease_token)
        if not rows:
            raise StaleLease("lease is not current; nothing was changed")
        for event_type, data in encoded:
            db.run("INSERT INTO ca_platform.outbox_event (tenant_id, job_id, event_type, payload) "
                   "VALUES (CAST(:t AS uuid), CAST(:j AS uuid), :e, :p)",
                   t=job.tenant_id, j=job.job_id, e=event_type, p=data)


def fail(db, job, error_code, base_delay_seconds=1, retryable=True, delay_seconds=None):
    """Record a failed attempt: requeue with backoff, or fail permanently when attempts are exhausted or the
    failure is not ``retryable`` (retrying cannot change the outcome). Returns the new state.

    CA-MS-05: ``delay_seconds`` (0..``MAX_BACKOFF_SECONDS``), when given, replaces the exponential backoff with
    that exact delay: a server's ``Retry-After``, or the scheduler's jittered backoff (``app.scheduler``)."""
    if not isinstance(error_code, str) or not ERROR_CODE.fullmatch(error_code):
        raise QueueError("error code is malformed")
    _bounded_int(base_delay_seconds, 0, MAX_BACKOFF_SECONDS, "base_delay_seconds")
    if delay_seconds is not None:
        _bounded_int(delay_seconds, 0, MAX_BACKOFF_SECONDS, "delay_seconds")
    if not isinstance(retryable, bool):
        raise QueueError("retryable must be a boolean")
    error_class = ERROR_CODES.get(error_code)
    if error_class is None:
        raise QueueError("error code is not registered")
    if retryable != (error_class == RETRYABLE):
        raise QueueError(f"retryable={retryable} contradicts the {error_class} class of this error code")
    with _acknowledgement(), tenant_transaction(db, job.tenant_id):
        rows = db.run(
            "UPDATE ca_platform.job SET state = CASE WHEN :r AND attempts < max_attempts THEN 'queued' ELSE 'failed' END"
            "::ca_platform.job_state, "
            "available_at = clock_timestamp() + make_interval(secs => "
            "COALESCE(CAST(:x AS double precision), "
            "LEAST(CAST(:d AS double precision) * power(2, attempts - 1), CAST(:cap AS double precision)))), "
            "completed_at = CASE WHEN :r AND attempts < max_attempts THEN NULL ELSE now() END, "
            "lease_owner = NULL, lease_token = NULL, lease_expires_at = NULL, last_error = :e, updated_at = now() "
            "WHERE job_id = CAST(:j AS uuid) AND state = 'leased' AND lease_token = CAST(:l AS uuid) "
            "AND lease_expires_at > clock_timestamp() RETURNING state::text",
            r=retryable, d=base_delay_seconds, cap=MAX_BACKOFF_SECONDS, e=error_code, j=job.job_id, l=job.lease_token,
            x=delay_seconds)
        if not rows:
            raise StaleLease("lease is not current; nothing was changed")
    return rows[0][0]


@dataclass(frozen=True)
class OutboxEvent:
    tenant_id: str
    event_id: str
    job_id: str
    event_type: str
    payload: dict


def relay(db, tenant_id, publish, limit=100):
    """Publish up to ``limit`` unpublished events and mark them published, atomically per batch."""
    _bounded_int(limit, 1, MAX_RELAY_BATCH, "limit")
    with tenant_transaction(db, tenant_id):
        rows = db.run("SELECT event_id, job_id, event_type, payload FROM ca_platform.outbox_event "
                      "WHERE published_at IS NULL ORDER BY created_at, event_id LIMIT :n FOR UPDATE SKIP LOCKED",
                      n=limit)
        events = [OutboxEvent(tenant_id, _s(r[0]), _s(r[1]), r[2], canonical.loads(bytes(r[3]))) for r in rows]
        for event in events:
            publish(event)  # an exception rolls back the whole batch: nothing is marked published
        if events:
            db.run("UPDATE ca_platform.outbox_event SET published_at = clock_timestamp(), "
                   "publish_attempts = publish_attempts + 1 WHERE event_id = ANY(CAST(:ids AS uuid[]))",
                   ids=[e.event_id for e in events])
    return len(events)


def job_age_ms(db, job):
    """Milliseconds since ``job`` was enqueued, by the database clock (CA-MS-05, CA5-GPT-003).

    ``created_at`` and ``attempts`` are durable, so a retry budget measured with them holds across worker
    restarts and between workers without a shared process clock. Read-only."""
    with tenant_transaction(db, job.tenant_id):
        row = db.one("SELECT EXTRACT(EPOCH FROM clock_timestamp() - created_at) * 1000 FROM ca_platform.job "
                     "WHERE job_id = CAST(:j AS uuid)", j=job.job_id)
    if row is None:
        raise QueueError("job is not visible to this tenant")
    return max(0, int(row[0]))


def stats(db, tenant_id):
    """Queue depth per state, the age of the oldest claimable job and the number of expired leases."""
    with tenant_transaction(db, tenant_id):
        depth = {r[0]: r[1] for r in db.run("SELECT state::text, count(*) FROM ca_platform.job GROUP BY 1")}
        row = db.one("SELECT COALESCE(EXTRACT(EPOCH FROM now() - min(created_at)), 0), "
                     "count(*) FILTER (WHERE state = 'leased' AND lease_expires_at <= now()) "
                     "FROM ca_platform.job WHERE state IN ('queued', 'leased')")
    return {"depth": {s: depth.get(s, 0) for s in ("queued", "leased", "succeeded", "failed")},
            "oldest_job_age_seconds": float(row[0]), "expired_leases": int(row[1])}



def reconcile_delivery(db, tenant_id, consumer_event_ids):
    """CA-MS-04 P7 (QUEUE-02, AT-19): compare the relay's acknowledgements with what a consumer recorded.

    ``published_at`` means only that the relay reports ``publish()`` returned (relay acknowledgement); it is
    not independent evidence of delivery. Delivery is established on the consumer side: ``consumer_event_ids``
    are the event IDs the consumer's own idempotent ledger holds. Read-only; returns
    ``{"published_not_delivered": [...], "delivered_not_published": [...], "unknown_to_outbox": [...]}``.
    """
    consumer = {str(e) for e in consumer_event_ids}
    with tenant_transaction(db, tenant_id):
        rows = db.run("SELECT event_id::text, published_at IS NOT NULL FROM ca_platform.outbox_event")
    published = {e for e, p in rows if p}
    known = {e for e, _ in rows}
    return {"published_not_delivered": sorted(published - consumer),
            "delivered_not_published": sorted((consumer & known) - published),
            "unknown_to_outbox": sorted(consumer - known)}
