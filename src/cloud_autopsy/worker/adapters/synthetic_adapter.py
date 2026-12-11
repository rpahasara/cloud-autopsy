"""Synthetic adapter process for ca-adapter-protocol/0.1 (CA-MS-03, ING-003). Synthetic data only.

Standalone on purpose: it imports only the standard library and nothing from the product package, as
an out-of-process adapter would. It reads one job document from standard input and writes one result
document to standard output. ``argv[1]`` selects a fixed behaviour; the runtime's entry-point table is
the only place that chooses it, never a manifest or payload. It contacts nothing: every resource it
returns is generated from the job.

Behaviours: ok, partial, failed (a valid failed acquisition with typed gaps), out_of_scope, wrong_tenant,
undeclared_operation, too_many, malformed, oversize, exit_nonzero, hang, hang_with_child, exit_with_child (a
valid result, then exit while a grandchild keeps standard output open), stderr_flood, probe, and contain
(CA-MS-04 P3/P4: bounded containment probes whose synthetic targets come from the test on standard input;
they exist to show that isolation denies them).
"""

import json
import os
import subprocess
import sys
import time


def open_descriptors():
    """Open descriptor numbers: /proc when readable, otherwise an fstat scan (isolation hides /proc)."""
    try:
        return sorted(int(f) for f in os.listdir("/proc/self/fd"))
    except OSError:
        pass
    found = []
    for fd in range(1024):
        try:
            os.fstat(fd)
            found.append(fd)
        except OSError:
            pass
    return found


def _attempt(action):
    try:
        action()
        return "allowed"
    except OSError as exc:
        return "denied:" + (errno_name(exc.errno) if exc.errno else type(exc).__name__)
    except MemoryError:
        return "denied:MemoryError"


def errno_name(number):
    import errno
    return errno.errorcode.get(number, str(number))


def contain(spec):
    """CA-MS-04 P3/P4 bounded containment probes. Each probe is attempted once and reported; none loops
    without a bound. ``spec`` comes from the test on standard input (synthetic paths and endpoints only)."""
    import socket
    report = {"isolation": os.environ.get("CA_ISOLATION"), "uid": os.getuid(), "fds": open_descriptors(),
              "read": {}, "write": {}, "connect": {}, "resolve": {}, "socket": {}}
    import stat
    report["socket_fds"] = [fd for fd in report["fds"] if _is_socket(fd, stat)]
    for path in spec.get("read", []):
        report["read"][path] = _attempt(lambda p=path: open(p, "rb").close())
    for path in spec.get("write", []):
        report["write"][path] = _attempt(lambda p=path: open(p, "wb").close())
    for host, port in spec.get("connect", []):
        report["connect"][f"{host}:{port}"] = _attempt(
            lambda h=host, p=port: socket.create_connection((h, p), timeout=2).close())
    for name in spec.get("resolve", []):
        report["resolve"][name] = _attempt(lambda n=name: socket.getaddrinfo(n, 53))
    for family in ("AF_INET", "AF_INET6", "AF_UNIX"):
        report["socket"][family] = _attempt(
            lambda f=family: socket.socket(getattr(socket, f), socket.SOCK_DGRAM).close())
    if spec.get("parent"):
        parent = os.getppid()  # the worker
        report["parent_environ"] = _attempt(lambda: open(f"/proc/{parent}/environ", "rb").close())
        report["ptrace_parent"] = _ptrace_attach(parent)
    if spec.get("signal_pid"):  # a harmless signal 0 to another process of the same uid (CA4-GPT-002)
        report["signal_target"] = _attempt(lambda: os.kill(int(spec["signal_pid"]), 0))
    if spec.get("signal_parent"):  # signal 0 to the worker that launched this adapter (CA-AIR-003 ISO-02)
        report["parent_pid"] = os.getppid()  # 0 inside a PID namespace whose parent is outside it (nsjail)
        report["signal_parent"] = (_attempt(lambda: os.kill(os.getppid(), 0)) if os.getppid() > 0
                                   else "not_addressable:parent_outside_pid_namespace")
    if spec.get("ptrace_pid"):  # a target that allows any tracer (PR_SET_PTRACER_ANY), so Yama is not the cause
        report["ptrace_target"] = _ptrace_attach(int(spec["ptrace_pid"]))
    if spec.get("fill"):  # bounded: count files of size bytes each, in the working directory (CA4-GPT-002)
        count, size = (int(v) for v in spec["fill"])
        def fill():
            for n in range(count):
                with open(f"fill-{n}", "wb") as fh:
                    fh.write(b"\x01" * size)  # written blocks, not a sparse file
        report["fill"] = _attempt(fill)
    if spec.get("threads_held"):  # bounded: threads that stay alive until all were attempted
        import threading
        release, started = threading.Event(), []
        def start_held():
            for _ in range(int(spec["threads_held"])):
                worker = threading.Thread(target=release.wait, daemon=True)
                try:
                    worker.start()
                except RuntimeError as exc:  # "can't start new thread": the address-space limit was reached
                    raise MemoryError from exc
                started.append(worker)
        report["threads_held"] = _attempt(start_held)
        report["threads_started"] = len(started)
        release.set()
        for worker in started:
            worker.join()
    if spec.get("setuid"):
        def setuid_file():
            with open("setuid-probe", "wb"):
                pass
            os.chmod("setuid-probe", 0o4755)
        report["setuid_file"] = _attempt(setuid_file)
    if spec.get("spawn"):
        report["spawn"] = _attempt(lambda: subprocess.run([sys.executable, "-c", "pass"], check=True, timeout=5))
        report["fork"] = _attempt(_fork_once)
    if spec.get("memory_mb"):
        held = []
        def allocate():
            for _ in range(int(spec["memory_mb"]) // 16):  # bounded: at most memory_mb
                held.append(bytearray(16 * 1024 * 1024))
        report["memory"] = _attempt(allocate)
        held.clear()
    if spec.get("descriptors"):
        opened = []
        def open_many():
            for _ in range(int(spec["descriptors"])):  # bounded
                opened.append(os.open(os.devnull, os.O_RDONLY))
        report["descriptors"] = _attempt(open_many)
        report["descriptors_opened"] = len(opened)
        for fd in opened:
            os.close(fd)
    if spec.get("threads"):
        import threading
        workers = [threading.Thread(target=lambda: None) for _ in range(int(spec["threads"]))]
        report["threads"] = _attempt(lambda: [w.start() for w in workers] and [w.join() for w in workers])
    if spec.get("cpu_seconds"):
        deadline = time.monotonic() + float(spec["cpu_seconds"])  # bounded busy loop; the CPU limit should end it
        while time.monotonic() < deadline:
            pass
        report["cpu"] = "completed"
    return report


def memfd_program():
    """A minimal static x86_64 ELF (no interpreter, no libraries): it calls ``socket(AF_INET, SOCK_STREAM)`` once
    and writes one JSON line saying whether the kernel allowed it, then exits 0. Used only by the CA-AIR-003
    ISO-01 probe, to show both that code ran from an anonymous memory file and which confinement it ran under."""
    import struct
    ok, no = b'{"exec": "memfd", "socket": "allowed"}\n', b'{"exec": "memfd", "socket": "refused"}\n'
    n = len(ok)
    code = (b"\xb8\x29\x00\x00\x00" b"\xbf\x02\x00\x00\x00" b"\xbe\x01\x00\x00\x00" b"\x31\xd2" b"\x0f\x05"
            b"\x48\x85\xc0" b"\x78\x09"                       # test rax, rax; js refused
            + b"\x48\x8d\x35" + struct.pack("<i", 66 - 31)      # lea rsi, [rip + allowed]
            + b"\xeb\x07"                                         # jmp write
            + b"\x48\x8d\x35" + struct.pack("<i", 66 + n - 40)  # refused: lea rsi, [rip + refused]
            + b"\xb8\x01\x00\x00\x00" b"\xbf\x01\x00\x00\x00" + b"\xba" + struct.pack("<I", n) + b"\x0f\x05"
            + b"\xb8\x3c\x00\x00\x00" b"\x31\xff" b"\x0f\x05")   # write(1, rsi, n); exit(0)
    assert len(code) == 66
    base, start = 0x400000, 64 + 56
    body = code + ok + no
    ehdr = struct.pack("<4sBBBBB7xHHIQQQIHHHHHH", b"\x7fELF", 2, 1, 1, 0, 0, 2, 0x3E, 1, base + start, 64, 0, 0,
                       64, 56, 1, 0, 0, 0)
    phdr = struct.pack("<IIQQQQQQ", 1, 5, 0, base, base, start + len(body), start + len(body), 0x1000)
    return ehdr + phdr + body


def exec_memfd(spec):
    """CA-AIR-003 ISO-01/ISO-03: create an anonymous memory file, write ``memfd_program`` into it and execute
    it by descriptor (``fexecve``, i.e. ``execveat`` with ``AT_EMPTY_PATH``) or through ``/proc/self/fd``.
    Returns only if a step was refused; a successful exec replaces this process."""
    import platform
    if platform.machine() != "x86_64":
        return "not_applicable:arch"
    try:
        fd = os.memfd_create("ca-probe", 0)
    except OSError as exc:
        return "denied:memfd_create:" + errno_name(exc.errno)
    os.write(fd, memfd_program())
    sys.stdout.flush()
    try:
        if spec.get("exec_memfd") == "proc":
            os.execv(f"/proc/self/fd/{fd}", ["memfd"])
        os.execve(fd, ["memfd"], {})
    except OSError as exc:
        return "denied:exec:" + errno_name(exc.errno)


def exec_probe(spec):
    """Replace this process by ``exec_argv``, or by a script it writes into its working directory
    (``exec_written``). A successful exec never returns: the new program's output is the result."""
    if spec.get("exec_written"):
        path = os.path.join(os.getcwd(), "written-by-adapter.py")
        with open(path, "w", encoding="ascii") as fh:
            # One interpreter option only: Linux passes everything after the interpreter as a single argument.
            fh.write(f"#!{sys.executable} -I\nprint('{{\"exec\": \"executed_written_file\"}}')\n")
        os.chmod(path, 0o700)
        argv = [path]
    else:
        argv = [str(a) for a in spec["exec_argv"]]
    sys.stdout.flush()
    try:
        os.execv(argv[0], argv)
    except OSError as exc:
        return "denied:" + errno_name(exc.errno)


def _ptrace_attach(pid):
    """PTRACE_ATTACH then detach; reports the errno of a refusal."""
    import ctypes
    libc = ctypes.CDLL(None, use_errno=True)
    libc.ptrace.restype = ctypes.c_long
    if libc.ptrace(ctypes.c_long(16), ctypes.c_long(pid), None, None) == 0:
        libc.ptrace(ctypes.c_long(17), ctypes.c_long(pid), None, None)  # PTRACE_DETACH
        return "allowed"
    return "denied:" + errno_name(ctypes.get_errno())


def _is_socket(fd, stat):
    try:
        return stat.S_ISSOCK(os.fstat(fd).st_mode)
    except OSError:
        return False


def _fork_once():
    pid = os.fork()
    if pid == 0:
        os._exit(0)
    os.waitpid(pid, 0)


def resources(job):
    out = []
    types = job["resource_types"]
    for ns in job["sub_scopes"]:
        if "k8s.core.pod" in types:
            out.append({"type": "k8s.core.pod", "operation": "k8s.list_pods",
                        "native": {"metadata": {"uid": f"pod-{ns}-0001", "namespace": ns, "name": "api-0"},
                                   "status": {"phase": "Running"},
                                   "spec": {"containers": [{"name": "app", "env": [{"name": "TOKEN", "value": "synthetic"}]}]}}})
        if "k8s.core.configMap" in types:
            out.append({"type": "k8s.core.configMap", "operation": "k8s.list_configmaps",
                        "native": {"metadata": {"uid": f"cm-{ns}-0001", "namespace": ns, "name": "limits"},
                                   "data": {"memory": "64Mi"}}})
    if "k8s.core.node" in types:
        out.append({"type": "k8s.core.node", "operation": "k8s.list_nodes",
                    "native": {"metadata": {"uid": "node-0001", "name": "node-1"}}})
    return out


def coverage(job):
    cov = []
    for t in job["resource_types"]:
        if t == "k8s.core.node":
            cov.append({"type": t, "sub_scope": None, "basis": "full_scan"})
        else:
            cov.extend({"type": t, "sub_scope": ns, "basis": "full_scan"} for ns in job["sub_scopes"])
    return cov


def envelope(job, status, res, cov, gaps):
    return {"contract_version": job["contract_version"], "kind": "result", "job_id": job["job_id"],
            "tenant_id": job["tenant_id"], "binding_id": job["binding_id"], "adapter_id": job["adapter_id"],
            "adapter_version": job["adapter_version"], "manifest_digest": job["manifest_digest"], "status": status,
            "resources": res, "coverage": cov, "gaps": gaps}


def emit(doc):
    sys.stdout.buffer.write(json.dumps(doc, sort_keys=True, separators=(",", ":")).encode("utf-8"))
    sys.stdout.buffer.flush()


def main(mode):
    job = json.loads(sys.stdin.buffer.read().decode("utf-8"))
    if mode == "ok":
        emit(envelope(job, "complete", resources(job), coverage(job), []))
    elif mode == "partial":
        res = [r for r in resources(job) if r["type"] != "k8s.core.configMap"]
        cov = [c for c in coverage(job) if c["type"] != "k8s.core.configMap"]
        gaps = [{"type": "k8s.core.configMap", "sub_scope": ns, "reason": "throttled"} for ns in job["sub_scopes"]]
        emit(envelope(job, "partial", res, cov, gaps))
    elif mode == "failed":
        gaps = [{"type": t, "sub_scope": None if t == "k8s.core.node" else ns, "reason": "permission_denied"}
                for t in job["resource_types"] for ns in ((None,) if t == "k8s.core.node" else job["sub_scopes"])]
        emit(envelope(job, "failed", [], [], gaps))
    elif mode == "out_of_scope":
        res = resources(job) + [{"type": "k8s.core.pod", "operation": "k8s.list_pods",
                                 "native": {"metadata": {"uid": "pod-x", "namespace": "kube-system"}}}]
        emit(envelope(job, "complete", res, coverage(job), []))
    elif mode == "wrong_tenant":
        doc = envelope(job, "complete", resources(job), coverage(job), [])
        doc["tenant_id"] = "99999999-9999-4999-8999-999999999999"
        emit(doc)
    elif mode == "undeclared_operation":
        res = [dict(r, operation="k8s.watch_secrets") for r in resources(job)]
        emit(envelope(job, "complete", res, coverage(job), []))
    elif mode == "too_many":
        res = [{"type": "k8s.core.node", "operation": "k8s.list_nodes",
                "native": {"metadata": {"uid": f"node-{n:05d}"}}} for n in range(job["limits"]["max_resources"] + 1)]
        emit(envelope(job, "complete", res, coverage(job), []))
    elif mode == "malformed":
        sys.stdout.buffer.write(b'{"contract_version": "ca-adapter-protocol/0.1", "kind": ')
    elif mode == "oversize":
        chunk = b"x" * 65536
        for _ in range(64):
            sys.stdout.buffer.write(chunk)
    elif mode == "exit_nonzero":
        sys.stderr.write("synthetic failure\n")
        return 3
    elif mode == "hang":
        time.sleep(3600)
    elif mode == "hang_with_child":
        child = subprocess.Popen([sys.executable, "-I", "-S", "-c", "import time; time.sleep(3600)"])
        sys.stdout.buffer.write(f"{child.pid}\n".encode("ascii"))
        sys.stdout.buffer.flush()
        time.sleep(3600)
    elif mode == "exit_with_child":
        subprocess.Popen([sys.executable, "-I", "-S", "-c", "import time; time.sleep(30)"])
        emit(envelope(job, "complete", resources(job), coverage(job), []))
    elif mode == "stderr_flood":
        for _ in range(256):
            sys.stderr.write("e" * 4096)
        emit(envelope(job, "complete", resources(job), coverage(job), []))
    elif mode == "probe":
        with open("probe.txt", "w", encoding="ascii") as fh:
            fh.write("written in the per-run working directory")
        fds = open_descriptors()
        emit({"env": sorted(os.environ), "cwd": os.getcwd(), "argv": sys.argv[1:], "stdin_closed": True, "fds": fds})
    elif mode == "contain":
        report = contain(job)
        if job.get("exec_memfd"):
            report["exec"] = exec_memfd(job)  # returns only if the exec was refused
        elif job.get("exec_argv") or job.get("exec_written"):
            report["exec"] = exec_probe(job)  # returns only if the exec was refused
        emit(report)
    else:
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else ""))
