"""G13: one open watch stream, read by the collector and by the adapter from the same scripted lines. Offline.

Extends the CA5-GPT-005 parity suite (lists only) to watch-line framing and event application. The collector
(``collector.watch._Resource._consume``) records facts for recording 0.4 to 0.8; the adapter
(``k8s_adapter.continuity.Acquirer._watch_once``) applies events to its stream state. Both now share the
watch-event envelope (``contracts/k8s_acquisition.py``); framing (line bounds, transport behaviour) and event
application remain each side's own. ``ParityTests`` pins where they reach the same result;
``DesignDifferenceTests`` pins the pre-existing, documented differences of event application (the collector
orders decimal resourceVersions under the F3 rule; the adapter treats resourceVersions as opaque and
de-duplicates redelivered events). Synthetic data only.
"""

import json
import unittest

import ca_ms05_support as T
from cloud_autopsy.collector import watch as WT
from cloud_autopsy.worker.adapters.k8s_adapter import continuity as AC
from cloud_autopsy.worker.adapters.k8s_adapter import requests as RQ

LINE_LIMIT = 1024


def pod(uid, rv):
    base = json.loads(json.dumps(T.team()[T.POD][0]))
    base["metadata"].update(uid=uid, resourceVersion=rv, name="p-" + uid)
    return base


def line(kind, obj):
    return json.dumps({"type": kind, "object": obj}, sort_keys=True).encode() + b"\n"


class _CollectorStream:
    def __init__(self, lines):
        self.lines, self.closed = list(lines), False

    def readline(self, limit):          # as http.client: at most ``limit`` bytes, b"" at the end
        if not self.lines:
            return b""
        data = self.lines.pop(0)
        if len(data) > limit:
            self.lines.insert(0, data[limit:])
            return data[:limit]
        return data

    def close(self):
        self.closed = True


class _AdapterResponse:
    status, headers = 200, {}

    def __init__(self, lines):
        self.lines, self.closed = list(lines), False

    def next_line(self, max_bytes):     # as the agent's transport: a line over the bound fails the read
        if not self.lines:
            return None
        data = self.lines.pop(0)
        if len(data.rstrip(b"\n")) > max_bytes:
            raise AC.TransportFailure("too_long")
        return data

    def close(self):
        self.closed = True


class _AdapterTransport:
    def __init__(self, lines):
        self.response = _AdapterResponse(lines)

    def watch(self, _path):
        return self.response


def run_collector(lines):
    shared = WT._Shared(WT.WatchConfig(max_line_bytes=LINE_LIMIT))
    clock = WT.SessionClock(wall_ns=lambda: 0, monotonic_ns=lambda: 0)
    res = WT._Resource("pods", shared, None, "team-a", clock)
    res.segment, res.last_rv, res.segment_open = 1, "1000", True
    stream = _CollectorStream(lines)
    outcome = res._consume(stream)
    ends = [e["code"] for e in res.entries if e["type"] == "end"]
    events = [(e["event"], e["object"]["metadata"]["uid"]) for e in res.entries if e["type"] == "event"]
    return outcome, ends, events, res.last_rv, stream.closed


def run_adapter(lines):
    j = T.job([T.POD], mode="watch", window=1000)
    clock = T.F.FakeClock()
    transport = _AdapterTransport(lines)
    acq = AC.Acquirer(transport, RQ.Authorizer(j.document), AC.Limits(max_line_bytes=LINE_LIMIT), clock,
                      clock.sleep, clock() + 60_000)
    stream = AC.Stream(T.POD, "team-a")
    outcome, last_rv = acq._watch_once(T.S.SPECS[T.POD], stream, "/unused", "1000", set(), {})
    changes = [(c["change"], c["native"]["metadata"]["uid"]) for c in stream.changes]
    return outcome, stream.gaps, changes, last_rv, transport.response.closed


A, B = pod("uid-a", "1001"), pod("uid-b", "1002")


class ParityTests(unittest.TestCase):
    def test_events_then_server_close_resume_from_the_last_delivered_rv(self):
        lines = [line("ADDED", A), line("ADDED", B)]
        self.assertEqual(run_collector(lines),
                         ("end_of_stream", [], [("ADDED", "uid-a"), ("ADDED", "uid-b")], "1002", True))
        self.assertEqual(run_adapter(lines), ("resume", [], [("added", "uid-a"), ("added", "uid-b")], "1002", True))

    def test_bookmark_advances_the_resume_point_without_an_event(self):
        lines = [line("BOOKMARK", {"metadata": {"resourceVersion": "1005"}})]
        self.assertEqual(run_collector(lines), ("end_of_stream", [], [], "1005", True))
        self.assertEqual(run_adapter(lines), ("resume", [], [], "1005", True))

    def test_error_410_mid_stream_relists(self):
        lines = [line("ADDED", A), line("ERROR", {"code": 410}), line("ADDED", B)]
        self.assertEqual(run_collector(lines), ("relist", [], [("ADDED", "uid-a")], "1001", True))
        self.assertEqual(run_adapter(lines), ("relist", [], [("added", "uid-a")], "1001", True))

    def test_error_403_mid_stream_ends_denied(self):
        lines = [line("ADDED", A), line("ERROR", {"code": 403})]
        self.assertEqual(run_collector(lines), ("done", ["denied"], [("ADDED", "uid-a")], "1001", True))
        self.assertEqual(run_adapter(lines), ("end", ["permission_denied"], [("added", "uid-a")], "1001", True))

    def test_truncated_last_line_fails_closed(self):
        lines = [line("ADDED", A), line("ADDED", B)[:40]]   # the connection dropped mid-line
        self.assertEqual(run_collector(lines), ("done", ["invalid_line"], [("ADDED", "uid-a")], "1001", True))
        self.assertEqual(run_adapter(lines), ("end", ["invalid_response"], [("added", "uid-a")], "1001", True))

    def test_line_over_the_bound_ends_the_stream(self):
        big = pod("uid-c", "1003")
        big["metadata"]["name"] = "n" * 2000
        lines = [line("ADDED", A), line("ADDED", big)]
        self.assertEqual(run_collector(lines), ("done", ["line_too_large"], [("ADDED", "uid-a")], "1001", True))
        self.assertEqual(run_adapter(lines), ("end", ["limit_reached"], [("added", "uid-a")], "1001", True))

    def test_malformed_envelope_ends_the_stream(self):
        lines = [line("ADDED", A), json.dumps({"type": "ADDED", "object": []}).encode() + b"\n"]
        self.assertEqual(run_collector(lines), ("done", ["invalid_line"], [("ADDED", "uid-a")], "1001", True))
        self.assertEqual(run_adapter(lines), ("end", ["invalid_response"], [("added", "uid-a")], "1001", True))


class DesignDifferenceTests(unittest.TestCase):
    """Pre-existing, documented differences of event application; pinned, not endorsed (G13 record)."""

    def test_resource_version_regression(self):
        lines = [line("ADDED", pod("uid-a", "999"))]
        self.assertEqual(run_collector(lines), ("done", ["rv_regression"], [], "1000", True))  # F3 decimal order
        self.assertEqual(run_adapter(lines), ("resume", [], [("added", "uid-a")], "999", True))  # opaque RVs

    def test_redelivered_event(self):
        lines = [line("ADDED", A), line("ADDED", A)]
        self.assertEqual(run_collector(lines), ("done", ["rv_regression"], [("ADDED", "uid-a")], "1001", True))
        self.assertEqual(run_adapter(lines), ("resume", [], [("added", "uid-a")], "1001", True))  # dropped, counted


if __name__ == "__main__":
    unittest.main()
