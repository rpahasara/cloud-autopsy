"""Adapter runtime foundation (CA-MS-03, ING-003). Standard library only; synthetic workloads only.

Implemented controls (each exercised by tests/app/test_adapter_runtime.py):

* **Fixed entry points.** Only names in the runtime's entry-point table run, and every table entry is a
  Python script inside ``worker/adapters`` started as ``[sys.executable, -I, -S, -B, script, *args]``
  with fixed arguments. ``shell=False`` always; nothing in a manifest, job or payload names a command.
* **Separate child process** per job, with ``stdin`` carrying exactly the canonical job bytes.
* **Bounded I/O.** Input is at most the canonical ceiling; ``stdout`` is read up to the job's
  ``max_output_bytes`` and the process is killed as soon as it exceeds it; ``stderr`` is counted and
  discarded (never logged, since it may hold secrets).
* **Timeout** from the job's ``max_runtime_ms`` (and a runtime ceiling), then termination.
* **Termination and cleanup.** POSIX: the child leads a new session and the whole process group is
  killed, on timeout and after a normal exit. Windows: only the child is killed; grandchildren are *not*
  terminated, so ``AdapterRuntime`` refuses to run there unless a caller opts in for local development
  (``allow_unsupported_platform=True``): **POSIX is the only supported platform** of this provisional runtime.
* **Bounded runtime.** A run returns within the job timeout plus ``TERMINATION_GRACE_S`` for the kill and
  one more ``TERMINATION_GRACE_S`` for the output readers, on every platform. A stream whose reader is still
  blocked (because a surviving grandchild holds the pipe) is never closed or waited for; the run then fails
  closed with ``orphaned_output`` because the end of the output cannot be confirmed.
* **Interruption.** Any exception or interrupt while the child runs kills it and removes its directory.
* **Controlled environment.** The child gets only ``PATH`` (a fixed system value), ``LC_ALL``,
  ``PYTHONIOENCODING``, ``PYTHONDONTWRITEBYTECODE`` and, on Windows, ``SYSTEMROOT``. Nothing is
  inherited: no database, cloud or platform credential variable reaches an adapter.
* **Controlled working directory**: a fresh private temporary directory per run, removed afterwards; a run
  whose directory could not be removed fails with ``cleanup_failed`` and its output is discarded.
* **Structured failures**: every outcome maps to a typed ``ca-adapter-protocol/0.1`` result (or, for a
  CA-MS-05 ``ca-adapter-protocol/0.2`` job, a typed 0.2 result validated with the trusted provider profile).
* **CA-MS-05 Kubernetes adapter**: ``k8s-core-fixture-*`` entry points run the first-party Kubernetes adapter
  (``adapters/k8s_core_adapter.py``) against a named recorded synthetic fixture. It opens no socket, so it
  runs unchanged under the isolation prototype; live acquisition is never started by this runtime.
* **CA-MS-06 AWS adapter (Tier 1 synthetic stage)**: ``aws-ec2-fixture-*`` entry points run the first-party AWS EC2
  adapter (``adapters/aws_ec2_adapter.py``) against a named synthetic fixture, in the same way. No AWS SDK,
  endpoint or credential exists; the isolation mechanisms are unchanged.

CA-MS-04 P3/P4 (evaluation prototype, ``worker/isolation.py``): with ``isolation=`` the child is started
through the first-party launcher, which applies resource limits, no_new_privs, a Landlock filesystem (and,
on ABI 4, TCP) ruleset and a seccomp filter (no sockets, no process creation) before the adapter runs, and
fails closed with the typed ``isolation_unavailable`` outcome when any mechanism is missing. Secure mode
requires it. Still not provided: a separate OS identity per adapter, and any specialist-verified
hostile-code containment. Without ``isolation=`` (development), **process separation is not a security
sandbox**; adapters run with the worker's own OS identity and can reach anything that identity can.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from dataclasses import dataclass

from ..contracts import canonical
from ..core import errors as E
from ..core import protocol as P
from ..core import protocol_v2 as P2
from ..core.errors import PlatformError
from . import isolation as ISO

ADAPTERS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "adapters")
SYNTHETIC_ADAPTER = os.path.join(ADAPTERS_DIR, "synthetic_adapter.py")
K8S_CORE_ADAPTER = os.path.join(ADAPTERS_DIR, "k8s_core_adapter.py")
AWS_EC2_ADAPTER = os.path.join(ADAPTERS_DIR, "aws_ec2_adapter.py")
# CA-MS-05: recorded synthetic fixtures the first-party Kubernetes adapter may replay (no network access).
K8S_FIXTURES = ("api_unavailable", "cluster_nodes", "continuity_gap", "core_inventory", "permission_denied",
                "throttled", "throttled_partial", "watch_changes")
# CA-MS-06 Tier 1 synthetic stage: synthetic fixtures the first-party AWS EC2 adapter may replay. There is no
# live AWS transport: no SDK, endpoint, signing or credential exists in this stage.
AWS_FIXTURES = ("health_denied", "inventory", "invalid_items", "oversized_response", "partial_permission",
                "permission_denied", "throttled", "throttled_recovers", "watch_changes")
MAX_INPUT_BYTES = canonical.CEILING_BYTES
RUNTIME_CEILING_MS = 600_000
TERMINATION_GRACE_S = 2.0
SUPPORTED_PLATFORMS = ("posix",)
_POLL_SECONDS = 0.02


@dataclass(frozen=True)
class EntryPoint:
    name: str
    adapter_id: str
    script: str
    args: tuple = ()


def _synthetic(name, mode):
    return EntryPoint(name, "synthetic-k8s", SYNTHETIC_ADAPTER, (mode,))


# The approved table: synthetic adapters only. Fault-injection behaviours exist for verification.
APPROVED_ENTRY_POINTS = {e.name: e for e in (
    _synthetic("synthetic-k8s", "ok"),
    _synthetic("synthetic-k8s-partial", "partial"),
    _synthetic("synthetic-k8s-failed", "failed"),
    _synthetic("synthetic-fault-out-of-scope", "out_of_scope"),
    _synthetic("synthetic-fault-wrong-tenant", "wrong_tenant"),
    _synthetic("synthetic-fault-undeclared-operation", "undeclared_operation"),
    _synthetic("synthetic-fault-too-many", "too_many"),
    _synthetic("synthetic-fault-malformed", "malformed"),
    _synthetic("synthetic-fault-oversize", "oversize"),
    _synthetic("synthetic-fault-exit-nonzero", "exit_nonzero"),
    _synthetic("synthetic-fault-hang", "hang"),
    _synthetic("synthetic-fault-hang-with-child", "hang_with_child"),
    _synthetic("synthetic-fault-exit-with-child", "exit_with_child"),
    _synthetic("synthetic-fault-stderr-flood", "stderr_flood"),
    _synthetic("synthetic-probe", "probe"),
    _synthetic("synthetic-probe-contain", "contain"),
    *(EntryPoint("k8s-core-fixture-" + name.replace("_", "-"), "k8s-core", K8S_CORE_ADAPTER, ("fixture", name))
      for name in K8S_FIXTURES),
    *(EntryPoint("aws-ec2-fixture-" + name.replace("_", "-"), "aws-ec2", AWS_EC2_ADAPTER, ("fixture", name))
      for name in AWS_FIXTURES),
)}


class RuntimeConfigError(RuntimeError):
    """The entry-point table or a request is outside what the runtime will execute. ``code`` is a fixed
    identifier safe to log (CA-AIR-003 OBS-02); the message is not logged."""

    def __init__(self, message, code="runtime_configuration_invalid"):
        super().__init__(message)
        self.code = code


def _check_entry(entry):
    script = os.path.realpath(entry.script)
    if os.path.dirname(script) != os.path.realpath(ADAPTERS_DIR) or not script.endswith(".py"):
        raise RuntimeConfigError("entry point script must be a .py file directly inside worker/adapters", code="entry_point_invalid")
    if not os.path.isfile(script):
        raise RuntimeConfigError("entry point script does not exist", code="entry_point_invalid")
    for arg in entry.args:
        if not isinstance(arg, str) or not arg.replace("_", "").isalnum() or not arg.isascii():
            raise RuntimeConfigError("entry point arguments must be fixed ASCII words", code="entry_point_invalid")
    return script


def child_environment():
    """The complete environment of an adapter process. Nothing is inherited from the worker."""
    if os.name == "nt":
        root = os.environ.get("SYSTEMROOT", r"C:\Windows")
        return {"PATH": os.path.join(root, "System32"), "SYSTEMROOT": root, "LC_ALL": "C.UTF-8",
                "PYTHONIOENCODING": "utf-8", "PYTHONDONTWRITEBYTECODE": "1"}
    return {"PATH": "/usr/bin:/bin", "LC_ALL": "C.UTF-8", "PYTHONIOENCODING": "utf-8",
            "PYTHONDONTWRITEBYTECODE": "1"}


@dataclass(frozen=True)
class ProcessOutcome:
    status: str            # exited | timeout | output_limit | spawn_failed | orphaned_output | isolation_unavailable
    #                        | workdir_limit (CA4-GPT-002: total working-directory size or file count exceeded)
    exit_code: object      # int when the child exited by itself, None when killed or never started
    duration_ms: int
    stdout: bytes          # at most the output limit
    stderr_bytes: int      # count only; content is discarded
    workdir_removed: bool


def _reader(stream, limit, sink, over, counter):
    """Read ``stream`` to EOF, keeping at most ``limit`` bytes in ``sink`` (when given) and counting all."""
    try:
        while True:
            chunk = stream.read(65536)
            if not chunk:
                break
            counter[0] += len(chunk)
            if sink is None:
                continue
            if counter[0] > limit:
                keep = limit - (counter[0] - len(chunk))
                if keep > 0:
                    sink.append(chunk[:keep])
                over.set()
                break
            sink.append(chunk)
    except (OSError, ValueError):
        pass


def _writer(stream, data):
    try:
        stream.write(data)
    except (OSError, ValueError):
        pass
    finally:
        try:
            stream.close()
        except OSError:
            pass


def _kill(proc):
    try:
        if os.name == "posix":
            os.killpg(proc.pid, 9)
        else:
            proc.kill()
    except (OSError, ProcessLookupError):
        pass


_WORKDIR_SCAN_SECONDS = 0.1


def _workdir_budget(isolation):
    """(bytes, files) for an isolated run (CA4-GPT-002), or None for the historical unisolated runtime."""
    if isolation is None:
        return None
    return (int(isolation.get("workdir_bytes", ISO.DEFAULT_POLICY["workdir_bytes"])),
            int(isolation.get("workdir_files", ISO.DEFAULT_POLICY["workdir_files"])))


def _over_budget(workdir, budget):
    """Allocated bytes (blocks, so sparse files count what they use) and entries under ``workdir``, without
    following links, compared with the budget. The adapter cannot write elsewhere (Landlock)."""
    used, entries, pending = 0, 0, [workdir]
    while pending:
        try:
            with os.scandir(pending.pop()) as it:
                for entry in it:
                    entries += 1
                    try:
                        st = entry.stat(follow_symlinks=False)
                    except OSError:
                        continue
                    used += getattr(st, "st_blocks", 0) * 512 or st.st_size
                    if entry.is_dir(follow_symlinks=False):
                        pending.append(entry.path)
        except OSError:
            continue
        if used > budget[0] or entries > budget[1]:
            return True
    return used > budget[0] or entries > budget[1]


def run_process(entry, input_bytes, *, timeout_ms, max_output_bytes, isolation=None):
    """Run one approved entry point once; never raises for adapter misbehaviour; always returns in bounded time.

    Bound: ``timeout_ms`` (capped) + ``TERMINATION_GRACE_S`` (kill and reap) + ``TERMINATION_GRACE_S`` (readers).
    """
    script = _check_entry(entry)
    if not isinstance(input_bytes, bytes) or len(input_bytes) > MAX_INPUT_BYTES:
        raise RuntimeConfigError("input must be bytes within the canonical ceiling")
    timeout_ms = min(int(timeout_ms), RUNTIME_CEILING_MS)
    workdir = tempfile.mkdtemp(prefix="ca-adapter-")
    start = time.monotonic()
    argv = [sys.executable, "-I", "-S", "-B", script, *entry.args]
    if isolation is not None:
        policy = dict(isolation, workdir=workdir, adapters_dir=ADAPTERS_DIR,
                      cpu_seconds=max(1, min(int(isolation.get("cpu_seconds", ISO.DEFAULT_POLICY["cpu_seconds"])),
                                             -(-timeout_ms // 1000))))
        argv = [sys.executable, "-I", "-S", "-B", ISO.__file__, json.dumps(policy, sort_keys=True), "--", *argv]
    kwargs = {"start_new_session": True} if os.name == "posix" else \
        {"creationflags": getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)}
    proc = None
    try:
        try:
            proc = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                    cwd=workdir, env=child_environment(), shell=False, close_fds=True, **kwargs)
        except OSError:
            return ProcessOutcome("spawn_failed", None, int((time.monotonic() - start) * 1000), b"", 0,
                                  _remove(workdir))
        out, out_over, out_count, err_count = [], threading.Event(), [0], [0]
        writer = threading.Thread(target=_writer, args=(proc.stdin, input_bytes), daemon=True)
        readers = [(proc.stdout, threading.Thread(target=_reader, daemon=True,
                                                  args=(proc.stdout, max_output_bytes, out, out_over, out_count))),
                   (proc.stderr, threading.Thread(target=_reader, args=(proc.stderr, 0, None, None, err_count),
                                                  daemon=True))]
        writer.start()
        for _, thread in readers:
            thread.start()
        deadline = start + timeout_ms / 1000
        status = "exited"
        budget = _workdir_budget(isolation)
        next_scan = 0.0
        while proc.poll() is None:
            if out_over.is_set():
                status = "output_limit"
                break
            if time.monotonic() >= deadline:
                status = "timeout"
                break
            if budget is not None and time.monotonic() >= next_scan:
                next_scan = time.monotonic() + _WORKDIR_SCAN_SECONDS
                if _over_budget(workdir, budget):
                    status = "workdir_limit"
                    break
            time.sleep(_POLL_SECONDS)
        if status == "exited" and budget is not None and _over_budget(workdir, budget):
            status = "workdir_limit"
        if status != "exited" or os.name == "posix":
            # POSIX, after a normal exit too: remove anything the adapter left running in its process group.
            # The group ID is the child's PID, reused only once the group is empty (then this is a no-op).
            _kill(proc)
        try:
            proc.wait(timeout=TERMINATION_GRACE_S)
        except subprocess.TimeoutExpired:
            pass
        readers_deadline = time.monotonic() + TERMINATION_GRACE_S
        for _, thread in readers:
            thread.join(timeout=max(0.0, readers_deadline - time.monotonic()))
        writer.join(timeout=max(0.0, readers_deadline - time.monotonic()))
        held = [stream for stream, thread in readers if thread.is_alive()]
        if status == "exited" and out_over.is_set():
            status = "output_limit"
        elif status == "exited" and held:
            status = "orphaned_output"  # a surviving process holds the pipe: the output may be incomplete
        for stream, thread in readers:
            if not thread.is_alive():  # closing a stream under a blocked reader would deadlock on its lock
                try:
                    stream.close()
                except OSError:
                    pass
        if isolation is not None and status == "exited" and proc.returncode == ISO.EXIT_ISOLATION_FAILED:
            status = "isolation_unavailable"  # the launcher refused before the adapter ran
        exited = status in ("exited", "orphaned_output") and proc.returncode is not None
        return ProcessOutcome(status, proc.returncode if exited else None, int((time.monotonic() - start) * 1000),
                              b"".join(out), err_count[0], _remove(workdir))
    except BaseException:
        # Interruption (or an unexpected error): never leave the adapter running, and remove its directory
        # even if a second interruption arrives while waiting for the killed child.
        try:
            if proc is not None and proc.poll() is None:
                _kill(proc)
                try:
                    proc.wait(timeout=TERMINATION_GRACE_S)
                except subprocess.TimeoutExpired:
                    pass
        finally:
            _remove(workdir)
        raise


def _remove(workdir):
    shutil.rmtree(workdir, ignore_errors=True)
    return not os.path.exists(workdir)


@dataclass(frozen=True)
class RunReport:
    result: P.AcceptedResult   # always a typed protocol result (failed when the adapter misbehaved)
    outcome: ProcessOutcome
    failure: object            # None, or a key of FAILURE_GAPS
    rejection_code: object     # the platform error code when the output was rejected


# Every runtime failure and the protocol gap reason its platform-side failed result carries.
FAILURE_GAPS = {"timeout": "timeout", "output_limit": "limit_reached", "spawn_failed": "adapter_error",
                "exit_nonzero": "adapter_error", "orphaned_output": "adapter_error", "cleanup_failed": "adapter_error",
                "rejected": "adapter_error", "isolation_unavailable": "adapter_error",
                "workdir_limit": "limit_reached"}


class AdapterRuntime:
    def __init__(self, entry_points=None, *, allow_unsupported_platform=False, isolation=None):
        """``isolation``: ``None`` (development; process separation only) or a policy dict such as
        ``isolation.DEFAULT_POLICY``. With a policy, every mechanism must be present (fail closed)."""
        if isolation is not None:
            if allow_unsupported_platform:
                raise RuntimeConfigError("isolation refuses the unsupported-platform escape hatch", code="unsupported_platform_refused")
            report = ISO.check()
            if not report["available"]:
                raise RuntimeConfigError("isolation_unavailable: missing " + ",".join(report["missing"]), code="isolation_unavailable")
            self.isolation_report = report
        self._isolation = None if isolation is None else dict(ISO.DEFAULT_POLICY, **isolation)
        if os.name not in SUPPORTED_PLATFORMS and not allow_unsupported_platform:
            raise RuntimeConfigError("the adapter runtime supports POSIX only: process-tree termination is not "
                                     "implemented on this platform (local development may opt in explicitly)", code="platform_unsupported")
        table = dict(APPROVED_ENTRY_POINTS if entry_points is None else entry_points)
        for name, entry in table.items():
            if name != entry.name:
                raise RuntimeConfigError("entry point table key must equal the entry name", code="entry_point_invalid")
            _check_entry(entry)
        self._entries = table

    def run(self, entry_name, job, registry, binding, profile=None):
        """Run ``job`` with an approved entry point and return a typed, validated ``RunReport``.

        A ``ca-adapter-protocol/0.2`` job (``protocol_v2.Job``) is validated with ``protocol_v2`` and the trusted
        provider ``profile``; a 0.1 job exactly as before."""
        v2 = isinstance(job, P2.Job)
        proto = P2 if v2 else P
        extra = (profile,) if v2 else ()
        entry = self._entries.get(entry_name)
        if entry is None:
            raise RuntimeConfigError("entry point is not approved", code="entry_point_unapproved")
        if entry.adapter_id != job.document["adapter_id"]:
            raise RuntimeConfigError("entry point does not implement the job's adapter", code="entry_point_mismatch")
        outcome = run_process(entry, canonical.canonical_bytes(job.document),
                              timeout_ms=job.limits["max_runtime_ms"], max_output_bytes=job.limits["max_output_bytes"],
                              isolation=self._isolation)
        failure, code = None, None
        if outcome.status != "exited":
            failure = outcome.status
        elif outcome.exit_code != 0:
            failure = "exit_nonzero"
        elif not outcome.workdir_removed:
            failure = "cleanup_failed"  # the run did not end cleanly: its output is not accepted
        else:
            try:
                accepted = proto.decode_result(outcome.stdout, job, registry, binding, *extra)
                return RunReport(accepted, outcome, None, None)
            except PlatformError as exc:
                failure, code = "rejected", exc.code
        accepted = proto.validate_result(proto.failed_result(job, FAILURE_GAPS[failure]), job, registry, binding,
                                         *extra)
        if code is not None and code not in E.ALL_CODES:  # defensive: codes are always registered
            code = E.RESULT_INVALID
        return RunReport(accepted, outcome, failure, code)
