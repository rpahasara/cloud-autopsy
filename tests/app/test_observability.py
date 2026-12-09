"""CA-MS-03 FND-011: structured logs, trace context, metrics, redaction and failure isolation (offline).

Credential-shaped test values are assembled at run time so the repository secret scanner never sees a
credential-shaped literal in this file. All values are synthetic.
"""

import json
import re
import sys
import threading
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
if str(REPO / "src") not in sys.path:
    sys.path.insert(0, str(REPO / "src"))

from cloud_autopsy.core import identity as I  # noqa: E402
from cloud_autopsy.core import observability as O  # noqa: E402
from cloud_autopsy.core import protocol as P  # noqa: E402
from cloud_autopsy.core import registry as R  # noqa: E402
from cloud_autopsy.worker import runtime as RT  # noqa: E402

VECTORS = REPO / "src" / "cloud_autopsy" / "core" / "vectors"
# The runtime supports POSIX only; these tests also run on a Windows development machine, by explicit opt-in.
DEV = {"allow_unsupported_platform": True}
TENANT = "11111111-1111-4111-8111-111111111111"
# Synthetic credential-shaped values, built at run time.
PLANTED = {
    "aws": "AKIA" + "SYNTHETICEXAMPLE",
    "github": "ghp" + "_" + "S" * 36,
    "bearer": "Bearer " + "synthetic.token.value",
    "jwt": "eyJ" + "a" * 12 + ".eyJ" + "b" * 12 + "." + "c" * 12,
    "pem": "-----BEGIN " + "PRIVATE KEY-----",
    "url": "postgres://ca_user:" + "hunter2" + "@db.invalid/ca",
    "anthropic": "sk-" + "ant-" + "x" * 40,
}
SCANNER = re.compile("|".join(re.escape(v) for v in PLANTED.values()) + "|" + re.escape(TENANT) + "|hunter2")


def scan(lines):
    """The log scanner: every line that leaks a planted secret, the raw tenant ID or a native payload value."""
    return [line for line in lines if SCANNER.search(line) or "pod-default-0001" in line or "64Mi" in line]


class RedactionTests(unittest.TestCase):
    def test_credential_keys_and_values_are_redacted(self):
        out = O.redact({"password": "x", "api_key": "x", "Authorization": "x", "db_dsn": "x", "note": PLANTED["aws"],
                        "nested": {"token": "x", "list": [PLANTED["github"], PLANTED["jwt"], "plain"]},
                        "header": PLANTED["bearer"], "pem": PLANTED["pem"], "url": PLANTED["url"]})
        self.assertEqual(out["password"], O.REDACTED)
        self.assertEqual(out["api_key"], O.REDACTED)
        self.assertEqual(out["Authorization"], O.REDACTED)
        self.assertEqual(out["db_dsn"], O.REDACTED)
        self.assertEqual(out["note"], O.REDACTED)
        self.assertEqual(out["nested"]["token"], O.REDACTED)
        self.assertEqual(out["nested"]["list"], [O.REDACTED, O.REDACTED, "plain"])
        for key in ("header", "pem", "url"):
            self.assertEqual(out[key], O.REDACTED)

    def test_payloads_are_omitted_and_tenants_are_opaque(self):
        out = O.redact({"native": {"spec": "x"}, "payload": "x", "stdout": "x", "env": ["A"], "tenant_id": TENANT,
                        "count": 3})
        self.assertEqual({k: out[k] for k in ("native", "payload", "stdout", "env")}, {k: O.OMITTED for k in
                                                                                      ("native", "payload", "stdout", "env")})
        self.assertNotIn("tenant_id", out)
        self.assertEqual(out["tenant_ref"], O.tenant_ref(TENANT))
        self.assertNotIn(TENANT, json.dumps(out))
        self.assertEqual(out["count"], 3)

    def test_bounds_and_unusual_values(self):
        out = O.redact({"long": "x" * 1000, "deep": {"a": {"b": {"c": {"d": {"e": 1}}}}}, "obj": object(),
                        "nan": float("nan"), "many": list(range(100)), "bytes": b"raw"})
        self.assertLessEqual(len(out["long"]), O.MAX_STRING + 20)
        self.assertEqual(out["deep"]["a"]["b"]["c"], O.OMITTED)
        self.assertEqual(out["obj"], "<object>")
        self.assertIsNone(out["nan"])
        self.assertEqual(len(out["many"]), O.MAX_ITEMS + 1)
        self.assertEqual(out["bytes"], "<bytes>")
        json.dumps(out)


class LoggingAndTraceTests(unittest.TestCase):
    def test_lines_are_json_with_trace_and_correlation(self):
        lines = []
        obs = O.Observer(lines.append, level="debug", clock=lambda: 1.5)
        with obs.correlate("job-1"):
            with obs.span("outer"):
                obs.log("info", "inner_event", count=2)
        records = [json.loads(line) for line in lines]
        inner, end = records
        self.assertEqual(inner["event"], "inner_event")
        self.assertEqual(inner["correlation_id"], "job-1")
        self.assertEqual(inner["ts"], 1500)
        self.assertEqual(len(inner["trace_id"]), 32)
        self.assertEqual(end["event"], "span_end")
        self.assertEqual((end["trace_id"], end["span_id"]), (inner["trace_id"], inner["span_id"]))
        self.assertEqual(end["status"], "ok")
        obs.log("info", "outside")
        self.assertIsNone(json.loads(lines[-1])["correlation_id"])

    def test_span_records_errors_and_reraises(self):
        obs = O.Observer(lambda _: None)
        with self.assertRaises(KeyError):
            with obs.span("failing"):
                raise KeyError("synthetic")
        hist = obs.metrics.snapshot()["histograms"]
        self.assertEqual([(h["name"], h["labels"]["status"], h["count"]) for h in hist],
                         [("span_duration_ms", "error", 1)])

    def test_level_filter(self):
        lines = []
        obs = O.Observer(lines.append, level="warning")
        obs.log("info", "quiet")
        obs.log("error", "loud")
        self.assertEqual([json.loads(line)["event"] for line in lines], ["loud"])


class MetricsTests(unittest.TestCase):
    def test_counters_gauges_histograms_and_label_sanitization(self):
        m = O.Metrics()
        m.inc("c", {"k": "A B"})
        m.inc("c", {"k": "a b"}, 2)
        m.set("g", 7, {"state": "queued"})
        for v in (1, 30, 100000):
            m.observe("h", v)
        self.assertEqual(m.value("c", {"k": "a_b"}), 3)
        self.assertEqual(m.value("g", {"state": "queued"}), 7)
        h = m.snapshot()["histograms"][0]
        self.assertEqual((h["count"], h["sum"], h["buckets"][0], h["buckets"][-1]), (3, 100031, 1, 1))
        m.inc("leak", {"value": PLANTED["github"]})
        self.assertNotIn(PLANTED["github"], json.dumps(m.snapshot()))

    def test_metrics_are_thread_safe(self):
        m = O.Metrics()
        threads = [threading.Thread(target=lambda: [m.inc("n") for _ in range(2000)]) for _ in range(8)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(m.value("n"), 16000)


class AdapterTelemetryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.reg = R.load((VECTORS / "ca-resource-registry-0.1-synthetic.json").read_bytes())
        doc = json.loads((VECTORS / "synthetic-k8s-adapter-manifest.json").read_bytes().decode("utf-8"))
        cls.manifest = P.decode_manifest(doc, cls.reg)
        cls.binding = I.Binding(TENANT, "aaaaaaaa-0000-4000-8000-000000000001", "k8s", "kind-synthetic",
                                ("c0ffee00-0000-4000-8000-000000000001",), frozenset({"default"}))
        cls.rt = RT.AdapterRuntime(**DEV)

    def run_entry(self, name, **limits):
        job = P.authorize_job(self.manifest, self.reg, self.binding, "0b000000-0000-4000-8000-0000000000bb",
                              ("k8s.core.pod", "k8s.core.configMap"), ("k8s.list_pods", "k8s.list_configmaps"),
                              ("default",), limits={**self.manifest.limits, **limits})
        return self.rt.run(name, job, self.reg, self.binding)

    def test_adapter_outcomes_are_counted_and_logs_leak_nothing(self):
        lines = []
        obs = O.Observer(lines.append, level="debug")
        with obs.correlate("0b000000-0000-4000-8000-0000000000bb"):
            for name, limits in (("synthetic-k8s", {}), ("synthetic-fault-out-of-scope", {}),
                                 ("synthetic-fault-hang", {"max_runtime_ms": 1000})):
                obs.adapter_run(self.run_entry(name, **limits), "synthetic-k8s")
            obs.log("info", "planted", tenant_id=TENANT, password=PLANTED["url"], note=PLANTED["anthropic"],
                    detail={"authorization": PLANTED["bearer"], "text": PLANTED["jwt"]}, native={"data": "64Mi"})
        snap = obs.metrics.snapshot()
        runs = {c["labels"]["outcome"]: c["value"] for c in snap["counters"] if c["name"] == "adapter_runs_total"}
        self.assertEqual(runs, {"complete": 1, "rejected": 1, "timeout": 1})
        self.assertEqual(obs.metrics.value("adapter_timeouts_total", {"adapter": "synthetic-k8s"}), 1)
        self.assertEqual(len(lines), 4)
        self.assertEqual(scan(lines), [])

    def test_instrumentation_failure_never_changes_or_aborts_the_work(self):
        def broken_sink(_line):
            raise OSError("synthetic sink failure")

        obs = O.Observer(broken_sink)
        report = self.run_entry("synthetic-k8s")
        reference = self.run_entry("synthetic-k8s")
        self.assertIsNone(obs.adapter_run(report, "synthetic-k8s"))
        self.assertIsNone(obs.log("info", "x"))
        with obs.correlate("c"), obs.span("s"):
            pass
        self.assertGreaterEqual(obs.metrics.value("instrumentation_errors_total"), 3)
        self.assertEqual([r.identity for r in report.result.resources], [r.identity for r in reference.result.resources])

        def broken_metric(*_args, **_kwargs):
            raise RuntimeError("synthetic metrics failure")

        obs2 = O.Observer(lambda _: None)
        obs2.metrics.observe = broken_metric
        obs2.adapter_run(report, "synthetic-k8s")
        obs2.queue_stats(TENANT, {"depth": None})
        self.assertIsNone(obs2.guard(lambda: 1 / 0))
        self.assertGreaterEqual(obs2.metrics.value("instrumentation_errors_total"), 3)

    def test_queue_gauges_use_an_opaque_tenant_reference(self):
        obs = O.Observer()
        obs.queue_stats(TENANT, {"depth": {"queued": 2, "leased": 1, "succeeded": 0, "failed": 0},
                                 "oldest_job_age_seconds": 4.5, "expired_leases": 0})
        ref = O.tenant_ref(TENANT)
        self.assertEqual(obs.metrics.value("queue_depth", {"tenant": ref, "state": "queued"}), 2)
        self.assertEqual(obs.metrics.value("queue_oldest_job_age_seconds", {"tenant": ref}), 4.5)
        self.assertNotIn(TENANT, json.dumps(obs.metrics.snapshot()))


if __name__ == "__main__":
    unittest.main()
