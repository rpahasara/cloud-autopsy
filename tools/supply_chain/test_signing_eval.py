"""TR-06 alternative / AT-25 signature policy (evaluation only): ephemeral Ed25519 keys via the runner's OpenSSL.

Not Cosign evidence. Keys live in a temporary directory removed by tearDown; nothing is published.
"""

import base64
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import evidence as EV  # noqa: E402
import signing_eval as SIG  # noqa: E402

ROOT = HERE.parents[1]


@unittest.skipIf(shutil.which("openssl") is None, "openssl is not available: AT-25 signature policy NOT verified")
class SignaturePolicyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.artifact = EV.build_artifact(ROOT)
        cls.sbom = (ROOT / "supply-chain" / "sbom.cdx.json").read_bytes()
        cls.record = EV.provenance(ROOT, cls.artifact, "0" * 40)

    def setUp(self):
        self.keys = tempfile.mkdtemp(prefix="ca-ephemeral-keys-")
        self.addCleanup(shutil.rmtree, self.keys, True)
        self.private, self.public = SIG.generate_keypair(self.keys)
        other_dir = Path(self.keys) / "other"
        other_dir.mkdir()
        self.other_private, self.other_public = SIG.generate_keypair(other_dir)
        self.trusted = {SIG.fingerprint(self.public)}
        self.envelope = SIG.sign(self.record, self.private, self.public)

    def check(self, artifact=None, record=None, sbom=None, envelope="default", require=True):
        return SIG.verify(self.artifact if artifact is None else artifact, self.record if record is None else record,
                          self.sbom if sbom is None else sbom, self.envelope if envelope == "default" else envelope,
                          self.trusted, require)

    def test_a_trusted_signature_over_matching_artifact_and_sbom_verifies(self):
        self.assertEqual(self.check(), [])
        self.assertNotIn("PRIVATE", json.dumps(self.envelope))  # the envelope never carries the private key

    def test_an_altered_artifact_is_refused(self):
        altered = bytearray(self.artifact)
        altered[1000] ^= 1
        self.assertIn("artifact digest does not match the provenance record", self.check(artifact=bytes(altered)))

    def test_an_altered_sbom_is_refused(self):
        self.assertIn("SBOM digest does not match the provenance record", self.check(sbom=self.sbom + b" "))

    def test_an_altered_provenance_record_is_refused(self):
        record = json.loads(json.dumps(self.record))
        record["source_commit"] = "1" * 40
        self.assertEqual(self.check(record=record),
                         ["the signature does not verify over this provenance record; rejected"])

    def test_an_untrusted_signer_is_refused(self):
        forged = SIG.sign(self.record, self.other_private, self.other_public)
        self.assertEqual(self.check(envelope=forged), ["the signer is not trusted; rejected"])

    def test_a_trusted_fingerprint_with_another_key_is_refused(self):
        forged = SIG.sign(self.record, self.other_private, self.other_public)
        forged["signer"] = next(iter(self.trusted))
        self.assertEqual(self.check(envelope=forged), ["the signer is not trusted; rejected"])

    def test_an_invalid_signature_is_refused(self):
        bad = dict(self.envelope)
        raw = bytearray(base64.b64decode(bad["signature"]))
        raw[0] ^= 1
        bad["signature"] = base64.b64encode(bytes(raw)).decode()
        self.assertEqual(self.check(envelope=bad),
                         ["the signature does not verify over this provenance record; rejected"])

    def test_a_missing_signature_is_refused_where_one_is_required(self):
        self.assertEqual(self.check(envelope=None),
                         ["a signature is required and none was supplied; rejected"])
        self.assertEqual(self.check(envelope=None, require=False), [])


if __name__ == "__main__":
    unittest.main()
