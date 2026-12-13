"""CA-MS-04 P9/P10 tests: advisory evidence is never presented as clean when missing, failed, unavailable or
stale; builds are reproducible; modified artifacts and claimed signatures are rejected; unsigned stays
unsigned. Local synthetic fixtures only: no scanner runs and nothing is contacted."""

import datetime as dt
import json
import tarfile
import io
import unittest
from pathlib import Path

import evidence as EV

ROOT = Path(__file__).resolve().parents[2]
NOW = dt.datetime(2026, 12, 10, 12, 0, tzinfo=dt.timezone.utc)
INV = EV.inventory_digest(ROOT)


def fixture(**overrides):
    doc = {"schema": EV.ADVISORY_SCHEMA, "tool": "synthetic-fixture", "tool_version": "0.0.0-fixture",
           "scan_state": "completed", "scanned_at": "2026-12-10T10:00:00+00:00", "inventory_digest": INV,
           "findings": []}
    doc.update(overrides)
    return doc


class AdvisoryEvidenceTests(unittest.TestCase):
    def status(self, doc):
        return EV.advisory_status(doc, INV, NOW)["status"]

    def test_missing_failed_unavailable_and_unreadable_are_never_clean(self):
        self.assertEqual(self.status(None), "no_evidence")
        self.assertEqual(self.status(fixture(scan_state="failed")), "scan_failed")
        self.assertEqual(self.status(fixture(scan_state="unavailable")), "scan_unavailable")
        self.assertEqual(self.status(fixture(scan_state="partial")), "scan_failed")
        self.assertEqual(self.status({"schema": "other"}), "unreadable")
        self.assertEqual(self.status(fixture(scanned_at="2026-12-10T10:00:00")), "unreadable")  # no time zone
        self.assertEqual(self.status(fixture(findings=None)), "unreadable")

    def test_stale_or_future_evidence_is_stale(self):
        self.assertEqual(self.status(fixture(scanned_at="2026-12-01T10:00:00+00:00")), "stale")
        self.assertEqual(self.status(fixture(scanned_at="2026-12-11T10:00:00+00:00")), "stale")

    def test_evidence_for_another_inventory_does_not_count(self):
        self.assertEqual(self.status(fixture(inventory_digest="sha256:" + "0" * 64)), "inventory_mismatch")

    def test_findings_are_reported_and_a_pass_is_not_called_clean(self):
        result = EV.advisory_status(fixture(findings=[{"id": "SYNTHETIC-0001"}]), INV, NOW)
        self.assertEqual((result["status"], result["ids"]), ("findings", ["SYNTHETIC-0001"]))
        self.assertEqual(self.status(fixture()), "no_known_findings_in_scanned_scope")
        self.assertNotIn("clean", EV.PASS_STATUS)

    def test_the_command_fails_without_evidence(self):
        self.assertEqual(EV.main(["--root", str(ROOT), "advisory"]), 1)


class ProvenanceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.artifact = EV.build_artifact(ROOT)
        cls.record = EV.provenance(ROOT, cls.artifact, "0" * 40)

    def test_build_is_reproducible(self):
        self.assertEqual(EV.build_artifact(ROOT), self.artifact)
        # Printed so that builds on different hosts (CI Linux, a Windows workstation) can be compared.
        import sys
        print(f"\nP10 synthetic source artifact {self.record['artifact']['digest']} "
              f"({self.record['artifact']['size']} bytes)", file=sys.stderr)
        with tarfile.open(fileobj=io.BytesIO(self.artifact)) as tar:
            members = tar.getmembers()
        self.assertTrue(members)
        self.assertEqual({(m.mtime, m.uid, m.gid, m.mode) for m in members}, {(0, 0, 0, 0o644)})
        self.assertFalse([m.name for m in members if "__pycache__" in m.name])

    def test_record_is_unsigned_and_says_so(self):
        self.assertEqual(self.record["signature"]["status"], "unsigned")
        self.assertIn("not signed provenance", self.record["claims"])
        self.assertEqual(self.record["sbom"]["kind"], "source_inventory_cyclonedx")  # not an image SBOM
        self.assertEqual(EV.verify(self.artifact, self.record), [])

    def test_modified_artifact_is_rejected(self):
        tampered = bytearray(self.artifact)
        tampered[1024] ^= 1
        self.assertIn("artifact digest does not match the provenance record", EV.verify(bytes(tampered), self.record))

    def test_at25_altered_sbom_is_rejected(self):
        sbom = (ROOT / "supply-chain" / "sbom.cdx.json").read_bytes()
        self.assertEqual(EV.verify(self.artifact, self.record, sbom), [])
        altered = bytearray(sbom)
        altered[100] ^= 1
        self.assertIn("SBOM digest does not match the provenance record",
                      EV.verify(self.artifact, self.record, bytes(altered)))

    def test_record_for_another_artifact_is_rejected(self):
        other = EV.provenance(ROOT, self.artifact + b"\0" * 512, "0" * 40)
        self.assertTrue(EV.verify(self.artifact, other))

    def test_a_claimed_signature_is_rejected_not_trusted(self):
        forged = json.loads(json.dumps(self.record))
        forged["signature"] = {"status": "signed", "signer": "synthetic"}
        self.assertIn("the record claims a signature, which this tool cannot verify; rejected",
                      EV.verify(self.artifact, forged))

    def test_a_missing_signature_is_refused_where_one_is_required(self):  # AT-25, signature policy part
        self.assertEqual(EV.verify(self.artifact, self.record), [])
        self.assertEqual(EV.verify(self.artifact, self.record, require_signature=True),
                         ["a signature is required and the record is unsigned; rejected"])


if __name__ == "__main__":
    unittest.main()


class InventoryAndBoundaryTests(unittest.TestCase):
    def test_an_unassigned_upgrade_owner_is_rejected(self):
        import supply_chain as SC
        inv = SC.load_inventory(ROOT)
        self.assertEqual(SC.check_inventory(inv), [])
        inv["components"][0]["upgrade_owner"] = "Unassigned (pending)"
        self.assertTrue([p for p in SC.check_inventory(inv) if "upgrade_owner must name an owner" in p])

    def test_ctypes_is_confined_to_the_isolation_launcher(self):
        import tempfile
        import supply_chain as SC
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for rel in ("src/cloud_autopsy/worker/isolation.py", "src/cloud_autopsy/worker/other.py"):
                (root / rel).parent.mkdir(parents=True, exist_ok=True)
                (root / rel).write_text("import ctypes\n", encoding="ascii")
            problems = SC.check_layers(root, sorted(root.rglob("*.py")))
        self.assertEqual(len(problems), 1)
        self.assertIn("worker/other.py", problems[0])
