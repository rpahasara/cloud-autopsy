"""CA4-GPT-001, -003, -004 and -005 (AI-assisted review of head 31b55ad) against a real, disposable,
synthetic-only PostgreSQL. Each test states the behaviour that must hold; a test that failed on 31b55ad
reproduced the finding, one that passed there disproved that part of it (see the implementation record).

* GPT-001 migration window: faults injected at each stage (partial activation, membership change, audit
  callback, migrator connection creation, migration, migrator connection closure, window closure); the
  migrator's privileges must be revoked whenever the controller can do so.
* GPT-003 audit authorization: database-generated event types cannot be asserted through the generic append;
  each assertable event has permitted roles and a closed detail schema; records carry their origin.
* GPT-004 audit snapshot: records and the retention boundary are read from one snapshot; a trusted checkpoint
  older than the retention boundary is reported unverifiable, never valid or rewritten.
* GPT-005 purged runs: a purged run is unavailable by policy even when its payload is kept for another run,
  and when it has no evidence record at all.
"""

import threading
import unittest
import uuid

import _db

if _db.AVAILABLE:
    from cloud_autopsy.app import pipeline
    from cloud_autopsy.db import audit, lifecycle, migration_window, read
    from cloud_autopsy.db.adapter import Database, DbError
    from cloud_autopsy.synthetic import scenario_001 as scenario
    from test_bundles import FixtureDatabase


def sqlstate(fn, *args, **kwargs):
    try:
        fn(*args, **kwargs)
    except DbError as exc:
        return exc.sqlstate
    return None


class FaultyController:
    """Delegates to a real controller connection; raises on the ``nth`` statement containing ``fail_on``
    (every one from the ``nth`` on when ``persistent``)."""

    def __init__(self, inner, fail_on, nth=1, persistent=False):
        self.inner, self.fail_on, self.nth, self.persistent, self.seen = inner, fail_on, nth, persistent, 0

    def _check(self, sql):
        if self.fail_on in sql:
            self.seen += 1
            if self.seen == self.nth or (self.persistent and self.seen > self.nth):
                raise DbError("XX000", f"injected fault at {self.fail_on!r}")

    def run(self, sql, **params):
        self._check(sql)
        return self.inner.run(sql, **params)

    def one(self, sql, **params):
        self._check(sql)
        return self.inner.one(sql, **params)

    def __getattr__(self, name):
        return getattr(self.inner, name)


@unittest.skipUnless(_db.AVAILABLE, _db.SKIP_REASON)
class MigrationWindowFaultTests(unittest.TestCase):
    """GPT-001. Roles are cluster-wide: each test leaves the window open again for the other suites."""

    def setUp(self):
        self.passwords = _db.ensure_roles()
        self.controller = _db.superuser()
        self.events = []

    def tearDown(self):
        try:
            if hasattr(migration_window, "recover"):
                migration_window.recover(self.controller)
            migration_window.open_window(self.controller)
        finally:
            self.controller.close()

    def closed(self):
        now = migration_window.state(self.controller)
        return not now["login"] and not now["owner_set"]

    def migrator(self):
        return Database(_db.endpoint("cloud_autopsy_synthetic"), "ca_migrator", self.passwords["ca_migrator"])

    def failing_audit(self, event):
        def record(entry):
            self.events.append(entry["event"])
            if entry["event"] == event:
                raise RuntimeError("injected audit failure")
        return record

    def test_partial_activation_is_rolled_back(self):
        migration_window.close_window(self.controller)
        faulty = FaultyController(self.controller, "GRANT ca_owner TO ca_migrator")
        with self.assertRaises(Exception):
            migration_window.open_window(faulty)
        self.assertTrue(self.closed(), migration_window.state(self.controller))

    def test_a_transient_membership_revocation_failure_still_closes_the_window(self):
        migration_window.open_window(self.controller)
        faulty = FaultyController(self.controller, "REVOKE ca_owner FROM ca_migrator")
        migration_window.close_window(faulty, wait_seconds=2.0)
        self.assertTrue(self.closed(), migration_window.state(self.controller))

    def test_an_audit_failure_at_opening_closes_the_window(self):
        migration_window.close_window(self.controller)
        with self.assertRaises(Exception):
            migration_window.open_window(self.controller, self.failing_audit("migration_window.opened"))
        self.assertTrue(self.closed(), migration_window.state(self.controller))

    def test_an_audit_failure_after_applying_closes_the_window(self):
        with self.assertRaises(Exception):
            migration_window.migrate_in_window(self.controller, self.migrator, lambda db: [],
                                               self.failing_audit("migration_window.applied"))
        self.assertTrue(self.closed())

    def test_an_audit_failure_at_closing_leaves_the_window_closed(self):
        migration_window.open_window(self.controller)
        with self.assertRaises(Exception):
            migration_window.close_window(self.controller, self.failing_audit("migration_window.closed"))
        self.assertTrue(self.closed())

    def test_a_failing_migrator_connection_closes_the_window(self):
        def refuse():
            raise DbError("08006", "injected connection failure")
        with self.assertRaises(DbError):
            migration_window.migrate_in_window(self.controller, refuse, lambda db: [])
        self.assertTrue(self.closed())

    def test_a_failing_migration_closes_the_window(self):
        def boom(db):
            raise RuntimeError("injected migration failure")
        with self.assertRaises(RuntimeError):
            migration_window.migrate_in_window(self.controller, self.migrator, boom)
        self.assertTrue(self.closed())

    def test_a_failing_migrator_connection_closure_still_closes_the_window(self):
        sessions = []

        class Unclosable:
            def __init__(self, db):
                self.db = db

            def close(self):
                self.db.close()
                raise DbError("08006", "injected close failure")

        def connect():
            sessions.append(Unclosable(self.migrator()))
            return sessions[-1]
        try:
            migration_window.migrate_in_window(self.controller, connect, lambda db: [])
        except DbError:
            pass  # reporting the close failure is acceptable; leaving the window open is not
        self.assertTrue(self.closed(), migration_window.state(self.controller))
        self.assertEqual(migration_window.state(self.controller)["backends"], 0)


    def test_an_unverifiable_closure_is_critical_and_prevents_further_use(self):
        migration_window.open_window(self.controller)
        faulty = FaultyController(self.controller, "REVOKE ca_owner FROM ca_migrator", persistent=True)
        with self.assertRaises(migration_window.MigrationWindowCritical):
            migration_window.close_window(faulty, wait_seconds=0.5)
        self.assertTrue(migration_window.critical(self.controller))
        with self.assertRaises(migration_window.MigrationWindowCritical):
            migration_window.open_window(self.controller)
        with self.assertRaises(migration_window.MigrationWindowCritical):
            migration_window.migrate_in_window(self.controller, self.migrator, lambda db: [])
        record = migration_window.recover(self.controller)
        self.assertTrue(record["recovered"])
        self.assertFalse(migration_window.critical(self.controller))
        self.assertTrue(self.closed())

    def test_a_session_that_cannot_be_terminated_makes_the_closure_critical(self):
        migration_window.open_window(self.controller)
        session = self.migrator()
        self.addCleanup(session.close)
        faulty = FaultyController(self.controller, "pg_terminate_backend", persistent=True)
        with self.assertRaises(migration_window.MigrationWindowCritical):
            migration_window.close_window(faulty, wait_seconds=0.5)
        self.assertEqual(migration_window.state(self.controller)["backends"], 1)
        migration_window.recover(self.controller)
        self.assertEqual(migration_window.state(self.controller)["backends"], 0)
        with self.assertRaises(DbError):
            session.one("SELECT 1")

    def test_concurrent_window_requests_are_refused(self):
        other = _db.superuser()
        self.addCleanup(other.close)
        self.assertTrue(other.one("SELECT pg_try_advisory_lock(:k)", k=migration_window.WINDOW_LOCK)[0])
        try:
            with self.assertRaises(migration_window.MigrationWindowBusy):
                migration_window.migrate_in_window(self.controller, self.migrator, lambda db: [])
        finally:
            other.one("SELECT pg_advisory_unlock(:k)", k=migration_window.WINDOW_LOCK)

    def test_a_window_left_open_by_a_crashed_controller_is_closed_before_the_next(self):
        crashed = _db.superuser()
        migration_window.open_window(crashed)
        survivor = self.migrator()  # a migrator session of the crashed run, still connected
        crashed.close()  # the controller dies without closing: privileges and the session remain
        self.addCleanup(survivor.close)
        _, _, closed = migration_window.migrate_in_window(self.controller, self.migrator, lambda db: [],
                                                          self.events.append)
        self.assertEqual(self.events[0]["event"], "migration_window.closed")
        self.assertTrue(self.events[0]["recovered"])
        self.assertGreaterEqual(self.events[0]["terminated_sessions"], 1)
        with self.assertRaises(DbError):
            survivor.one("SELECT 1")
        self.assertTrue(self.closed())


@unittest.skipUnless(_db.AVAILABLE, _db.SKIP_REASON)
class AuditAuthorizationTests(unittest.TestCase):
    """GPT-003."""

    @classmethod
    def setUpClass(cls):
        cls.fx = _db.Fixture()
        cls.admin = cls.fx.connect("ca_platform_admin")
        cls.worker = cls.fx.connect("ca_worker")
        cls.relay_db = cls.fx.connect("ca_relay")
        cls.auditor = cls.fx.connect("ca_lifecycle")

    @classmethod
    def tearDownClass(cls):
        cls.fx.close()

    def raw_append(self, db, event, details="{}", subject="synthetic-subject"):
        return sqlstate(db.one, "SELECT ca_audit.append(:e, NULL, :s, CAST(:d AS jsonb))", e=event, s=subject,
                        d=details)

    def test_database_generated_events_cannot_be_asserted_by_a_role(self):
        for event in ("job.state_changed", "lifecycle.purged", "audit.purged"):
            with self.subTest(event=event):
                self.assertEqual(self.raw_append(self.worker, event, '{"from": "queued", "to": "succeeded"}'),
                                 "42501")

    def test_a_role_cannot_assert_an_event_outside_its_responsibility(self):
        self.assertEqual(self.raw_append(self.relay_db, "security_config.changed",
                                         '{"setting": "tls", "change": "updated"}'), "42501")

    def test_undeclared_or_sensitive_detail_fields_are_refused(self):
        for details in ('{"password": "synthetic-not-a-secret"}', '{"setting": "tls", "note": "free text"}',
                        '{"setting": "Has Spaces", "change": "updated"}', '{"setting": "tls", "change": "rewound"}'):
            with self.subTest(details=details):
                self.assertEqual(self.raw_append(self.admin, "security_config.changed", details), "22023")

    def test_records_carry_their_origin(self):
        self.assertIsNone(self.raw_append(self.admin, "security_config.changed",
                                          '{"setting": "tls", "change": "updated"}'))
        origins = {r[0]: r[1] for r in self.auditor.run(
            "SELECT DISTINCT ON (event_type) event_type, origin FROM ca_audit.record ORDER BY event_type, seq")}
        self.assertEqual(origins.get("security_config.changed"), "application_assertion")


class InterleavingAuditor:
    """Delegates to the auditor connection; just before the verifier reads the retention boundary, a purge
    commits on another connection (the concurrent interleaving GPT-004 describes, made deterministic)."""

    def __init__(self, inner, before_boundary):
        self.inner, self.before_boundary, self.fired = inner, before_boundary, False

    def one(self, sql, **params):
        if "purge_boundary" in sql and not self.fired:
            self.fired = True
            self.before_boundary()
        return self.inner.one(sql, **params)

    def run(self, sql, **params):
        return self.inner.run(sql, **params)

    def __getattr__(self, name):
        return getattr(self.inner, name)


@unittest.skipUnless(_db.AVAILABLE, _db.SKIP_REASON)
class AuditSnapshotTests(unittest.TestCase):
    """GPT-004. A fresh database per test: purges change the chain."""

    def setUp(self):
        self.fx = _db.Fixture()
        self.addCleanup(self.fx.close)
        self.admin = self.fx.connect("ca_platform_admin")
        self.auditor = self.fx.connect("ca_lifecycle")
        self.purger = self.fx.connect("ca_lifecycle")

    def append(self, n):
        for i in range(n):
            audit.append(self.admin, "security_config.changed", subject=f"setting-{i}",
                         details={"setting": "synthetic", "change": "updated"})

    def head(self):
        return audit.verify(self.auditor)["head"]

    def test_a_purge_between_reading_records_and_boundary_is_not_reported_as_tampering(self):
        self.append(5)
        upto = self.head()[0] - 2
        racing = InterleavingAuditor(self.auditor, lambda: self.purger.one(
            "SELECT ca_audit.purge_before(:s, interval '0')", s=upto))
        report = audit.verify(racing)
        self.assertTrue(racing.fired)
        self.assertEqual(report["status"], "intact", report)
        self.assertEqual(audit.verify(self.auditor)["status"], "intact")

    def test_concurrent_append_purge_and_verify_never_report_tampering(self):
        self.append(6)
        statuses, errors, stop = [], [], threading.Event()
        appender_db, purger_db, verifier_db = (self.fx.connect(r) for r in
                                              ("ca_platform_admin", "ca_lifecycle", "ca_lifecycle"))

        def guard(fn):
            def body():
                try:
                    fn()
                except Exception as exc:  # noqa: BLE001 - reported by the assertion below
                    errors.append(repr(exc))
            return body

        def appender():
            for i in range(40):
                audit.append(appender_db, "security_config.changed", subject=f"race-{i}",
                             details={"setting": "synthetic", "change": "updated"})

        def purger():
            for _ in range(10):
                report = audit.verify(purger_db)
                upto = report["head"][0] - 3 if report["head"] else 0
                if upto > (report["purged_by_policy_upto"] or 0):
                    purger_db.one("SELECT ca_audit.purge_before(:s, interval '0')", s=upto)

        def verifier():
            while not stop.is_set():
                statuses.append(audit.verify(verifier_db)["status"])

        threads = [threading.Thread(target=guard(f)) for f in (appender, purger)]
        checker = threading.Thread(target=guard(verifier))
        checker.start()
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=120)
        stop.set()
        checker.join(timeout=60)
        self.assertEqual(errors, [])
        self.assertTrue(statuses)
        self.assertEqual(set(statuses), {"intact"}, f"{len(statuses)} verifications")

    def test_a_trusted_checkpoint_older_than_the_retention_boundary_is_unverifiable(self):
        self.append(3)
        trusted = self.head()  # kept outside the database
        self.append(3)
        self.purger.one("SELECT ca_audit.purge_before(:s, interval '0')", s=trusted[0] + 1)
        report = audit.verify(self.auditor, trusted)
        self.assertEqual((report["status"], report["reason"]),
                         ("checkpoint_unverifiable", "trusted_checkpoint_precedes_retention_boundary"))

    def test_a_trusted_checkpoint_at_the_retention_boundary_still_verifies(self):
        self.append(4)
        trusted = self.head()
        self.append(2)
        self.purger.one("SELECT ca_audit.purge_before(:s, interval '0')", s=trusted[0])
        self.assertEqual(audit.verify(self.auditor, trusted)["status"], "intact")
        self.assertEqual(audit.verify(self.auditor, (trusted[0], "0" * 64))["status"], "rewritten")


@unittest.skipUnless(_db.AVAILABLE, _db.SKIP_REASON)
class PurgedRunAvailabilityTests(unittest.TestCase):
    """GPT-005. A fresh database per test: content addressing shares payloads across runs."""

    def setUp(self):
        self.fx = _db.Fixture()
        self.addCleanup(self.fx.close)
        self.db = FixtureDatabase(self.fx)
        self.lifecycle = self.fx.connect("ca_lifecycle")
        self.engine = self.fx.connect("ca_engine")

    def purge(self, run_id):
        lifecycle.mark(self.lifecycle, run_id, lifecycle.TEST_POLICY)
        return lifecycle.purge(self.lifecycle, run_id)

    def test_a_purged_run_whose_payload_is_kept_for_another_run_is_unavailable_by_policy(self):
        first, _, _ = pipeline.persist_and_seal(self.db.roles, "config-cause")
        second, _, _ = pipeline.persist_and_seal(self.db.roles, "config-cause")
        self.assertEqual(self.purge(first), 0)  # every payload is still needed by the unmarked second run
        self.assertEqual(lifecycle.tombstone(self.lifecycle, first)["state"], "purged")
        with self.assertRaises(read.EvidencePurgedByPolicy):
            read.load_sealed_run(self.engine, first)
        self.assertTrue(read.load_sealed_run(self.engine, second).evidence_records)

    def test_a_purged_run_without_evidence_records_is_unavailable_by_policy(self):
        variant = "config-cause"
        run_id, _, _ = pipeline.persist_records(self.db.roles, scenario.plan(variant), scenario.registry(),
                                                scenario.clock_domain_records(variant), [],
                                                scenario_id=f"scenario-001-{variant}-empty")
        self.assertEqual(read.load_sealed_run(self.engine, run_id).evidence_records, ())
        self.assertEqual(self.purge(run_id), 0)
        with self.assertRaises(read.EvidencePurgedByPolicy):
            read.load_sealed_run(self.engine, run_id)

    def test_corruption_of_an_unpurged_run_is_still_reported_as_corruption(self):
        run_id, _, _ = pipeline.persist_and_seal(self.db.roles, "configmap-unavailable")
        su = _db.superuser(self.fx.name)
        try:
            su.run("SET session_replication_role = replica")
            su.run("UPDATE ca.evidence_binding_record b SET record_bytes = ''::bytea FROM ca.run_evidence e "
                   "WHERE e.run_id = CAST(:r AS uuid) AND b.evidence_id = e.evidence_id "
                   "AND b.content_digest = e.content_digest", r=run_id)
            su.run("UPDATE ca.evidence_version v SET record_bytes = NULL, payload_state = 'purged' "
                   "FROM ca.run_evidence e WHERE e.run_id = CAST(:r AS uuid) AND v.evidence_id = e.evidence_id "
                   "AND v.content_digest = e.content_digest", r=run_id)
            su.run("SET session_replication_role = origin")
        finally:
            su.close()
        with self.assertRaises(read.EvidenceCorrupt):
            read.load_sealed_run(self.engine, run_id)


if __name__ == "__main__":
    unittest.main()
