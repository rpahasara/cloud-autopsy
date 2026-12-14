"""Job document in, ``ca-adapter-protocol/0.2`` result document out (CA-MS-05 P1). Provisional, unreviewed.

``acquire(job, transport, clock, sleep)`` acquires every (type, namespace) stream of the job, in a fixed
order, through ``continuity.Acquirer`` and assembles one result:

* **resources**: the final state of each stream that has a consistent baseline (the operation is the list
  operation, or the watch operation when a watch event last set the object);
* **coverage**: ``full_scan`` (scan job, or a watch stream that relisted completely after a continuity gap)
  or ``event_continuity`` (a watch stream with a complete baseline and no loss); nothing for a stream with
  any other gap;
* **gaps**: every typed reason per stream (``continuity.py``), never inferred into deletions;
* **changes**: observed and inferred changes, per stream in order;
* **relationships**: ``relationships.derive`` over the returned resources;
* **diagnostics**: counters only.

The status is ``complete`` without gaps, ``failed`` when nothing at all was acquired, else ``partial``. The
encoded result must fit ``limits.max_output_bytes``: otherwise changes are dropped first (their streams lose
``event_continuity`` and report ``limit_reached``); a result that still does not fit becomes a failed result
with ``limit_reached``. Watch streams are observed one after another, each for an equal share of the job's
watch window (a recorded CA-MS-05 Tier 1 limitation; the legacy collector watches concurrently).
"""

import json

from . import continuity as C
from . import relationships as RL
from . import requests as RQ
from . import specs as S

PROTOCOL_VERSION = "ca-adapter-protocol/0.2"
DIAGNOSTICS = ("duplicates", "fields_dropped", "list_restarts", "ordering_anomalies", "retry_after_ms",
               "watch_resumes")
RUNTIME_MARGIN_MS = 2000


def encode(doc):
    return json.dumps(doc, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def _envelope(job, status, resources, coverage, gaps, changes, edges, diagnostics):
    return {"contract_version": PROTOCOL_VERSION, "kind": "result", "job_id": job["job_id"],
            "tenant_id": job["tenant_id"], "binding_id": job["binding_id"], "adapter_id": job["adapter_id"],
            "adapter_version": job["adapter_version"], "manifest_digest": job["manifest_digest"],
            "status": status, "resources": resources, "coverage": coverage, "gaps": gaps, "changes": changes,
            "relationships": edges, "diagnostics": diagnostics}


def failed(job, reason):
    return _envelope(job, "failed", [], [], [{"type": None, "sub_scope": None, "reason": reason}], [], [],
                     {k: 0 for k in DIAGNOSTICS})


def _streams(job):
    out = []
    for type_key in sorted(job["resource_types"]):
        spec = S.SPECS.get(type_key)
        if spec is None:
            continue
        for ns in (sorted(job["sub_scopes"]) if spec.namespaced else [None]):
            out.append((spec, C.Stream(type_key, ns)))
    return out


def acquire(job, transport, clock, sleep, limits=None):
    """Acquire one job. ``clock()`` returns milliseconds; ``sleep(ms)`` waits (both injected for tests)."""
    if not isinstance(job, dict) or job.get("contract_version") != PROTOCOL_VERSION or job.get("kind") != "job":
        raise ValueError("not a ca-adapter-protocol/0.2 job")
    if job.get("acquisition_scope") not in ("namespaced", "cluster") or job.get("mode") not in ("scan", "watch"):
        raise ValueError("job scope or mode is not a protocol value")
    limits = limits or C.Limits()
    authorizer = RQ.Authorizer(job)
    unknown = [t for t in job["resource_types"] if t not in S.SPECS]
    streams = _streams(job)
    start = clock()
    budget_ms = max(1, job["limits"]["max_runtime_ms"] - RUNTIME_MARGIN_MS)
    max_resources = job["limits"]["max_resources"]
    watch = job["mode"] == "watch"
    share = max(1, min(job["watch_window_ms"], budget_ms) // max(1, len(streams))) if watch else 0
    taken = 0
    for spec, stream in streams:
        now = clock()
        if now - start >= budget_ms:
            stream.gap("timeout")
            continue
        remaining_items = min(spec.max_items, max_resources - taken)
        if remaining_items <= 0:
            stream.gap("limit_reached")
            continue
        acq = C.Acquirer(transport, authorizer, limits, clock, sleep, start + budget_ms)
        if watch:
            acq.watch(spec, stream, remaining_items, window_ms=share)
        else:
            acq.snapshot(spec, stream, remaining_items)
        taken += len(stream.state)
    return _assemble(job, streams, unknown, max_resources, limits)


def _assemble(job, streams, unknown, max_resources, limits):
    resources, coverage, gaps, changes, diag = [], [], [], [], {k: 0 for k in DIAGNOSTICS}
    if unknown:
        gaps.append({"type": None, "sub_scope": None, "reason": "resource_type_unsupported"})
    for spec, stream in streams:
        for uid in sorted(stream.state):
            if len(resources) >= max_resources:
                stream.gap("limit_reached")
                break
            resources.append({"type": spec.type_key, "operation": stream.origin.get(uid, spec.list_operation),
                              "native": stream.state[uid]})
        for reason in stream.gaps:
            gaps.append({"type": spec.type_key, "sub_scope": stream.namespace, "reason": reason})
        other = [g for g in stream.gaps if g != "continuity_gap"]
        if stream.listed and stream.current and not other:
            if job["mode"] == "watch" and not stream.gaps and stream.continuous:
                basis = "event_continuity"
            else:
                basis = "full_scan"
            coverage.append({"type": spec.type_key, "sub_scope": stream.namespace, "basis": basis})
        changes.extend(stream.changes)
        diag["fields_dropped"] += stream.counts.get("dropped", 0) + stream.counts.get("labels_truncated", 0) \
            + stream.counts.get("list_truncated", 0)
        diag["duplicates"] += stream.counts.get("duplicates", 0)
        diag["list_restarts"] += stream.counts.get("list_restarts", 0)
        diag["watch_resumes"] += stream.counts.get("watch_resumes", 0)
        diag["ordering_anomalies"] += stream.counts.get("ordering_anomalies", 0)
        diag["retry_after_ms"] = max(diag["retry_after_ms"], stream.retry_after_ms)
    changes = changes[:max_resources]
    edges = RL.derive([(r["type"], r["native"]) for r in resources])
    doc = _finish(job, resources, coverage, gaps, changes, edges, diag)
    if len(encode(doc)) > job["limits"]["max_output_bytes"]:
        affected = {(c["type"], c["native"]["metadata"].get("namespace")) for c in changes}
        coverage = [c for c in coverage if not ((c["type"], c["sub_scope"]) in affected
                                                and c["basis"] == "event_continuity")]
        for t, ns in sorted(affected, key=lambda a: (a[0], a[1] or "")):
            gap = {"type": t, "sub_scope": ns, "reason": "limit_reached"}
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
        status = "failed"
        edges = []
    else:
        status = "partial"
    return _envelope(job, status, resources, coverage, gaps, changes, edges, diag)
