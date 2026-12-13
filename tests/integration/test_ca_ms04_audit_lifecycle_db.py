"""CA-MS-04 P7 and P8 against a real, disposable, synthetic-only PostgreSQL.

P7 (audit): append through the function only; job transitions audited; migration-window records; AT-18
modification, deletion, reordering detected at the position; truncation, rollback and whole-chain rewrite
detected only against a separately trusted checkpoint (the documented limit); AT-19 relay acknowledgement
versus consumer delivery; AT-21 retention purge verifies from the recorded boundary.
P8 (lifecycle): mark before purge; AT-20 replay of a purged run is "unavailable by policy", never corrupt,
while a damaged payload without a tombstone is reported corrupt; payloads shared with an unmarked run are
kept; AT-22 the lifecycle role cannot delete or update directly; concurrent replay and purge.
"""

import threading
import unittest
import uuid

import _db

if _db.AVAILABLE:
    from cloud_autopsy.app import pipeline
    from cloud_autopsy.core import identity as I
    from cloud_autopsy.db import audit, lifecycle, migration_window, queue, read, tenancy
    from test_bundles import FixtureDatabase


def sqlstate(fn, *args, **kwargs):
    from cloud_autopsy.db.adapter import DbError
    try:
        fn(*args, **kwargs)
    except DbError as exc:
        return exc.sqlstate
    return None


@unittest.skipUnless(_db.AVAILABLE, _db.SKIP_REASON)
class AuditTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fx = _db.Fixture()
        cls.admin = cls.fx.connect("ca_platform_admin")
        cls.app = cls.fx.connect("ca_platform_app")
        cls.worker = cls.fx.connect("ca_worker")
        cls.relay_db = cls.fx.connect("ca_relay")
        cls.auditor = cls.fx.connect("ca_lifecycle")

    @classmethod
    def tearDownClass(cls):
        cls.fx.close()

    def su(self):
        db = _db.superuser(self.fx.name)
        self.addCleanup(db.close)
        return db

    def tenant(self):
        tenant_id, binding_id = str(uuid.uuid4()), str(uuid.uuid4())
        tenancy.create_tenant(self.admin, tenant_id, "t-" + tenant_id[:8])
        tenancy.create_binding(self.admin, I.Binding(tenant_id, binding_id, "k8s", "kind-synthetic",
                                                     ("c0ffee00-0000-4000-8000-000000000001",), frozenset({"default"})))
        return tenant_id, binding_id

    def test_1_append_only_through_the_function_and_job_transitions_are_audited(self):
        tenant_id, binding_id = self.tenant()
        queue.enqueue(self.app, tenant_id, binding_id, "synthetic.echo", "a-1", {"n": 1})
        job = queue.claim(self.worker, tenant_id, "worker-1", ["synthetic.echo"], lease_seconds=60)[0]
        queue.complete(self.worker, job, [("echo.done", {"n": 1})])
        rows = self.auditor.run("SELECT event_type, actor_role, tenant_id::text, details->>'to' FROM ca_audit.record "
                                "WHERE subject = :j ORDER BY seq", j=job.job_id)
        self.assertEqual([tuple(r) for r in rows], [("job.state_changed", "ca_worker", tenant_id, "leased"),
                                                    ("job.state_changed", "ca_worker", tenant_id, "succeeded")])
        for db in (self.worker, self.app, self.relay_db):
            self.assertEqual(sqlstate(db.run, "INSERT INTO ca_audit.record (seq) VALUES (999999)"), "42501")
            self.assertEqual(sqlstate(db.run, "SELECT * FROM ca_audit.record"), "42501")
        self.assertEqual(sqlstate(self.auditor.run, "DELETE FROM ca_audit.record"), "42501")
        self.assertEqual(sqlstate(self.su().run, "UPDATE ca_audit.record SET details = '{}'"), "42501")
        self.assertEqual(sqlstate(self.su().run, "TRUNCATE ca_audit.record"), "42501")
        with self.assertRaises(audit.AuditError):
            audit.append(self.worker, "made.up_event")
        self.assertEqual(audit.verify(self.auditor)["status"], "intact")

    def test_2_migration_window_transitions_are_recorded(self):
        controller = _db.superuser()
        try:
            recorder = audit.migration_window_recorder(self.admin)
            migration_window.close_window(controller, recorder)
            migration_window.open_window(controller, recorder)
        finally:
            migration_window.open_window(controller)
            controller.close()
        events = [r[0] for r in self.auditor.run("SELECT event_type FROM ca_audit.record WHERE subject = 'ca_migrator' "
                                                 "ORDER BY seq")]
        self.assertEqual(events[-2:], ["migration_window.closed", "migration_window.opened"])

    def test_3_at18_modification_deletion_and_reordering_are_detected_at_the_position(self):
        for n in range(4):
            audit.append(self.admin, "security_config.changed", subject=f"setting-{n}",
                         details={"setting": f"synthetic-{n}", "change": "updated"})  # CA4-GPT-003 schema
        su = self.su()
        rows = su.run("SELECT seq FROM ca_audit.record ORDER BY seq DESC LIMIT 3")
        last, middle = rows[0][0], rows[1][0]
        su.run("SET session_replication_role = replica")  # the owner-level actor bypasses the guard trigger
        try:
            saved = su.one("SELECT details::text FROM ca_audit.record WHERE seq = :s", s=middle)[0]
            su.run("UPDATE ca_audit.record SET details = '{\"n\": 99}' WHERE seq = :s", s=middle)
            self.assertEqual((audit.verify(self.auditor)["status"], audit.verify(self.auditor)["position"]),
                             ("tampered", middle))
            su.run("UPDATE ca_audit.record SET details = CAST(:d AS jsonb) WHERE seq = :s", d=saved, s=middle)
            self.assertEqual(audit.verify(self.auditor)["status"], "intact")
            # reordering: swap the contents of two records
            su.run("UPDATE ca_audit.record a SET subject = b.subject, details = b.details FROM ca_audit.record b "
                   "WHERE (a.seq, b.seq) IN ((:m, :l), (:l, :m))", m=middle, l=last)
            self.assertEqual(audit.verify(self.auditor)["position"], middle)
            su.run("UPDATE ca_audit.record a SET subject = b.subject, details = b.details FROM ca_audit.record b "
                   "WHERE (a.seq, b.seq) IN ((:m, :l), (:l, :m))", m=middle, l=last)
            self.assertEqual(audit.verify(self.auditor)["status"], "intact")
            # deletion of one record in the middle
            su.run("CREATE TEMP TABLE keep AS SELECT * FROM ca_audit.record WHERE seq = :s", s=middle)
            su.run("DELETE FROM ca_audit.record WHERE seq = :s", s=middle)
            report = audit.verify(self.auditor)
            self.assertEqual((report["status"], report["position"], report["reason"]),
                             ("tampered", middle, "missing_or_inserted_record"))
            su.run("INSERT INTO ca_audit.record SELECT * FROM keep")
        finally:
            su.run("SET session_replication_role = origin")
        self.assertEqual(audit.verify(self.auditor)["status"], "intact")

    def test_4_truncation_rollback_and_rewrite_need_a_trusted_checkpoint(self):
        audit.append(self.admin, "security_config.changed", subject="before-checkpoint")
        trusted = audit.verify(self.auditor)["head"]  # kept outside the database by the caller
        su = self.su()
        su.run("SET session_replication_role = replica")
        try:
            su.run("CREATE TEMP TABLE tail AS SELECT * FROM ca_audit.record WHERE seq = :s", s=trusted[0])
            su.run("DELETE FROM ca_audit.record WHERE seq = :s", s=trusted[0])  # truncate the tail (or roll back)
            self.assertEqual(audit.verify(self.auditor)["status"], "intact")  # NOT detected without an anchor
            self.assertEqual(audit.verify(self.auditor, trusted)["status"], "truncated")
            su.run("INSERT INTO ca_audit.record SELECT * FROM tail")
            # whole-chain rewrite from the head: recompute the head's digest over altered content. The digest
            # includes the record's origin since the CA4-GPT-003 correction of provisional 0013 (recorded for
            # review: only the call signature changed; the assertions are unchanged).
            su.run("UPDATE ca_audit.record SET subject = 'rewritten', record_hash = ca_audit.record_digest(seq, "
                   "record_version, recorded_at, event_type, origin, actor_role, tenant_id, 'rewritten', details, "
                   "prev_hash) "
                   "WHERE seq = :s", s=trusted[0])
            self.assertEqual(audit.verify(self.auditor)["status"], "intact")  # NOT detected without an anchor
            self.assertEqual(audit.verify(self.auditor, trusted)["status"], "rewritten")
            su.run("DELETE FROM ca_audit.record WHERE seq = :s", s=trusted[0])
            su.run("INSERT INTO ca_audit.record SELECT * FROM tail")
        finally:
            su.run("SET session_replication_role = origin")
        self.assertEqual(audit.verify(self.auditor, trusted)["status"], "intact")

    def test_5_at19_relay_acknowledgement_is_not_delivery(self):
        tenant_id, binding_id = self.tenant()
        queue.enqueue(self.app, tenant_id, binding_id, "synthetic.echo", "d-1", {"n": 5})
        job = queue.claim(self.worker, tenant_id, "worker-1", ["synthetic.echo"], lease_seconds=60)[0]
        queue.complete(self.worker, job, [("echo.done", {"n": 5})])
        dropped = []
        self.assertEqual(queue.relay(self.relay_db, tenant_id, dropped.append), 1)  # "published", never delivered
        report = queue.reconcile_delivery(self.relay_db, tenant_id, consumer_event_ids=[])
        self.assertEqual(report["published_not_delivered"], [dropped[0].event_id])
        delivered = queue.reconcile_delivery(self.relay_db, tenant_id, [dropped[0].event_id])
        self.assertEqual(delivered["published_not_delivered"], [])

    def test_6_at21_retention_purge_verifies_from_the_boundary(self):
        for n in range(3):
            audit.append(self.admin, "security_config.changed", subject=f"old-{n}")
        head = audit.verify(self.auditor)["head"][0]
        self.assertEqual(sqlstate(self.auditor.run, "SELECT ca_audit.purge_before(:s, interval '1 day')",
                                  s=head - 1), "55000")  # within retention: refused
        upto = head - 1
        deleted = self.auditor.one("SELECT ca_audit.purge_before(:s, interval '0')", s=upto)[0]
        self.assertGreater(deleted, 0)
        report = audit.verify(self.auditor)
        self.assertEqual((report["status"], report["purged_by_policy_upto"]), ("intact", upto))
        audit.append(self.admin, "security_config.changed", subject="after-purge")
        self.assertEqual(audit.verify(self.auditor)["status"], "intact")


@unittest.skipUnless(_db.AVAILABLE, _db.SKIP_REASON)
class LifecycleTests(unittest.TestCase):
    """Each test purges in its own disposable database: content addressing shares payloads across runs."""

    def setUp(self):
        self.fx = _db.Fixture()
        self.addCleanup(self.fx.close)
        self.db = FixtureDatabase(self.fx)
        self.lifecycle = self.fx.connect("ca_lifecycle")
        self.engine = self.fx.connect("ca_engine")
        self.auditor = self.lifecycle

    def sealed_run(self, variant="config-cause"):
        run_id, _, _ = pipeline.persist_and_seal(self.db.roles, variant)
        return run_id

    def test_at20_purged_run_is_unavailable_by_policy_and_never_corrupt(self):
        run_id = self.sealed_run()
        self.assertTrue(read.load_sealed_run(self.engine, run_id).evidence_records)
        with self.assertRaises(Exception):
            lifecycle.purge(self.lifecycle, run_id)  # not marked: refused (availability marking first)
        with self.assertRaises(Exception):
            lifecycle.mark(self.lifecycle, run_id, lifecycle.DEFAULT_POLICY)  # within the provisional 180 days
        self.assertEqual(lifecycle.mark(self.lifecycle, run_id, lifecycle.TEST_POLICY), "marked")
        self.assertTrue(read.load_sealed_run(self.engine, run_id).evidence_records)  # marked: still available
        purged = lifecycle.purge(self.lifecycle, run_id)
        self.assertGreater(purged, 0)
        self.assertEqual(lifecycle.tombstone(self.lifecycle, run_id),
                         {"policy": lifecycle.TEST_POLICY, "state": "purged", "payloads_purged": purged})
        with self.assertRaises(read.EvidencePurgedByPolicy):
            read.load_sealed_run(self.engine, run_id)
        su = _db.superuser(self.fx.name)
        try:
            left = su.one("SELECT count(*) FROM ca.acquisition_batch WHERE run_id = CAST(:r AS uuid) "
                          "AND octet_length(record_bytes) > 0", r=run_id)[0]
            manifests = su.one("SELECT count(*) FROM ca.frozen_input WHERE run_id = CAST(:r AS uuid)", r=run_id)[0]
        finally:
            su.close()
        self.assertEqual((left, manifests), (0, 1))  # raw batch bytes gone; the sealed manifest is kept
        events = [r[0] for r in self.auditor.run("SELECT event_type FROM ca_audit.record WHERE subject = :r "
                                                 "ORDER BY seq", r=run_id)]
        self.assertEqual(events, ["lifecycle.marked", "lifecycle.purged"])
        self.assertEqual(audit.verify(self.auditor)["status"], "intact")

    def test_damaged_payload_without_tombstone_is_corrupt_not_purged(self):
        run_id = self.sealed_run("configmap-unavailable")
        su = _db.superuser(self.fx.name)
        try:
            su.run("SET session_replication_role = replica")
            su.run("UPDATE ca.evidence_version v SET record_bytes = NULL, payload_state = 'purged' FROM ca.run_evidence e "
                   "WHERE e.run_id = CAST(:r AS uuid) AND v.evidence_id = e.evidence_id "
                   "AND v.content_digest = e.content_digest", r=run_id)
            su.run("UPDATE ca.evidence_binding_record b SET record_bytes = ''::bytea FROM ca.run_evidence e "
                   "WHERE e.run_id = CAST(:r AS uuid) AND b.evidence_id = e.evidence_id "
                   "AND b.content_digest = e.content_digest", r=run_id)
            su.run("SET session_replication_role = origin")
        finally:
            su.close()
        with self.assertRaises(read.EvidenceCorrupt):
            read.load_sealed_run(self.engine, run_id)

    def test_payload_shared_with_an_unmarked_run_is_kept(self):
        first, second = self.sealed_run("config-cause"), self.sealed_run("config-cause")
        lifecycle.mark(self.lifecycle, first, lifecycle.TEST_POLICY)
        lifecycle.purge(self.lifecycle, first)
        self.assertTrue(read.load_sealed_run(self.engine, second).evidence_records)  # still fully replayable

    def test_redelivery_of_purged_evidence_is_refused_not_silently_linked(self):
        from cloud_autopsy.db.adapter import DbError
        run_id = self.sealed_run("config-cause")
        lifecycle.mark(self.lifecycle, run_id, lifecycle.TEST_POLICY)
        lifecycle.purge(self.lifecycle, run_id)
        with self.assertRaises(DbError) as caught:
            self.sealed_run("config-cause")
        self.assertEqual(caught.exception.sqlstate, "55000")  # an expected denial, not a missing prerequisite

    def test_at22_lifecycle_role_cannot_delete_or_update_directly(self):
        run_id = self.sealed_run("config-cause")
        for sql in ("DELETE FROM ca.evidence_version", "UPDATE ca.evidence_version SET record_bytes = NULL",
                    "DELETE FROM ca_lifecycle.run_tombstone", "UPDATE ca.acquisition_batch SET record_bytes = ''",
                    "INSERT INTO ca_lifecycle.run_tombstone (run_id, policy_class, state, marked_at) "
                    f"VALUES ('{run_id}', 'synthetic_test_immediate', 'purged', now())"):
            with self.subTest(sql=sql[:40]):
                self.assertEqual(sqlstate(self.lifecycle.run, sql), "42501")
        su = _db.superuser(self.fx.name)
        try:  # even the owner-level actor cannot use the purge transition outside the purge function
            self.assertEqual(sqlstate(su.run, "UPDATE ca.evidence_version SET record_bytes = NULL, "
                                              "payload_state = 'purged'"), "42501")
        finally:
            su.close()

    def test_concurrent_replay_and_purge_see_one_consistent_state(self):
        run_id = self.sealed_run("config-cause")
        lifecycle.mark(self.lifecycle, run_id, lifecycle.TEST_POLICY)
        outcome = {}
        with self.engine.transaction(isolation="REPEATABLE READ", read_only=True):
            self.engine.one("SELECT 1 FROM ca.sealed_run WHERE run_id = CAST(:r AS uuid)", r=run_id)  # snapshot
            purger = self.fx.connect("ca_lifecycle")
            worker = threading.Thread(target=lambda: outcome.update(n=lifecycle.purge(purger, run_id)))
            worker.start()
            worker.join(timeout=30)
            replay = read.read_sealed_run(self.engine, run_id)  # the snapshot predates the purge
        self.assertGreater(outcome["n"], 0)
        self.assertTrue(replay.evidence_records)
        with self.assertRaises(read.EvidencePurgedByPolicy):
            read.load_sealed_run(self.engine, run_id)  # a replay after the purge


if __name__ == "__main__":
    unittest.main()
