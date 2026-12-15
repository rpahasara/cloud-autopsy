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

G13: the status table, collection-resourceVersion consistency, duplicate UIDs, the restart bound and the
watch-event envelope are the shared primitives of ``k8s_acquisition.py``, a byte-identical copy of
``cloud_autopsy/contracts/k8s_acquisition.py`` (this package runs under isolation and cannot import the
contracts package). The adapter's own policy stays here and is marked ``G13 divergence``: a resourceVersion
change between pages restarts the list; the page bound fails the list (never a partial inventory); a repeated
continue token is a pagination loop; a 429 honours Retry-After within bounds.
"""

import json
from dataclasses import dataclass, field

from . import k8s_acquisition as KA
from . import requests as RQ
from . import specs as S

EVENT_TYPES = KA.EVENT_TYPES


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


_REASONS = {KA.DENIED: "permission_denied", KA.NOT_FOUND: "resource_type_unsupported", KA.THROTTLED: "throttled",
            KA.BAD_REQUEST: "invalid_response"}


def _status_reason(status):
    return _REASONS.get(KA.classify_status(status), "api_unavailable")


def _retry_after_ms(headers, limits):
    value = (headers or {}).get("retry-after")
    if isinstance(value, str) and value.isdigit() and len(value) <= 6:
        return min(int(value) * 1000, limits.max_retry_after_ms)
    return 1000  # absent or an HTTP-date: a bounded default; HTTP-dates are not parsed (no clock trust)


class _Ambiguous(ValueError):
    """JSON text that is not one unambiguous value (PD-7)."""


def _unique_pairs(pairs):
    out = {}
    for key, value in pairs:
        if key in out:
            raise _Ambiguous("duplicate object key")
        out[key] = value
    return out


def _no_constant(_name):
    raise _Ambiguous("NaN or Infinity")


def _strict_loads(data):
    """Decode one API response or watch line (PD-7). Refused (``ValueError``): invalid UTF-8, malformed JSON,
    excessive nesting, a duplicate object key at any depth (the value would otherwise be whichever came last,
    and another reader may take the first), ``NaN`` / ``Infinity`` (not JSON), and an escaped lone surrogate
    (not a Unicode scalar value; it made the result unencodable). Numbers, including fractions, are accepted as
    before; the projection keeps only the scalar types it lists. This is not the contracts package's canonical
    profile, which the isolated adapter cannot import."""
    text = bytes(data).decode("utf-8")
    doc = json.loads(text, object_pairs_hook=_unique_pairs, parse_constant=_no_constant)
    try:
        json.dumps(doc, ensure_ascii=False).encode("utf-8")
    except UnicodeEncodeError:
        raise _Ambiguous("lone surrogate") from None
    return doc


def _decode(body, limit):
    if not isinstance(body, (bytes, bytearray)) or len(body) > limit:
        return None, "limit_reached"
    try:
        doc = _strict_loads(body)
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
    """The object's opaque resourceVersion, or None. ``metadata`` that is not an object (a BOOKMARK is not
    projected, so its shape is unchecked until here) is None as well, never an exception (G13-GPT-002)."""
    meta = obj.get("metadata") if isinstance(obj, dict) else None
    value = meta.get("resourceVersion") if isinstance(meta, dict) else None
    return value if isinstance(value, str) and RQ.OPAQUE_RV.fullmatch(value) else None


@dataclass(frozen=True)
class _Applied:
    """The result of applying one watch line (G13-GPT-001). ``control`` is None, "relist" or "end";
    ``resource_version`` is the opaque resourceVersion to resume from, or None. They are separate fields, so no
    resourceVersion (for example the legitimate value "end" or "relist") can be read as an instruction."""
    control: object = None
    resource_version: object = None


_END, _RELIST = _Applied("end"), _Applied("relist")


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
            if KA.classify_status(status) != KA.THROTTLED:
                return (status, headers, body), None
            # G13 divergence 4: the adapter honours Retry-After within bounds; the collector reports 429 once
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
            items, token, seen_tokens, pages = {}, None, set(), 0
            attempt = KA.ListAttempt()   # a restart begins a new attempt: nothing is carried over
            restart = False
            while True:
                if pages == self.limits.max_pages:
                    return None, None, "limit_reached"  # G13 divergence 2: never a partial inventory
                if self._remaining() <= 0:
                    return None, None, "timeout"
                try:
                    path = RQ.list_path(self.authz, spec.list_operation, stream.namespace, self.limits.page_limit,
                                        token)
                except RQ.RequestRefused as exc:
                    if token is None or exc.code != "continue_token_invalid":
                        raise  # a request outside the job or the allowlist is never turned into a gap
                    # G13-F1: the server's token is outside the adapter's request allowlist (for example it holds
                    # a space): the list fails as a malformed response instead of raising out of the adapter.
                    return None, None, "invalid_response"
                response, reason = self._get(path, stream)
                if reason:
                    return None, None, reason
                status, _headers, body = response
                pages += 1
                if KA.classify_status(status) == KA.EXPIRED and token is not None:
                    restart = True
                    break
                if status != 200:
                    return None, None, _status_reason(status)
                doc, reason = _decode(body, self.limits.max_page_bytes)
                if reason:
                    return None, None, reason
                shape, meta, raw = KA.check_list_page(doc, spec.api_version, spec.list_kind)
                if shape == KA.PAGE_TYPE_MISMATCH:
                    return None, None, "resource_type_unsupported"  # another API version or kind was served
                if shape is not None:
                    return None, None, "invalid_response"
                page_rv = meta.get("resourceVersion")
                if not isinstance(page_rv, str) or not RQ.OPAQUE_RV.fullmatch(page_rv):
                    return None, None, "invalid_response"
                if not attempt.same_collection(page_rv):
                    # Equality only: the pages are not one consistent list. G13 divergence 1: the adapter restarts
                    # (bounded); the collector reports rv_changed.
                    restart = True
                    break
                for obj in raw:
                    projected = _accept_object(spec, stream.namespace, obj, stream.counts)
                    if projected is None:
                        return None, None, "invalid_response"
                    uid = projected["metadata"]["uid"]
                    if not attempt.first_sighting(uid):
                        return None, None, "invalid_response"
                    items[uid] = projected
                    if len(items) > max_items:
                        return None, None, "limit_reached"
                token, token_error = KA.next_continue_token(meta)
                if token_error is not None:  # G13-F2: e.g. 0 or false no longer ends the list as if complete
                    return None, None, "invalid_response"
                if token is None:
                    return items, attempt.collection_rv, None
                if token in seen_tokens:  # G13 divergence 3: a repeated continue token is a pagination loop
                    return None, None, "invalid_response"
                seen_tokens.add(token)
            if restart:
                stream.counts["list_restarts"] = stream.counts.get("list_restarts", 0) + 1
                if not KA.may_restart(restarts, self.limits.max_list_restarts):
                    return None, None, "resource_version_expired"
                restarts += 1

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
        if KA.classify_status(response.status) == KA.THROTTLED:  # G13 divergence 4: Retry-After
            wait = _retry_after_ms(response.headers, self.limits)
            stream.retry_after_ms = max(stream.retry_after_ms, wait)
            response.close()
            if wait >= self._remaining():
                stream.gap("throttled")
                return "end", last_rv
            self.sleep(wait)
            return "resume", last_rv
        if KA.classify_status(response.status) == KA.EXPIRED:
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
                applied = self._event(spec, stream, line, deleted, seen)
                if applied.control is not None:
                    return applied.control, last_rv
                if applied.resource_version is not None:
                    last_rv = applied.resource_version
        finally:
            response.close()

    def _event(self, spec, stream, line, deleted, seen):
        """Apply one watch line. Returns an ``_Applied``: a control outcome ("relist" or "end") **or** the
        resourceVersion the watch may resume from, never one value standing for both (G13-GPT-001)."""
        try:
            event = _strict_loads(line)
        except (UnicodeDecodeError, ValueError, RecursionError):
            stream.gap("invalid_response")
            return _END
        envelope, kind, obj = KA.classify_watch_event(event)
        if envelope == KA.EVENT_INVALID:
            stream.gap("invalid_response")
            return _END
        if envelope == KA.EXPIRED:
            return _RELIST
        if envelope is not None:  # any other ERROR event
            stream.gap("permission_denied" if envelope == KA.DENIED else "invalid_response")
            return _END
        if kind == "BOOKMARK":
            rv_value = _rv(obj)
            if rv_value is None:
                stream.gap("invalid_response")
                return _END
            return _Applied(None, rv_value)
        projected = _accept_object(spec, stream.namespace, obj, stream.counts)
        rv_value = None if projected is None else _rv(projected)
        if projected is None or rv_value is None:
            stream.gap("invalid_response")
            return _END
        uid = projected["metadata"]["uid"]
        if seen.get(uid) == (kind, rv_value) or (kind != "DELETED" and uid in stream.state
                                                 and _rv(stream.state[uid]) == rv_value):
            stream.counts["duplicates"] = stream.counts.get("duplicates", 0) + 1
            return _Applied(None, rv_value)
        known = uid in stream.state
        if uid in deleted or (kind == "ADDED" and known) or (kind in ("MODIFIED", "DELETED") and not known):
            stream.counts["ordering_anomalies"] = stream.counts.get("ordering_anomalies", 0) + 1
            return _RELIST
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
                return _END
        if not self._change(stream, spec, spec.watch_operation, kind.lower(), "observed", projected):
            return _END
        return _Applied(None, rv_value)
