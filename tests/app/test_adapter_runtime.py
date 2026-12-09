"""CA-MS-03 ING-003: adapter runtime foundation with synthetic adapter processes only.

These tests exercise the controls the runtime implements (fixed entry points, bounded I/O, timeouts,
termination, environment and working-directory control, typed failures). They do not, and cannot, show
sandboxing: process separation is not a security boundary (see worker/runtime.py).
"""

import json
import os
import shutil
import sys
import threading
import time
import unittest
from unittest import mock
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
if str(REPO / "src") not in sys.path:
    sys.path.insert(0, str(REPO / "src"))

from cloud_autopsy.core import errors as E  # noqa: E402
from cloud_autopsy.core import identity as I  # noqa: E402
from cloud_autopsy.core import protocol as P  # noqa: E402
from cloud_autopsy.core import registry as R  # noqa: E402
from cloud_autopsy.worker import runtime as RT  # noqa: E402

VECTORS = REPO / "src" / "cloud_autopsy" / "core" / "vectors"
# The runtime supports POSIX only; these tests also run on a Windows development machine, by explicit opt-in.
DEV = {"allow_unsupported_platform": True}
TENANT = "11111111-1111-4111-8111-111111111111"
JOB_ID = "0b000000-0000-4000-8000-0000000000aa"


class RuntimeCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.reg = R.load((VECTORS / "ca-resource-registry-0.1-synthetic.json").read_bytes())
        doc = json.loads((VECTORS / "synthetic-k8s-adapter-manifest.json").read_bytes().decode("utf-8"))
        cls.manifest = P.decode_manifest(doc, cls.reg)
        cls.binding = I.Binding(TENANT, "aaaaaaaa-0000-4000-8000-000000000001", "k8s", "kind-synthetic",
                                ("c0ffee00-0000-4000-8000-000000000001",), frozenset({"default", "payments"}))
        cls.rt = RT.AdapterRuntime(**DEV)

    def job(self, **limits):
        return P.authorize_job(self.manifest, self.reg, self.binding, JOB_ID,
                               ("k8s.core.pod", "k8s.core.configMap", "k8s.core.node"),
                               ("k8s.list_pods", "k8s.list_configmaps", "k8s.list_nodes"), ("default", "payments"),
                               limits={**self.manifest.limits, **limits})

    def run_entry(self, name, **limits):
        return self.rt.run(name, self.job(**limits), self.reg, self.binding)


class SuccessTests(RuntimeCase):
    def test_complete_acquisition(self):
        report = self.run_entry("synthetic-k8s")
        self.assertIsNone(report.failure)
        self.assertEqual(report.outcome.exit_code, 0)
        self.assertTrue(report.outcome.workdir_removed)
        self.assertEqual(report.result.status, "complete")
        self.assertEqual(len(report.result.resources), 5)
        for r in report.result.resources:
            self.assertEqual(r.identity.tenant_id, TENANT)
            self.assertNotIn("containers", json.dumps(r.native))

    def test_partial_acquisition(self):
        report = self.run_entry("synthetic-k8s-partial")
        self.assertIsNone(report.failure)
        self.assertEqual(report.result.status, "partial")
        self.assertEqual({g[2] for g in report.result.gaps}, {"throttled"})

    def test_stderr_is_counted_and_never_returned(self):
        report = self.run_entry("synthetic-fault-stderr-flood")
        self.assertIsNone(report.failure)
        self.assertEqual(report.outcome.stderr_bytes, 256 * 4096)
        self.assertNotIn(b"eeee", report.outcome.stdout)


class RejectionTests(RuntimeCase):
    def assert_rejected(self, name, code):
        report = self.run_entry(name)
        self.assertEqual((report.failure, report.rejection_code), ("rejected", code))
        self.assertEqual(report.result.status, "failed")
        self.assertEqual(report.result.resources, ())
        self.assertEqual(report.result.gaps, ((None, None, "adapter_error"),))

    def test_output_outside_the_job_is_rejected_whole(self):
        self.assert_rejected("synthetic-fault-out-of-scope", E.RESULT_OUT_OF_SCOPE)
        self.assert_rejected("synthetic-fault-undeclared-operation", E.RESULT_OUT_OF_SCOPE)
        self.assert_rejected("synthetic-fault-wrong-tenant", E.RESULT_JOB_MISMATCH)
        self.assert_rejected("synthetic-fault-too-many", E.RESULT_LIMIT_EXCEEDED)

    def test_malformed_output(self):
        self.assert_rejected("synthetic-fault-malformed", E.RESULT_INVALID)


class FailureTests(RuntimeCase):
    def test_oversized_output_is_cut_off(self):
        report = self.run_entry("synthetic-fault-oversize", max_output_bytes=4096)
        self.assertEqual(report.failure, "output_limit")
        self.assertEqual(len(report.outcome.stdout), 4096)
        self.assertIsNone(report.outcome.exit_code)
        self.assertEqual(report.result.gaps, ((None, None, "limit_reached"),))

    def test_unexpected_exit_code(self):
        report = self.run_entry("synthetic-fault-exit-nonzero")
        self.assertEqual((report.failure, report.outcome.exit_code), ("exit_nonzero", 3))
        self.assertEqual(report.result.status, "failed")

    def test_hanging_process_is_terminated(self):
        start = time.monotonic()
        report = self.run_entry("synthetic-fault-hang", max_runtime_ms=1500)
        self.assertEqual(report.failure, "timeout")
        self.assertEqual(report.result.gaps, ((None, None, "timeout"),))
        self.assertLess(time.monotonic() - start, 15)
        self.assertTrue(report.outcome.workdir_removed)

    @unittest.skipUnless(os.name == "posix", "process-group termination is implemented on POSIX only")
    def test_hanging_process_tree_is_terminated(self):
        report = self.run_entry("synthetic-fault-hang-with-child", max_runtime_ms=2000)
        self.assertEqual(report.failure, "timeout")
        child = int(report.outcome.stdout.split(b"\n", 1)[0])
        for _ in range(100):
            try:
                os.kill(child, 0)
            except ProcessLookupError:
                break
            time.sleep(0.05)
        else:
            self.fail("grandchild process survived termination")


class IsolationControlTests(RuntimeCase):
    def test_environment_working_directory_and_arguments_are_controlled(self):
        planted = {"CA_PG_SECRET_DIR": "/synthetic/secret", "AWS_SECRET_ACCESS_KEY": "synthetic-not-a-key",
                   "KUBECONFIG": "/synthetic/kubeconfig", "PGPASSWORD": "synthetic"}
        saved = {k: os.environ.get(k) for k in planted}
        os.environ.update(planted)
        try:
            outcome = RT.run_process(RT.APPROVED_ENTRY_POINTS["synthetic-probe"], b"{}", timeout_ms=10000,
                                     max_output_bytes=65536)
        finally:
            for k, v in saved.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v
        probe = json.loads(outcome.stdout)
        # The child sees exactly the runtime's fixed environment: nothing is inherited from the worker.
        self.assertEqual(probe["env"], sorted(RT.child_environment()))
        self.assertFalse(set(planted) & set(probe["env"]))
        self.assertTrue(os.path.basename(probe["cwd"]).startswith("ca-adapter-"))
        self.assertNotEqual(os.path.realpath(probe["cwd"]), os.path.realpath(os.getcwd()))
        self.assertFalse(os.path.exists(probe["cwd"]))
        self.assertTrue(outcome.workdir_removed)
        self.assertEqual(probe["argv"], ["probe"])

    def test_only_approved_entry_points_run(self):
        with self.assertRaises(RT.RuntimeConfigError):
            self.rt.run("sh -c id", self.job(), self.reg, self.binding)
        outside = RT.EntryPoint("x", "synthetic-k8s", str(REPO / "tools" / "api_demo.py"))
        with self.assertRaises(RT.RuntimeConfigError):
            RT.AdapterRuntime({"x": outside}, **DEV)
        traversal = RT.EntryPoint("y", "synthetic-k8s", os.path.join(RT.ADAPTERS_DIR, "..", "runtime.py"))
        with self.assertRaises(RT.RuntimeConfigError):
            RT.AdapterRuntime({"y": traversal}, **DEV)
        for args in (("ok; id",), ("$(id)",), ("--x",)):
            with self.subTest(args=args):
                with self.assertRaises(RT.RuntimeConfigError):
                    RT.AdapterRuntime({"z": RT.EntryPoint("z", "synthetic-k8s", RT.SYNTHETIC_ADAPTER, args)}, **DEV)

    def test_entry_point_must_implement_the_jobs_adapter(self):
        other = RT.EntryPoint("other", "another-adapter", RT.SYNTHETIC_ADAPTER, ("ok",))
        with self.assertRaises(RT.RuntimeConfigError):
            RT.AdapterRuntime({"other": other}, **DEV).run("other", self.job(), self.reg, self.binding)

    def test_unsupported_platforms_are_refused_by_default(self):
        if os.name in RT.SUPPORTED_PLATFORMS:
            self.assertIsInstance(RT.AdapterRuntime(), RT.AdapterRuntime)
        else:
            with self.assertRaises(RT.RuntimeConfigError):
                RT.AdapterRuntime()

    def test_input_is_bounded(self):
        with self.assertRaises(RT.RuntimeConfigError):
            RT.run_process(RT.APPROVED_ENTRY_POINTS["synthetic-k8s"], b"x" * (RT.MAX_INPUT_BYTES + 1),
                           timeout_ms=1000, max_output_bytes=10)


def bounded(fn, seconds):
    """Run ``fn`` in a daemon thread; fail (instead of hanging the suite) if it does not return in time."""
    box = {}

    def target():
        try:
            box["value"] = fn()
        except BaseException as exc:  # noqa: BLE001 - re-raised in the calling thread
            box["error"] = exc

    thread = threading.Thread(target=target, daemon=True)
    start = time.monotonic()
    thread.start()
    thread.join(seconds)
    if thread.is_alive():
        raise AssertionError(f"the runtime did not return within {seconds} s")
    if "error" in box:
        raise box["error"]
    return box["value"], time.monotonic() - start


class BoundedRuntimeTests(RuntimeCase):
    """CA-MS-03 pre-integration finding E: the whole runtime operation, cleanup included, is bounded."""

    # The job timeout plus the runtime's fixed termination and stream grace, with scheduling margin.
    BOUND_S = 15

    def test_timeout_with_a_grandchild_holding_the_output_pipe_returns_in_bounded_time(self):
        report, elapsed = bounded(lambda: self.run_entry("synthetic-fault-hang-with-child", max_runtime_ms=1500),
                                  self.BOUND_S)
        self.assertEqual(report.failure, "timeout")
        self.assertEqual(report.result.status, "failed")
        self.assertLess(elapsed, self.BOUND_S)

    def test_exit_with_a_grandchild_holding_the_output_pipe_returns_in_bounded_time(self):
        report, _ = bounded(lambda: self.run_entry("synthetic-fault-exit-with-child", max_runtime_ms=5000),
                            self.BOUND_S)
        if os.name == "posix":
            # The process group is killed after the adapter exits, so the pipe closes and the output is whole.
            self.assertIsNone(report.failure)
            self.assertEqual(report.result.status, "complete")
        else:
            # The end of the output cannot be confirmed while a grandchild holds the pipe: fail closed.
            self.assertEqual(report.failure, "orphaned_output")
            self.assertEqual(report.result.status, "failed")

    def test_output_limit_breach_returns_in_bounded_time(self):
        report, _ = bounded(lambda: self.run_entry("synthetic-fault-oversize", max_output_bytes=4096), self.BOUND_S)
        self.assertEqual(report.failure, "output_limit")

    def test_cleanup_failure_is_a_typed_failure(self):
        made = []
        real_mkdtemp = RT.tempfile.mkdtemp

        def mkdtemp(*args, **kwargs):
            made.append(real_mkdtemp(*args, **kwargs))
            return made[-1]

        try:
            with mock.patch.object(RT.tempfile, "mkdtemp", mkdtemp),                     mock.patch.object(RT.shutil, "rmtree", lambda *a, **k: None):
                report = self.run_entry("synthetic-k8s")
        finally:
            for path in made:
                shutil.rmtree(path, ignore_errors=True)
        self.assertFalse(report.outcome.workdir_removed)
        self.assertEqual(report.failure, "cleanup_failed")
        self.assertEqual(report.result.status, "failed")
        self.assertEqual(report.result.resources, ())

    def test_interruption_terminates_the_child_and_removes_the_working_directory(self):
        procs, made = [], []
        real_popen, real_mkdtemp = RT.subprocess.Popen, RT.tempfile.mkdtemp

        def popen(*args, **kwargs):
            procs.append(real_popen(*args, **kwargs))
            return procs[-1]

        def mkdtemp(*args, **kwargs):
            made.append(real_mkdtemp(*args, **kwargs))
            return made[-1]

        def interrupt(_seconds):
            raise KeyboardInterrupt

        try:
            with mock.patch.object(RT.subprocess, "Popen", popen), mock.patch.object(RT.tempfile, "mkdtemp", mkdtemp),                     mock.patch.object(RT.time, "sleep", interrupt):
                with self.assertRaises(KeyboardInterrupt):
                    RT.run_process(RT.APPROVED_ENTRY_POINTS["synthetic-fault-hang"], b"{}", timeout_ms=60000,
                                   max_output_bytes=65536)
            [proc] = procs
            try:
                proc.wait(timeout=5)
            except RT.subprocess.TimeoutExpired:
                self.fail("the adapter process survived the interruption")
            self.assertFalse(os.path.exists(made[0]))
        finally:
            for proc in procs:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait(timeout=10)
            for path in made:
                shutil.rmtree(path, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
