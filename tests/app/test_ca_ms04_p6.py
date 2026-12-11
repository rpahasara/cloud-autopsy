"""CA-MS-04 P6 (LOG-01, LOG-02): event-specific field and value allowlists. Offline; synthetic values only.

AT-16 an unregistered field is dropped and counted, a value of the wrong kind is replaced and counted, an
unregistered event loses every field. AT-17 planted canary values in every input path that reaches the
observer (environment, adapter results and stderr, API request data, native payloads, database errors, queue
and audit events) appear in no log line. Redaction is kept as defence in depth and checked separately by
tests/app/test_observability.py (unchanged).
"""

import json
import os
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

REPO = Path(__file__).resolve().parents[2]
if str(REPO / "src") not in sys.path:
    sys.path.insert(0, str(REPO / "src"))

from cloud_autopsy.core import observability as O  # noqa: E402
from cloud_autopsy.worker import runtime as RT  # noqa: E402

TENANT = "a1111111-1111-4111-8111-11111111111a"
# Canaries that do not look like secrets to the redaction patterns: only the allowlists can stop them.
CANARIES = ("Canary Value 7f3a", "cAnArY-PW-91qz", "canary@value#2", "x" * 70, "line\nbreak-canary", "pw: canary9",
            "AKIA" + "SYNTHETICCANARY1")


def leaked(lines):
    return [line for line in lines for c in CANARIES if c in line or json.dumps(c)[1:-1] in line]


class AllowlistTests(unittest.TestCase):  # AT-16
    def observer(self):
        self.lines = []
        return O.Observer(self.lines.append, level="debug")

    def test_unregistered_field_is_dropped_and_counted(self):
        obs = self.observer()
        obs.log("info", "consumer_summary", applied=2, duplicates=0, note="harmless looking text")
        record = json.loads(self.lines[-1])
        self.assertEqual((record["applied"], record["duplicates"]), (2, 0))
        self.assertNotIn("note", record)
        self.assertEqual(obs.metrics.value("log_fields_dropped_total", {"event": "consumer_summary"}), 1)

    def test_value_of_the_wrong_kind_is_replaced_and_counted(self):
        obs = self.observer()
        obs.log("info", "role_stopped", role="Worker Role!", exit_code="0", work_done=3)
        record = json.loads(self.lines[-1])
        self.assertEqual((record["role"], record["exit_code"], record["work_done"]), (O.INVALID, O.INVALID, 3))
        self.assertEqual(obs.metrics.value("log_values_rejected_total", {"event": "role_stopped"}), 2)

    def test_unregistered_event_keeps_its_name_and_loses_every_field(self):
        obs = self.observer()
        obs.log("info", "brand_new_event", detail="anything", count=3)
        record = json.loads(self.lines[-1])
        self.assertEqual(record["event"], "brand_new_event")
        self.assertFalse({"detail", "count"} & set(record))
        self.assertEqual(obs.metrics.value("log_events_unregistered_total", {"event": "brand_new_event"}), 1)

    def test_every_product_emitter_field_is_registered(self):
        """The fields the product actually logs pass unchanged (no silent loss of operational data)."""
        obs = self.observer()
        obs.log("info", "role_started", role="worker", pid=42, poll_interval=0.5, worker_id="worker-1",
                tenants=[O.tenant_ref(TENANT)], lease_seconds=60, adapter_entry="synthetic-k8s",
                unsupported_platform=False)
        obs.log("warning", "database_unavailable", sqlstate="57P01", failures=2)
        obs.log("info", "job_processed", job_id="c3333333-3333-4333-8333-33333333333c", outcome="succeeded",
                error=None, tenant_id=TENANT)
        obs.api_request("GET", "/v1/runs/{run_id}/result", 200, 12.5, None)
        self.assertIsNone(obs.metrics.value("log_fields_dropped_total", {"event": "role_started"}))
        self.assertEqual(sum(c["value"] for c in obs.metrics.snapshot()["counters"]
                             if c["name"] in ("log_fields_dropped_total", "log_values_rejected_total")), 0)
        self.assertEqual(json.loads(self.lines[2])["tenant_ref"], O.tenant_ref(TENANT))


class CanaryTests(unittest.TestCase):  # AT-17
    def setUp(self):
        self.lines = []
        self.obs = O.Observer(self.lines.append, level="debug")

    def test_canaries_in_every_field_of_every_registered_event(self):
        """Every field of every registered event rejects every canary. Until CA-AIR-003 OBS-02 the free-text
        reasons were excluded here; they are closed vocabularies now, so no field is exempt."""
        for event, schema in O.EVENT_SCHEMAS.items():
            for canary in CANARIES:
                fields = {name: canary for name in schema}
                fields.update(extra=canary, details={"value": canary}, stderr=canary, native={"spec": canary})
                self.obs.log("info", event, **fields)
        self.assertGreater(len(self.lines), len(O.EVENT_SCHEMAS))
        self.assertEqual(leaked(self.lines), [])

    def test_reason_fields_accept_only_their_vocabulary(self):
        # Formerly bounded free text (redacted, 160 characters); since CA-AIR-003 OBS-02 a closed vocabulary.
        self.obs.log("error", "configuration_error", role="worker", reason="key " + CANARIES[6])
        self.obs.log("error", "consumer_error", reason="y" * 400)
        self.obs.log("error", "configuration_error", role="worker", reason="tls_configuration_invalid")
        self.obs.log("error", "consumer_error", reason="tls_configuration_invalid")  # another event's code
        self.obs.log("info", "shutdown_requested", reason="sigterm")
        records = [json.loads(line) for line in self.lines]
        self.assertEqual([r["reason"] for r in records],
                         [O.INVALID, O.INVALID, "tls_configuration_invalid", O.INVALID, "sigterm"])
        self.assertEqual(leaked(self.lines), [])

    def test_air003_obs02_every_code_the_roles_raise_is_in_the_vocabulary(self):
        import re
        from cloud_autopsy.app import roles
        source = Path(roles.__file__).read_text(encoding="utf-8")
        from cloud_autopsy.worker import runtime
        source += Path(runtime.__file__).read_text(encoding="utf-8")
        raised = set(re.findall(r'code="([a-z_]+)"', source)) | {"configuration_invalid", "consumer_failed"}
        raised |= {f"{name}_out_of_range" for name in roles.BOUNDS} | {code for _, code in roles._IDENTITY_CODES}
        self.assertEqual(raised - O.CONFIGURATION_REASONS - O.CONSUMER_REASONS, set())

    def test_air003_obs02_a_configuration_error_logs_its_code_not_its_message(self):
        from cloud_autopsy.app import roles
        lines = []
        code = roles.main(["worker", "--tenant", "not-a-uuid-hunter2"], environ={}, sink=lines.append)
        self.assertEqual(code, roles.EXIT_CONFIG)
        record = [json.loads(line) for line in lines if '"configuration_error"' in line][0]
        self.assertEqual(record["reason"], "tenant_invalid")
        self.assertFalse([line for line in lines if "hunter2" in line])

    def test_air003_obs02_reasons_do_not_carry_low_or_high_entropy_secrets(self):
        """CA-AIR-003 OBS-02: a reason is the product's own message, but a message that ever interpolates a value
        would carry it. Low-entropy secrets match no redaction pattern, so only a closed vocabulary stops them."""
        low = ("hunter2-synthetic", "letmein", "summer2026", "Password1")
        high = ("ghp_" + "S" * 36, "AKIA" + "SYNTHETICOBS0002", "sk-" + "synthetic" * 3)
        for secret in low + high:
            self.obs.log("error", "configuration_error", role="worker", reason=f"cannot use credential {secret}")
            self.obs.log("error", "consumer_error", reason=f"consumer refused {secret}")
            self.obs.log("error", "configuration_error", role="worker", reason=secret)
            self.obs.log("error", "consumer_error", reason=secret)
        found = sorted({s for s in low + high for line in self.lines if s in line})
        self.assertEqual(found, [], "secrets reached the log through a reason field")

    def test_air003_obs02_every_field_kind_is_closed_or_structured(self):
        open_text = sorted(f"{event}.{name}" for event, schema in O.EVENT_SCHEMAS.items()
                           for name, kind in schema.items() if kind == "text")
        self.assertEqual(open_text, [])

    def test_adapter_result_stderr_and_native_payload_canaries(self):
        canary = CANARIES[0].encode()
        report = SimpleNamespace(
            failure=None, rejection_code=None,
            outcome=SimpleNamespace(status="exited", exit_code=0, duration_ms=5, stdout=b'{"native":"' + canary + b'"}',
                                    stderr_bytes=len(canary)),
            result=SimpleNamespace(resources=[1, 2], gaps=[], status="complete"))
        self.obs.adapter_run(report, "synthetic-k8s")
        self.assertTrue(self.lines)
        self.assertEqual(leaked(self.lines), [])

    def test_api_request_data_and_database_error_canaries(self):
        self.obs.api_request("GET", "/v1/runs/" + CANARIES[0], 500, 3, CANARIES[2], request_id=CANARIES[1])
        error = RuntimeError("23505: duplicate key value (" + CANARIES[1] + ")")
        self.obs.log("error", "database_error", sqlstate=CANARIES[1], reason=str(error))
        self.assertEqual(leaked(self.lines), [])

    def test_queue_and_audit_event_canaries(self):
        self.obs.log("info", "job_processed", job_id=CANARIES[0], outcome=CANARIES[1], error=CANARIES[2],
                     payload={"n": CANARIES[0]})
        self.obs.log("info", "audit_appended", audit_event=CANARIES[1], seq=1, details={"actor": CANARIES[0]})
        self.assertEqual(leaked(self.lines), [])

    def test_environment_canary_never_reaches_the_adapter_environment(self):
        with mock.patch.dict(os.environ, {"CA_SYNTHETIC_CANARY": CANARIES[1], "PGPASSWORD": CANARIES[1]}):
            env = RT.child_environment()
        self.assertNotIn(CANARIES[1], json.dumps(env))


class TenantReferenceTests(unittest.TestCase):  # LOG-02, documented property
    def test_tenant_reference_is_pseudonymous_and_stable(self):
        """Stable and recomputable from the tenant UUID: pseudonymous, not anonymous (documented)."""
        self.assertEqual(O.tenant_ref(TENANT), O.tenant_ref(TENANT))
        self.assertRegex(O.tenant_ref(TENANT), r"^t-[0-9a-f]{12}$")
        self.assertNotIn(TENANT, O.tenant_ref(TENANT))


if __name__ == "__main__":
    unittest.main()
