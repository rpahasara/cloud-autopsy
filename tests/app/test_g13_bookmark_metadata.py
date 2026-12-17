"""G13-GPT-002: BOOKMARK ``metadata`` that is not an object (adapter). Synthetic only.

Before (``72193a6`` and ``95828db``): a BOOKMARK passes the envelope check with any ``object``, and ``_rv`` called
``.get`` on its ``metadata``, so null, array, string, integer or boolean ``metadata`` raised ``AttributeError``
out of ``A.acquire``: the whole job was lost, including unrelated valid streams (the agent's ``step()`` does not
catch ``AttributeError``). Missing metadata, metadata without a resourceVersion and malformed resourceVersions
were already ``invalid_response``.

After: each is ``invalid_response`` for that stream; no continuity is claimed for it, no change is fabricated,
the other stream keeps its coverage, and valid opaque resourceVersions are unchanged. The collector already
guarded this (``collector/watch.py``), so it is an adapter-only fix.
"""

import json
import unittest

import ca_ms05_support as T
from cloud_autopsy.core import protocol_v2 as P2
from cloud_autopsy.worker.adapters.k8s_adapter import adapter as A
from cloud_autopsy.worker.adapters.k8s_adapter import continuity as C
from cloud_autopsy.worker.adapters.k8s_adapter import fixtures as F

POD, DEP = T.POD, T.DEP


def acquire(bookmark_object):
    b = F.Builder("g2", "GPT-002 (synthetic)")
    items = T.team("team-a", "1000")[POD][:1]
    b.list(POD, "team-a", items, "1000")
    added = json.dumps({"type": "ADDED", "object": F.obj(POD, "web-x", "team-a", "uid-pod-team-a-web-x", "1001",
                                                         spec={"nodeName": "node-1"}, status={"phase": "Pending"})})
    b.watch(POD, "team-a", "1000", [{"raw": json.dumps({"type": "BOOKMARK", "object": bookmark_object})},
                                    {"raw": added}], end="idle")
    b.list(POD, "team-a", items, "1600")
    b.list(DEP, "team-a", T.team("team-a", "1000")[DEP][:1], "1000")
    b.watch(DEP, "team-a", "1000", [], end="idle")
    job = T.job([POD, DEP], mode="watch", window=2000)
    clock = F.FakeClock()
    doc = A.acquire(job.document, F.FixtureTransport(b.build(), clock), clock, clock.sleep)
    accepted = P2.decode_result(A.encode(doc), job, T.REGISTRY, T.binding(), T.PROFILE)
    gaps = sorted((g["type"], g["reason"]) for g in doc["gaps"])
    covered = sorted({c["type"] for c in doc["coverage"]})
    return doc["status"], gaps, covered, [(c.change, c.basis) for c in accepted.changes]


def bookmark(meta="MISSING"):
    obj = {"kind": "Pod", "apiVersion": "v1"}
    if meta != "MISSING":
        obj["metadata"] = meta
    return obj


class BookmarkMetadataTests(unittest.TestCase):
    def test_metadata_that_is_not_an_object_is_an_invalid_response(self):
        for name, meta in (("null", None), ("array", []), ("string", "x"), ("integer", 7), ("boolean", True),
                           ("false", False)):
            with self.subTest(name):
                # before: AttributeError out of A.acquire
                self.assertEqual(acquire(bookmark(meta)), ("partial", [(POD, "invalid_response")], [DEP], []))

    def test_missing_metadata_and_malformed_resource_versions_are_unchanged(self):
        for meta in ("MISSING", {}, {"resourceVersion": None}, {"resourceVersion": 1005},
                     {"resourceVersion": "10 05"}, {"resourceVersion": ""}, {"resourceVersion": "x" * 129}):
            with self.subTest(meta=meta):
                self.assertEqual(acquire(bookmark(meta)), ("partial", [(POD, "invalid_response")], [DEP], []))

    def test_valid_opaque_resource_versions_resume_as_before(self):
        for value in ("1005", "Ab.c_~-9", "end", "relist"):
            with self.subTest(value=value):
                self.assertEqual(acquire(bookmark({"resourceVersion": value})),
                                 ("complete", [], [DEP, POD], [("added", "observed")]))

    def test_rv_never_raises(self):
        for obj in (None, [], "x", 7, {"metadata": None}, {"metadata": []}, {"metadata": "x"}, {"metadata": 1},
                    {"metadata": {"resourceVersion": ["1"]}}):
            with self.subTest(obj=obj):
                self.assertIsNone(C._rv(obj))
        self.assertEqual(C._rv({"metadata": {"resourceVersion": "42"}}), "42")


if __name__ == "__main__":
    unittest.main()
