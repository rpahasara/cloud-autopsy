"""AWS S3 adapter: inventory of general purpose buckets (CA-MS-06 Stage 3B-2; adapter ``aws-s3`` 0.1.0). Synthetic only.

Job document in, ``ca-adapter-protocol/0.5`` result document out, for one account and one region. A separate adapter:
the ``aws-ec2`` adapters, their caller and their outputs are not touched. It is called by tests only, not by the
worker, the scheduler, an agent or the runtime entry-point table.

* **Requests.** Only ``ListBuckets``, to the endpoint of the job's region, with ``bucket-region`` and ``max-buckets``
  on every page. The listing ends only when a page has no ``ContinuationToken`` member; a null one is malformed.
* **All or nothing per listing.** A page that fails, is refused or is not reached fails the result, and nothing of the
  earlier pages is reported. An expired token is never a reason to start again: in S3 ``ExpiredToken`` and
  ``InvalidToken`` are about credentials. A redirect is never followed.
* **Owner.** ``Owner.ID`` is compared between pages, in memory, only to refuse a listing that contradicts itself. The
  gap does not say why, and equal or missing values prove nothing.
* **Items.** ``specs_s3``. A left-out or repeated item makes the inventory partial.
* **Health and relationships** are ``unsupported`` when requested. Changes cannot be requested.
* The adapter does not know its acquisition, its credentials or the generation of what it lists.

``complete`` means complete as returned by ``ListBuckets`` for this account and region. It does not mean that a bucket
still exists or that none is missing, and a missing bucket is never a deletion.
"""

from . import adapter as A
from . import adapter_v3 as V
from . import specs as S
from . import specs_s3 as S3
from . import transport as T

PROTOCOL_VERSION = "ca-adapter-protocol/0.5"
ADAPTER_ID, ADAPTER_VERSION = "aws-s3", "0.1.0"
MAX_RESOURCES = 5000
CAPABILITIES = ("health", "inventory", "relationships")
CREDENTIAL_CODES = frozenset({"ExpiredToken", "InvalidToken", "TokenRefreshRequired"})
THROTTLE_CODES = A.THROTTLE_CODES | {"SlowDown"}


class Context:
    """The parts of a job this adapter uses, checked before any request is made."""

    def __init__(self, job):
        if not isinstance(job, dict) or (job.get("contract_version"), job.get("kind")) != (PROTOCOL_VERSION, "job"):
            raise ValueError(f"not a {PROTOCOL_VERSION} job")
        if (job.get("adapter_id"), job.get("adapter_version")) != (ADAPTER_ID, ADAPTER_VERSION):
            raise ValueError("not a job of this adapter version")
        if job.get("actor_policy") != V.ACTOR_POLICY:
            raise ValueError("restricted-1: only the withhold actor policy is supported")
        if job.get("acquisition_scope") != "cluster" or job.get("sub_scopes") != [] or job.get("mode") != "scan":
            raise ValueError("an S3 job is one scan of one account and region, without sub-scopes")
        self.scope = S3.scope_of(job.get("partition"), job.get("scope"))
        if self.scope is None:
            raise ValueError("job scope is not an account and region of the partition aws")
        if job.get("resource_types") != [S3.BUCKET] or job.get("operations") != [S3.LIST_OPERATION]:
            raise ValueError("an S3 job names the bucket type and its one listing operation")
        requested = job.get("requested_capabilities")
        pairs = [(c.get("type"), c.get("capability")) if isinstance(c, dict) else (None, None)
                 for c in requested] if isinstance(requested, list) else []
        if (S3.BUCKET, "inventory") not in pairs or any(t != S3.BUCKET or c not in CAPABILITIES for t, c in pairs) or \
                len(set(pairs)) != len(pairs):
            raise ValueError("requested capabilities are not supported")
        limits = job.get("limits")
        if not isinstance(limits, dict) or \
                any(type(limits.get(k)) is not int for k in ("max_resources", "max_output_bytes", "max_runtime_ms")):
            raise ValueError("job limits are malformed")
        self.capabilities = sorted(c for _t, c in pairs)
        self.refusals = {k: 0 for k in V.REFUSAL_CODES}


class Listing:
    """One listing: its requests, its checks and the one gap that ended it, if any."""

    def __init__(self, scope, transport, clock, sleep, deadline):
        self.transport, self.clock, self.sleep, self.deadline = transport, clock, sleep, deadline
        self.subject = f"bucket-region={scope.region}&max-buckets={S3.MAX_BUCKETS}&endpoint-region={scope.region}"
        self.gap, self.retry_after_ms = None, 0

    def _end(self, reason):
        self.gap = reason

    def _response(self, token):
        """One page's decoded body, or ``None`` after recording the gap."""
        service, action = S3.READ_OPERATIONS[S3.LIST_OPERATION]
        for attempt in range(1, A.MAX_ATTEMPTS + 1):
            if self.clock() >= self.deadline:
                return self._end("timeout")
            hint = 0
            try:
                resp = self.transport.call(service, action, token, self.subject)
            except T.TransportFailure as exc:
                reason = "timeout" if exc.kind == "timeout" else "api_unavailable"
            else:
                if resp.status == 200 and resp.error is None:
                    try:
                        return T.strict_loads(resp.body)
                    except T.BodyInvalid as exc:
                        return self._end("limit_reached" if str(exc) == "too large" else "invalid_response")
                if resp.status < 400:  # every redirect, whatever code it carries
                    return self._end("adapter_error")
                if resp.status == 403 or resp.error in CREDENTIAL_CODES:
                    return self._end("permission_denied")
                if resp.status == 429 or resp.error in THROTTLE_CODES:
                    reason, hint = "throttled", A._retry_after_ms(resp.headers)
                    self.retry_after_ms = max(self.retry_after_ms, hint)
                elif resp.status >= 500:
                    reason = "api_unavailable"
                else:  # every other client error
                    return self._end("adapter_error")
            wait = max(hint, min(A.MAX_BACKOFF_MS, A.BACKOFF_MS * 2 ** (attempt - 1)))
            if attempt == A.MAX_ATTEMPTS or self.clock() + wait >= self.deadline:
                return self._end(reason)
            self.sleep(wait)

    def read(self):
        """All raw items, or ``None``. The listing is refused as a whole when any page is not what was asked for."""
        items, tokens, owners, token = [], set(), set(), None
        for _page in range(A.MAX_PAGES):
            body = self._response(token)
            if body is None:
                return None
            buckets = body.get("Buckets")
            if not isinstance(buckets, list) or len(buckets) > S3.MAX_BUCKETS or body.get("Prefix") is not None or \
                    not self._one_owner(body.get("Owner"), owners):
                return self._end("invalid_response")
            items.extend(buckets)
            if "ContinuationToken" not in body:
                return items
            token = body["ContinuationToken"]
            if S.text(token, A.TOKEN) is None or token in tokens:
                return self._end("invalid_response")
            tokens.add(token)
        return self._end("limit_reached")

    @staticmethod
    def _one_owner(owner, owners):
        """False for a malformed owner, or one that differs from an earlier page's. Absent evidence is no evidence."""
        if owner is None:
            return True
        if not isinstance(owner, dict):
            return False
        value = owner.get("ID")
        if value is not None:
            if S.text(value, S3.OWNER_ID) is None:
                return False
            owners.add(value)
        return len(owners) <= 1


def _result(job, ctx, status, resources, coverage, gaps, diagnostics):
    doc = V._envelope(job, ctx, status, resources, coverage, gaps, [], [], diagnostics, [])
    doc["contract_version"] = PROTOCOL_VERSION
    return doc


def _failed(job, ctx, reason, diagnostics):
    return _result(job, ctx, "failed", [], [], [{"type": S3.BUCKET, "sub_scope": None, "capability": "inventory",
                                                 "reason": reason}], diagnostics)


def acquire(job, transport, clock, sleep):
    """Acquire one job. ``clock()`` returns milliseconds; ``sleep(ms)`` waits (both injected)."""
    ctx = Context(job)
    limits, diagnostics = job["limits"], {k: 0 for k in A.DIAGNOSTICS}
    listing = Listing(ctx.scope, transport, clock, sleep,
                      clock() + max(1, limits["max_runtime_ms"] - A.RUNTIME_MARGIN_MS))
    items = listing.read()
    diagnostics["retry_after_ms"] = listing.retry_after_ms
    if items is None:
        return _failed(job, ctx, listing.gap, diagnostics)
    admitted, reasons = S3.admit(items, ctx.scope)
    diagnostics["duplicates"] = reasons.get("name_repeated", 0)
    gaps = {S3.REASONS[code] for code in reasons}
    names = sorted(admitted)
    bound = min(MAX_RESOURCES, limits["max_resources"])
    if len(names) > bound:
        names = names[:bound]
        gaps.add("limit_reached")
    coverage = [{"type": S3.BUCKET, "sub_scope": None, "capability": c,
                 "outcome": "unsupported" if c != "inventory" else "partial" if gaps else "complete",
                 "basis": "none" if c != "inventory" else "full_scan"} for c in ctx.capabilities]
    status = "complete" if all(c["outcome"] == "complete" for c in coverage) else "partial"
    doc = _result(job, ctx, status, [{"type": S3.BUCKET, "operation": S3.LIST_OPERATION, "native": admitted[n]}
                                     for n in names], coverage,
                  [{"type": S3.BUCKET, "sub_scope": None, "capability": "inventory", "reason": r}
                   for r in sorted(gaps)], diagnostics)
    if len(encode(doc)) > limits["max_output_bytes"]:
        return _failed(job, ctx, "limit_reached", diagnostics)
    return doc


encode = A.encode
