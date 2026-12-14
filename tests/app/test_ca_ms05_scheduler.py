"""CA-MS-05 P7 (ING-019): scheduling, throttling, backoff, backpressure and fairness. Offline, deterministic.

Every clock is a fake millisecond clock and every random source a seeded ``random.Random``; the PostgreSQL
side (enqueue, duplicate suppression, delays, leases, crashes and concurrency) is in
tests/integration/test_ca_ms05_db.py.
"""

import random
import unittest

import ca_ms05_support as T
from cloud_autopsy.app import scheduler as SCH

TA, TB, TC = ("aaaaaaaa-0000-4000-8000-00000000000a", "bbbbbbbb-0000-4000-8000-00000000000b",
              "cccccccc-0000-4000-8000-00000000000c")


class Clock:
    def __init__(self, now=0):
        self.now = now

    def __call__(self):
        return self.now


def plan(tenant, binding, interval=60_000, jitter=0, groups=None):
    groups = groups or (SCH.Group("workloads", (T.DEP, T.RS, T.POD), interval, jitter),
                        SCH.Group("network", (T.SVC, T.ING), interval, jitter))
    return SCH.ScanPlan(tenant, binding, ("team-a",), groups)


class TokenBucketAndBackoffTests(unittest.TestCase):
    def test_token_bucket(self):
        c = Clock()
        b = SCH.TokenBucket(2.0, 3, c)
        self.assertEqual([b.take() for _ in range(4)], [True, True, True, False])
        self.assertEqual(b.wait_ms(), 500)
        c.now += 500
        self.assertTrue(b.take())
        c.now += 10_000
        self.assertEqual(sum(b.take() for _ in range(10)), 3)  # burst-bounded refill
        with self.assertRaises(ValueError):
            SCH.TokenBucket(0, 1, c)

    def test_full_jitter_backoff_is_bounded_and_seeded(self):
        r1, r2 = random.Random(7), random.Random(7)
        a = [SCH.backoff_ms(n, r1, 1000, 30_000) for n in range(1, 12)]
        self.assertEqual(a, [SCH.backoff_ms(n, r2, 1000, 30_000) for n in range(1, 12)])
        for n, v in enumerate(a, 1):
            self.assertLessEqual(v, min(30_000, 1000 * 2 ** (n - 1)))
            self.assertGreaterEqual(v, 0)
        self.assertGreater(len(set(a)), 3)  # jittered, not a fixed ladder
        with self.assertRaises(ValueError):
            SCH.backoff_ms(0, r1)

    def test_retry_after(self):
        self.assertEqual(SCH.retry_after_ms("5"), 5000)
        self.assertEqual(SCH.retry_after_ms(7), 7000)
        self.assertEqual(SCH.retry_after_ms("999999"), SCH.MAX_RETRY_AFTER_MS)
        for v in ("Wed, 21 Oct 2026 07:28:00 GMT", "-1", "1.5", "", None, True, -3, "٣"):
            self.assertIsNone(SCH.retry_after_ms(v), v)

    def test_retry_policy_attempts_duration_and_server_delay(self):
        p = SCH.RetryPolicy(max_attempts=4, max_total_ms=60_000, base_ms=1000, cap_ms=8000)
        rng = random.Random(1)
        self.assertEqual(p.decide(4, 0, 0, rng), ("final", "retry_budget_exhausted"))
        d, v = p.decide(1, 0, 0, rng, retry_after="20")
        self.assertEqual(d, "retry")
        self.assertGreaterEqual(v, 20_000)  # never earlier than the server asked
        self.assertEqual(p.decide(2, 0, 50_000, rng, retry_after="30"), ("final", "retry_budget_exhausted"))
        self.assertEqual(p.decide(1, 0, 70_000, rng), ("final", "retry_budget_exhausted"))
        self.assertIsNone(SCH.retry_delay_seconds(p, 4, 0, 0, rng))
        self.assertEqual(SCH.retry_delay_seconds(p, 1, 0, 0, random.Random(1), retry_after="9"), 9)


class PlanTests(unittest.TestCase):
    def test_group_bounds(self):
        for kwargs in ({"interval_ms": 59_999}, {"interval_ms": SCH.MAX_INTERVAL_MS + 1},
                       {"interval_ms": 60_000, "jitter_ms": 12_001}, {"interval_ms": 60_000, "name": "Bad Name"}):
            with self.subTest(kwargs=kwargs):
                args = {"name": "g", "resource_types": (T.POD,), **kwargs}
                with self.assertRaises(ValueError):
                    SCH.Group(**args)
        with self.assertRaises(ValueError):
            SCH.Group("g", (), 60_000)

    def test_restarted_scheduler_derives_the_same_job_ids(self):
        # The queue refuses a reused idempotency key with a different payload, so a re-planned slot must
        # rebuild the identical job: its job ID is derived from tenant, binding and key, never random.
        def ids(seed):
            s = SCH.Scheduler(Clock(1_000_000), seed=seed)
            s.add_plan(plan(TA, "b1"))
            return {r.idempotency_key: SCH.request_job_id(r) for r in s.plan_round() + s.plan_round()}
        first, restarted = ids(3), ids(99)
        self.assertEqual(first, restarted)
        self.assertEqual(len(set(first.values())), 2)
        other = SCH.Scheduler(Clock(1_000_000))
        other.add_plan(plan(TB, "b1"))
        self.assertTrue(set(first.values()).isdisjoint(SCH.request_job_id(r) for r in other.plan_round()))

    def test_full_scans_follow_slots_with_stable_idempotency_keys(self):
        c = Clock(1_000_000)
        s = SCH.Scheduler(c, seed=3)
        s.add_plan(plan(TA, "b1"))
        first = s.plan_round()
        self.assertEqual([r.group for r in first], ["network"])  # one per tenant per round (burst 1)
        second = s.plan_round()
        self.assertEqual([r.group for r in second], ["workloads"])
        self.assertEqual(s.plan_round(), [])  # nothing due until the next slot
        keys = {r.idempotency_key for r in first + second}
        self.assertEqual(keys, {"scan:b1:network:16", "scan:b1:workloads:16"})
        c.now += 60_000
        again = s.plan_round() + s.plan_round()
        self.assertEqual({r.idempotency_key for r in again}, {"scan:b1:network:17", "scan:b1:workloads:17"})

    def test_replanning_after_a_crash_repeats_the_same_keys(self):
        keys = []
        for _ in range(2):  # two scheduler instances (a restart) with the same clock and seed
            s = SCH.Scheduler(Clock(1_000_000), seed=9)
            s.add_plan(plan(TA, "b1"))
            keys.append([r.idempotency_key for r in s.plan_round() + s.plan_round()])
        self.assertEqual(keys[0], keys[1])

    def test_jitter_spreads_and_stays_bounded(self):
        c = Clock(0)
        s = SCH.Scheduler(c, seed=5)
        for n in range(20):
            s.add_plan(plan(TA, f"b{n}", interval=600_000, jitter=60_000,
                            groups=(SCH.Group("all", (T.POD,), 600_000, 60_000),)))
        dues = [v for (_b, _g), v in s.next_due.items()]
        self.assertTrue(all(0 <= d <= 60_000 for d in dues))
        self.assertGreater(len(set(dues)), 10)

    def test_targeted_requests_are_coalesced_and_bounded_to_the_plan(self):
        c = Clock(10_000)
        s = SCH.Scheduler(c)
        s.add_plan(plan(TA, "b1"))
        r1 = s.request_targeted("b1", [T.POD], ["team-a"])
        r2 = s.request_targeted("b1", [T.POD, T.POD], ["team-a"])
        self.assertIs(r1, r2)
        self.assertEqual(s.counters.coalesced, 1)
        with self.assertRaises(ValueError):
            s.request_targeted("b1", [T.POD], ["kube-system"])
        out = s.plan_round()
        self.assertEqual(out[0].kind, "targeted")  # targeted first within a tenant
        self.assertRegex(out[0].idempotency_key, r"^tgt:b1:[0-9a-f]{24}:0$")
        c.now += SCH.COALESCE_WINDOW_MS
        self.assertIsNot(s.request_targeted("b1", [T.POD], ["team-a"]), r1)


class FairnessAndBackpressureTests(unittest.TestCase):
    def test_no_tenant_starves_under_a_large_backlog(self):
        c = Clock(1_000_000)
        s = SCH.Scheduler(c, seed=1, per_tenant_burst=1)
        for n in range(50):  # tenant A: 50 bindings, all due
            s.add_plan(plan(TA, f"a{n}", groups=(SCH.Group("all", (T.POD,), 60_000),)))
        s.add_plan(plan(TB, "b0", groups=(SCH.Group("all", (T.POD,), 60_000),)))
        s.add_plan(plan(TC, "c0", groups=(SCH.Group("all", (T.POD,), 60_000),)))
        first = s.plan_round()
        self.assertEqual(sorted(r.tenant_id for r in first), sorted([TA, TB, TC]))
        served = {TA: 0, TB: 0, TC: 0}
        for r in first:
            served[r.tenant_id] += 1
        for _ in range(60):
            for r in s.plan_round():
                served[r.tenant_id] += 1
        self.assertEqual(served, {TA: 50, TB: 1, TC: 1})

    def test_round_robin_start_rotates(self):
        c = Clock(1_000_000)
        s = SCH.Scheduler(c, per_tenant_burst=1)
        for t in (TA, TB):
            for n in range(5):
                s.add_plan(plan(t, f"{t[:1]}{n}", groups=(SCH.Group("all", (T.POD,), 60_000),)))
        orders = [[r.tenant_id for r in s.plan_round()] for _ in range(4)]
        self.assertEqual(orders[0], [TA, TB])
        self.assertEqual(orders[1], [TB, TA])

    def test_backpressure_defers_scans_with_hysteresis_and_never_drops(self):
        c = Clock(1_000_000)
        s = SCH.Scheduler(c, high_watermark=10, low_watermark=4, max_job_age_s=600)
        s.add_plan(plan(TA, "b1", groups=(SCH.Group("all", (T.POD,), 60_000),)))
        stats = lambda q, age=0.0: {"depth": {"queued": q, "leased": 0, "succeeded": 0, "failed": 0},  # noqa: E731
                                    "oldest_job_age_seconds": age, "expired_leases": 0}
        self.assertTrue(s.observe(TA, stats(10)))
        self.assertEqual(s.plan_round(), [])
        self.assertEqual(s.counters.deferred_backpressure, 1)
        self.assertTrue(s.observe(TA, stats(6)))   # still above the low watermark: stays on
        self.assertEqual(s.plan_round(), [])
        self.assertFalse(s.observe(TA, stats(4)))
        [req] = s.plan_round()  # the deferred scan is emitted, with its original slot
        self.assertEqual(req.idempotency_key, "scan:b1:all:16")
        self.assertTrue(s.observe(TA, stats(0, age=601.0)))  # an old job also signals pressure

    def test_targeted_requests_bypass_scan_deferral_but_are_coalesced(self):
        c = Clock(1_000_000)
        s = SCH.Scheduler(c, high_watermark=1, low_watermark=0)
        s.add_plan(plan(TA, "b1", groups=(SCH.Group("all", (T.POD,), 60_000),)))
        s.observe(TA, {"depth": {"queued": 5, "leased": 0, "succeeded": 0, "failed": 0},
                       "oldest_job_age_seconds": 0.0, "expired_leases": 0})
        s.request_targeted("b1", [T.POD], ["team-a"])
        out = s.plan_round()
        self.assertEqual([r.kind for r in out], ["targeted"])

    def test_per_binding_token_bucket_throttles(self):
        c = Clock(1_000_000)
        s = SCH.Scheduler(c, per_tenant_burst=5)
        s.add_plan(plan(TA, "b1"), bucket=SCH.TokenBucket(0.001, 1, c))
        out = s.plan_round()
        self.assertEqual(len(out), 1)
        self.assertEqual(s.counters.throttled, 1)

    def test_fair_worker_concurrency(self):
        w = SCH.FairWorker([TA, TB, TC], per_tenant_limit=1, global_limit=2)
        first = w.next_tenants()
        self.assertEqual(first, [TA, TB])
        for t in first:
            w.started(t)
        self.assertEqual(w.next_tenants(), [])  # global limit reached
        w.finished(TA)
        self.assertEqual(w.next_tenants(), [TC])
        with self.assertRaises(ValueError):
            SCH.FairWorker([TA], per_tenant_limit=0)


if __name__ == "__main__":
    unittest.main()
