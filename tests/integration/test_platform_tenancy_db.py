"""CA-MS-03 FND-009 against a real disposable PostgreSQL: tenant isolation in schema ca_platform.

- migration 0011 is additive: schema ca is untouched, historical results replay identically after an upgrade
  from the 0001-0010 baseline, and no historical row is assigned to a (fabricated) tenant;
- row-level security is enabled and forced on every platform table and fails closed without a valid tenant;
- cross-tenant reads, writes and associations are refused, and a tenant switch inside a transaction rolls back;
- the four platform roles are unprivileged, cannot bypass RLS and have no privilege on schema ca.
Synthetic tenants and bindings only.
"""

import shutil
import tempfile
import unittest
import uuid
from pathlib import Path

import _db

# The tenant IDs contain hex letters, so their upper-case forms differ and must be refused.
TENANT_A = "a1111111-1111-4111-8111-11111111111a"
TENANT_B = "b2222222-2222-4222-8222-22222222222b"
BINDING_A = "aaaaaaaa-0000-4000-8000-000000000001"
BINDING_B = "bbbbbbbb-0000-4000-8000-000000000001"
PLATFORM_ROLES = ("ca_platform_admin", "ca_platform_app", "ca_worker", "ca_relay")
TABLES = ("tenant", "provider_binding", "resource_identity", "job", "outbox_event")
VECTORS = _db.REPO / "src" / "cloud_autopsy" / "core" / "vectors"
CONFIG_CAUSE = "c95ad8038fada020162fa4add60429e500eabe1ced7687bf9b50e8b0868f58a5"

if _db.AVAILABLE:
    from cloud_autopsy.app import pipeline
    from cloud_autopsy.core import identity as I
    from cloud_autopsy.core import registry as R
    from cloud_autopsy.db import migrate, results, tenancy
    from cloud_autopsy.db.adapter import DbError
    from test_bundles import FixtureDatabase


def sqlstate(fn, *args, **kwargs):
    try:
        fn(*args, **kwargs)
    except DbError as exc:
        return exc.sqlstate
    return None


def k8s_binding(tenant, binding_id, sub_scopes=("default", "payments")):
    return I.Binding(tenant, binding_id, "k8s", "kind-synthetic", ("c0ffee00-0000-4000-8000-000000000001",),
                     frozenset(sub_scopes))


@unittest.skipUnless(_db.AVAILABLE, _db.SKIP_REASON)
class TenancyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fx = _db.Fixture()
        cls.admin = cls.fx.connect("ca_platform_admin")
        cls.app = cls.fx.connect("ca_platform_app")
        cls.worker = cls.fx.connect("ca_worker")
        cls.reg = R.load((VECTORS / "ca-resource-registry-0.1-synthetic.json").read_bytes())
        for tenant, slug, binding_id in ((TENANT_A, "tenant-a", BINDING_A), (TENANT_B, "tenant-b", BINDING_B)):
            tenancy.create_tenant(cls.admin, tenant, slug)
            tenancy.create_binding(cls.admin, k8s_binding(tenant, binding_id))

    @classmethod
    def tearDownClass(cls):
        cls.fx.close()

    def superuser(self):
        admin = _db.superuser(self.fx.name)
        self.addCleanup(admin.close)
        return admin

    def pod(self, tenant=TENANT_A, binding_id=BINDING_A, uid=None):
        return self.reg.extract(k8s_binding(tenant, binding_id), "k8s.core.pod",
                                {"metadata": {"uid": uid or uuid.uuid4().hex, "namespace": "default"}})

    def test_0011_is_applied_last_and_adds_nothing_to_schema_ca(self):
        # CA-MS-04: 0012 now follows 0011; expectation updated from "0011 is last", recorded for review.
        # CA-MS-04: 0013 and 0014 follow; expectation updated, recorded for review.
        self.assertEqual(self.fx.applied[-4:], ["0011_platform_tenancy_queue.sql", "0012_job_insert_initial_state.sql",
                                                "0013_platform_audit.sql", "0014_lifecycle_purge_tombstones.sql"])
        su = self.superuser()
        self.assertEqual(su.run("SELECT table_name FROM information_schema.columns "
                                "WHERE table_schema = 'ca' AND column_name = 'tenant_id'"), [])
        tables = sorted(r[0] for r in su.run("SELECT tablename FROM pg_tables WHERE schemaname = 'ca_platform'"))
        self.assertEqual(tables, sorted(TABLES))

    def test_row_level_security_is_enabled_and_forced_on_every_table(self):
        rows = self.superuser().run(
            "SELECT c.relname, c.relrowsecurity, c.relforcerowsecurity, "
            "(SELECT count(*) FROM pg_policy p WHERE p.polrelid = c.oid) FROM pg_class c "
            "JOIN pg_namespace n ON n.oid = c.relnamespace WHERE n.nspname = 'ca_platform' AND c.relkind = 'r'")
        self.assertEqual({r[0]: tuple(r[1:]) for r in rows}, {t: (True, True, 1) for t in TABLES})

    def test_platform_roles_are_unprivileged_and_have_no_access_to_schema_ca(self):
        su = self.superuser()
        rows = su.run("SELECT rolname, rolsuper, rolcreaterole, rolcreatedb, rolbypassrls, rolreplication, rolinherit, "
                      "rolcanlogin FROM pg_roles WHERE rolname = ANY(CAST(:n AS text[]))", n=list(PLATFORM_ROLES))
        self.assertEqual({r[0]: tuple(r[1:]) for r in rows},
                         {r: (False, False, False, False, False, False, True) for r in PLATFORM_ROLES})
        for role in PLATFORM_ROLES:
            with self.subTest(role=role):
                self.assertFalse(su.one("SELECT has_schema_privilege(:r, 'ca', 'USAGE')", r=role)[0])
                destructive = su.run(
                    "SELECT c.relname, p.priv FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
                    "CROSS JOIN (VALUES ('DELETE'), ('TRUNCATE')) AS p(priv) "
                    "WHERE n.nspname IN ('ca', 'ca_platform') AND has_table_privilege(:r, c.oid, p.priv)", r=role)
                self.assertEqual(destructive, [])
        # Historical roles have no privilege on the platform schema.
        for role in ("ca_planner", "ca_ingest", "ca_sealer", "ca_reader", "ca_engine", "ca_result_writer",
                     "ca_evaluator", "ca_lifecycle", "ca_migrator"):
            with self.subTest(role=role):
                self.assertFalse(su.one("SELECT has_schema_privilege(:r, 'ca_platform', 'USAGE')", r=role)[0])

    def test_missing_or_invalid_tenant_context_fails_closed(self):
        for setting in (None, "", "not-a-uuid", TENANT_A.upper(), TENANT_A + " "):
            with self.subTest(setting=setting):
                with self.app.transaction():
                    if setting is not None:
                        self.app.run("SELECT set_config('ca.tenant_id', :t, true)", t=setting)
                    self.assertEqual(self.app.one("SELECT count(*) FROM ca_platform.provider_binding")[0], 0)
                    self.assertEqual(self.app.one("SELECT count(*) FROM ca_platform.tenant")[0], 0)

                def insert():
                    with self.app.transaction():
                        if setting is not None:
                            self.app.run("SELECT set_config('ca.tenant_id', :t, true)", t=setting)
                        self.app.run("INSERT INTO ca_platform.resource_identity (tenant_id, car, binding_id, "
                                     "resource_type, identity_version) VALUES (CAST(:t AS uuid), "
                                     "'car:k8s:p:s:k8s.core.pod:x', CAST(:b AS uuid), 'k8s.core.pod', "
                                     "'ca-resource-identity/0.1')", t=TENANT_A, b=BINDING_A)
                self.assertEqual(sqlstate(insert), "42501")

    def test_each_tenant_sees_only_its_own_rows(self):
        for tenant, binding_id in ((TENANT_A, BINDING_A), (TENANT_B, BINDING_B)):
            with self.subTest(tenant=tenant):
                with tenancy.tenant_transaction(self.app, tenant):
                    rows = self.app.run("SELECT tenant_id::text, binding_id::text FROM ca_platform.provider_binding")
                self.assertEqual([tuple(r) for r in rows], [(tenant, binding_id)])

    def test_cross_tenant_writes_and_associations_are_refused(self):
        other = self.pod(TENANT_B, BINDING_B)
        with self.assertRaises(DbError) as ctx:
            with tenancy.tenant_transaction(self.worker, TENANT_A):
                tenancy.record_identities(self.worker, [other])
        self.assertEqual(ctx.exception.sqlstate, "42501")  # row-level security WITH CHECK
        forged = I.ResourceIdentity(TENANT_A, BINDING_B, other.car, other.type_key)
        with self.assertRaises(DbError) as ctx:
            with tenancy.tenant_transaction(self.worker, TENANT_A):
                tenancy.record_identities(self.worker, [forged])
        self.assertEqual(ctx.exception.sqlstate, "23503")  # composite foreign key: B's binding is not A's
        with self.assertRaises(DbError) as ctx:
            tenancy.create_binding(self.admin, k8s_binding(TENANT_A, BINDING_B))
        self.assertEqual(ctx.exception.sqlstate, "23505")  # a binding ID can never move to another tenant

    def test_identities_are_tenant_scoped_and_idempotent(self):
        a = self.pod(uid="shared-uid-1")
        b = self.pod(TENANT_B, BINDING_B, uid="shared-uid-1")
        self.assertEqual(a.car, b.car)
        for ident, db in ((a, self.worker), (b, self.worker)):
            with tenancy.tenant_transaction(db, ident.tenant_id):
                self.assertEqual(tenancy.record_identities(db, [ident]), 1)
            with tenancy.tenant_transaction(db, ident.tenant_id):
                self.assertEqual(tenancy.record_identities(db, [ident]), 0)
        for tenant in (TENANT_A, TENANT_B):
            with tenancy.tenant_transaction(self.app, tenant):
                rows = self.app.run("SELECT tenant_id::text FROM ca_platform.resource_identity WHERE car = :c", c=a.car)
            self.assertEqual([r[0] for r in rows], [tenant])

    def test_context_does_not_leak_to_the_next_transaction(self):
        with tenancy.tenant_transaction(self.app, TENANT_A):
            self.assertEqual(self.app.one("SELECT count(*) FROM ca_platform.provider_binding")[0], 1)
        with self.app.transaction():
            self.assertIn(self.app.one("SELECT current_setting('ca.tenant_id', true)")[0], (None, ""))
            self.assertEqual(self.app.one("SELECT count(*) FROM ca_platform.provider_binding")[0], 0)

    def test_tenant_switch_inside_a_transaction_rolls_back(self):
        ident = self.pod()
        with self.assertRaises(tenancy.TenantContextError):
            with tenancy.tenant_transaction(self.worker, TENANT_A):
                tenancy.record_identities(self.worker, [ident])
                self.worker.run("SELECT set_config('ca.tenant_id', :t, true)", t=TENANT_B)
        with tenancy.tenant_transaction(self.app, TENANT_A):
            self.assertIsNone(self.app.one("SELECT 1 FROM ca_platform.resource_identity WHERE car = :c", c=ident.car))

    def test_invalid_tenant_is_refused_before_any_statement(self):
        for bad in ("", "tenant-a", TENANT_A.upper(), None):
            with self.subTest(bad=bad):
                with self.assertRaises(tenancy.TenantContextError):
                    with tenancy.tenant_transaction(self.app, bad):
                        pass

    def test_bindings_round_trip_and_are_digest_verified(self):
        self.assertEqual(tenancy.load_binding(self.app, TENANT_A, BINDING_A), k8s_binding(TENANT_A, BINDING_A))
        with self.assertRaises(LookupError):
            tenancy.load_binding(self.app, TENANT_A, BINDING_B)  # B's binding is invisible to A
        extra = "aaaaaaaa-0000-4000-8000-0000000000ff"
        tenancy.create_binding(self.admin, k8s_binding(TENANT_A, extra))
        su = self.superuser()  # closed by its own cleanup, which runs after this one
        self.addCleanup(su.run, "DELETE FROM ca_platform.provider_binding WHERE binding_id = CAST(:b AS uuid)", b=extra)
        self.superuser().run("UPDATE ca_platform.provider_binding SET sub_scopes = '{default,kube-system}' "
                             "WHERE binding_id = CAST(:b AS uuid)", b=extra)
        with self.assertRaises(tenancy.TenantContextError):
            tenancy.load_binding(self.app, TENANT_A, extra)

    def test_no_historical_row_belongs_to_a_tenant(self):
        su = self.superuser()
        self.assertEqual(su.one("SELECT count(*) FROM ca_platform.tenant")[0], 2)
        self.assertEqual(sorted(r[0] for r in su.run("SELECT slug FROM ca_platform.tenant")), ["tenant-a", "tenant-b"])


def _snapshot(admin):
    tables = [r[0] for r in admin.run("SELECT tablename FROM pg_tables WHERE schemaname = 'ca' ORDER BY tablename")]
    return {t: tuple(admin.one(f"SELECT count(*), md5(coalesce(string_agg(x::text, '|' ORDER BY x::text), '')) "
                               f"FROM ca.{t} x")) for t in tables}


@unittest.skipUnless(_db.AVAILABLE, _db.SKIP_REASON)
class UpgradeFromBaselineTests(unittest.TestCase):
    """A database at the 0001-0010 baseline, holding a sealed, investigated run, is upgraded to 0011."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="ca-0011-it-"))
        baseline = cls.tmp / "migrations-0001-0010"
        baseline.mkdir()
        for m in migrate.discover():
            if m.version <= 10:
                shutil.copyfile(migrate.MIGRATIONS_DIR / m.filename, baseline / m.filename)
        cls.fx = _db.Fixture(migrations_dir=baseline)
        cls.applied_first = list(cls.fx.applied)
        cls.db = FixtureDatabase(cls.fx)
        cls.run_id, _, _ = pipeline.persist_and_seal(cls.db.roles, "config-cause")
        pipeline.record_result(cls.db.roles["ca_engine"], cls.db.roles["ca_result_writer"], cls.run_id)
        admin = _db.superuser(cls.fx.name)
        try:
            cls.before = _snapshot(admin)
            cls.platform_before = admin.one("SELECT count(*) FROM pg_namespace WHERE nspname = 'ca_platform'")[0]
            cls.ledger_before = admin.run("SELECT version, filename, sha256 FROM ca_meta.schema_migration ORDER BY 1")
        finally:
            admin.close()
        cls.applied_second = migrate.apply(cls.fx.connect("ca_migrator"))
        admin = _db.superuser(cls.fx.name)
        try:
            cls.after = _snapshot(admin)
            cls.tenants_after = admin.one("SELECT count(*) FROM ca_platform.tenant")[0]
            cls.ledger_after = admin.run("SELECT version, filename, sha256 FROM ca_meta.schema_migration ORDER BY 1")
        finally:
            admin.close()

    @classmethod
    def tearDownClass(cls):
        cls.fx.close()
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_only_0011_is_applied_on_upgrade(self):
        self.assertEqual(len(self.applied_first), 10)
        # CA-MS-04: the upgrade now also applies 0012; expectation updated, recorded for review.
        self.assertEqual(self.applied_second, ["0011_platform_tenancy_queue.sql", "0012_job_insert_initial_state.sql",
                                               "0013_platform_audit.sql", "0014_lifecycle_purge_tombstones.sql"])
        self.assertEqual(self.platform_before, 0)
        self.assertEqual([tuple(r) for r in self.ledger_after[:10]], [tuple(r) for r in self.ledger_before])

    def test_historical_rows_are_byte_identical(self):
        self.assertTrue(self.before)
        self.assertEqual(self.after, self.before)

    def test_no_tenant_is_fabricated_for_historical_evidence(self):
        self.assertEqual(self.tenants_after, 0)

    def test_stored_result_still_verifies_with_its_pinned_digest(self):
        verified = results.load_verified_result(self.fx.connect("ca_engine"), self.run_id)
        self.assertEqual(verified.result_digest.split(":")[1], CONFIG_CAUSE)


if __name__ == "__main__":
    unittest.main()
