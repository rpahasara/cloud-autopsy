"""CA-MS-03 FND-008 against a real disposable PostgreSQL: job queue, leases, retries and transactional outbox.

Delivery is at-least-once; these tests show what is guaranteed (single claim per lease, stale acknowledgements
refused, bounded attempts, events only with completion, atomic publication) and also show the duplicate
execution that at-least-once allows. Each test uses its own synthetic tenant so tests cannot claim each
other's jobs. The end-to-end test runs the synthetic adapter through the worker runtime.
"""

import json
import threading
import time
import unittest
import uuid

import _db

VECTORS = _db.REPO / "src" / "cloud_autopsy" / "core" / "vectors"

if _db.AVAILABLE:
    from cloud_autopsy.app import platform_worker
    from cloud_autopsy.core import identity as I
    from cloud_autopsy.core import observability as O
    from cloud_autopsy.core import protocol as P
    from cloud_autopsy.core import registry as R
    from cloud_autopsy.db import queue, tenancy
    from cloud_autopsy.db.adapter import DbError
    from cloud_autopsy.worker import runtime as RT


def sqlstate(fn, *args, **kwargs):
    try:
        fn(*args, **kwargs)
    except DbError as exc:
        return exc.sqlstate
    return None


@unittest.skipUnless(_db.AVAILABLE, _db.SKIP_REASON)
class QueueTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fx = _db.Fixture()
        cls.admin = cls.fx.connect("ca_platform_admin")
        cls.app = cls.fx.connect("ca_platform_app")
        cls.worker = cls.fx.connect("ca_worker")
        cls.relay_db = cls.fx.connect("ca_relay")

    @classmethod
    def tearDownClass(cls):
        cls.fx.close()

    def tenant(self, sub_scopes=("default", "payments")):
        """A fresh synthetic tenant with one Kubernetes binding; returns the binding."""
        tenant_id, binding_id = str(uuid.uuid4()), str(uuid.uuid4())
        tenancy.create_tenant(self.admin, tenant_id, "t-" + tenant_id[:8])
        binding = I.Binding(tenant_id, binding_id, "k8s", "kind-synthetic", ("c0ffee00-0000-4000-8000-000000000001",),
                            frozenset(sub_scopes))
        tenancy.create_binding(self.admin, binding)
        return binding

    def echo(self, b, n, key=None, max_attempts=5):
        return queue.enqueue(self.app, b.tenant_id, b.binding_id, "synthetic.echo", f"echo-{n}" if key is None else key,
                             {"n": n}, max_attempts=max_attempts)

    def as_worker(self, tenant_id, sql, **params):
        with tenancy.tenant_transaction(self.worker, tenant_id):
            return self.worker.run(sql, **params)

    def test_enqueue_is_idempotent_and_typed(self):
        b = self.tenant()
        job_id, created = self.echo(b, 1, key="k1")
        self.assertEqual(self.echo(b, 1, key="k1"), (job_id, False))
        self.assertTrue(created)
        with self.assertRaises(queue.QueueError):
            self.echo(b, 2, key="k1")  # same key, different payload
        with self.assertRaises(queue.QueueError):
            queue.enqueue(self.app, b.tenant_id, b.binding_id, "shell.run", "k2", {"cmd": "id"})
        with self.assertRaises(queue.QueueError):
            queue.enqueue(self.app, b.tenant_id, b.binding_id, "synthetic.echo", "k3", {"n": 1.5})

    def test_payload_cannot_name_another_tenant_or_binding(self):
        a, other = self.tenant(), self.tenant()
        payload = {"kind": "job", "tenant_id": other.tenant_id, "binding_id": other.binding_id}
        with self.assertRaises(queue.QueueError):
            queue.enqueue(self.app, a.tenant_id, a.binding_id, "adapter.acquire", "x", payload)

    def test_claim_complete_outbox_and_relay(self):
        b = self.tenant()
        job_id, _ = self.echo(b, 7)
        [job] = queue.claim(self.worker, b.tenant_id, "worker-1", ["synthetic.echo"])
        self.assertEqual((job.job_id, job.payload, job.attempts), (job_id, {"n": 7}, 1))
        self.assertEqual(queue.claim(self.worker, b.tenant_id, "worker-2", ["synthetic.echo"]), [])
        queue.complete(self.worker, job, [("echo.done", {"n": 7})])
        published = []
        self.assertEqual(queue.relay(self.relay_db, b.tenant_id, published.append), 1)
        self.assertEqual([(e.job_id, e.event_type, e.payload) for e in published], [(job_id, "echo.done", {"n": 7})])
        self.assertEqual(queue.relay(self.relay_db, b.tenant_id, published.append), 0)
        stats = queue.stats(self.worker, b.tenant_id)
        self.assertEqual(stats["depth"], {"queued": 0, "leased": 0, "succeeded": 1, "failed": 0})

    def test_concurrent_workers_claim_each_job_exactly_once(self):
        b = self.tenant()
        expected = {self.echo(b, n)[0] for n in range(40)}
        claimed, errors = [], []
        lock = threading.Lock()

        def work(name):
            db = self.fx.connect("ca_worker")
            try:
                while True:
                    jobs = queue.claim(db, b.tenant_id, name, ["synthetic.echo"], limit=3)
                    if not jobs:
                        return
                    for job in jobs:
                        queue.complete(db, job)
                        with lock:
                            claimed.append(job.job_id)
            except Exception as exc:  # reported below; a thread must not swallow failures
                errors.append(repr(exc))

        threads = [threading.Thread(target=work, args=(f"worker-{n}",)) for n in range(6)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=120)
        self.assertEqual(errors, [])
        self.assertEqual(sorted(claimed), sorted(expected))  # every job once, none twice
        self.assertEqual(queue.stats(self.worker, b.tenant_id)["depth"]["succeeded"], 40)

    def test_expired_lease_is_reclaimed_and_the_stale_worker_is_refused(self):
        b = self.tenant()
        self.echo(b, 1)
        [first] = queue.claim(self.worker, b.tenant_id, "worker-a", ["synthetic.echo"], lease_seconds=1)
        time.sleep(1.5)
        other = self.fx.connect("ca_worker")
        [second] = queue.claim(other, b.tenant_id, "worker-b", ["synthetic.echo"], lease_seconds=60)
        self.assertEqual(second.job_id, first.job_id)
        self.assertEqual(second.attempts, 2)
        self.assertNotEqual(second.lease_token, first.lease_token)
        with self.assertRaises(queue.StaleLease):
            queue.complete(self.worker, first, [("echo.done", {"n": 1})])
        with self.assertRaises(queue.StaleLease):
            queue.fail(self.worker, first, "worker_crashed")
        queue.complete(other, second, [("echo.done", {"n": 1})])
        events = []
        queue.relay(self.relay_db, b.tenant_id, events.append)
        self.assertEqual(len(events), 1)

    def test_process_interruption_and_restart_recovery(self):
        b = self.tenant()
        self.echo(b, 1)
        crashed = self.fx.connect("ca_worker")
        queue.claim(crashed, b.tenant_id, "worker-crash", ["synthetic.echo"], lease_seconds=1)
        crashed.close()  # the worker process dies holding the lease
        self.assertEqual(queue.claim(self.worker, b.tenant_id, "worker-new", ["synthetic.echo"]), [])
        time.sleep(1.5)
        restarted = self.fx.connect("ca_worker")
        [job] = queue.claim(restarted, b.tenant_id, "worker-restarted", ["synthetic.echo"])
        self.assertEqual(job.attempts, 2)
        queue.complete(restarted, job)

    def test_duplicate_execution_is_possible_and_the_handler_is_idempotent(self):
        """At-least-once: a crash after an external side effect repeats it; database effects stay single."""
        b = self.tenant()
        reg = R.load((VECTORS / "ca-resource-registry-0.1-synthetic.json").read_bytes())
        ident = reg.extract(b, "k8s.core.pod", {"metadata": {"uid": "pod-dup", "namespace": "default"}})
        self.echo(b, 1)
        external = []
        [attempt1] = queue.claim(self.worker, b.tenant_id, "w1", ["synthetic.echo"], lease_seconds=1)
        external.append(attempt1.job_id)  # side effect done, then the worker crashes before completing
        time.sleep(1.5)
        [attempt2] = queue.claim(self.worker, b.tenant_id, "w2", ["synthetic.echo"])
        external.append(attempt2.job_id)
        queue.complete(self.worker, attempt2, [("echo.done", {"n": 1})],
                       extra=lambda db: tenancy.record_identities(db, [ident, ident]))
        self.assertEqual(external, [attempt1.job_id] * 2)  # the external effect happened twice
        rows = self.as_worker(b.tenant_id, "SELECT count(*) FROM ca_platform.resource_identity")
        self.assertEqual(rows[0][0], 1)
        events = []
        queue.relay(self.relay_db, b.tenant_id, events.append)
        self.assertEqual(len(events), 1)

    def test_retries_are_bounded(self):
        b = self.tenant()
        job_id, _ = self.echo(b, 1, max_attempts=2)
        [job] = queue.claim(self.worker, b.tenant_id, "w", ["synthetic.echo"])
        self.assertEqual(queue.fail(self.worker, job, "synthetic_error", base_delay_seconds=0), "queued")
        [job] = queue.claim(self.worker, b.tenant_id, "w", ["synthetic.echo"])
        self.assertEqual(job.attempts, 2)
        self.assertEqual(queue.fail(self.worker, job, "synthetic_error", base_delay_seconds=0), "failed")
        self.assertEqual(queue.claim(self.worker, b.tenant_id, "w", ["synthetic.echo"]), [])
        row = self.as_worker(b.tenant_id, "SELECT state::text, attempts, last_error FROM ca_platform.job "
                                          "WHERE job_id = CAST(:j AS uuid)", j=job_id)[0]
        self.assertEqual(tuple(row), ("failed", 2, "synthetic_error"))

    def test_backoff_delays_the_retry(self):
        b = self.tenant()
        self.echo(b, 1)
        [job] = queue.claim(self.worker, b.tenant_id, "w", ["synthetic.echo"])
        queue.fail(self.worker, job, "synthetic_error", base_delay_seconds=30)
        self.assertEqual(queue.claim(self.worker, b.tenant_id, "w", ["synthetic.echo"]), [])
        self.assertEqual(queue.stats(self.worker, b.tenant_id)["depth"]["queued"], 1)

    def test_expired_lease_with_exhausted_attempts_is_failed(self):
        b = self.tenant()
        job_id, _ = self.echo(b, 1, max_attempts=1)
        queue.claim(self.worker, b.tenant_id, "w", ["synthetic.echo"], lease_seconds=1)
        time.sleep(1.5)
        self.assertEqual(queue.claim(self.worker, b.tenant_id, "w", ["synthetic.echo"]), [])
        row = self.as_worker(b.tenant_id, "SELECT state::text, last_error FROM ca_platform.job "
                                          "WHERE job_id = CAST(:j AS uuid)", j=job_id)[0]
        self.assertEqual(tuple(row), ("failed", "lease_expired_attempts_exhausted"))

    def test_rollback_leaves_no_partial_effects(self):
        b = self.tenant()
        reg = R.load((VECTORS / "ca-resource-registry-0.1-synthetic.json").read_bytes())
        ident = reg.extract(b, "k8s.core.pod", {"metadata": {"uid": "pod-rb", "namespace": "default"}})
        self.echo(b, 1)
        [job] = queue.claim(self.worker, b.tenant_id, "w", ["synthetic.echo"])

        def boom(db):
            tenancy.record_identities(db, [ident])
            raise RuntimeError("synthetic failure inside the completing transaction")

        with self.assertRaises(RuntimeError):
            queue.complete(self.worker, job, [("echo.done", {"n": 1})], extra=boom)
        self.assertEqual(self.as_worker(b.tenant_id, "SELECT count(*) FROM ca_platform.resource_identity")[0][0], 0)
        self.assertEqual(queue.relay(self.relay_db, b.tenant_id, lambda e: None), 0)
        self.assertEqual(queue.stats(self.worker, b.tenant_id)["depth"]["leased"], 1)
        queue.complete(self.worker, job, [("echo.done", {"n": 1})])  # the lease is still valid

    def test_outbox_events_exist_only_with_completion(self):
        b = self.tenant()
        queued_id, _ = self.echo(b, 1)
        insert = ("INSERT INTO ca_platform.outbox_event (tenant_id, job_id, event_type, payload) "
                  "VALUES (CAST(:t AS uuid), CAST(:j AS uuid), 'echo.done', '\\x7b7d')")
        self.assertEqual(sqlstate(self.as_worker, b.tenant_id, insert, t=b.tenant_id, j=queued_id), "23514")
        self.echo(b, 2)
        [job] = queue.claim(self.worker, b.tenant_id, "w", ["synthetic.echo"])
        queue.complete(self.worker, job)  # completed without events
        self.assertEqual(sqlstate(self.as_worker, b.tenant_id, insert, t=b.tenant_id, j=job.job_id), "23514")

    def test_state_machine_and_column_privileges(self):
        b = self.tenant()
        self.echo(b, 1)
        [job] = queue.claim(self.worker, b.tenant_id, "w", ["synthetic.echo"])
        queue.complete(self.worker, job)
        reopen = ("UPDATE ca_platform.job SET state = 'queued', completed_at = NULL "
                  "WHERE job_id = CAST(:j AS uuid)")
        self.assertEqual(sqlstate(self.as_worker, b.tenant_id, reopen, j=job.job_id), "55000")
        for sql in ("UPDATE ca_platform.job SET payload = '\\x00' WHERE job_id = CAST(:j AS uuid)",
                    "UPDATE ca_platform.job SET tenant_id = gen_random_uuid() WHERE job_id = CAST(:j AS uuid)",
                    "DELETE FROM ca_platform.job WHERE job_id = CAST(:j AS uuid)"):
            with self.subTest(sql=sql[:40]):
                self.assertEqual(sqlstate(self.as_worker, b.tenant_id, sql, j=job.job_id), "42501")

    def test_relay_failure_publishes_nothing_and_events_are_marked_once(self):
        b = self.tenant()
        for n in range(3):
            self.echo(b, n)
        for job in queue.claim(self.worker, b.tenant_id, "w", ["synthetic.echo"], limit=3):
            queue.complete(self.worker, job, [("echo.done", job.payload)])
        seen = []

        def flaky(event):
            seen.append(event.event_id)
            if len(seen) == 2:
                raise ConnectionError("synthetic publisher failure")

        with self.assertRaises(ConnectionError):
            queue.relay(self.relay_db, b.tenant_id, flaky)
        published = []
        self.assertEqual(queue.relay(self.relay_db, b.tenant_id, published.append), 3)
        self.assertTrue(set(seen) <= {e.event_id for e in published})  # at-least-once: some delivered twice
        again = ("UPDATE ca_platform.outbox_event SET published_at = clock_timestamp(), "
                 "publish_attempts = publish_attempts + 1")

        def mark():
            with tenancy.tenant_transaction(self.relay_db, b.tenant_id):
                self.relay_db.run(again)
        self.assertEqual(sqlstate(mark), "55000")

    def test_tenants_cannot_claim_or_acknowledge_each_others_jobs(self):
        a, other = self.tenant(), self.tenant()
        self.echo(a, 1)
        self.assertEqual(queue.claim(self.worker, other.tenant_id, "w", ["synthetic.echo"]), [])
        [job] = queue.claim(self.worker, a.tenant_id, "w", ["synthetic.echo"])
        forged = queue.ClaimedJob(other.tenant_id, job.job_id, job.job_type, job.binding_id, job.payload,
                                  job.attempts, job.max_attempts, job.lease_token)
        with self.assertRaises(queue.StaleLease):
            queue.complete(self.worker, forged)
        with self.assertRaises(queue.StaleLease):
            queue.fail(self.worker, forged, "synthetic_error")
        self.assertEqual(queue.stats(self.worker, other.tenant_id)["depth"],
                         {"queued": 0, "leased": 0, "succeeded": 0, "failed": 0})
        queue.complete(self.worker, job)


    # --- CA-MS-03 pre-integration finding C: lease validity at the acknowledgement's locking point ---------

    def leased(self, b, lease_seconds):
        self.echo(b, 1)
        [job] = queue.claim(self.worker, b.tenant_id, "w-lease", ["synthetic.echo"], lease_seconds=lease_seconds)
        return job

    def pod(self, b, uid):
        reg = R.load((VECTORS / "ca-resource-registry-0.1-synthetic.json").read_bytes())
        return reg.extract(b, "k8s.core.pod", {"metadata": {"uid": uid, "namespace": "default"}})

    def assert_untouched(self, b, job):
        """A stale acknowledgement rolled back every effect: no identity, no event, the job still leased."""
        self.assertEqual(self.as_worker(b.tenant_id, "SELECT count(*) FROM ca_platform.resource_identity")[0][0], 0)
        self.assertEqual(queue.relay(self.relay_db, b.tenant_id, lambda e: None), 0)
        row = self.as_worker(b.tenant_id, "SELECT state::text, lease_token::text FROM ca_platform.job "
                                          "WHERE job_id = CAST(:j AS uuid)", j=job.job_id)[0]
        self.assertEqual(tuple(row), ("leased", job.lease_token))

    def test_completion_whose_work_crosses_lease_expiry_is_stale_and_rolled_back(self):
        b = self.tenant()
        job = self.leased(b, 1)
        ident = self.pod(b, "pod-crossing")

        def slow(db):  # the completing transaction starts before expiry; its work ends after it
            tenancy.record_identities(db, [ident])
            time.sleep(1.6)

        with self.assertRaises(queue.StaleLease):
            queue.complete(self.worker, job, [("echo.done", {"n": 1})], extra=slow)
        self.assert_untouched(b, job)

    def test_completion_after_expiry_without_a_reclaim_is_stale(self):
        b = self.tenant()
        job = self.leased(b, 1)
        time.sleep(1.5)
        with self.assertRaises(queue.StaleLease):
            queue.complete(self.worker, job, [("echo.done", {"n": 1})])
        self.assert_untouched(b, job)

    def test_failure_after_expiry_without_a_reclaim_is_stale(self):
        b = self.tenant()
        job = self.leased(b, 1)
        time.sleep(1.5)
        with self.assertRaises(queue.StaleLease):
            queue.fail(self.worker, job, "synthetic_error")
        self.assert_untouched(b, job)

    def lock_wait_crossing_expiry(self, acknowledge):
        """Hold the job's row lock across the lease expiry while ``acknowledge(job)`` waits for it."""
        b = self.tenant()
        job = self.leased(b, 2)
        holder = self.fx.connect("ca_worker")
        outcome = {}

        def run():
            try:
                acknowledge(job)
                outcome["result"] = "acknowledged"
            except queue.StaleLease:
                outcome["result"] = "stale"
            except Exception as exc:  # noqa: BLE001 - reported by the assertion below
                outcome["result"] = repr(exc)

        with tenancy.tenant_transaction(holder, b.tenant_id):
            holder.run("SELECT 1 FROM ca_platform.job WHERE job_id = CAST(:j AS uuid) FOR UPDATE", j=job.job_id)
            thread = threading.Thread(target=run)
            thread.start()  # starts well before expiry, then waits for the row lock
            time.sleep(2.6)
        thread.join(timeout=30)
        self.assertEqual(outcome.get("result"), "stale")
        self.assert_untouched(b, job)

    def test_completion_waiting_on_a_row_lock_across_expiry_is_stale(self):
        self.lock_wait_crossing_expiry(lambda job: queue.complete(self.worker, job, [("echo.done", {"n": 1})]))

    def test_failure_waiting_on_a_row_lock_across_expiry_is_stale(self):
        self.lock_wait_crossing_expiry(lambda job: queue.fail(self.worker, job, "synthetic_error"))

    def test_a_live_lease_cannot_be_released_or_stolen_directly(self):
        b = self.tenant()
        job = self.leased(b, 60)
        steal = ("UPDATE ca_platform.job SET attempts = attempts + 1, lease_owner = 'thief', "
                 "lease_token = gen_random_uuid(), lease_expires_at = now() + interval '1 hour' "
                 "WHERE job_id = CAST(:j AS uuid)")
        self.assertEqual(sqlstate(self.as_worker, b.tenant_id, steal, j=job.job_id), "55000")
        queue.complete(self.worker, job)

    # --- Finding D: the idempotent request and argument bounds -------------------------------------------

    def test_idempotency_key_reuse_must_repeat_the_whole_request(self):
        b = self.tenant()
        second = I.Binding(b.tenant_id, str(uuid.uuid4()), "k8s", "kind-synthetic",
                           ("c0ffee00-0000-4000-8000-000000000002",), frozenset({"default"}))
        tenancy.create_binding(self.admin, second)
        job_id, created = self.echo(b, 1, key="req", max_attempts=5)
        self.assertTrue(created)
        self.assertEqual(self.echo(b, 1, key="req", max_attempts=5), (job_id, False))  # identical request
        with self.assertRaises(queue.QueueError):
            self.echo(b, 2, key="req", max_attempts=5)  # different payload
        with self.assertRaises(queue.QueueError):
            queue.enqueue(self.app, b.tenant_id, second.binding_id, "synthetic.echo", "req", {"n": 1}, max_attempts=5)
        with self.assertRaises(queue.QueueError):
            self.echo(b, 1, key="req", max_attempts=3)  # different maximum attempts
        self.assertEqual(queue.stats(self.worker, b.tenant_id)["depth"]["queued"], 1)

    def test_arguments_are_bounded_before_any_statement(self):
        b = self.tenant()
        for kwargs in ({"max_attempts": 0}, {"max_attempts": 21}, {"max_attempts": True}, {"key": "bad key"},
                       {"key": ""}):
            with self.subTest(**{k: repr(v) for k, v in kwargs.items()}):
                with self.assertRaises(queue.QueueError):
                    self.echo(b, 1, **kwargs)
        for kwargs in ({"limit": 0}, {"limit": 101}, {"lease_seconds": 0}, {"lease_seconds": 3601}):
            with self.subTest(claim=kwargs):
                with self.assertRaises(queue.QueueError):
                    queue.claim(self.worker, b.tenant_id, "w", ["synthetic.echo"], **kwargs)
        for limit in (0, -1, 1001, True):
            with self.subTest(relay=limit):
                with self.assertRaises(queue.QueueError):
                    queue.relay(self.relay_db, b.tenant_id, lambda e: None, limit=limit)
        job = self.leased(b, 60)
        for delay in (-1, 3601, 1.5, True):
            with self.subTest(delay=delay):
                with self.assertRaises(queue.QueueError):
                    queue.fail(self.worker, job, "synthetic_error", base_delay_seconds=delay)
        queue.complete(self.worker, job)

    # --- Finding F: payload integrity where it is claimed --------------------------------------------------

    def test_a_payload_that_no_longer_matches_its_digest_is_never_handed_out(self):
        b = self.tenant()
        job_id, _ = self.echo(b, 1)
        su = _db.superuser(self.fx.name)
        self.addCleanup(su.close)
        # Only a superuser that disables the immutability trigger can do this; the claim must still notice.
        su.run("ALTER TABLE ca_platform.job DISABLE TRIGGER job_update")
        su.run("UPDATE ca_platform.job SET payload = CAST(:p AS bytea) WHERE job_id = CAST(:j AS uuid)",
               p=b'{"n":999}', j=job_id)
        su.run("ALTER TABLE ca_platform.job ENABLE TRIGGER job_update")
        self.assertEqual(queue.claim(self.worker, b.tenant_id, "w", ["synthetic.echo"]), [])
        row = self.as_worker(b.tenant_id, "SELECT state::text, last_error FROM ca_platform.job "
                                          "WHERE job_id = CAST(:j AS uuid)", j=job_id)[0]
        self.assertEqual(tuple(row), ("failed", "payload_digest_mismatch"))

@unittest.skipUnless(_db.AVAILABLE, _db.SKIP_REASON)
class WorkerEndToEndTests(unittest.TestCase):
    """Queue -> runtime -> synthetic adapter -> protocol validation -> identities + outbox, in one tenant."""

    @classmethod
    def setUpClass(cls):
        cls.fx = _db.Fixture()
        cls.admin = cls.fx.connect("ca_platform_admin")
        cls.app = cls.fx.connect("ca_platform_app")
        cls.worker = cls.fx.connect("ca_worker")
        cls.relay_db = cls.fx.connect("ca_relay")
        cls.reg = R.load((VECTORS / "ca-resource-registry-0.1-synthetic.json").read_bytes())
        doc = json.loads((VECTORS / "synthetic-k8s-adapter-manifest.json").read_bytes().decode("utf-8"))
        cls.manifest = P.decode_manifest(doc, cls.reg)
        cls.runtime = RT.AdapterRuntime()

    def setUp(self):
        # A fresh synthetic tenant per test, so no test can see or claim another test's jobs or identities.
        self.binding = I.Binding(str(uuid.uuid4()), str(uuid.uuid4()), "k8s", "kind-synthetic",
                                 ("c0ffee00-0000-4000-8000-000000000001",), frozenset({"default", "payments"}))
        tenancy.create_tenant(self.admin, self.binding.tenant_id, "e2e-" + self.binding.tenant_id[:8])
        tenancy.create_binding(self.admin, self.binding)

    @classmethod
    def tearDownClass(cls):
        cls.fx.close()

    def enqueue(self, key, max_attempts=1, **limits):
        job = P.authorize_job(self.manifest, self.reg, self.binding, str(uuid.uuid4()),
                              ("k8s.core.pod", "k8s.core.configMap", "k8s.core.node"),
                              ("k8s.list_pods", "k8s.list_configmaps", "k8s.list_nodes"), ("default", "payments"),
                              limits={**self.manifest.limits, **limits})
        return queue.enqueue(self.app, self.binding.tenant_id, self.binding.binding_id, "adapter.acquire", key,
                             job.document, max_attempts=max_attempts)[0]

    def step(self, entry, observer=None):
        return platform_worker.process_one(self.worker, self.binding.tenant_id, "worker-e2e", self.runtime, self.reg,
                                           {self.manifest.digest: self.manifest}, {"synthetic-k8s": entry},
                                           observer=observer)

    def test_successful_acquisition_records_identities_and_one_event(self):
        job_id = self.enqueue("acquire-ok")
        summary = self.step("synthetic-k8s")
        self.assertEqual((summary["job_id"], summary["outcome"], summary["resources"]), (job_id, "complete", 5))
        self.assertEqual(summary["new_identities"], 5)
        with tenancy.tenant_transaction(self.app, self.binding.tenant_id):
            cars = [r[0] for r in self.app.run("SELECT car FROM ca_platform.resource_identity ORDER BY car")]
        self.assertEqual(len(cars), 5)
        self.assertTrue(all(c.startswith("car:k8s:kind-synthetic:c0ffee00-0000-4000-8000-000000000001") for c in cars))
        events = []
        queue.relay(self.relay_db, self.binding.tenant_id, events.append)
        # Pre-integration finding B: the event lists its gaps and states that coverage is adapter-asserted
        # (expected payload updated from {"gaps": 0}; recorded for review).
        self.assertEqual([(e.event_type, e.payload) for e in events],
                         [("acquisition.completed", {"job_id": job_id, "status": "complete", "resources": 5, "gaps": [],
                                                     "coverage_assertion": "adapter_asserted",
                                                     "complete_coverage_asserted": True})])
        self.assertEqual({k: summary[k] for k in ("process", "validation", "acquisition", "state")},
                         {"process": "exited", "validation": "accepted", "acquisition": "complete",
                          "state": "succeeded"})
        # A second acquisition of the same synthetic resources records nothing new.
        self.enqueue("acquire-ok-again")
        self.assertEqual(self.step("synthetic-k8s")["new_identities"], 0)

    def test_out_of_scope_adapter_output_fails_the_job_and_records_nothing(self):
        with tenancy.tenant_transaction(self.app, self.binding.tenant_id):
            before = self.app.one("SELECT count(*) FROM ca_platform.resource_identity")[0]
        job_id = self.enqueue("acquire-bad")
        summary = self.step("synthetic-fault-out-of-scope")
        self.assertEqual((summary["job_id"], summary["outcome"], summary["error"], summary["state"]),
                         (job_id, "failed", "result_out_of_scope", "failed"))
        with tenancy.tenant_transaction(self.app, self.binding.tenant_id):
            self.assertEqual(self.app.one("SELECT count(*) FROM ca_platform.resource_identity")[0], before)

    def test_observed_processing_leaks_nothing_and_failing_instrumentation_changes_nothing(self):
        lines = []
        observer = O.Observer(lines.append, level="debug")
        self.enqueue("acquire-observed")
        observed = self.step("synthetic-k8s", observer)

        def broken(_line):
            raise OSError("synthetic sink failure")

        self.enqueue("acquire-broken-sink")
        unobserved = self.step("synthetic-k8s", O.Observer(broken))
        for summary in (observed, unobserved):
            self.assertEqual((summary["outcome"], summary["resources"]), ("complete", 5))
        self.assertTrue(lines)
        tenant = self.binding.tenant_id
        leaks = [line for line in lines if tenant in line or "pod-default-0001" in line or "64Mi" in line]
        self.assertEqual(leaks, [])
        ref = O.tenant_ref(tenant)
        self.assertEqual(observer.metrics.value("queue_depth", {"tenant": ref, "state": "leased"}), 0)
        self.assertEqual(observer.metrics.value("jobs_processed_total", {"job_type": "adapter.acquire",
                                                                         "outcome": "complete"}), 1)
        events = []
        queue.relay(self.relay_db, tenant, events.append)
        self.assertEqual(sorted(e.payload["status"] for e in events), ["complete", "complete"])

    def test_job_naming_an_unapproved_manifest_is_failed(self):
        job = P.authorize_job(self.manifest, self.reg, self.binding, str(uuid.uuid4()), ("k8s.core.node",),
                              ("k8s.list_nodes",))
        doc = dict(job.document, manifest_digest="ca-jcs-profile-sha256/0.1-provisional:" + "4" * 64)
        queue.enqueue(self.app, self.binding.tenant_id, self.binding.binding_id, "adapter.acquire", "acquire-unapproved",
                      doc, max_attempts=1)
        summary = self.step("synthetic-k8s")
        self.assertEqual((summary["outcome"], summary["error"], summary["state"]),
                         ("invalid", "manifest_digest_mismatch", "failed"))


    # --- CA-MS-03 pre-integration finding B: acquisition outcome versus queue job state -------------------

    def job_row(self, job_id):
        with tenancy.tenant_transaction(self.app, self.binding.tenant_id):
            return tuple(self.app.one("SELECT state::text, last_error FROM ca_platform.job "
                                      "WHERE job_id = CAST(:j AS uuid)", j=job_id))

    def events(self):
        out = []
        queue.relay(self.relay_db, self.binding.tenant_id, out.append)
        return [(e.event_type, e.payload) for e in out]

    def identities(self):
        with tenancy.tenant_transaction(self.app, self.binding.tenant_id):
            return self.app.one("SELECT count(*) FROM ca_platform.resource_identity")[0]

    def test_a_valid_failed_acquisition_never_succeeds_the_job_or_publishes_completion(self):
        job_id = self.enqueue("acquire-failed", max_attempts=1)
        summary = self.step("synthetic-k8s-failed")
        self.assertEqual({k: summary[k] for k in ("outcome", "process", "validation", "acquisition", "error", "state")},
                         {"outcome": "failed", "process": "exited", "validation": "accepted", "acquisition": "failed",
                          "error": "acquisition_permission_denied", "state": "failed"})
        self.assertEqual(self.job_row(job_id), ("failed", "acquisition_permission_denied"))
        self.assertEqual(self.events(), [])
        self.assertEqual(self.identities(), 0)

    def test_a_valid_failed_acquisition_is_retried_with_its_typed_reason(self):
        job_id = self.enqueue("acquire-failed-retry", max_attempts=2)
        self.step("synthetic-k8s-failed")
        self.assertEqual(self.job_row(job_id), ("queued", "acquisition_permission_denied"))
        self.assertEqual(self.events(), [])

    def test_a_partial_acquisition_is_never_published_as_complete(self):
        job_id = self.enqueue("acquire-partial")
        summary = self.step("synthetic-k8s-partial")
        self.assertEqual((summary["acquisition"], summary["state"], summary["gaps"]), ("partial", "succeeded", 2))
        self.assertEqual(self.job_row(job_id), ("succeeded", None))
        [(event_type, payload)] = self.events()
        self.assertEqual(event_type, "acquisition.partial")
        self.assertEqual(payload["status"], "partial")
        self.assertEqual(payload["gaps"], [{"type": "k8s.core.configMap", "sub_scope": "default", "reason": "throttled"},
                                           {"type": "k8s.core.configMap", "sub_scope": "payments",
                                            "reason": "throttled"}])
        self.assertIs(payload["complete_coverage_asserted"], False)

    def test_protocol_violations_and_invalid_jobs_are_not_retried(self):
        for key, entry in (("acquire-oos", "synthetic-fault-out-of-scope"), ("acquire-bad-json", "synthetic-fault-malformed"),
                           ("acquire-wrong-tenant", "synthetic-fault-wrong-tenant")):
            with self.subTest(entry=entry):
                job_id = self.enqueue(key, max_attempts=3)
                summary = self.step(entry)
                self.assertEqual((summary["validation"], summary["retryable"], summary["state"]),
                                 ("rejected", False, "failed"))
                self.assertEqual(self.job_row(job_id)[0], "failed")
        self.assertEqual(self.events(), [])
        self.assertEqual(self.identities(), 0)

    def test_process_failures_are_retried(self):
        job_id = self.enqueue("acquire-crash", max_attempts=3)
        self.step("synthetic-fault-exit-nonzero")
        self.assertEqual(self.job_row(job_id), ("queued", "exit_nonzero"))
        job_id = self.enqueue("acquire-timeout", max_attempts=3, max_runtime_ms=1000)
        summary = self.step("synthetic-fault-hang")
        self.assertEqual((summary["process"], summary["validation"], summary["retryable"]), ("timeout", "not_run", True))
        self.assertEqual(self.job_row(job_id), ("queued", "timeout"))
        self.assertEqual(self.events(), [])

if __name__ == "__main__":
    unittest.main()
