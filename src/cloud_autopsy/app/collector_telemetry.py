"""Collector instrumentation (CA-MS-03, FND-011 P11). Observational only; synthetic data only.

``ObservedTransport`` wraps a collector transport (``collector.client.HttpsTransport`` or a test transport)
and reports each request to ``Observer.collector_request``: an operation category derived from the path's
shape (``list``, ``watch``, ``get`` or ``pod_log``), the status class, the latency and the collector's own fixed
failure code. It returns exactly what the wrapped transport returns and re-raises exactly what it raises.
No path, namespace, object name, resourceVersion, header, token or response body is recorded.

``record_list_session`` and ``record_watch_session`` derive session signals afterwards from the results the
collector already returned (collection outcomes, converted batch outcomes and reasons, restarts, withheld
counts), so instrumentation cannot change the recording, bundle, report, identities, timestamps or digests.
Any instrumentation failure is counted by the observer and otherwise ignored.
"""

import time

from ..collector import client as cl


def operation(path):
    """A fixed category for a collector request path; never any part of the path itself."""
    route, _, query = str(path).partition("?")
    if route.endswith("/log"):
        return "pod_log"
    if "watch=" in query:
        return "watch"
    if "limit=" in query:
        return "list"
    return "get"


class ObservedTransport:
    def __init__(self, inner, observer):
        self._inner, self._observer = inner, observer

    def __repr__(self):  # the wrapped transport's own repr never shows the token
        return f"ObservedTransport({self._inner!r})"

    def _record(self, path, start, status, failure):
        self._observer.guard(lambda: self._observer.collector_request(
            operation(path), status, int((time.monotonic() - start) * 1000), failure))

    def get(self, path):
        start = time.monotonic()
        try:
            status, body = self._inner.get(path)
        except cl.CollectorError as exc:
            self._record(path, start, None, exc.code)
            raise
        self._record(path, start, status, None if status == 200 else "http_status")
        return status, body

    def open_stream(self, path, idle_timeout):
        start = time.monotonic()
        try:
            status, stream = self._inner.open_stream(path, idle_timeout)
        except cl.CollectorError as exc:
            self._record(path, start, None, exc.code)
            raise
        self._record(path, start, status, None if status == 200 else "http_status")
        return status, stream


def _batches(conversion):
    return [(b["outcome"], b["reason"]) for b in getattr(conversion, "batch_records", ()) or ()]


def _withheld(count_maps):
    total = {}
    for counts in count_maps:
        for code, n in (counts or {}).items():
            if isinstance(n, int):
                total[code] = total.get(code, 0) + n
    return total


def record_list_session(observer, duration_ms, collections, conversion, session_ref=None):
    """Signals for one ``collector.collect.run`` session (four list collections)."""
    def record():
        observer.collector_session(
            "list", duration_ms, [(c.resource, c.outcome, c.error) for c in collections], _batches(conversion),
            restarts=sum(c.restarts for c in collections), withheld=_withheld(c.counts for c in collections),
            session_ref=session_ref)
    observer.guard(record)


def record_watch_session(observer, duration_ms, conversion, report, session_ref=None):
    """Signals for one ``collector.collect.run_watch`` session, from its conversion and report."""
    def record():
        counts = report.get("withheld_or_dropped") or {}
        flat = [v for v in counts.values() if isinstance(v, dict)]
        reconnects = sum(v.get("reconnects", 0) for v in flat if isinstance(v.get("reconnects", 0), int))
        relists = sum(v.get("relists", 0) for v in flat if isinstance(v.get("relists", 0), int))
        observer.collector_session("watch", duration_ms, [], _batches(conversion), reconnects=reconnects,
                                   relists=relists, withheld=_withheld(flat), session_ref=session_ref)
    observer.guard(record)
