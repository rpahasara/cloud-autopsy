"""CA-AIR-003 (DeepSeek review of 31b55ad) AUDIT-02 and MIGRATION-01 against a real, disposable, synthetic-only
PostgreSQL. A test that fails on the reviewed code reproduces the finding; one that passes there disproves that
part of it (see docs/platform/ca-ms-04/reviews/CA-AIR-003-deepseek.md).

* AUDIT-02: database-generated events cannot be forged by any ordinary role; an application assertion is
  accepted only from the roles its policy names, and records the database session role as its actor, which
  the caller cannot choose. An assertion is recorded as an assertion, not as an established fact.
* MIGRATION-01: sessions that already act as ``ca_owner``, and ``SET ROLE ca_owner`` attempted while the window
  is closing, do not survive a successful closure; owner authority cannot extend itself during the window.
"""

import unittest

import _db

if _db.AVAILABLE:
    from cloud_autopsy.db import migration_window
    from cloud_autopsy.db.adapter import Database, DbError


def sqlstate(fn, *args, **kwargs):
    try:
        fn(*args, **kwargs)
    except DbError as exc:
        return exc.sqlstate
    return None


OWNER_CAPABLE_SQL = (  # backends, other than the asking one, whose login role is the migrator or can SET ROLE ca_owner
    "SELECT count(*) FROM pg_stat_activity a JOIN pg_roles r ON r.rolname = a.usename "
    "WHERE a.pid <> pg_backend_pid() AND NOT r.rolsuper "
    "AND (r.rolname IN ('ca_migrator', 'ca_owner') OR pg_has_role(r.oid, 'ca_owner', 'SET'))")


class HookedController:
    """Delegates to a real controller; after a statement containing a key runs, calls that key's action once."""

    def __init__(self, inner, after):
        self.inner, self.after, self.results = inner, dict(after), {}

    def _then(self, sql):
        for key in list(self.after):
            if key in sql:
                self.results[key] = self.after.pop(key)()

    def run(self, sql, **params):
        rows = self.inner.run(sql, **params)
        self._then(sql)
        return rows

    def one(self, sql, **params):
        row = self.inner.one(sql, **params)
        self._then(sql)
        return row

    def __getattr__(self, name):
        return getattr(self.inner, name)


@unittest.skipUnless(_db.AVAILABLE, _db.SKIP_REASON)
class MigrationClosureTests(unittest.TestCase):
    """MIGRATION-01. Roles are cluster-wide: each test leaves the window open again for the other suites."""

    def setUp(self):
        self.passwords = _db.ensure_roles()
        self.controller = _db.superuser()
        migration_window.close_window(self.controller)

    def tearDown(self):
        try:
            migration_window.recover(self.controller)
            migration_window.open_window(self.controller)
        finally:
            self.controller.close()

    def migrator(self):
        db = Database(_db.endpoint("cloud_autopsy_synthetic"), "ca_migrator", self.passwords["ca_migrator"])
        self.addCleanup(db.close)
        return db

    def owner_capable(self):
        return self.controller.one(OWNER_CAPABLE_SQL)[0]

    def assert_dead(self, session):
        with self.assertRaises(DbError):
            session.one("SELECT 1")

    def test_a_session_already_acting_as_owner_does_not_survive_closure(self):
        migration_window.open_window(self.controller)
        session = self.migrator()
        session.run("SET ROLE ca_owner")
        self.assertEqual(session.one("SELECT current_user")[0], "ca_owner")
        record = migration_window.close_window(self.controller)
        self.assertGreaterEqual(record["terminated_sessions"], 1)
        self.assert_dead(session)
        self.assertEqual(self.owner_capable(), 0)

    def test_set_role_attempted_while_the_window_closes(self):
        migration_window.open_window(self.controller)
        early, late = self.migrator(), self.migrator()
        hooked = HookedController(self.controller, {
            # after NOLOGIN, before the membership is revoked: the SET ROLE still succeeds
            "NOLOGIN": lambda: sqlstate(early.run, "SET ROLE ca_owner"),
            # after the revocation: the SET ROLE is refused
            "REVOKE ca_owner FROM ca_migrator": lambda: sqlstate(late.run, "SET ROLE ca_owner"),
        })
        migration_window.close_window(hooked)
        self.assertIsNone(hooked.results["NOLOGIN"])
        self.assertEqual(hooked.results["REVOKE ca_owner FROM ca_migrator"], "42501")
        self.assert_dead(early)
        self.assert_dead(late)
        self.assertEqual(self.owner_capable(), 0)
        state = migration_window.state(self.controller)
        self.assertEqual((state["login"], state["owner_set"], state["backends"]), (False, False, 0))

    def test_owner_authority_cannot_extend_itself_during_the_window(self):
        migration_window.open_window(self.controller)
        session = self.migrator()
        session.run("SET ROLE ca_owner")
        for statement in ("ALTER ROLE ca_owner WITH LOGIN", "ALTER ROLE ca_migrator WITH LOGIN",
                          "GRANT ca_owner TO ca_worker", "CREATE ROLE ca_air003_probe LOGIN",
                          "ALTER ROLE ca_worker WITH CREATEROLE"):
            with self.subTest(statement=statement):
                self.assertEqual(sqlstate(session.run, statement), "42501")
        migration_window.close_window(self.controller)
        self.assert_dead(session)
        members = self.controller.run(
            "SELECT r.rolname FROM pg_auth_members m JOIN pg_roles o ON o.oid = m.roleid "
            "JOIN pg_roles r ON r.oid = m.member WHERE o.rolname = 'ca_owner' AND NOT r.rolsuper")
        self.assertEqual(members, [])

    def test_closure_is_not_verified_while_another_role_can_act_as_owner(self):
        """Added with the correction: an extension of owner authority (simulated here by the superuser, since
        owner authority itself cannot grant it) keeps the closure unverified, so it is critical, not closed."""
        migration_window.open_window(self.controller)
        self.controller.run("GRANT ca_owner TO ca_worker WITH INHERIT FALSE, SET TRUE")
        try:
            with self.assertRaises(migration_window.MigrationWindowCritical):
                migration_window.close_window(self.controller, wait_seconds=0.5)
            self.assertEqual(migration_window.owner_exposure(self.controller)["owner_members"], 1)
        finally:
            self.controller.run("REVOKE ca_owner FROM ca_worker")
        migration_window.recover(self.controller)
        self.assertEqual(migration_window.owner_exposure(self.controller),
                         {"owner_capable": 0, "owner_members": 0, "owner_login": False})

    def test_no_new_session_can_log_in_after_closure(self):
        migration_window.open_window(self.controller)
        migration_window.close_window(self.controller)
        with self.assertRaises(DbError):
            self.migrator()


@unittest.skipUnless(_db.AVAILABLE, _db.SKIP_REASON)
class AuditAssertionTests(unittest.TestCase):
    """AUDIT-02."""

    @classmethod
    def setUpClass(cls):
        cls.fx = _db.Fixture()
        cls.roles = {r: cls.fx.connect(r) for r in ("ca_worker", "ca_relay", "ca_platform_app", "ca_platform_admin",
                                                     "ca_lifecycle")}

    @classmethod
    def tearDownClass(cls):
        cls.fx.close()

    def append(self, role, event, details):
        return sqlstate(self.roles[role].one, "SELECT ca_audit.append(:e, NULL, 'synthetic-subject', CAST(:d AS jsonb))",
                        e=event, d=details)

    def test_database_generated_events_cannot_be_forged_by_any_ordinary_role(self):
        for role in self.roles:
            for event in ("job.state_changed", "lifecycle.marked", "lifecycle.purged", "audit.checkpoint",
                          "audit.purged"):
                with self.subTest(role=role, event=event):
                    self.assertEqual(self.append(role, event, "{}"), "42501")

    def test_ordinary_roles_cannot_write_records_directly(self):
        for role in self.roles:
            with self.subTest(role=role):
                self.assertEqual(sqlstate(self.roles[role].run,
                                          "INSERT INTO ca_audit.record (event_type) VALUES ('job.state_changed')"),
                                 "42501")

    def test_a_role_cannot_claim_another_operational_roles_assertion(self):
        relay = '{"published_not_delivered": 0, "delivered_not_published": 0, "unknown_to_outbox": 0}'
        isolation = '{"adapter": "synthetic-k8s", "stage": "launcher"}'
        window = '{"login": false, "owner_set": false, "backends": 0}'
        for role, event, details in (("ca_worker", "relay.reconciled", relay),
                                     ("ca_relay", "adapter.isolation_refused", isolation),
                                     ("ca_platform_app", "adapter.isolation_refused", isolation),
                                     ("ca_worker", "migration_window.closed", window),
                                     ("ca_relay", "security_config.changed", '{"setting": "tls", "change": "updated"}')):
            with self.subTest(role=role, event=event):
                self.assertEqual(self.append(role, event, details), "42501")

    def test_the_actor_is_the_session_role_and_cannot_be_supplied(self):
        isolation = '{"adapter": "synthetic-k8s", "stage": "launcher"}'
        self.assertIsNone(self.append("ca_worker", "adapter.isolation_refused", isolation))
        self.assertEqual(self.append("ca_worker", "adapter.isolation_refused",
                                     '{"adapter": "synthetic-k8s", "stage": "launcher", "actor_role": "ca_relay"}'),
                         "22023")
        row = self.roles["ca_lifecycle"].one(
            "SELECT actor_role, origin FROM ca_audit.record WHERE event_type = 'adapter.isolation_refused' "
            "ORDER BY seq DESC LIMIT 1")
        self.assertEqual(tuple(row), ("ca_worker", "application_assertion"))
        self.assertEqual(sqlstate(self.roles["ca_worker"].run, "SET ROLE ca_relay"), "42501")


if __name__ == "__main__":
    unittest.main()
