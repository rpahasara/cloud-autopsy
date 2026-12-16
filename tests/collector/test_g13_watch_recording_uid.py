"""G13-F6 (corrected): malformed object UIDs in watch recordings 0.4 to 0.8. Synthetic only.

Before (``72193a6`` and ``fbcda6c``, identical):
- a list- or object-valued UID in an initial list item, a relist item or an ADDED, MODIFIED or DELETED event
  raised ``TypeError`` out of ``convert``: duplicate detection hashed it;
- Deployment revision tracking was keyed by the raw UID before it was checked, so two objects with a null,
  missing, integer or boolean UID, or ``1`` and ``True``, shared one entry: the second was reported
  ``no_new_revision`` / ``already_observed`` (a redundant change). In 0.6 to 0.8 the completeness
  classification then called a relisted one ``listed_state`` (harmless), so the relist segment claimed clean
  coverage, and its malformed UID value was written to ``classified_items``;
- a Pod reported with such a UID was dropped from the log derivation silently, so the log acquisition was
  ``empty`` (clean) although a pod existed; a malformed string UID was reported verbatim in log gaps;
- a DELETED event with a malformed string UID became deletion evidence under that UID, or (empty string) an
  uncaught ``EvidenceError``.

After: identity-keyed state uses only a UID that satisfies the item rule (``k8s_recording.valid_uid``); an
object without one is refused with the existing codes (``uid_invalid``, ``deleted_object_invalid``), never
linked, classified or reported by value, and a Pod without one makes log coverage unprovable. Missing and null
UIDs keep their codes. Valid objects convert exactly as before.

Recording 0.1 to 0.3: ``tests/app/test_g13_recording_reader_uid.py`` and ``test_g13_recording_reader_uid.py``
(G13-F5). Recording 0.8 ConfigMap projections: refused as a whole by the existing projection check.
"""

import json
import shutil
import tempfile
import unittest
from pathlib import Path

import _g13_identity as G

from cloud_autopsy.app import completeness as CM
from cloud_autopsy.app import k8s_recording as K
from cloud_autopsy.contracts import evidence as ev

PLANTED = "PLANTED-UID-VALUE"
MALFORMED = {"list": [PLANTED], "object": {"k": PLANTED}, "integer": 7, "boolean": True, "null": None,
             "missing": G.MISSING, "string outside the rule": PLANTED + " x"}
VALID = "0b8e7c1e-0000-4000-8000-0000000b0009"
REGISTRY = {"0.4": ev.KIND_REGISTRY_VERSION_V3, "0.5": ev.KIND_REGISTRY_VERSION_V4, "0.6": ev.KIND_REGISTRY_VERSION_V4,
            "0.7": ev.KIND_REGISTRY_VERSION_V4, "0.8": ev.KIND_REGISTRY_VERSION_V5}


def tempdir(test):
    path = Path(tempfile.mkdtemp(prefix="ca-g13-f6-"))
    test.addCleanup(shutil.rmtree, path, True)
    return path


def acquisition(conversion, query):
    entry = next(a for a in conversion.report["acquisitions"] if a["query_id"] == query)
    batches = [b for b in conversion.batch_records if b["query_id"] == query]
    return entry, batches


def outcomes(batches):
    return sorted({(b["outcome"], b["reason"]) for b in batches}, key=str)


class Unit(unittest.TestCase):
    def test_valid_uid_never_hashes_and_keeps_only_the_item_rule(self):
        for name, uid in MALFORMED.items():
            meta = {} if uid is G.MISSING else {"uid": uid}
            with self.subTest(uid=name):
                self.assertIsNone(K.valid_uid(meta))
        for uid in ("", "a b", "x" * 129, "ü"):
            self.assertIsNone(K.valid_uid({"uid": uid}))
        self.assertIsNone(K.valid_uid(None))
        self.assertIsNone(K.valid_uid([]))
        self.assertEqual(K.valid_uid({"uid": VALID}), VALID)

    def test_completeness_never_links_or_classifies_a_step_without_an_identity(self):
        dep = {"metadata": {"generation": 1, "annotations": {"deployment.kubernetes.io/revision": "2"}},
               "specDigest": "d1"}
        step = lambda reason, event="MODIFIED", uid=None: {"uid": uid, "rv": "10", "event": event, "object": dep,
                                                            "reason": reason, "in_proof": True}
        self.assertEqual(CM.classify("deployments", [step(None, "LISTED"), step("no_new_revision")]), {})
        self.assertEqual(CM.classify("deployments", [step("already_observed", "LISTED")]), {})
        self.assertEqual(CM.classify("replicasets", [step("no_previous_revision", "LISTED")]), {})
        pod = {"metadata": {}, "spec": {"containers": [{"name": "c"}]},
               "status": {"phase": "Pending", "containerStatuses": [{"started": False, "restartCount": 0}]}}
        pending = {"uid": None, "rv": "1", "event": "ADDED", "object": pod, "reason": "node_missing", "in_proof": True}
        later = {**pending, "reason": None, "event": "MODIFIED"}
        self.assertEqual(CM.classify("pods", [pending, later]), {})
        # unchanged with an identity: the same steps are classified as before
        self.assertEqual(CM.classify("deployments", [step(None, "LISTED", VALID), step("no_new_revision", uid=VALID)]),
                         {1: "status_only"})
        self.assertEqual(CM.classify("pods", [{**pending, "uid": VALID}, {**later, "uid": VALID}]), {0: "superseded"})


class Recording04(unittest.TestCase):
    """Public ``k8s_recording.convert`` on hand-built recordings 0.4."""

    def convert(self, **streams):
        conversion = K.convert(G.record(tempdir(self), **streams), REGISTRY["0.4"])
        text = json.dumps(conversion.report) + json.dumps(conversion.batch_records)
        self.assertNotIn(PLANTED, text, "a malformed UID value never reaches the report or the evidence")
        return conversion

    def setUp(self):
        it = G.items()
        self.pods, self.pod, self.dep = it["pods"], it["pods"][0], it["deployments"][0]

    def test_initial_list_items(self):
        for name, uid in MALFORMED.items():
            with self.subTest(uid=name):
                entry, batches = acquisition(self.convert(pods=G.stream([G.with_uid(self.pod, uid)] + self.pods[1:])),
                                             "k8s.pods")
                self.assertEqual(entry["unconverted"], {"uid_invalid": 1, "out_of_scope": 1})
                self.assertEqual(outcomes(batches), [("empty", None), ("partial", "continuity_lost")])
                self.assertEqual(entry["observations"], 1)

    def test_relist_items(self):
        for name, uid in MALFORMED.items():
            with self.subTest(uid=name):
                entry, _ = acquisition(self.convert(pods=G.stream(self.pods, relist=[G.with_uid(G.at(self.pod, "1040"), uid)])),
                                       "k8s.pods")
                self.assertEqual(entry["unconverted"], {"out_of_scope": 1, "uid_invalid": 1})

    def test_events_inside_the_proof_are_withheld_never_complete(self):
        for kind, code in (("ADDED", "uid_invalid"), ("MODIFIED", "uid_invalid"), ("DELETED", "deleted_object_invalid")):
            for name, uid in MALFORMED.items():
                with self.subTest(kind=kind, uid=name):
                    obj = G.with_uid(G.at(self.pod, "1002"), uid)
                    conversion = self.convert(pods=G.stream(self.pods, [("1002", 50, obj, kind)]))
                    entry, batches = acquisition(conversion, "k8s.pods")
                    self.assertEqual(entry["unconverted"], {"out_of_scope": 1, code: 1})
                    self.assertEqual(outcomes(batches), [("partial", "changes_withheld"), ("partial", "continuity_lost")])
                    self.assertFalse([o for b in batches for o in b["observations"]
                                      if o["observation_kind"] == "k8s_object_deleted"])
            with self.subTest(kind=kind, uid="valid"):
                obj = G.with_uid(G.at(self.pod, "1002"), VALID)
                entry, batches = acquisition(self.convert(pods=G.stream(self.pods, [("1002", 50, obj, kind)])), "k8s.pods")
                self.assertEqual(entry["unconverted"], {"out_of_scope": 1})
                self.assertIn(("complete", None), outcomes(batches))

    def test_events_outside_the_proof_are_counted_and_contribute_nothing(self):
        for name, uid in MALFORMED.items():
            with self.subTest(uid=name):
                obj = G.with_uid(G.at(self.pod, "1008"), uid)
                entry, batches = acquisition(self.convert(pods=G.stream(self.pods, [("1008", 500, obj, "MODIFIED")])),
                                             "k8s.pods")
                self.assertEqual(entry["unconverted"], {"out_of_scope": 1, "uid_invalid": 1})
                self.assertEqual(outcomes(batches), [("empty", None), ("partial", "continuity_lost")])
                self.assertEqual(entry["observations"], 2)   # the two listed pods only

    def test_deployment_revision_tracking_never_shares_or_collides(self):
        pair = lambda a, b: G.stream([self.dep], [
            ("1002", 50, G.with_uid(G.revision(G.at(self.dep, "1002", name="a"), "3"), a), "MODIFIED"),
            ("1005", 300, G.with_uid(G.revision(G.at(self.dep, "1005", name="b"), "3"), b), "MODIFIED")])
        cases = {name: (uid, uid) for name, uid in MALFORMED.items()}
        cases["1 then True"] = (1, True)
        for name, (a, b) in cases.items():
            with self.subTest(case=name):
                entry, batches = acquisition(self.convert(deployments=pair(a, b)), "k8s.deployments")
                self.assertEqual(entry["unconverted"], {"uid_invalid": 2})
                self.assertNotIn(("complete", None), outcomes(batches))
        with self.subTest(case="valid pair, unchanged"):
            entry, _ = acquisition(self.convert(deployments=pair(VALID, VALID)), "k8s.deployments")
            self.assertEqual(entry["unconverted"], {"rollout_replicaset_missing": 1, "no_new_revision": 1})

    def test_deployment_list_items(self):
        for name, uid in MALFORMED.items():
            with self.subTest(uid=name):
                entry, _ = acquisition(self.convert(deployments=G.stream([G.with_uid(self.dep, uid)])), "k8s.deployments")
                self.assertEqual(entry["unconverted"], {"uid_invalid": 1})

    def test_a_deleted_event_with_an_empty_string_uid_is_refused_without_an_exception(self):
        obj = G.with_uid(G.at(self.pod, "1002"), "")
        entry, _ = acquisition(self.convert(pods=G.stream(self.pods, [("1002", 50, obj, "DELETED")])), "k8s.pods")
        self.assertEqual(entry["unconverted"], {"out_of_scope": 1, "deleted_object_invalid": 1})


class Recordings05to08(unittest.TestCase):
    """Public ``convert`` on quiet sessions 0.5 to 0.8 whose Pod or Deployment streams are replaced."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="ca-g13-f6-sessions-"))
        cls.base = G.base_sessions(cls.tmp)
        it = G.items()
        cls.pod, cls.dep = it["pods"][0], it["deployments"][0]

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, True)

    def convert(self, version, **streams):
        conversion = K.convert(G.into(self.base[version], tempdir(self), streams), REGISTRY[version])
        self.assertNotIn(PLANTED, json.dumps(conversion.report) + json.dumps(conversion.batch_records))
        return conversion

    def test_a_relisted_object_without_an_identity_is_never_harmless(self):
        cases = {name: (uid, uid) for name, uid in MALFORMED.items()}
        cases["1 then True"] = (1, True)
        for version in ("0.5", "0.6", "0.7", "0.8"):
            for name, (a, b) in cases.items():
                with self.subTest(version=version, case=name):
                    entries = G.stream([G.with_uid(self.dep, a)], relist=[G.with_uid(G.at(self.dep, "1040"), b)])
                    entry, batches = acquisition(self.convert(version, deployments=entries), "k8s.deployments")
                    self.assertEqual(entry["unconverted"], {"uid_invalid": 2})
                    if version != "0.5":
                        self.assertEqual(entry["classified"], {})
                        self.assertEqual(entry["classified_items"], [])
                        self.assertEqual(outcomes(batches), [("partial", "changes_withheld")])
            if version != "0.5":
                with self.subTest(version=version, case="valid, unchanged"):
                    entries = G.stream([self.dep], relist=[G.at(self.dep, "1040")])
                    entry, batches = acquisition(self.convert(version, deployments=entries), "k8s.deployments")
                    self.assertEqual(entry["unconverted"], {})
                    self.assertIn([self.dep["metadata"]["uid"], "1040", "LISTED", "listed_state"], entry["classified_items"])
                    self.assertNotIn(("partial", "changes_withheld"), outcomes(batches))

    def test_pod_list_items_and_events_are_withheld(self):
        for version in ("0.5", "0.6", "0.7", "0.8"):
            for name, uid in MALFORMED.items():
                for where in ("list", "event"):
                    with self.subTest(version=version, uid=name, where=where):
                        pods = G.stream([G.with_uid(self.pod, uid)]) if where == "list" else \
                            G.stream([], [("1002", 50, G.with_uid(G.at(self.pod, "1002"), uid), "ADDED")])
                        entry, batches = acquisition(self.convert(version, pods=pods), "k8s.pods")
                        self.assertEqual(entry["unconverted"], {"uid_invalid": 1})
                        self.assertNotIn(("complete", None), outcomes(batches))

    def test_a_pod_without_an_identity_makes_log_coverage_unprovable(self):
        for version in ("0.5", "0.6", "0.8"):
            for name, uid in MALFORMED.items():
                with self.subTest(version=version, uid=name):
                    conversion = self.convert(version, pods=G.stream([G.with_uid(self.pod, uid)]))
                    _, batches = acquisition(conversion, "k8s.pods.log")
                    self.assertEqual(outcomes(batches), [("partial", "continuity_unproven")])
                    report = conversion.report["pod_logs"]
                    self.assertEqual((report["coverage_proven"], report["basis_emitted"],
                                      report["not_emitted_because"], report["pod_objects_identity_invalid"]),
                                     (False, False, "pod_identity_invalid", 1))
                    self.assertEqual(report["gaps"], [])
            with self.subTest(version=version, uid="valid, unchanged"):
                conversion = self.convert(version, pods=G.stream([G.with_uid(self.pod, VALID)]))
                report = conversion.report["pod_logs"]
                self.assertEqual(report["gaps"], [[VALID, "checkout-api", "not_collected"]])
                self.assertNotIn("pod_objects_identity_invalid", report)
            with self.subTest(version=version, uid="no pod, unchanged"):
                conversion = self.convert(version, pods=G.stream([]))
                self.assertEqual(outcomes(acquisition(conversion, "k8s.pods.log")[1]), [("empty", None)])
                self.assertNotIn("pod_objects_identity_invalid", conversion.report["pod_logs"])

    def test_configmap_projections_without_a_string_uid_are_refused_as_a_whole(self):
        for name, uid in MALFORMED.items():
            if name == "string outside the rule":
                continue   # a bounded string; the ConfigMap projection rule is unchanged (not part of F6)
            with self.subTest(uid=name):
                entries = G.entries_of(self.base["0.8"], "configmaps-1")
                listing = next(e for e in entries if e["type"] == "list")
                listing["items"][0] = G.with_uid(listing["items"][0], uid)
                with self.assertRaises(K.RecordingError) as caught:
                    self.convert("0.8", **{"configmaps-1": entries})
                self.assertEqual(caught.exception.code, "recording_stream_invalid")


class SeparateFindingF7(unittest.TestCase):
    """G13-F7 (outside the UID family; recorded, not corrected): a list-valued item ``resourceVersion`` with a
    valid UID still raises ``TypeError`` at duplicate detection. Pinned so that a change is deliberate."""

    def test_unhashable_item_resource_version_is_pinned(self):
        pod = G.items()["pods"][0]
        pod["metadata"]["resourceVersion"] = ["990"]
        with self.assertRaises(TypeError):
            K.convert(G.record(tempdir(self), pods=G.stream([pod])), REGISTRY["0.4"])


if __name__ == "__main__":
    unittest.main()
