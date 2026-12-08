"""CA-P2-007c R2 (D8): declared projection ConfigMaps -- declaration, field-selected paths, in-memory projection.

Covers, offline: B2 (the collector can form only field-selected ConfigMap requests; the list and watch builders
for every other resource still refuse configmaps), B6 (undeclared keys, binaryData, annotations, labels and
managedFields never survive the projection), B7 (value-free errors, size caps), B8 (a forged field manager is
discarded, never an actor) and B16 (a non-dedicated object, including a general application ConfigMap, is
refused, not partly read). Synthetic values only.
"""

import json
import unittest

import _fake_api  # noqa: F401  (adds src to the path)
from cloud_autopsy.contracts import canonical
from cloud_autopsy.collector import client as cl
from cloud_autopsy.collector import configmaps as CM

NS = "ca-incident"
DECL = CM.check_declaration([("checkout-api-limits", "pool.maxConnections", "pool.maxConnections")])
CANARIES = ("CNRY-UNDECLARED-KEY-NAME-4e1", "CNRY-UNDECLARED-VALUE-77a", "CNRY-BINARY-b0b", "CNRY-ANNOTATION-a11",
            "CNRY-LABEL-1ab", "CNRY-MANAGER-kube-system-admin", "CNRY-INVALID-VALUE-9f9")


def cm(data=None, binary=None, name="checkout-api-limits", uid="u-1", rv="10", annotations=None, labels=None,
       manager=None, namespace=NS):
    meta = {"name": name, "namespace": namespace, "uid": uid, "resourceVersion": rv,
            "creationTimestamp": "2026-12-08T10:00:00Z"}
    if annotations:
        meta["annotations"] = annotations
    if labels:
        meta["labels"] = labels
    if manager:
        meta["managedFields"] = [{"manager": manager, "operation": "Update", "fieldsType": "FieldsV1",
                                  "fieldsV1": {"f:data": {"f:pool.maxConnections": {}}}}]
    item = {"kind": "ConfigMap", "apiVersion": "v1", "metadata": meta}
    if data is not None:
        item["data"] = data
    if binary is not None:
        item["binaryData"] = binary
    return item


def text_of(obj):
    return canonical.canonical_bytes(obj).decode("utf-8")


class Declaration(unittest.TestCase):
    def test_valid_declaration_and_digest(self):
        self.assertEqual(DECL, (("checkout-api-limits", "pool.maxConnections", "pool.maxConnections"),))
        self.assertTrue(CM.declaration_digest(DECL).startswith("sha256:"))
        self.assertEqual(CM.declaration_digest(DECL), CM.declaration_digest(CM.check_declaration(CM.as_records(DECL))))

    def test_refusals(self):
        good = ("checkout-api-limits", "pool.maxConnections", "pool.maxConnections")
        cases = {
            "declaration_size_invalid": [[], [good] * 0, [("c%d" % i, "pool.maxConnections", "pool.maxConnections")
                                                          for i in range(9)]],
            "declaration_name_invalid": [[("Checkout", "k", "pool.maxConnections")], [("c", "bad key", "pool.maxConnections")],
                                         [("c/..", "k", "pool.maxConnections")]],
            "declaration_key_not_in_catalog": [[("c", "k", "pool.minConnections")], [("c", "k", "anything")]],
            "declaration_key_mismatch": [[("c", "maxConnections", "pool.maxConnections")]],
            "declaration_credential_like": [[("db-password", "pool.maxConnections", "pool.maxConnections")],
                                            [("token-c", "pool.maxConnections", "pool.maxConnections")],
                                            [("c-api-key", "pool.maxConnections", "pool.maxConnections")]],
            "declaration_duplicate": [[good, good], [good, ("checkout-api-limits", "pool.maxConnections",
                                                             "pool.maxConnections")]],
            "declaration_entry_invalid": [[("a", "b")], [{"configmap": "a"}], [None], [{"configmap": "c", "data_key": "k",
                                                                                     "config_key": "pool.maxConnections",
                                                                                     "extra": 1}]],
        }
        for code, inputs in cases.items():
            for entries in inputs:
                with self.subTest(code=code, entries=entries), self.assertRaises(CM.ConfigMapError) as ctx:
                    CM.check_declaration(entries)
                self.assertEqual(ctx.exception.code, code)

    def test_one_declared_key_per_configmap(self):
        """D13 identity safeguard: two keys of one ConfigMap would share (UID, resourceVersion) identities."""
        saved = CM.CATALOG_KEYS
        CM.CATALOG_KEYS = ("pool.maxConnections", "pool.minIdle")
        try:
            with self.assertRaises(CM.ConfigMapError) as ctx:
                CM.check_declaration([("c", "pool.maxConnections", "pool.maxConnections"),
                                      ("c", "pool.minIdle", "pool.minIdle")])
            self.assertEqual(ctx.exception.code, "declaration_identity_conflict")
        finally:
            CM.CATALOG_KEYS = saved

    def test_eight_entries_allowed(self):
        entries = [(f"limits-{i}", "pool.maxConnections", "pool.maxConnections") for i in range(8)]   # one key each
        self.assertEqual(len(CM.check_declaration(entries)), 8)


class Paths(unittest.TestCase):
    """B2 (client side): every ConfigMap request carries metadata.name; nothing else can be formed."""

    def test_list_and_watch_are_field_selected(self):
        self.assertEqual(cl.build_configmap_path(NS, "checkout-api-limits"),
                         "/api/v1/namespaces/ca-incident/configmaps?fieldSelector=metadata.name%3Dcheckout-api-limits"
                         "&limit=1")
        self.assertEqual(cl.build_configmap_watch_path(NS, "checkout-api-limits", "42", 30),
                         "/api/v1/namespaces/ca-incident/configmaps?fieldSelector=metadata.name%3Dcheckout-api-limits"
                         "&watch=1&resourceVersion=42&allowWatchBookmarks=true&timeoutSeconds=30")

    def test_refusals(self):
        for args in (("Bad", "x"), (NS, ""), (NS, "x&fieldSelector=a"), (NS, "x/../secrets"), (NS, None), (NS, "A")):
            with self.subTest(args=args), self.assertRaises(cl.CollectorError):
                cl.build_configmap_path(*args)
        for rv, timeout in (("0", 1), ("abc", 1), ("1", 0), ("1", 601)):
            with self.assertRaises(cl.CollectorError):
                cl.build_configmap_watch_path(NS, "checkout-api-limits", rv, timeout)

    def test_general_builders_still_refuse_configmaps_and_secrets(self):
        for resource in ("configmaps", "secrets"):
            with self.assertRaises(cl.CollectorError):
                cl.build_path(resource, NS, 1)
            with self.assertRaises(cl.CollectorError):
                cl.build_watch_path(resource, NS, "1", 1)
        self.assertNotIn("configmaps", cl.LIST_PATHS)


class Projection(unittest.TestCase):
    def test_declared_value_kept_everything_else_discarded(self):
        counts = {}
        item = cm({"pool.maxConnections": "16"}, annotations={"x": CANARIES[3]}, labels={"y": CANARIES[4]},
                  manager=CANARIES[5])
        out = CM.project(item, DECL, NS, counts)
        self.assertEqual(out, {"metadata": {"name": "checkout-api-limits", "namespace": NS, "uid": "u-1",
                                            "resourceVersion": "10"},
                               "values": {"pool.maxConnections": "16"}, "invalid": [], "refused": None})
        self.assertEqual(counts, {"managed_fields_discarded": 1})
        for canary in CANARIES:
            self.assertNotIn(canary, text_of(out))

    def test_b8_forged_field_manager_never_kept(self):
        out = CM.project(cm({"pool.maxConnections": "4"}, manager="kube-system:admin"), DECL, NS, {})
        self.assertNotIn("kube-system", text_of(out))
        self.assertNotIn("actor", text_of(out))
        self.assertNotIn("manager", text_of(out))

    def test_b16_not_dedicated_refused_without_values(self):
        cases = {
            "projection_not_dedicated": cm({"pool.maxConnections": "16", CANARIES[0]: CANARIES[1]}),
            "binary_data_present": cm({"pool.maxConnections": "16"}, binary={"blob": "Q05SWS1CSU5BUlk="}),
        }
        for code, item in cases.items():
            counts = {}
            out = CM.project(item, DECL, NS, counts)
            self.assertEqual(out["refused"], code)
            self.assertEqual((out["values"], out["invalid"]), ({}, []))
            self.assertEqual(counts, {f"configmap_{code}": 1})
            for canary in CANARIES:
                self.assertNotIn(canary, text_of(out))

    def test_b16_general_application_configmap_refused(self):
        script = cm({"incident_workload.py": "import os\nprint('CNRY-SCRIPT')\n"}, name="ca-incident-workload")
        out = CM.project(script, DECL, NS, {})
        self.assertEqual(out["refused"], "not_declared")
        decl = CM.check_declaration([("ca-incident-workload", "pool.maxConnections", "pool.maxConnections")])
        out = CM.project(script, decl, NS, {})
        self.assertEqual(out["refused"], "projection_not_dedicated")
        self.assertNotIn("CNRY-SCRIPT", text_of(out))
        self.assertNotIn("incident_workload.py", text_of(out))

    def test_b7_b11_invalid_values_discarded(self):
        for value in ("-1", "016", "1234567", "16 ", "1e3", "sixteen", "PLANTED-SECRET-VALUE-d17", "checkout-db",
                      CANARIES[6], "", None, 16):
            with self.subTest(value=value):
                counts = {}
                out = CM.project(cm({"pool.maxConnections": value}), DECL, NS, counts)
                self.assertEqual(out["values"], {"pool.maxConnections": None})
                self.assertEqual(out["invalid"], ["pool.maxConnections"])
                self.assertEqual(counts, {"configmap_value_invalid": 1})
                if isinstance(value, str) and len(value) >= 4:   # short values collide with metadata text
                    self.assertNotIn(value, text_of(out).replace("pool.maxConnections", ""))

    def test_missing_key_is_invalid_not_zero(self):
        out = CM.project(cm({}), DECL, NS, {})
        self.assertEqual(out["values"], {"pool.maxConnections": None})

    def test_metadata_and_namespace_checked(self):
        self.assertEqual(CM.project(cm({"pool.maxConnections": "1"}, namespace="ca-demo"), DECL, NS, {})["refused"],
                         "metadata_invalid")
        bad = cm({"pool.maxConnections": "1"})
        del bad["metadata"]["uid"]
        self.assertEqual(CM.project(bad, DECL, NS, {})["refused"], "metadata_invalid")
        self.assertEqual(CM.project(dict(cm({}), kind="Secret"), DECL, NS, {})["refused"], "object_not_configmap")


class ListBodies(unittest.TestCase):
    def body(self, items, rv="20", **meta):
        return json.dumps({"kind": "ConfigMapList", "apiVersion": "v1", "metadata": {"resourceVersion": rv, **meta},
                           "items": items}).encode()

    def test_parse_list(self):
        rv, items = CM.parse_list(self.body([cm({"pool.maxConnections": "8"})]), DECL, NS, {})
        self.assertEqual((rv, items[0]["values"]), ("20", {"pool.maxConnections": "8"}))
        self.assertEqual(CM.parse_list(self.body([]), DECL, NS, {}), ("20", []))

    def test_b7_value_free_errors(self):
        planted = cm({"pool.maxConnections": CANARIES[6]})
        cases = {
            "response_too_large": b"{" + b" " * cl.MAX_CONFIGMAP_BYTES + b"}",
            "response_not_strict_json": b'{"kind": "ConfigMapList", "x": ' + CANARIES[6].encode() + b"}",
            "list_shape_invalid": self.body([planted, planted]),
            "collection_rv_invalid": self.body([planted], rv="CNRY"),
        }
        for code, body in cases.items():
            with self.subTest(code=code), self.assertRaises(CM.ConfigMapError) as ctx:
                CM.parse_list(body, DECL, NS, {})
            self.assertEqual(ctx.exception.code, code)
            for canary in CANARIES:
                self.assertNotIn(canary, str(ctx.exception))
                self.assertNotIn(canary, repr(ctx.exception))
        with self.assertRaises(CM.ConfigMapError):
            CM.parse_list(self.body([], **{"continue": "token"}), DECL, NS, {})


if __name__ == "__main__":
    unittest.main()
