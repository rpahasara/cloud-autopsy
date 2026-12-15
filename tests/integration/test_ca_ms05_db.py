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

    def step(self, b, fixture, grants=None, profiles=None, db=None, policy=None):
        return platform_worker.process_one(db or self.worker, b.tenant_id, "worker-m5", self.runtime, self.reg,
                                           {self.manifest.digest: self.manifest},
                                           {"k8s-core": "k8s-core-fixture-" + fixture.replace("_", "-")},
                                           profiles={"k8s": KP.PROFILE} if profiles is None else profiles,
                                           grants=grants or {}, retry_policy=policy)

    def count_jobs(self, b):
        with tenancy.tenant_transaction(self.worker, b.tenant_id):
            return self.worker.one("SELECT count(*) FROM ca_platform.job")[0]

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
        self.assertEqual((s["state"], s["retryable"]), ("failed", False))  # CA5-GPT-003: final in 0.2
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


class EnqueueCorrectnessDbTests(Ms05Case):
    """CA5-GPT-001 against PostgreSQL: nothing pending is removed before the durable enqueue."""

    def sched(self, b, now=1_000_000, seed=0, **kw):
        s = SCH.Scheduler(lambda: now, seed=seed, **kw)
        s.add_plan(SCH.ScanPlan(b.tenant_id, b.binding_id, ("team-a",), (SCH.Group("all", (POD,), 60_000),)))
        return s

    def make(self, b):
        return lambda req, job_id: self.job(b, list(req.resource_types), subs=req.sub_scopes, job_id=job_id)

    def test_job_construction_failure_then_one_job(self):
        b = self.tenant()
        s = self.sched(b)

        def broken(req, job_id):
            raise RuntimeError("synthetic job construction failure")
        self.assertEqual(SCH.dispatch(self.app, s, broken), [])
        self.assertEqual(self.count_jobs(b), 0)
        [(req, _job_id, created)] = SCH.dispatch(self.app, s, self.make(b))
        self.assertEqual((req.idempotency_key, created), (f"scan:{b.binding_id}:all:16", True))
        self.assertEqual(self.count_jobs(b), 1)

    def test_refused_enqueue_keeps_the_request_pending(self):
        b = self.tenant()
        s = self.sched(b)
        [req] = s.plan_round()
        other = self.job(b, [SVC], job_id=str(uuid.uuid4()))  # the same key already names a different job
        queue.enqueue(self.app, b.tenant_id, b.binding_id, "adapter.acquire", req.idempotency_key, other.document,
                      max_attempts=5)
        self.assertEqual(SCH.dispatch(self.app, s, self.make(b)), [])
        self.assertEqual(s.failures, {req.idempotency_key: (1, "QueueError")})
        self.assertEqual(s.slot[(b.binding_id, "all")], 16)  # still due: never silently skipped
        self.assertEqual(self.count_jobs(b), 1)                # the existing job is not replaced

    def test_interruption_after_enqueue_before_acknowledgement(self):
        b = self.tenant()
        s1 = self.sched(b, seed=1)
        [req] = s1.plan_round()
        job = self.make(b)(req, SCH.request_job_id(req))
        first, created = queue.enqueue(self.app, b.tenant_id, b.binding_id, "adapter.acquire", req.idempotency_key,
                                       job.document, max_attempts=5)
        self.assertTrue(created)
        # the process stops here; a restarted scheduler in the same interval re-plans the same slot
        s2 = self.sched(b, now=1_010_000, seed=42)
        [(r2, j2, c2)] = SCH.dispatch(self.app, s2, self.make(b))
        self.assertEqual((r2.idempotency_key, j2, c2), (req.idempotency_key, first, False))
        self.assertEqual(self.count_jobs(b), 1)
        self.assertEqual(s2.slot[(b.binding_id, "all")], 17)


class TargetedBackpressureDbTests(Ms05Case):
    """CA5-GPT-002 against PostgreSQL. In-process limits of one scheduler; not distributed limits."""

    def test_sustained_targeted_load_saturation_and_recovery(self):
        b = self.tenant()
        clock = [1_000_000]
        s = SCH.Scheduler(lambda: clock[0], high_watermark=3, low_watermark=1, per_tenant_burst=1)
        s.add_plan(SCH.ScanPlan(b.tenant_id, b.binding_id, ("team-a",),
                                (SCH.Group("pods", (POD,), 600_000), SCH.Group("svc", (SVC,), 600_000))))
        make = lambda req, job_id: self.job(b, list(req.resource_types), subs=req.sub_scopes, job_id=job_id)  # noqa: E731
        accepted, kinds = [], []
        for n in range(6):
            d = s.request_targeted(b.binding_id, [DEP], ["team-a"])
            self.assertIn(d.status, ("pending", "coalesced"))
            if d.status == "pending":
                accepted.append(d.request.idempotency_key)
            kinds += [r.kind for r, _j, _c in SCH.dispatch(self.app, s, make)]
            clock[0] += SCH.COALESCE_WINDOW_MS
        self.assertEqual(self.count_jobs(b), 3)          # saturated at the high watermark
        self.assertTrue(s.pressure[b.tenant_id])
        self.assertIn("full_scan", kinds)                # scans were not starved by targeted demand
        self.assertGreater(len(s.targeted), 0)           # the rest wait, accepted and pending
        # drain below the low watermark: the held requests are enqueued, none was dropped
        for job in queue.claim(self.worker, b.tenant_id, "drain", ["adapter.acquire"], limit=2):
            queue.complete(self.worker, job)
        for _ in range(10):
            SCH.dispatch(self.app, s, make)
            for job in queue.claim(self.worker, b.tenant_id, "drain", ["adapter.acquire"], limit=10):
                queue.complete(self.worker, job)
        with tenancy.tenant_transaction(self.worker, b.tenant_id):
            keys = {r[0] for r in self.worker.run("SELECT idempotency_key FROM ca_platform.job")}
        self.assertTrue(set(accepted) <= keys, sorted(set(accepted) - keys))
        self.assertEqual(s.targeted, {})

    def test_pressure_on_one_tenant_does_not_hold_another(self):
        busy, quiet = self.tenant(), self.tenant()
        s = SCH.Scheduler(lambda: 1_000_000, high_watermark=2, low_watermark=0)
        for t in (busy, quiet):
            s.add_plan(SCH.ScanPlan(t.tenant_id, t.binding_id, ("team-a",), (SCH.Group("all", (POD,), 60_000),)))
        for n in range(2):
            queue.enqueue(self.app, busy.tenant_id, busy.binding_id, "synthetic.echo", f"busy{n}", {"n": n})
        bindings = {busy.binding_id: busy, quiet.binding_id: quiet}
        make = lambda req, job_id: self.job(bindings[req.binding_id], list(req.resource_types), job_id=job_id)  # noqa: E731
        out = SCH.dispatch(self.app, s, make)
        self.assertEqual([r.tenant_id for r, _j, _c in out], [quiet.tenant_id])
        self.assertEqual(s.counters.deferred_backpressure, 1)


class RetryBudgetDbTests(Ms05Case):
    """CA5-GPT-003 in the real worker and queue path (durable attempts, database clock)."""

    FAST = SCH.RetryPolicy(max_attempts=3, max_total_ms=600_000, base_ms=0, cap_ms=0)  # zero delay: re-claimable

    def test_persistent_transport_failure_ends_at_the_attempt_budget_across_restarts(self):
        b = self.tenant()
        job_id = self.enqueue(b, self.job(b, [SVC]), max_attempts=10)
        out = []
        for _ in range(3):  # each step is a fresh worker connection with a fresh policy object
            db = self.fx.connect("ca_worker")
            s = self.step(b, "api_unavailable", db=db,
                          policy=SCH.RetryPolicy(max_attempts=3, max_total_ms=600_000, base_ms=0, cap_ms=0))
            out.append((s["attempts"], s["error"], s["state"]))
            db.close()
        self.assertEqual(out, [(1, "acquisition_api_unavailable", "queued"), (2, "acquisition_api_unavailable", "queued"),
                               (3, "retry_budget_exhausted", "failed")])
        self.assertEqual(tuple(self.job_row(b, job_id)[:3]), ("failed", "retry_budget_exhausted", 3))

    def test_retry_after_beyond_the_duration_budget_is_final(self):
        b = self.tenant()
        job_id = self.enqueue(b, self.job(b, [DEP]), max_attempts=10)
        s = self.step(b, "throttled", policy=SCH.RetryPolicy(max_attempts=10, max_total_ms=3_000))
        self.assertEqual((s["error"], s["cause"], s["state"], s["retryable"]),
                         ("retry_budget_exhausted", "acquisition_throttled", "failed", False))
        self.assertEqual(tuple(self.job_row(b, job_id)[:2]), ("failed", "retry_budget_exhausted"))

    def test_duration_budget_is_measured_by_the_database_clock(self):
        b = self.tenant()
        job_id = self.enqueue(b, self.job(b, [SVC]), max_attempts=10)
        policy = SCH.RetryPolicy(max_attempts=10, max_total_ms=1_500, base_ms=0, cap_ms=0)
        self.assertEqual(self.step(b, "api_unavailable", policy=policy)["state"], "queued")
        time.sleep(1.7)  # the job is now older than the whole budget
        s = self.step(b, "api_unavailable", db=self.fx.connect("ca_worker"), policy=policy)
        self.assertEqual((s["attempts"], s["error"], s["state"]), (2, "retry_budget_exhausted", "failed"))
        self.assertEqual(self.job_row(b, job_id)[0], "failed")

    def test_a_retry_claimed_after_the_duration_budget_does_not_run(self):
        # CA-MS-05 final check: the retry is scheduled inside the budget, the worker is delayed and restarted,
        # and the next claim comes after the budget expired. The adapter must not start (here the fixture
        # would succeed and publish an acquisition); the job fails final and nothing is recorded.
        b = self.tenant()
        job_id = self.enqueue(b, self.job(b, [SVC]), max_attempts=10)
        policy = SCH.RetryPolicy(max_attempts=10, max_total_ms=1_500, base_ms=0, cap_ms=0)
        first = self.step(b, "api_unavailable", policy=policy)
        self.assertEqual((first["attempts"], first["state"]), (1, "queued"))  # legitimately scheduled
        time.sleep(1.7)  # the worker is delayed past the whole budget
        restarted = self.fx.connect("ca_worker")
        s = self.step(b, "core_inventory", db=restarted, policy=policy)
        restarted.close()
        self.assertEqual((s["attempts"], s["outcome"], s["error"], s["state"], s["admission"], s["process"]),
                         (2, "failed", "retry_budget_exhausted", "failed", "refused", None))
        self.assertEqual(tuple(self.job_row(b, job_id)[:3]), ("failed", "retry_budget_exhausted", 2))
        self.assertEqual(self.events(b), [])
        with tenancy.tenant_transaction(self.app, b.tenant_id):
            self.assertEqual(self.app.one("SELECT count(*) FROM ca_platform.resource_identity")[0], 0)

    def test_a_retry_claimed_inside_the_duration_budget_runs(self):
        b = self.tenant()
        job_id = self.enqueue(b, self.job(b, [SVC]), max_attempts=10)
        policy = SCH.RetryPolicy(max_attempts=10, max_total_ms=600_000, base_ms=0, cap_ms=0)
        self.assertEqual(self.step(b, "api_unavailable", policy=policy)["state"], "queued")
        s = self.step(b, "core_inventory", db=self.fx.connect("ca_worker"), policy=policy)
        self.assertEqual((s["attempts"], s["outcome"], s["state"]), (2, "complete", "succeeded"))
        self.assertEqual(self.job_row(b, job_id)[0], "succeeded")
        self.assertEqual([e for e, _ in self.events(b)], ["acquisition.completed"])

    def test_crash_counts_as_an_attempt_against_the_budget(self):
        b = self.tenant()
        self.enqueue(b, self.job(b, [SVC]), max_attempts=10)
        crashed = self.fx.connect("ca_worker")
        queue.claim(crashed, b.tenant_id, "crashed", ["adapter.acquire"], lease_seconds=1)
        crashed.close()
        time.sleep(1.5)
        s = self.step(b, "api_unavailable", policy=SCH.RetryPolicy(max_attempts=2, base_ms=0, cap_ms=0))
        self.assertEqual((s["attempts"], s["error"], s["state"]), (2, "retry_budget_exhausted", "failed"))

    def test_authorization_failure_is_final_at_once(self):
        b = self.tenant()
        job_id = self.enqueue(b, self.job(b, [SVC]), max_attempts=5)
        s = self.step(b, "permission_denied", policy=self.FAST)  # team-a services: 403 at list time
        self.assertEqual((s["error"], s["state"], s["retryable"]), ("acquisition_not_authorized", "failed", False))
        self.assertEqual(tuple(self.job_row(b, job_id)[:3]), ("failed", "acquisition_not_authorized", 1))

    def test_configuration_error_is_final_at_once(self):
        b = self.tenant()
        job_id = self.enqueue(b, self.job(b, [POD]), max_attempts=5)
        s = self.step(b, "core_inventory", profiles={}, policy=self.FAST)
        self.assertEqual((s["error"], s["state"], s["retryable"]), ("manifest_invalid", "failed", False))
        self.assertEqual(tuple(self.job_row(b, job_id)[:3]), ("failed", "manifest_invalid", 1))

    def test_partial_acquisition_with_a_throttled_scope_is_recorded_not_retried(self):
        b = self.tenant()
        job_id = self.enqueue(b, self.job(b, [POD, DEP]), max_attempts=5)
        s = self.step(b, "throttled_partial", policy=self.FAST)
        self.assertEqual((s["outcome"], s["state"], s["gaps"]), ("partial", "succeeded", 1))
        [(etype, payload)] = self.events(b)
        self.assertEqual(etype, "acquisition.partial")
        self.assertEqual(payload["gaps"], [{"type": DEP, "sub_scope": "team-a", "reason": "throttled"}])
        self.assertFalse(payload["complete_coverage_asserted"])
        self.assertEqual(self.job_row(b, job_id)[0], "succeeded")

    def test_stale_lease_is_still_refused_on_the_retry_path(self):
        b = self.tenant()
        job_id = self.enqueue(b, self.job(b, [SVC]), max_attempts=5)
        [j] = queue.claim(self.worker, b.tenant_id, "late", ["adapter.acquire"], lease_seconds=1)
        time.sleep(1.5)
        self.assertEqual(platform_worker._retry_v2(self.worker, j, "acquisition_api_unavailable", self.FAST)[0],
                         "stale")
        self.assertEqual(tuple(self.job_row(b, job_id)[:3]), ("leased", None, 1))


if __name__ == "__main__":
    unittest.main()
