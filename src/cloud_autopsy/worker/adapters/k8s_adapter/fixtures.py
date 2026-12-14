"""Recorded synthetic Kubernetes API responses and a scripted transport (CA-MS-05 P9). Synthetic data only.

A fixture document (``ca-k8s-fixture/0.1``) maps request keys to an ordered list of scripted responses:

    {"fixture_version": "ca-k8s-fixture/0.1", "synthetic": true, "fixture_id": "...", "description": "...",
     "responses": {"<path key>": [response, ...]}}

A request key is the request path; for a watch, without its ``timeoutSeconds`` parameter (which depends on
the time left). Each request consumes the next response for its key; an unscripted list request answers
404, an unscripted watch request stays open without events until its timeout (the window passes quietly).

Responses: ``{"status", "headers", "body"}`` (a JSON body), ``{"status", "raw"}`` (exact text, e.g. a
malformed body), ``{"status", "pad": n}`` (a JSON body followed by ``n`` spaces, for size limits),
``{"fail": "timeout"|"connection"}`` (a transport failure), and for a watch
``{"status": 200, "events": [event | {"raw": text}], "end": "close"|"idle"|"drop"|"too_long"}``.

``FakeClock`` is a deterministic millisecond clock: each request advances it by 1 ms, ``sleep`` advances it
by the requested time, and an idle watch advances it to the watch's timeout. Every object here is invented
(names, UIDs, labels); nothing was recorded from a real cluster.
"""

import json
import os
import re
from urllib.parse import parse_qsl, urlsplit

from . import continuity as C
from . import specs as S

FIXTURE_VERSION = "ca-k8s-fixture/0.1"
FIXTURE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures")
FIXTURE_NAME = re.compile(r"[a-z][a-z0-9_]{0,63}", re.ASCII)
MAX_FIXTURE_BYTES = 4 * 1024 * 1024


class FakeClock:
    def __init__(self, start=0):
        self.now = start

    def __call__(self):
        return self.now

    def sleep(self, ms):
        self.now += max(0, int(ms))


def request_key(path):
    parts = urlsplit(path)
    query = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True) if k != "timeoutSeconds"]
    return parts.path + ("?" + "&".join(f"{k}={v}" for k, v in query) if query else "")


class _WatchResponse:
    def __init__(self, spec, clock, timeout_ms):
        self.status = spec.get("status", 200)
        self.headers = spec.get("headers", {})
        self._events = list(spec.get("events", ()))
        self._end = spec.get("end", "idle")
        self._clock, self._timeout_ms = clock, timeout_ms
        self.closed = False

    def next_line(self, max_bytes):
        if self._events:
            self._clock.now += 1
            event = self._events.pop(0)
            line = event["raw"].encode("utf-8") if isinstance(event, dict) and set(event) == {"raw"} \
                else json.dumps(event, sort_keys=True).encode("utf-8")
            if len(line) > max_bytes:
                raise C.TransportFailure("too_long")
            return line
        if self._end == "close":
            return None
        if self._end == "drop":
            raise C.TransportFailure("connection")
        if self._end == "too_long":
            raise C.TransportFailure("too_long")
        self._clock.now += self._timeout_ms  # idle until the server ends the watch at its timeout
        return None

    def close(self):
        self.closed = True


class FixtureTransport:
    """Answers allowlisted adapter requests from a fixture document; records every request path."""

    def __init__(self, doc, clock):
        check(doc)
        self._responses = {k: list(v) for k, v in doc["responses"].items()}
        self.clock = clock
        self.requests = []

    def _next(self, path):
        self.requests.append(path)
        self.clock.now += 1
        queue = self._responses.get(request_key(path))
        return queue.pop(0) if queue else None

    def get(self, path):
        spec = self._next(path)
        if spec is None:
            return 404, {}, b'{"kind":"Status","code":404}'
        if "fail" in spec:
            raise C.TransportFailure(spec["fail"])
        if "raw" in spec:
            return spec["status"], spec.get("headers", {}), spec["raw"].encode("utf-8")
        body = json.dumps(spec.get("body", {}), sort_keys=True).encode("utf-8") + b" " * spec.get("pad", 0)
        return spec["status"], spec.get("headers", {}), body

    def watch(self, path):
        spec = self._next(path)
        timeout_s = int(dict(parse_qsl(urlsplit(path).query)).get("timeoutSeconds", "60"))
        if spec is None:
            spec = {"status": 200, "events": [], "end": "idle"}
        if "fail" in spec:
            raise C.TransportFailure(spec["fail"])
        return _WatchResponse(spec, self.clock, timeout_s * 1000)


def check(doc):
    if not isinstance(doc, dict) or doc.get("fixture_version") != FIXTURE_VERSION or doc.get("synthetic") is not True:
        raise ValueError("not a synthetic ca-k8s-fixture/0.1 document")
    if set(doc) != {"fixture_version", "synthetic", "fixture_id", "description", "responses"}:
        raise ValueError("fixture fields are not exactly the fixture contract")
    if not isinstance(doc["responses"], dict) or not all(isinstance(v, list) for v in doc["responses"].values()):
        raise ValueError("fixture responses are malformed")
    return doc


def load(name):
    """A checked-in fixture by name (``fixtures/<name>.json``); names are fixed identifiers, never paths."""
    if not isinstance(name, str) or not FIXTURE_NAME.fullmatch(name):
        raise ValueError("fixture name is malformed")
    path = os.path.join(FIXTURE_DIR, name + ".json")
    with open(path, "rb") as fh:
        data = fh.read(MAX_FIXTURE_BYTES + 1)
    if len(data) > MAX_FIXTURE_BYTES:
        raise ValueError("fixture is too large")
    return check(json.loads(data.decode("utf-8")))


# ---- builders for synthetic scenarios (used by tests and by tools/k8s_fixtures.py) ----

def _base(spec, ns):
    prefix = "/api/v1" if not spec.group else f"/apis/{spec.group}/{spec.version}"
    return f"{prefix}/namespaces/{ns}/{spec.plural}" if spec.namespaced else f"{prefix}/{spec.plural}"


def list_key(type_key, ns, limit=100, token=None):
    spec = S.SPECS[type_key]
    return _base(spec, ns) + f"?limit={limit}" + (f"&continue={token}" if token else "")


def watch_key(type_key, ns, rv):
    return _base(S.SPECS[type_key], ns) + f"?watch=1&resourceVersion={rv}&allowWatchBookmarks=true"


def obj(type_key, name, ns, uid, rv, *, labels=None, owners=(), spec=None, status=None, extra_meta=None, **top):
    s = S.SPECS[type_key]
    meta = {"name": name, "uid": uid, "resourceVersion": rv, "creationTimestamp": "2026-01-01T00:00:00Z"}
    if s.namespaced:
        meta["namespace"] = ns
    if labels:
        meta["labels"] = dict(labels)
    if owners:
        meta["ownerReferences"] = [dict(o) for o in owners]
    meta.update(extra_meta or {})
    out = {"apiVersion": s.api_version, "kind": s.kind, "metadata": meta}
    if spec is not None:
        out["spec"] = spec
    if status is not None:
        out["status"] = status
    out.update(top)
    return out


def owner(type_key, name, uid, controller=True):
    s = S.SPECS[type_key]
    return {"apiVersion": s.api_version, "kind": s.kind, "name": name, "uid": uid, "controller": controller}


class Builder:
    def __init__(self, fixture_id, description):
        self.doc = {"fixture_version": FIXTURE_VERSION, "synthetic": True, "fixture_id": fixture_id,
                    "description": description, "responses": {}}

    def add(self, key, response):
        self.doc["responses"].setdefault(key, []).append(response)
        return self

    def list(self, type_key, ns, items, rv, page_size=None, limit=100, page_rvs=None):
        """A consistent list, split into pages of ``page_size`` items with continue tokens."""
        s = S.SPECS[type_key]
        page_size = page_size or max(1, len(items))
        pages = [items[i:i + page_size] for i in range(0, len(items), page_size)] or [[]]
        token = None
        for n, page in enumerate(pages):
            nxt = f"tok-{type_key.rsplit('.', 1)[1].lower()}-{ns or 'cluster'}-{n + 1}" if n + 1 < len(pages) else None
            meta = {"resourceVersion": (page_rvs[n] if page_rvs else rv)}
            if nxt:
                meta["continue"] = nxt
            self.add(list_key(type_key, ns, limit, token),
                     {"status": 200, "body": {"apiVersion": s.api_version, "kind": s.list_kind, "metadata": meta,
                                              "items": page}})
            token = nxt
        return self

    def status(self, key, code, headers=None):
        return self.add(key, {"status": code, "headers": headers or {},
                              "body": {"kind": "Status", "apiVersion": "v1", "code": code}})

    def watch(self, type_key, ns, rv, events, end="idle", status=200, headers=None):
        return self.add(watch_key(type_key, ns, rv), {"status": status, "headers": headers or {},
                                                      "events": list(events), "end": end})

    def build(self):
        return check(json.loads(json.dumps(self.doc)))


def event(kind, o):
    return {"type": kind, "object": o}


def bookmark(type_key, rv):
    s = S.SPECS[type_key]
    return {"type": "BOOKMARK", "object": {"apiVersion": s.api_version, "kind": s.kind,
                                           "metadata": {"resourceVersion": rv}}}


def expired():
    return {"type": "ERROR", "object": {"kind": "Status", "apiVersion": "v1", "code": 410, "reason": "Expired"}}
