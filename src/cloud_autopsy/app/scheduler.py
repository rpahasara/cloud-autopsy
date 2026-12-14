"""Acquisition scheduling, throttling, backpressure and fairness (CA-MS-05 P7, ING-019). Provisional.

Built on the PostgreSQL queue and outbox (``db.queue``); no external queue or orchestrator. Every
time source is an injected millisecond clock and every random choice a seeded ``random.Random``, so each
decision is reproducible in tests.

Components:

``TokenBucket``      per-binding request budget (rate and burst); ``take`` never blocks.
``backoff_ms``       exponential backoff with full jitter: uniform in ``[0, min(cap, base * 2**attempt)]``.
``retry_after_ms``   a ``Retry-After`` value in seconds, bounded; HTTP dates are refused (no trusted
                     wall clock is assumed), falling back to backoff.
``RetryPolicy``      maximum attempts and maximum total retry duration; beyond either the failure is final
                     (``retry_budget_exhausted``). A ``Retry-After`` longer than the remaining budget is final
                     too: the scheduler never retries earlier than a server asked.
``ScanPlan``         one binding's resource-type groups, each with a bounded full-scan interval
                     (``MIN_INTERVAL_MS``..``MAX_INTERVAL_MS``) and a bounded jitter.
``Scheduler``        due full scans and event-triggered targeted acquisitions, emitted as queue requests:

  * **two-phase emission** (CA5-GPT-001): ``plan_round`` only proposes requests; nothing pending is removed
    and no due time advances until ``acknowledge`` confirms that the job was durably enqueued (created, or an
    identical existing job returned). ``release`` records a failure and keeps the request pending; ``dispatch``
    does both, per request, so a failing job construction or enqueue never loses work;
  * **duplicate suppression**: a full scan's idempotency key is its binding, group and **interval slot**; a
    targeted request's is its binding, types, namespaces and coalescing window. The slot is tracked explicitly
    (never derived from a jittered due time), and a fresh scheduler starts at the current slot, so a restart
    in the same interval re-plans the same key and the queue returns the existing job (deterministic job IDs,
    ``request_job_id``);
  * **backpressure** with hysteresis: when a tenant's queued depth reaches ``high_watermark`` (or its oldest
    claimable job is older than ``max_job_age_s``), all of its new enqueues are deferred, full scans and
    targeted requests alike (CA5-GPT-002), until depth falls to ``low_watermark``. Deferred work keeps its due
    time and is never dropped; every deferral is counted;
  * **targeted capacity**: ``request_targeted`` returns a ``TargetedDecision``: ``pending`` (accepted into this
    process's pending set), ``coalesced`` (an identical pending request already exists) or ``rejected`` with
    ``targeted_capacity`` and a retry hint, when the tenant's (``max_targeted_per_tenant``) or the process's
    (``max_pending``) pending set is full. A rejected request was never accepted; the caller retries it or a
    later full scan covers it. Pending requests are in-process state: they are durable only once enqueued
    (a process restart loses them; the next full scan of the binding covers their scope);
  * **fairness**: requests are emitted round-robin across tenants, at most ``per_tenant_burst`` per tenant per
    round, so a tenant with a large backlog cannot starve another; within a tenant, targeted and scheduled
    work alternate, so sustained targeted demand cannot starve full scans (and the reverse); within each kind
    the oldest due request goes first;
  * **metrics**: queue depth and oldest-job age per tenant (``queue.stats``), plus scheduler counters.

All of these limits are **in-process**: one scheduler instance enforces them over the requests it plans. They
are not distributed limits; two scheduler processes would each apply their own (the queue's idempotency keys
still suppress their duplicate enqueues).
"""

import hashlib
import math
import random
import re
import uuid
from dataclasses import dataclass, field

from ..db import queue

MIN_INTERVAL_MS = 60_000
MAX_INTERVAL_MS = 24 * 3600 * 1000
MAX_JITTER_FRACTION = 0.2
MAX_RETRY_AFTER_MS = 3600 * 1000
COALESCE_WINDOW_MS = 30_000
# Fixed namespace for deterministic job IDs (``request_job_id``); changing it would change every derived ID.
_JOB_NAMESPACE = uuid.UUID("5f0c6b52-8a3e-4c1d-9b7e-ca0505000001")
GROUP_NAME = re.compile(r"[a-z][a-z0-9_-]{0,31}", re.ASCII)


class TokenBucket:
    def __init__(self, rate_per_s, burst, clock):
        if not (rate_per_s > 0 and isinstance(burst, int) and burst >= 1):
            raise ValueError("token bucket needs a positive rate and burst")
        self.rate, self.burst, self.clock = rate_per_s, burst, clock
        self.tokens, self.updated = float(burst), clock()

    def _refill(self):
        now = self.clock()
        self.tokens = min(self.burst, self.tokens + (now - self.updated) * self.rate / 1000.0)
        self.updated = now

    def take(self, n=1):
        self._refill()
        if self.tokens >= n:
            self.tokens -= n
            return True
        return False

    def refund(self, n=1):
        """Return ``n`` tokens taken for work that was not enqueued (bounded by the burst)."""
        self.tokens = min(self.burst, self.tokens + n)

    def wait_ms(self, n=1):
        self._refill()
        return 0 if self.tokens >= n else math.ceil((n - self.tokens) * 1000.0 / self.rate)


def backoff_ms(attempt, rng, base_ms=1000, cap_ms=300_000):
    """Full-jitter exponential backoff for ``attempt`` (1 = the first retry)."""
    if attempt < 1:
        raise ValueError("attempt starts at 1")
    return rng.randint(0, min(cap_ms, base_ms * 2 ** min(attempt - 1, 30)))


def retry_after_ms(value):
    """Milliseconds from a ``Retry-After`` header value in seconds, bounded; None if absent or not seconds."""
    if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
        seconds = value
    elif isinstance(value, str) and value.isascii() and value.isdigit() and len(value) <= 7:
        seconds = int(value)
    else:
        return None  # absent, negative, or an HTTP-date: no trusted wall clock to compare it with
    return min(seconds * 1000, MAX_RETRY_AFTER_MS)


@dataclass(frozen=True)
class RetryPolicy:
    max_attempts: int = 5
    max_total_ms: int = 15 * 60 * 1000
    base_ms: int = 1000
    cap_ms: int = 300_000

    def decide(self, attempt, first_failure_ms, now_ms, rng, retry_after=None):
        """``("retry", delay_ms)`` or ``("final", "retry_budget_exhausted")`` after failure number ``attempt``."""
        if attempt >= self.max_attempts:
            return "final", "retry_budget_exhausted"
        delay = backoff_ms(attempt, rng, self.base_ms, self.cap_ms)
        server = retry_after_ms(retry_after) if retry_after is not None else None
        if server is not None:
            delay = max(delay, server)  # never earlier than the server asked
        if now_ms + delay - first_failure_ms > self.max_total_ms:
            return "final", "retry_budget_exhausted"
        return "retry", delay


@dataclass(frozen=True)
class Group:
    name: str
    resource_types: tuple
    interval_ms: int
    jitter_ms: int = 0
    acquisition_scope: str = "namespaced"

    def __post_init__(self):
        if not MIN_INTERVAL_MS <= self.interval_ms <= MAX_INTERVAL_MS:
            raise ValueError("scan interval is outside the allowed bounds")
        if not 0 <= self.jitter_ms <= int(self.interval_ms * MAX_JITTER_FRACTION):
            raise ValueError("jitter exceeds the allowed fraction of the interval")
        if not self.resource_types:
            raise ValueError("a group needs at least one resource type")
        if not GROUP_NAME.fullmatch(self.name):
            raise ValueError("group name is malformed")


@dataclass(frozen=True)
class ScanPlan:
    tenant_id: str
    binding_id: str
    sub_scopes: tuple
    groups: tuple


@dataclass(frozen=True)
class Request:
    tenant_id: str
    binding_id: str
    kind: str              # "full_scan" or "targeted"
    group: str
    resource_types: tuple
    sub_scopes: tuple
    acquisition_scope: str
    due_ms: int
    idempotency_key: str
    slot: int = -1         # full scans: the interval slot the key names; -1 for targeted requests


@dataclass(frozen=True)
class TargetedDecision:
    status: str            # "pending", "coalesced" or "rejected"
    request: object = None
    reason: str = None     # "targeted_capacity" when rejected
    retry_after_ms: int = 0


@dataclass
class Counters:
    emitted: int = 0
    deferred_backpressure: int = 0
    coalesced: int = 0
    throttled: int = 0
    rejected_targeted: int = 0
    enqueue_failed: int = 0
    by_tenant: dict = field(default_factory=dict)


class Scheduler:
    def __init__(self, clock, seed=0, high_watermark=100, low_watermark=50, max_job_age_s=900,
                 per_tenant_burst=1, max_pending=10_000, max_targeted_per_tenant=100):
        if not 0 <= low_watermark < high_watermark:
            raise ValueError("watermarks must satisfy 0 <= low < high")
        if per_tenant_burst < 1 or max_pending < 1 or max_targeted_per_tenant < 1:
            raise ValueError("burst and pending limits must be at least 1")
        self.clock, self.rng = clock, random.Random(seed)
        self.high, self.low, self.max_age_s = high_watermark, low_watermark, max_job_age_s
        self.burst, self.max_pending, self.max_targeted = per_tenant_burst, max_pending, max_targeted_per_tenant
        self.plans = {}         # binding_id -> ScanPlan
        self.next_due = {}      # (binding_id, group) -> ms
        self.slot = {}          # (binding_id, group) -> the interval slot of the next full scan
        self.targeted = {}      # idempotency key -> Request (pending, in-process, not yet enqueued)
        self.pressure = {}      # tenant -> bool (hysteresis state)
        self.buckets = {}       # binding_id -> TokenBucket
        self.failures = {}      # idempotency key -> (consecutive enqueue failures, exception type name)
        self.counters = Counters()
        self._cursor = 0
        self._last_kind = {}    # tenant -> kind of its last acknowledged request (targeted/scan alternation)

    def add_plan(self, plan, bucket=None):
        self.plans[plan.binding_id] = plan
        now = self.clock()
        for g in plan.groups:
            # The first scan is the current slot's (so a restart in the same interval re-plans the same key);
            # its time is spread over the jitter, so many bindings do not start together.
            self.slot[(plan.binding_id, g.name)] = now // g.interval_ms
            self.next_due[(plan.binding_id, g.name)] = now + self.rng.randint(0, max(0, g.jitter_ms))
        if bucket is not None:
            self.buckets[plan.binding_id] = bucket

    def request_targeted(self, binding_id, resource_types, sub_scopes, acquisition_scope="namespaced"):
        """An event-triggered acquisition of specific types; coalesced within ``COALESCE_WINDOW_MS``.

        Returns a ``TargetedDecision``. ``pending`` means accepted into this process's pending set (it is
        enqueued by a later ``dispatch``, after any backpressure); ``rejected`` means not accepted."""
        plan = self.plans[binding_id]
        if not set(sub_scopes) <= set(plan.sub_scopes):
            raise ValueError("targeted sub-scopes are outside the binding's plan")
        now = self.clock()
        window = now // COALESCE_WINDOW_MS
        types, subs = tuple(sorted(set(resource_types))), tuple(sorted(set(sub_scopes)))
        what = hashlib.sha256(("\n".join(types) + "\0" + "\n".join(subs) + "\0" + acquisition_scope)
                              .encode("utf-8")).hexdigest()[:24]
        key = f"tgt:{binding_id}:{what}:{window}"
        if key in self.targeted:
            self.counters.coalesced += 1
            return TargetedDecision("coalesced", self.targeted[key])
        tenant_pending = sum(1 for r in self.targeted.values() if r.tenant_id == plan.tenant_id)
        if len(self.targeted) >= self.max_pending or tenant_pending >= self.max_targeted:
            self.counters.rejected_targeted += 1
            return TargetedDecision("rejected", None, "targeted_capacity",
                                    COALESCE_WINDOW_MS - now % COALESCE_WINDOW_MS)
        req = Request(plan.tenant_id, binding_id, "targeted", "targeted", types, subs, acquisition_scope, now, key)
        self.targeted[key] = req
        return TargetedDecision("pending", req)

    def observe(self, tenant_id, stats):
        """Update the tenant's backpressure state from ``queue.stats`` (with hysteresis)."""
        depth = stats["depth"]["queued"] + stats["depth"]["leased"]
        old = stats["oldest_job_age_seconds"]
        on = self.pressure.get(tenant_id, False)
        if not on and (depth >= self.high or old >= self.max_age_s):
            on = True
        elif on and depth <= self.low and old < self.max_age_s:
            on = False
        self.pressure[tenant_id] = on
        return on

    def _due(self, now):
        scans, targeted = {}, {}
        for (binding_id, gname), due in sorted(self.next_due.items(), key=lambda kv: (kv[1], kv[0])):
            if due > now:
                continue
            plan = self.plans[binding_id]
            group = next(g for g in plan.groups if g.name == gname)
            subs = plan.sub_scopes if group.acquisition_scope == "namespaced" else ()
            slot = self.slot[(binding_id, gname)]
            key = f"scan:{binding_id}:{gname}:{slot}"
            scans.setdefault(plan.tenant_id, []).append(
                Request(plan.tenant_id, binding_id, "full_scan", gname, group.resource_types, subs,
                        group.acquisition_scope, due, key, slot))
        for req in sorted(self.targeted.values(), key=lambda r: (r.due_ms, r.idempotency_key)):
            targeted.setdefault(req.tenant_id, []).append(req)
        return scans, targeted

    def plan_round(self):
        """Requests to enqueue now, fair across tenants. Proposes only: nothing pending is removed and no due
        time advances until ``acknowledge`` (or ``dispatch``) confirms the durable enqueue."""
        now = self.clock()
        scans, targeted = self._due(now)
        tenants = sorted(set(scans) | set(targeted))
        if tenants:
            k = self._cursor % len(tenants)
            tenants = tenants[k:] + tenants[:k]
            self._cursor += 1
        for t in tenants:
            if self.pressure.get(t, False):  # backpressure: every new enqueue of this tenant waits
                self.counters.deferred_backpressure += len(scans.get(t, ())) + len(targeted.get(t, ()))
                scans.pop(t, None)
                targeted.pop(t, None)
        out = []
        taken = {t: 0 for t in tenants}
        last = dict(self._last_kind)
        progress = True
        while progress:
            progress = False
            for t in tenants:
                queues = [q for q in (targeted.get(t), scans.get(t)) if q]
                if taken[t] >= self.burst or not queues:
                    continue
                if len(queues) == 2 and last.get(t) == "targeted":
                    queues.reverse()  # alternate: a scan after a targeted request, and the reverse
                q = queues[0]
                req = q[0]
                bucket = self.buckets.get(req.binding_id)
                if bucket is not None and not bucket.take():
                    self.counters.throttled += 1
                    for kind in (targeted, scans):  # the binding waits for tokens this round
                        if t in kind:
                            kind[t] = [r for r in kind[t] if r.binding_id != req.binding_id]
                    progress = True
                    continue
                q.pop(0)
                taken[t] += 1
                last[t] = req.kind
                out.append(req)
                progress = True
        return out

    def acknowledge(self, req):
        """The request's job is durably enqueued (created, or an identical existing job was returned)."""
        self.counters.emitted += 1
        self.counters.by_tenant[req.tenant_id] = self.counters.by_tenant.get(req.tenant_id, 0) + 1
        self.failures.pop(req.idempotency_key, None)
        self._last_kind[req.tenant_id] = req.kind
        if req.kind == "targeted":
            self.targeted.pop(req.idempotency_key, None)
            return
        pos = (req.binding_id, req.group)
        if self.slot.get(pos) != req.slot:
            return  # a stale acknowledgement (that slot already advanced): nothing to do
        plan = self.plans[req.binding_id]
        group = next(g for g in plan.groups if g.name == req.group)
        now = self.clock()
        # A scan that ran late (deferred) also covers the slot it ran in: missed slots are not replayed.
        nxt = max(req.slot + 1, now // group.interval_ms + 1)
        jitter = self.rng.randint(-group.jitter_ms, group.jitter_ms) if group.jitter_ms else 0
        self.slot[pos] = nxt
        self.next_due[pos] = max(now + 1, nxt * group.interval_ms + jitter)

    def release(self, req, reason):
        """The request was not enqueued: it stays pending (or due), and the failure is recorded."""
        self.counters.enqueue_failed += 1
        count = self.failures.get(req.idempotency_key, (0, None))[0] + 1
        self.failures[req.idempotency_key] = (count, reason)
        bucket = self.buckets.get(req.binding_id)
        if bucket is not None:
            bucket.refund()


def request_job_id(req):
    """The job ID of a request: a UUID derived from its tenant, binding and idempotency key.

    A restarted or duplicated scheduler re-plans the same slot with the same key, so it must also build the
    same job (the queue refuses a reused key whose payload differs). A random job ID per planning round would
    turn every duplicate into a refused request instead of a suppressed one.
    """
    return str(uuid.uuid5(_JOB_NAMESPACE, f"{req.tenant_id}/{req.binding_id}/{req.idempotency_key}"))


def dispatch(db, scheduler, make_job, max_attempts=5):
    """Enqueue one fair round. ``make_job(request, job_id)`` returns an authorized ``protocol_v2.Job`` with
    that job ID (or raises); for a given request it must build the same job every time.

    Each request is acknowledged only after ``queue.enqueue`` returned (a new job, or the identical existing
    one); a request whose job construction or enqueue raises is released and stays pending, so it is planned
    again in a later round. Returns ``[(request, job_id, created)]`` for the acknowledged requests; ``created``
    is False for a suppressed duplicate. Failures are in ``scheduler.failures`` and ``counters.enqueue_failed``.
    """
    for tenant_id in sorted({p.tenant_id for p in scheduler.plans.values()}):
        scheduler.observe(tenant_id, queue.stats(db, tenant_id))
    out = []
    for req in scheduler.plan_round():
        try:
            job = make_job(req, request_job_id(req))
            job_id, created = queue.enqueue(db, req.tenant_id, req.binding_id, "adapter.acquire",
                                            req.idempotency_key, job.document, max_attempts=max_attempts)
        except Exception as exc:  # noqa: BLE001 - recorded by type only; the request stays pending
            scheduler.release(req, type(exc).__name__)
            continue
        scheduler.acknowledge(req)
        out.append((req, job_id, created))
    return out


def metrics(db, tenant_ids):
    """Queue depth and oldest claimable job age per tenant (``queue.stats``)."""
    return {t: queue.stats(db, t) for t in sorted(tenant_ids)}


class FairWorker:
    """Round-robin claims across tenants with bounded per-tenant and global concurrency (leases kept)."""

    def __init__(self, tenants, per_tenant_limit=1, global_limit=4):
        if per_tenant_limit < 1 or global_limit < 1:
            raise ValueError("concurrency limits must be at least 1")
        self.tenants = sorted(tenants)
        self.per_tenant, self.global_limit = per_tenant_limit, global_limit
        self.in_flight = {t: 0 for t in self.tenants}
        self._cursor = 0

    def next_tenants(self):
        """Tenants eligible for one claim each, in this round's fair order."""
        if sum(self.in_flight.values()) >= self.global_limit or not self.tenants:
            return []
        k = self._cursor % len(self.tenants)
        self._cursor += 1
        order = self.tenants[k:] + self.tenants[:k]
        room = self.global_limit - sum(self.in_flight.values())
        return [t for t in order if self.in_flight[t] < self.per_tenant][:room]

    def started(self, tenant):
        self.in_flight[tenant] += 1

    def finished(self, tenant):
        self.in_flight[tenant] = max(0, self.in_flight[tenant] - 1)


def retry_delay_seconds(policy, attempt, first_failure_ms, now_ms, rng, retry_after=None):
    """The queue delay for ``queue.fail(..., delay_seconds=...)``, or None when the failure must be final."""
    decision, value = policy.decide(attempt, first_failure_ms, now_ms, rng, retry_after)
    if decision == "final":
        return None
    return min(queue.MAX_BACKOFF_SECONDS, math.ceil(value / 1000))
