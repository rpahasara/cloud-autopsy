"""CA-P2-007c R2 against a real disposable PostgreSQL (decision D13; G12, G13): a contract-profile-5 bundle.

The positive R2 recording (recording 0.8, observation kinds 0.5, rule profile 3) is collected offline against the
fake API (``tests/collector/_fake_configmaps.record_positive``), then:
- created in a freshly migrated database (0001-0010): sealed, evaluated, stored, verified on read, and equal to
  the offline result byte for byte (``create_in_database`` refuses any difference);
- resolved to ``config_limit_reduction`` in both modes, and the offline result is identical on a second run;
- its one ``configmap_change`` is stored once, under the kinds-0.5 identity.
Synthetic data only. Skipped (never passed) without ``CA_PG_SECRET_DIR``.
"""

import shutil
import sys
import tempfile
import unittest
from pathlib import Path

import _db

if _db.AVAILABLE:
    sys.path.insert(0, str(_db.REPO / "tests" / "collector"))
    import _fake_configmaps as FC  # noqa: E402

    from cloud_autopsy.app import bundle as B
    from cloud_autopsy.app import create as C
    from cloud_autopsy.app import k8s_watch_recording as W
    from cloud_autopsy.contracts import evidence as ev
    from test_bundles import FixtureDatabase


@unittest.skipUnless(_db.AVAILABLE, _db.SKIP_REASON)
class ConfigMapProfile5DatabaseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="ca-configmap-it-"))
        cls.out, _ = FC.record_positive(cls.tmp)
        cls.loaded = B.load(cls.out / "bundle")
        cls.offline = C.investigate_offline(cls.loaded)
        cls.fx = _db.Fixture()
        cls.db = FixtureDatabase(cls.fx)
        cls.first = C.create_in_database(cls.db.roles, cls.loaded, verify_db=cls.fx.connect("ca_engine"))

    @classmethod
    def tearDownClass(cls):
        cls.fx.close()
        shutil.rmtree(cls.tmp, True)

    def test_the_bundle_is_contract_profile_5(self):
        self.assertEqual(self.loaded.plan.kind_registry_version, ev.KIND_REGISTRY_VERSION_V5)
        self.assertIn("0010_configmap_change_brackets.sql", self.fx.applied)

    def test_offline_resolves_deterministically(self):
        outcome = self.offline.result["outcome"]
        self.assertEqual((outcome["status"], outcome["mechanism"]), ("resolved", "config_limit_reduction"))
        self.assertEqual(C.investigate_offline(B.load(self.out / "bundle")).result_bytes, self.offline.result_bytes)
        W.verify_bundle(self.out / "recording", self.out / "bundle")

    def test_the_database_result_equals_offline(self):
        self.assertEqual(self.first.result_bytes, self.offline.result_bytes)
        self.assertEqual(self.first.result_digest, self.offline.result["result_digest"])

    def test_configmap_evidence_is_stored_once(self):
        admin = _db.superuser(self.fx.name)
        self.addCleanup(admin.close)
        rows = admin.run("SELECT count(*) FROM ca.evidence_identity WHERE observation_kind = 'configmap_change'")
        self.assertEqual(rows[0][0], 1)


if __name__ == "__main__":
    unittest.main()
