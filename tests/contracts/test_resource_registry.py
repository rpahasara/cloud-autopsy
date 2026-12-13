"""CA-MS-03 URM-002: resource type registry ``ca-resource-registry/0.1``. Synthetic entries only.

A registered type is a declaration. These tests also pin that the registry never reports a capability
as verified and that no new provider is implemented by registering it.
"""

import copy
import hashlib
import json
import unittest

import _support
from cloud_autopsy.contracts import canonical
from cloud_autopsy.core import errors as E
from cloud_autopsy.core import registry as R

REGISTRY = _support.PACKAGE / "core" / "vectors" / "ca-resource-registry-0.1-synthetic.json"
# Compatibility vector: the canonical digest of the synthetic registry 0.1 document.
SYNTHETIC_DIGEST = "ca-jcs-profile-sha256/0.1-provisional:8ca465eea30861e37191ccca9ad2918065bf2d24199bea5ad05f635874922bfb"


def doc():
    return json.loads(REGISTRY.read_bytes().decode("utf-8"))


def entry(type_key="k8s.core.pod"):
    return copy.deepcopy(next(t for t in doc()["types"] if t["type"] == type_key))


class LoadTests(unittest.TestCase):
    def test_synthetic_registry_loads_with_a_stable_digest(self):
        reg = R.load(REGISTRY.read_bytes())
        self.assertEqual(reg.registry_id, "synthetic-platform-registry")
        self.assertEqual(reg.digest, SYNTHETIC_DIGEST)
        self.assertEqual(R.from_document(doc()).digest, SYNTHETIC_DIGEST)
        self.assertEqual(len(reg.types), 11)
        self.assertEqual({t.split(".")[0] for t in reg.types}, {"k8s", "aws", "azure", "gcp"})

    def test_digest_is_independent_of_member_order_and_whitespace(self):
        pretty = json.dumps(doc(), indent=4, sort_keys=True).encode("utf-8")
        self.assertEqual(R.load(pretty).digest, SYNTHETIC_DIGEST)

    def test_other_versions_are_rejected(self):
        # CA-MS-04 P5 defines 0.2 (digest refused); "0.2" replaced by "0.3" here, recorded for review.
        for version in ("ca-resource-registry/0.3", "ca-resource-registry/0.1-provisional",
                        "ca-resource-registry/0.1.0", "ca-source-registry/0.1-provisional", 1):
            with self.subTest(version=version):
                d = doc()
                d["contract_version"] = version
                with self.assertRaises(E.RegistryError) as ctx:
                    R.from_document(d)
                self.assertEqual(ctx.exception.code, E.REGISTRY_VERSION_UNSUPPORTED)
        d = doc()
        del d["contract_version"]
        with self.assertRaises(E.RegistryError) as ctx:
            R.from_document(d)
        self.assertEqual(ctx.exception.code, E.REGISTRY_MALFORMED)

    def test_non_canonical_profile_json_is_rejected(self):
        for data in (b'{"contract_version": "ca-resource-registry/0.1", "contract_version": "x"}',
                     b'{"contract_version": 1.5}', b"\xef\xbb\xbf{}", b"[", "x".encode("utf-16")):
            with self.subTest(data=data[:20]):
                with self.assertRaises(E.RegistryError) as ctx:
                    R.load(data)
                self.assertEqual(ctx.exception.code, E.REGISTRY_MALFORMED)


class MalformedEntryTests(unittest.TestCase):
    def rejects(self, mutate, code=E.REGISTRY_MALFORMED, type_key="k8s.core.pod"):
        d = doc()
        target = next(t for t in d["types"] if t["type"] == type_key)
        mutate(d, target)
        with self.assertRaises(E.RegistryError) as ctx:
            R.from_document(d)
        self.assertEqual(ctx.exception.code, code)

    def test_unknown_and_missing_fields(self):
        self.rejects(lambda d, t: t.update(extra=1))
        self.rejects(lambda d, t: t.pop("acquisition"))
        self.rejects(lambda d, t: t["identity"].update(extra=1))
        self.rejects(lambda d, t: d.update(extra=1))

    def test_malformed_values(self):
        self.rejects(lambda d, t: t.update(type="K8s.core.pod"))
        self.rejects(lambda d, t: t.update(type="aws.core.pod"))
        self.rejects(lambda d, t: t.update(category="compute-ish"))
        self.rejects(lambda d, t: t.update(native_schema="aws:core/v1#Pod"))
        self.rejects(lambda d, t: t["identity"].update(kind="mutable"))
        self.rejects(lambda d, t: t["identity"].update(case="upper"))
        self.rejects(lambda d, t: t["identity"].update(native_id="metadata..uid"))
        self.rejects(lambda d, t: t["identity"].update(generation="metadata.creationTimestamp"))
        self.rejects(lambda d, t: t["identity"].update(kind="name"))
        self.rejects(lambda d, t: t.update(acquisition=[]))
        self.rejects(lambda d, t: t.update(acquisition=["aws.list_pods"]))
        self.rejects(lambda d, t: t.update(acquisition=["k8s.list_pods", "k8s.list_pods"]))
        self.rejects(lambda d, t: t["normalized_attributes"].append({"name": "x", "path": "a", "type": "float"}))
        self.rejects(lambda d, t: t["normalized_attributes"].append(dict(t["normalized_attributes"][0])))
        self.rejects(lambda d, t: t["relationships"].append({"name": "r", "target": "k8s.core.node", "cardinality": "few"}))

    def test_sensitive_paths_cannot_be_read_as_attributes_or_identity(self):
        self.rejects(lambda d, t: t["normalized_attributes"].append(
            {"name": "image", "path": "spec.containers.image", "type": "string"}))
        self.rejects(lambda d, t: t["sensitive_fields"].append({"path": "metadata", "handling": "drop"}))
        self.rejects(lambda d, t: t["sensitive_fields"].append({"path": "x", "handling": "encrypt"}))

    def test_capabilities_are_declared_only(self):
        self.rejects(lambda d, t: t["capabilities"].update(verified=["inventory"]))
        self.rejects(lambda d, t: t.update(capabilities={"earned": ["inventory"]}))
        self.rejects(lambda d, t: t["capabilities"].update(declared=["inventory", "inventory"]))
        self.rejects(lambda d, t: t["capabilities"].update(declared=["teleport"]))

    def test_relationship_targets_must_be_registered(self):
        self.rejects(lambda d, t: t["relationships"].append(
            {"name": "mounts", "target": "k8s.core.volume", "cardinality": "many"}))


class AmbiguityTests(unittest.TestCase):
    def ambiguous(self, new_entry):
        d = doc()
        d["types"].append(new_entry)
        with self.assertRaises(E.RegistryError) as ctx:
            R.from_document(d)
        self.assertEqual(ctx.exception.code, E.REGISTRY_AMBIGUOUS)

    def test_duplicate_type(self):
        self.ambiguous(entry())

    def test_types_differing_only_by_case(self):
        e = entry("k8s.core.configMap")
        e["type"] = "k8s.core.configmap"
        e["native_type"] = "v1/ConfigMapX"
        self.ambiguous(e)

    def test_two_types_for_one_native_type(self):
        e = entry()
        e["type"] = "k8s.core.podAlias"
        e["native_type"] = "V1/POD"
        self.ambiguous(e)


class UseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.reg = R.load(REGISTRY.read_bytes())

    def test_unknown_type(self):
        for key in ("aws.ec2.volume", "", None, "K8S.core.pod"):
            with self.subTest(key=key):
                with self.assertRaises(E.RegistryError) as ctx:
                    self.reg.entry(key)
                self.assertEqual(ctx.exception.code, E.RESOURCE_TYPE_UNKNOWN)

    def test_capability_status_is_never_verified(self):
        self.assertEqual(self.reg.capability_status("k8s.core.pod", "logs"), "declared")
        self.assertIsNone(self.reg.capability_status("aws.ec2.instance", "logs"))
        statuses = {self.reg.capability_status(t, c) for t in self.reg.types for c in R.CAPABILITIES}
        self.assertEqual(statuses, {"declared", None})

    def test_normalize_reads_declared_attributes_only(self):
        native = {"metadata": {"uid": "u", "namespace": "default", "name": "api-0"}, "status": {"phase": "Running"},
                  "spec": {"containers": [{"image": "registry.invalid/app", "env": [{"value": "s3cr3t"}]}]}}
        self.assertEqual(self.reg.normalize("k8s.core.pod", native), {"name": "api-0", "phase": "Running"})
        with self.assertRaises(E.RegistryError) as ctx:
            self.reg.normalize("k8s.apps.deployment", {"spec": {"replicas": "3"}})
        self.assertEqual(ctx.exception.code, E.NATIVE_OBJECT_INVALID)
        with self.assertRaises(E.RegistryError):
            self.reg.normalize("k8s.apps.deployment", {"spec": {"replicas": True}})

    def test_sanitize_drops_or_digests_sensitive_fields_without_mutating_input(self):
        secret = {"metadata": {"uid": "u", "name": "creds"}, "type": "Opaque",
                  "data": {"password": "c3ludGhldGlj"}, "stringData": {"token": "synthetic"}}
        original = copy.deepcopy(secret)
        clean = self.reg.sanitize("k8s.core.secret", secret)
        self.assertEqual(secret, original)
        self.assertNotIn("data", clean)
        self.assertNotIn("stringData", clean)
        cm = self.reg.sanitize("k8s.core.configMap", {"metadata": {"uid": "u"}, "data": {"limit": "64Mi"}})
        expected = canonical.canonical_bytes({"limit": "64Mi"})
        self.assertEqual(cm["data"], "ca-sensitive-sha256/0.1:" + hashlib.sha256(expected).hexdigest())
        self.assertNotIn("64Mi", json.dumps(cm))

    def test_native_object_must_be_an_object(self):
        for bad in (None, [], "x"):
            with self.subTest(bad=bad):
                with self.assertRaises(E.RegistryError):
                    self.reg.normalize("k8s.core.pod", bad)
                with self.assertRaises(E.RegistryError):
                    self.reg.sanitize("k8s.core.pod", bad)


if __name__ == "__main__":
    unittest.main()
