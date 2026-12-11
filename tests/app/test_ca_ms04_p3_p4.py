"""CA-MS-04 P3/P4: adapter isolation and resource controls (evaluation prototype, worker/isolation.py).

AT numbering follows docs/platform/ca-ms-04/implementation-plan.md §3: AT-09/AT-10 filesystem, process and
privilege boundaries, AT-11 missing prerequisites, AT-12 network, AT-13 resource limits, AT-14 descriptors.
Every containment test pairs the isolated run with an unisolated positive control, so a denial is shown to
come from isolation, not from a missing target. Where this host lacks a prerequisite (Landlock, seccomp,
non-root), the containment tests are SKIPPED with the missing list, never reported as passing, and the
fail-closed tests show that the runtime then refuses secure-mode execution with a typed error (AT-11).
Probes are bounded: one connection attempt, a fixed allocation ceiling, a fixed descriptor count, a CPU
loop ended by the CPU limit within seconds. No uncontrolled resource exhaustion runs on shared runners.
"""

import json
import os
import platform
import socket
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parents[2]
if str(REPO / "src") not in sys.path:
    sys.path.insert(0, str(REPO / "src"))

from cloud_autopsy.core import identity as I  # noqa: E402
from cloud_autopsy.core import protocol as P  # noqa: E402
from cloud_autopsy.core import registry as R  # noqa: E402
from cloud_autopsy.worker import isolation as ISO  # noqa: E402
from cloud_autopsy.worker import runtime as RT  # noqa: E402

VECTORS = REPO / "src" / "cloud_autopsy" / "core" / "vectors"
CONTAIN = RT.APPROVED_ENTRY_POINTS["synthetic-probe-contain"]
REPORT = ISO.check()
print(f"\nCA-MS-04 isolation prerequisites on this host: {json.dumps(REPORT, sort_keys=True)}", file=sys.stderr)
NEEDS = unittest.skipUnless(REPORT.get("available"),
                            f"isolation prerequisites missing on this host: {REPORT.get('missing')} "
                            "(NOT verified here; see the fail-closed tests)")


def diagnose(isolation=ISO.DEFAULT_POLICY):
    """Run the launcher directly around a no-op interpreter and return its fixed stage token, if any."""
    import subprocess
    with tempfile.TemporaryDirectory(prefix="ca-iso-diag-") as workdir:
        policy = dict(isolation, workdir=workdir, adapters_dir=os.path.dirname(CONTAIN.script))
        done = subprocess.run([sys.executable, "-I", "-S", "-B", ISO.__file__, json.dumps(policy), "--",
                               sys.executable, "-I", "-S", "-c", "pass"], capture_output=True, timeout=30,
                              env=RT.child_environment())
    return done.returncode, done.stderr.decode("ascii", "replace").strip()


def probe(spec, isolation=ISO.DEFAULT_POLICY, timeout_ms=15000):
    outcome = RT.run_process(CONTAIN, json.dumps(spec).encode(), timeout_ms=timeout_ms, max_output_bytes=262144,
                             isolation=isolation)
    return outcome, (json.loads(outcome.stdout) if outcome.status == "exited" and outcome.exit_code == 0 else None)


class SeccompProgramTests(unittest.TestCase):
    """Pure checks of the filter program, on every platform."""

    def test_program_checks_architecture_first_and_denies_every_listed_call(self):
        for arch, nrs in ISO.ARCHES.items():
            with self.subTest(arch=arch):
                prog = ISO.seccomp_program(arch)
                self.assertEqual(prog[0], (0x20, 0, 0, 4))                     # load arch
                self.assertEqual(prog[1][3], nrs["audit"])                      # compare with this arch
                self.assertEqual(prog[2], (0x06, 0, 0, 0x80000000))            # else kill the process
                self.assertEqual(prog[4][3], 0x40000000)                        # x32 calls are killed too
                compared = {k for c, _, _, k in prog if c == 0x15}
                for name in ISO.DENIED:
                    if nrs[name] is not None:
                        self.assertIn(nrs[name], compared, name)
                self.assertEqual(prog[-1], (0x06, 0, 0, 0x7FFF0000))
                self.assertLess(len(prog), 4096)

    def test_threads_survive_but_processes_do_not(self):
        prog = ISO.seccomp_program("x86_64")
        i = prog.index((0x15, 0, 4, 56))  # clone
        self.assertEqual(prog[i + 2], (0x45, 0, 1, ISO.CLONE_THREAD))
        self.assertEqual(prog[i + 3][3], 0x7FFF0000)
        self.assertEqual(prog[i + 4][3], 0x00050000 | 1)


class FailClosedTests(unittest.TestCase):
    """AT-11: a missing prerequisite is a typed refusal, never an unisolated run."""

    def test_missing_prerequisite_refuses_construction(self):
        with mock.patch.object(ISO, "check", return_value={"available": False, "missing": ["landlock"]}):
            with self.assertRaises(RT.RuntimeConfigError) as caught:
                RT.AdapterRuntime(isolation=ISO.DEFAULT_POLICY)
        self.assertIn("isolation_unavailable", str(caught.exception))
        self.assertIn("landlock", str(caught.exception))

    def test_isolation_refuses_the_development_escape_hatch(self):
        with self.assertRaises(RT.RuntimeConfigError):
            RT.AdapterRuntime(isolation=ISO.DEFAULT_POLICY, allow_unsupported_platform=True)

    def test_this_host_either_isolates_or_refuses(self):
        if REPORT["available"]:
            self.assertIsNotNone(RT.AdapterRuntime(isolation=ISO.DEFAULT_POLICY).isolation_report)
        else:
            with self.assertRaises(RT.RuntimeConfigError):
                RT.AdapterRuntime(isolation=ISO.DEFAULT_POLICY)

    def test_secure_mode_worker_refuses_to_start_without_isolation(self):
        from types import SimpleNamespace
        from cloud_autopsy.app import roles
        args = SimpleNamespace(tenant=["11111111-1111-4111-8111-111111111111"], lease_seconds=30,
                               adapter_entry="synthetic-k8s", worker_id="worker-1", allow_unsupported_platform=False)
        with mock.patch.object(ISO, "check", return_value={"available": False, "missing": ["seccomp"]}):
            with self.assertRaisesRegex(roles.ConfigError, "isolation_unavailable"):
                roles.run_worker(args, {"CA_SECURITY_MODE": "secure"}, None, None)

    @unittest.skipUnless(os.name == "posix", "the launcher runs in a POSIX child")
    def test_launcher_failure_is_typed_and_the_adapter_never_runs(self):
        # nofile=0 makes the launcher's own setup fail after the limits are set: it must exit before exec.
        outcome, report = probe({}, isolation=dict(ISO.DEFAULT_POLICY, nofile=0))
        self.assertEqual(outcome.status, "isolation_unavailable")
        self.assertEqual(outcome.stdout, b"")
        self.assertIsNone(report)


@unittest.skipUnless(os.name == "posix", "POSIX only")
@NEEDS
class ContainmentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        cls.listener.bind(("127.0.0.1", 0))
        cls.listener.listen(8)
        cls.port = cls.listener.getsockname()[1]
        cls.secret_dir = tempfile.mkdtemp(prefix="ca-ms04-secret-")
        os.chmod(cls.secret_dir, 0o700)
        cls.secret = os.path.join(cls.secret_dir, "ca_worker")
        with open(cls.secret, "w", encoding="ascii") as fh:
            fh.write("synthetic-not-a-password\n")
        os.chmod(cls.secret, 0o600)

    @classmethod
    def tearDownClass(cls):
        cls.listener.close()
        for name in os.listdir(cls.secret_dir):
            os.unlink(os.path.join(cls.secret_dir, name))
        os.rmdir(cls.secret_dir)

    def test_the_launcher_runs_a_trivial_interpreter(self):
        self.assertEqual(diagnose(), (0, ""))

    def pair(self, spec, control=None, **kwargs):
        """(isolated outcome and report, unisolated positive-control report). The control repeats only the
        harmless probes (``control``), never a write outside the working directory or a large allocation."""
        isolated = probe(spec, **kwargs)
        if isolated[0].status == "isolation_unavailable":
            self.fail(f"the launcher refused: {diagnose()}")
        control = probe(spec if control is None else control, isolation=None)
        self.assertIsNotNone(control[1], "the positive control must run")
        return isolated, control[1]

    def test_at12_network_is_denied_tcp_udp_dns_and_local_endpoint(self):
        spec = {"connect": [["127.0.0.1", self.port]], "resolve": ["localhost"]}
        (outcome, iso), ctl = self.pair(spec)
        self.assertIsNotNone(iso, outcome)
        key = f"127.0.0.1:{self.port}"
        self.assertEqual(ctl["connect"][key], "allowed")  # the listener is real
        self.assertTrue(iso["connect"][key].startswith("denied:"))
        self.assertTrue(iso["resolve"]["localhost"].startswith("denied:"))
        self.assertEqual(set(iso["socket"].values()), {"denied:EPERM"})
        self.assertEqual(ctl["socket"]["AF_INET"], "allowed")
        self.assertTrue(iso["isolation"].startswith("nnp,seccomp,landlock"))

    def test_at09_at10_filesystem_is_restricted_to_the_working_directory(self):
        adapters = os.path.dirname(CONTAIN.script)
        spec = {"read": [self.secret, "/etc/passwd", os.path.expanduser("~/.bashrc"), os.__file__, CONTAIN.script],
                "write": ["written-here", os.path.join(adapters, "planted.py"), "/tmp/ca-ms04-planted",
                          os.path.join(self.secret_dir, "planted")]}
        (outcome, iso), ctl = self.pair(spec, control={"read": [self.secret]})
        self.assertIsNotNone(iso, outcome)
        self.assertEqual(ctl["read"][self.secret], "allowed")  # the worker's identity can read it
        self.assertEqual(iso["read"][self.secret], "denied:EACCES")
        self.assertEqual(iso["read"]["/etc/passwd"], "denied:EACCES")
        self.assertEqual(iso["read"][os.__file__], "allowed")  # the interpreter's library is readable
        self.assertEqual(iso["read"][CONTAIN.script], "allowed")
        self.assertEqual(iso["write"]["written-here"], "allowed")  # the private working directory
        for path in spec["write"][1:]:
            self.assertEqual(iso["write"][path], "denied:EACCES", path)
        for path in spec["write"][1:]:
            self.assertFalse(os.path.exists(path), path)

    def test_at13_memory_descriptors_and_processes_are_bounded(self):
        policy = dict(ISO.DEFAULT_POLICY, memory_bytes=256 * ISO.MIB, nofile=32)
        spec = {"memory_mb": 512, "descriptors": 64, "spawn": True, "threads": 4}
        (outcome, iso), ctl = self.pair(spec, control={"descriptors": 64, "spawn": True}, isolation=policy)
        self.assertIsNotNone(iso, outcome)
        self.assertEqual(iso["memory"], "denied:MemoryError")
        self.assertEqual(iso["descriptors"], "denied:EMFILE")
        self.assertLess(iso["descriptors_opened"], 32)
        self.assertEqual(ctl["descriptors"], "allowed")
        self.assertTrue(iso["spawn"].startswith("denied:"))
        self.assertEqual(iso["fork"], "denied:EPERM")
        self.assertEqual(ctl["fork"], "allowed")
        self.assertEqual(iso["threads"], "allowed")  # threads remain usable

    def test_at13_cpu_limit_ends_a_busy_adapter(self):
        policy = dict(ISO.DEFAULT_POLICY, cpu_seconds=1)
        outcome, _ = probe({"cpu_seconds": 6}, isolation=policy, timeout_ms=15000)
        self.assertEqual(outcome.status, "exited")
        self.assertIn(outcome.exit_code, (-24, -9))  # SIGXCPU at the soft limit, SIGKILL at the hard limit
        self.assertLess(outcome.duration_ms, 5000)

    def test_at09_at10_the_worker_process_is_neither_readable_nor_traceable(self):
        (outcome, iso), ctl = self.pair({"parent": True}, control={"parent": True})
        self.assertIsNotNone(iso, outcome)
        self.assertEqual(ctl["parent_environ"], "allowed")  # same uid without isolation
        self.assertEqual(iso["parent_environ"], "denied:EACCES")
        self.assertEqual(iso["ptrace_parent"], "denied:EPERM")  # seccomp; Yama may also refuse the control
        print(f"\nAT-10 control ptrace of the worker without isolation: {ctl['ptrace_parent']}", file=sys.stderr)

    def test_at10_setuid_files_do_not_elevate(self):
        # A setuid bit on the adapter's own file is not prevented (no nosuid mount); no_new_privs, verified by
        # the launcher before exec and inherited by every exec, makes it ineffective. Recorded as partial.
        (outcome, iso), _ = self.pair({"setuid": True}, control={})
        self.assertIsNotNone(iso, outcome)
        self.assertEqual(iso["setuid_file"], "allowed")
        self.assertTrue(iso["isolation"].startswith("nnp,"))

    def test_at14_no_descriptor_of_the_worker_is_inherited(self):
        held = socket.create_connection(("127.0.0.1", self.port))  # a live connection held by the worker
        try:
            (outcome, iso), ctl = self.pair({})
        finally:
            held.close()
        self.assertIsNotNone(iso, outcome)
        self.assertEqual(iso["socket_fds"], [])
        self.assertEqual(ctl["socket_fds"], [])
        self.assertTrue(set(iso["fds"]) <= {0, 1, 2}, iso["fds"])

    def test_a_valid_adapter_result_is_unchanged_by_isolation(self):
        reg = R.load((VECTORS / "ca-resource-registry-0.1-synthetic.json").read_bytes())
        manifest = P.decode_manifest(json.loads((VECTORS / "synthetic-k8s-adapter-manifest.json").read_text("utf-8")),
                                     reg)
        binding = I.Binding("11111111-1111-4111-8111-111111111111", "aaaaaaaa-0000-4000-8000-000000000001", "k8s",
                            "kind-synthetic", ("c0ffee00-0000-4000-8000-000000000001",), frozenset({"default"}))
        job = P.authorize_job(manifest, reg, binding, "0b000000-0000-4000-8000-0000000000aa",
                              ("k8s.core.pod", "k8s.core.configMap"), ("k8s.list_pods", "k8s.list_configmaps"),
                              ("default",), limits=dict(manifest.limits))
        isolated = RT.AdapterRuntime(isolation=ISO.DEFAULT_POLICY).run("synthetic-k8s", job, reg, binding)
        plain = RT.AdapterRuntime().run("synthetic-k8s", job, reg, binding)
        self.assertIsNone(isolated.failure, isolated.outcome)
        self.assertEqual(isolated.outcome.stdout, plain.outcome.stdout)
        self.assertTrue(isolated.outcome.workdir_removed)


TARGET_CODE = ("import ctypes, time\n"
               "ctypes.CDLL(None).prctl(0x59616d61, ctypes.c_ulong(2**64 - 1), 0, 0, 0)  # PR_SET_PTRACER_ANY\n"
               "print('ready', flush=True)\n"
               "time.sleep(60)\n")


@NEEDS
class AdversarialReviewContainmentTests(unittest.TestCase):
    """CA4-GPT-002 (AI-assisted review of 31b55ad) and the AT-10 reconciliation. Each case pairs the isolated
    run with an unisolated positive control that must succeed, so a refusal is attributable to isolation and
    not to an unrelated host restriction (Yama, a missing file). Bounded probes only."""

    def target(self):
        """A same-uid process that admits any tracer, so Yama (ptrace_scope 1) does not refuse the control."""
        import subprocess
        proc = subprocess.Popen([sys.executable, "-I", "-S", "-c", TARGET_CODE], stdout=subprocess.PIPE)
        self.addCleanup(proc.stdout.close)
        self.addCleanup(proc.wait)
        self.addCleanup(proc.kill)
        self.assertEqual(proc.stdout.readline().strip(), b"ready")
        return proc.pid

    def pair(self, spec, isolation=ISO.DEFAULT_POLICY, control=None):
        isolated = probe(spec, isolation=isolation)
        if isolated[0].status == "isolation_unavailable":
            self.fail(f"the launcher refused: {diagnose()}")
        control = probe(spec if control is None else control, isolation=None)
        self.assertIsNotNone(control[1], f"the positive control must run: {control[0]}")
        return isolated, control[1]

    def test_gpt002_a_same_uid_process_cannot_be_signalled(self):
        pid = self.target()
        (outcome, iso), ctl = self.pair({"signal_pid": pid})
        self.assertIsNotNone(iso, outcome)
        self.assertEqual(ctl["signal_target"], "allowed")  # positive control: the target exists and is signallable
        self.assertEqual(iso["signal_target"], "denied:EPERM")

    def test_at10_ptrace_is_refused_for_a_target_that_admits_any_tracer(self):
        pid = self.target()
        (outcome, iso), ctl = self.pair({"ptrace_pid": pid})
        self.assertIsNotNone(iso, outcome)
        self.assertEqual(ctl["ptrace_target"], "allowed")  # Yama does not refuse this target: the control attaches
        self.assertEqual(iso["ptrace_target"], "denied:EPERM")

    def test_air003_iso02_the_launching_worker_cannot_be_signalled(self):
        (outcome, iso), ctl = self.pair({"signal_parent": True})
        self.assertIsNotNone(iso, outcome)
        self.assertEqual(ctl["signal_parent"], "allowed")  # positive control: the parent exists, same uid
        self.assertEqual(iso["signal_parent"], "denied:EPERM")

    @unittest.skipUnless(platform.machine() == "x86_64", "the probe program is x86_64 machine code")
    def test_air003_iso01_code_written_to_anonymous_memory_cannot_be_executed(self):
        # ISO-01 (memfd + descriptor exec) and ISO-03 (execveat). The probe program reports whether it could
        # open a socket, so a successful exec also shows which confinement the new image ran under.
        for mode in ("fd", "proc"):
            with self.subTest(mode=mode):
                control, _ = probe({"exec_memfd": mode}, isolation=None)
                self.assertIn(b'"exec": "memfd", "socket": "allowed"', control.stdout)  # positive control
                outcome, iso = probe({"exec_memfd": mode})
                self.assertIsNotNone(iso, outcome)
                if iso.get("exec") == "memfd":
                    print(f"\nCA-AIR-003 ISO-01 ({mode}): code from a memory file executed under isolation; "
                          f"its socket call was {iso['socket']}", file=sys.stderr)
                    self.assertEqual(iso["socket"], "refused", "the executed image escaped the seccomp filter")
                self.assertTrue(str(iso.get("exec")).startswith("denied:"), iso)

    @unittest.skipUnless(platform.machine() == "x86_64", "the probe program is x86_64 machine code")
    def test_air003_iso01_attribution(self):
        """Which mechanism refuses: Landlock (paths) does not mediate an anonymous memory file, seccomp does."""
        results = {}
        subsets = (("nnp+landlock+rlimits", ("nnp", "landlock", "rlimits")), ("nnp+seccomp", ("nnp", "seccomp")))
        for name, chosen in subsets:  # seccomp is applied only with no_new_privs (unprivileged filter)
            outcome, report = probe({"exec_memfd": "fd"}, isolation=evaluation(*chosen))
            results[name] = report.get("exec") if report else outcome.status
        print(f"\nCA-AIR-003 ISO-01 attribution: {results}", file=sys.stderr)
        self.assertTrue(str(results["nnp+seccomp"]).startswith("denied:memfd_create"), results)

    def test_gpt002_a_file_written_in_the_working_directory_cannot_be_executed(self):
        control, _ = probe({"exec_written": True}, isolation=None)
        self.assertIn(b"executed_written_file", control.stdout)  # positive control: the written script runs
        outcome, iso = probe({"exec_written": True})
        self.assertIsNotNone(iso, outcome)
        self.assertEqual(iso["exec"], "denied:EACCES")

    def test_gpt002_working_directory_capacity_is_bounded_in_total(self):
        # Six files of 4 MiB, each under the per-file limit; a total budget of 8 MiB must stop the run.
        policy = dict(ISO.DEFAULT_POLICY, workdir_bytes=8 * ISO.MIB, workdir_files=64)
        control, ctl = probe({"fill": [6, 4 * ISO.MIB]}, isolation=None)
        self.assertEqual(ctl["fill"], "allowed")
        outcome, _ = probe({"fill": [6, 4 * ISO.MIB]}, isolation=policy)
        self.assertEqual(outcome.status, "workdir_limit")
        self.assertTrue(outcome.workdir_removed)

    def test_gpt002_threads_of_one_adapter_are_bounded_by_its_address_space(self):
        policy = dict(ISO.DEFAULT_POLICY, memory_bytes=256 * ISO.MIB)
        (outcome, iso), ctl = self.pair({"threads_held": 200}, isolation=policy)
        self.assertIsNotNone(iso, outcome)
        self.assertEqual((ctl["threads_held"], ctl["threads_started"]), ("allowed", 200))
        self.assertLess(iso["threads_started"], 200)
        print(f"\nCA4-GPT-002 held threads under a 256 MiB address space: {iso['threads_started']} of 200 "
              f"({iso['threads_held']})", file=sys.stderr)

    def test_at10_executing_a_setuid_root_program_does_not_increase_privilege(self):
        argv = ["/usr/bin/sudo", "-n", "/usr/bin/id", "-u"]
        control, _ = probe({"exec_argv": argv}, isolation=None)
        if control.stdout.strip() != b"0":
            self.skipTest("no passwordless setuid-root sudo on this host: the privilege-increase control cannot "
                          "be established (NOT verified here)")
        outcome, iso = probe({"exec_argv": argv})  # the control above gained uid 0 through the setuid binary
        self.assertNotIn(b"0", outcome.stdout.split())
        self.assertIsNotNone(iso, outcome)
        self.assertEqual(iso["exec"], "denied:EACCES")  # Landlock: no execute right outside the interpreter
        # Attribution: the launcher with resource limits only does not stop the elevation (the control holds
        # inside it); no_new_privs alone lets sudo start but it cannot gain uid 0, which is what AT-10 measures.
        limits_only, _ = probe({"exec_argv": argv}, isolation=evaluation("rlimits"))
        self.assertEqual(limits_only.stdout.strip(), b"0")
        nnp_only, _ = probe({"exec_argv": argv}, isolation=evaluation("nnp"))
        self.assertEqual(nnp_only.status, "exited")
        self.assertNotEqual(nnp_only.exit_code, 0)
        self.assertNotIn(b"0", nnp_only.stdout.split())

    def test_at10_each_refusal_is_attributed_to_the_mechanism_that_causes_it(self):
        pid = self.target()
        spec = {"ptrace_pid": pid, "signal_pid": pid, "read": [f"/proc/{pid}/environ"]}
        observed = {}
        for name in ("nnp", "nnp+seccomp", "nnp+landlock"):
            outcome, report = probe(spec, isolation=evaluation(*name.split("+")))
            self.assertIsNotNone(report, (name, outcome))
            observed[name] = {"ptrace": report["ptrace_target"], "signal": report["signal_target"],
                              "proc_environ": report["read"][spec["read"][0]], "isolation": report["isolation"]}
        print(f"\nAT-10 attribution (target admits any tracer): {json.dumps(observed, sort_keys=True)}",
              file=sys.stderr)
        self.assertEqual({k: observed["nnp"][k] for k in ("ptrace", "signal", "proc_environ")},
                         {"ptrace": "allowed", "signal": "allowed", "proc_environ": "allowed"})  # nnp blocks none
        self.assertEqual(observed["nnp+seccomp"]["ptrace"], "denied:EPERM")
        self.assertEqual(observed["nnp+seccomp"]["signal"], "denied:EPERM")
        self.assertEqual(observed["nnp+seccomp"]["proc_environ"], "allowed")  # seccomp does not cover files
        self.assertEqual(observed["nnp+landlock"]["ptrace"], "denied:EPERM")  # Landlock: outside its domain
        self.assertEqual(observed["nnp+landlock"]["proc_environ"], "denied:EACCES")
        expected_signal = "denied:EPERM" if REPORT["landlock_abi"] >= 6 else "allowed"  # scoping needs ABI 6
        self.assertEqual(observed["nnp+landlock"]["signal"], expected_signal)

    def test_a_mechanism_subset_is_refused_outside_evaluation(self):
        outcome, _ = probe({}, isolation=dict(ISO.DEFAULT_POLICY, mechanisms=["nnp"]))
        self.assertEqual(outcome.status, "isolation_unavailable")


def evaluation(*chosen):
    """An evaluation-only policy applying just ``chosen`` mechanisms (never used by the runtime itself)."""
    return dict(ISO.DEFAULT_POLICY, mechanisms=list(chosen), evaluation=True)


if __name__ == "__main__":
    unittest.main()
