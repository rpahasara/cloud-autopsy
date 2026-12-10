"""Synthetic adapter process for ca-adapter-protocol/0.1 (CA-MS-03, ING-003). Synthetic data only.

Standalone on purpose: it imports only the standard library and nothing from the product package, as
an out-of-process adapter would. It reads one job document from standard input and writes one result
document to standard output. ``argv[1]`` selects a fixed behaviour; the runtime's entry-point table is
the only place that chooses it, never a manifest or payload. It contacts nothing: every resource it
returns is generated from the job.

Behaviours: ok, partial, failed (a valid failed acquisition with typed gaps), out_of_scope, wrong_tenant,
undeclared_operation, too_many, malformed, oversize, exit_nonzero, hang, hang_with_child, exit_with_child (a
valid result, then exit while a grandchild keeps standard output open), stderr_flood, probe.
"""

import json
import os
import subprocess
import sys
import time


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
        fds = sorted(int(f) for f in os.listdir("/proc/self/fd")) if os.path.isdir("/proc/self/fd") else None
        emit({"env": sorted(os.environ), "cwd": os.getcwd(), "argv": sys.argv[1:], "stdin_closed": True, "fds": fds})
    else:
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else ""))
