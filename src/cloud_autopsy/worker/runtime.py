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
  killed. Windows: the child is killed; grandchildren are *not* guaranteed to be terminated there.
* **Controlled environment.** The child gets only ``PATH`` (a fixed system value), ``LC_ALL``,
  ``PYTHONIOENCODING``, ``PYTHONDONTWRITEBYTECODE`` and, on Windows, ``SYSTEMROOT``. Nothing is
  inherited: no database, cloud or platform credential variable reaches an adapter.
* **Controlled working directory**: a fresh private temporary directory per run, removed afterwards.
* **Structured failures**: every outcome maps to a typed ``ca-adapter-protocol/0.1`` result.

Not implemented or not verified (deferred to CA-MS-04; see docs/platform/ca-ms-03/implementation-record.md):
a separate OS identity per adapter, network isolation or egress allowlisting, file-system isolation
beyond the working directory, memory/CPU/process-count limits, seccomp or similar syscall filtering,
and any hostile-code containment. **Process separation is not a security sandbox**; adapters run with
the worker's own OS identity and can reach anything that identity can.
"""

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
from ..core.errors import PlatformError

ADAPTERS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "adapters")
SYNTHETIC_ADAPTER = os.path.join(ADAPTERS_DIR, "synthetic_adapter.py")
MAX_INPUT_BYTES = canonical.CEILING_BYTES
RUNTIME_CEILING_MS = 600_000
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
)}


class RuntimeConfigError(RuntimeError):
    """The entry-point table or a request is outside what the runtime will execute."""


def _check_entry(entry):
    script = os.path.realpath(entry.script)
    if os.path.dirname(script) != os.path.realpath(ADAPTERS_DIR) or not script.endswith(".py"):
        raise RuntimeConfigError("entry point script must be a .py file directly inside worker/adapters")
    if not os.path.isfile(script):
        raise RuntimeConfigError("entry point script does not exist")
    for arg in entry.args:
        if not isinstance(arg, str) or not arg.replace("_", "").isalnum() or not arg.isascii():
            raise RuntimeConfigError("entry point arguments must be fixed ASCII words")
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
    status: str            # exited | timeout | output_limit | spawn_failed
    exit_code: object      # int, or None when killed or never started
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


def run_process(entry, input_bytes, *, timeout_ms, max_output_bytes):
    """Run one approved entry point once; never raises for adapter misbehaviour."""
    script = _check_entry(entry)
    if not isinstance(input_bytes, bytes) or len(input_bytes) > MAX_INPUT_BYTES:
        raise RuntimeConfigError("input must be bytes within the canonical ceiling")
    timeout_ms = min(int(timeout_ms), RUNTIME_CEILING_MS)
    workdir = tempfile.mkdtemp(prefix="ca-adapter-")
    start = time.monotonic()
    argv = [sys.executable, "-I", "-S", "-B", script, *entry.args]
    kwargs = {"start_new_session": True} if os.name == "posix" else \
        {"creationflags": getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)}
    try:
        try:
            proc = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                    cwd=workdir, env=child_environment(), shell=False, close_fds=True, **kwargs)
        except OSError:
            return ProcessOutcome("spawn_failed", None, int((time.monotonic() - start) * 1000), b"", 0,
                                  _remove(workdir))
        out, out_over, out_count, err_count = [], threading.Event(), [0], [0]
        threads = [threading.Thread(target=_writer, args=(proc.stdin, input_bytes), daemon=True),
                   threading.Thread(target=_reader, args=(proc.stdout, max_output_bytes, out, out_over, out_count),
                                    daemon=True),
                   threading.Thread(target=_reader, args=(proc.stderr, 0, None, None, err_count), daemon=True)]
        for t in threads:
            t.start()
        deadline = start + timeout_ms / 1000
        status = "exited"
        while proc.poll() is None:
            if out_over.is_set():
                status = "output_limit"
                break
            if time.monotonic() >= deadline:
                status = "timeout"
                break
            time.sleep(_POLL_SECONDS)
        if status != "exited":
            _kill(proc)
        elif os.name == "posix":
            # The adapter exited: remove anything it left running in its process group. The group ID is
            # the child's PID, which is only reused once the group is empty (then this is a no-op).
            _kill(proc)
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            pass
        for t in threads:
            t.join(timeout=5)
        if status == "exited" and out_over.is_set():
            status = "output_limit"
        for stream in (proc.stdout, proc.stderr):
            try:
                stream.close()
            except OSError:
                pass
        exit_code = proc.returncode if status == "exited" else None
        return ProcessOutcome(status, exit_code, int((time.monotonic() - start) * 1000), b"".join(out),
                              err_count[0], _remove(workdir))
    except BaseException:
        _remove(workdir)
        raise


def _remove(workdir):
    shutil.rmtree(workdir, ignore_errors=True)
    return not os.path.exists(workdir)


@dataclass(frozen=True)
class RunReport:
    result: P.AcceptedResult   # always a typed protocol result (failed when the adapter misbehaved)
    outcome: ProcessOutcome
    failure: object            # None, or timeout | output_limit | spawn_failed | exit_nonzero | rejected
    rejection_code: object     # the platform error code when the output was rejected


_FAILURE_GAPS = {"timeout": "timeout", "output_limit": "limit_reached", "spawn_failed": "adapter_error",
                 "exit_nonzero": "adapter_error", "rejected": "adapter_error"}


class AdapterRuntime:
    def __init__(self, entry_points=None):
        table = dict(APPROVED_ENTRY_POINTS if entry_points is None else entry_points)
        for name, entry in table.items():
            if name != entry.name:
                raise RuntimeConfigError("entry point table key must equal the entry name")
            _check_entry(entry)
        self._entries = table

    def run(self, entry_name, job, registry, binding):
        """Run ``job`` with an approved entry point and return a typed, validated ``RunReport``."""
        entry = self._entries.get(entry_name)
        if entry is None:
            raise RuntimeConfigError("entry point is not approved")
        if entry.adapter_id != job.document["adapter_id"]:
            raise RuntimeConfigError("entry point does not implement the job's adapter")
        outcome = run_process(entry, canonical.canonical_bytes(job.document),
                              timeout_ms=job.limits["max_runtime_ms"], max_output_bytes=job.limits["max_output_bytes"])
        failure, code = None, None
        if outcome.status != "exited":
            failure = outcome.status
        elif outcome.exit_code != 0:
            failure = "exit_nonzero"
        else:
            try:
                accepted = P.decode_result(outcome.stdout, job, registry, binding)
                return RunReport(accepted, outcome, None, None)
            except PlatformError as exc:
                failure, code = "rejected", exc.code
        accepted = P.validate_result(P.failed_result(job, _FAILURE_GAPS[failure]), job, registry, binding)
        if code is not None and code not in E.ALL_CODES:  # defensive: codes are always registered
            code = E.RESULT_INVALID
        return RunReport(accepted, outcome, failure, code)
