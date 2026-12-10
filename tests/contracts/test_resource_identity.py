"""CA-MS-03 URM-001: ``ca-resource-identity/0.1`` vectors, round trips, collisions and adversarial encodings.

All bindings and native objects are synthetic. Nothing here contacts a provider.
"""

import json
import random
import subprocess
import sys
import unicodedata
import unittest

import _support
from cloud_autopsy.contracts import canonical
from cloud_autopsy.core import errors as E
from cloud_autopsy.core import identity as I
from cloud_autopsy.core import registry as R

VECTORS = _support.PACKAGE / "core" / "vectors" / "ca-resource-identity-0.1.json"
REGISTRY = _support.PACKAGE / "core" / "vectors" / "ca-resource-registry-0.1-synthetic.json"
CHECKER = _support.REPO / "tests" / "contracts" / "independent" / "resource_identity_check.py"


def load():
    vec = json.loads(VECTORS.read_bytes().decode("utf-8"))
    reg = R.load(REGISTRY.read_bytes())
    bindings = {k: I.Binding.from_record(b) for k, b in vec["bindings"].items()}
    return vec, reg, bindings


class VectorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.vec, cls.reg, cls.b = load()
        cls.valid = {c["id"]: cls.reg.extract(cls.b[c["binding"]], c["type"], c["native"])
                     for c in cls.vec["extract_valid"]}

    def test_vector_file_targets_this_contract(self):
        self.assertEqual(self.vec["contract"], I.IDENTITY_VERSION)
        self.assertIn("synthetic", self.vec["status"])
        ids = [c["id"] for k in ("extract_valid", "extract_invalid", "parse_invalid") for c in self.vec[k]]
        self.assertEqual(len(ids), len(set(ids)))

    def test_valid_extractions_produce_the_hand_derived_identifiers(self):
        for c in self.vec["extract_valid"]:
            with self.subTest(c["id"]):
                got = self.valid[c["id"]]
                self.assertEqual((got.car, got.generation), (c["car"], c["generation"]))
                self.assertEqual(got.tenant_id, self.b[c["binding"]].tenant_id)

    def test_invalid_extractions_fail_with_their_code(self):
        for c in self.vec["extract_invalid"]:
            with self.subTest(c["id"]):
                with self.assertRaises(E.PlatformError) as ctx:
                    self.reg.extract(self.b[c["binding"]], c["type"], c["native"])
                self.assertEqual(ctx.exception.code, c["error"])

    def test_component_encoding_vectors(self):
        for c in self.vec["components"]:
            with self.subTest(c["encoded"]):
                self.assertEqual(I.encode_component(c["text"]), c["encoded"])
                self.assertEqual(I.decode_component(c["encoded"]), c["text"])

    def test_invalid_identifiers_fail_with_their_code(self):
        for c in self.vec["parse_invalid"]:
            with self.subTest(c["id"]):
                with self.assertRaises(E.PlatformError) as ctx:
                    I.parse_car(c["car"])
                self.assertEqual(ctx.exception.code, c["error"])

    def test_every_valid_identifier_round_trips(self):
        for name, ident in self.valid.items():
            with self.subTest(name):
                parts = I.parse_car(ident.car)
                self.assertEqual(I.format_car(*parts), ident.car)

    def test_independent_checker_agrees(self):
        out = subprocess.run([sys.executable, "-I", str(CHECKER), str(VECTORS), str(REGISTRY)],
                             capture_output=True, text=True, timeout=60)
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertTrue(out.stdout.startswith("PASS "), out.stdout)


class CollisionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.vec, cls.reg, cls.b = load()
        cls.v = {c["id"]: cls.reg.extract(cls.b[c["binding"]], c["type"], c["native"])
                 for c in cls.vec["extract_valid"]}

    def test_same_identifier_in_two_tenants_is_two_resources(self):
        a, b = self.v["k8s-pod-tenant-a"], self.v["k8s-pod-tenant-b"]
        self.assertEqual(a.car, b.car)
        self.assertNotEqual(a.key(), b.key())
        self.assertNotEqual(a.digest(), b.digest())

    def test_accounts_and_regions_never_collide(self):
        cars = {self.v[k].car for k in ("aws-ec2-us-east-1", "aws-ec2-eu-west-1", "aws-ec2-other-account")}
        self.assertEqual(len(cars), 3)

    def test_payload_cannot_assert_its_own_scope(self):
        # The native objects claim another cluster, account and zone; the binding decides.
        self.assertIn(":c0ffee00-0000-4000-8000-000000000001/payments:", self.v["k8s-pod-tenant-a"].car)
        self.assertIn(":000000000000/us-east-1:", self.v["aws-ec2-us-east-1"].car)
        self.assertNotIn("999999999999", self.v["aws-ec2-us-east-1"].car)

    def test_recreation_of_a_name_based_resource_is_a_new_identity(self):
        first, second = self.v["aws-s3-first-incarnation"], self.v["aws-s3-recreated"]
        self.assertEqual(first.car, second.car)
        self.assertNotEqual(first.key(), second.key())

    def test_recreation_of_an_immutable_resource_changes_the_identifier(self):
        b = self.b["k8s-a"]
        old = self.reg.extract(b, "k8s.core.pod", {"metadata": {"uid": "u-1", "namespace": "default", "name": "x"}})
        new = self.reg.extract(b, "k8s.core.pod", {"metadata": {"uid": "u-2", "namespace": "default", "name": "x"}})
        self.assertNotEqual(old.car, new.car)
        self.assertIsNone(old.generation)

    def test_case_insensitive_provider_ids_have_one_identifier(self):
        self.assertEqual(self.v["azure-vm-mixed-case"].key(), self.v["azure-vm-lower-case"].key())

    def test_case_sensitive_ids_stay_distinct(self):
        b = self.b["aws-use1"]
        lower = self.reg.extract(b, "aws.ec2.instance", {"InstanceId": "i-abc"})
        upper = self.reg.extract(b, "aws.ec2.instance", {"InstanceId": "i-ABC"})
        self.assertNotEqual(lower.car, upper.car)

    def test_nested_identifier_separators_cannot_forge_another_scope(self):
        b = self.b["aws-use1"]
        tricky = self.reg.extract(b, "aws.ec2.instance", {"InstanceId": "x:aws.ec2.instance:y"})
        plain = self.reg.extract(b, "aws.ec2.instance", {"InstanceId": "x"})
        self.assertEqual(len(tricky.car.split(":")), 6)
        self.assertNotEqual(tricky.car, plain.car)
        self.assertEqual(I.parse_car(tricky.car)[4], "x:aws.ec2.instance:y")

    def test_same_native_id_in_different_types_is_distinct(self):
        b = self.b["k8s-a"]
        pod = self.reg.extract(b, "k8s.core.pod", {"metadata": {"uid": "u-9", "namespace": "default"}})
        cm = self.reg.extract(b, "k8s.core.configMap", {"metadata": {"uid": "u-9", "namespace": "default"}})
        self.assertNotEqual(pod.car, cm.car)


class EncodingPropertyTests(unittest.TestCase):
    ALPHABET = "aZ09-._~:/%# éÅ中\U0001F600"

    def test_encoding_is_injective_and_reversible_on_generated_text(self):
        rng = random.Random(20261209)
        seen = {}
        for _ in range(4000):
            text = "".join(rng.choice(self.ALPHABET) for _ in range(rng.randint(1, 12)))
            if not unicodedata.is_normalized("NFC", text):
                continue
            encoded = I.encode_component(text)
            self.assertRegex(encoded, r"^[A-Za-z0-9._~%-]+$")
            self.assertEqual(I.decode_component(encoded), text)
            self.assertEqual(seen.setdefault(encoded, text), text)

    def test_identifier_length_limit(self):
        long_id = "x" * 512
        car = I.format_car("aws", "aws", ("a",), "aws.ec2.instance", long_id)
        self.assertEqual(I.parse_car(car)[4], long_id)
        with self.assertRaises(E.IdentityError) as ctx:
            I.format_car("aws", "aws", ("a",), "aws.ec2.instance", "x" * 513)
        self.assertEqual(ctx.exception.code, E.IDENTITY_TOO_LONG)
        wide = "\U0001F600" * 512  # 512 characters, 6144 encoded bytes
        with self.assertRaises(E.IdentityError) as ctx:
            I.format_car("aws", "aws", ("a",), "aws.ec2.instance", wide)
        self.assertEqual(ctx.exception.code, E.IDENTITY_TOO_LONG)
        with self.assertRaises(E.IdentityError) as ctx:
            I.parse_car("car:" + "a" * 5000)
        self.assertEqual(ctx.exception.code, E.IDENTITY_TOO_LONG)

    def test_non_string_inputs_are_rejected(self):
        for bad in (None, 1, b"car:k8s:p:s:k8s.core.pod:x", ["car"]):
            with self.subTest(bad=bad):
                with self.assertRaises(E.IdentityError):
                    I.parse_car(bad)
        with self.assertRaises(E.IdentityError):
            I.encode_component("")

    def test_lone_surrogate_is_rejected(self):
        with self.assertRaises(E.IdentityError) as ctx:
            I.encode_component("a\ud800")
        self.assertEqual(ctx.exception.code, E.IDENTITY_TEXT_INVALID)


class BindingAndSerializationTests(unittest.TestCase):
    RECORD = {"tenant_id": "11111111-1111-4111-8111-111111111111", "binding_id": "aaaaaaaa-0000-4000-8000-000000000009",
              "provider": "k8s", "partition": "p", "scope": ["cluster-uid"], "sub_scopes": ["default"]}

    def bad(self, code, **changes):
        record = {**self.RECORD, **changes}
        with self.assertRaises(E.IdentityError) as ctx:
            I.Binding.from_record(record)
        self.assertEqual(ctx.exception.code, code)

    def test_binding_validation(self):
        self.bad(E.TENANT_INVALID, tenant_id="11111111-1111-4111-8111-11111111111A")
        self.bad(E.TENANT_INVALID, tenant_id="tenant-a")
        self.bad(E.BINDING_INVALID, binding_id="b-1")
        self.bad(E.BINDING_INVALID, provider="K8s")
        self.bad(E.BINDING_INVALID, scope=[])
        self.bad(E.BINDING_INVALID, scope=[str(n) for n in range(8)])
        self.bad(E.BINDING_INVALID, sub_scopes=["default", "default"])
        self.bad(E.BINDING_INVALID, sub_scopes=["bad\u0000"])
        self.bad(E.BINDING_INVALID, partition="é")
        with self.assertRaises(E.IdentityError):
            I.Binding.from_record({**self.RECORD, "extra": 1})

    def test_make_identity_requires_a_trusted_binding_and_consistent_generation(self):
        b = I.Binding.from_record(self.RECORD)
        with self.assertRaises(E.IdentityError) as ctx:
            I.make_identity(self.RECORD, "k8s.core.pod", "u")
        self.assertEqual(ctx.exception.code, E.BINDING_INVALID)
        with self.assertRaises(E.IdentityError) as ctx:
            I.make_identity(b, "k8s.core.node", "u", generation="1")
        self.assertEqual(ctx.exception.code, E.IDENTITY_GENERATION_INVALID)
        with self.assertRaises(E.IdentityError) as ctx:
            I.make_identity(b, "k8s.core.node", "u", name_based=True)
        self.assertEqual(ctx.exception.code, E.IDENTITY_GENERATION_INVALID)
        with self.assertRaises(E.IdentityError) as ctx:
            I.make_identity(b, "k8s.core.node", "u", sub_scope="default")
        self.assertEqual(ctx.exception.code, E.IDENTITY_SCOPE_VIOLATION)

    def test_serialization_is_deterministic(self):
        b = I.Binding.from_record(self.RECORD)
        one = I.make_identity(b, "k8s.core.pod", "u-1", sub_scope="default", sub_scoped=True)
        two = I.make_identity(b, "k8s.core.pod", "u-1", sub_scope="default", sub_scoped=True)
        self.assertEqual(canonical.canonical_bytes(one.to_record()), canonical.canonical_bytes(two.to_record()))
        self.assertEqual(one.digest(), two.digest())
        self.assertEqual(one.to_record()["contract_version"], "ca-resource-identity/0.1")
        self.assertEqual(I.Binding.from_record(b.to_record()), b)

    def test_messages_never_echo_input(self):
        secret = "do-not-echo-é\u0000"
        for text in (f"car:k8s:p:s:k8s.core.pod:{secret}", f"car:k8s:{secret}:s:k8s.core.pod:x"):
            with self.assertRaises(E.IdentityError) as ctx:
                I.parse_car(text)
            self.assertNotIn("do-not-echo", str(ctx.exception))

    def test_importing_core_loads_no_process_or_network_module(self):
        script = ("import sys; sys.path.insert(0, sys.argv[1]);"
                  "import cloud_autopsy.core.identity, cloud_autopsy.core.registry;"
                  "bad = {'socket','http','urllib.request','ssl','subprocess'} & set(sys.modules);"
                  "print(sorted(bad))")
        out = subprocess.run([sys.executable, "-I", "-c", script, str(_support.SRC)],
                             capture_output=True, text=True, check=True)
        self.assertEqual(out.stdout.strip(), "[]")


if __name__ == "__main__":
    unittest.main()
