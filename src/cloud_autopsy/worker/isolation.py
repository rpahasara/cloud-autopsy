"""First-party adapter isolation launcher (CA-MS-04 P3/P4; ING-003 deferred scope). Linux only; synthetic only.

STATUS: evaluation prototype under F-2 X-EVAL (TR-02). It uses only the Python standard library (``ctypes``,
``resource``) and kernel interfaces; it admits no runtime dependency and is not a sandbox approval. It is
not hostile-code containment verified by a specialist.

The runtime starts ``python -I -S -B isolation.py <policy-json> -- <adapter argv>``. Before ``execve`` of the
adapter, in the child, the launcher:

1. refuses to continue as root or with any effective, permitted or ambient capability (fail closed);
2. sets resource limits: address space, CPU seconds, open descriptors, file size, no core dumps;
3. sets ``umask 077``, ``PR_SET_PDEATHSIG`` (the adapter dies with the worker) and non-dumpable;
4. sets ``no_new_privs`` (no privilege gain through exec of set-id or file-capability binaries);
5. applies a Landlock ruleset: read-only on the interpreter's directory and prefix, system libraries and the
   adapters directory; execute only on the interpreter file itself and the ELF loader (CA4-GPT-002: not on
   a whole directory, and never on the working directory, so a file the adapter writes cannot be executed);
   read-write without execute on the private working directory; ``/dev/null``; nothing else, so worker or
   database credential files, the home directory, ``/proc`` and ``/tmp`` are unreachable. On ABI 4 or later
   all TCP bind and connect is also denied; on ABI 6 or later signals to, and abstract Unix sockets of,
   processes outside the sandbox are refused too (scoping);
6. installs a seccomp filter: a foreign architecture or x32 call kills the process; ``socket`` and
   ``socketpair`` (every family, so no TCP, UDP, DNS or Unix-socket database endpoint), process creation
   (``fork``, ``vfork``, ``clone`` without ``CLONE_THREAD``; ``clone3`` reports ENOSYS so threads still
   work), ``ptrace``, ``process_vm_*``, ``bpf``, ``perf_event_open``, ``userfaultfd``, ``io_uring_setup``,
   ``unshare``, ``setns``, ``mount``, the key-ring calls, ``tkill``, the pidfd calls, and ``memfd_create``,
   ``memfd_secret`` and ``execveat`` (CA-AIR-003 ISO-01/ISO-03: Landlock mediates paths, so it does not stop
   executing an anonymous memory file by descriptor; the launcher's own ``execve`` stays allowed) fail with
   EPERM, and
   ``kill``, ``tgkill`` and the signal-queue calls are allowed only towards the adapter's own process
   (CA4-GPT-002: no signal to the worker or any other process of the same uid, on every Landlock ABI);
7. verifies what it applied (``PR_GET_NO_NEW_PRIVS``, ``PR_GET_SECCOMP``, a refused socket), then
   ``execve``s the adapter with only the runtime's fixed environment.

Any failure exits with ``EXIT_ISOLATION_FAILED`` before the adapter runs; the runtime maps it to the typed
``isolation_unavailable`` failure. A dedicated per-adapter OS identity is NOT provided: the runtime must be
able to signal, time out and clean up the adapter, which a different uid prevents without a privileged
supervisor (CA4-GPT-002; see the TR-02 comparison with nsjail). The adapter keeps the worker's uid, which is
why Landlock, seccomp and the descriptor policy carry the separation. Per adapter, memory (and with it the
number of threads, each reserving stack address space), CPU, descriptors and file size are limited here;
the runtime bounds the working directory's total size and file count (``workdir_bytes``, ``workdir_files``)
by watching it and stopping the adapter. The aggregate of concurrent adapters is bounded only by the
worker's concurrency: no cgroup is used.

``mechanisms`` (evaluation only, CA4-GPT-002 and AT-10): a policy may apply a subset of ``nnp``,
``landlock``, ``seccomp`` and ``rlimits`` only together with ``"evaluation": true``, so that a test can show
which mechanism causes a refusal. Landlock and seccomp both need ``nnp``. The runtime never sets it.
"""

import ctypes
import errno
import json
import os
import platform
import sys

EXIT_ISOLATION_FAILED = 121
MIB = 1024 * 1024

PR_SET_PDEATHSIG, PR_SET_DUMPABLE, PR_GET_SECCOMP, PR_SET_SECCOMP = 1, 4, 21, 22
PR_SET_NO_NEW_PRIVS, PR_GET_NO_NEW_PRIVS = 38, 39
SECCOMP_MODE_FILTER = 2
LANDLOCK_CREATE, LANDLOCK_ADD_RULE, LANDLOCK_RESTRICT = 444, 445, 446
CLONE_THREAD = 0x10000

# Per-architecture audit identifier and system-call numbers (from the kernel's syscall tables).
ARCHES = {
    "x86_64": dict(audit=0xC000003E, socket=41, socketpair=53, clone=56, fork=57, vfork=58, clone3=435,
                   ptrace=101, process_vm_readv=310, process_vm_writev=311, bpf=321, perf_event_open=298,
                   userfaultfd=323, io_uring_setup=425, unshare=272, setns=308, mount=165, keyctl=250,
                   add_key=248, request_key=249, kill=62, tkill=200, tgkill=234, rt_sigqueueinfo=129,
                   rt_tgsigqueueinfo=297, pidfd_send_signal=424, pidfd_open=434, pidfd_getfd=438,
                   memfd_create=319, memfd_secret=447, execveat=322),
    "aarch64": dict(audit=0xC00000B7, socket=198, socketpair=199, clone=220, fork=None, vfork=None, clone3=435,
                    ptrace=117, process_vm_readv=270, process_vm_writev=271, bpf=280, perf_event_open=241,
                    userfaultfd=282, io_uring_setup=425, unshare=97, setns=268, mount=40, keyctl=219,
                    add_key=217, request_key=218, kill=129, tkill=130, tgkill=131, rt_sigqueueinfo=138,
                    rt_tgsigqueueinfo=240, pidfd_send_signal=424, pidfd_open=434, pidfd_getfd=438,
                    memfd_create=279, memfd_secret=447, execveat=281),
}
# The ELF program interpreter: execve opens it for execution, so Landlock must allow executing that one file.
ELF_INTERPRETERS = {"x86_64": "/lib64/ld-linux-x86-64.so.2", "aarch64": "/lib/ld-linux-aarch64.so.1"}

DENIED = ("socket", "socketpair", "fork", "vfork", "ptrace", "process_vm_readv", "process_vm_writev", "bpf",
          "perf_event_open", "userfaultfd", "io_uring_setup", "unshare", "setns", "mount", "keyctl", "add_key",
          "request_key", "tkill", "pidfd_send_signal", "pidfd_open", "pidfd_getfd", "memfd_create", "memfd_secret",
          "execveat")
# Allowed only when the first argument (the target process) is the adapter's own process.
SELF_ONLY = ("kill", "tgkill", "rt_sigqueueinfo", "rt_tgsigqueueinfo")
MECHANISMS = ("nnp", "landlock", "seccomp", "rlimits")

DEFAULT_POLICY = {"memory_bytes": 512 * MIB, "cpu_seconds": 10, "nofile": 32, "fsize_bytes": 16 * MIB,
                  "workdir_bytes": 64 * MIB, "workdir_files": 1024}


class IsolationError(RuntimeError):
    pass


def _libc():
    libc = ctypes.CDLL(None, use_errno=True)
    libc.syscall.restype = ctypes.c_long
    return libc


def _capabilities():
    caps = {}
    with open("/proc/self/status", encoding="ascii") as fh:
        for line in fh:
            key, _, value = line.partition(":")
            if key in ("CapEff", "CapPrm", "CapAmb"):
                caps[key] = int(value.strip(), 16)
    return caps


def landlock_abi(libc=None):
    """The kernel's Landlock ABI version, or 0 when Landlock is not available."""
    libc = libc or _libc()
    abi = libc.syscall(LANDLOCK_CREATE, None, ctypes.c_size_t(0), ctypes.c_uint32(1))
    return abi if abi > 0 else 0


def check():
    """Pre-flight, in the worker: is every required mechanism present? Never raises."""
    report = {"platform": sys.platform, "arch": platform.machine(), "landlock_abi": 0, "seccomp": False,
              "non_root": False, "no_capabilities": False, "missing": [], "available": False}
    if not sys.platform.startswith("linux"):
        report["missing"].append("linux")
        return report
    if platform.machine() not in ARCHES:
        report["missing"].append("supported_architecture")
    try:
        libc = _libc()
        report["landlock_abi"] = landlock_abi(libc)
        report["seccomp"] = libc.prctl(PR_GET_SECCOMP, 0, 0, 0, 0) >= 0
        report["non_root"] = os.geteuid() != 0
        report["no_capabilities"] = not any(_capabilities().values())
    except (OSError, ValueError, AttributeError):
        pass
    for key in ("seccomp", "non_root", "no_capabilities"):
        if not report[key]:
            report["missing"].append(key)
    if report["landlock_abi"] < 1:
        report["missing"].append("landlock")
    report["available"] = not report["missing"]
    return report


class _SockFilter(ctypes.Structure):
    _fields_ = [("code", ctypes.c_ushort), ("jt", ctypes.c_ubyte), ("jf", ctypes.c_ubyte), ("k", ctypes.c_uint32)]


class _SockFprog(ctypes.Structure):
    _fields_ = [("len", ctypes.c_ushort), ("filter", ctypes.POINTER(_SockFilter))]


_LD, _JEQ, _JGE, _JSET, _RET = 0x20, 0x15, 0x35, 0x45, 0x06
_ALLOW, _KILL, _ERRNO = 0x7FFF0000, 0x80000000, 0x00050000


def seccomp_program(arch, self_pid=None):
    """The BPF program (list of (code, jt, jf, k)) for ``arch``; pure, for review and tests. ``self_pid``: the
    only process the signal calls may target (default: the calling process)."""
    nrs = ARCHES[arch]
    self_pid = os.getpid() if self_pid is None else int(self_pid)
    if self_pid <= 0:
        raise IsolationError("seccomp_pid")
    prog = [(_LD, 0, 0, 4), (_JEQ, 1, 0, nrs["audit"]), (_RET, 0, 0, _KILL),
            (_LD, 0, 0, 0), (_JGE, 0, 1, 0x40000000), (_RET, 0, 0, _KILL)]
    for name in DENIED:
        if nrs[name] is not None:
            prog += [(_JEQ, 0, 1, nrs[name]), (_RET, 0, 0, _ERRNO | errno.EPERM)]
    for name in SELF_ONLY:  # the target pid is the first argument (low 32 bits at offset 16)
        prog += [(_JEQ, 0, 4, nrs[name]), (_LD, 0, 0, 16), (_JEQ, 1, 0, self_pid),
                 (_RET, 0, 0, _ERRNO | errno.EPERM), (_RET, 0, 0, _ALLOW)]
    prog += [(_JEQ, 0, 1, nrs["clone3"]), (_RET, 0, 0, _ERRNO | errno.ENOSYS)]
    prog += [(_JEQ, 0, 4, nrs["clone"]), (_LD, 0, 0, 16), (_JSET, 0, 1, CLONE_THREAD),
             (_RET, 0, 0, _ALLOW), (_RET, 0, 0, _ERRNO | errno.EPERM)]
    prog += [(_RET, 0, 0, _ALLOW)]
    return prog


def _install_seccomp(libc, arch):
    prog = seccomp_program(arch, os.getpid())  # the launcher's pid is the adapter's after execve
    filters = (_SockFilter * len(prog))(*[_SockFilter(c, jt, jf, k) for c, jt, jf, k in prog])
    fprog = _SockFprog(len(prog), filters)
    if libc.prctl(PR_SET_SECCOMP, SECCOMP_MODE_FILTER, ctypes.byref(fprog), 0, 0) != 0:
        raise IsolationError("seccomp")


class _RulesetAttr(ctypes.Structure):
    _fields_ = [("fs", ctypes.c_uint64), ("net", ctypes.c_uint64), ("scoped", ctypes.c_uint64)]


class _PathBeneath(ctypes.Structure):
    _pack_ = 1
    _fields_ = [("allowed", ctypes.c_uint64), ("parent_fd", ctypes.c_int32)]


_EXECUTE, _WRITE_FILE, _READ_FILE, _READ_DIR = 1, 2, 4, 8


def _install_landlock(libc, abi, read_exec, read_only, read_write, files_rw):
    handled = (1 << 13) - 1
    if abi >= 2:
        handled |= 1 << 13  # REFER
    if abi >= 3:
        handled |= 1 << 14  # TRUNCATE
    if abi >= 5:
        handled |= 1 << 15  # IOCTL_DEV
    # ABI 4: handle (deny) TCP bind and connect. ABI 6: scope abstract Unix sockets (1) and signals (2) to the
    # sandbox, so no process outside it can be signalled or reached that way.
    attr = _RulesetAttr(handled, 3 if abi >= 4 else 0, 3 if abi >= 6 else 0)
    size = 24 if abi >= 6 else 16 if abi >= 4 else 8
    ruleset = libc.syscall(LANDLOCK_CREATE, ctypes.byref(attr), ctypes.c_size_t(size), ctypes.c_uint32(0))
    if ruleset < 0:
        raise IsolationError("landlock_create")
    file_rights = _READ_FILE | _WRITE_FILE | _EXECUTE | (handled & ((1 << 14) | (1 << 15)))
    try:
        rules = [(p, _EXECUTE | _READ_FILE | _READ_DIR) for p in read_exec]
        rules += [(p, _READ_FILE | _READ_DIR) for p in read_only]
        rules += [(p, handled & ~_EXECUTE) for p in read_write]  # never execute what the adapter writes
        rules += [(p, _READ_FILE | _WRITE_FILE) for p in files_rw]
        for path, rights in rules:
            try:
                fd = os.open(path, os.O_PATH | os.O_CLOEXEC)
            except FileNotFoundError:
                continue
            try:
                if not os.path.isdir(path):
                    rights &= file_rights
                rule = _PathBeneath(rights, fd)
                if libc.syscall(LANDLOCK_ADD_RULE, ctypes.c_int(ruleset), ctypes.c_int(1), ctypes.byref(rule),
                                ctypes.c_uint32(0)) != 0:
                    raise IsolationError("landlock_rule")
            finally:
                os.close(fd)
        if libc.syscall(LANDLOCK_RESTRICT, ctypes.c_int(ruleset), ctypes.c_uint32(0)) != 0:
            raise IsolationError("landlock_restrict")
    finally:
        os.close(ruleset)


def _apply_limits(policy):
    import resource
    limits = [(resource.RLIMIT_AS, policy["memory_bytes"]), (resource.RLIMIT_NOFILE, policy["nofile"]),
              (resource.RLIMIT_FSIZE, policy["fsize_bytes"]), (resource.RLIMIT_CORE, 0)]
    for which, value in limits:
        resource.setrlimit(which, (value, value))
    cpu = policy["cpu_seconds"]
    resource.setrlimit(resource.RLIMIT_CPU, (cpu, cpu + 1))  # SIGXCPU at the soft limit, SIGKILL at the hard


def mechanisms(policy):
    """The mechanisms to apply: all of them, or an evaluation-only subset (see the module docstring)."""
    chosen = tuple(policy.get("mechanisms", MECHANISMS))
    if set(chosen) - set(MECHANISMS) or len(set(chosen)) != len(chosen):
        raise IsolationError("mechanisms")
    if set(chosen) != set(MECHANISMS) and policy.get("evaluation") is not True:
        raise IsolationError("mechanisms_subset_needs_evaluation")
    if {"landlock", "seccomp"} & set(chosen) and "nnp" not in chosen:
        raise IsolationError("mechanisms_need_nnp")
    return tuple(m for m in MECHANISMS if m in chosen)


def launch(policy, target):
    """Apply every control, verify it, then exec ``target``. Returns only by raising."""
    arch = platform.machine()
    if not sys.platform.startswith("linux") or arch not in ARCHES:
        raise IsolationError("platform")
    if os.geteuid() == 0 or any(_capabilities().values()):
        raise IsolationError("privileged")
    libc = _libc()
    abi = landlock_abi(libc)
    if abi < 1:
        raise IsolationError("landlock_unavailable")
    applied = mechanisms(policy)
    workdir = os.path.realpath(policy["workdir"])
    interpreter = os.path.realpath(target[0])
    if "rlimits" in applied:
        _apply_limits(policy)
    os.umask(0o077)
    if libc.prctl(PR_SET_PDEATHSIG, 9, 0, 0, 0) != 0 or libc.prctl(PR_SET_DUMPABLE, 0, 0, 0, 0) != 0:
        raise IsolationError("prctl")
    if "nnp" in applied and libc.prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0) != 0:
        raise IsolationError("no_new_privs")
    if "landlock" in applied:
        read_only = [os.path.realpath(sys.base_prefix), os.path.dirname(interpreter), "/usr", "/lib", "/lib64",
                     "/etc/ld.so.cache", os.path.realpath(policy["adapters_dir"])]
        loader = os.path.realpath(ELF_INTERPRETERS[arch])
        if not os.path.isfile(loader) or not os.path.isfile(interpreter):
            raise IsolationError("elf_interpreter_missing")
        _install_landlock(libc, abi, [interpreter, loader], read_only, [workdir], ["/dev/null"])
    if "seccomp" in applied:
        _install_seccomp(libc, arch)
    if ("nnp" in applied and libc.prctl(PR_GET_NO_NEW_PRIVS, 0, 0, 0, 0) != 1) or \
            ("seccomp" in applied and libc.prctl(PR_GET_SECCOMP, 0, 0, 0, 0) != 2):
        raise IsolationError("verification")
    if "seccomp" in applied:
        import socket
        try:
            socket.socket(socket.AF_INET, socket.SOCK_STREAM).close()
            raise IsolationError("verification_socket")
        except PermissionError:
            pass
    os.chdir(workdir)
    env = dict(os.environ)
    env["TMPDIR"] = workdir
    env["CA_ISOLATION"] = ",".join(f"landlock{abi}" if m == "landlock" else m
                                   for m in ("nnp", "seccomp", "landlock", "rlimits") if m in applied)
    os.execve(interpreter, [interpreter, *target[1:]], env)


def main(argv):
    try:
        sep = argv.index("--")
        policy = dict(DEFAULT_POLICY, **json.loads(argv[1]))
        target = argv[sep + 1:]
        if sep != 2 or not target or not isinstance(policy.get("workdir"), str):
            raise IsolationError("usage")
        launch(policy, target)
    except BaseException as exc:  # noqa: BLE001 - fail closed before the adapter runs
        # A fixed stage token only (never a path, value or message) on stderr, which the runtime counts and
        # discards; tests and operators run the launcher directly to read it.
        stage = str(exc) if isinstance(exc, IsolationError) else type(exc).__name__
        if isinstance(exc, OSError) and exc.errno:
            stage += ":" + errno.errorcode.get(exc.errno, str(exc.errno))
        try:
            os.write(2, f"ca-isolation-failed: {stage}\n".encode("ascii", "replace"))
        except OSError:
            pass
        os._exit(EXIT_ISOLATION_FAILED)
    return EXIT_ISOLATION_FAILED


if __name__ == "__main__":
    sys.exit(main(sys.argv))
