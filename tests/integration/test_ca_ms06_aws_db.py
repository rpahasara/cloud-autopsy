"""CA-MS-06 Tier 1 synthetic stage against a real disposable PostgreSQL: AWS EC2 adapter job processing.

The AWS adapter runs through the existing queue, worker, runtime and persistence contracts (migrations
unchanged): identities, outbox events, retries and final failures. Synthetic tenants, bindings and fixtures
only; no AWS account, endpoint or credential is contacted. Each test uses its own tenant.
"""

import os
import time
import unittest
import uuid

import _db

if _db.AVAILABLE:
    from cloud_autopsy.app import aws_profile as AP
    from cloud_autopsy.app import k8s_profile as KP
    from cloud_autopsy.app import platform_worker
    from cloud_autopsy.app import scheduler as SCH
    from cloud_autopsy.core import identity as I
    from cloud_autopsy.core import protocol_v2 as P2
    from cloud_autopsy.db import queue, tenancy
    from cloud_autopsy.worker import runtime as RT
    from cloud_autopsy.worker.adapters.aws_adapter import specs as S

ACCOUNT, REGION = "000000000000", "us-east-1"


@unittest.skipUnless(_db.AVAILABLE, _db.SKIP_REASON)
class AwsJobProcessingTests(unittest.TestCase):
    FAST = None

    @classmethod
    def setUpClass(cls):
        cls.fx = _db.Fixture()
        cls.admin = cls.fx.connect("ca_platform_admin")
        cls.app = cls.fx.connect("ca_platform_app")
        cls.worker = cls.fx.connect("ca_worker")
        cls.relay_db = cls.fx.connect("ca_relay")
        cls.reg = AP.load_registry()
        cls.manifest = AP.load_manifest(cls.reg)
        cls.k8s_reg = KP.load_registry()
        cls.k8s_manifest = KP.load_manifest(cls.k8s_reg)
        cls.runtime = RT.AdapterRuntime(allow_unsupported_platform=os.name != "posix")
        cls.FAST = SCH.RetryPolicy(max_attempts=3, max_total_ms=600_000, base_ms=0, cap_ms=0)

    @classmethod
    def tearDownClass(cls):
        cls.fx.close()

    def tenant(self, account=ACCOUNT):
        b = I.Binding(str(uuid.uuid4()), str(uuid.uuid4()), "aws", "aws", (account, REGION), frozenset())
        tenancy.create_tenant(self.admin, b.tenant_id, "m6-" + b.tenant_id[:8])
        tenancy.create_binding(self.admin, b)
        return b

    def grant(self, b, types):
        return P2.ClusterGrant(b.tenant_id, b.binding_id, frozenset(types))

    def job(self, b, types=None, mode="scan", window=0):
        types = tuple(sorted(S.SPECS)) if types is None else types
        ops = {S.SPECS[t].list_operation for t in types}
        if S.INSTANCE in types:
            ops.add(S.STATUS_OPERATION)
            if mode == "watch":
                ops.add(S.EVENT_SOURCE)
        return P2.authorize_job(self.manifest, self.reg, b, str(uuid.uuid4()), types, sorted(ops), (),
                                acquisition_scope="cluster", mode=mode, watch_window_ms=window,
                                grant=self.grant(b, types))

    def enqueue(self, b, job, key=None, max_attempts=1):
        return queue.enqueue(self.app, b.tenant_id, b.binding_id, "adapter.acquire", key or job.job_id,
                             job.document, max_attempts=max_attempts)[0]

    def step(self, b, fixture, types=None, profiles=None, grants=None, policy=None):
        types = tuple(sorted(S.SPECS)) if types is None else types
        return platform_worker.process_one(
            self.worker, b.tenant_id, "worker-m6", self.runtime, self.reg,
            {self.manifest.digest: self.manifest, self.k8s_manifest.digest: self.k8s_manifest},
            {"aws-ec2": "aws-ec2-fixture-" + fixture.replace("_", "-"), "k8s-core": "k8s-core-fixture-core-inventory"},
            registries={self.reg.digest: self.reg, self.k8s_reg.digest: self.k8s_reg},
            profiles={"aws": AP.PROFILE, "k8s": KP.PROFILE} if profiles is None else profiles,
            grants={b.binding_id: self.grant(b, types)} if grants is None else grants, retry_policy=policy)

    def job_row(self, b, job_id):
        with tenancy.tenant_transaction(self.worker, b.tenant_id):
            return tuple(self.worker.run("SELECT state::text, last_error, attempts FROM ca_platform.job "
                                         "WHERE job_id = CAST(:j AS uuid)", j=job_id)[0])

    def events(self, b):
        published = []
        queue.relay(self.relay_db, b.tenant_id, published.append)
        return [(e.event_type, e.payload) for e in published]

    def cars(self, b):
        with tenancy.tenant_transaction(self.app, b.tenant_id):
            return sorted(r[0] for r in self.app.run("SELECT car FROM ca_platform.resource_identity"))

    def test_complete_inventory_persists_binding_scoped_identities_and_one_event(self):
        b = self.tenant()
        job_id = self.enqueue(b, self.job(b))
        s = self.step(b, "inventory")
        self.assertEqual((s["job_id"], s["outcome"], s["state"], s["resources"], s["new_identities"]),
                         (job_id, "complete", "succeeded", 8, 8))
        self.assertEqual(s["relationships"], 14)
        [(etype, payload)] = self.events(b)
        self.assertEqual(etype, "acquisition.completed")
        self.assertEqual(payload["protocol"], "ca-adapter-protocol/0.2")
        self.assertTrue(payload["complete_coverage_asserted"])
        self.assertEqual(payload["relationships"], {"declared": 14, "inferred": 0, "observed": 0})
        cars = self.cars(b)
        self.assertEqual(len(cars), 8)
        self.assertTrue(all(c.startswith(f"car:aws:aws:{ACCOUNT}/{REGION}:aws.ec2.") for c in cars))
        self.assertNotIn("PLANTED", repr(payload))

    def test_cloudtrail_changes_are_a_partial_acquisition_with_observed_changes(self):
        b = self.tenant()
        self.enqueue(b, self.job(b, mode="watch", window=20_000))
        s = self.step(b, "watch_changes")
        self.assertEqual((s["outcome"], s["changes"]), ("partial", 2))
        [(etype, payload)] = self.events(b)
        self.assertEqual(etype, "acquisition.partial")
        self.assertEqual(payload["changes"], {"inferred": 0, "observed": 2})
        self.assertEqual(payload["gaps"], [{"type": S.INSTANCE, "sub_scope": None, "reason": "continuity_gap"}])
        self.assertFalse(payload["complete_coverage_asserted"])
        self.assertEqual(len(self.cars(b)), 9)  # the launched instance's identity comes from its change

    def test_permission_denial_is_final_and_throttling_is_retried(self):
        b = self.tenant()
        job_id = self.enqueue(b, self.job(b, [S.INSTANCE]), max_attempts=5)
        s = self.step(b, "permission_denied", types=[S.INSTANCE], policy=self.FAST)
        self.assertEqual((s["error"], s["state"], s["retryable"]), ("acquisition_not_authorized", "failed", False))
        self.assertEqual(self.job_row(b, job_id), ("failed", "acquisition_not_authorized", 1))
        b2 = self.tenant()
        job_id = self.enqueue(b2, self.job(b2, [S.VPC]), max_attempts=3)
        s = self.step(b2, "throttled", types=[S.VPC])
        self.assertEqual((s["outcome"], s["error"], s["state"]), ("failed", "acquisition_throttled", "queued"))
        self.assertEqual(self.job_row(b2, job_id), ("queued", "acquisition_throttled", 1))
        self.assertEqual(self.events(b2), [])

    def test_duplicate_delivery_and_redelivery_are_idempotent(self):
        b = self.tenant()
        job = self.job(b)
        first = self.enqueue(b, job)
        self.assertEqual(self.enqueue(b, job), first)  # same idempotency key: one job
        crashed = self.fx.connect("ca_worker")
        queue.enqueue(self.app, b.tenant_id, b.binding_id, "adapter.acquire", "redeliver", self.job(b).document,
                      max_attempts=2)
        s = self.step(b, "inventory")
        self.assertEqual((s["outcome"], s["new_identities"]), ("complete", 8))
        [claimed] = queue.claim(crashed, b.tenant_id, "crashed", ["adapter.acquire"], lease_seconds=1)
        crashed.close()
        time.sleep(1.5)
        s = self.step(b, "inventory")  # the same job again after its lease expired (at-least-once)
        self.assertEqual((s["job_id"], s["outcome"], s["attempts"], s["new_identities"]),
                         (claimed.job_id, "complete", 2, 0))
        self.assertEqual(len(self.cars(b)), 8)

    def test_cross_tenant_and_missing_grant_or_profile_are_refused(self):
        b, other = self.tenant(), self.tenant()
        self.enqueue(other, self.job(other))
        self.assertIsNone(self.step(b, "inventory"))  # the worker sees only its tenant's jobs
        s = self.step(other, "inventory", grants={})
        self.assertEqual((s["outcome"], s["error"]), ("invalid", "cluster_scope_not_granted"))
        b3 = self.tenant()
        self.enqueue(b3, self.job(b3))
        s = self.step(b3, "inventory", profiles={"k8s": KP.PROFILE})
        self.assertEqual((s["outcome"], s["error"]), ("invalid", "manifest_invalid"))

    def test_invalid_provider_data_is_partial_and_persists_only_valid_identities(self):
        b = self.tenant()
        self.enqueue(b, self.job(b, [S.INSTANCE]))
        s = self.step(b, "invalid_items", types=[S.INSTANCE])
        self.assertEqual((s["outcome"], s["resources"], s["new_identities"]), ("partial", 1, 1))
        self.assertEqual(self.cars(b), [f"car:aws:aws:{ACCOUNT}/{REGION}:aws.ec2.instance:i-0d000000000000001"])


if __name__ == "__main__":
    unittest.main()
