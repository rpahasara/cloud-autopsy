"""CA5-GPT-005: the two list implementations, run against one scripted API. Offline, synthetic data only.

The verified legacy collector (``collector.client.collect_list``, CA-P2-004e) and the CA-MS-05 adapter
(``k8s_adapter.continuity.Acquirer.list_all``) are separate implementations: the worker layer may not import
the collector. Until they share code (deferred, see docs/platform/ca-ms-05/README.md#gpt-005), this suite
answers both from the same scripted responses and pins every case where they agree and every known,
intended divergence. Any change to either side that alters one of these outcomes fails here, so the two
algorithms cannot drift apart silently. Neither implementation is modified by this suite.
"""

import json
import unittest
from urllib.parse import parse_qsl, urlsplit

import ca_ms05_support as T
from cloud_autopsy.collector import client as CC
from cloud_autopsy.worker.adapters.k8s_adapter import requests as RQ

POD_LIST = {"apiVersion": "v1", "kind": "PodList"}


def page(items, rv="1000", token=None):
    meta = {"resourceVersion": rv}
    if token:
        meta["continue"] = token
    return 200, {}, json.dumps(dict(POD_LIST, metadata=meta, items=items), sort_keys=True).encode()


def status(code, headers=None):
    return code, headers or {}, json.dumps({"kind": "Status", "apiVersion": "v1", "code": code}).encode()


class ScriptedApi:
    """Answers GETs in order from a script; every path must be the namespace's pod list."""

    def __init__(self, script):
        self.script, self.paths = list(script), []

    def answer(self, path):
        parts = urlsplit(path)
        assert parts.path == "/api/v1/namespaces/team-a/pods", path
        self.paths.append(dict(parse_qsl(parts.query)).get("continue"))
        if not self.script:
            return status(500)
        return self.script.pop(0)


class CollectorSide:
    def __init__(self, api):
        self.api = api

    def get(self, path):
        code, _headers, body = self.api.answer(path)
        return code, body


class AdapterSide:
    def __init__(self, api):
        self.api = api

    def get(self, path):
        return self.api.answer(path)


def run_collector(script, max_pages=20):
    api = ScriptedApi(script)
    res = CC.collect_list(CollectorSide(api), "pods", "team-a", page_limit=100, max_pages=max_pages, max_restarts=1,
                          wall_ms=lambda: 0, monotonic=lambda: 0.0)
    return res.outcome, sorted(i["metadata"]["uid"] for i in res.items), api.paths


def run_adapter(script, max_pages=20):
    api = ScriptedApi(script)
    j = T.job([T.POD])
    clock = T.F.FakeClock()
    acq = T.C.Acquirer(AdapterSide(api), RQ.Authorizer(j.document),
                       T.C.Limits(page_limit=100, max_pages=max_pages, max_list_restarts=1), clock, clock.sleep,
                       clock() + 600_000)
    items, _rv, reason = acq.list_all(T.S.SPECS[T.POD], T.C.Stream(T.POD, "team-a"), 10_000)
    return reason, sorted(items or {}), api.paths


PODS = T.team("team-a", "1000")[T.POD]
UIDS = sorted(p["metadata"]["uid"] for p in PODS)


class ParityTests(unittest.TestCase):
    """Cases where both implementations reach the same result (names of the outcome differ by design)."""

    def both(self, script, max_pages=20):
        return run_collector(list(script), max_pages), run_adapter(list(script), max_pages)

    def test_consistent_single_and_multi_page_lists(self):
        for script in ([page(PODS)], [page(PODS[:2], token="t1"), page(PODS[2:])]):
            (co, cu, cp), (ar, au, ap) = self.both(script)
            self.assertEqual((co, ar), ("consistent", None))
            self.assertEqual(cu, UIDS)
            self.assertEqual(au, UIDS)
            self.assertEqual(cp, ap)  # the same continue-token sequence

    def test_empty_inventory_is_a_complete_list(self):
        (co, cu, _), (ar, au, _) = self.both([page([])])
        self.assertEqual((co, cu, ar, au), ("consistent", [], None, []))

    def test_expired_continue_token_restarts_from_the_beginning(self):
        script = [page(PODS[:2], token="t1"), status(410), page(PODS[:2], rv="2000", token="t2"),
                  page(PODS[2:], rv="2000")]
        (co, cu, cp), (ar, au, ap) = self.both(script)
        self.assertEqual((co, ar), ("consistent", None))
        self.assertEqual((cu, au), (UIDS, UIDS))
        self.assertEqual(cp, [None, "t1", None, "t2"])
        self.assertEqual(ap, cp)

    def test_denied_list_yields_nothing(self):
        (co, cu, _), (ar, au, _) = self.both([status(403)])
        self.assertEqual((co, cu), ("denied", []))
        self.assertEqual((ar, au), ("permission_denied", []))

    def test_duplicate_uid_across_pages_is_invalid(self):
        (co, cu, _), (ar, au, _) = self.both([page(PODS[:2], token="t1"), page(PODS[1:])])
        self.assertEqual((co, cu), ("invalid", []))
        self.assertEqual((ar, au), ("invalid_response", []))

    def test_wrong_list_kind_is_refused(self):
        bad = 200, {}, json.dumps({"apiVersion": "v1", "kind": "ServiceList", "metadata": {"resourceVersion": "1"},
                                   "items": []}).encode()
        (co, cu, _), (ar, au, _) = self.both([bad])
        self.assertEqual((co, cu), ("invalid", []))
        self.assertEqual((ar, au), ("resource_type_unsupported", []))


class KnownDivergenceTests(unittest.TestCase):
    """Intended differences, recorded in docs/platform/ca-ms-05/README.md#gpt-005. Pinned, not endorsed:
    changing either side must update this table and that record together."""

    def test_rv_change_between_pages(self):
        script = [page(PODS[:2], token="t1"), page(PODS[2:], rv="1001"), page(PODS[:2], rv="1002", token="t2"),
                  page(PODS[2:], rv="1002")]
        co, cu, _ = run_collector(list(script))
        ar, au, _ = run_adapter(list(script))
        self.assertEqual((co, cu), ("rv_changed", []))    # collector: reports the inconsistency, no restart
        self.assertEqual((ar, au), (None, UIDS))           # adapter: restarts (bounded) and lists consistently

    def test_page_bound_reached(self):
        script = [page(PODS[:1], token="t1"), page(PODS[1:2], token="t2"), page(PODS[2:])]
        co, cu, _ = run_collector(list(script), max_pages=2)
        ar, au, _ = run_adapter(list(script), max_pages=2)
        self.assertEqual((co, cu), ("truncated", sorted(p["metadata"]["uid"] for p in PODS[:2])))  # partial, flagged
        self.assertEqual((ar, au), ("limit_reached", []))  # adapter: never reports a partial list as inventory

    def test_repeated_continue_token(self):
        script = [page(PODS[:1], token="t1"), page(PODS[1:2], token="t1"), page(PODS[2:])]
        co, _cu, _ = run_collector(list(script))
        ar, au, _ = run_adapter(list(script))
        self.assertEqual(co, "consistent")                 # collector: follows the server's tokens
        self.assertEqual((ar, au), ("invalid_response", []))  # adapter: a repeated token is a pagination loop

    def test_throttling(self):
        script = [status(429, {"retry-after": "1"}), page(PODS)]
        co, cu, _ = run_collector(list(script))
        ar, au, _ = run_adapter(list(script))
        self.assertEqual((co, cu), ("rate_limited", []))   # collector: one attempt
        self.assertEqual((ar, au), (None, UIDS))           # adapter: honours Retry-After within bounds, retries


if __name__ == "__main__":
    unittest.main()
