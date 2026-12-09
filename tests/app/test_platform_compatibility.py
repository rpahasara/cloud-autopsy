"""CA-MS-03 compatibility pins: historical contracts, rule profiles, migrations and archived evidence.

The values were recorded at the approved baseline e98b59e (docs/platform/ca-ms-03/README.md, section 2)
before any CA-MS-03 change. A failure here means a historical artifact changed, which CA-MS-03 forbids;
it must never be fixed by editing these pins.
"""

import hashlib
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
if str(REPO / "src") not in sys.path:
    sys.path.insert(0, str(REPO / "src"))

from cloud_autopsy import contracts, engine  # noqa: E402
from cloud_autopsy.contracts import canonical  # noqa: E402

PROFILES = "45f39245ed270d68e121ea020c245bb05b300f46237c9bf4b3240a04de6f82d3"
ADDITIONAL = "509a1c871d9d7b28a3221ecadd69e72705cb961bb9606e1894193a81213592d8"
RULES = "22b031c68bf76fc6331e865e55b493aeb68ca183d8d6ff1ced2ffe45015f1452"
MIGRATIONS = {
    "0001_core.sql": "00561d887386c907899f941caef564b3c67d310e50f09fc5ba6ab6283829aeaf",
    "0002_ingest_requires_collecting.sql": "e60c164187e1f6133f8d3b8d85ee0a58af3cb102d4c6e07f44e63b570533f82b",
    "0003_engine_read_views.sql": "30313c30dfa6f1e96974c5607bbf715c9277abe2c02b77cde582122b7ab255c0",
    "0004_investigation_results.sql": "ec67de3a864ae856c676ff4c3c394ed29141ef720901f5b0921c490449a85296",
    "0005_run_status_view.sql": "2ad2b919d42c4c1d08c69914cabad01ca9ca7b7035193266b0e67dcc61f25df6",
    "0006_kind_registry_versions.sql": "4b3032557699df73675bd6a535a2adfbac25e1c41623e688666baec1bcd5767d",
    "0007_evidence_binding_records.sql": "a27b2015be84dc9c38454e5e5a025f9b939476d0b6ae274c4860dfe47e34a825",
    "0008_watch_contract_versions.sql": "183debd391cb0f1a180ab81415b911bdbcd5513e9161cd1926878d8049bfb2de",
    "0009_pod_log_kinds.sql": "9965bab58a74b30943513449e68c4859b415fec734ab04e2b893995cf60f55ca",
    "0010_configmap_change_brackets.sql": "29dff369248895a4044b22c02957dda4cb5c2bc58b46298208fd1fbc4d09fa38",
}
# Git blob id of the candidate manifest (blob ids are content hashes, independent of checkout).
CANDIDATE_BLOB = "b5a6abfb33614f522fba64b1511991ee9aeb003e"


def git_blob_id(data):
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()



class HistoricalPins(unittest.TestCase):
    def test_contract_profiles_1_to_5_are_unchanged(self):
        self.assertEqual(len(contracts.CONTRACT_PROFILES), 5)
        self.assertEqual(canonical.digest([dict(p) for p in contracts.CONTRACT_PROFILES]).split(":")[1], PROFILES)
        additional = {k: list(v) for k, v in contracts.ADDITIONAL_CONTRACT_VERSIONS.items()}
        self.assertEqual(canonical.digest(additional).split(":")[1], ADDITIONAL)

    def test_rule_profiles_1_to_4_are_unchanged(self):
        self.assertEqual(len(engine.RULE_PROFILES), 4)
        self.assertEqual(canonical.digest([dict(p) for p in engine.RULE_PROFILES]).split(":")[1], RULES)

    def test_migrations_0001_to_0010_are_byte_identical(self):
        directory = REPO / "src" / "cloud_autopsy" / "db" / "migrations"
        for name, digest in MIGRATIONS.items():
            with self.subTest(name=name):
                self.assertEqual(hashlib.sha256((directory / name).read_bytes()).hexdigest(), digest)

    def test_candidate_manifest_is_unchanged(self):
        data = (REPO / "tools" / "product_kit" / "candidate-7796c08.json").read_bytes()
        self.assertEqual(git_blob_id(data), CANDIDATE_BLOB)

    def test_archived_evidence_checksums_verify(self):
        root = REPO / "docs" / "phase2" / "ca-p2-007" / "evidence"
        sums = sorted(root.rglob("SHA256SUMS"))
        self.assertEqual(len(sums), 3)
        for sumfile in sums:
            for line in sumfile.read_text(encoding="utf-8").splitlines():
                if not line.strip():
                    continue
                digest, name = line.split(None, 1)
                path = sumfile.parent / name.lstrip("*")
                with self.subTest(file=path.name):
                    self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), digest)


if __name__ == "__main__":
    unittest.main()
