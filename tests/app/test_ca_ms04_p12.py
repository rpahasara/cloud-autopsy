"""CA-MS-04 P12: AT-26 bounded fuzzing of the adapter-result and identity parsers, and AT-27 zero-resource
full-scan results. Seeded and bounded (fixed iteration counts), so every run is reproducible and cheap."""

import importlib.util
import json
import random
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
if str(REPO / "src") not in sys.path:
    sys.path.insert(0, str(REPO / "src"))

from cloud_autopsy.core import errors as E  # noqa: E402
from cloud_autopsy.core import identity as I  # noqa: E402
from cloud_autopsy.core import protocol as P  # noqa: E402
from cloud_autopsy.core import registry as R  # noqa: E402
from cloud_autopsy.worker import runtime as RT  # noqa: E402

VECTORS = REPO / "src" / "cloud_autopsy" / "core" / "vectors"
SEED, ROUNDS = 20261210, 3000


def _adapter():
    spec = importlib.util.spec_from_file_location("ca_synthetic_adapter", RT.SYNTHETIC_ADAPTER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class ParserCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.reg = R.load((VECTORS / "ca-resource-registry-0.1-synthetic.json").read_bytes())
        cls.manifest = P.decode_manifest(json.loads((VECTORS / "synthetic-k8s-adapter-manifest.json").read_text("utf-8")),
                                         cls.reg)
        cls.binding = I.Binding("11111111-1111-4111-8111-111111111111", "aaaaaaaa-0000-4000-8000-000000000001", "k8s",
                                "kind-synthetic", ("c0ffee00-0000-4000-8000-000000000001",), frozenset({"default"}))
        cls.job = P.authorize_job(cls.manifest, cls.reg, cls.binding, "0b000000-0000-4000-8000-0000000000aa",
                                  ("k8s.core.pod", "k8s.core.configMap"), ("k8s.list_pods", "k8s.list_configmaps"),
                                  ("default",), limits=dict(cls.manifest.limits))
        cls.adapter = _adapter()

    def result_bytes(self, resources=None):
        job = self.job.document
        res = self.adapter.resources(job) if resources is None else resources
        doc = self.adapter.envelope(job, "complete", res, self.adapter.coverage(job), [])
        return json.dumps(doc, sort_keys=True, separators=(",", ":")).encode("utf-8")


class FuzzTests(ParserCase):
    def test_at26_mutated_results_are_accepted_whole_or_rejected_typed(self):
        base = self.result_bytes()
        self.assertIsInstance(P.decode_result(base, self.job, self.reg, self.binding), P.AcceptedResult)
        rng = random.Random(SEED)
        outcomes = {"accepted": 0, "rejected": 0}
        for _ in range(ROUNDS):
            data = bytearray(base)
            for _ in range(rng.randint(1, 4)):
                op = rng.random()
                pos = rng.randrange(len(data))
                if op < 0.4:
                    data[pos] = rng.randrange(256)
                elif op < 0.7:
                    del data[pos:pos + rng.randint(1, 16)]
                else:
                    data[pos:pos] = bytes(rng.randrange(256) for _ in range(rng.randint(1, 16)))
            try:
                result = P.decode_result(bytes(data), self.job, self.reg, self.binding)
            except E.PlatformError as exc:
                self.assertIn(exc.code, E.ALL_CODES)
                outcomes["rejected"] += 1
                continue
            # Accepted only as a whole, inside the job: never a partial acceptance.
            self.assertIsInstance(result, P.AcceptedResult)
            self.assertEqual(result.job_id, self.job.document["job_id"])
            self.assertFalse(result.coverage_verified)
            outcomes["accepted"] += 1
        self.assertGreater(outcomes["rejected"], ROUNDS // 2)
        print(f"\nAT-26 result fuzzing (seed {SEED}, {ROUNDS} rounds): {outcomes}", file=sys.stderr)

    def test_at26_oversized_and_boundary_results_are_rejected_typed(self):
        limit = self.job.limits["max_output_bytes"]
        for data in (b"", b"{", b"[]", b"null", b"{}" + b" " * (limit + 1), b"\xff\xfe", b"{\"a\":" * 200 + b"1"):
            with self.subTest(data=data[:12]):
                with self.assertRaises(E.PlatformError) as caught:
                    P.decode_result(data, self.job, self.reg, self.binding)
                self.assertIn(caught.exception.code, E.ALL_CODES)

    def test_at26_identity_parser_rejects_malformed_text_typed(self):
        rng = random.Random(SEED + 1)
        alphabet = ":%/._-aZ09\x00é\U0001f600 "
        for _ in range(ROUNDS):
            text = "".join(rng.choice(alphabet) for _ in range(rng.randint(0, 80)))
            try:
                parts = I.parse_car(text)
            except E.IdentityError as exc:
                self.assertIn(exc.code, E.ALL_CODES)
                continue
            self.assertEqual(I.format_car(*parts), text)  # whatever parses round-trips exactly
        for bad in (None, 5, b"car:", "x" * 100000):
            with self.assertRaises(E.IdentityError):
                I.parse_car(bad)


class ZeroResourceTests(ParserCase):
    def test_at27_zero_resources_with_full_scan_is_accepted_and_labelled_asserted(self):
        result = P.decode_result(self.result_bytes(resources=[]), self.job, self.reg, self.binding)
        self.assertEqual((result.status, result.resources), ("complete", ()))
        self.assertTrue(all(basis == "full_scan" for _, _, basis in result.coverage))
        self.assertEqual(result.coverage_assertion, "adapter_asserted")
        self.assertFalse(result.coverage_verified)


if __name__ == "__main__":
    unittest.main()
