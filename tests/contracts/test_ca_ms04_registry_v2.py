"""CA-MS-04 P5 (ID-02, S-03-08, AT-15): registry 0.2 refuses unkeyed digest handling; 0.1 is unchanged."""

import json
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
if str(REPO / "src") not in sys.path:
    sys.path.insert(0, str(REPO / "src"))

from cloud_autopsy.core import errors as E  # noqa: E402
from cloud_autopsy.core import registry as R  # noqa: E402

VECTOR = REPO / "src" / "cloud_autopsy" / "core" / "vectors" / "ca-resource-registry-0.1-synthetic.json"


def v1():
    return json.loads(VECTOR.read_bytes())


def as_v2(doc, handling=None):
    doc = json.loads(json.dumps(doc))
    doc["contract_version"] = R.REGISTRY_VERSION_V2
    for entry in doc["types"]:
        for item in entry["sensitive_fields"]:
            if handling is not None:
                item["handling"] = handling
    return doc


class RegistryV2Tests(unittest.TestCase):
    def test_v1_vector_still_loads_with_its_digest_entries(self):
        doc = v1()
        self.assertIn("digest", {i["handling"] for e in doc["types"] for i in e["sensitive_fields"]})
        self.assertEqual(R.load(VECTOR.read_bytes()).registry_id, doc["registry_id"])

    def test_at15_v2_refuses_digest_handling(self):
        with self.assertRaises(E.RegistryError) as caught:
            R.from_document(as_v2(v1()))
        self.assertEqual(caught.exception.code, E.REGISTRY_MALFORMED)
        self.assertIn("refuses digest", str(caught.exception))

    def test_v2_with_drop_loads_and_drops_the_sensitive_values(self):
        reg = R.from_document(as_v2(v1(), handling="drop"))
        self.assertEqual(len(reg.types), len(v1()["types"]))
        entry = next(e for e in v1()["types"] if e["sensitive_fields"])
        self.assertTrue(all(i["handling"] == "drop" for e in as_v2(v1(), "drop")["types"]
                            for i in e["sensitive_fields"]))
        self.assertIn(entry["type"], reg.types)


if __name__ == "__main__":
    unittest.main()
