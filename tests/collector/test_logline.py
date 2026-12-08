"""CA-P2-004g: the pod-log sanitizer keeps only the envelope and typed catalog fields (plan sections 4.2, 7)."""

import unittest

import _fake_api  # noqa: F401  (adds src to the path)
from cloud_autopsy.collector import logline as L

TS = b"2026-11-13T10:00:00.123456789Z "
UID = "6f1c2a7e-0000-4000-8000-000000000001"
PLANTED = (b"hunter2", b"Bearer abc.def.ghi", b"alice@example.com", b"eyJhbGciOiJIUzI1NiJ9.e30.sig",
           b"free text error", b"PLANTED-SECRET")


def line(body):
    return TS + body


class Sanitize(unittest.TestCase):
    def test_a_matched_line_keeps_only_typed_fields(self):
        out = L.sanitize(line(b"CA1 boot=0a1b2c3d seq=7 synced=6 lag_ms=3 POOL_EXHAUSTED pool=checkout-db in_use=8 max=4"))
        self.assertEqual(out, {"ts": "2026-11-13T10:00:00.123456789Z", "boot": "0a1b2c3d", "seq": 7, "synced": 6,
                               "lag_ms": 3, "template": "POOL_EXHAUSTED",
                               "fields": {"pool": "checkout-db", "in_use": "8", "max": "4"}})

    def test_started_carries_the_pod_identity(self):
        out = L.sanitize(line(f"CA1 boot=0a1b2c3d seq=1 STARTED pod_uid={UID} container=checkout-api".encode()))
        self.assertEqual((out["seq"], out["synced"], out["template"], out["fields"]["pod_uid"]), (1, None, "STARTED", UID))

    def test_runtime_timestamps_without_a_fraction_or_with_fewer_digits_parse(self):
        for ts in (b"2026-11-13T10:00:00Z ", b"2026-11-13T10:00:00.5Z "):
            self.assertEqual(L.sanitize(ts + b"CA1 boot=0a1b2c3d seq=2 HEARTBEAT")["template"], "HEARTBEAT")

    def test_an_unknown_template_or_a_bad_field_keeps_the_envelope_only(self):
        for body in (b"CA1 boot=0a1b2c3d seq=9 DEBUG_DUMP password=hunter2",
                     b"CA1 boot=0a1b2c3d seq=9 POOL_EXHAUSTED pool=checkout-db in_use=08 max=4",
                     b"CA1 boot=0a1b2c3d seq=9 POOL_EXHAUSTED pool=checkout-db in_use=8",
                     b"CA1 boot=0a1b2c3d seq=9 POOL_EXHAUSTED in_use=8 pool=checkout-db max=4",
                     b"CA1 boot=0a1b2c3d seq=9 POOL_EXHAUSTED pool=checkout-db in_use=8 max=4 token=x",
                     b"CA1 boot=0a1b2c3d seq=9 HEARTBEAT note=Bearer"):
            with self.subTest(body=body):
                out = L.sanitize(line(body))
                self.assertEqual((out["boot"], out["seq"], out["template"], out["fields"]), ("0a1b2c3d", 9, None, {}))
                self.assertNotIn("hunter2", repr(out))

    def test_anything_without_a_valid_envelope_is_invalid_and_carries_nothing(self):
        cases = {b"": "timestamp", b"no timestamp": "timestamp", line(b"plain text password=hunter2"): "envelope",
                 line(b"CA1 boot=0A1B2C3D seq=1 HEARTBEAT"): "envelope", line(b"CA1 boot=0a1b2c3d seq=0 HEARTBEAT"): "envelope",
                 line(b"CA1 boot=0a1b2c3d seq=01 HEARTBEAT"): "envelope",
                 line(b"CA1 boot=0a1b2c3d seq=2 synced=1 HEARTBEAT"): "envelope",
                 line(b"CA1 boot=0a1b2c3d seq=2  HEARTBEAT"): "envelope",
                 line("CA1 boot=0a1b2c3d seq=2 HEARTBEAT pool=š".encode()): "not_ascii",
                 line(b"CA1 boot=0a1b2c3d seq=2 HEARTBEAT\x1b[31m"): "envelope",
                 line(b"CA1 boot=0a1b2c3d seq=2 HEARTBEAT\nCA1 boot=0a1b2c3d seq=3 HEARTBEAT"): "envelope",
                 line(b"CA1 boot=0a1b2c3d seq=2 HEARTBEAT " + b"x" * 2000): "too_long",
                 TS.replace(b"Z", b"+00:00") + b"CA1 boot=0a1b2c3d seq=2 HEARTBEAT": "timestamp"}
        for raw, code in cases.items():
            with self.subTest(raw=raw[:60]):
                self.assertEqual(L.sanitize(raw), {"invalid": code})

    def test_no_planted_value_survives_any_shape(self):
        for needle in PLANTED:
            for body in (b"CA1 boot=0a1b2c3d seq=3 DEBUG msg=" + needle.replace(b" ", b"_"),
                         b"CA1 boot=0a1b2c3d seq=3 " + needle, needle,
                         b"CA1 boot=0a1b2c3d seq=3 POOL_EXHAUSTED pool=" + needle.replace(b" ", b"-") + b" in_use=1 max=1"):
                out = L.sanitize(line(body))
                self.assertNotIn(needle.decode(errors="replace").split(" ")[0], repr(out), body)

    def test_text_fields_are_enumerated_not_free(self):
        for body in (b"CA1 boot=0a1b2c3d seq=4 POOL_EXHAUSTED pool=other-db in_use=1 max=1",
                     b"CA1 boot=0a1b2c3d seq=4 CONFIG_LOADED key=db.password value=1"):
            self.assertIsNone(L.sanitize(line(body))["template"])
        self.assertEqual(L.sanitize(line(b"CA1 boot=0a1b2c3d seq=4 CONFIG_LOADED key=pool.maxConnections value=4"))["fields"],
                         {"key": "pool.maxConnections", "value": "4"})

    def test_the_catalog_is_pinned(self):
        self.assertEqual(L.CATALOG_VERSION, "ca-log-templates/0.1-provisional")
        self.assertTrue(L.catalog_digest().startswith("sha256:"))
        self.assertEqual(set(L.CATALOG), {"STARTED", "HEARTBEAT", "CONFIG_LOADED", "POOL_EXHAUSTED", "REQUEST_OK", "STOPPED"})



SHA16 = "b17ef6d19c7a5b1ee83b907c595526dcb1eb06db8227d650d5dda0a9f4ce8cd9"   # sha256("16")
SHA4 = "4b227777d4dd1fc61c6f884f48641d02b4d121d3fd328cb08b5531fcacdabf8a"    # sha256("4")
ENV = b"CA1 boot=0a1b2c3d seq=3 synced=2 lag_ms=0 "


class CatalogV2(unittest.TestCase):
    """CA-P2-007c R2, decision D13: log template catalog 0.2. CONFIG_LOADED and CONFIG_RELOADED carry the typed
    ``config_key``, the canonical ``value`` and ``value_sha256`` bound to that value; 0.1 is unchanged."""

    def v2(self, body):
        return L.sanitize(line(ENV + body), L.CATALOG_VERSION_V2)

    def test_reloaded_and_loaded_keep_the_bound_digest(self):
        for template in (b"CONFIG_LOADED", b"CONFIG_RELOADED"):
            with self.subTest(template=template):
                out = self.v2(template + f" config_key=pool.maxConnections value=4 value_sha256={SHA4}".encode())
                self.assertEqual((out["template"], out["fields"]),
                                 (template.decode(), {"config_key": "pool.maxConnections", "value": "4",
                                                      "value_sha256": SHA4}))

    def test_malformed_ambiguous_or_contradictory_fields_keep_the_envelope_only(self):
        for body in (f"CONFIG_RELOADED config_key=pool.maxConnections value=4 value_sha256={SHA16}",   # contradicts
                     f"CONFIG_RELOADED config_key=pool.maxConnections value=4 value_sha256={SHA4.upper()}",
                     f"CONFIG_RELOADED config_key=pool.maxConnections value=4 value_sha256={SHA4[:-1]}",
                     f"CONFIG_RELOADED config_key=pool.maxConnections value=04 value_sha256={SHA4}",
                     f"CONFIG_RELOADED config_key=pool.minConnections value=4 value_sha256={SHA4}",     # not allowed
                     f"CONFIG_RELOADED config_key=pool.maxConnections value=4",                         # no digest
                     f"CONFIG_RELOADED value=4 config_key=pool.maxConnections value_sha256={SHA4}",     # reordered
                     f"CONFIG_RELOADED config_key=pool.maxConnections value=4 value=16 value_sha256={SHA4}",
                     f"CONFIG_RELOADED config_key=pool.maxConnections value=4 value_sha256={SHA4} value=16",
                     f"CONFIG_LOADED key=pool.maxConnections value=16"):                               # the 0.1 form
            with self.subTest(body=body):
                out = self.v2(body.encode())
                self.assertIsNone(out["template"])
                self.assertNotIn("fields", out) if "fields" not in out else self.assertFalse(out["fields"])

    def test_catalog_0_1_is_unchanged(self):
        self.assertIsNone(L.sanitize(line(ENV + f"CONFIG_RELOADED config_key=pool.maxConnections value=4 "
                                                f"value_sha256={SHA4}".encode()))["template"])
        out = L.sanitize(line(ENV + b"CONFIG_LOADED key=pool.maxConnections value=16"))
        self.assertEqual((out["template"], out["fields"]), ("CONFIG_LOADED", {"key": "pool.maxConnections",
                                                                              "value": "16"}))
        self.assertEqual(L.catalog_digest(), L.catalog_digest(L.CATALOG_VERSION))
        self.assertNotEqual(L.catalog_digest(), L.catalog_digest(L.CATALOG_VERSION_V2))

    def test_catalog_0_2_is_pinned(self):
        self.assertEqual(L.CATALOG_VERSION_V2, "ca-log-templates/0.2-provisional")
        self.assertEqual(set(L.CATALOG_V2), set(L.CATALOG) | {"CONFIG_RELOADED"})
        for template in set(L.CATALOG) - {"CONFIG_LOADED"}:
            self.assertEqual(L.CATALOG_V2[template], L.CATALOG[template])


if __name__ == "__main__":
    unittest.main()
