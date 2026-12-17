"""G13-F3: a malformed item UID in a collector list. Offline, synthetic data only.

Before the correction (reproduced on ``72193a6`` and ``201def8``):

- list path (``collect_list``): a list- or object-valued UID raised ``TypeError`` out of the function (it is
  documented never to raise for a server failure); an integer or boolean UID was dropped by the projection and
  the list was reported ``consistent`` (and ``1`` and ``True`` counted as the same UID);
- watch mode: a crash on the first list left **no** list or end entry for the resource; a crash on a relist
  left the relist unrecorded after the previous segment's ``end``.

After: a UID that is present and is not a string is ``invalid`` / ``item_uid_invalid`` (no items, no collection
resourceVersion), the collector's existing outcome vocabulary. A missing or null UID is unchanged (PD-3: kept
if the projection accepts it). Diagnostics carry the fixed code only, never the value.
"""

import json
import tempfile
import unittest
from pathlib import Path

import _fake_api as F
from cloud_autopsy.collector import client as cl
from cloud_autopsy.collector import collect as co
from cloud_autopsy.collector import watch as WT

MARK = "PLANTED-UID-VALUE-5e1"
MALFORMED = {"list": [MARK], "object": {"v": MARK}, "integer": 7, "boolean": True, "false": False, "zero": 0}


def body(uids, rv="1000", resource="events"):
    _, api_version, list_kind = cl.LIST_PATHS[resource]
    items = []
    for i, uid in enumerate(uids):
        meta = {"name": f"item-{i}", "namespace": "ca-demo", "resourceVersion": rv}
        if uid != "MISSING":
            meta["uid"] = uid
        items.append({"metadata": meta, "type": "Normal", "reason": "Synthetic"})
    return json.dumps({"apiVersion": api_version, "kind": list_kind, "metadata": {"resourceVersion": rv},
                       "items": items}).encode()


def collect(raw):
    return cl.collect_list(F.FakeApi(faults={"events": {"raw": raw}}), "events", "ca-demo", 2, 20, 1)


class ListPathTests(unittest.TestCase):
    def test_every_malformed_form_is_a_typed_invalid_list(self):
        for name, uid in MALFORMED.items():
            with self.subTest(name):
                r = collect(body([uid]))
                self.assertEqual((r.outcome, r.error, r.items, r.collection_resource_version),
                                 ("invalid", "item_uid_invalid", [], None))

    def test_a_malformed_uid_after_valid_items_discards_the_whole_list(self):
        r = collect(body(["u1", "u2", ["x"]]))
        self.assertEqual((r.outcome, r.error, r.items), ("invalid", "item_uid_invalid", []))

    def test_integer_and_boolean_are_not_confused_with_each_other(self):
        r = collect(body([1, True]))
        self.assertEqual(r.error, "item_uid_invalid")  # before: item_duplicate (1 == True in a set)

    def test_missing_and_null_uids_keep_their_previous_behaviour(self):
        for uids in (["MISSING"], [None], ["MISSING", "MISSING"], [None, None]):
            with self.subTest(uids=uids):
                r = collect(body(uids))
                self.assertEqual((r.outcome, r.error, len(r.items)), ("consistent", None, len(uids)))

    def test_valid_uids_and_valid_duplicates_are_unchanged(self):
        self.assertEqual(collect(body(["u1", "u2"])).outcome, "consistent")
        self.assertEqual(collect(body(["u1", "u1"])).error, "item_duplicate")
        self.assertEqual(collect(body(["u1", "u1", 7])).error, "item_uid_invalid")  # malformed checked first

    def test_float_uid_is_refused_by_the_strict_decoder_as_before(self):
        self.assertEqual(collect(body([1.5])).error, "body_not_strict_json")


class RunTests(unittest.TestCase):
    def test_recording_and_report_carry_the_code_and_never_the_value(self):
        items = F.planted_items()
        items["pods"][0]["metadata"]["uid"] = [MARK]
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "run"
            clock = F.Clock()
            collections, conversion, report = co.run(F_config(), out, transport=F.FakeApi(items=items),
                                                     wall_ms=clock.wall_ms, monotonic=clock.monotonic)
            outcomes = {c.resource: (c.outcome, c.error) for c in collections}
            self.assertEqual(outcomes["pods"], ("invalid", "item_uid_invalid"))
            self.assertEqual(outcomes["events"], ("consistent", None))
            pods = {a["query_id"]: (a["outcome"], a["coverage_claimed"]) for a in conversion.report["acquisitions"]}
            self.assertNotEqual(pods["k8s.pods"][0], "complete")
            self.assertFalse(pods["k8s.pods"][1])
            for path in out.rglob("*"):
                if path.is_file():
                    self.assertNotIn(MARK.encode(), path.read_bytes(), path.name)


def F_config():
    return co.CollectorConfig(server="https://127.0.0.1:6443", ca_file=Path("unused"), token_file=Path("unused"),
                              namespace="ca-demo", cluster_id="ca-kind-synthetic", recording_id="ca-collect-test",
                              page_limit=2)


class _Expired410:
    def __init__(self, pages):
        self.pages = list(pages)

    def get(self, path):
        return 200, self.pages.pop(0)

    def open_stream(self, path, idle):
        return 410, None


def watch_entries(pages):
    shared = WT._Shared(WT.WatchConfig(max_relists=1))
    shared.deadline = 10 ** 12
    res = WT._Resource("pods", shared, _Expired410(pages), "ca-demo",
                       WT.SessionClock(wall_ns=lambda: 0, monotonic_ns=lambda: 0))
    res.run_reader()
    return [(e["type"], e.get("outcome"), e.get("error") or e.get("code")) for e in res.entries]


class WatchModeTests(unittest.TestCase):
    def test_first_list_with_a_malformed_uid_is_recorded_as_an_invalid_list(self):
        for name, uid in MALFORMED.items():
            with self.subTest(name):
                # before (list, object): [] -- nothing recorded for the resource
                self.assertEqual(watch_entries([body([uid], resource="pods")]),
                                 [("list", "invalid", "item_uid_invalid")])

    def test_relist_with_a_malformed_uid_is_recorded(self):
        got = watch_entries([body(["u1"], resource="pods"), body([["x"]], "1600", resource="pods")])
        # before: the relist was missing after ("end", None, "expired")
        self.assertEqual(got[-2:], [("end", None, "expired"), ("list", "invalid", "item_uid_invalid")])

    def test_missing_uid_in_watch_mode_is_unchanged(self):
        self.assertEqual(watch_entries([body(["MISSING"], resource="pods")])[0], ("list", "consistent", None))


if __name__ == "__main__":
    unittest.main()
