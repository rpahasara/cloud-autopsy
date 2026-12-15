"""Bounded list and watch acquisition with explicit continuity (CA-MS-05 P2, P3). Provisional, unreviewed.

The principles are those of the verified collector (CA-P2-004e/f), applied per (type, namespace) stream:

1. **Baseline list.** Paginated. Every page must report the same collection ``metadata.resourceVersion``,
   otherwise the pages are discarded and the list restarts (bounded). A continue token seen twice in one
   attempt is a pagination loop and fails the list (``invalid_response``). HTTP 410 on a continue token
   restarts the list (bounded). The list's ``apiVersion``/``kind`` must be the type's; every item must
   carry a UID and, for a namespaced type, exactly the requested namespace. A failed list yields no
   resources at all (a partial list is never reported as an inventory).
2. **Watch** (``watch`` mode only) from the baseline's collection resourceVersion, with bookmarks. Events
   are applied in delivery order only: resourceVersions are opaque and are never compared or ordered.
   ``ADDED``/``MODIFIED``/``DELETED`` events become **observed** changes. A redelivered event (same UID, same
   object resourceVersion, same type) is dropped and counted. An event that contradicts the stream's state
   (``MODIFIED`` or ``DELETED`` for an unknown UID, ``ADDED`` for a UID already present with another
   resourceVersion, any event after ``DELETED`` for the same UID) is an ordering anomaly: the segment ends.
3. **Continuity loss** (410 or an ``ERROR`` event with code 410, an ordering anomaly): a ``continuity_gap``
   is recorded and the stream relists. Nothing is observed for the gap. When the relist is consistent and
   complete, differences between the last known state and the relist are reported as **inferred** changes
   (basis ``inferred``, never ``observed``); when it is not, nothing is inferred and the stream ends.
4. **Interruptions.** A clean server close or an idle timeout resumes the watch from the last delivered
   resourceVersion (bounded). 401/403 at any point ends the stream with ``permission_denied``; resources
   already observed are kept, and nothing is inferred about objects not seen (in particular no deletion).
   429 honours ``Retry-After`` within bounds, then ends with ``throttled``. 404 is
   ``resource_type_unsupported``; 5xx and connection failures are ``api_unavailable``.

A failed, throttled, denied or incomplete scan never implies that a missing resource was deleted; an empty
inventory is only an inventory when the list completed consistently. Nothing here names an actor:
``managedFields`` and controller names are never read.
"""

import json
from dataclasses import dataclass, field

from . import requests as RQ
from . import specs as S

EVENT_TYPES = ("ADDED", "MODIFIED", "DELETED", "BOOKMARK", "ERROR")


class TransportFailure(Exception):
    """Raised by a transport. ``kind``: ``timeout``, ``connection`` or ``idle`` (watch only)."""

    def __init__(self, kind):
        self.kind = kind
        super().__init__(kind)


@dataclass(frozen=True)
class Limits:
    page_limit: int = 100
    max_pages: int = 50
    max_list_restarts: int = 2
    max_page_bytes: int = 1_048_576
    max_line_bytes: int = 262_144
    max_resumes: int = 20
    max_relists: int = 2
    max_changes: int = 5000
    max_throttle_retries: int = 2
    max_retry_after_ms: int = 30_000
    watch_timeout_s: int = 60


@dataclass
class Stream:
    type_key: str
    namespace: object
    state: dict = field(default_factory=dict)        # uid -> projected object (current, observed or listed)
    origin: dict = field(default_factory=dict)       # uid -> the operation that last set it
    current: bool = False                             # state is the latest complete or observed state
    changes: list = field(default_factory=list)
    gaps: list = field(default_factory=list)          # reasons
    listed: bool = False                              # a consistent, complete baseline exists
    continuous: bool = False                          # watch window covered without loss
    segment: int = 0
    counts: dict = field(default_factory=dict)        # dropped fields, duplicates, resumes (no values)
    retry_after_ms: int = 0

    def gap(self, reason):
        if reason not in self.gaps:
            self.gaps.append(reason)


def _status_reason(status):
    if status in (401, 403):
        return "permission_denied"
    if status == 404:
        return "resource_type_unsupported"
    if status == 429:
        return "throttled"
    if status in (400, 405, 406, 415, 422):
        return "invalid_response"
    return "api_unavailable"


def _retry_after_ms(headers, limits):
    value = (headers or {}).get("retry-after")
    if isinstance(value, str) and value.isdigit() and len(value) <= 6:
        return min(int(value) * 1000, limits.max_retry_after_ms)
    return 1000  # absent or an HTTP-date: a bounded default; HTTP-dates are not parsed (no clock trust)


def _decode(body, limit):
    if not isinstance(body, (bytes, bytearray)) or len(body) > limit:
        return None, "limit_reached"
    try:
        doc = json.loads(bytes(body).decode("utf-8"))
    except (UnicodeDecodeError, ValueError, RecursionError):
        return None, "invalid_response"
    return (doc, None) if isinstance(doc, dict) else (None, "invalid_response")


def _accept_object(spec, namespace, obj, counts):
    """A projected object, or None when it is malformed or outside the stream's scope."""
    if not isinstance(obj, dict):
        return None
    meta = obj.get("metadata")
    if not isinstance(meta, dict) or not isinstance(meta.get("uid"), str) or not meta["uid"]:
        return None
    if spec.namespaced and meta.get("namespace") != namespace:
        return None
    if not spec.namespaced and "namespace" in meta:
        return None
    for key, want in (("apiVersion", spec.api_version), ("kind", spec.kind)):
        if key in obj and obj[key] != want:
            return None
    projected = S.project(spec.type_key, obj, counts)
    if projected is None or not isinstance(projected.get("metadata", {}).get("uid"), str):
        return None
    return projected


def _rv(obj):
    value = obj.get("metadata", {}).get("resourceVersion")
    return value if isinstance(value, str) and RQ.OPAQUE_RV.fullmatch(value) else None


class Acquirer:
    def __init__(self, transport, authorizer, limits, clock, sleep, deadline_ms):
        self.t, self.authz, self.limits = transport, authorizer, limits
        self.clock, self.sleep, self.deadline = clock, sleep, deadline_ms

    def _remaining(self):
        return self.deadline - self.clock()

    def _get(self, path, stream):
        """One GET with bounded Retry-After handling; returns (status, headers, body) or a gap reason."""
        for attempt in range(self.limits.max_throttle_retries + 1):
            try:
                status, headers, body = self.t.get(path)
            except TransportFailure as exc:
                return None, "timeout" if exc.kind == "timeout" else "api_unavailable"
            if status != 429:
                return (status, headers, body), None
            wait = _retry_after_ms(headers, self.limits)
            stream.retry_after_ms = max(stream.retry_after_ms, wait)
            if attempt == self.limits.max_throttle_retries or wait >= self._remaining():
                return None, "throttled"
            self.sleep(wait)
        return None, "throttled"

    def list_all(self, spec, stream, max_items):
        """A consistent, complete list as {uid: projected}, plus its collection resourceVersion, or a reason."""
        restarts = 0
        while True:
            items, token, collection_rv, seen_tokens, pages = {}, None, None, set(), 0
            restart = False
            while True:
                if pages == self.limits.max_pages:
                    return None, None, "limit_reached"
                if self._remaining() <= 0:
                    return None, None, "timeout"
                path = RQ.list_path(self.authz, spec.list_operation, stream.namespace, self.limits.page_limit, token)
                response, reason = self._get(path, stream)
                if reason:
                    return None, None, reason
                status, _headers, body = response
                pages += 1
                if status == 410 and token is not None:
                    restart = True
                    break
                if status != 200:
                    return None, None, _status_reason(status)
                doc, reason = _decode(body, self.limits.max_page_bytes)
                if reason:
                    return None, None, reason
                if not isinstance(doc.get("apiVersion"), str) or not isinstance(doc.get("kind"), str):
                    return None, None, "invalid_response"
                if doc["apiVersion"] != spec.api_version or doc["kind"] != spec.list_kind:
                    return None, None, "resource_type_unsupported"  # another API version or kind was served
                meta = doc.get("metadata") if isinstance(doc.get("metadata"), dict) else {}
                page_rv = meta.get("resourceVersion")
                if not isinstance(page_rv, str) or not RQ.OPAQUE_RV.fullmatch(page_rv):
                    return None, None, "invalid_response"
                if collection_rv is None:
                    collection_rv = page_rv
                elif page_rv != collection_rv:  # equality only: the pages are not one consistent list
                    restart = True
                    break
                raw = doc.get("items")
                if not isinstance(raw, list):
                    return None, None, "invalid_response"
                for obj in raw:
                    projected = _accept_object(spec, stream.namespace, obj, stream.counts)
                    if projected is None:
                        return None, None, "invalid_response"
                    uid = projected["metadata"]["uid"]
                    if uid in items:
                        return None, None, "invalid_response"
                    items[uid] = projected
                    if len(items) > max_items:
                        return None, None, "limit_reached"
                token = meta.get("continue") or None
                if token is None:
                    return items, collection_rv, None
                if token in seen_tokens:  # a pagination loop: the server repeats a continue token
                    return None, None, "invalid_response"
                seen_tokens.add(token)
            if restart:
                restarts += 1
                stream.counts["list_restarts"] = stream.counts.get("list_restarts", 0) + 1
                if restarts > self.limits.max_list_restarts:
                    return None, None, "resource_version_expired"

    def snapshot(self, spec, stream, max_items):
        items, _rv_value, reason = self.list_all(spec, stream, max_items)
        if reason:
            stream.gap(reason)
            return
        stream.state, stream.listed, stream.current = items, True, True
        stream.origin = {uid: spec.list_operation for uid in items}

    def _change(self, stream, spec, operation, change, basis, obj):
        if len(stream.changes) >= self.limits.max_changes:
            stream.gap("limit_reached")
            return False
        stream.changes.append({"type": spec.type_key, "operation": operation, "change": change, "basis": basis,
                               "segment": stream.segment, "sequence": len(stream.changes) + 1, "native": obj})
        return True

    def _infer(self, spec, stream, before, after):
        """Inferred (never observed) differences across a continuity gap between two complete states."""
        op = spec.list_operation
        for uid in sorted(set(before) | set(after)):
            if uid not in after:
                ok = self._change(stream, spec, op, "deleted", "inferred", before[uid])
            elif uid not in before:
                ok = self._change(stream, spec, op, "added", "inferred", after[uid])
            elif _rv(before[uid]) != _rv(after[uid]):
                ok = self._change(stream, spec, op, "modified", "inferred", after[uid])
            else:
                continue
            if not ok:
                return

    def watch(self, spec, stream, max_items, window_ms=None):
        """Baseline list, then watch until the deadline, or for ``window_ms`` after the baseline."""
        items, collection_rv, reason = self.list_all(spec, stream, max_items)
        if reason:
            stream.gap(reason)
            return
        if window_ms is not None:
            self.deadline = min(self.deadline, self.clock() + window_ms)
        stream.state, stream.listed, stream.current = items, True, True
        stream.origin = {uid: spec.list_operation for uid in items}
        last_rv, resumes, relists, deleted, seen = collection_rv, 0, 0, set(), {}
        lost = False
        while self._remaining() > 0:
            timeout_s = max(1, min(self.limits.watch_timeout_s, self._remaining() // 1000 or 1))
            path = RQ.watch_path(self.authz, spec.watch_operation, stream.namespace, last_rv, int(timeout_s))
            outcome, last_rv = self._watch_once(spec, stream, path, last_rv, deleted, seen)
            if outcome == "deadline":
                break
            if outcome == "resume":
                resumes += 1
                stream.counts["watch_resumes"] = stream.counts.get("watch_resumes", 0) + 1
                if resumes > self.limits.max_resumes:
                    stream.gap("limit_reached")
                    lost = True
                    break
                continue
            if outcome == "relist":
                lost = True
                stream.gap("continuity_gap")
                relists += 1
                if relists > self.limits.max_relists:
                    stream.gap("limit_reached")
                    break
                stream.segment += 1
                after, new_rv, reason = self.list_all(spec, stream, max_items)
                if reason:
                    stream.gap(reason)  # nothing inferred: the relist is not a complete state
                    stream.current = False
                    break
                self._infer(spec, stream, stream.state, after)
                stream.state, last_rv, deleted, seen = after, new_rv, set(), {}
                stream.origin = {uid: spec.list_operation for uid in after}
                continue
            lost = True  # a terminal reason was recorded by _watch_once
            break
        stream.continuous = not lost and not stream.gaps

    def _watch_once(self, spec, stream, path, last_rv, deleted, seen):
        """One watch request. Returns (outcome, last delivered resourceVersion)."""
        try:
            response = self.t.watch(path)
        except TransportFailure:
            return "resume", last_rv
        if response.status == 429:
            wait = _retry_after_ms(response.headers, self.limits)
            stream.retry_after_ms = max(stream.retry_after_ms, wait)
            response.close()
            if wait >= self._remaining():
                stream.gap("throttled")
                return "end", last_rv
            self.sleep(wait)
            return "resume", last_rv
        if response.status == 410:
            response.close()
            return "relist", last_rv
        if response.status != 200:
            response.close()
            stream.gap(_status_reason(response.status))
            return "end", last_rv
        try:
            while True:
                if self._remaining() <= 0:
                    return "deadline", last_rv
                try:
                    line = response.next_line(self.limits.max_line_bytes)
                except TransportFailure as exc:
                    if exc.kind == "too_long":
                        stream.gap("limit_reached")
                        return "end", last_rv
                    return "resume", last_rv
                if line is None:
                    return "resume", last_rv  # clean close by the server: resume from the last delivered RV
                outcome = self._event(spec, stream, line, deleted, seen)
                if outcome in ("relist", "end"):
                    return outcome, last_rv
                if outcome is not None:
                    last_rv = outcome
        finally:
            response.close()

    def _event(self, spec, stream, line, deleted, seen):
        """Apply one watch line. Returns the new last resourceVersion, None, "relist" or "end"."""
        try:
            event = json.loads(bytes(line).decode("utf-8"))
        except (UnicodeDecodeError, ValueError, RecursionError):
            stream.gap("invalid_response")
            return "end"
        if not isinstance(event, dict) or event.get("type") not in EVENT_TYPES or not isinstance(event.get("object"), dict):
            stream.gap("invalid_response")
            return "end"
        kind, obj = event["type"], event["object"]
        if kind == "ERROR":
            code = obj.get("code")
            if code == 410:
                return "relist"
            stream.gap("permission_denied" if code in (401, 403) else "invalid_response")
            return "end"
        if kind == "BOOKMARK":
            rv_value = _rv(obj)
            if rv_value is None:
                stream.gap("invalid_response")
                return "end"
            return rv_value
        projected = _accept_object(spec, stream.namespace, obj, stream.counts)
        rv_value = None if projected is None else _rv(projected)
        if projected is None or rv_value is None:
            stream.gap("invalid_response")
            return "end"
        uid = projected["metadata"]["uid"]
        if seen.get(uid) == (kind, rv_value) or (kind != "DELETED" and uid in stream.state
                                                 and _rv(stream.state[uid]) == rv_value):
            stream.counts["duplicates"] = stream.counts.get("duplicates", 0) + 1
            return rv_value
        known = uid in stream.state
        if uid in deleted or (kind == "ADDED" and known) or (kind in ("MODIFIED", "DELETED") and not known):
            stream.counts["ordering_anomalies"] = stream.counts.get("ordering_anomalies", 0) + 1
            return "relist"
        seen[uid] = (kind, rv_value)
        if kind == "DELETED":
            del stream.state[uid]
            stream.origin.pop(uid, None)
            deleted.add(uid)
        else:
            stream.state[uid] = projected
            stream.origin[uid] = spec.watch_operation
            if len(stream.state) > S.SPECS[spec.type_key].max_items:
                stream.gap("limit_reached")
                return "end"
        if not self._change(stream, spec, spec.watch_operation, kind.lower(), "observed", projected):
            return "end"
        return rv_value
