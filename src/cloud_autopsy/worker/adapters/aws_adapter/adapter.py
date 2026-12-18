"""Job document in, ``ca-adapter-protocol/0.2`` result document out: AWS EC2 (CA-MS-06 Tier 1 synthetic stage).

Provisional, unreviewed, synthetic only. ``acquire(job, transport, clock, sleep)`` lists every requested type
of one AWS account and region (the trusted binding's scope), in the fixed order ``specs.ORDER``:

* **Pagination**: ``NextToken`` pages, at most ``MAX_PAGES``. A token that is not a bounded string of the
  token alphabet, or that repeats, is ``invalid_response``; an expired token restarts the listing once
  (``list_restarts``) and a second expiry is ``resource_version_expired``. Too many pages is ``limit_reached``.
* **Throttling and retry**: throttling errors (``Throttling``, ``RequestLimitExceeded``, HTTP 429), server
  errors and transport failures are retried at most ``MAX_ATTEMPTS`` times in all, with exponential backoff
  and a ``Retry-After`` hint when one is present (bounded by ``MAX_RETRY_AFTER_MS``), and never past the job's
  runtime budget. Exhaustion is ``throttled``, ``api_unavailable`` or ``timeout``; the largest hint is reported
  in ``retry_after_ms``. Permission errors are ``permission_denied`` and never retried.
* **Responses**: bodies are parsed strictly (no duplicate keys, no NaN/Infinity, at most
  ``transport.MAX_RESPONSE_BYTES``; larger is ``limit_reached``). A body without its item array is
  ``invalid_response``.
* **Items**: each item is projected (``specs``). An item whose identifier is not a string of the type's pattern
  (including lists, objects, numbers, booleans and null: checked before any use as a key), whose owner account
  or availability zone is outside the job's account and region, or whose fields or timestamps are malformed is
  refused: counted, never returned, and its stream reports ``invalid_response`` (no coverage). Identical
  duplicates are counted once; conflicting duplicates are all withheld and ``invalid_response``.
* **Health** (``ec2_describe_instance_status``, when the job requests it): status checks per instance. An
  instance without status evidence keeps ``unknown``; unknown is never healthy.
* **Change history** (``watch`` mode, ``cloudtrail_lookup_events``): after the listings the adapter waits for
  the watch window and looks up CloudTrail management events once. Accepted events become ``observed``
  changes of ``aws.ec2.instance``, ordered by event time and event ID (``sequence`` is that order, not a
  provider sequence). CloudTrail gives no continuity proof and delivers events with a delay, so a watch job
  **always** reports ``continuity_gap`` for the instance stream: a missing event is never evidence that
  nothing changed, and no ``event_continuity`` coverage is ever claimed. Failed calls (``errorCode``),
  read-only calls and other event types are not changes; events of another account or region, events outside
  the window and events whose outer fields contradict the embedded record are refused (``invalid_response``).
  Event times are compared numerically at their stated precision (``specs.Timestamp``), never lexically.
  ``TerminateInstances`` is ``modified`` (termination started), never ``deleted``. **Actors are not
  represented**: protocol 0.2 changes carry no actor and no time interval, so ``userIdentity`` is dropped
  (counted in ``fields_dropped``) and the event time is used only for ordering.
* **No deletion is inferred**: this adapter never emits ``inferred`` changes; an incomplete scan only
  produces gaps.

The status is ``complete`` without gaps, ``failed`` when nothing was acquired, else ``partial``. A result
larger than ``max_output_bytes`` drops its changes first (the instance stream then also reports
``limit_reached``) and, if still too large, becomes a failed ``limit_reached`` result.
"""

import json
import re
from datetime import datetime, timedelta, timezone

from . import relationships as RL
from . import specs as S
from . import transport as T

PROTOCOL_VERSION = "ca-adapter-protocol/0.2"
DIAGNOSTICS = ("duplicates", "fields_dropped", "list_restarts", "ordering_anomalies", "retry_after_ms",
               "watch_resumes")
RUNTIME_MARGIN_MS = 2000
MAX_PAGES = 50              # PROVISIONAL, per listing
MAX_ATTEMPTS = 4            # PROVISIONAL: one call plus three retries
BACKOFF_MS = 200
MAX_BACKOFF_MS = 5000
MAX_RETRY_AFTER_MS = 30_000
MAX_EVENTS = 1000           # PROVISIONAL, per job
TOKEN = re.compile(r"[A-Za-z0-9+/=_.-]{1,1024}", re.ASCII)
EVENT_ID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", re.ASCII)
THROTTLE_CODES = frozenset({"Throttling", "ThrottlingException", "RequestLimitExceeded", "TooManyRequestsException"})
DENIED_CODES = frozenset({"UnauthorizedOperation", "AccessDenied", "AccessDeniedException", "UnauthorizedAccess"})
EXPIRED_TOKEN_CODES = frozenset({"InvalidNextToken", "InvalidNextTokenException", "InvalidPaginationToken"})
# Successful API calls and the change they support (AWS-GPT-002). An accepted call does not prove that a
# lifecycle transition completed: RunInstances creates the instance record (``pending``), so ``added`` is
# supported; TerminateInstances only starts ``shutting-down``, so it is ``modified``, never ``deleted`` (a
# completed termination is not observable from the API call); Start/Stop start a transition (``modified``).
EVENT_CHANGES = {"RunInstances": "added", "TerminateInstances": "modified", "StartInstances": "modified",
                 "StopInstances": "modified", "ModifyInstanceAttribute": "modified"}
SYNTHETIC_EPOCH = datetime(2026, 1, 1, tzinfo=timezone.utc)  # fake-clock millisecond 0 (synthetic time)
_EXPIRED = object()


def encode(doc):
    return json.dumps(doc, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def iso(ms):
    return (SYNTHETIC_EPOCH + timedelta(milliseconds=ms)).strftime("%Y-%m-%dT%H:%M:%S.") + f"{ms % 1000:03d}Z"


def _envelope(job, status, resources, coverage, gaps, changes, edges, diagnostics):
    return {"contract_version": PROTOCOL_VERSION, "kind": "result", "job_id": job["job_id"],
            "tenant_id": job["tenant_id"], "binding_id": job["binding_id"], "adapter_id": job["adapter_id"],
            "adapter_version": job["adapter_version"], "manifest_digest": job["manifest_digest"],
            "status": status, "resources": resources, "coverage": coverage, "gaps": gaps, "changes": changes,
            "relationships": edges, "diagnostics": diagnostics}


def failed(job, reason):
    return _envelope(job, "failed", [], [], [{"type": None, "sub_scope": None, "reason": reason}], [], [],
                     {k: 0 for k in DIAGNOSTICS})


class RequestRefused(Exception):
    """The adapter tried an operation outside the job's read allowlist (a programming error, never sent)."""


class Stream:
    def __init__(self, type_key):
        self.type_key = type_key
        self.items = {}          # identifier -> projection
        self.conflicts = set()
        self.gaps = []
        self.listed = False
        self.changes = []
        self.retry_after_ms = 0
        self.counts = {"duplicates": 0, "fields_dropped": 0, "list_restarts": 0, "ordering_anomalies": 0,
                       "refused": 0}
        self.refusals = {}

    def gap(self, reason):
        if reason not in self.gaps:
            self.gaps.append(reason)

    def refuse(self, code):
        """Refuse one provider item or event. ``code`` is a fixed identifier (kept for tests and review; protocol
        0.2 has no diagnostic slot for it, so the result reports only the ``invalid_response`` gap)."""
        self.counts["refused"] += 1
        self.refusals[code] = self.refusals.get(code, 0) + 1
        self.gap("invalid_response")

    def accept(self, item_id, native):
        if item_id in self.conflicts:
            return
        known = self.items.get(item_id)
        if known is None:
            self.items[item_id] = native
        elif known == native:
            self.counts["duplicates"] += 1
        else:
            del self.items[item_id]
            self.conflicts.add(item_id)
            self.gap("invalid_response")


def _retry_after_ms(headers):
    for key, value in headers.items():
        if isinstance(key, str) and key.lower() == "retry-after":
            if isinstance(value, str) and value.isascii() and value.isdigit() and len(value) <= 4:
                return min(int(value) * 1000, MAX_RETRY_AFTER_MS)
    return 0


class Caller:
    """Every provider call goes through here: read allowlist, retry budget, pagination and body checks.

    ``CATALOGUE`` is the closed operation catalogue (a subclass may name a reviewed superset). ``subject`` names
    the one resource a per-resource read is about (synthetic transport key only), and ``token_field`` the
    response field carrying the next pagination token; both default to the 0.2 behaviour."""

    CATALOGUE = S.READ_OPERATIONS

    def __init__(self, job, transport, clock, sleep, deadline):
        self.allowed = frozenset(job["operations"]) & frozenset(self.CATALOGUE)
        self.transport, self.clock, self.sleep, self.deadline = transport, clock, sleep, deadline

    def _request(self, op, token, stream, subject=None):
        if op not in self.allowed:
            raise RequestRefused(op)
        service, action = self.CATALOGUE[op]
        attempt = 0
        while True:
            if self.clock() >= self.deadline:
                stream.gap("timeout")
                return None
            hint = 0
            try:
                resp = self.transport.call(service, action, token) if subject is None else \
                    self.transport.call(service, action, token, subject)
            except T.TransportFailure as exc:
                reason = "timeout" if exc.kind == "timeout" else "api_unavailable"
            else:
                if resp.status == 200 and resp.error is None:
                    try:
                        return T.strict_loads(resp.body)
                    except T.BodyInvalid as exc:
                        stream.gap("limit_reached" if str(exc) == "too large" else "invalid_response")
                        return None
                code = resp.error
                if code in DENIED_CODES or resp.status == 403:
                    stream.gap("permission_denied")
                    return None
                if code in EXPIRED_TOKEN_CODES and token is not None:
                    return _EXPIRED
                if code in THROTTLE_CODES or resp.status == 429:
                    reason = "throttled"
                    hint = _retry_after_ms(resp.headers)
                    stream.retry_after_ms = max(stream.retry_after_ms, hint)
                elif resp.status >= 500:
                    reason = "api_unavailable"
                else:
                    stream.gap("adapter_error")
                    return None
            attempt += 1
            if attempt >= MAX_ATTEMPTS:
                stream.gap(reason)
                return None
            wait = max(hint, min(MAX_BACKOFF_MS, BACKOFF_MS * 2 ** (attempt - 1)))
            if self.clock() + wait >= self.deadline:
                stream.gap(reason)
                return None
            self.sleep(wait)

    def pages(self, op, stream, items_field, token_field="NextToken", subject=None):
        """All pages' item arrays of one listing, or ``None`` after recording the typed gap."""
        restarts = 0
        while True:
            pages, seen, token = [], set(), None
            for _ in range(MAX_PAGES):
                body = self._request(op, token, stream) if subject is None else \
                    self._request(op, token, stream, subject)
                if body is _EXPIRED:
                    break
                if body is None:
                    return None
                items = body.get(items_field)
                if not isinstance(items, list):
                    stream.gap("invalid_response")
                    return None
                pages.append(items)
                nxt = body.get(token_field) if token_field is not None else None  # None: one page
                if nxt is None:
                    return pages
                if not isinstance(nxt, str) or not TOKEN.fullmatch(nxt) or nxt in seen:
                    stream.gap("invalid_response")
                    return None
                seen.add(nxt)
                token = nxt
            else:
                stream.gap("limit_reached")
                return None
            restarts += 1
            stream.counts["list_restarts"] += 1
            if restarts > 1:
                stream.gap("resource_version_expired")
                return None


def _dropped(item, kept):
    return sum(1 for k in item if k not in kept) if isinstance(item, dict) else 0


def _list_network(caller, spec, stream, account, region):
    pages = caller.pages(spec.list_operation, stream, spec.items_field)
    if pages is None:
        return
    for page in pages:
        for item in page:
            if not isinstance(item, dict):
                stream.refuse("item_invalid")
                continue
            try:
                native = S.PROJECTORS[spec.type_key](item, account, region)
            except S.ItemInvalid as exc:
                stream.refuse(exc.code)
                continue
            stream.counts["fields_dropped"] += _dropped(item, native)
            stream.accept(native[spec.id_field], native)
    stream.listed = True


def _list_instances(caller, spec, stream, account, region):
    pages = caller.pages(spec.list_operation, stream, spec.items_field)
    if pages is None:
        return
    for page in pages:
        for reservation in page:
            instances = reservation.get("Instances") if isinstance(reservation, dict) else None
            if not isinstance(instances, list):
                stream.refuse("reservation_invalid")
                continue
            for item in instances:
                if not isinstance(item, dict):
                    stream.refuse("item_invalid")
                    continue
                try:
                    native = S.project_instance(item, account, region, reservation.get("OwnerId"))
                except S.ItemInvalid as exc:
                    stream.refuse(exc.code)
                    continue
                stream.counts["fields_dropped"] += _dropped(item, native)
                stream.accept(native["InstanceId"], native)
    stream.listed = True


def _status_value(block):
    value = block.get("Status") if isinstance(block, dict) else None
    return value if isinstance(value, str) and value in S.HEALTH_VALUES and value != "unknown" else None


def _health(caller, stream):
    pages = caller.pages(S.STATUS_OPERATION, stream, "InstanceStatuses")
    if pages is None:
        return  # every instance keeps ``unknown``; the stream reports the typed gap
    seen = {}
    for page in pages:
        for entry in page:
            iid = S.text(entry.get("InstanceId") if isinstance(entry, dict) else None, S.IDS[S.INSTANCE])
            if iid is None:
                stream.refuse("status_invalid")
                continue
            pair = (_status_value(entry.get("InstanceStatus")), _status_value(entry.get("SystemStatus")))
            if None in pair:
                stream.refuse("status_invalid")
                continue
            if iid in seen and seen[iid] != pair:
                seen[iid] = None  # conflicting status evidence: keep unknown
                stream.gap("invalid_response")
                continue
            if iid in seen:
                stream.counts["duplicates"] += 1
                continue
            seen[iid] = pair
    for iid, pair in seen.items():
        native = stream.items.get(iid)
        if native is not None and pair is not None:
            native["StatusChecks"] = {"InstanceStatus": pair[0], "SystemStatus": pair[1]}


EVENT_SOURCE_NAME = "ec2.amazonaws.com"
EVENT_NAME = re.compile(r"[A-Za-z][A-Za-z0-9]{0,127}", re.ASCII)
_SKIP = "skip"


def _reject(code):
    raise S.ItemInvalid(code)


def _event(entry, account, region, start_us, end_us):
    """``(event_id, micros, change, [instance ids], has_actor)`` for one CloudTrail event, ``_SKIP`` for an
    event that is not a change, or ``S.ItemInvalid(code)`` for invalid or contradictory provider evidence.

    The outer ``LookupEvents`` fields and the embedded ``CloudTrailEvent`` record must agree (AWS-GPT-002):
    event ID, event name, event source, event time (the outer time may carry more fractional digits than the
    record's whole seconds: the two intervals must overlap), read-only flag, and the record's account and
    region must be the job's. An error message without an error code is contradictory. Timestamps are
    compared numerically at their stated precision (AWS-GPT-001)."""
    event_id, name, when, record = consistent_record(entry, account, region, start_us, end_us)
    error, event_type = record.get("errorCode"), record["eventType"]
    if error is not None or record["readOnly"] or event_type != "AwsApiCall" or name not in EVENT_CHANGES:
        return _SKIP  # failed call, read-only call, other event type or unmapped name: not a change
    resources = entry.get("Resources")
    if not isinstance(resources, list):
        _reject("event_resources_invalid")
    ids = []
    for res in resources:
        if not isinstance(res, dict):
            _reject("event_resources_invalid")
        if res.get("ResourceType") != "AWS::EC2::Instance":
            continue
        iid = S.text(res.get("ResourceName"), S.IDS[S.INSTANCE])
        if iid is None:
            _reject("event_instance_id_invalid")
        ids.append(iid)
    if not ids:
        _reject("event_resources_invalid")
    return event_id, when.micros, EVENT_CHANGES[name], tuple(sorted(set(ids))), "userIdentity" in record


def consistent_record(entry, account, region, start_us, end_us, sources=(EVENT_SOURCE_NAME,), mutating=None):
    """``(event_id, name, Timestamp, record)`` for one CloudTrail ``LookupEvents`` entry whose outer fields and
    embedded record agree (AWS-GPT-001 to 004), or ``S.ItemInvalid(code)``. Shared by the 0.2 and 0.3 encodings;
    it decides nothing about changes. ``record`` is the parsed embedded record: it never leaves the adapter.
    ``sources`` are the admitted event sources (the record's must equal the outer one) and ``mutating`` the
    names that may never be read-only; both default to the reviewed EC2 values."""
    mutating = EVENT_CHANGES if mutating is None else mutating
    if not isinstance(entry, dict):
        _reject("event_not_object")
    event_id, name, when = entry.get("EventId"), entry.get("EventName"), S.parse_timestamp(entry.get("EventTime"))
    if S.text(event_id, EVENT_ID) is None:
        _reject("event_id_invalid")
    if S.text(name, EVENT_NAME) is None:
        _reject("event_name_invalid")
    if when is None:
        _reject("event_time_invalid")
    if entry.get("EventSource") not in sources:
        _reject("event_source_mismatch")
    read_only = entry.get("ReadOnly")
    if read_only not in ("true", "false"):
        _reject("event_read_only_invalid")
    if not when.overlaps(start_us, end_us):
        _reject("event_outside_window")
    raw = entry.get("CloudTrailEvent")
    if not isinstance(raw, str):
        _reject("event_record_missing")
    try:
        record = T.strict_loads(raw)
    except T.BodyInvalid:
        _reject("event_record_malformed")
    if record.get("eventID") != event_id:
        _reject("event_id_mismatch")
    if record.get("eventName") != name:
        _reject("event_name_mismatch")
    if record.get("eventSource") != entry["EventSource"]:
        _reject("event_source_mismatch")
    recorded = S.parse_timestamp(record.get("eventTime"))
    if recorded is None or not recorded.consistent(when):
        _reject("event_time_mismatch")
    if record.get("recipientAccountId") != account:
        _reject("event_account_mismatch")
    if record.get("awsRegion") != region:
        _reject("event_region_mismatch")
    if not isinstance(record.get("readOnly"), bool) or record["readOnly"] != (read_only == "true"):
        _reject("event_read_only_mismatch")
    event_type = record.get("eventType")
    if not isinstance(event_type, str):
        _reject("event_type_invalid")
    error = record.get("errorCode")
    if error is not None and (not isinstance(error, str) or not error):
        _reject("event_error_invalid")
    if error is None and "errorMessage" in record:
        _reject("event_error_invalid")
    if name in mutating and record["readOnly"]:
        _reject("event_read_only_mismatch")  # a mutating API call recorded as read-only is contradictory
    return event_id, name, when, record


def window_micros(ms):
    """Fake-clock milliseconds as microseconds since the Unix epoch (synthetic time)."""
    return (SYNTHETIC_EPOCH - S._UNIX_EPOCH) // timedelta(microseconds=1) + ms * 1000


def _changes(caller, stream, account, region, start_ms, end_ms):
    stream.gap("continuity_gap")  # CloudTrail: no continuity proof, delayed delivery (never event_continuity)
    pages = caller.pages(S.EVENT_SOURCE, stream, "Events")
    if pages is None:
        return
    start_us, end_us = window_micros(start_ms), window_micros(end_ms)
    events, previous = {}, None
    for page in pages:
        for entry in page:
            try:
                parsed = _event(entry, account, region, start_us, end_us)
            except S.ItemInvalid as exc:
                stream.refuse(exc.code)
                continue
            if parsed == _SKIP:
                continue
            event_id, when = parsed[0], parsed[1]
            if previous is not None and when > previous:
                stream.counts["ordering_anomalies"] += 1  # LookupEvents returns newest first; equal is not one
            previous = when
            if event_id in events:
                if events[event_id] != parsed:
                    stream.refuse("event_conflicting_duplicate")
                    events[event_id] = None
                else:
                    stream.counts["duplicates"] += 1
                continue
            events[event_id] = parsed
    # Recorded time, then event ID: a deterministic presentation order. It is not a provider sequence and
    # not a causal order; events at the same recorded instant are not ordered relative to each other.
    accepted = sorted((e for e in events.values() if e is not None), key=lambda e: (e[1], e[0]))
    if len(accepted) > MAX_EVENTS:
        accepted = accepted[:MAX_EVENTS]
        stream.gap("limit_reached")
    sequence = 0
    for _event_id, _when, change, ids, has_actor in accepted:
        if has_actor:
            stream.counts["fields_dropped"] += 1  # the actor cannot be represented in protocol 0.2
        for iid in ids:
            sequence += 1
            stream.changes.append({"type": S.INSTANCE, "operation": S.EVENT_SOURCE, "change": change,
                                   "basis": "observed", "segment": 0, "sequence": sequence,
                                   "native": {"InstanceId": iid}})


def _scope(job):
    if not isinstance(job, dict) or job.get("contract_version") != PROTOCOL_VERSION or job.get("kind") != "job":
        raise ValueError("not a ca-adapter-protocol/0.2 job")
    scope = job.get("scope")
    if job.get("acquisition_scope") != "cluster" or job.get("sub_scopes") != [] or job.get("mode") not in \
            ("scan", "watch") or not isinstance(scope, list) or len(scope) != 2:
        raise ValueError("an AWS job is one account and one region, without sub-scopes")
    account, region = scope
    if S.text(account, S.ACCOUNT) is None or S.text(region, S.REGION) is None:
        raise ValueError("job scope is not an AWS account and region")
    return account, region


def acquire(job, transport, clock, sleep):
    """Acquire one job. ``clock()`` returns milliseconds; ``sleep(ms)`` waits (both injected for tests)."""
    account, region = _scope(job)
    start = clock()
    budget = max(1, job["limits"]["max_runtime_ms"] - RUNTIME_MARGIN_MS)
    caller = Caller(job, transport, clock, sleep, start + budget)
    requested = set(job["resource_types"])
    unknown = sorted(requested - set(S.SPECS))
    streams = [Stream(t) for t in S.ORDER if t in requested]
    for stream in streams:
        spec = S.SPECS[stream.type_key]
        if clock() >= start + budget:
            stream.gap("timeout")
            continue
        if stream.type_key == S.INSTANCE:
            _list_instances(caller, spec, stream, account, region)
            if stream.listed and S.STATUS_OPERATION in caller.allowed:
                _health(caller, stream)
        else:
            _list_network(caller, spec, stream, account, region)
    instance = next((s for s in streams if s.type_key == S.INSTANCE), None)
    if job["mode"] == "watch" and instance is not None and S.EVENT_SOURCE in caller.allowed:
        window = min(job["watch_window_ms"], max(0, start + budget - clock()))
        sleep(window)
        _changes(caller, instance, account, region, start, clock())
    return _assemble(job, streams, unknown)


def _assemble(job, streams, unknown):
    max_resources = job["limits"]["max_resources"]
    resources, coverage, gaps, changes, diag = [], [], [], [], {k: 0 for k in DIAGNOSTICS}
    if unknown:
        gaps.append({"type": None, "sub_scope": None, "reason": "resource_type_unsupported"})
    for stream in streams:
        spec = S.SPECS[stream.type_key]
        cap = min(spec.max_items, max_resources - len(resources))
        ids = sorted(stream.items)
        if len(ids) > cap:
            ids = ids[:max(0, cap)]
            stream.gap("limit_reached")
        for item_id in ids:
            resources.append({"type": stream.type_key, "operation": spec.list_operation,
                              "native": stream.items[item_id]})
        for reason in stream.gaps:
            gaps.append({"type": stream.type_key, "sub_scope": None, "reason": reason})
        if stream.listed and all(g == "continuity_gap" for g in stream.gaps):
            coverage.append({"type": stream.type_key, "sub_scope": None, "basis": "full_scan"})
        changes.extend(stream.changes)
        for key in ("duplicates", "fields_dropped", "list_restarts", "ordering_anomalies"):
            diag[key] += stream.counts[key]
        diag["retry_after_ms"] = max(diag["retry_after_ms"], stream.retry_after_ms)
    if len(changes) > max_resources:
        changes = changes[:max_resources]
        coverage = [c for c in coverage if c["type"] != S.INSTANCE]
        gap = {"type": S.INSTANCE, "sub_scope": None, "reason": "limit_reached"}
        if gap not in gaps:
            gaps.append(gap)
    edges = RL.derive([(r["type"], r["native"]) for r in resources])
    doc = _finish(job, resources, coverage, gaps, changes, edges, diag)
    if len(encode(doc)) > job["limits"]["max_output_bytes"]:
        if changes:
            gap = {"type": S.INSTANCE, "sub_scope": None, "reason": "limit_reached"}
            coverage = [c for c in coverage if c["type"] != S.INSTANCE]
            if gap not in gaps:
                gaps.append(gap)
        doc = _finish(job, resources, coverage, gaps, [], edges, diag)
        if len(encode(doc)) > job["limits"]["max_output_bytes"]:
            doc = failed(job, "limit_reached")
            doc["diagnostics"] = diag
    return doc


def _finish(job, resources, coverage, gaps, changes, edges, diag):
    if not gaps:
        status = "complete"
    elif not resources and not coverage and not changes:
        status, edges = "failed", []
    else:
        status = "partial"
    return _envelope(job, status, resources, coverage, gaps, changes, edges, diag)
