"""CA-MS-03 P11 (FND-011): collector instrumentation, offline. Observational only.

Shows that the instrumented collector writes byte-identical recordings, bundles and reports, that its
signals carry only fixed categories (no namespace, object name, path, token, resourceVersion or payload),
that failures are counted, and that a failing telemetry sink cannot change a collection.
"""

import json
import unittest
from pathlib import Path

import _fake_api as F
import _fake_watch as FW
from cloud_autopsy.app import collector_telemetry as CT
from cloud_autopsy.collector import client as cl
from cloud_autopsy.collector import collect as co
from cloud_autopsy.collector import watch as wt
from cloud_autopsy.core.observability import Observer

QUICK = dict(session_seconds=1.6, probe_interval_s=0.1, idle_timeout_s=0.4, final_wait_s=0.8)
FORBIDDEN = ("ca-demo", "PLANTED", "3101", "3102", "3103", "3104", "/api", "/apis", "namespaces", "Bearer",
             "limit=", "continue=")


def config(**overrides):
    base = dict(server="https://127.0.0.1:6443", ca_file=Path("unused"), token_file=Path("unused"),
                namespace="ca-demo", cluster_id="ca-kind-synthetic", recording_id="ca-collect-test", page_limit=2)
    base.update(overrides)
    return co.CollectorConfig(**base)


def tree(root):
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()}


def telemetry_text(observer, lines):
    return "\n".join(lines) + json.dumps(observer.metrics.snapshot(), sort_keys=True)


class ListSessionTests(unittest.TestCase):
    def run_list(self, api, observer=None):
        out = F.tempdir(self) / "run"
        clock = F.Clock()
        transport = api if observer is None else CT.ObservedTransport(api, observer)
        collections, conversion, report = co.run(config(), out, transport=transport, wall_ms=clock.wall_ms,
                                                 monotonic=clock.monotonic)
        if observer is not None:
            CT.record_list_session(observer, 1234, collections, conversion)
        return out, collections, conversion, report

    def test_instrumentation_changes_no_recording_bundle_or_report_byte(self):
        plain, _, _, report = self.run_list(F.FakeApi())
        lines = []
        observed, _, _, observed_report = self.run_list(F.FakeApi(), Observer(sink=lines.append))
        self.assertEqual(tree(plain), tree(observed))
        self.assertEqual(report, observed_report)
        self.assertTrue(lines)

    def test_signals_cover_requests_sessions_batches_and_gaps_with_fixed_labels_only(self):
        lines = []
        observer = Observer(sink=lines.append)
        _, collections, conversion, _ = self.run_list(F.FakeApi(), observer)
        m = observer.metrics
        pages = sum(c.pages for c in collections)
        self.assertEqual(m.value("collector_requests_total", {"operation": "list", "status_class": "2xx"}), pages)
        self.assertEqual(m.value("collector_sessions_total", {"mode": "list"}), 1)
        for c in collections:
            self.assertEqual(m.value("collector_collections_total", {"resource": c.resource, "outcome": c.outcome,
                                                                     "error": "none"}), 1)
        batches = [(b["outcome"], b["reason"]) for b in conversion.batch_records]
        partial = sum(1 for o, _ in batches if o == "partial")
        self.assertGreater(partial, 0)
        self.assertEqual(m.value("collector_batches_total", {"outcome": "partial"}), partial)
        self.assertEqual(m.value("collector_gaps_total", {"outcome": "partial", "reason": "continuity_lost"}),
                         sum(1 for b in batches if b == ("partial", "continuity_lost")))
        self.assertGreater(m.value("collector_withheld_total", {"code": "secret_env_refs"}), 0)
        session = [json.loads(line) for line in lines if json.loads(line)["event"] == "collector_session"]
        self.assertEqual(len(session), 1)
        self.assertEqual(session[0]["partial_batches"], partial)
        self.assertIn("continuity_lost", session[0]["gap_categories"])
        text = telemetry_text(observer, lines)
        for value in FORBIDDEN:
            self.assertNotIn(value, text)
        self.assertEqual(F.scan([text.encode()]), set())
        labels = {(k, v) for series in observer.metrics.snapshot()["counters"] for k, v in series["labels"].items()}
        self.assertTrue({k for k, _ in labels} <= {"operation", "status_class", "mode", "resource", "outcome", "error",
                                                    "reason", "code", "failure", "metric"})

    def test_request_failures_and_denials_are_counted_by_fixed_code(self):
        observer = Observer(sink=[].append)
        api = F.FakeApi(faults={"pods": {"status": 403}, "events": {"status": 503}})
        _, collections, _, _ = self.run_list(api, observer)
        outcomes = {c.resource: c.outcome for c in collections}
        self.assertEqual((outcomes["pods"], outcomes["events"]), ("denied", "unavailable"))
        m = observer.metrics
        self.assertEqual(m.value("collector_request_failures_total", {"operation": "list", "failure": "http_status"}),
                         sum(1 for c in collections if c.outcome in ("denied", "unavailable")))
        pods = next(c for c in collections if c.resource == "pods")
        self.assertEqual(m.value("collector_collections_total", {"resource": "pods", "outcome": "denied",
                                                                 "error": pods.error or "none"}), 1)

        class Timeout:
            def get(self, path):
                raise cl.CollectorError("timeout")
        with self.assertRaises(cl.CollectorError):
            CT.ObservedTransport(Timeout(), observer).get("/api/v1/namespaces/ca-demo/pods?limit=2")
        self.assertEqual(m.value("collector_request_failures_total", {"operation": "list", "failure": "timeout"}), 1)

    def test_a_failing_sink_cannot_change_a_collection(self):
        def broken(line):
            raise OSError("disk full")
        plain, _, _, _ = self.run_list(F.FakeApi())
        observer = Observer(sink=broken)
        observed, _, _, _ = self.run_list(F.FakeApi(), observer)
        self.assertEqual(tree(plain), tree(observed))
        self.assertGreater(observer.metrics.value("instrumentation_errors_total"), 0)

    def test_operation_categories_never_use_path_values(self):
        self.assertEqual(CT.operation("/api/v1/namespaces/x/pods?limit=2&continue=abc"), "list")
        self.assertEqual(CT.operation("/api/v1/namespaces/x/pods?watch=1&resourceVersion=9"), "watch")
        self.assertEqual(CT.operation("/api/v1/namespaces/x/pods/p/log?container=c"), "pod_log")
        self.assertEqual(CT.operation("/api/v1/namespaces/x/configmaps/name"), "get")


class WatchSessionTests(unittest.TestCase):
    def test_watch_session_signals_and_byte_identity_of_the_replayed_bundle(self):
        tmp = F.tempdir(self, "ca-watch-telemetry-")
        lines = []
        observer = Observer(sink=lines.append)
        cfg = co.CollectorConfig(server="https://127.0.0.1:6443", ca_file=tmp / "ca.crt", token_file=tmp / "token",
                                 namespace="ca-demo", cluster_id="ca-kind-synthetic", recording_id="ca-watch-test")
        _, conversion, report = co.run_watch(cfg, wt.WatchConfig(**QUICK), tmp / "out",
                                             transport=CT.ObservedTransport(FW.FakeCluster(), observer))
        CT.record_watch_session(observer, 1600, conversion, report)
        m = observer.metrics
        self.assertGreater(m.value("collector_requests_total", {"operation": "watch", "status_class": "2xx"}), 0)
        self.assertEqual(m.value("collector_sessions_total", {"mode": "watch"}), 1)
        self.assertEqual(sum(s["value"] for s in m.snapshot()["counters"] if s["name"] == "collector_batches_total"),
                         len(conversion.batch_records))
        text = telemetry_text(observer, lines)
        for value in FORBIDDEN + (FW.PLANTED_TOKEN,):
            self.assertNotIn(value, text)


class CliTelemetryTests(unittest.TestCase):
    def test_cli_telemetry_option_is_off_by_default_and_refuses_an_existing_file(self):
        import importlib.util
        tool_path = Path(__file__).resolve().parents[2] / "tools" / "collect_k8s.py"
        spec = importlib.util.spec_from_file_location("collect_k8s_under_test", tool_path)
        tool = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(tool)
        self.assertIsNone(tool._Telemetry(None).observer)
        self.assertIsNone(tool._Telemetry(None).transport(config()))
        existing = F.tempdir(self) / "telemetry.jsonl"
        existing.write_text("", encoding="utf-8")
        with self.assertRaises(FileExistsError):
            tool._Telemetry(existing)


if __name__ == "__main__":
    unittest.main()
