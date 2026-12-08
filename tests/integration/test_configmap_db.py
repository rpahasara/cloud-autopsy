"""CA-P2-007c R2 against a real disposable PostgreSQL (decision D13; G12, G13): a contract-profile-5 bundle.

The positive R2 recording (recording 0.8, observation kinds 0.5, rule profile 3) is collected offline against the
fake API (``tests/collector/_fake_configmaps.record_positive``), then:
- created in a freshly migrated database (0001-0010): sealed, evaluated, stored, verified on read, and equal to
  the offline result byte for byte (``create_in_database`` refuses any difference);
- resolved to ``config_limit_reduction`` in both modes, and the offline result is identical on a second run;
- its one ``configmap_change`` is stored once, under the kinds-0.5 identity.
D14 amendment: the mixed-consumption scenario (a second mounting pod keeps 16) under rule profile 4 is never
confirmed, and its database result equals the offline result byte for byte.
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
    from cloud_autopsy.db import results
    from test_bundles import FixtureDatabase


@unittest.skipUnless(_db.AVAILABLE, _db.SKIP_REASON)
class ConfigMapProfile5DatabaseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="ca-configmap-it-"))
        cls.fx = _db.Fixture()
        cls.db = FixtureDatabase(cls.fx)
        cls.runs = {}
        for profile in (3, 4):    # rule profile 3 (D13) and rule profile 4 (D14), from the same scenario
            out, _ = FC.record_positive(cls.tmp, name=f"p{profile}", rule_profile=profile,
                                       cm_uid=f"0c0c0c0c-0000-4000-8000-00000000c00{profile}")
            loaded = B.load(out / "bundle")
            offline = C.investigate_offline(loaded)
            created = C.create_in_database(cls.db.roles, loaded, verify_db=cls.fx.connect("ca_engine"))
            cls.runs[profile] = (out, loaded, offline, created)
        out, _ = FC.record_positive(cls.tmp, name="p4-mixed", rule_profile=4, pinned=True,
                                    cm_uid="0c0c0c0c-0000-4000-8000-00000000c009")
        loaded = B.load(out / "bundle")
        cls.mixed = (out, loaded, C.investigate_offline(loaded),
                     C.create_in_database(cls.db.roles, loaded, verify_db=cls.fx.connect("ca_engine")))

    @classmethod
    def tearDownClass(cls):
        cls.fx.close()
        shutil.rmtree(cls.tmp, True)

    def test_the_bundles_are_contract_profile_5(self):
        for profile, (_, loaded, _, _) in self.runs.items():
            self.assertEqual(loaded.plan.kind_registry_version, ev.KIND_REGISTRY_VERSION_V5)
            self.assertEqual(dict(loaded.plan.rule_versions)["mechanism-catalog"],
                             "ca-mechanism-catalog/0.2-provisional" if profile == 4 else
                             "ca-mechanism-catalog/0.1-provisional")
        self.assertIn("0010_configmap_change_brackets.sql", self.fx.applied)

    def test_offline_resolves_deterministically(self):
        for profile, (out, _, offline, _) in self.runs.items():
            with self.subTest(rule_profile=profile):
                outcome = offline.result["outcome"]
                self.assertEqual((outcome["status"], outcome["mechanism"]), ("resolved", "config_limit_reduction"))
                self.assertEqual(C.investigate_offline(B.load(out / "bundle")).result_bytes, offline.result_bytes)
                W.verify_bundle(out / "recording", out / "bundle")

    def test_the_database_result_equals_offline(self):
        for profile, (_, _, offline, created) in self.runs.items():
            with self.subTest(rule_profile=profile):
                self.assertEqual(created.result_bytes, offline.result_bytes)
                self.assertEqual(created.result_digest, offline.result["result_digest"])
                self.assertEqual(created.result_digest, results.load_verified_result(
                    self.fx.connect("ca_engine"), created.run_id).result_digest)

    def test_mixed_consumption_is_never_confirmed_offline_or_in_the_database(self):
        out, _, offline, created = self.mixed
        self.assertEqual(offline.result["outcome"]["status"], "abstained")
        hypothesis = next(h for h in offline.result["hypotheses"] if h["mechanism"] == "config_limit_reduction"
                          and h["change_evidence_id"])
        consistency = next(p for p in hypothesis["prerequisites"] if p["key"] == "consumption_consistent")
        self.assertEqual(consistency["result"], "unknown")
        self.assertEqual(C.investigate_offline(B.load(out / "bundle")).result_bytes, offline.result_bytes)
        W.verify_bundle(out / "recording", out / "bundle")
        self.assertEqual(created.result_bytes, offline.result_bytes)
        self.assertEqual(created.result_digest, results.load_verified_result(
            self.fx.connect("ca_engine"), created.run_id).result_digest)

    def test_configmap_evidence_is_stored_once(self):
        admin = _db.superuser(self.fx.name)
        self.addCleanup(admin.close)
        rows = admin.run("SELECT count(*) FROM ca.evidence_identity WHERE observation_kind = 'configmap_change'")
        self.assertEqual(rows[0][0], 3)   # one change per recording (each recording has its own ConfigMap UID)


if __name__ == "__main__":
    unittest.main()
