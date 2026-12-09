"""CA-MS-03 P11 (FND-011): API request instrumentation, offline. Observational only.

Requests through the loopback transport with an ``Observer`` must give the same status, headers and bodies
as without one; signals carry fixed route templates, methods, status classes and error categories only;
no token, run ID, evidence ID, path or query reaches a metric label or a log line; request IDs are log
correlation IDs only and never sent to the client; a failing sink changes no response.
"""

import http.client
import json
import re
import socket
import threading
import unittest

import _api_support as A
from cloud_autopsy.api import transport as T
from cloud_autopsy.api.transport import LoopbackServer
from cloud_autopsy.core.observability import MAX_SERIES_PER_METRIC, Observer

SECRET = "s3cr3t-Value-In-The-Url-0123456789abcdefghijk"


def serve(service, observer):
    server = LoopbackServer(service, 0, quiet=True, observer=observer)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def request(port, method, path, token=None):
    con = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    con.request(method, path, headers=headers)
    response = con.getresponse()
    body = response.read()
    con.close()
    return response.status, [(k, v) for k, v in response.getheaders() if k != "Date"], body


def raw(port, data):
    with socket.create_connection(("127.0.0.1", port), timeout=10) as s:
        s.sendall(data)
        chunks = []
        while True:
            chunk = s.recv(65536)
            if not chunk:
                break
            chunks.append(chunk)
    return b"".join(chunks)


class ApiObservabilityTests(unittest.TestCase):
    def exchange(self, observer):
        service, tokens, _ = A.service()
        server = serve(service, observer)
        run = A.RUNS["config-cause"]
        try:
            answers = [request(server.port, "GET", "/healthz"),
                       request(server.port, "GET", f"/v1/runs/{run}/result", tokens["all"]),
                       request(server.port, "GET", f"/v1/runs/{run}/result", SECRET),
                       request(server.port, "GET", f"/v1/runs/{A.UNKNOWN}/result", tokens["one"]),
                       request(server.port, "GET", f"/v1/runs/{run}/result?token={SECRET}", tokens["all"]),
                       request(server.port, "POST", f"/v1/runs/{run}/{SECRET}", tokens["all"]),
                       request(server.port, "GET", f"/{SECRET}")]
            malformed = raw(server.port, f"GET /{SECRET} HTTP/1.1 extra\r\n\r\n".encode())
        finally:
            server.shutdown()
            server.server_close()
        return answers, malformed

    def test_responses_are_identical_with_and_without_instrumentation(self):
        plain, plain_raw = self.exchange(None)
        observed, observed_raw = self.exchange(Observer(sink=[].append))
        self.assertEqual(plain, observed)
        strip = lambda b: re.sub(rb"Date: [^\r]*\r\n", b"", b)  # noqa: E731
        self.assertEqual(strip(plain_raw), strip(observed_raw))
        for _, headers, _ in observed:
            self.assertNotIn("x-request-id", {k.lower() for k, _ in headers})

    def test_signals_use_fixed_labels_and_never_carry_tokens_ids_or_paths(self):
        lines = []
        observer = Observer(sink=lines.append)
        answers, _ = self.exchange(observer)
        self.assertEqual([a[0] for a in answers], [200, 200, 401, 403, 400, 405, 404])
        m = observer.metrics
        route = "/v1/runs/{run_id}/result"
        self.assertEqual(m.value("api_requests_total", {"method": "GET", "route": "/healthz", "status_class": "2xx"}), 1)
        self.assertEqual(m.value("api_requests_total", {"method": "GET", "route": route, "status_class": "2xx"}), 1)
        self.assertEqual(m.value("api_requests_total", {"method": "GET", "route": route, "status_class": "4xx"}), 2)
        self.assertEqual(m.value("api_errors_total", {"route": route, "error": "invalid_token"}), 1)
        self.assertEqual(m.value("api_errors_total", {"route": route, "error": "run_not_authorized"}), 1)
        self.assertEqual(m.value("api_errors_total", {"route": "<rejected>", "error": "invalid_path"}), 1)
        self.assertEqual(m.value("api_errors_total", {"route": "<rejected>", "error": "method_not_allowed"}), 1)
        self.assertEqual(m.value("api_errors_total", {"route": "<rejected>", "error": "http_400"}), 1)
        histograms = {h["labels"]["route"]: h["count"] for h in m.snapshot()["histograms"]
                      if h["name"] == "api_request_duration_ms"}
        self.assertEqual(histograms[route], 3)
        text = "\n".join(lines) + json.dumps(m.snapshot())
        for value in (SECRET, A.RUNS["config-cause"], A.UNKNOWN, "Bearer", "token="):
            self.assertNotIn(value, text)
        records = [json.loads(line) for line in lines if json.loads(line)["event"] == "api_request"]
        self.assertEqual(len(records), 8)
        ids = [r["correlation_id"] for r in records]
        self.assertTrue(all(re.fullmatch(r"[0-9a-f]{16}", i) for i in ids))
        self.assertEqual(len(set(ids)), len(ids))  # one ID per request, in logs only
        routes = {r["route"] for r in records}
        self.assertTrue(routes <= {"/healthz", route, "<rejected>"})

    def test_a_failing_sink_changes_no_response(self):
        def broken(line):
            raise OSError("disk full")
        plain, _ = self.exchange(None)
        observer = Observer(sink=broken)
        observed, _ = self.exchange(observer)
        self.assertEqual(plain, observed)
        self.assertGreater(observer.metrics.value("instrumentation_errors_total"), 0)

    def test_error_categories_match_the_service_codes(self):
        source = (A.REPO / "src" / "cloud_autopsy" / "api" / "service.py").read_text(encoding="utf-8")
        codes = set(re.findall(r'_error\(\d+, "([a-z_]+)"', source)) | set(
            re.findall(r'\{"error": "([a-z_]+)"', source))
        self.assertTrue(codes)
        self.assertEqual(codes - T.ERROR_CODES, set())
        self.assertEqual(T._error_category(404, b'{"error":"' + SECRET.encode() + b'"}'), "other")
        self.assertEqual(T._error_category(400, b"not json"), "other")
        self.assertIsNone(T._error_category(200, b"{}"))

    def test_metric_series_are_bounded(self):
        observer = Observer()
        for n in range(MAX_SERIES_PER_METRIC + 50):
            observer.metrics.inc("api_requests_total", {"route": f"r{n}"})
        series = [s for s in observer.metrics.snapshot()["counters"] if s["name"] == "api_requests_total"]
        self.assertEqual(len(series), MAX_SERIES_PER_METRIC)
        self.assertEqual(observer.metrics.value("metrics_series_dropped_total", {"metric": "api_requests_total"}), 50)


if __name__ == "__main__":
    unittest.main()
