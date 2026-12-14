"""CA5-GPT-003: retry budgets in the platform worker's 0.2 path. Offline (queue calls are recorded fakes).

The same paths against a real disposable PostgreSQL (durable attempts, the database clock, worker restarts and
stale leases) are in tests/integration/test_ca_ms05_db.py (``RetryBudgetTests``). Synthetic data only.
"""

import json
import os
import unittest
from unittest import mock

import ca_ms05_support as T
from cloud_autopsy.app import platform_worker as PW
from cloud_autopsy.app import scheduler as SCH
from cloud_autopsy.core import identity as I
from cloud_autopsy.core import protocol as P
from cloud_autopsy.core import registry as R
from cloud_autopsy.db import queue
from cloud_autopsy.worker import runtime as RT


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


class Worker:
    """Runs the real ``platform_worker._process`` and the real adapter runtime (a child process replaying a
    synthetic fixture). Only the queue and tenancy calls are recorded fakes; ``elapsed`` is the job's
    database-clock age that ``queue.job_age_ms`` reports."""

    RUNTIME = RT.AdapterRuntime(allow_unsupported_platform=os.name != "posix")

    def __init__(self, elapsed, stale=False):
        self.elapsed, self.stale, self.runs, self.queue, self.ages = elapsed, stale, [], [], 0

    def run(self, *args):
        self.runs.append(args[0])
        return self.RUNTIME.run(*args)

    def fail(self, db, job, code, retryable=True, delay_seconds=None):
        if self.stale:
            raise queue.StaleLease("synthetic stale lease")
        self.queue.append(("fail", code, retryable, delay_seconds))
        return "queued" if retryable and job.attempts < job.max_attempts else "failed"

    def complete(self, db, job, events, extra=None):
        self.queue.append(("complete", tuple(e for e, _ in events)))
        if extra is not None:
            extra(None)

    def job_age_ms(self, db, job):
        self.ages += 1
        return self.elapsed

    def process(self, claimed_job, binding, manifest, registry, entry, policy):
        with mock.patch.object(PW.tenancy, "load_binding", lambda db, t, b: binding), \
                mock.patch.object(PW.tenancy, "record_identities", lambda db, ids: len(ids)), \
                mock.patch.object(PW.queue, "fail", self.fail), mock.patch.object(PW.queue, "complete", self.complete), \
                mock.patch.object(PW.queue, "job_age_ms", self.job_age_ms):
            return PW._process(None, claimed_job, binding.tenant_id, self, registry, {manifest.digest: manifest},
                               {manifest.adapter_id: entry}, PW.Observer(), {}, {"k8s": T.PROFILE}, {}, policy)


class RetryAdmissionTests(unittest.TestCase):
    """CA-MS-05 final check: a 0.2 retry scheduled inside its duration budget but claimed after the budget
    expired (a delayed or restarted worker) must not start the adapter. Reproduced on e764bbe: the adapter ran
    and the job succeeded at a database-clock age of 75 s against a 60 s budget."""

    POLICY = SCH.RetryPolicy(max_attempts=3, max_total_ms=60_000, base_ms=1000, cap_ms=8000)

    def v2(self, w, attempts, fixture="core-inventory", types=(T.POD,)):
        job = T.job(list(types))
        c = queue.ClaimedJob(T.TENANT, T.JOB_ID, "adapter.acquire", T.BINDING_ID, job.document, attempts, 10,
                             "44444444-4444-4444-8444-444444444444")
        return w.process(c, T.binding(), T.MANIFEST, T.REGISTRY, "k8s-core-fixture-" + fixture, self.POLICY)

    def test_a_retry_inside_the_budget_runs(self):
        w = Worker(elapsed=30_000)
        s = self.v2(w, attempts=2)
        self.assertEqual((len(w.runs), s["outcome"], s["state"]), (1, "complete", "succeeded"))
        self.assertEqual(w.queue, [("complete", ("acquisition.completed",))])

    def test_a_retry_claimed_after_the_duration_budget_does_not_start_the_adapter(self):
        # Attempt 1 failed at 20 s and was requeued inside the budget; the worker was delayed or restarted and
        # claims attempt 2 at 75 s. The fixture would succeed, so running it would publish an acquisition.
        w = Worker(elapsed=75_000)
        s = self.v2(w, attempts=2)
        self.assertEqual(w.runs, [])
        self.assertEqual((s["outcome"], s["error"], s["state"], s["retryable"], s["admission"]),
                         ("failed", "retry_budget_exhausted", "failed", False, "refused"))
        self.assertEqual(w.queue, [("fail", "retry_budget_exhausted", False, None)])  # nothing published

    def test_the_admission_deadline_is_inclusive(self):
        w = Worker(elapsed=60_000)
        self.assertEqual((self.v2(w, attempts=2)["state"], len(w.runs)), ("succeeded", 1))
        w = Worker(elapsed=60_001)
        self.assertEqual((self.v2(w, attempts=2)["error"], len(w.runs)), ("retry_budget_exhausted", 0))

    def test_a_retry_beyond_the_attempt_budget_does_not_start(self):
        # Attempt 3 (the last the policy allows) crashed; its lease expired and attempt 4 is claimed.
        w = Worker(elapsed=10_000)
        s = self.v2(w, attempts=4)
        self.assertEqual((w.runs, s["error"], s["state"]), ([], "retry_budget_exhausted", "failed"))

    def test_a_first_attempt_is_not_a_retry_and_is_admitted_however_late(self):
        w = Worker(elapsed=3_600_000)
        s = self.v2(w, attempts=1)
        self.assertEqual((len(w.runs), s["state"], w.ages), (1, "succeeded", 0))

    def test_an_admitted_retry_that_fails_is_still_bounded_by_the_budget(self):
        # Admission is not a hard execution deadline: an admitted attempt runs, and its failure goes through
        # the same budget (attempt 3 is the policy's last, so the failure is final).
        w = Worker(elapsed=58_000)
        s = self.v2(w, attempts=3, fixture="api-unavailable", types=("k8s.core.service",))
        self.assertEqual((len(w.runs), s["error"], s["cause"], s["state"]),
                         (1, "retry_budget_exhausted", "acquisition_api_unavailable", "failed"))

    def test_a_stale_lease_at_admission_is_reported_and_nothing_runs(self):
        w = Worker(elapsed=75_000, stale=True)
        s = self.v2(w, attempts=2)
        self.assertEqual((w.runs, s["outcome"], s["state"]), ([], "stale", "stale"))

    def test_protocol_0_1_jobs_keep_their_behaviour(self):
        vectors = T.REPO / "src" / "cloud_autopsy" / "core" / "vectors"
        reg = R.load((vectors / "ca-resource-registry-0.1-synthetic.json").read_bytes())
        manifest = P.decode_manifest(json.loads((vectors / "synthetic-k8s-adapter-manifest.json").read_bytes()), reg)
        b = I.Binding(T.TENANT, T.BINDING_ID, "k8s", "kind-synthetic", ("c0ffee00-0000-4000-8000-000000000001",),
                      frozenset({"default", "payments"}))
        job = P.authorize_job(manifest, reg, b, T.JOB_ID, ("k8s.core.pod", "k8s.core.configMap", "k8s.core.node"),
                              ("k8s.list_pods", "k8s.list_configmaps", "k8s.list_nodes"), ("default", "payments"),
                              limits=manifest.limits)
        c = queue.ClaimedJob(T.TENANT, T.JOB_ID, "adapter.acquire", T.BINDING_ID, job.document, 7, 10,
                             "44444444-4444-4444-8444-444444444444")
        w = Worker(elapsed=3_600_000)
        s = w.process(c, b, manifest, reg, "synthetic-k8s", self.POLICY)
        self.assertEqual((len(w.runs), s["state"], w.ages), (1, "succeeded", 0))  # no admission check in 0.1


if __name__ == "__main__":
    unittest.main()
