"""G13-GPT-001: a resourceVersion must never be read as an internal control outcome. Offline, synthetic.

Before the correction ``Acquirer._event`` returned either an opaque resourceVersion or one of the control
strings "relist" and "end", and ``_watch_once`` tested the returned value against those strings. The adapter's
resourceVersion syntax (``requests.OPAQUE_RV``) accepts both words, so a BOOKMARK or an event whose
resourceVersion was "end" silently ended the watch (no gap, the rest of the window never requested), and
"relist" caused a spurious continuity gap and relist. Reproduced on ``72193a6`` (PR #60 merge) and ``201def8``
before the change; the expected values of the baseline are kept in comments. Resource versions stay opaque:
the accepted syntax is unchanged. Every case drives the real ``acquire`` path through the fixture transport.
"""

import unittest

import ca_ms05_support as T
from cloud_autopsy.worker.adapters.k8s_adapter import continuity as AC
from cloud_autopsy.worker.adapters.k8s_adapter import fixtures as F
from cloud_autopsy.worker.adapters.k8s_adapter import requests as RQ

POD = T.POD


def _pods():
    return T.team("team-a", "1000")[POD][:2]


def _new(rv):
    return F.obj(POD, "web-x", "team-a", "uid-pod-team-a-web-x", rv, labels={"app": "web"},
                 spec={"nodeName": "node-1"}, status={"phase": "Pending"})


def run(build):
    b = F.Builder("g13_gpt001", "G13-GPT-001 regression (synthetic)")
    build(b)
    doc, transport = T.acquire(b.build(), T.job([POD], mode="watch", window=5000))
    watches = [p.split("resourceVersion=")[1].split("&")[0] for p in transport.requests if "watch=1" in p]
    lists = sum(1 for p in transport.requests if "watch=1" not in p)
    return {"watches": watches, "lists": lists, "gaps": [g["reason"] for g in doc["gaps"]],
            "coverage": [c["basis"] for c in doc["coverage"]],
            "changes": [(c["change"], c["basis"], c["segment"], c["sequence"], c["native"]["metadata"]["resourceVersion"])
                        for c in doc["changes"]]}


class ControlWordsAreValidResourceVersions(unittest.TestCase):
    def test_the_words_are_accepted_resource_versions(self):
        for word in ("end", "relist", "resume", "deadline"):
            self.assertTrue(RQ.OPAQUE_RV.fullmatch(word), word)  # opaque syntax unchanged: not restricted


class BookmarkTests(unittest.TestCase):
    def test_bookmark_end_resumes_from_end_and_observes_later_events(self):
        got = run(lambda b: (b.list(POD, "team-a", _pods(), "1000"),
                             b.watch(POD, "team-a", "1000", [F.bookmark(POD, "end")], end="close"),
                             b.watch(POD, "team-a", "end", [F.event("ADDED", _new("1001"))], end="idle")))
        # Baseline: watches ['1000'], gaps [], coverage ['full_scan'], changes [] (the ADDED never requested).
        self.assertEqual(got["watches"][:2], ["1000", "end"])
        self.assertEqual(got["gaps"], [])
        self.assertEqual(got["coverage"], ["event_continuity"])
        self.assertEqual(got["changes"], [("added", "observed", 0, 1, "1001")])

    def test_bookmark_relist_is_not_a_continuity_loss(self):
        got = run(lambda b: (b.list(POD, "team-a", _pods(), "1000"),
                             b.watch(POD, "team-a", "1000", [F.bookmark(POD, "relist")], end="close"),
                             b.watch(POD, "team-a", "relist", [F.event("ADDED", _new("1001"))], end="idle")))
        # Baseline: a second list (spurious relist), gaps ['continuity_gap', 'resource_type_unsupported'].
        self.assertEqual(got["lists"], 1)
        self.assertEqual(got["watches"][:2], ["1000", "relist"])
        self.assertEqual(got["gaps"], [])
        self.assertEqual(got["changes"], [("added", "observed", 0, 1, "1001")])


class EventTests(unittest.TestCase):
    def test_added_with_resource_version_end_is_observed_and_the_watch_resumes_from_it(self):
        got = run(lambda b: (b.list(POD, "team-a", _pods(), "1000"),
                             b.watch(POD, "team-a", "1000", [F.event("ADDED", _new("end"))], end="close"),
                             b.watch(POD, "team-a", "end", [F.event("MODIFIED", _new("1002"))], end="idle")))
        # Baseline: watches ['1000'] only; the MODIFIED was never requested; no gap.
        self.assertEqual(got["watches"][:2], ["1000", "end"])
        self.assertEqual(got["gaps"], [])
        self.assertEqual(got["changes"], [("added", "observed", 0, 1, "end"), ("modified", "observed", 0, 2, "1002")])

    def test_modified_with_resource_version_relist_is_observed_without_a_relist(self):
        got = run(lambda b: (b.list(POD, "team-a", _pods(), "1000"),
                             b.watch(POD, "team-a", "1000", [F.event("ADDED", _new("1001")),
                                                             F.event("MODIFIED", _new("relist"))], end="close"),
                             b.watch(POD, "team-a", "relist", [], end="idle")))
        # Baseline: a spurious relist; gaps ['continuity_gap', 'resource_type_unsupported'], no coverage.
        self.assertEqual(got["lists"], 1)
        self.assertEqual(got["watches"][:2], ["1000", "relist"])
        self.assertEqual(got["gaps"], [])
        self.assertEqual(got["coverage"], ["event_continuity"])
        self.assertEqual(got["changes"], [("added", "observed", 0, 1, "1001"), ("modified", "observed", 0, 2, "relist")])

    def test_deleted_with_resource_version_end(self):
        gone = T.clone(_pods()[1])
        gone["metadata"]["resourceVersion"] = "end"
        got = run(lambda b: (b.list(POD, "team-a", _pods(), "1000"),
                             b.watch(POD, "team-a", "1000", [F.event("DELETED", gone)], end="close"),
                             b.watch(POD, "team-a", "end", [], end="idle")))
        self.assertEqual(got["watches"][:2], ["1000", "end"])
        self.assertEqual(got["gaps"], [])
        self.assertEqual(got["changes"], [("deleted", "observed", 0, 1, "end")])


class GenuineControlFlowUnchanged(unittest.TestCase):
    def test_error_410_relists_and_infers_nothing_observed(self):
        after = T.clone(_pods())
        after[0]["metadata"]["resourceVersion"] = "1500"
        got = run(lambda b: (b.list(POD, "team-a", _pods(), "1000"),
                             b.watch(POD, "team-a", "1000", [F.expired()], end="close"),
                             b.list(POD, "team-a", after, "1600")))
        self.assertEqual(got["lists"], 2)
        self.assertEqual(got["watches"][:2], ["1000", "1600"])
        self.assertEqual(got["gaps"], ["continuity_gap"])
        self.assertEqual(got["changes"], [("modified", "inferred", 1, 1, "1500")])

    def test_http_410_on_the_watch_relists(self):
        got = run(lambda b: (b.list(POD, "team-a", _pods(), "1000"),
                             b.add(F.watch_key(POD, "team-a", "1000"), {"status": 410}),
                             b.list(POD, "team-a", _pods(), "1600")))
        self.assertEqual(got["lists"], 2)
        self.assertEqual(got["gaps"], ["continuity_gap"])

    def test_ordering_anomaly_still_relists(self):
        got = run(lambda b: (b.list(POD, "team-a", _pods(), "1000"),
                             b.watch(POD, "team-a", "1000", [F.event("MODIFIED", _new("1001"))], end="close"),
                             b.list(POD, "team-a", _pods(), "1600")))
        self.assertEqual(got["lists"], 2)
        self.assertEqual(got["gaps"], ["continuity_gap"])

    def test_error_403_ends_with_permission_denied(self):
        got = run(lambda b: (b.list(POD, "team-a", _pods(), "1000"),
                             b.watch(POD, "team-a", "1000", [{"type": "ERROR", "object": {"kind": "Status", "code": 403}}],
                                     end="close")))
        self.assertEqual((got["watches"], got["gaps"], got["coverage"]), (["1000"], ["permission_denied"], []))

    def test_error_500_ends_with_invalid_response(self):
        got = run(lambda b: (b.list(POD, "team-a", _pods(), "1000"),
                             b.watch(POD, "team-a", "1000", [{"type": "ERROR", "object": {"kind": "Status", "code": 500}}],
                                     end="close")))
        self.assertEqual((got["watches"], got["gaps"]), (["1000"], ["invalid_response"]))

    def test_malformed_line_ends_with_invalid_response(self):
        got = run(lambda b: (b.list(POD, "team-a", _pods(), "1000"),
                             b.watch(POD, "team-a", "1000", [{"raw": "{not json"}], end="close")))
        self.assertEqual((got["watches"], got["gaps"]), (["1000"], ["invalid_response"]))

    def test_window_deadline_ends_quietly_with_continuity(self):
        got = run(lambda b: (b.list(POD, "team-a", _pods(), "1000"),
                             b.watch(POD, "team-a", "1000", [F.event("ADDED", _new("1001"))], end="idle")))
        self.assertEqual(got["gaps"], [])
        self.assertEqual(got["coverage"], ["event_continuity"])
        self.assertEqual(got["changes"], [("added", "observed", 0, 1, "1001")])


class AppliedResultTests(unittest.TestCase):
    def test_control_and_resource_version_are_separate_fields(self):
        self.assertEqual((AC._END.control, AC._END.resource_version), ("end", None))
        self.assertEqual((AC._RELIST.control, AC._RELIST.resource_version), ("relist", None))
        self.assertIsNone(AC._Applied(None, "end").control)


if __name__ == "__main__":
    unittest.main()
