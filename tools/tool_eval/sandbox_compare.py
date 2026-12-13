"""TR-02: nsjail 3.6 compared with the first-party isolation prototype (CA-MS-04 E-1 evaluation; synthetic only).

Runs in the disposable runner of the scratch workflow, after ``evaluate.py gate-nsjail`` permitted execution.
The same bounded probes of the first-party synthetic adapter (``contain`` mode) run three ways:

* ``none``: no isolation, the positive control (each refusal elsewhere must be absent here);
* ``first_party``: ``worker/isolation.py`` through the runtime (Landlock, seccomp, rlimits, no_new_privs, the
  worker's uid, working-directory budget watched by the runtime);
* ``nsjail``: nsjail as root (sudo), dropping to uid/gid 65534 without a user namespace (a distinct OS
  identity), new mount, PID, network, IPC and UTS namespaces, read-only binds of the interpreter and system
  libraries, a size-limited tmpfs working directory, rlimits, cgroup v2 limits when available, and a kafel
  seccomp policy.

Probes target a credential file owned by the worker's uid (bind-mounted read-only into the jail, so only the
identity can refuse it), a listener on the host's loopback, a same-uid target process that admits any tracer,
process creation, executing a written file and an anonymous memory file (CA-AIR-003 ISO-01), signalling the
launching parent (ISO-02), filling the working directory, memory and threads. Every probe is
bounded. Output: one JSON document (``--out``) and a Markdown table on standard output. Nothing here is an
approval of nsjail or of the prototype.
"""

import argparse
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))

from cloud_autopsy.worker import isolation as ISO  # noqa: E402
from cloud_autopsy.worker import runtime as RT  # noqa: E402

CONTAIN = RT.APPROVED_ENTRY_POINTS["synthetic-probe-contain"]
NOBODY = 65534
MIB = 1024 * 1024
TARGET_CODE = ("import ctypes, time\n"
               "ctypes.CDLL(None).prctl(0x59616d61, ctypes.c_ulong(2**64 - 1), 0, 0, 0)\n"
               "print('ready', flush=True)\n"
               "time.sleep(300)\n")
KAFEL_POLICIES = [
    ("deny_sockets_tracing_and_processes",
     "ERRNO(1) { socket, socketpair, ptrace, process_vm_readv, process_vm_writev, bpf, perf_event_open, "
     "userfaultfd, io_uring_setup, unshare, setns, mount, keyctl, add_key, request_key, fork, vfork, "
     "clone { (clone_flags & 0x10000) == 0 } } DEFAULT ALLOW"),
    ("deny_sockets_and_tracing_without_clone_filter",
     "ERRNO(1) { socket, socketpair, ptrace, process_vm_readv, process_vm_writev, bpf, perf_event_open, "
     "userfaultfd, io_uring_setup, unshare, setns, mount, keyctl, add_key, request_key, fork, vfork } "
     "DEFAULT ALLOW"),
]


def nsjail_argv(nsjail, policy, secret_dir, workdir_bytes, cgroups):
    base = os.path.realpath(sys.base_prefix)
    argv = ["sudo", "-n", nsjail, "--mode", "o", "--quiet", "--disable_clone_newuser",
            "--user", str(NOBODY), "--group", str(NOBODY), "--hostname", "ca-jail",
            "--time_limit", "20", "--rlimit_as", "512", "--rlimit_cpu", "10", "--rlimit_nofile", "32",
            "--rlimit_fsize", "16", "--rlimit_core", "0",
            "-R", "/usr", "-R", "/lib", "-R", "/lib64", "-R", "/etc/ld.so.cache", "-R", base,
            "-R", os.path.dirname(CONTAIN.script), "-R", secret_dir, "-B", "/dev/null",
            "-m", f"none:/work:tmpfs:size={workdir_bytes}", "--cwd", "/work",
            "--env", "PYTHONDONTWRITEBYTECODE=1", "--env", "TMPDIR=/work", "--env", "CA_ISOLATION=nsjail",
            "--seccomp_string", policy]
    if cgroups:
        argv += ["--use_cgroupv2", "--cgroupv2_mount", "/sys/fs/cgroup", "--cgroup_pids_max", "32",
                 "--cgroup_mem_max", str(512 * MIB)]
    return argv + ["--", os.path.realpath(sys.executable), "-I", "-S", "-B", CONTAIN.script, *CONTAIN.args]


def run_nsjail(prefix, spec):
    done = subprocess.run(prefix, input=json.dumps(spec).encode(), capture_output=True, timeout=60)
    try:
        report = json.loads(done.stdout)
    except ValueError:
        report = None
    return {"exit": done.returncode, "report": report, "stdout_tail": done.stdout[-200:].decode("utf-8", "replace"),
            "stderr_tail": done.stderr[-600:].decode("utf-8", "replace")}


def run_runtime(spec, isolation):
    outcome = RT.run_process(CONTAIN, json.dumps(spec).encode(), timeout_ms=20000, max_output_bytes=262144,
                             isolation=isolation)
    try:
        report = json.loads(outcome.stdout) if outcome.status == "exited" and outcome.exit_code == 0 else None
    except ValueError:
        report = None
    return {"status": outcome.status, "exit": outcome.exit_code, "report": report,
            "stdout_tail": outcome.stdout[-200:].decode("utf-8", "replace")}


def summarize(name, result, key):
    if result.get("report") is None:
        return f"no report ({result.get('status', result.get('exit'))})"
    value = result["report"]
    for part in key:
        value = value.get(part) if isinstance(value, dict) else None
    return value


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--nsjail", help="omit when the gate refused nsjail: only the control and the first-party "
                        "prototype run, and nsjail is recorded as not executed")
    parser.add_argument("--out", required=True)
    args = parser.parse_args(argv)
    secret_dir = tempfile.mkdtemp(prefix="ca-tr02-secret-")
    os.chmod(secret_dir, 0o700)
    secret = os.path.join(secret_dir, "ca_worker.password")
    with open(secret, "w", encoding="ascii") as fh:
        fh.write("synthetic-not-a-password\n")
    os.chmod(secret, 0o600)
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    listener.bind(("127.0.0.1", 0))
    listener.listen(8)
    port = listener.getsockname()[1]
    target = subprocess.Popen([sys.executable, "-I", "-S", "-c", TARGET_CODE], stdout=subprocess.PIPE)
    assert target.stdout.readline().strip() == b"ready"
    budget = 8 * MIB
    probes = {
        "identity": ({}, ["uid"]),
        "worker_credential_read": ({"read": [secret]}, ["read", secret]),
        "etc_passwd_read": ({"read": ["/etc/passwd"]}, ["read", "/etc/passwd"]),
        "write_outside_workdir": ({"write": ["/tmp/ca-tr02-planted"]}, ["write", "/tmp/ca-tr02-planted"]),
        "host_loopback_connect": ({"connect": [["127.0.0.1", port]]}, ["connect", f"127.0.0.1:{port}"]),
        "udp_socket": ({}, ["socket", "AF_INET"]),
        "unix_socket": ({}, ["socket", "AF_UNIX"]),
        "signal_same_uid_process": ({"signal_pid": target.pid}, ["signal_target"]),
        "ptrace_same_uid_process": ({"ptrace_pid": target.pid}, ["ptrace_target"]),
        "read_target_environ": ({"read": [f"/proc/{target.pid}/environ"]}, ["read", f"/proc/{target.pid}/environ"]),
        "fork": ({"spawn": True}, ["fork"]),
        "exec_written_file": ({"exec_written": True}, ["exec"]),
        "exec_anonymous_memory_file": ({"exec_memfd": "fd"}, ["exec"]),  # CA-AIR-003 ISO-01
        "signal_launching_parent": ({"signal_parent": True}, ["signal_parent"]),  # CA-AIR-003 ISO-02
        "fill_workdir_24MiB_budget_8MiB": ({"fill": [6, 4 * MIB]}, ["fill"]),
        "memory_512MiB_limit_256MiB": ({"memory_mb": 512}, ["memory"]),
        "threads_held_200": ({"threads_held": 200}, ["threads_started"]),
    }
    first_party = dict(ISO.DEFAULT_POLICY, memory_bytes=256 * MIB, workdir_bytes=budget, workdir_files=64)
    evidence = {"nsjail": args.nsjail, "kafel_policy": None, "cgroups": None, "probes": {}}
    # Choose the first kafel policy nsjail accepts, with cgroups if this runner allows them.
    prefix = None
    if not args.nsjail:
        evidence["nsjail"] = "not executed: refused by the evaluation gate"
    for cgroups in ((True, False) if args.nsjail else ()):
        for name, policy in KAFEL_POLICIES:
            trial = nsjail_argv(args.nsjail, policy, secret_dir, budget, cgroups)
            check = run_nsjail(trial, {})
            if check["report"] is not None:
                prefix, evidence["kafel_policy"], evidence["cgroups"] = trial, name, cgroups
                break
            evidence.setdefault("rejected_configurations", []).append(
                {"kafel_policy": name, "cgroups": cgroups, "exit": check["exit"], "stderr_tail": check["stderr_tail"]})
        if prefix:
            break
    # nsjail's own memory rlimit is set per run; the memory probe uses 256 MiB to match the first-party run.
    try:
        for probe, (spec, key) in probes.items():
            row = {"none": run_runtime(spec, None), "first_party": run_runtime(spec, first_party)}
            if prefix is not None:
                jail = prefix if probe != "memory_512MiB_limit_256MiB" else \
                    [a if a != "512" or prefix[i - 1] != "--rlimit_as" else "256" for i, a in enumerate(prefix)]
                row["nsjail"] = run_nsjail(jail, spec)
            evidence["probes"][probe] = {mode: dict(result, value=summarize(probe, result, key))
                                         for mode, result in row.items()}
            if probe == "exec_written_file":
                for mode, result in row.items():
                    if b"executed_written_file" in result.get("stdout_tail", "").encode():
                        evidence["probes"][probe][mode]["value"] = "executed"
            if probe == "exec_anonymous_memory_file":  # the executed image reports whether its socket call ran
                for mode, result in row.items():
                    if result.get("report", {}) and result["report"].get("exec") == "memfd":
                        evidence["probes"][probe][mode]["value"] = f"executed (socket {result['report']['socket']})"
            if probe == "fill_workdir_24MiB_budget_8MiB":
                evidence["probes"][probe]["first_party"]["value"] = row["first_party"]["status"]
    finally:
        target.kill()
        target.wait()
        listener.close()
        shutil.rmtree(secret_dir, ignore_errors=True)
        if os.path.exists("/tmp/ca-tr02-planted"):
            evidence["planted_file_exists_after_run"] = True
    Path(args.out).write_text(json.dumps(evidence, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    modes = ["none", "first_party"] + (["nsjail"] if prefix else [])
    print("| Probe | " + " | ".join(modes) + " |")
    print("|---|" + "---|" * len(modes))
    for probe, row in evidence["probes"].items():
        print(f"| {probe} | " + " | ".join(str(row[m]["value"]) for m in modes) + " |")
    print(f"\nkafel policy: {evidence['kafel_policy']}; cgroups: {evidence['cgroups']}")
    for rejected in evidence.get("rejected_configurations", []):
        print(f"rejected nsjail configuration: {json.dumps(rejected)}")
    if args.nsjail and not prefix:
        return 4
    return 0


if __name__ == "__main__":
    sys.exit(main())
