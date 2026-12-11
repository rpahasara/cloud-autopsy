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
* **Event allowlists** (CA-MS-04 P6, LOG-01, AT-16): every event has a registered field schema
  (``EVENT_SCHEMAS``). A field not in its event's schema is dropped and counted in
  ``log_fields_dropped_total``; a value that does not match its field's kind (identifier code, integer,
  number, boolean, UUID, tenant reference, or a closed vocabulary for reasons: CA-AIR-003 OBS-02) is replaced by
  ``[invalid]`` and counted in
  ``log_values_rejected_total``; an unregistered event keeps its sanitized name and loses every field
  (``log_events_unregistered_total``). Allowlisting runs after redaction; redaction stays as defence in depth.
* **Tenant references are pseudonymous, not anonymous**: ``tenant_ref`` is a truncated unkeyed SHA-256 of the
  tenant UUID. It is stable across processes and deployments, so anyone who knows or can enumerate a tenant
  UUID can recompute it and correlate that tenant's telemetry (LOG-02, kept Low; a keyed reference needs an
  approved key lifecycle, CA-MS-14).
* **Cardinality** (CA-MS-03 P11): label values are sanitized and truncated, and each metric holds at most
  ``MAX_SERIES_PER_METRIC`` label sets; a further label set is dropped and counted in
  ``metrics_series_dropped_total`` instead. Callers pass only fixed categories as labels (never resource IDs,
  request IDs, paths or user-supplied values); request and correlation IDs go to logs only.
* **API and collector signals** (P11): ``api_request`` (request count, latency, status class, error
  category) and ``collector_request`` / ``collector_session`` (session duration, collection outcomes, request
  and failure counts, partial and failed batches, typed gap categories, restarts and reconnects).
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
MAX_SERIES_PER_METRIC = 200
SERIES_DROPPED = "metrics_series_dropped_total"
HTTP_METHODS = frozenset({"GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "TRACE"})

_SENSITIVE_KEY = re.compile(r"(pass(word|wd)?|secret|token|credential|authori[sz]ation|api[_-]?key|private[_-]?key|"
                            r"cookie|session|signature|bearer|access[_-]?key|kubeconfig|dsn)", re.I)
_OMITTED_KEYS = frozenset({"native", "payload", "stdout", "stderr", "data", "env", "stringdata", "binarydata"})
_SECRET_VALUE = re.compile(
    r"(-----BEGIN [A-Z ]*PRIVATE KEY|\b(?:AKIA|ASIA)[0-9A-Z]{16}\b|\bgh[pousr]_[A-Za-z0-9]{20,}|"
    r"\bgithub_pat_[A-Za-z0-9_]{20,}|\bxox[abprs]-[A-Za-z0-9-]{10,}|\bsk-(?:ant-)?[A-Za-z0-9_-]{20,}|"
    r"\bAIza[0-9A-Za-z_-]{30,}|\b[Bb]earer\s+[A-Za-z0-9._~+/=-]{8,}|\b[Bb]asic\s+[A-Za-z0-9+/=]{8,}|"
    r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]*|://[^/\s:@]+:[^/\s@]+@)")
_LABEL = re.compile(r"[^a-z0-9_.:/{}<>-]")  # route templates such as /v1/runs/{run_id}/result stay readable

_trace = contextvars.ContextVar("ca_trace", default=(None, None, None))  # (trace_id, span_id, correlation_id)


_CODE = re.compile(r"[a-z0-9/<][a-z0-9_.:/{}<>-]{0,63}")
_SQLSTATE = re.compile(r"[0-9A-Z]{5}")
_UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
_REF = re.compile(r"t-[0-9a-f]{12}")
INVALID = "[invalid]"


def _valid(kind, value):
    """True if ``value`` (already redacted) is acceptable for a field of ``kind``. ``None`` always is."""
    if value is None:
        return True
    if isinstance(kind, frozenset):  # a closed vocabulary
        return isinstance(value, str) and value in kind
    if kind == "code":
        return isinstance(value, str) and bool(_CODE.fullmatch(value))
    if kind == "method":
        return value in HTTP_METHODS
    if kind == "sqlstate":
        return isinstance(value, str) and bool(_SQLSTATE.fullmatch(value))
    if kind == "int":
        return isinstance(value, int) and not isinstance(value, bool) and -2**53 < value < 2**53
    if kind == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if kind == "bool":
        return isinstance(value, bool)
    if kind == "uuid":
        return isinstance(value, str) and bool(_UUID.fullmatch(value))
    if kind == "ref":
        return isinstance(value, str) and bool(_REF.fullmatch(value))
    if kind == "refs":
        return isinstance(value, list) and len(value) <= MAX_ITEMS and all(_valid("ref", v) for v in value)
    if kind == "counts":
        return isinstance(value, dict) and all(_valid("code", k) and _valid("int", v) for k, v in value.items())
    return False


# CA-AIR-003 OBS-02: reasons are closed vocabularies, mapped by the product's own code (``ConfigError.code``,
# ``ConsumerError.code``, the signal name); no free text is logged. Anything else is replaced by ``[invalid]``.
CONFIGURATION_REASONS = frozenset({
    "adapter_entry_unapproved", "configuration_invalid", "entry_point_invalid", "entry_point_mismatch",
    "entry_point_unapproved", "isolation_unavailable", "platform_unsupported", "secret_dir_missing",
    "database_name_missing", "poll_interval_out_of_range", "backoff_cap_out_of_range",
    "max_db_failures_out_of_range", "lease_seconds_out_of_range", "batch_out_of_range", "max_jobs_out_of_range",
    "consumer_failed", "consumer_in_use", "consumer_not_durable", "consumer_record_invalid", "consumer_write_uncertain",
    "consumer_file_missing", "consumer_file_unreadable", "credential_dir_not_exclusive", "credential_file_refused",
    "credentials_not_separated", "database_identity_refused", "database_identity_wrong_user",
    "database_identity_superuser",
    "database_identity_bypasses_rls", "database_identity_not_read_only", "database_tls_refused",
    "development_mode_remote_refused", "grants_missing", "migration_credential_present",
    "migration_credential_readable", "password_empty", "password_unreadable", "port_invalid", "root_refused",
    "runtime_configuration_invalid", "secret_dir_unreadable", "security_mode_invalid", "tenant_invalid",
    "tenant_missing", "tls_configuration_invalid", "unsupported_platform_refused", "worker_id_invalid"})
CONSUMER_REASONS = frozenset({"consumer_failed", "consumer_in_use", "consumer_not_durable", "consumer_record_invalid",
                              "consumer_write_uncertain"})
SHUTDOWN_REASONS = frozenset({"requested", "sigterm", "sigint"})

_ROLE_STARTED = {"role": "code", "pid": "int", "poll_interval": "number", "worker_id": "code", "tenants": "refs",
                 "lease_seconds": "int", "adapter_entry": "code", "unsupported_platform": "bool", "batch": "int",
                 "host": "code", "port": "int", "security_mode": "code"}
# CA-MS-04 P6: the registered events and the kind of each field they may carry. Nothing else is logged.
EVENT_SCHEMAS = {
    "span_end": {"span": "code", "status": "code", "duration_ms": "int", "job_type": "code", "attempt": "int"},
    "job_processed": {"job_id": "uuid", "outcome": "code", "error": "code", "tenant_ref": "ref"},
    "adapter_run": {"adapter": "code", "outcome": "code", "failure": "code", "rejection_code": "code",
                    "exit_code": "int", "duration_ms": "int", "stdout_bytes": "int", "stderr_bytes": "int",
                    "resources": "int", "gaps": "int"},
    "api_request": {"method": "method", "route": "code", "status": "int", "duration_ms": "number", "error": "code"},
    "collector_session": {"mode": "code", "duration_ms": "int", "collections": "int", "batches": "int",
                          "partial_batches": "int", "failed_batches": "int", "gap_categories": "counts"},
    "shutdown_requested": {"reason": SHUTDOWN_REASONS},
    "database_error": {"sqlstate": "sqlstate", "role": "code"},
    "database_unavailable": {"sqlstate": "sqlstate", "failures": "int", "role": "code"},
    "consumer_incomplete_record_quarantined": {"count": "int"},
    "consumer_error": {"reason": CONSUMER_REASONS},
    "consumer_summary": {"applied": "int", "duplicates": "int"},
    "role_started": _ROLE_STARTED,
    "role_stopped": {"role": "code", "exit_code": "int", "work_done": "int", "shutdown_requested": "bool",
                     "duration_ms": "int"},
    "configuration_error": {"role": "code", "reason": CONFIGURATION_REASONS},
    "interrupted": {"role": "code"},
    "audit_appended": {"audit_event": "code", "seq": "int", "tenant_ref": "ref"},
    "isolation_check": {"mechanism": "code", "available": "bool", "detail": "code"},
}


def allowlisted(event, fields, count=None):
    """``fields`` (already redacted) reduced to the event's schema. ``count(name)`` receives every drop."""
    schema = EVENT_SCHEMAS.get(event)
    out = {}
    if schema is None:
        if fields and count:
            count("log_events_unregistered_total")
        return out
    for key, value in fields.items():
        kind = schema.get(key)
        if kind is None:
            if count:
                count("log_fields_dropped_total")
            continue
        if _valid(kind, value):
            out[key] = value
        else:
            out[key] = INVALID
            if count:
                count("log_values_rejected_total")
    return out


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
        self._series = {}

    @staticmethod
    def _key(name, labels):
        return (name, tuple(sorted((str(k), _label_value(v)) for k, v in (labels or {}).items())))

    def _admit(self, store, key):
        """True if ``key`` may be stored; caller holds the lock. Bounds the label sets of each metric."""
        if key in store:
            return True
        name = key[0]
        if self._series.get(name, 0) >= MAX_SERIES_PER_METRIC:
            drop = (SERIES_DROPPED, (("metric", _label_value(name)),))
            self._counters[drop] = self._counters.get(drop, 0) + 1
            return False
        self._series[name] = self._series.get(name, 0) + 1
        return True

    def inc(self, name, labels=None, amount=1):
        key = self._key(name, labels)
        with self._lock:
            if self._admit(self._counters, key):
                self._counters[key] = self._counters.get(key, 0) + amount

    def set(self, name, value, labels=None):
        key = self._key(name, labels)
        with self._lock:
            if self._admit(self._gauges, key):
                self._gauges[key] = value

    def observe(self, name, value_ms, labels=None):
        key = self._key(name, labels)
        with self._lock:
            if not self._admit(self._histograms, key):
                return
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
            name = record["event"]
            count = lambda metric: self.metrics.inc(metric, {"event": name})  # noqa: E731
            for key, value in allowlisted(name, redact(fields), count).items():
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

    def api_request(self, method, route, status, duration_ms, error=None, request_id=None):
        """One answered API request. ``route`` is the transport's fixed template; ``error`` a fixed category."""
        try:
            method = method if method in HTTP_METHODS else "other"
            status_class = f"{int(status) // 100}xx" if 100 <= int(status) <= 599 else "other"
            self.metrics.inc("api_requests_total", {"method": method, "route": route, "status_class": status_class})
            self.metrics.observe("api_request_duration_ms", duration_ms, {"route": route})
            if error is not None:
                self.metrics.inc("api_errors_total", {"route": route, "error": error})
            with self.correlate(request_id or "-"):
                self.log("info" if int(status) < 500 else "warning", "api_request", method=method, route=route,
                         status=int(status), duration_ms=duration_ms, error=error)
        except Exception:  # noqa: BLE001
            self._failed()

    def collector_request(self, operation, status, duration_ms, failure=None):
        """One collector request to the Kubernetes API (``operation`` and ``failure`` are fixed categories)."""
        try:
            status_class = f"{int(status) // 100}xx" if isinstance(status, int) and 100 <= status <= 599 else "none"
            self.metrics.inc("collector_requests_total", {"operation": operation, "status_class": status_class})
            self.metrics.observe("collector_request_duration_ms", duration_ms, {"operation": operation})
            if failure is not None:
                self.metrics.inc("collector_request_failures_total", {"operation": operation, "failure": failure})
        except Exception:  # noqa: BLE001
            self._failed()

    def collector_session(self, mode, duration_ms, collections=(), batches=(), restarts=None, reconnects=None,
                          relists=None, withheld=None, session_ref=None):
        """One collection session. ``collections``: (resource, outcome, error) categories; ``batches``: (outcome,
        reason) of every converted acquisition batch; ``withheld``: {code: count} of withheld or dropped items."""
        try:
            self.metrics.inc("collector_sessions_total", {"mode": mode})
            self.metrics.observe("collector_session_duration_ms", duration_ms, {"mode": mode})
            for resource, outcome, error in collections:
                self.metrics.inc("collector_collections_total", {"resource": resource, "outcome": outcome,
                                                                 "error": error or "none"})
            partial = failed = 0
            gap_counts = {}
            for outcome, reason in batches:
                self.metrics.inc("collector_batches_total", {"outcome": outcome})
                if outcome in ("partial", "failed", "denied"):
                    partial += outcome == "partial"
                    failed += outcome != "partial"
                    gap_counts[reason or "unspecified"] = gap_counts.get(reason or "unspecified", 0) + 1
                    self.metrics.inc("collector_gaps_total", {"outcome": outcome, "reason": reason or "unspecified"})
            for name, value in (("collector_restarts_total", restarts), ("collector_reconnects_total", reconnects),
                                ("collector_relists_total", relists)):
                if value:
                    self.metrics.inc(name, {"mode": mode}, int(value))
            for code, count in sorted((withheld or {}).items()):
                if count:
                    self.metrics.inc("collector_withheld_total", {"code": code}, int(count))
            with self.correlate(session_ref or "-"):
                self.log("info", "collector_session", mode=mode, duration_ms=duration_ms,
                         collections=len(collections), batches=len(batches), partial_batches=partial,
                         failed_batches=failed, gap_categories=dict(sorted(gap_counts.items())))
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
