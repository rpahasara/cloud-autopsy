"""CA-MS-05 P3 (C2): change continuity of the Kubernetes adapter. Recorded synthetic fixtures only.

resourceVersions are opaque here: tests use non-numeric values to show nothing compares or orders them.
A failed, throttled or incomplete scan never implies deletion; inferred changes are labelled as such.
"""

import json
import unittest

import ca_ms05_support as T

F, C = T.F, T.C
POD = T.POD


def watch_job(types=(POD,), subs=("team-a",), window=20_000):
    return T.job(list(types), subs=subs, mode="watch", window=window)


def pod(name, uid, rv, phase="Running", ns="team-a", **kw):
    return F.obj(POD, name, ns, uid, rv, spec={"nodeName": "node-1"}, status={"phase": phase}, **kw)


def run(builder, j=None):
    j = j or watch_job()
    doc, tr = T.acquire(builder.build(), j)
    return T.validate(doc, j), doc, tr


def changes(res):
    return [(c.change, c.basis, c.identity.car.rsplit(":", 1)[1], c.segment) for c in res.changes]


class BaselineTests(unittest.TestCase):
    def test_initial_baseline_with_pagination_and_opaque_rvs(self):
        pods = [pod(f"p{i}", f"u{i}", f"rv-{i}") for i in range(5)]
        b = F.Builder("b", "paged").list(POD, "team-a", pods, "coll-A", page_size=2)
        res, doc, tr = run(b, T.job([POD]))
        self.assertEqual((res.status, len(res.resources)), ("complete", 5))
        self.assertEqual(len(tr.requests), 3)

    def test_inconsistent_pages_restart_then_fail_closed(self):
        pods = [pod(f"p{i}", f"u{i}", "x") for i in range(4)]
        b = F.Builder("b", "rv changes between pages")
        for _ in range(4):  # every attempt sees pages from two different collection versions
            b.list(POD, "team-a", pods, None, page_size=2, page_rvs=["A", "B"])
        res, doc, _ = run(b, T.job([POD]))
        self.assertEqual(res.gaps, ((POD, "team-a", "resource_version_expired"),))
        self.assertEqual(res.resources, ())  # a partial list is never reported as inventory
        self.assertEqual(doc["diagnostics"]["list_restarts"], 3)

    def test_inconsistent_pages_recover_on_restart(self):
        pods = [pod(f"p{i}", f"u{i}", "x") for i in range(4)]
        b = F.Builder("b", "one restart").list(POD, "team-a", pods, None, page_size=2, page_rvs=["A", "B"])
        b.list(POD, "team-a", pods, "C", page_size=2)
        res, doc, _ = run(b, T.job([POD]))
        self.assertEqual((res.status, len(res.resources), doc["diagnostics"]["list_restarts"]), ("complete", 4, 1))

    def test_pagination_loop_is_detected(self):
        b = F.Builder("b", "loop")
        body = {"apiVersion": "v1", "kind": "PodList", "metadata": {"resourceVersion": "7", "continue": "same"},
                "items": []}
        b.add(F.list_key(POD, "team-a"), {"status": 200, "body": body})
        for _ in range(3):
            b.add(F.list_key(POD, "team-a", token="same"), {"status": 200, "body": body})
        res, _, _ = run(b, T.job([POD]))
        self.assertEqual(res.gaps, ((POD, "team-a", "invalid_response"),))

    def test_expired_continue_token_relists(self):
        pods = [pod(f"p{i}", f"u{i}", "x") for i in range(2)]
        b = F.Builder("b", "410 on continue")
        b.add(F.list_key(POD, "team-a"), {"status": 200, "body": {
            "apiVersion": "v1", "kind": "PodList", "metadata": {"resourceVersion": "1", "continue": "t1"},
            "items": pods[:1]}})
        b.status(F.list_key(POD, "team-a", token="t1"), 410)
        b.list(POD, "team-a", pods, "2")
        res, doc, _ = run(b, T.job([POD]))
        self.assertEqual((res.status, len(res.resources), doc["diagnostics"]["list_restarts"]), ("complete", 2, 1))

    def test_duplicate_uid_in_list_and_foreign_namespace_are_invalid(self):
        p = pod("p", "u1", "1")
        b = F.Builder("b", "dup").list(POD, "team-a", [p, p], "1")
        self.assertEqual(run(b, T.job([POD]))[0].gaps, ((POD, "team-a", "invalid_response"),))
        b = F.Builder("b", "foreign").list(POD, "team-a", [pod("p", "u1", "1", ns="kube-system")], "1")
        res = run(b, T.job([POD]))[0]
        self.assertEqual((res.gaps, res.resources), (((POD, "team-a", "invalid_response"),), ()))


class WatchTests(unittest.TestCase):
    def test_observed_added_modified_deleted_with_bookmark_duplicate_and_resume(self):
        j = watch_job()
        doc, tr = T.acquire(T.scenario("watch_changes"), j)
        res = T.validate(doc, j)
        self.assertEqual(res.status, "complete")
        self.assertEqual(res.coverage, ((POD, "team-a", "event_continuity"),))
        self.assertEqual(changes(res), [("added", "observed", "uid-pod-team-a-web-6d4f-c", 0),
                                        ("modified", "observed", "uid-pod-team-a-web-6d4f-c", 0),
                                        ("deleted", "observed", "uid-pod-team-a-web-6d4f-b", 0)])
        self.assertEqual(doc["diagnostics"]["duplicates"], 1)
        # the bookmark advanced the resume point; the watch resumed from it after the clean close
        self.assertIn("/api/v1/namespaces/team-a/pods?watch=1&resourceVersion=1003&allowWatchBookmarks=true",
                      [F.request_key(p) for p in tr.requests])
        names = {r.native["metadata"]["name"] for r in res.resources}
        self.assertEqual(names, {"web-6d4f-a", "web-6d4f-c"})
        mod = next(r for r in res.resources if r.native["metadata"]["name"] == "web-6d4f-c")
        self.assertEqual(mod.operation, "k8s.watch_pods")

    def test_expired_watch_relists_and_infers_never_observes(self):
        j = watch_job()
        doc, _ = T.acquire(T.scenario("continuity_gap"), j)
        res = T.validate(doc, j)
        self.assertEqual(res.status, "partial")
        self.assertEqual(res.gaps, ((POD, "team-a", "continuity_gap"),))
        self.assertEqual(res.coverage, ((POD, "team-a", "full_scan"),))
        self.assertEqual(sorted(changes(res)), sorted([
            ("deleted", "inferred", "uid-pod-team-a-web-6d4f-a", 1),
            ("added", "inferred", "uid-pod-team-a-web-6d4f-a-2", 1),   # recreated: same name, new UID
            ("modified", "inferred", "uid-pod-team-a-web-6d4f-b", 1)]))
        self.assertFalse(any(c.basis == "observed" for c in res.changes))

    def test_out_of_order_event_is_a_continuity_gap(self):
        p1 = pod("p1", "u1", "a")
        b = F.Builder("b", "modified before added").list(POD, "team-a", [p1], "c0")
        b.watch(POD, "team-a", "c0", [F.event("MODIFIED", pod("p9", "u9", "z"))], end="close")
        b.list(POD, "team-a", [p1], "c1")
        res, doc, _ = run(b)
        self.assertEqual(res.gaps, ((POD, "team-a", "continuity_gap"),))
        self.assertEqual(res.changes, ())  # nothing differs after the relist: nothing is inferred
        self.assertEqual(doc["diagnostics"]["ordering_anomalies"], 1)

    def test_event_after_delete_is_an_anomaly(self):
        p1 = pod("p1", "u1", "a")
        b = F.Builder("b", "after delete").list(POD, "team-a", [p1], "c0")
        b.watch(POD, "team-a", "c0", [F.event("DELETED", pod("p1", "u1", "b")),
                                      F.event("MODIFIED", pod("p1", "u1", "c"))], end="close")
        b.list(POD, "team-a", [], "c1")
        res, doc, _ = run(b)
        self.assertEqual([c[:2] for c in changes(res)], [("deleted", "observed")])
        self.assertIn((POD, "team-a", "continuity_gap"), res.gaps)

    def test_deletion_and_recreation_are_two_identities(self):
        old, new = pod("web", "uid-old", "1"), pod("web", "uid-new", "3")
        b = F.Builder("b", "recreate").list(POD, "team-a", [old], "c0")
        b.watch(POD, "team-a", "c0", [F.event("DELETED", pod("web", "uid-old", "2")), F.event("ADDED", new)])
        res, _, _ = run(b)
        self.assertEqual([(c[0], c[2]) for c in changes(res)], [("deleted", "uid-old"), ("added", "uid-new")])
        self.assertEqual(len({c.identity.car for c in res.changes}), 2)

    def test_failed_relist_infers_nothing(self):
        b = F.Builder("b", "relist denied").list(POD, "team-a", [pod("p1", "u1", "a")], "c0")
        b.watch(POD, "team-a", "c0", [F.expired()], end="close")
        b.status(F.list_key(POD, "team-a"), 403)
        res, _, _ = run(b)
        self.assertEqual(set(res.gaps), {(POD, "team-a", "continuity_gap"), (POD, "team-a", "permission_denied")})
        self.assertEqual((res.changes, res.coverage), ((), ()))

    def test_permission_revoked_mid_watch_keeps_observations_and_infers_no_deletion(self):
        j = T.job([POD, T.SVC], subs=("team-a",), mode="watch", window=20_000)
        doc, _ = T.acquire(T.scenario("permission_denied"), j)
        res = T.validate(doc, j)
        self.assertEqual(res.status, "partial")
        self.assertEqual(set(res.gaps), {(POD, "team-a", "permission_denied"), (T.SVC, "team-a", "permission_denied")})
        self.assertEqual(res.coverage, ())
        self.assertEqual(len(res.resources), 2)
        self.assertFalse(any(c.change == "deleted" for c in res.changes))

    def test_watch_throttled_respects_retry_after(self):
        b = F.Builder("b", "429 watch").list(POD, "team-a", [pod("p1", "u1", "a")], "c0")
        b.watch(POD, "team-a", "c0", [], status=429, headers={"retry-after": "3"})
        res, doc, _ = run(b)
        self.assertEqual(res.status, "complete")  # the window continued after the wait
        self.assertEqual(doc["diagnostics"]["retry_after_ms"], 3000)

    def test_interrupted_connection_resumes_from_last_rv(self):
        p1 = pod("p1", "u1", "a")
        b = F.Builder("b", "drop").list(POD, "team-a", [p1], "c0")
        b.watch(POD, "team-a", "c0", [F.event("MODIFIED", pod("p1", "u1", "b"))], end="drop")
        b.watch(POD, "team-a", "b", [F.event("MODIFIED", pod("p1", "u1", "c"))], end="idle")
        res, doc, _ = run(b)
        self.assertEqual([c[:2] for c in changes(res)], [("modified", "observed"), ("modified", "observed")])
        self.assertEqual(res.coverage, ((POD, "team-a", "event_continuity"),))
        self.assertGreaterEqual(doc["diagnostics"]["watch_resumes"], 1)

    def test_repeated_expiry_bounds_relists(self):
        b = F.Builder("b", "expire forever").list(POD, "team-a", [], "c0")
        for n in range(1, 5):
            b.watch(POD, "team-a", f"c{n - 1}", [F.expired()], end="close")
            b.list(POD, "team-a", [], f"c{n}")
        res, _, _ = run(b)
        self.assertEqual(set(res.gaps), {(POD, "team-a", "continuity_gap"), (POD, "team-a", "limit_reached")})
        self.assertEqual(res.coverage, ())

    def test_malformed_event_and_oversized_line(self):
        b = F.Builder("b", "bad line").list(POD, "team-a", [], "c0")
        b.watch(POD, "team-a", "c0", [{"raw": "{not json"}], end="close")
        self.assertEqual(run(b)[0].gaps, ((POD, "team-a", "invalid_response"),))
        b = F.Builder("b", "long line").list(POD, "team-a", [], "c0")
        b.watch(POD, "team-a", "c0", [], end="too_long")
        self.assertEqual(run(b)[0].gaps, ((POD, "team-a", "limit_reached"),))

    def test_no_actor_is_inferred(self):
        j = watch_job()
        doc, _ = T.acquire(T.scenario("watch_changes"), j)
        text = json.dumps(doc)
        for word in ("managedFields", "manager", "actor", "user", "username"):
            self.assertNotIn(word, text)


class StreamIsolationTests(unittest.TestCase):
    def test_streams_are_independent(self):
        b = F.Builder("b", "two namespaces").list(POD, "team-a", [pod("p1", "u1", "a")], "c0")
        b.status(F.list_key(POD, "team-b"), 403)
        j = T.job([POD], subs=("team-a", "team-b"), mode="watch", window=20_000)
        doc, _ = T.acquire(b.build(), j)
        res = T.validate(doc, j)
        self.assertEqual(res.coverage, ((POD, "team-a", "event_continuity"),))
        self.assertEqual(res.gaps, ((POD, "team-b", "permission_denied"),))


if __name__ == "__main__":
    unittest.main()
