"""CA-MS-05 against a real disposable PostgreSQL: Kubernetes adapter job processing (ING-004) and
scheduling, throttling, backpressure and fairness on the existing queue and outbox (ING-019).

Synthetic tenants and recorded synthetic fixtures only; no cluster is contacted. Each test uses its own
tenant. Delivery stays at-least-once: the crash test shows a job re-run after its lease expires.
"""

import os
import random
import threading
import time
import unittest
import uuid

import _db

if _db.AVAILABLE:
    from cloud_autopsy.app import k8s_profile as KP
    from cloud_autopsy.app import platform_worker
    from cloud_autopsy.app import scheduler as SCH
    from cloud_autopsy.core import identity as I
    from cloud_autopsy.core import protocol_v2 as P2
    from cloud_autopsy.db import queue, tenancy
    from cloud_autopsy.worker import runtime as RT
    from cloud_autopsy.worker.adapters.k8s_adapter import specs as S

CLUSTER = ("c1a55e00-0000-4000-8000-000000000001",)
POD, NODE, SVC, DEP = "k8s.core.pod", "k8s.core.node", "k8s.core.service", "k8s.apps.deployment"


@unittest.skipUnless(_db.AVAILABLE, _db.SKIP_REASON)
class Ms05Case(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fx = _db.Fixture()
        cls.admin = cls.fx.connect("ca_platform_admin")
        cls.app = cls.fx.connect("ca_platform_app")
        cls.worker = cls.fx.connect("ca_worker")
        cls.relay_db = cls.fx.connect("ca_relay")
        cls.reg = KP.load_registry()
        cls.manifest = KP.load_manifest(cls.reg)
        cls.runtime = RT.AdapterRuntime(allow_unsupported_platform=os.name != "posix")

    @classmethod
    def tearDownClass(cls):
        cls.fx.close()

    def tenant(self, subs=("team-a", "team-b")):
        b = I.Binding(str(uuid.uuid4()), str(uuid.uuid4()), "k8s", "fixture-synthetic", CLUSTER, frozenset(subs))
        tenancy.create_tenant(self.admin, b.tenant_id, "m5-" + b.tenant_id[:8])
        tenancy.create_binding(self.admin, b)
        return b

    def job(self, b, types, subs=("team-a",), mode="scan", window=0, scope="namespaced", grant=None, job_id=None,
            **limits):
        ops = [op for t in types for op in ((S.SPECS[t].list_operation, S.SPECS[t].watch_operation)
                                            if mode == "watch" else (S.SPECS[t].list_operation,))]
        return P2.authorize_job(self.manifest, self.reg, b, job_id or str(uuid.uuid4()), types, ops, subs,
                                limits={**self.manifest.limits, **limits}, acquisition_scope=scope, mode=mode,
                                watch_window_ms=window, grant=grant)

    def enqueue(self, b, job, key=None, max_attempts=1):
        return queue.enqueue(self.app, b.tenant_id, b.binding_id, "adapter.acquire", key or job.job_id,
                             job.document, max_attempts=max_attempts)[0]

    def step(self, b, fixture, grants=None, profiles=None, db=None):
        return platform_worker.process_one(db or self.worker, b.tenant_id, "worker-m5", self.runtime, self.reg,
                                           {self.manifest.digest: self.manifest},
                                           {"k8s-core": "k8s-core-fixture-" + fixture.replace("_", "-")},
                                           profiles={"k8s": KP.PROFILE} if profiles is None else profiles,
                                           grants=grants or {})

    def job_row(self, b, job_id):
        with tenancy.tenant_transaction(self.worker, b.tenant_id):
            return self.worker.run("SELECT state::text, last_error, attempts, "
                                   "EXTRACT(EPOCH FROM available_at - clock_timestamp()) FROM ca_platform.job "
                                   "WHERE job_id = CAST(:j AS uuid)", j=job_id)[0]  # a list: compare via tuple()

    def events(self, b):
        """The tenant's outbox events, read the way production reads them: through the relay role."""
        published = []
        queue.relay(self.relay_db, b.tenant_id, published.append)
        return [(e.event_type, e.payload) for e in published]


class JobProcessingTests(Ms05Case):
    def test_complete_scan_records_identities_and_one_event(self):
        b = self.tenant()
        types = [t for t in sorted(self.reg.types) if t != NODE]
        job_id = self.enqueue(b, self.job(b, types, subs=("team-a", "team-b")))
        s = self.step(b, "core_inventory")
        self.assertEqual((s["job_id"], s["outcome"], s["state"], s["resources"]), (job_id, "complete", "succeeded", 30))
        self.assertEqual(s["new_identities"], 30)
        self.assertGreater(s["relationships"], 30)
        [(etype, payload)] = self.events(b)
        self.assertEqual(etype, "acquisition.completed")
        self.assertEqual(payload["protocol"], "ca-adapter-protocol/0.2")
        self.assertEqual(payload["changes"], {"inferred": 0, "observed": 0})
        self.assertEqual(set(payload["relationships"]), {"declared", "inferred", "observed"})
        self.assertTrue(payload["complete_coverage_asserted"])
        with tenancy.tenant_transaction(self.app, b.tenant_id):
            cars = [r[0] for r in self.app.run("SELECT car FROM ca_platform.resource_identity")]
        self.assertEqual(len(cars), 30)
        self.assertTrue(all(c.startswith(f"car:k8s:fixture-synthetic:{CLUSTER[0]}/team-") for c in cars))

    def test_continuity_gap_is_a_partial_acquisition_with_inferred_changes(self):
        b = self.tenant()
        self.enqueue(b, self.job(b, [POD], mode="watch", window=20_000))
        s = self.step(b, "continuity_gap")
        self.assertEqual((s["outcome"], s["changes"]), ("partial", 3))
        [(etype, payload)] = self.events(b)
        self.assertEqual(etype, "acquisition.partial")
        self.assertEqual(payload["changes"], {"inferred": 3, "observed": 0})
        self.assertEqual(payload["gaps"], [{"type": POD, "sub_scope": "team-a", "reason": "continuity_gap"}])
        self.assertFalse(payload["complete_coverage_asserted"])

    def test_observed_changes(self):
        b = self.tenant()
        self.enqueue(b, self.job(b, [POD], mode="watch", window=20_000))
        s = self.step(b, "watch_changes")
        self.assertEqual((s["outcome"], s["changes"]), ("complete", 3))
        self.assertEqual(self.events(b)[0][1]["changes"], {"inferred": 0, "observed": 3})

    def test_cluster_scope_needs_a_trusted_grant(self):
        b = self.tenant()
        grant = P2.ClusterGrant(b.tenant_id, b.binding_id, frozenset({NODE}))
        job = self.job(b, [NODE], subs=(), scope="cluster", grant=grant)
        job_id = self.enqueue(b, job)
        s = self.step(b, "cluster_nodes")  # no grant configured for the worker
        self.assertEqual((s["outcome"], s["error"], s["retryable"]), ("invalid", "cluster_scope_not_granted", False))
        self.assertEqual(tuple(self.job_row(b, job_id)[:2]), ("failed", "cluster_scope_not_granted"))
        b2 = self.tenant()
        grant2 = P2.ClusterGrant(b2.tenant_id, b2.binding_id, frozenset({NODE}))
        self.enqueue(b2, self.job(b2, [NODE], subs=(), scope="cluster", grant=grant2))
        s = self.step(b2, "cluster_nodes", grants={b2.binding_id: grant2})
        self.assertEqual((s["outcome"], s["resources"]), ("complete", 2))

    def test_missing_profile_is_an_invalid_job(self):
        b = self.tenant()
        self.enqueue(b, self.job(b, [POD]))
        s = self.step(b, "core_inventory", profiles={})
        self.assertEqual((s["outcome"], s["error"]), ("invalid", "manifest_invalid"))

    def test_throttled_acquisition_retries_no_earlier_than_retry_after(self):
        b = self.tenant()
        job_id = self.enqueue(b, self.job(b, [DEP]), max_attempts=3)
        s = self.step(b, "throttled")
        self.assertEqual((s["outcome"], s["error"], s["state"]), ("failed", "acquisition_throttled", "queued"))
        state, error, attempts, wait = tuple(self.job_row(b, job_id))
        self.assertEqual((state, error, attempts), ("queued", "acquisition_throttled", 1))
        self.assertGreater(float(wait), 3.5)  # Retry-After: 5 s (the plain backoff would be 1 s)
        self.assertEqual(self.step(b, "throttled"), None)  # not claimable before then

    def test_persistent_failure_exhausts_attempts(self):
        b = self.tenant()
        job_id = self.enqueue(b, self.job(b, [SVC], subs=("team-b",)), max_attempts=1)
        s = self.step(b, "permission_denied")  # team-b services are not scripted: 404, a failed acquisition
        self.assertEqual(s["state"], "failed")
        self.assertEqual(tuple(self.job_row(b, job_id)[:2]), ("failed", "acquisition_resource_type_unsupported"))

    def test_output_limit_is_a_typed_retryable_gap(self):
        b = self.tenant()
        job = self.job(b, [POD], max_output_bytes=1500)
        job_id = self.enqueue(b, job, max_attempts=3)
        s = self.step(b, "core_inventory")
        # the adapter degrades to a typed limit_reached result instead of exceeding the limit
        self.assertEqual((s["acquisition"], s["error"]), ("failed", "acquisition_limit_reached"))
        self.assertEqual(self.job_row(b, job_id)[0], "queued")


class QueueDelayTests(Ms05Case):
    def test_explicit_delay_replaces_backoff_and_is_bounded(self):
        b = self.tenant()
        job_id, _ = queue.enqueue(self.app, b.tenant_id, b.binding_id, "synthetic.echo", "d1", {"n": 1}, max_attempts=5)
        [j] = queue.claim(self.worker, b.tenant_id, "w", ["synthetic.echo"])
        self.assertEqual(queue.fail(self.worker, j, "synthetic_error", delay_seconds=30), "queued")
        self.assertGreater(float(self.job_row(b, job_id)[3]), 25)
        for bad in (-1, queue.MAX_BACKOFF_SECONDS + 1, 1.5, True):
            with self.assertRaises(queue.QueueError):
                queue.fail(self.worker, j, "synthetic_error", delay_seconds=bad)

    def test_retry_budget_exhaustion_is_final(self):
        b = self.tenant()
        job_id, _ = queue.enqueue(self.app, b.tenant_id, b.binding_id, "synthetic.echo", "r1", {"n": 1}, max_attempts=5)
        [j] = queue.claim(self.worker, b.tenant_id, "w", ["synthetic.echo"])
        with self.assertRaises(queue.QueueError):
            queue.fail(self.worker, j, "retry_budget_exhausted", retryable=True)
        self.assertEqual(queue.fail(self.worker, j, "retry_budget_exhausted", retryable=False), "failed")
        self.assertEqual(tuple(self.job_row(b, job_id)[:2]), ("failed", "retry_budget_exhausted"))


class SchedulingTests(Ms05Case):
    def make_job(self, bindings):
        def make(req, job_id):
            b = bindings[req.binding_id]
            return self.job(b, list(req.resource_types), subs=req.sub_scopes, job_id=job_id)
        return make

    def test_dispatch_suppresses_duplicates_and_respects_backpressure(self):
        b = self.tenant()
        clock = lambda: 1_000_000  # noqa: E731
        s = SCH.Scheduler(clock, seed=2, high_watermark=2, low_watermark=0)
        s.add_plan(SCH.ScanPlan(b.tenant_id, b.binding_id, ("team-a",),
                                (SCH.Group("workloads", (POD, DEP), 60_000), SCH.Group("network", (SVC,), 60_000))))
        out1 = SCH.dispatch(self.app, s, self.make_job({b.binding_id: b}))
        out2 = SCH.dispatch(self.app, s, self.make_job({b.binding_id: b}))
        self.assertEqual([c for _r, _j, c in out1 + out2], [True, True])
        # a restarted scheduler re-plans the same slot: the queue returns the existing jobs
        s2 = SCH.Scheduler(clock, seed=2, high_watermark=50, low_watermark=10)
        s2.add_plan(s.plans[b.binding_id])
        again = SCH.dispatch(self.app, s2, self.make_job({b.binding_id: b})) + \
            SCH.dispatch(self.app, s2, self.make_job({b.binding_id: b}))
        self.assertEqual({j for _r, j, _c in again}, {j for _r, j, _c in out1 + out2})
        self.assertEqual([c for _r, _j, c in again], [False, False])
        # two queued jobs now reach the high watermark: the next due scan is deferred, not dropped
        s3 = SCH.Scheduler(lambda: 1_060_000, seed=2, high_watermark=2, low_watermark=0)
        s3.add_plan(s.plans[b.binding_id])
        self.assertEqual(SCH.dispatch(self.app, s3, self.make_job({b.binding_id: b})), [])
        self.assertEqual(s3.counters.deferred_backpressure, 2)  # both due groups wait; neither is dropped
        m = SCH.metrics(self.worker, [b.tenant_id])[b.tenant_id]
        self.assertEqual(m["depth"]["queued"], 2)
        self.assertGreaterEqual(m["oldest_job_age_seconds"], 0)

    def test_fair_claims_across_tenants_under_saturation(self):
        heavy, light = self.tenant(), self.tenant()
        for n in range(30):
            queue.enqueue(self.app, heavy.tenant_id, heavy.binding_id, "synthetic.echo", f"h{n}", {"n": n})
        for n in range(2):
            queue.enqueue(self.app, light.tenant_id, light.binding_id, "synthetic.echo", f"l{n}", {"n": n})
        w = SCH.FairWorker([heavy.tenant_id, light.tenant_id], per_tenant_limit=1, global_limit=2)
        done, rounds_until_light = {heavy.tenant_id: 0, light.tenant_id: 0}, None
        for rnd in range(40):
            for t in w.next_tenants():
                jobs = queue.claim(self.worker, t, "fair", ["synthetic.echo"])
                if not jobs:
                    continue
                w.started(t)
                queue.complete(self.worker, jobs[0])
                w.finished(t)
                done[t] += 1
            if done[light.tenant_id] == 2 and rounds_until_light is None:
                rounds_until_light = rnd + 1
        self.assertEqual(done, {heavy.tenant_id: 30, light.tenant_id: 2})
        self.assertLessEqual(rounds_until_light, 2)  # the light tenant is never starved by the heavy backlog

    def test_crash_after_claim_reruns_the_same_job_at_least_once(self):
        b = self.tenant()
        job_id = self.enqueue(b, self.job(b, [POD]), max_attempts=2)
        crashed = self.fx.connect("ca_worker")
        [first] = queue.claim(crashed, b.tenant_id, "crashed", ["adapter.acquire"], lease_seconds=1)
        crashed.close()
        time.sleep(1.5)
        s = self.step(b, "core_inventory")
        self.assertEqual((s["job_id"], s["outcome"], s["attempts"]), (job_id, "complete", 2))
        with self.assertRaises(queue.StaleLease):
            queue.complete(self.worker, first)

    def test_concurrent_workers_process_each_job_once_per_lease(self):
        b = self.tenant()
        ids = {self.enqueue(b, self.job(b, [POD])) for _ in range(6)}
        seen, errors, lock = [], [], threading.Lock()

        def work():
            db = self.fx.connect("ca_worker")
            try:
                while True:
                    s = self.step(b, "core_inventory", db=db)
                    if s is None:
                        return
                    with lock:
                        seen.append((s["job_id"], s["outcome"]))
            except Exception as exc:  # noqa: BLE001 - reported below
                errors.append(repr(exc))
            finally:
                db.close()
        threads = [threading.Thread(target=work) for _ in range(3)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(120)
        self.assertEqual(errors, [])
        self.assertEqual(sorted(j for j, _ in seen), sorted(ids))
        self.assertTrue(all(o == "complete" for _, o in seen))

    def test_retry_delay_from_policy_is_applied_by_the_queue(self):
        b = self.tenant()
        job_id, _ = queue.enqueue(self.app, b.tenant_id, b.binding_id, "synthetic.echo", "p1", {"n": 1}, max_attempts=5)
        [j] = queue.claim(self.worker, b.tenant_id, "w", ["synthetic.echo"])
        policy = SCH.RetryPolicy(max_attempts=5, max_total_ms=600_000, base_ms=1000, cap_ms=8000)
        delay = SCH.retry_delay_seconds(policy, 1, 0, 0, random.Random(3), retry_after="12")
        queue.fail(self.worker, j, "synthetic_error", delay_seconds=delay)
        self.assertGreater(float(self.job_row(b, job_id)[3]), 10)


if __name__ == "__main__":
    unittest.main()
