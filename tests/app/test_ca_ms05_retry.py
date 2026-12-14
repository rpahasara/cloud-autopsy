"""CA5-GPT-003: retry budgets in the platform worker's 0.2 path. Offline (queue calls are recorded fakes).

The same paths against a real disposable PostgreSQL (durable attempts, the database clock, worker restarts and
stale leases) are in tests/integration/test_ca_ms05_db.py (``RetryBudgetTests``). Synthetic data only.
"""

import unittest
from unittest import mock

import ca_ms05_support as T
from cloud_autopsy.app import platform_worker as PW
from cloud_autopsy.app import scheduler as SCH
from cloud_autopsy.db import queue


def claimed(attempts, max_attempts=10):
    return queue.ClaimedJob(T.TENANT, T.JOB_ID, "adapter.acquire", T.BINDING_ID, {}, attempts, max_attempts,
                            "44444444-4444-4444-8444-444444444444")


class Recorder:
    """Stands in for ``queue.fail`` and ``queue.job_age_ms``; ``elapsed`` is the database-clock age."""

    def __init__(self, elapsed=0, stale=False):
        self.elapsed, self.stale, self.calls = elapsed, stale, []

    def fail(self, db, job, code, retryable=True, delay_seconds=None, base_delay_seconds=1):
        if queue.ERROR_CODES[code] != (queue.RETRYABLE if retryable else queue.FINAL):
            raise queue.QueueError("class mismatch")  # the real fail() refuses this too
        if self.stale:
            raise queue.StaleLease("synthetic stale lease")
        self.calls.append((code, retryable, delay_seconds))
        return "queued" if retryable and job.attempts < job.max_attempts else "failed"

    def job_age_ms(self, db, job):
        return self.elapsed


def run(rec, job, error, policy, retry_after_ms=0):
    with mock.patch.object(PW.queue, "fail", rec.fail), mock.patch.object(PW.queue, "job_age_ms", rec.job_age_ms):
        return PW._retry_v2(None, job, error, policy, retry_after_ms=retry_after_ms)


def result(*reasons):
    return type("R", (), {"gaps": tuple((T.POD, "team-a", r) for r in reasons)})()


class RetryBudgetTests(unittest.TestCase):
    POLICY = SCH.RetryPolicy(max_attempts=4, max_total_ms=60_000, base_ms=1000, cap_ms=8000)

    def test_repeated_throttling_ends_at_the_attempt_budget(self):
        rec = Recorder()
        states = []
        for attempt in range(1, 6):
            rec.elapsed = attempt * 6_000
            states.append(run(rec, claimed(attempt), "acquisition_throttled", self.POLICY, retry_after_ms=5_000))
        self.assertEqual(states[:3], [("queued", "acquisition_throttled")] * 3)
        self.assertEqual(states[3], ("failed", "retry_budget_exhausted"))
        self.assertTrue(all(d >= 5 for _c, _r, d in rec.calls[:3]))  # never earlier than Retry-After

    def test_retry_after_beyond_the_remaining_duration_is_final(self):
        rec = Recorder(elapsed=50_000)  # 10 s of the 60 s budget left; the server asks for 30 s
        self.assertEqual(run(rec, claimed(1), "acquisition_throttled", self.POLICY, retry_after_ms=30_000),
                         ("failed", "retry_budget_exhausted"))
        self.assertEqual(rec.calls, [("retry_budget_exhausted", False, None)])

    def test_persistent_transport_failure_ends_at_the_duration_budget(self):
        rec = Recorder()
        out = []
        for attempt, elapsed in ((1, 0), (2, 20_000), (3, 61_000)):
            rec.elapsed = elapsed
            out.append(run(rec, claimed(attempt), "acquisition_api_unavailable", self.POLICY)[1])
        self.assertEqual(out, ["acquisition_api_unavailable", "acquisition_api_unavailable", "retry_budget_exhausted"])

    def test_decision_depends_only_on_durable_state(self):
        # A restarted worker sees the same attempts and database-clock age, so it decides the same way,
        # including the same jittered delay (seeded by job ID and attempt, not by process state).
        a, b = Recorder(elapsed=12_000), Recorder(elapsed=12_000)
        self.assertEqual(run(a, claimed(2), "acquisition_api_unavailable", self.POLICY),
                         run(b, claimed(2), "acquisition_api_unavailable", self.POLICY))
        self.assertEqual(a.calls, b.calls)

    def test_queue_max_attempts_still_bounds_the_job(self):
        rec = Recorder()
        self.assertEqual(run(rec, claimed(3, max_attempts=3), "acquisition_api_unavailable", self.POLICY),
                         ("failed", "acquisition_api_unavailable"))

    def test_stale_lease_is_reported_not_overwritten(self):
        rec = Recorder(stale=True)
        self.assertEqual(run(rec, claimed(1), "acquisition_api_unavailable", self.POLICY)[0], "stale")
        self.assertEqual(run(rec, claimed(9), "acquisition_api_unavailable", self.POLICY)[0], "stale")


class FailureClassTests(unittest.TestCase):
    def test_authorization_and_unsupported_types_are_final_in_0_2(self):
        cases = {("permission_denied",): "acquisition_not_authorized",
                 ("resource_type_unsupported",): "acquisition_resource_type_unsupported",
                 ("permission_denied", "resource_type_unsupported"): "acquisition_failed_final"}
        for reasons, code in cases.items():
            self.assertEqual(PW._failed_acquisition_code_v2(result(*reasons)), code)
            self.assertEqual(queue.ERROR_CODES[code], queue.FINAL)

    def test_retryable_reasons_keep_their_class(self):
        for reasons, code in ((("throttled",), "acquisition_throttled"),
                              (("api_unavailable",), "acquisition_api_unavailable"),
                              (("permission_denied", "throttled"), "acquisition_failed_mixed")):
            self.assertEqual(PW._failed_acquisition_code_v2(result(*reasons)), code)
            self.assertEqual(queue.ERROR_CODES[code], queue.RETRYABLE)

    def test_0_1_classes_are_unchanged(self):
        self.assertEqual(PW._failed_acquisition_code(result("permission_denied")), "acquisition_permission_denied")
        self.assertEqual(queue.ERROR_CODES["acquisition_permission_denied"], queue.RETRYABLE)


if __name__ == "__main__":
    unittest.main()
