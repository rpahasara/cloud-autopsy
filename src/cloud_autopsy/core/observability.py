"""Observability foundation (CA-MS-03, FND-011). Standard library only; no exporter.

* **Structured logs**: one JSON object per line, written to a caller-supplied sink (a callable taking a
  string). Fields: ``ts`` (epoch ms), ``level``, ``event``, ``trace_id``, ``span_id``, ``correlation_id`` and
  the caller's fields after redaction.
* **Correlation and trace context**: ``correlate(id)`` and ``span(name)`` set context variables, so nested
  work logs the same trace and correlation IDs; spans record their latency.
* **Metrics**: in-process counters, gauges and fixed-bucket histograms with sanitized labels;
  ``snapshot()`` returns plain data. Exporters (Prometheus, OTLP, ...) are deferred.
* **Redaction** (CA-MS-04 review item S-03-06): values under credential-like keys are replaced; values that
  look like credentials (private-key blocks, cloud and VCS tokens, bearer and basic authorization, JWTs) are
  replaced; payload-like keys (``native``, ``payload``, ``stdout``, ``stderr``, ``data``, ``env``) are omitted;
  a ``tenant_id`` is logged only as an opaque ``tenant_ref``; strings are truncated. Redaction is pattern
  based and cannot recognise every secret: callers must still not pass raw payloads.
* **Failure isolation**: no method raises. An instrumentation failure (a failing sink, an unserialisable
  value) increments ``instrumentation_errors_total`` and is otherwise ignored, so instrumentation can never
  change or abort the authoritative work it observes.
"""

import contextvars
import hashlib
import json
import re
import secrets
import threading
import time
from contextlib import contextmanager

LEVELS = ("debug", "info", "warning", "error")
REDACTED = "[redacted]"
OMITTED = "[omitted]"
MAX_STRING = 256
MAX_DEPTH = 4
MAX_ITEMS = 32
BUCKETS_MS = (5, 10, 25, 50, 100, 250, 500, 1000, 2500, 5000, 10000, 30000, 60000)

_SENSITIVE_KEY = re.compile(r"(pass(word|wd)?|secret|token|credential|authori[sz]ation|api[_-]?key|private[_-]?key|"
                            r"cookie|session|signature|bearer|access[_-]?key|kubeconfig|dsn)", re.I)
_OMITTED_KEYS = frozenset({"native", "payload", "stdout", "stderr", "data", "env", "stringdata", "binarydata"})
_SECRET_VALUE = re.compile(
    r"(-----BEGIN [A-Z ]*PRIVATE KEY|\b(?:AKIA|ASIA)[0-9A-Z]{16}\b|\bgh[pousr]_[A-Za-z0-9]{20,}|"
    r"\bgithub_pat_[A-Za-z0-9_]{20,}|\bxox[abprs]-[A-Za-z0-9-]{10,}|\bsk-(?:ant-)?[A-Za-z0-9_-]{20,}|"
    r"\bAIza[0-9A-Za-z_-]{30,}|\b[Bb]earer\s+[A-Za-z0-9._~+/=-]{8,}|\b[Bb]asic\s+[A-Za-z0-9+/=]{8,}|"
    r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]*|://[^/\s:@]+:[^/\s@]+@)")
_LABEL = re.compile(r"[^a-z0-9_.:-]")

_trace = contextvars.ContextVar("ca_trace", default=(None, None, None))  # (trace_id, span_id, correlation_id)


def tenant_ref(tenant_id):
    """An opaque, stable reference for a tenant in telemetry; the tenant ID itself is never logged."""
    return "t-" + hashlib.sha256(str(tenant_id).encode("utf-8")).hexdigest()[:12]


def redact(value, key=None, depth=0):
    """A JSON-safe, redacted copy of ``value`` for telemetry."""
    if key is not None:
        k = str(key).lower()
        if k in _OMITTED_KEYS:
            return OMITTED
        if _SENSITIVE_KEY.search(k):
            return REDACTED
    if value is None or isinstance(value, bool):
        return value
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return value if value == value and value not in (float("inf"), float("-inf")) else None
    if isinstance(value, str):
        if _SECRET_VALUE.search(value):
            return REDACTED
        return value if len(value) <= MAX_STRING else value[:MAX_STRING] + "...[truncated]"
    if depth >= MAX_DEPTH:
        return OMITTED
    if isinstance(value, dict):
        out = {}
        for i, (k, v) in enumerate(value.items()):
            if i >= MAX_ITEMS:
                out["..."] = OMITTED
                break
            if str(k) == "tenant_id":
                out["tenant_ref"] = tenant_ref(v)
                continue
            out[str(k)[:64]] = redact(v, k, depth + 1)
        return out
    if isinstance(value, (list, tuple)):
        items = [redact(v, None, depth + 1) for v in list(value)[:MAX_ITEMS]]
        return items + ([OMITTED] if len(value) > MAX_ITEMS else [])
    return f"<{type(value).__name__}>"


def _label_value(value):
    text = _LABEL.sub("_", str(value).lower())[:64]
    return REDACTED if _SECRET_VALUE.search(str(value)) else text


class Metrics:
    """Thread-safe in-process metrics. Labels are a dict of short strings; values are sanitized."""

    def __init__(self):
        self._lock = threading.Lock()
        self._counters = {}
        self._gauges = {}
        self._histograms = {}

    @staticmethod
    def _key(name, labels):
        return (name, tuple(sorted((str(k), _label_value(v)) for k, v in (labels or {}).items())))

    def inc(self, name, labels=None, amount=1):
        key = self._key(name, labels)
        with self._lock:
            self._counters[key] = self._counters.get(key, 0) + amount

    def set(self, name, value, labels=None):
        key = self._key(name, labels)
        with self._lock:
            self._gauges[key] = value

    def observe(self, name, value_ms, labels=None):
        key = self._key(name, labels)
        with self._lock:
            hist = self._histograms.setdefault(key, {"count": 0, "sum": 0, "buckets": [0] * (len(BUCKETS_MS) + 1)})
            hist["count"] += 1
            hist["sum"] += value_ms
            index = next((i for i, b in enumerate(BUCKETS_MS) if value_ms <= b), len(BUCKETS_MS))
            hist["buckets"][index] += 1

    def snapshot(self):
        def flat(d):
            return [{"name": k[0], "labels": dict(k[1]), "value": v} for k, v in sorted(d.items())]
        with self._lock:
            return {"counters": flat(self._counters), "gauges": flat(self._gauges),
                    "histograms": [{"name": k[0], "labels": dict(k[1]), "count": v["count"], "sum": v["sum"],
                                    "buckets": list(v["buckets"])} for k, v in sorted(self._histograms.items())]}

    def value(self, name, labels=None):
        key = self._key(name, labels)
        with self._lock:
            return self._counters.get(key, self._gauges.get(key))


class Observer:
    """Structured logging, trace context and metrics. No method raises."""

    def __init__(self, sink=None, level="info", clock=time.time):
        self.sink = sink
        self.metrics = Metrics()
        self._min = LEVELS.index(level)
        self._clock = clock

    def _failed(self):
        try:
            self.metrics.inc("instrumentation_errors_total")
        except Exception:  # noqa: BLE001 - the last line of defence must not raise either
            pass

    def log(self, level, event, **fields):
        try:
            if LEVELS.index(level) < self._min or self.sink is None:
                return
            trace_id, span_id, correlation_id = _trace.get()
            record = {"ts": int(self._clock() * 1000), "level": level, "event": _label_value(event),
                      "trace_id": trace_id, "span_id": span_id, "correlation_id": correlation_id}
            for key, value in redact(fields).items():
                record.setdefault(key, value)
            self.sink(json.dumps(record, sort_keys=True, separators=(",", ":"), ensure_ascii=True))
        except Exception:  # noqa: BLE001 - instrumentation must never affect authoritative work
            self._failed()

    @contextmanager
    def correlate(self, correlation_id):
        try:
            trace_id = _trace.get()[0] or secrets.token_hex(16)
            token = _trace.set((trace_id, _trace.get()[1], _label_value(correlation_id)))
        except Exception:  # noqa: BLE001
            self._failed()
            token = None
        try:
            yield
        finally:
            if token is not None:
                _trace.reset(token)

    @contextmanager
    def span(self, name, **fields):
        token, start = None, time.monotonic()
        try:
            trace_id, _, correlation_id = _trace.get()
            token = _trace.set((trace_id or secrets.token_hex(16), secrets.token_hex(8), correlation_id))
        except Exception:  # noqa: BLE001
            self._failed()
        status = "ok"
        try:
            yield
        except BaseException:
            status = "error"
            raise
        finally:
            elapsed = int((time.monotonic() - start) * 1000)
            try:
                self.metrics.observe("span_duration_ms", elapsed, {"span": name, "status": status})
            except Exception:  # noqa: BLE001
                self._failed()
            self.log("info", "span_end", span=name, status=status, duration_ms=elapsed, **fields)
            if token is not None:
                _trace.reset(token)

    def guard(self, fn):
        """Run an instrumentation-only callable; its failure is counted, never raised."""
        try:
            return fn()
        except Exception:  # noqa: BLE001
            self._failed()
            return None

    def adapter_run(self, report, adapter_id=None):
        """Record one ``worker.runtime.RunReport``: outcome counters, timeouts, latency. No payload is logged."""
        try:
            outcome = report.failure or report.result.status
            labels = {"adapter": adapter_id or "unknown", "outcome": outcome}
            self.metrics.inc("adapter_runs_total", labels)
            if report.failure == "timeout":
                self.metrics.inc("adapter_timeouts_total", {"adapter": adapter_id or "unknown"})
            if report.failure is not None:
                self.metrics.inc("adapter_failures_total", {"adapter": adapter_id or "unknown",
                                                            "failure": report.failure,
                                                            "code": report.rejection_code or "none"})
            self.metrics.observe("adapter_duration_ms", report.outcome.duration_ms, {"adapter": adapter_id or "unknown"})
            self.log("info" if report.failure is None else "warning", "adapter_run", adapter=adapter_id,
                     outcome=outcome, failure=report.failure, rejection_code=report.rejection_code,
                     exit_code=report.outcome.exit_code, duration_ms=report.outcome.duration_ms,
                     stdout_bytes=len(report.outcome.stdout), stderr_bytes=report.outcome.stderr_bytes,
                     resources=len(report.result.resources), gaps=len(report.result.gaps))
        except Exception:  # noqa: BLE001
            self._failed()

    def job_outcome(self, job_type, outcome, latency_ms=None):
        try:
            self.metrics.inc("jobs_processed_total", {"job_type": job_type, "outcome": outcome})
            if outcome in ("failed", "invalid"):
                self.metrics.inc("job_failures_total", {"job_type": job_type})
            if latency_ms is not None:
                self.metrics.observe("job_processing_ms", latency_ms, {"job_type": job_type})
        except Exception:  # noqa: BLE001
            self._failed()

    def queue_stats(self, tenant_id, stats):
        """Gauges from ``db.queue.stats``: depth per state, oldest job age, expired leases."""
        try:
            ref = tenant_ref(tenant_id)
            for state, count in stats["depth"].items():
                self.metrics.set("queue_depth", count, {"tenant": ref, "state": state})
            self.metrics.set("queue_oldest_job_age_seconds", stats["oldest_job_age_seconds"], {"tenant": ref})
            self.metrics.set("queue_expired_leases", stats["expired_leases"], {"tenant": ref})
        except Exception:  # noqa: BLE001
            self._failed()
