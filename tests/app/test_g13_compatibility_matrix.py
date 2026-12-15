"""The G13 compatibility matrix (CA-DEC-009, replacement criterion R-C) is machine-checked here.

It classifies, for every recording version 0.1 to 0.8, each evidence capability as equivalent within a stated
deterministic scope, intentionally different, unsupported by the adapter, not comparable, unverified or
failed. The rules this test enforces: nothing unsupported, skipped or unverified counts as verified; an
equivalence names its deterministic scope and evidence that exists; archived recordings are never presented
as original API responses.
"""

import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MATRIX = ROOT / "docs/platform/ca-ms-05/g13-compatibility-matrix.json"
VERSIONS = ("0.1", "0.2", "0.3", "0.4", "0.5", "0.6", "0.7", "0.8")
BLOCKERS = {"B-PROJ", "B-EVENTS", "B-LOG", "B-CM", "B-PROBE", "B-RV", "B-POLICY", "B-LIVE"}


class CompatibilityMatrixTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = json.loads(MATRIX.read_text(encoding="utf-8"))
        cls.entries = cls.doc["entries"]

    def test_every_version_is_covered_and_every_blocker_is_used(self):
        self.assertEqual(sorted({e["version"] for e in self.entries}), list(VERSIONS))
        self.assertEqual({e["blocker"] for e in self.entries if "blocker" in e}, BLOCKERS)
        self.assertEqual(len({(e["version"], e["capability"]) for e in self.entries}), len(self.entries))

    def test_classifications_and_provenance_are_closed_vocabularies(self):
        self.assertEqual(self.doc["classifications"], ["equivalent", "intentionally_different", "unsupported",
                                                       "not_comparable", "unverified", "failed"])
        for e in self.entries:
            with self.subTest(f"{e['version']} {e['capability']}"):
                self.assertIn(e["classification"], self.doc["classifications"])
                self.assertIn(e["input_provenance"], self.doc["input_provenance"])
                self.assertTrue(e["rationale"].strip())

    def test_only_scoped_evidenced_equivalence_counts_as_verified(self):
        for e in self.entries:
            with self.subTest(f"{e['version']} {e['capability']}"):
                self.assertEqual(e["adapter_verified"], e["classification"] == "equivalent")
                if e["classification"] == "equivalent":
                    self.assertTrue(e.get("scope"), "an equivalence states its deterministic scope")
                    self.assertTrue(e["evidence"], "an equivalence names its evidence")
                    for path in e["evidence"]:
                        self.assertTrue((ROOT / path).is_file(), path)
                    self.assertNotIn("blocker", e)

    def test_archived_recordings_are_never_original_api_responses(self):
        self.assertFalse([e for e in self.entries if e["input_provenance"] == "original_api_response"])
        for e in self.entries:
            if e["classification"] == "equivalent":
                self.assertIn("not a replay of an archived recording", e["scope"])
                self.assertIn("not live acquisition", e["scope"])

    def test_no_live_legacy_reproduction_is_claimed_for_synthetic_formats(self):
        for e in self.entries:
            if e["version"] in ("0.1", "0.2"):
                self.assertNotEqual(e["classification"], "equivalent", e["capability"])


if __name__ == "__main__":
    unittest.main()
