"""PD-7: the isolated adapter's JSON decoding of API responses and watch lines. Synthetic data only.

Before (``72193a6`` and ``201def8``), ``continuity._decode`` and the watch-line decoder used plain ``json.loads``:
a duplicate object key silently took the **last** value (a page could publish a UID, namespace, node or
resourceVersion that a reader taking the first value would not see), ``NaN`` / ``Infinity`` were accepted, and an
escaped lone surrogate was decoded and then made the result unencodable (``UnicodeEncodeError`` out of
``encode``: the adapter failed as a whole). After: each is a typed ``invalid_response`` for that request only.
Valid inputs are unchanged: numbers of any form still decode and the projection still keeps only the scalar
types it lists (fractions, oversized integers and booleans in integer fields are dropped, as before).
"""

import json
import unittest

import ca_ms05_support as T
from cloud_autopsy.core import protocol_v2 as P2
from cloud_autopsy.worker.adapters.k8s_adapter import adapter as A
from cloud_autopsy.worker.adapters.k8s_adapter import continuity as C
from cloud_autopsy.worker.adapters.k8s_adapter import fixtures as F

POD, DEP = T.POD, T.DEP
PODLIST = '{"apiVersion":"v1","kind":"PodList","metadata":{"resourceVersion":"1000"},"items":[%s]}'
POD_ITEM = ('{"apiVersion":"v1","kind":"Pod","metadata":{"name":"web-a","namespace":"team-a","uid":"uid-1",'
            '"resourceVersion":"1000"%s},"spec":{"nodeName":"node-1"%s},"status":{"phase":"Running"}}')
DEPLIST = '{"apiVersion":"apps/v1","kind":"DeploymentList","metadata":{"resourceVersion":"1000"},"items":[%s]}'
DEP_ITEM = ('{"apiVersion":"apps/v1","kind":"Deployment","metadata":{"name":"web","namespace":"team-a",'
            '"uid":"uid-d","resourceVersion":"1000"},"spec":{"replicas":%s},"status":{}}')


def pod(meta="", spec=""):
    return PODLIST % (POD_ITEM % (meta, spec))


def acquire(type_key, raw):
    b = F.Builder("pd7", "PD-7 (synthetic)")
    b.add(F.list_key(type_key, "team-a"), {"status": 200, "raw": raw})
    job = T.job([type_key])
    clock = F.FakeClock()
    doc = A.acquire(job.document, F.FixtureTransport(b.build(), clock), clock, clock.sleep)
    accepted = P2.decode_result(A.encode(doc), job, T.REGISTRY, T.binding(), T.PROFILE)
    return doc, accepted


REFUSED = {
    "duplicate uid": (POD, pod(',"uid":"uid-2"')),
    "duplicate namespace": (POD, PODLIST % POD_ITEM.replace('"namespace":"team-a"',
                                                            '"namespace":"team-b","namespace":"team-a"') % ("", "")),
    "duplicate resourceVersion": (POD, pod(',"resourceVersion":"999"')),
    "duplicate nodeName": (POD, pod("", ',"nodeName":"node-2"')),
    "duplicate page kind": (POD, pod().replace('"kind":"PodList"', '"kind":"ServiceList","kind":"PodList"', 1)),
    "duplicate page resourceVersion": (POD, pod().replace('"resourceVersion":"1000"}',
                                                          '"resourceVersion":"1","resourceVersion":"1000"}', 1)),
    "duplicate items": (POD, pod().replace('"items":[', '"items":[],"items":[', 1)),
    "NaN": (DEP, DEPLIST % (DEP_ITEM % "NaN")),
    "Infinity": (DEP, DEPLIST % (DEP_ITEM % "Infinity")),
    "-Infinity": (DEP, DEPLIST % (DEP_ITEM % "-Infinity")),
    "NaN in a field that is not projected": (POD, pod(',"x-extra":NaN')),
    "lone surrogate": (POD, pod().replace('"name":"web-a"', '"name":"web-\\ud800"')),
}


class ListPageTests(unittest.TestCase):
    def test_ambiguous_pages_are_invalid_responses_and_publish_nothing(self):
        for name, (type_key, raw) in REFUSED.items():
            with self.subTest(name):
                doc, accepted = acquire(type_key, raw)
                self.assertEqual([g["reason"] for g in doc["gaps"]], ["invalid_response"])
                self.assertEqual(accepted.resources, ())

    def test_valid_pages_are_unchanged(self):
        doc, accepted = acquire(POD, pod())
        self.assertEqual(doc["gaps"], [])
        self.assertEqual([r.native["spec"] for r in accepted.resources], [{"nodeName": "node-1"}])
        doc, _ = acquire(POD, pod(',"x-deep":' + "[" * 900 + "]" * 900))  # ignored field, bounded nesting
        self.assertEqual(doc["gaps"], [])
        doc, _ = acquire(POD, pod().replace('"name":"web-a"', '"name":"web-\\u00e9"'))  # a paired escape
        self.assertEqual(doc["gaps"], [])

    def test_numbers_are_decoded_as_before_and_bounded_by_the_projection(self):
        for raw, spec, dropped in (("3", {"replicas": 3}, 0), ("2.5", {}, 1), ("1" + "0" * 30, {}, 1),
                                   ("true", {}, 1)):
            with self.subTest(raw=raw[:8]):
                doc, _ = acquire(DEP, DEPLIST % (DEP_ITEM % raw))
                self.assertEqual(([r["native"]["spec"] for r in doc["resources"]],
                                  doc["diagnostics"]["fields_dropped"]), ([spec], dropped))

    def test_strict_loads_refuses_only_ambiguous_text(self):
        for text in (b'{"a":1,"a":1}', b'{"a":{"b":1,"b":2}}', b'[NaN]', b'{"a":Infinity}', b'"\\udc00"'):
            with self.subTest(text=text):
                with self.assertRaises(ValueError):
                    C._strict_loads(text)
        for text in (b'{"a":1,"b":{"a":1}}', b'[1.5e3, -0, 1e400]', b'"\\ud83d\\ude00"', b'{"":null}'):
            with self.subTest(text=text):
                C._strict_loads(text)


class WatchLineTests(unittest.TestCase):
    def watch(self, line):
        b = F.Builder("pd7w", "PD-7 (synthetic)")
        items = T.team("team-a", "1000")[POD][:1]
        b.list(POD, "team-a", items, "1000")
        b.watch(POD, "team-a", "1000", [{"raw": line}], end="idle")
        b.list(POD, "team-a", items, "1600")
        job = T.job([POD], mode="watch", window=2000)
        clock = F.FakeClock()
        doc = A.acquire(job.document, F.FixtureTransport(b.build(), clock), clock, clock.sleep)
        accepted = P2.decode_result(A.encode(doc), job, T.REGISTRY, T.binding(), T.PROFILE)
        return [g["reason"] for g in doc["gaps"]], [(c.change, c.basis) for c in accepted.changes]

    def test_ambiguous_watch_lines_are_invalid_responses_and_publish_no_change(self):
        obj = F.obj(POD, "web-x", "team-a", "uid-pod-team-a-web-x", "1001", spec={"nodeName": "node-1"},
                    status={"phase": "Pending"})
        valid = json.dumps({"type": "ADDED", "object": obj}, sort_keys=True)
        self.assertEqual(self.watch(valid), ([], [("added", "observed")]))
        for name, line in (
                ("duplicate type", valid.replace('"type": "ADDED"', '"type": "DELETED", "type": "ADDED"')),
                ("duplicate uid", valid.replace('"uid": "uid-pod-team-a-web-x"',
                                                '"uid": "uid-other", "uid": "uid-pod-team-a-web-x"')),
                ("duplicate resourceVersion", valid.replace('"resourceVersion": "1001"',
                                                            '"resourceVersion": "9", "resourceVersion": "1001"')),
                ("duplicate bookmark resourceVersion",
                 '{"type":"BOOKMARK","object":{"metadata":{"resourceVersion":"x","resourceVersion":"1005"}}}'),
                ("duplicate status code", '{"type":"ERROR","object":{"kind":"Status","code":403,"code":410}}'),
                ("NaN", valid.replace('"phase": "Pending"', '"phase": "Pending", "x": NaN'))):
            with self.subTest(name):
                self.assertEqual(self.watch(line), (["invalid_response"], []))


if __name__ == "__main__":
    unittest.main()
