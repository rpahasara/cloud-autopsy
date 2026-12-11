"""CA-MS-04 P1 and P2 against a real, disposable, synthetic-only PostgreSQL.

AT-04a reproduces CA4-OBS-01 on a database at the 0001-0011 baseline (the application role inserts jobs in
non-initial states); AT-04b shows migration 0012 refusing the same inserts while a legitimate enqueue still
works. AT-05 ROLE-01 regression cases; AT-01 the documented limitation (the application role chooses the
tenant); AT-03 a leftover tenant setting is refused; AT-30 a refused error code leaves the job unchanged;
AT-07 and AT-07b the migration privilege window; AT-08b the observed TLS state of a development connection.
"""

import hashlib
import shutil
import tempfile
import time
import unittest
import uuid
from pathlib import Path

import _db

if _db.AVAILABLE:
    from cloud_autopsy.core import identity as I
    from cloud_autopsy.db import bootstrap, migrate, migration_window, queue, tenancy, tls
    from cloud_autopsy.db.adapter import Database, DbError

NON_INITIAL = {
    "succeeded": "state, completed_at) VALUES (%s, 'succeeded', now())",
    "failed": "state, completed_at, last_error) VALUES (%s, 'failed', now(), 'synthetic_error')",
    "leased": "state, attempts, lease_owner, lease_token, lease_expires_at) "
              "VALUES (%s, 'leased', 1, 'forged-worker', gen_random_uuid(), now() + interval '1 hour')",
    "attempts_counted": "attempts) VALUES (%s, 5)",
    "error_preset": "last_error) VALUES (%s, 'synthetic_error')",
    "scheduled_in_past": "available_at) VALUES (%s, now() - interval '1 day')",
}
BASE_COLUMNS = "tenant_id, binding_id, job_type, idempotency_key, payload, payload_digest, max_attempts"
BASE_VALUES = "CAST(:t AS uuid), CAST(:b AS uuid), 'adapter.acquire', :k, :p, :d, 5"


def sqlstate(fn, *args, **kwargs):
    try:
        fn(*args, **kwargs)
    except DbError as exc:
        return exc.sqlstate
    return None


def new_tenant(admin):
    tenant_id, binding_id = str(uuid.uuid4()), str(uuid.uuid4())
    tenancy.create_tenant(admin, tenant_id, "t-" + tenant_id[:8])
    tenancy.create_binding(admin, I.Binding(tenant_id, binding_id, "k8s", "kind-synthetic",
                                            ("c0ffee00-0000-4000-8000-000000000001",), frozenset({"default"})))
    return tenant_id, binding_id


def raw_insert(db, tenant_id, binding_id, case):
    payload = b'{"synthetic":true}'
    digest = "ca-jcs-profile-sha256/0.1-provisional:" + hashlib.sha256(payload).hexdigest()
    sql = f"INSERT INTO ca_platform.job ({BASE_COLUMNS}, " + NON_INITIAL[case] % BASE_VALUES
    with tenancy.tenant_transaction(db, tenant_id):
        db.run(sql, t=tenant_id, b=binding_id, k="k-" + uuid.uuid4().hex, p=payload, d=digest)


def baseline_dir(tmp):
    baseline = Path(tmp) / "migrations-0001-0011"
    baseline.mkdir()
    for m in migrate.discover():
        if m.version <= 11:
            shutil.copyfile(migrate.MIGRATIONS_DIR / m.filename, baseline / m.filename)
    return baseline


@unittest.skipUnless(_db.AVAILABLE, _db.SKIP_REASON)
class JobInsertBaselineTests(unittest.TestCase):
    """AT-04a: the defect as it exists at the approved baseline (migrations 0001-0011 only)."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="ca-ms04-baseline-")
        cls.fx = _db.Fixture(migrations_dir=baseline_dir(cls.tmp))
        cls.admin = cls.fx.connect("ca_platform_admin")
        cls.app = cls.fx.connect("ca_platform_app")

    @classmethod
    def tearDownClass(cls):
        cls.fx.close()
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_at04a_baseline_lets_the_application_role_insert_non_initial_jobs(self):
        self.assertEqual(self.fx.applied[-1], "0011_platform_tenancy_queue.sql")
        tenant_id, binding_id = new_tenant(self.admin)
        observed = {case: sqlstate(raw_insert, self.app, tenant_id, binding_id, case) for case in NON_INITIAL}
        print(f"\nAT-04a baseline 0001-0011, ca_platform_app inserts (None = accepted): {observed}")
        # CA4-OBS-01 reproduced: every non-initial insert is accepted at the baseline.
        self.assertEqual(observed, {case: None for case in NON_INITIAL})
        with tenancy.tenant_transaction(self.app, tenant_id):
            states = sorted(r[0] for r in self.app.run("SELECT state::text FROM ca_platform.job"))
        self.assertIn("succeeded", states)
        self.assertIn("leased", states)


@unittest.skipUnless(_db.AVAILABLE, _db.SKIP_REASON)
class JobInsertCorrectedTests(unittest.TestCase):
    """AT-04b (after migration 0012) and AT-05 (ROLE-01 regression cases)."""

    @classmethod
    def setUpClass(cls):
        cls.fx = _db.Fixture()
        cls.admin = cls.fx.connect("ca_platform_admin")
        cls.app = cls.fx.connect("ca_platform_app")
        cls.worker = cls.fx.connect("ca_worker")

    @classmethod
    def tearDownClass(cls):
        cls.fx.close()

    def test_at04b_non_initial_inserts_are_refused(self):
        self.assertIn("0012_job_insert_initial_state.sql", self.fx.applied)
        tenant_id, binding_id = new_tenant(self.admin)
        observed = {case: sqlstate(raw_insert, self.app, tenant_id, binding_id, case) for case in NON_INITIAL}
        print(f"\nAT-04b after 0012, ca_platform_app inserts: {observed}")
        self.assertEqual(observed, {case: "42501" for case in NON_INITIAL})
        with tenancy.tenant_transaction(self.app, tenant_id):
            self.assertEqual(self.app.one("SELECT count(*) FROM ca_platform.job")[0], 0)

    def test_at04b_trigger_refuses_non_initial_rows_even_for_a_role_without_column_limits(self):
        tenant_id, binding_id = new_tenant(self.admin)
        su = _db.superuser(self.fx.name)  # a superuser is not limited by column privileges; the trigger still applies
        try:
            for case in NON_INITIAL:
                if case == "scheduled_in_past":
                    continue  # scheduling is restricted by privileges only; the trigger checks state fields
                with self.subTest(case=case):
                    self.assertEqual(sqlstate(raw_insert, su, tenant_id, binding_id, case), "42501")
        finally:
            su.close()

    def test_at04b_legitimate_enqueue_still_works_in_the_initial_state(self):
        tenant_id, binding_id = new_tenant(self.admin)
        job_id, created = queue.enqueue(self.app, tenant_id, binding_id, "synthetic.echo", "k-1", {"n": 1})
        self.assertTrue(created)
        with tenancy.tenant_transaction(self.app, tenant_id):
            row = self.app.one("SELECT state::text, attempts, lease_token, last_error, completed_at "
                               "FROM ca_platform.job WHERE job_id = CAST(:j AS uuid)", j=job_id)
        self.assertEqual(list(row), ["queued", 0, None, None, None])
        self.assertEqual(queue.enqueue(self.app, tenant_id, binding_id, "synthetic.echo", "k-1", {"n": 1}),
                         (job_id, False))

    def test_at05_role01_regression_cases(self):
        su = _db.superuser(self.fx.name)
        try:
            check = su.one("SELECT pg_get_constraintdef(oid) FROM pg_constraint WHERE conrelid = "
                           "'ca_platform.job'::regclass AND pg_get_constraintdef(oid) LIKE '%completed_at IS NOT NULL%'")
        finally:
            su.close()
        self.assertIsNotNone(check)  # case 1: the terminal-state constraint of 0011:91 exists
        tenant_id, binding_id = new_tenant(self.admin)
        queue.enqueue(self.app, tenant_id, binding_id, "synthetic.echo", "k-r1", {"n": 2})
        job = queue.claim(self.worker, tenant_id, "worker-1", ["synthetic.echo"], lease_seconds=60)[0]

        def update(sql):
            with tenancy.tenant_transaction(self.worker, tenant_id):
                self.worker.run(sql + " WHERE job_id = CAST(:j AS uuid)", j=job.job_id)
        # case 2: completed_at on a leased job without a state change
        self.assertEqual(sqlstate(update, "UPDATE ca_platform.job SET completed_at = now()"), "23514")
        # case 3: succeeded without completed_at
        self.assertEqual(sqlstate(update, "UPDATE ca_platform.job SET state = 'succeeded', lease_owner = NULL, "
                                          "lease_token = NULL, lease_expires_at = NULL"), "23514")
        # case 5: the application role cannot insert completed_at at all (CA4-OBS-01 corrected)
        self.assertEqual(sqlstate(raw_insert, self.app, tenant_id, binding_id, "succeeded"), "42501")
        # case 4 (clearing completed_at on a terminal job) is covered by test_platform_queue_db.py

    def test_at30_refused_error_code_leaves_the_job_unchanged(self):
        tenant_id, binding_id = new_tenant(self.admin)
        queue.enqueue(self.app, tenant_id, binding_id, "synthetic.echo", "k-e1", {"n": 3})
        job = queue.claim(self.worker, tenant_id, "worker-1", ["synthetic.echo"], lease_seconds=60)[0]
        for code, retryable in (("unregistered_code", True), ("payload_digest_mismatch", True)):
            with self.assertRaises(queue.QueueError):
                queue.fail(self.worker, job, code, retryable=retryable)
        with tenancy.tenant_transaction(self.worker, tenant_id):
            row = self.worker.one("SELECT state::text, last_error FROM ca_platform.job WHERE job_id = CAST(:j AS uuid)",
                                  j=job.job_id)
        self.assertEqual(list(row), ["leased", None])
        self.assertEqual(queue.fail(self.worker, job, "payload_digest_mismatch", retryable=False), "failed")

    def test_at01_documented_limitation_application_role_chooses_the_tenant(self):
        """RLS-01 limitation, kept on purpose: this test passes while the limitation exists."""
        tenant_a, binding_a = new_tenant(self.admin)
        tenant_b, _ = new_tenant(self.admin)
        with tenancy.tenant_transaction(self.app, tenant_b):
            seen = self.app.run("SELECT binding_id::text FROM ca_platform.provider_binding")
        self.assertNotIn([binding_a], seen)  # RLS confines a correctly scoped transaction
        with tenancy.tenant_transaction(self.app, tenant_b):
            self.app.run("SELECT set_config('ca.tenant_id', :t, true)", t=tenant_a)
            seen = self.app.run("SELECT binding_id::text FROM ca_platform.provider_binding")
            self.app.run("SELECT set_config('ca.tenant_id', :t, true)", t=tenant_b)
        # A role that can run SQL can choose any tenant: tenant A's binding is visible. Not a boundary
        # against a compromised application role (S-03-01; the tenant-authority decision stays open).
        self.assertIn([binding_a], seen)

    def test_at03_leftover_tenant_setting_is_refused(self):
        tenant_id, _ = new_tenant(self.admin)
        self.app.run("SELECT set_config('ca.tenant_id', :t, false)", t=tenant_id)  # session level, planted
        try:
            with self.assertRaises(tenancy.TenantContextError):
                with tenancy.tenant_transaction(self.app, tenant_id):
                    self.fail("the body must not run on a contaminated connection")
        finally:
            self.app.run("RESET ca.tenant_id")
        with tenancy.tenant_transaction(self.app, tenant_id):
            self.assertEqual(self.app.one("SELECT count(*) FROM ca_platform.tenant")[0], 1)


@unittest.skipUnless(_db.AVAILABLE, _db.SKIP_REASON)
class MigrationWindowTests(unittest.TestCase):
    """AT-07 and AT-07b. Roles are cluster-wide: every test reopens the window for the remaining suites."""

    def setUp(self):
        _db.ensure_roles()
        self.controller = _db.superuser()
        self.audit = []

    def tearDown(self):
        try:
            migration_window.open_window(self.controller)
        finally:
            self.controller.close()

    def migrator(self, database="cloud_autopsy_synthetic"):
        return Database(_db.endpoint(database), "ca_migrator", _db.ensure_roles()["ca_migrator"])

    def test_at07_closed_window_refuses_login_and_set_role(self):
        record = migration_window.close_window(self.controller, self.audit.append)
        self.assertEqual(record["state"], {"login": False, "owner_set": False, "backends": 0})
        with self.assertRaises(DbError) as ctx:
            self.migrator()
        self.assertEqual(ctx.exception.sqlstate, "28000")
        fx = None
        try:
            migration_window.open_window(self.controller)
            fx = _db.Fixture()
            migration_window.close_window(self.controller)
            worker = fx.connect("ca_worker")
            self.assertEqual(sqlstate(worker.run, "SET ROLE ca_owner"), "42501")
        finally:
            migration_window.open_window(self.controller)
            if fx is not None:
                fx.close()
        self.assertEqual([r["event"] for r in self.audit], ["migration_window.closed"])

    def test_at07b_open_migrator_session_is_terminated_at_closure(self):
        migration_window.open_window(self.controller, self.audit.append)
        session = self.migrator()
        self.assertEqual(session.one("SELECT 1")[0], 1)
        record = migration_window.close_window(self.controller, self.audit.append)
        print(f"\nAT-07b closure record: {record}")
        self.assertGreaterEqual(record["terminated_sessions"], 1)
        self.assertEqual(migration_window.state(self.controller)["backends"], 0)
        with self.assertRaises(DbError):
            session.one("SELECT 1")  # the session that was open during the window no longer works
        session.close()
        with self.assertRaises(DbError):
            self.migrator()
        self.assertEqual([r["event"] for r in self.audit], ["migration_window.opened", "migration_window.closed"])

    def test_migrate_in_window_applies_and_always_closes(self):
        name = f"ca_it_win_{uuid.uuid4().hex[:10]}"
        bootstrap.create_database(self.controller, name)
        admin = _db.superuser(name)
        try:
            bootstrap.harden_database(admin)
        finally:
            admin.close()
        try:
            applied, opened, closed = migration_window.migrate_in_window(
                self.controller, lambda: self.migrator(name), migrate.apply, self.audit.append)
            self.assertEqual(applied, [m.filename for m in migrate.discover()])
            self.assertEqual(closed["state"]["login"], False)
            # CA4-GPT-001: the window the other suites leave open is first closed as a recovery (recorded).
            self.assertEqual([r["event"] for r in self.audit],
                             ["migration_window.closed", "migration_window.opened", "migration_window.applied",
                              "migration_window.closed"])
            self.assertTrue(self.audit[0]["recovered"])
            # A failing apply still closes the window.
            with self.assertRaises(RuntimeError):
                migration_window.migrate_in_window(self.controller, lambda: self.migrator(name),
                                                   lambda db: (_ for _ in ()).throw(RuntimeError("synthetic")))
            self.assertFalse(migration_window.state(self.controller)["login"])
        finally:
            bootstrap.drop_database(self.controller, name)


@unittest.skipUnless(_db.AVAILABLE, _db.SKIP_REASON)
class DevelopmentTlsObservationTests(unittest.TestCase):
    """AT-08b, before any change: observe what a development-mode connection actually uses."""

    def test_at08b_development_connection_state_is_observed_not_assumed(self):
        passwords = _db.ensure_roles()
        db = Database(_db.endpoint("cloud_autopsy_synthetic"), "ca_worker", passwords["ca_worker"])
        try:
            on, version, cipher = tls.session_tls(db)
            server_ssl = db.one("SELECT current_setting('ssl')")[0]
        finally:
            db.close()
        print(f"\nAT-08b development mode observation: server ssl={server_ssl}, session ssl={on}, "
              f"version={version}, cipher={cipher}")
        # Observed in this disposable environment: the server runs with ssl=off (db/test/compose.yaml), so a
        # development connection is plaintext on loopback. Secure mode is tested in test_ca_ms04_tls_db.py.
        self.assertEqual(server_ssl, "off")
        self.assertEqual((on, version), (False, None))


if __name__ == "__main__":
    unittest.main()
