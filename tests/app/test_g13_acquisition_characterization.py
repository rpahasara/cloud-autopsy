"""G13: characterization of both list and watch-line implementations, pinned before the shared primitives.

Recorded on the G13 baseline (``main`` ``72193a6``) before any acquisition code changed. Every case answers the
legacy collector (``collector.client.collect_list`` / ``collector.watch._Resource._line``) and the CA-MS-05
adapter (``k8s_adapter.continuity.Acquirer.list_all`` / ``Acquirer._event``) from the same scripted input and
pins each side's complete observable result. The extraction of the shared primitives
(``contracts/k8s_list.py``) must leave every row unchanged; a row may change only through an explicitly
recorded correction (docs/platform/ca-ms-05/g13-shared-acquisition.md). Seven adapter rows changed that way, in
the commit that adopted the shared page-shape and continue-token rules in the adapter; each keeps its baseline
value in a comment (G13-F1, G13-F2). No collector row changed. Offline, synthetic data only.

The ten parity and divergence tests of ``test_ca_ms05_acquisition_parity`` stay as they are; this suite widens
the pinned surface to malformed pages, resourceVersion and continue-token edge cases, status codes, restart
limits and watch-line envelopes.
"""

import json
import unittest

import ca_ms05_support as T
import test_ca_ms05_acquisition_parity as P
from cloud_autopsy.collector import client as CC
from cloud_autopsy.collector import watch as WT
from cloud_autopsy.worker.adapters.k8s_adapter import continuity as AC
from cloud_autopsy.worker.adapters.k8s_adapter import requests as RQ

PODS = P.PODS
LIST = dict(P.POD_LIST)


def raw(doc):
    return 200, {}, json.dumps(doc).encode()


def page_meta(meta, items):
    return raw(dict(LIST, metadata=meta, items=items))


def collector(script, max_pages=20):
    api = P.ScriptedApi(list(script))
    r = CC.collect_list(P.CollectorSide(api), "pods", "team-a", page_limit=100, max_pages=max_pages, max_restarts=1,
                        wall_ms=lambda: 0, monotonic=lambda: 0.0)
    return (r.outcome, r.error, r.http_status, len(r.items), r.pages, r.restarts, r.collection_resource_version,
            r.remaining_item_count, api.paths)


def adapter(script, max_pages=20):
    try:
        reason, uids, paths = P.run_adapter(list(script), max_pages)
    except RQ.RequestRefused as exc:
        return ("raises", "RequestRefused", str(exc))
    except TypeError as exc:
        return ("raises", "TypeError", str(exc))
    return reason, len(uids), paths


N = None
# name: (script, collector result, adapter result)
LIST_CASES = {
    "410_on_first_page": (
        [P.status(410), P.page(PODS)],
        ("consistent", N, 200, 5, 1, 1, "1000", N, [N, N]),
        ("api_unavailable", 0, [N])),
    "410_twice_exhausts_restarts": (
        [P.page(PODS[:1], token="t1"), P.status(410), P.page(PODS[:1], token="t2"), P.status(410), P.page(PODS)],
        ("expired", "list_expired", 410, 0, 1, 1, N, N, [N, "t1", N, "t2"]),
        ("resource_version_expired", 0, [N, "t1", N, "t2"])),
    "rv_change_on_every_attempt": (
        [P.page(PODS[:1], token="t1"), P.page(PODS[1:], rv="2"), P.page(PODS[:1], rv="3", token="t2"),
         P.page(PODS[1:], rv="4"), P.page(PODS[:1], rv="5", token="t3"), P.page(PODS[1:], rv="6")],
        ("rv_changed", "collection_rv_changed", 200, 0, 1, 0, N, N, [N, "t1"]),
        ("resource_version_expired", 0, [N, "t1", N, "t2"])),
    "body_not_json": (
        [(200, {}, b"{nope")],
        ("invalid", "body_not_strict_json", 200, 0, 0, 0, N, N, [N]),
        ("invalid_response", 0, [N])),
    "body_not_an_object": (
        [(200, {}, b"[1]")],
        ("invalid", "list_shape_invalid", 200, 0, 0, 0, N, N, [N]),
        ("invalid_response", 0, [N])),
    "body_over_page_bound": (
        [(200, {}, b" " * 1_048_577)],
        ("invalid", "page_too_large", 200, 0, 0, 0, N, N, [N]),
        ("limit_reached", 0, [N])),
    "collection_rv_missing": (
        [page_meta({}, [])],
        ("invalid", "collection_rv_missing", 200, 0, 0, 0, N, N, [N]),
        ("invalid_response", 0, [N])),
    "collection_rv_with_space": (
        [page_meta({"resourceVersion": "1 2"}, [])],
        ("consistent", N, 200, 0, 1, 0, "1 2", N, [N]),
        ("invalid_response", 0, [N])),
    "collection_rv_200_chars": (
        [page_meta({"resourceVersion": "1" * 200}, [])],
        ("consistent", N, 200, 0, 1, 0, "1" * 200, N, [N]),
        ("invalid_response", 0, [N])),
    "items_not_a_list": (
        [page_meta({"resourceVersion": "1"}, {})],
        ("invalid", "list_shape_invalid", 200, 0, 0, 0, N, N, [N]),
        ("invalid_response", 0, [N])),
    "metadata_not_an_object": (
        [raw(dict(LIST, metadata=[], items=[]))],
        ("invalid", "list_shape_invalid", 200, 0, 0, 0, N, N, [N]),
        ("invalid_response", 0, [N])),
    "kind_missing": (
        [raw({"apiVersion": "v1", "metadata": {"resourceVersion": "1"}, "items": []})],
        ("invalid", "list_shape_invalid", 200, 0, 0, 0, N, N, [N]),
        ("invalid_response", 0, [N])),
    "api_version_mismatch": (
        [raw(dict(LIST, apiVersion="v2", metadata={"resourceVersion": "1"}, items=[]))],
        ("invalid", "list_shape_invalid", 200, 0, 0, 0, N, N, [N]),
        ("resource_type_unsupported", 0, [N])),
    "kind_mismatch_and_items_invalid": (
        [raw({"apiVersion": "v1", "kind": "X", "metadata": {"resourceVersion": "1"}, "items": {}})],
        ("invalid", "list_shape_invalid", 200, 0, 0, 0, N, N, [N]),
        ("resource_type_unsupported", 0, [N])),
    "item_without_uid": (
        [page_meta({"resourceVersion": "1"}, [{"metadata": {"name": "a", "namespace": "team-a"}}])],
        ("consistent", N, 200, 1, 1, 0, "1", N, [N]),
        ("invalid_response", 0, [N])),
    "two_items_without_uid": (
        [page_meta({"resourceVersion": "1"}, [{"metadata": {"name": "a", "namespace": "team-a"}},
                                              {"metadata": {"name": "b", "namespace": "team-a"}}])],
        ("consistent", N, 200, 2, 1, 0, "1", N, [N]),
        ("invalid_response", 0, [N])),
    "duplicate_uid_in_one_page": (
        [P.page(PODS[:1] + PODS[:1])],
        ("invalid", "item_duplicate", 200, 0, 1, 0, N, N, [N]),
        ("invalid_response", 0, [N])),
    "continue_empty_string_ends_the_list": (
        [page_meta({"resourceVersion": "1000", "continue": ""}, PODS)],
        ("consistent", N, 200, 5, 1, 0, "1000", N, [N]),
        (N, 5, [N])),
    "continue_with_space": (
        [P.page(PODS[:1], token="a b"), P.page(PODS[1:])],
        ("consistent", N, 200, 5, 2, 0, "1000", N, [N, "a b"]),
        ("invalid_response", 0, [N])),   # G13-F1; baseline: raised RequestRefused out of the adapter
    "continue_with_control_character": (
        [P.page(PODS[:1], token="a\nb"), P.page(PODS[1:])],
        ("invalid", "continue_token_invalid", 200, 0, 1, 0, N, N, [N]),
        ("invalid_response", 0, [N])),   # G13-F1; baseline: raised RequestRefused out of the adapter
    "continue_over_8192_chars": (
        [P.page(PODS[:1], token="t" * 8193), P.page(PODS[1:])],
        ("invalid", "continue_token_invalid", 200, 0, 1, 0, N, N, [N]),
        ("invalid_response", 0, [N])),   # G13-F1; baseline: raised RequestRefused out of the adapter
    "continue_number_zero": (
        [page_meta({"resourceVersion": "1000", "continue": 0}, PODS[:1]), P.page(PODS[1:])],
        ("invalid", "continue_token_invalid", 200, 0, 1, 0, N, N, [N]),
        ("invalid_response", 0, [N])),   # G13-F2; baseline: (None, 1, [None]), one of five items as a complete list
    "continue_number": (
        [page_meta({"resourceVersion": "1000", "continue": 5}, PODS[:1]), P.page(PODS[1:])],
        ("invalid", "continue_token_invalid", 200, 0, 1, 0, N, N, [N]),
        ("invalid_response", 0, [N])),   # G13-F1; baseline: raised RequestRefused out of the adapter
    "continue_list": (
        [page_meta({"resourceVersion": "1000", "continue": ["x"]}, PODS[:1]), P.page(PODS[1:])],
        ("invalid", "continue_token_invalid", 200, 0, 1, 0, N, N, [N]),
        ("invalid_response", 0, [N])),   # G13-F2; baseline: raised TypeError (unhashable token)
    "remaining_item_count_on_a_complete_list": (
        [page_meta({"resourceVersion": "1000", "continue": "t1", "remainingItemCount": 3}, PODS[:1]), P.page(PODS[1:])],
        ("consistent", N, 200, 5, 2, 0, "1000", N, [N, "t1"]),
        (N, 5, [N, "t1"])),
    "rv_change_on_a_page_whose_items_are_invalid": (
        [P.page(PODS[:1], token="t1"), page_meta({"resourceVersion": "2"}, {}), P.page(PODS[:1], rv="3", token="t2"),
         P.page(PODS[1:], rv="3")],
        ("invalid", "list_shape_invalid", 200, 0, 1, 0, N, N, [N, "t1"]),
        ("invalid_response", 0, [N, "t1"])),   # shared shape check first; baseline: restarted, (None, 5, ...)
    "remaining_item_count_on_a_truncated_list": (
        [page_meta({"resourceVersion": "1000", "continue": "t1", "remainingItemCount": 4}, PODS[:1])],
        ("truncated", N, 200, 1, 1, 0, "1000", 4, [N]),
        ("limit_reached", 0, [N])),
}
STATUS_CASES = {
    400: (("invalid", "http_400"), "invalid_response"),
    401: (("denied", "http_401"), "permission_denied"),
    403: (("denied", "http_403"), "permission_denied"),
    404: (("invalid", "http_404"), "resource_type_unsupported"),
    405: (("invalid", "http_405"), "invalid_response"),
    406: (("invalid", "http_406"), "invalid_response"),
    409: (("unavailable", "http_409"), "api_unavailable"),
    415: (("invalid", "http_415"), "invalid_response"),
    422: (("invalid", "http_422"), "invalid_response"),
    429: (("rate_limited", "http_429"), "api_unavailable"),   # adapter: Retry-After, then the script's 500
    500: (("unavailable", "http_500"), "api_unavailable"),
    503: (("unavailable", "http_503"), "api_unavailable"),
}


class ListCharacterization(unittest.TestCase):
    def test_list_cases(self):
        for name, (script, want_collector, want_adapter) in LIST_CASES.items():
            max_pages = 1 if name == "remaining_item_count_on_a_truncated_list" else 20
            with self.subTest(name):
                self.assertEqual(collector(script, max_pages), want_collector)
                self.assertEqual(adapter(script, max_pages), want_adapter)

    def test_uid_that_is_not_hashable(self):
        """G13-F3, corrected under the owner's G13 corrections GO: a list-valued UID is ``invalid`` /
        ``item_uid_invalid``. Baseline: ``TypeError`` raised out of ``collect_list``. The adapter row is unchanged:
        it refuses the item (``invalid_response``). Full coverage: ``tests/collector/test_g13_malformed_uid.py``."""
        script = [page_meta({"resourceVersion": "1"}, [{"metadata": {"name": "a", "namespace": "team-a",
                                                                     "uid": ["x"]}}])]
        self.assertEqual(collector(script)[:5], ("invalid", "item_uid_invalid", 200, 0, 1))
        self.assertEqual(adapter(script), ("invalid_response", 0, [N]))

    def test_first_page_status_codes(self):
        for code, ((outcome, error), reason) in STATUS_CASES.items():
            with self.subTest(code):
                self.assertEqual(collector([P.status(code)])[:3], (outcome, error, code))
                self.assertEqual(adapter([P.status(code)])[:2], (reason, 0))

    def test_failure_tables_for_every_status(self):
        """The collector's and the adapter's status tables, for every HTTP status code."""
        for code in range(100, 600):
            want_c = ("denied" if code in (401, 403) else "rate_limited" if code == 429 else
                      "invalid" if code in (400, 404, 405, 406, 415, 422) else "unavailable")
            want_a = ("permission_denied" if code in (401, 403) else "resource_type_unsupported" if code == 404 else
                      "throttled" if code == 429 else "invalid_response" if code in (400, 405, 406, 415, 422) else
                      "api_unavailable")
            self.assertEqual(CC._failure(code), want_c, code)
            self.assertEqual(AC._status_reason(code), want_a, code)


def collector_line(line):
    shared = WT._Shared(WT.WatchConfig())
    clock = WT.SessionClock(wall_ns=lambda: 0, monotonic_ns=lambda: 0)
    r = WT._Resource("pods", shared, None, "team-a", clock)
    r.segment, r.last_rv = 1, "1000"
    out = r._line(line, 0)
    return out, [(e["code"], e["http_status"]) for e in r.entries if e["type"] == "end"], \
        [e["type"] for e in r.entries], r.last_rv


def adapter_line(line):
    j = T.job([T.POD], mode="watch", window=1000)
    clock = T.F.FakeClock()
    acq = AC.Acquirer(None, RQ.Authorizer(j.document), AC.Limits(), clock, clock.sleep, clock() + 60_000)
    stream = AC.Stream(T.POD, "team-a")
    applied = acq._event(T.S.SPECS[T.POD], stream, line, set(), {})
    # G13-GPT-001: ``_event`` now returns a typed result whose control outcome and resourceVersion are separate
    # fields. The observable value pinned below is unchanged: the control outcome, else the resourceVersion.
    return (applied.control if applied.control is not None else applied.resource_version), stream.gaps


def event(kind, obj):
    return json.dumps({"type": kind, "object": obj}).encode()


POD = json.loads(json.dumps(PODS[0]))
POD["metadata"]["resourceVersion"] = "1001"
# name: (line, collector result, adapter result)
LINE_CASES = {
    "not_json": (b"{nope\n", ("done", [("invalid_line", N)], ["end"], "1000"), ("end", ["invalid_response"])),
    "not_an_object": (b"[1]\n", ("done", [("invalid_line", N)], ["end"], "1000"), ("end", ["invalid_response"])),
    "type_missing": (json.dumps({"object": {}}).encode(), ("done", [("invalid_line", N)], ["end"], "1000"),
                     ("end", ["invalid_response"])),
    "type_unknown": (event("WHAT", {}), ("done", [("invalid_line", N)], ["end"], "1000"),
                     ("end", ["invalid_response"])),
    "object_not_an_object": (event("ADDED", []), ("done", [("invalid_line", N)], ["end"], "1000"),
                             ("end", ["invalid_response"])),
    "error_410": (event("ERROR", {"code": 410}), ("relist", [], [], "1000"), ("relist", [])),
    "error_401": (event("ERROR", {"code": 401}), ("done", [("denied", 401)], ["end"], "1000"),
                  ("end", ["permission_denied"])),
    "error_403": (event("ERROR", {"code": 403}), ("done", [("denied", 403)], ["end"], "1000"),
                  ("end", ["permission_denied"])),
    "error_500": (event("ERROR", {"code": 500}), ("done", [("unavailable", 500)], ["end"], "1000"),
                  ("end", ["invalid_response"])),
    "error_without_code": (event("ERROR", {}), ("done", [("unavailable", N)], ["end"], "1000"),
                           ("end", ["invalid_response"])),
    "error_code_as_text": (event("ERROR", {"code": "410"}), ("done", [("unavailable", N)], ["end"], "1000"),
                           ("end", ["invalid_response"])),
    "bookmark": (event("BOOKMARK", {"metadata": {"resourceVersion": "1001"}}), (N, [], ["bookmark"], "1001"),
                 ("1001", [])),
    "bookmark_rv_invalid": (event("BOOKMARK", {"metadata": {"resourceVersion": "x y"}}),
                            ("done", [("rv_invalid", N)], ["end"], "1000"), ("end", ["invalid_response"])),
    "added": (event("ADDED", POD), (N, [], ["event"], "1001"), ("1001", [])),
}


class WatchLineCharacterization(unittest.TestCase):
    def test_watch_line_cases(self):
        for name, (line, want_collector, want_adapter) in LINE_CASES.items():
            with self.subTest(name):
                self.assertEqual(collector_line(line), want_collector)
                self.assertEqual(adapter_line(line), want_adapter)


if __name__ == "__main__":
    unittest.main()
