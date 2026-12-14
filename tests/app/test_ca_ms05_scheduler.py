"""CA-MS-05 P7 (ING-019): scheduling, throttling, backoff, backpressure and fairness. Offline, deterministic.

Every clock is a fake millisecond clock and every random source a seeded ``random.Random``; the PostgreSQL
side (enqueue, duplicate suppression, delays, leases, crashes and concurrency) is in
tests/integration/test_ca_ms05_db.py.
"""

import random
import unittest
from unittest import mock

import ca_ms05_support as T
from cloud_autopsy.app import scheduler as SCH

def stats(queued, age=0.0):
    return {"depth": {"queued": queued, "leased": 0, "succeeded": 0, "failed": 0},
            "oldest_job_age_seconds": age, "expired_leases": 0}


TA, TB, TC = ("aaaaaaaa-0000-4000-8000-00000000000a", "bbbbbbbb-0000-4000-8000-00000000000b",
              "cccccccc-0000-4000-8000-00000000000c")


class Clock:
    def __init__(self, now=0):
        self.now = now

    def __call__(self):
        return self.now


def emit(s):
    """Plan one round and acknowledge every request (as ``dispatch`` does after a successful enqueue)."""
    out = s.plan_round()
    for r in out:
        s.acknowledge(r)
    return out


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
            return {r.idempotency_key: SCH.request_job_id(r) for r in emit(s) + emit(s)}
        first, restarted = ids(3), ids(99)
        self.assertEqual(first, restarted)
        self.assertEqual(len(set(first.values())), 2)
        other = SCH.Scheduler(Clock(1_000_000))
        other.add_plan(plan(TB, "b1"))
        self.assertTrue(set(first.values()).isdisjoint(SCH.request_job_id(r) for r in emit(other)))

    def test_full_scans_follow_slots_with_stable_idempotency_keys(self):
        c = Clock(1_000_000)
        s = SCH.Scheduler(c, seed=3)
        s.add_plan(plan(TA, "b1"))
        first = emit(s)
        self.assertEqual([r.group for r in first], ["network"])  # one per tenant per round (burst 1)
        second = emit(s)
        self.assertEqual([r.group for r in second], ["workloads"])
        self.assertEqual(emit(s), [])  # nothing due until the next slot
        keys = {r.idempotency_key for r in first + second}
        self.assertEqual(keys, {"scan:b1:network:16", "scan:b1:workloads:16"})
        c.now += 60_000
        again = emit(s) + emit(s)
        self.assertEqual({r.idempotency_key for r in again}, {"scan:b1:network:17", "scan:b1:workloads:17"})

    def test_replanning_after_a_crash_repeats_the_same_keys(self):
        keys = []
        for _ in range(2):  # two scheduler instances (a restart) with the same clock and seed
            s = SCH.Scheduler(Clock(1_000_000), seed=9)
            s.add_plan(plan(TA, "b1"))
            keys.append([r.idempotency_key for r in emit(s) + emit(s)])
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
        d1 = s.request_targeted("b1", [T.POD], ["team-a"])
        d2 = s.request_targeted("b1", [T.POD, T.POD], ["team-a"])
        self.assertEqual((d1.status, d2.status), ("pending", "coalesced"))
        r1 = d1.request
        self.assertIs(r1, d2.request)
        self.assertEqual(s.counters.coalesced, 1)
        with self.assertRaises(ValueError):
            s.request_targeted("b1", [T.POD], ["kube-system"])
        out = emit(s)
        self.assertEqual(out[0].kind, "targeted")  # a tenant's first request: targeted before scans
        self.assertRegex(out[0].idempotency_key, r"^tgt:b1:[0-9a-f]{24}:0$")
        c.now += SCH.COALESCE_WINDOW_MS
        self.assertIsNot(s.request_targeted("b1", [T.POD], ["team-a"]).request, r1)


class FairnessAndBackpressureTests(unittest.TestCase):
    def test_no_tenant_starves_under_a_large_backlog(self):
        c = Clock(1_000_000)
        s = SCH.Scheduler(c, seed=1, per_tenant_burst=1)
        for n in range(50):  # tenant A: 50 bindings, all due
            s.add_plan(plan(TA, f"a{n}", groups=(SCH.Group("all", (T.POD,), 60_000),)))
        s.add_plan(plan(TB, "b0", groups=(SCH.Group("all", (T.POD,), 60_000),)))
        s.add_plan(plan(TC, "c0", groups=(SCH.Group("all", (T.POD,), 60_000),)))
        first = emit(s)
        self.assertEqual(sorted(r.tenant_id for r in first), sorted([TA, TB, TC]))
        served = {TA: 0, TB: 0, TC: 0}
        for r in first:
            served[r.tenant_id] += 1
        for _ in range(60):
            for r in emit(s):
                served[r.tenant_id] += 1
        self.assertEqual(served, {TA: 50, TB: 1, TC: 1})

    def test_round_robin_start_rotates(self):
        c = Clock(1_000_000)
        s = SCH.Scheduler(c, per_tenant_burst=1)
        for t in (TA, TB):
            for n in range(5):
                s.add_plan(plan(t, f"{t[:1]}{n}", groups=(SCH.Group("all", (T.POD,), 60_000),)))
        orders = [[r.tenant_id for r in emit(s)] for _ in range(4)]
        self.assertEqual(orders[0], [TA, TB])
        self.assertEqual(orders[1], [TB, TA])

    def test_backpressure_defers_scans_with_hysteresis_and_never_drops(self):
        c = Clock(1_000_000)
        s = SCH.Scheduler(c, high_watermark=10, low_watermark=4, max_job_age_s=600)
        s.add_plan(plan(TA, "b1", groups=(SCH.Group("all", (T.POD,), 60_000),)))
        stats = lambda q, age=0.0: {"depth": {"queued": q, "leased": 0, "succeeded": 0, "failed": 0},  # noqa: E731
                                    "oldest_job_age_seconds": age, "expired_leases": 0}
        self.assertTrue(s.observe(TA, stats(10)))
        self.assertEqual(emit(s), [])
        self.assertEqual(s.counters.deferred_backpressure, 1)
        self.assertTrue(s.observe(TA, stats(6)))   # still above the low watermark: stays on
        self.assertEqual(emit(s), [])
        self.assertFalse(s.observe(TA, stats(4)))
        [req] = emit(s)  # the deferred scan is emitted, with its original slot
        self.assertEqual(req.idempotency_key, "scan:b1:all:16")
        self.assertTrue(s.observe(TA, stats(0, age=601.0)))  # an old job also signals pressure

    def test_targeted_requests_are_held_under_backpressure_not_dropped(self):
        # CA5-GPT-002: on the reviewed head (c5de77b) targeted requests bypassed tenant pressure entirely.
        c = Clock(1_000_000)
        s = SCH.Scheduler(c, high_watermark=1, low_watermark=0)
        s.add_plan(plan(TA, "b1", groups=(SCH.Group("all", (T.POD,), 60_000),)))
        s.observe(TA, stats(5))
        self.assertEqual(s.request_targeted("b1", [T.POD], ["team-a"]).status, "pending")
        self.assertEqual(emit(s), [])
        self.assertEqual(s.counters.deferred_backpressure, 2)  # the scan and the targeted request wait
        self.assertEqual(len(s.targeted), 1)                      # still pending
        s.observe(TA, stats(0))
        self.assertEqual(sorted(r.kind for r in emit(s) + emit(s)), ["full_scan", "targeted"])
        self.assertEqual(s.targeted, {})

    def test_per_binding_token_bucket_throttles(self):
        c = Clock(1_000_000)
        s = SCH.Scheduler(c, per_tenant_burst=5)
        s.add_plan(plan(TA, "b1"), bucket=SCH.TokenBucket(0.001, 1, c))
        out = emit(s)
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


class FakeQueue:
    """``queue.enqueue`` semantics without PostgreSQL: idempotent per key, a reused key with another payload is
    refused; ``fail_on`` keys raise a synthetic database error. The PostgreSQL versions are in
    tests/integration/test_ca_ms05_db.py."""

    def __init__(self, fail_on=()):
        self.jobs, self.fail_on, self.calls = {}, set(fail_on), []

    def enqueue(self, db, tenant_id, binding_id, job_type, key, payload, max_attempts=5):
        self.calls.append(key)
        if key in self.fail_on:
            raise OSError("synthetic database failure")
        if key in self.jobs:
            if self.jobs[key][1] != payload:
                raise SCH.queue.QueueError("idempotency key reused with a different request (payload differs)")
            return self.jobs[key][0], False
        self.jobs[key] = (payload["job_id"], payload)
        return payload["job_id"], True

    def stats(self, db, tenant_id):
        return stats(0)


class Doc:
    def __init__(self, req, job_id):
        self.document = {"job_id": job_id, "key": req.idempotency_key, "types": list(req.resource_types)}


def make(req, job_id):
    return Doc(req, job_id)


class EnqueueCorrectnessTests(unittest.TestCase):
    """CA5-GPT-001: pending work is removed only after a durable enqueue (or an identical existing job)."""

    def dispatch(self, s, fq, make_job=make):
        with mock.patch.object(SCH.queue, "enqueue", fq.enqueue), mock.patch.object(SCH.queue, "stats", fq.stats):
            return SCH.dispatch(None, s, make_job)

    def test_job_construction_failure_keeps_the_scan_due(self):
        # Reviewed head: the slot-16 scan's due time advanced before make_job ran, so the scan was skipped.
        c = Clock(1_000_000)
        s = SCH.Scheduler(c)
        s.add_plan(plan(TA, "b1", groups=(SCH.Group("all", (T.POD,), 60_000),)))

        def broken(req, job_id):
            raise RuntimeError("synthetic job construction failure")
        fq = FakeQueue()
        self.assertEqual(self.dispatch(s, fq, broken), [])
        self.assertEqual(fq.calls, [])
        self.assertEqual(s.failures, {"scan:b1:all:16": (1, "RuntimeError")})
        self.assertEqual((s.counters.enqueue_failed, s.counters.emitted), (1, 0))
        [(req, _job, created)] = self.dispatch(s, fq)  # the same slot, next round
        self.assertEqual((req.idempotency_key, created), ("scan:b1:all:16", True))
        self.assertEqual(s.failures, {})

    def test_enqueue_failure_midway_keeps_the_rest_pending(self):
        # Reviewed head: the targeted request was popped and the scan advanced although enqueue raised.
        c = Clock(1_000_000)
        s = SCH.Scheduler(c, per_tenant_burst=5)
        s.add_plan(plan(TA, "b1", groups=(SCH.Group("all", (T.POD,), 60_000),)))
        tgt = s.request_targeted("b1", [T.SVC], ["team-a"]).request
        fq = FakeQueue(fail_on={"scan:b1:all:16"})
        out = self.dispatch(s, fq)
        self.assertEqual([r.idempotency_key for r, _j, _c in out], [tgt.idempotency_key])
        self.assertEqual(fq.calls, [tgt.idempotency_key, "scan:b1:all:16"])
        self.assertEqual(s.targeted, {})                        # enqueued: removed
        self.assertEqual(s.slot[("b1", "all")], 16)              # failed: still slot 16, still due
        fq.fail_on.clear()
        [(req, _j, created)] = self.dispatch(s, fq)
        self.assertEqual((req.idempotency_key, created), ("scan:b1:all:16", True))
        self.assertEqual(s.slot[("b1", "all")], 17)

    def test_interruption_after_enqueue_before_acknowledgement(self):
        # The job is durable but the scheduler never learned it (crash between enqueue and acknowledge).
        fq = FakeQueue()
        s1 = SCH.Scheduler(Clock(1_000_000), seed=1)
        s1.add_plan(plan(TA, "b1", groups=(SCH.Group("all", (T.POD,), 60_000),)))
        [req] = s1.plan_round()
        fq.enqueue(None, req.tenant_id, req.binding_id, "adapter.acquire", req.idempotency_key,
                   make(req, SCH.request_job_id(req)).document)
        # same process, acknowledgement lost: re-planned with the same key and job; the queue returns it
        [(again, job_id, created)] = self.dispatch(s1, fq)
        self.assertEqual((again.idempotency_key, job_id, created), (req.idempotency_key, SCH.request_job_id(req), False))
        # a restarted process (new seed) in the same interval: the same key and job, again not duplicated
        s2 = SCH.Scheduler(Clock(1_010_000), seed=77)
        s2.add_plan(plan(TA, "b1", groups=(SCH.Group("all", (T.POD,), 60_000),)))
        [(r2, j2, c2)] = self.dispatch(s2, fq)
        self.assertEqual((r2.idempotency_key, j2, c2), (req.idempotency_key, job_id, False))
        self.assertEqual(len(fq.jobs), 1)

    def test_stale_acknowledgement_does_not_skip_a_slot(self):
        s = SCH.Scheduler(Clock(1_000_000))
        s.add_plan(plan(TA, "b1", groups=(SCH.Group("all", (T.POD,), 60_000),)))
        [req] = s.plan_round()
        s.acknowledge(req)
        s.acknowledge(req)  # a repeated acknowledgement of slot 16
        self.assertEqual(s.slot[("b1", "all")], 17)

    def test_negative_jitter_never_reuses_the_previous_slot_key(self):
        # Reviewed head: the slot was derived from the jittered due time, so a negative jitter re-planned the
        # previous slot's key (a duplicate the queue suppressed) and the next scan ran only after the boundary.
        c = Clock(60_000 * 16)
        s = SCH.Scheduler(c, seed=4)
        s.add_plan(plan(TA, "b1", groups=(SCH.Group("all", (T.POD,), 60_000, 12_000),)))
        keys = []
        for _ in range(200):
            keys += [r.idempotency_key for r in emit(s)]
            c.now += 3_000
        self.assertEqual(len(keys), len(set(keys)))  # every emitted key names a new slot
        self.assertEqual(keys[:3], ["scan:b1:all:16", "scan:b1:all:17", "scan:b1:all:18"])

    def test_missed_slots_are_covered_by_one_scan(self):
        c = Clock(1_000_000)
        s = SCH.Scheduler(c)
        s.add_plan(plan(TA, "b1", groups=(SCH.Group("all", (T.POD,), 60_000),)))
        s.observe(TA, stats(500))
        c.now += 10 * 60_000                  # ten intervals under backpressure
        self.assertEqual(emit(s), [])
        s.observe(TA, stats(0))
        self.assertEqual([r.idempotency_key for r in emit(s)], ["scan:b1:all:16"])  # deferred, not dropped
        self.assertEqual(emit(s), [])  # that late scan also covers the slot it ran in (26); 17..25 not replayed
        c.now = 27 * 60_000
        self.assertEqual([r.idempotency_key for r in emit(s)], ["scan:b1:all:27"])


class TargetedBackpressureTests(unittest.TestCase):
    """CA5-GPT-002: targeted capacity, backpressure and fairness. In-process limits only (one scheduler)."""

    def test_capacity_rejects_explicitly_and_never_drops_accepted_work(self):
        c = Clock(1_000_000)
        s = SCH.Scheduler(c, max_targeted_per_tenant=2, max_pending=3)
        s.add_plan(plan(TA, "a1"))
        s.add_plan(plan(TB, "b1"))
        decisions = [s.request_targeted("a1", [t], ["team-a"]) for t in (T.POD, T.SVC, T.DEP)]
        self.assertEqual([d.status for d in decisions], ["pending", "pending", "rejected"])
        self.assertEqual((decisions[2].reason, decisions[2].request), ("targeted_capacity", None))
        self.assertEqual(decisions[2].retry_after_ms, SCH.COALESCE_WINDOW_MS - 1_000_000 % SCH.COALESCE_WINDOW_MS)
        self.assertEqual(s.request_targeted("b1", [T.POD], ["team-a"]).status, "pending")  # TB has room
        self.assertEqual(s.request_targeted("b1", [T.SVC], ["team-a"]).status, "rejected")  # process full
        self.assertEqual(s.counters.rejected_targeted, 2)
        accepted = {d.request.idempotency_key for d in decisions[:2]}
        self.assertTrue(accepted <= set(s.targeted))  # accepted work stays pending until enqueued
        for _ in range(4):
            emit(s)
        self.assertEqual(s.targeted, {})
        self.assertEqual(s.request_targeted("a1", [T.DEP], ["team-a"]).status, "pending")  # room again

    def test_sustained_targeted_load_does_not_starve_full_scans(self):
        c = Clock(1_000_000)
        s = SCH.Scheduler(c, per_tenant_burst=1)
        groups = tuple(SCH.Group(f"g{n}", (T.POD,), 600_000) for n in range(4))
        s.add_plan(plan(TA, "a1", groups=groups))
        kinds = []
        for n in range(8):
            s.request_targeted("a1", [T.SVC if n % 2 else T.DEP], ["team-a"])
            c.now += SCH.COALESCE_WINDOW_MS  # a new window: never coalesced
            kinds += [r.kind for r in emit(s)]
        self.assertEqual(kinds[:8], ["targeted", "full_scan"] * 4)  # alternation under sustained demand
        self.assertEqual(kinds.count("full_scan"), 4)

    def test_queue_saturation_and_recovery_below_the_low_watermark(self):
        c = Clock(1_000_000)
        s = SCH.Scheduler(c, high_watermark=10, low_watermark=3, per_tenant_burst=10)
        s.add_plan(plan(TA, "a1"))
        for t in (T.POD, T.SVC):
            s.request_targeted("a1", [t], ["team-a"])
        for depth, expect_on in ((12, True), (8, True), (4, True), (3, False)):
            self.assertEqual(s.observe(TA, stats(depth)), expect_on, depth)
            out = emit(s)
            self.assertEqual(out == [], expect_on)
        self.assertEqual(s.targeted, {})
        self.assertEqual(s.counters.deferred_backpressure, 3 * 4)  # 2 scans + 2 targeted, three rounds

    def test_pressure_on_one_tenant_does_not_hold_another(self):
        c = Clock(1_000_000)
        s = SCH.Scheduler(c, high_watermark=5, low_watermark=1)
        s.add_plan(plan(TA, "a1"))
        s.add_plan(plan(TB, "b1"))
        s.request_targeted("a1", [T.POD], ["team-a"])
        s.request_targeted("b1", [T.POD], ["team-a"])
        s.observe(TA, stats(50))
        s.observe(TB, stats(0))
        served = [r.tenant_id for _ in range(3) for r in emit(s)]
        self.assertEqual(set(served), {TB})
        self.assertEqual(len(served), 3)  # all three of TB's requests; TA's three stay pending/due

    def test_token_bucket_exhaustion_keeps_work_pending_and_refunds_failed_enqueues(self):
        c = Clock(1_000_000)
        s = SCH.Scheduler(c, per_tenant_burst=5)
        bucket = SCH.TokenBucket(0.5, 1, c)  # one request per two seconds
        s.add_plan(plan(TA, "a1"), bucket=bucket)
        s.request_targeted("a1", [T.POD], ["team-a"])
        self.assertEqual(len(emit(s)), 1)
        self.assertEqual(s.counters.throttled, 1)
        self.assertEqual((len(s.targeted), sum(1 for k in s.next_due if s.next_due[k] <= c.now)), (0, 2))
        c.now += 2_000
        [req] = s.plan_round()
        s.release(req, "OSError")  # not enqueued: the token comes back
        self.assertEqual(bucket.tokens, 1.0)
        self.assertEqual(len(s.plan_round()), 1)


if __name__ == "__main__":
    unittest.main()
