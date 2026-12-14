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

  * **duplicate suppression**: a full scan's idempotency key is its binding, group and interval slot; a
    targeted request's is its binding, types, namespaces and coalescing window. ``queue.enqueue`` returns
    the existing job for a repeated key, so re-planning after a crash never doubles work;
  * **backpressure** with hysteresis: when a tenant's queued depth reaches ``high_watermark`` (or its oldest
    claimable job is older than ``max_job_age_s``), its scheduled scans are deferred, not dropped (their due
    time is kept) until depth falls to ``low_watermark``; targeted requests are coalesced. Every deferral
    is counted;
  * **fairness**: requests are emitted round-robin across tenants, at most ``per_tenant_burst`` per
    tenant per round, so a tenant with a large backlog cannot starve another; within a tenant, the oldest
    due request goes first;
  * **metrics**: queue depth and oldest-job age per tenant (``queue.stats``), plus scheduler counters.

``FairWorker`` claims across tenants round-robin with bounded per-tenant and global concurrency, using the
queue's leases (at-least-once; idempotent job IDs). Nothing here contacts a provider.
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


@dataclass
class Counters:
    emitted: int = 0
    deferred_backpressure: int = 0
    coalesced: int = 0
    throttled: int = 0
    by_tenant: dict = field(default_factory=dict)


class Scheduler:
    def __init__(self, clock, seed=0, high_watermark=100, low_watermark=50, max_job_age_s=900,
                 per_tenant_burst=1, max_pending=10_000):
        if not 0 <= low_watermark < high_watermark:
            raise ValueError("watermarks must satisfy 0 <= low < high")
        self.clock, self.rng = clock, random.Random(seed)
        self.high, self.low, self.max_age_s = high_watermark, low_watermark, max_job_age_s
        self.burst, self.max_pending = per_tenant_burst, max_pending
        self.plans = {}         # binding_id -> ScanPlan
        self.next_due = {}      # (binding_id, group) -> ms
        self.targeted = {}      # idempotency key -> Request
        self.pressure = {}      # tenant -> bool (hysteresis state)
        self.buckets = {}       # binding_id -> TokenBucket
        self.counters = Counters()
        self._cursor = 0

    def add_plan(self, plan, bucket=None):
        self.plans[plan.binding_id] = plan
        now = self.clock()
        for g in plan.groups:
            # first scan spread over the first interval, so many bindings do not start together
            self.next_due[(plan.binding_id, g.name)] = now + self.rng.randint(0, max(0, g.jitter_ms))
        if bucket is not None:
            self.buckets[plan.binding_id] = bucket

    def request_targeted(self, binding_id, resource_types, sub_scopes, acquisition_scope="namespaced"):
        """An event-triggered acquisition of specific types; coalesced within ``COALESCE_WINDOW_MS``."""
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
            return self.targeted[key]
        if len(self.targeted) >= self.max_pending:
            self.counters.deferred_backpressure += 1
            return None
        req = Request(plan.tenant_id, binding_id, "targeted", "targeted", types, subs, acquisition_scope, now, key)
        self.targeted[key] = req
        return req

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
        per_tenant = {}
        for (binding_id, gname), due in sorted(self.next_due.items(), key=lambda kv: (kv[1], kv[0])):
            if due > now:
                continue
            plan = self.plans[binding_id]
            group = next(g for g in plan.groups if g.name == gname)
            subs = plan.sub_scopes if group.acquisition_scope == "namespaced" else ()
            slot = due // group.interval_ms
            key = f"scan:{binding_id}:{gname}:{slot}"
            per_tenant.setdefault(plan.tenant_id, []).append(
                Request(plan.tenant_id, binding_id, "full_scan", gname, group.resource_types, subs,
                        group.acquisition_scope, due, key))
        for req in sorted(self.targeted.values(), key=lambda r: (r.due_ms, r.idempotency_key)):
            per_tenant.setdefault(req.tenant_id, []).insert(0, req)  # targeted first within a tenant
        return per_tenant

    def plan_round(self):
        """Requests to enqueue now, fair across tenants. Due times advance only for emitted scans."""
        now = self.clock()
        per_tenant = self._due(now)
        tenants = sorted(per_tenant)
        if tenants:
            k = self._cursor % len(tenants)
            tenants = tenants[k:] + tenants[:k]
            self._cursor += 1
        out = []
        progress = True
        taken = {t: 0 for t in tenants}
        while progress:
            progress = False
            for t in tenants:
                if taken[t] >= self.burst or not per_tenant[t]:
                    continue
                req = per_tenant[t][0]
                if req.kind == "full_scan" and self.pressure.get(t, False):
                    self.counters.deferred_backpressure += 1
                    per_tenant[t].pop(0)
                    progress = True
                    continue
                bucket = self.buckets.get(req.binding_id)
                if bucket is not None and not bucket.take():
                    self.counters.throttled += 1
                    per_tenant[t] = [r for r in per_tenant[t] if r.binding_id != req.binding_id]
                    progress = True
                    continue
                per_tenant[t].pop(0)
                taken[t] += 1
                out.append(req)
                self._emitted(req)
                progress = True
        return out

    def _emitted(self, req):
        self.counters.emitted += 1
        self.counters.by_tenant[req.tenant_id] = self.counters.by_tenant.get(req.tenant_id, 0) + 1
        if req.kind == "targeted":
            self.targeted.pop(req.idempotency_key, None)
            return
        plan = self.plans[req.binding_id]
        group = next(g for g in plan.groups if g.name == req.group)
        jitter = self.rng.randint(-group.jitter_ms, group.jitter_ms) if group.jitter_ms else 0
        base = (req.due_ms // group.interval_ms + 1) * group.interval_ms
        self.next_due[(req.binding_id, req.group)] = max(self.clock() + 1, base + jitter)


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

    Returns ``[(request, job_id, created)]``; ``created`` is False for a suppressed duplicate.
    """
    for tenant_id in sorted({p.tenant_id for p in scheduler.plans.values()}):
        scheduler.observe(tenant_id, queue.stats(db, tenant_id))
    out = []
    for req in scheduler.plan_round():
        job = make_job(req, request_job_id(req))
        job_id, created = queue.enqueue(db, req.tenant_id, req.binding_id, "adapter.acquire", req.idempotency_key,
                                        job.document, max_attempts=max_attempts)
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
