"""Job document in, ``ca-adapter-protocol/0.3`` result document out: AWS EC2 (WP4-A, restricted synthetic stage).

Provisional, unreviewed, synthetic only. In-process only: the runtime entry point ``aws_ec2_adapter.py`` and the
runtime's approved entry-point table are unchanged and still run the 0.2 path, so nothing here is reachable
from the worker, the scheduler or an agent. ``acquire_selected`` is the explicit version selection: a 0.2 job
goes to ``adapter.acquire`` unchanged, a 0.3 job to ``acquire`` here, anything else is refused. Nothing is
upgraded or downgraded.

Acquisition reuses the reviewed 0.2 primitives unchanged: the read allowlist, retry budget, pagination and
strict body checks (``adapter.Caller``), the listing and projection of every type (``adapter._list_*``,
``specs``), health status checks (``adapter._health``), the CloudTrail consistency checks of AWS-GPT-001 to 004
(``adapter.consistent_record``) and relationship derivation (``relationships.derive``). What differs is the
encoding:

* **Version selection.** The job must be an exact 0.3 job with the ``withhold`` actor policy (``restricted-1``).
* **Coverage (P-2).** One outcome per requested ``(type, capability)`` unit. Inventory and relationships are
  ``complete`` by ``full_scan`` only after a consistent listing; relationships follow the listing they derive
  from (completeness at the observation bracket, never validity over time). Health is a separate capability: a
  failed status read keeps inventory complete and makes health ``unknown``; health is ``complete`` only when
  every reported instance has a status reading. An instance without status evidence keeps ``unknown`` (never
  healthy) and makes health ``partial`` with an ``invalid_response`` gap on ``health`` (the closed gap vocabulary
  has no narrower reason; recorded as a limitation). CloudTrail ``changes`` are at most ``partial`` by
  ``query_window``, always with a ``continuity_gap``; no AWS event continuity is ever claimed. A failure of a
  whole listing affects every capability derived from it. Gaps always name their capability.
* **Events.** Every ``LookupEvents`` entry passes the 0.2 consistency checks against the job's **provider-time
  window** (``time_window``), never the adapter's local acquisition window. An admitted event (one of the five
  EC2 operations, ``AwsApiCall``, not read-only) is projected with the 0.3 envelope: provider event ID, the
  validated receiving scope, ``api`` with outcome ``accepted`` or ``failed``, the raw outer ``EventTime`` text
  (source precision kept; the host derives intervals), delivery provenance (page, position), the observation
  bracket of the page's request (worker clock) and a non-present actor. ``native`` is empty. The CloudTrail
  response, ``userIdentity``, request and response elements, addresses, user agents and error messages are
  never projected. The projection is not authentication of the provider record.
* **Lifecycle.** An accepted call supports one ``requested`` change per affected in-scope instance (reviewed
  table: ``RunInstances`` added, ``TerminateInstances`` deleted, the others modified); an accepted termination
  is never a completed deletion. A failed call is an event with outcome ``failed`` and no change; it does not
  show that nothing happened. A listed instance in state ``terminated`` supports ``deleted``/``observed_state``
  (no event). Nothing is inferred from a missing instance or a gap.
* **Scope (V03).** The event's ``recipientAccountId`` and region must equal the job's. A resource named by a
  plain instance ID is taken to be in the event's receiving scope (the ID itself carries no account or region:
  a documented limitation). A resource named by an instance ARN is in scope only when its partition, region and
  account equal the job's; otherwise the reference is withheld and counted (``event_resource_out_of_scope``) and
  the event stays valid, possibly with zero changes. A malformed reference refuses the event, as in 0.2.
* **Duplicates (V05).** Copies of one event ID are compared on their projected content (name, raw time,
  outcome, actor availability and resource references). Identical copies collapse to the earliest delivery
  (``diagnostics.duplicates``). Copies that differ in anything are all withheld, whatever the order
  (``event_conflicting_duplicate`` counts every copy): a later copy matching an earlier one never makes the
  event authoritative again. Equivalent but differently written times (``10.5Z``, ``10.500Z``) are different
  content in 0.3.
* **Bounds.** Resource caps as in 0.2; at most ``min(MAX_EVENTS, max_resources)`` events and ``max_resources``
  changes, reduced by whole events from the newest so that no change cites a removed event and no multi-instance
  event loses some of its changes; relationships at most eight per resource limit. A result over
  ``max_output_bytes`` drops all events and changes (``changes`` becomes ``unknown``), then fails with
  ``limit_reached``. Reduced evidence never keeps a ``complete`` outcome.
"""

import re
from datetime import timedelta

from . import adapter as A
from . import relationships as RL
from . import specs as S

PROTOCOL_VERSION = "ca-adapter-protocol/0.3"
ACTOR_POLICY = "withhold"
CAPABILITIES = ("changes", "health", "inventory", "relationships")
REFUSAL_CODES = ("change_semantics_unsupported", "event_conflicting_duplicate", "event_record_inconsistent",
                 "event_resource_out_of_scope", "event_scope_mismatch", "event_time_invalid", "event_unresolved",
                 "principal_invalid")
# Evidence-source description (must equal the reviewed 0.3 manifest's ``evidence_sources`` entry; tests check it).
ID_SCHEME = "aws.cloudtrail.event_id"
EVENT_TIME_KIND = "aws.cloudtrail.event_time"
SERVICE = A.EVENT_SOURCE_NAME
# Reviewed lifecycle table (specification section 8.2): an accepted call is a request, never a transition.
CHANGE_TABLE = {"RunInstances": "added", "StartInstances": "modified", "StopInstances": "modified",
                "TerminateInstances": "deleted", "ModifyInstanceAttribute": "modified"}
EFFECT = "requested"
INSTANCE_ARN = re.compile(r"arn:(aws(?:-[a-z]+){0,2}):ec2:([a-z]{2}(?:-gov)?-[a-z]+-[0-9]{1,2}):([0-9]{12}):"
                          r"instance/(i-[0-9a-f]{8}(?:[0-9a-f]{9})?)", re.ASCII)
SYNTHETIC_EPOCH_MS = (A.SYNTHETIC_EPOCH - S._UNIX_EPOCH) // timedelta(milliseconds=1)
TERMINATED = {"Name": "terminated"}
_UNREAD = {"InstanceStatus": "unknown", "SystemStatus": "unknown"}
_TIME_CODES = frozenset({"event_time_invalid", "event_time_mismatch", "event_outside_window"})
_SCOPE_CODES = frozenset({"event_account_mismatch", "event_region_mismatch"})
_SKIP = A._SKIP


def refusal_code(code):
    """The 0.3 refusal counter for a fixed 0.2 event refusal code (values only, never content)."""
    if code in _TIME_CODES:
        return "event_time_invalid"
    if code in _SCOPE_CODES:
        return "event_scope_mismatch"
    return "event_record_inconsistent"


class Context:
    """The parts of a 0.3 job this adapter uses, checked before any request is made."""

    def __init__(self, job):
        if not isinstance(job, dict) or job.get("contract_version") != PROTOCOL_VERSION or job.get("kind") != "job":
            raise ValueError("not a ca-adapter-protocol/0.3 job")
        if job.get("actor_policy") != ACTOR_POLICY:
            raise ValueError("restricted-1: only the withhold actor policy is supported")
        scope, types, ops = job.get("scope"), job.get("resource_types"), job.get("operations")
        if job.get("acquisition_scope") != "cluster" or job.get("sub_scopes") != [] or job.get("mode") not in \
                ("scan", "watch") or not isinstance(scope, list) or len(scope) != 2:
            raise ValueError("an AWS job is one account and one region, without sub-scopes")
        self.account, self.region = scope
        self.partition = job.get("partition")
        if S.text(self.account, S.ACCOUNT) is None or S.text(self.region, S.REGION) is None or \
                not isinstance(self.partition, str):
            raise ValueError("job scope is not an AWS partition, account and region")
        if not isinstance(types, list) or not types or not all(isinstance(t, str) and t in S.SPECS for t in types):
            raise ValueError("job names a type this adapter does not support")
        if not isinstance(ops, list) or not all(isinstance(o, str) for o in ops):
            raise ValueError("job operations are malformed")
        self.types = frozenset(types)
        self.caps = {t: set() for t in types}
        for item in job.get("requested_capabilities") or ():
            t, cap = (item.get("type"), item.get("capability")) if isinstance(item, dict) else (None, None)
            if t not in self.caps or cap not in CAPABILITIES:
                raise ValueError("requested capability is outside the job")
            self.caps[t].add(cap)
        if any("inventory" not in caps for caps in self.caps.values()):
            raise ValueError("every type needs the inventory capability")
        instance = self.caps.get(S.INSTANCE, set())
        self.health = "health" in instance
        self.changes = "changes" in instance
        if self.health and S.STATUS_OPERATION not in ops:
            raise ValueError("health is requested without its status operation")
        self.start_us = self.end_us = None
        if self.changes:
            window = job.get("time_window")
            if job["mode"] != "watch" or S.EVENT_SOURCE not in ops or not isinstance(window, dict):
                raise ValueError("changes need a watch job with the event source and a time window")
            start, end = (S.parse_timestamp(window.get(k)) for k in ("start_raw", "end_raw"))
            if start is None or end is None or start.micros >= end.micros:
                raise ValueError("time window is not two supported UTC timestamps, start before end")
            # Closed window over the stated intervals: the event's interval must meet [start, end + precision).
            self.start_us, self.end_us = start.micros, end.micros + end.unit - 1
        self.refusals = {k: 0 for k in REFUSAL_CODES}


class Caller(A.Caller):
    """``adapter.Caller`` plus, per operation, the observation bracket of each delivered page and whether the
    listing completed. Every request, retry, pagination and body rule is the 0.2 one."""

    def __init__(self, *args):
        super().__init__(*args)
        self.brackets, self.completed = {}, {}

    def _request(self, op, token, stream):
        lower = self.clock()
        body = super()._request(op, token, stream)
        if isinstance(body, dict):
            if token is None:
                self.brackets[op] = []  # a (re)started listing: earlier pages were discarded
            self.brackets.setdefault(op, []).append((SYNTHETIC_EPOCH_MS + lower, SYNTHETIC_EPOCH_MS + self.clock()))
        return body

    def pages(self, op, stream, items_field):
        out = super().pages(op, stream, items_field)
        self.completed[op] = out is not None
        return out


def _references(entry, ctx):
    """``(in-scope instance IDs, out-of-scope references)`` of an accepted event, or ``S.ItemInvalid``."""
    resources = entry.get("Resources")
    if not isinstance(resources, list):
        A._reject("event_resources_invalid")
    inside, outside, named = set(), set(), False
    for res in resources:
        if not isinstance(res, dict):
            A._reject("event_resources_invalid")
        if res.get("ResourceType") != "AWS::EC2::Instance":
            continue
        named = True
        value = res.get("ResourceName")
        iid = S.text(value, S.IDS[S.INSTANCE])
        if iid is not None:
            inside.add(iid)
            continue
        match = INSTANCE_ARN.fullmatch(value) if isinstance(value, str) else None
        if match is None:
            A._reject("event_instance_id_invalid")
        if match.group(1, 2, 3) == (ctx.partition, ctx.region, ctx.account):
            inside.add(match.group(4))
        else:
            outside.add(value)  # kept in memory only, to compare copies; never emitted
    if not named:
        A._reject("event_resources_invalid")
    return tuple(sorted(inside)), tuple(sorted(outside))


def _availability(record):
    """``withheld`` when the record states an identity (withheld by policy), else ``unknown``. The identity
    itself is never read beyond its type."""
    identity = record.get("userIdentity")
    kind = identity.get("type") if isinstance(identity, dict) else None
    return "withheld" if isinstance(kind, str) and kind not in ("", "Unknown") else "unknown"


def project_event(entry, ctx):
    """The projected content of one ``LookupEvents`` entry, ``_SKIP`` for an entry that is not an admitted event,
    or ``S.ItemInvalid(code)``. Every AWS-GPT-001 to 004 check runs first, against the job's time window."""
    event_id, name, when, record = A.consistent_record(entry, ctx.account, ctx.region, ctx.start_us, ctx.end_us)
    if record["readOnly"] or record["eventType"] != "AwsApiCall" or name not in CHANGE_TABLE:
        return _SKIP  # read-only call, other event type or unmapped name: outside the reviewed projection
    failed = record.get("errorCode") is not None
    inside, outside = ((), ()) if failed else _references(entry, ctx)
    content = (name, entry["EventTime"], "failed" if failed else "accepted", _availability(record), inside, outside)
    return {"id": event_id, "micros": when.micros, "content": content, "actor_dropped": "userIdentity" in record}


def _lookup(caller, stream, ctx):
    """Accepted events ``[(delivery, projected)]`` in presentation order, or ``None`` when the lookup failed."""
    stream.gap("continuity_gap")  # CloudTrail: no continuity proof, delayed delivery (never event_continuity)
    pages = caller.pages(S.EVENT_SOURCE, stream, "Events")
    if pages is None:
        return None
    copies, previous = {}, None
    for page_no, (page, (lower, upper)) in enumerate(zip(pages, caller.brackets[S.EVENT_SOURCE]), 1):
        for position, entry in enumerate(page):
            try:
                parsed = project_event(entry, ctx)
            except S.ItemInvalid as exc:
                stream.refuse(exc.code)
                ctx.refusals[refusal_code(exc.code)] += 1
                continue
            if parsed is _SKIP:
                continue
            if previous is not None and parsed["micros"] > previous:
                stream.counts["ordering_anomalies"] += 1  # LookupEvents returns newest first; equal is not one
            previous = parsed["micros"]
            copies.setdefault(parsed["id"], []).append(((page_no, position, lower, upper), parsed))
    accepted = []
    for event_id in sorted(copies):
        group = copies[event_id]
        if len({p["content"] for _d, p in group}) > 1:
            ctx.refusals["event_conflicting_duplicate"] += len(group)  # every copy withheld, in any order
            stream.counts["refused"] += len(group)
            stream.gap("invalid_response")
            continue
        stream.counts["duplicates"] += len(group) - 1
        delivery, parsed = min(group, key=lambda g: g[0])  # identical copies: keep the earliest delivery
        ctx.refusals["event_resource_out_of_scope"] += len(parsed["content"][5])
        stream.counts["fields_dropped"] += 1 if parsed["actor_dropped"] else 0
        accepted.append((delivery, parsed))
    # Recorded time, then event ID: a deterministic presentation order, never a causal order.
    accepted.sort(key=lambda a: (a[1]["micros"], a[1]["id"]))
    return accepted


def acquire(job, transport, clock, sleep):
    """Acquire one 0.3 job. ``clock()`` returns milliseconds; ``sleep(ms)`` waits (both injected for tests)."""
    ctx = Context(job)
    start = clock()
    budget = max(1, job["limits"]["max_runtime_ms"] - A.RUNTIME_MARGIN_MS)
    caller = Caller(job, transport, clock, sleep, start + budget)
    streams = [A.Stream(t) for t in S.ORDER if t in ctx.types]
    health, history = A.Stream(S.INSTANCE), A.Stream(S.INSTANCE)  # gaps and counts of health and changes
    for stream in streams:
        spec = S.SPECS[stream.type_key]
        if clock() >= start + budget:
            stream.gap("timeout")
            continue
        if stream.type_key == S.INSTANCE:
            A._list_instances(caller, spec, stream, ctx.account, ctx.region)
            if stream.listed and ctx.health:
                health.items = stream.items  # status readings land on the listed projections
                A._health(caller, health)
        else:
            A._list_network(caller, spec, stream, ctx.account, ctx.region)
    events = None
    if ctx.changes:
        window = min(job["watch_window_ms"], max(0, start + budget - clock()))
        sleep(window)  # delivery-delay allowance; the provider-time window still comes from the job
        events = _lookup(caller, history, ctx)
    return _assemble(job, ctx, caller, streams, health, history, events)


def _merge(*lists):
    out = []
    for reasons in lists:
        for r in reasons:
            if r not in out:
                out.append(r)
    return out


def _unit(t, cap, outcome, basis):
    return {"type": t, "sub_scope": None, "capability": cap, "outcome": outcome, "basis": basis}


def _scanned(listed, reasons):
    if not listed:
        return "unknown", "none"
    return ("partial", "full_scan") if reasons else ("complete", "full_scan")


def _coverage(ctx, caller, streams, health, history, resources, edge_cut, events, changes_dropped):
    coverage, gaps = [], []

    def report(t, cap, outcome, basis, reasons):
        coverage.append(_unit(t, cap, outcome, basis))
        gaps.extend({"type": t, "sub_scope": None, "capability": cap, "reason": r} for r in reasons)

    for stream in streams:
        t, caps, listed = stream.type_key, ctx.caps[stream.type_key], stream.listed
        reasons = list(stream.gaps)
        report(t, "inventory", *_scanned(listed, reasons), reasons)
        if "relationships" in caps:
            rel = _merge(reasons, ["limit_reached"] if edge_cut else [])
            report(t, "relationships", *_scanned(listed, rel), rel)
        if t != S.INSTANCE:
            continue
        if ctx.health:
            hr = _merge(reasons, health.gaps)
            if not listed or not caller.completed.get(S.STATUS_OPERATION):
                report(t, "health", "unknown", "none", hr or ["adapter_error"])
            else:
                unread = any(r["native"]["StatusChecks"] == _UNREAD for r in resources if r["type"] == S.INSTANCE)
                hr = _merge(hr, ["invalid_response"] if unread else [])
                report(t, "health", *_scanned(True, hr), hr)
        if ctx.changes:
            cr = _merge(history.gaps, ["limit_reached"] if changes_dropped else [])
            if events is None or changes_dropped:
                report(t, "changes", "unknown", "none", cr)
            else:
                report(t, "changes", "partial", "query_window", cr)
    return coverage, gaps


def _event_doc(key, delivery, parsed, ctx):
    page, position, lower, upper = delivery
    name, raw, outcome, availability, _inside, _outside = parsed["content"]
    return {"event_key": key, "operation": S.EVENT_SOURCE,
            "provider_event": {"id_scheme": ID_SCHEME, "id": parsed["id"], "status": "present"},
            "scope": [ctx.account, ctx.region], "api": {"service": SERVICE, "name": name, "outcome": outcome},
            "time": {"occurred": {"raw": raw, "timestamp_kind": EVENT_TIME_KIND}, "recorded": None,
                     "observed": {"lower_ms": lower, "upper_ms": upper}},
            "actor": {"availability": availability, "attribution": "provider_recorded", "kind": "unknown",
                      "principal": None, "issuer": None, "via_service": False},
            "provenance": {"page": page, "position": position}, "native": {}}


def _change(operation, key, iid, change, effect, sequence):
    return {"type": S.INSTANCE, "operation": operation, "event_key": key, "change": change, "effect": effect,
            "basis": "observed", "segment": 0, "sequence": sequence, "state_version": None,
            "native": {"InstanceId": iid}}


def _history(ctx, history, events, resources, max_resources):
    """``(event documents, changes)``, reduced by whole units so that every change cites a kept event."""
    units = []
    for delivery, parsed in events or ():
        name, _raw, outcome, _av, inside, _out = parsed["content"]
        claims = [(S.EVENT_SOURCE, iid, CHANGE_TABLE[name], EFFECT) for iid in inside] if outcome == "accepted" else []
        units.append(((delivery, parsed), claims))
    if ctx.changes:
        listing = S.SPECS[S.INSTANCE].list_operation
        for r in resources:
            if r["type"] == S.INSTANCE and r["native"]["State"] == TERMINATED:
                units.append((None, [(listing, r["native"]["InstanceId"], "deleted", "observed_state")]))
    event_cap = min(A.MAX_EVENTS, max_resources)
    kept, n_events, n_changes = [], 0, 0
    for event, claims in units:
        if n_events + (event is not None) > event_cap or n_changes + len(claims) > max_resources:
            history.gap("limit_reached")
            break
        kept.append((event, claims))
        n_events += event is not None
        n_changes += len(claims)
    docs, changes, sequence = [], [], 0
    for event, claims in kept:
        key = None
        if event is not None:
            key = f"e{len(docs) + 1}"
            docs.append(_event_doc(key, event[0], event[1], ctx))
        for operation, iid, change, effect in claims:
            sequence += 1
            changes.append(_change(operation, key, iid, change, effect, sequence))
    return docs, changes


def _envelope(job, ctx, status, resources, coverage, gaps, changes, edges, diagnostics, events):
    return {"contract_version": PROTOCOL_VERSION, "kind": "result", "job_id": job["job_id"],
            "tenant_id": job["tenant_id"], "binding_id": job["binding_id"], "adapter_id": job["adapter_id"],
            "adapter_version": job["adapter_version"], "manifest_digest": job["manifest_digest"],
            "status": status, "resources": resources, "coverage": coverage, "gaps": gaps, "changes": changes,
            "relationships": edges, "diagnostics": diagnostics, "events": events, "principals": [],
            "refusals": dict(ctx.refusals)}


def _assemble(job, ctx, caller, streams, health, history, events):
    max_resources = job["limits"]["max_resources"]
    resources, diag = [], {k: 0 for k in A.DIAGNOSTICS}
    for stream in streams:
        spec = S.SPECS[stream.type_key]
        cap = min(spec.max_items, max_resources - len(resources))
        ids = sorted(stream.items)
        if len(ids) > cap:
            ids = ids[:max(0, cap)]
            stream.gap("limit_reached")
        resources.extend({"type": stream.type_key, "operation": spec.list_operation, "native": stream.items[i]}
                         for i in ids)
    for stream in streams + [health, history]:
        for key in ("duplicates", "fields_dropped", "list_restarts", "ordering_anomalies"):
            diag[key] += stream.counts[key]
        diag["retry_after_ms"] = max(diag["retry_after_ms"], stream.retry_after_ms)
    related = {t for t in ctx.types if "relationships" in ctx.caps[t]}
    edges = [e for e in RL.derive([(r["type"], r["native"]) for r in resources]) if e["source"]["type"] in related]
    edge_cut = len(edges) > 8 * max_resources
    edges = edges[:8 * max_resources]
    docs, changes = _history(ctx, history, events, resources, max_resources)

    def build(docs, changes, dropped):
        coverage, gaps = _coverage(ctx, caller, streams, health, history, resources, edge_cut, events, dropped)
        evidence = resources or docs or changes or edges
        if not gaps and all(c["outcome"] == "complete" for c in coverage):
            status = "complete"
        elif not evidence and all(c["outcome"] == "unknown" for c in coverage):
            status, coverage = "failed", []
        else:
            status = "partial"
        return _envelope(job, ctx, status, resources, coverage, gaps, changes, edges, diag, docs)

    doc = build(docs, changes, False)
    limit = job["limits"]["max_output_bytes"]
    if len(A.encode(doc)) > limit and (docs or changes):
        doc = build([], [], True)
    if len(A.encode(doc)) > limit:
        doc = failed(job, ctx, "limit_reached")
        doc["diagnostics"] = diag
    return doc


def failed(job, ctx, reason):
    return _envelope(job, ctx, "failed", [], [], [{"type": None, "sub_scope": None, "capability": None,
                                                    "reason": reason}], [], [], {k: 0 for k in A.DIAGNOSTICS}, [])


def acquire_selected(job, transport, clock, sleep):
    """Explicit, exact protocol-version selection (in-process only; not used by the runtime entry point)."""
    version = job.get("contract_version") if isinstance(job, dict) else None
    if version == A.PROTOCOL_VERSION:
        return A.acquire(job, transport, clock, sleep)
    if version == PROTOCOL_VERSION:
        return acquire(job, transport, clock, sleep)
    raise ValueError("unsupported protocol version")


encode = A.encode
