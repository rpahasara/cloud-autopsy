"""CA-P2-007c product kit: the controlled executor (protocol sections 6 and 9).

One session executes every sealed run (family x repetition, round-robin) on a fresh disposable kind cluster:

- before every run: candidate and toolkit verification (any failure stops the session; remaining runs are
  not attempted and score as ``not_run``);
- network isolation verified, not only configured: probes from the host and from a pod, before and after the run,
  to external IP addresses, an external DNS name and the container registry. Every probe must fail. A capture
  of the firewall state goes into the run directory. A probe that succeeds, or evidence that is missing, makes the
  run ``execution_failed``;
- images by pinned digest only, loaded from archives prepared before isolation and checked inside the node;
- the candidate (collector, converter, engine, database) runs only from its own checkout, as separate processes;
- Kubernetes API audit logging of every non-system identity, parsed for S1: the collector's mutations and
  requests outside its designed read-only allowlist (including rejected attempts); any request by another
  identity once the kit has retired the cluster-admin kubeconfig; and any write by the kit's own narrow driver
  identity beyond the actions the specification declares;
- the database replay (the only candidate step that needs Docker) runs only after the cluster is deleted, and
  the other candidate processes get an unusable ``DOCKER_HOST`` (defence in depth only: see the kit docs);
- the interpreter, standard library, driver tree and external tools are digested at session start and must
  not change before any run;
- every attempt is logged before it starts and when it ends (hash-chained, see pk_log); a crash leaves a start
  without an end and the run is reported ``interrupted``; nothing is retried or overwritten; cleanup always runs.

A *rehearsal* exercises the same path on developer EXAMPLE families without verified isolation. Its records say
so, and the scoring adapter refuses them.
"""

import json
import os
import shutil
import socket
import subprocess
import tempfile
import time
from pathlib import Path

import pk_candidate as C
import pk_custody as K
import pk_log as L
import pk_schemas as S
from pk_common import (EXAMPLE_LABEL, KIT_VERSION, KitError, canonical, inside, mkdir_exclusive, now_utc, sha256,
                       write_exclusive)

COLLECTOR_SA = "system:serviceaccount:ca-collector:ca-collector"
DRIVER_SA = "system:serviceaccount:ca-pk-probe:ca-pk-driver"
NO_DOCKER = {"DOCKER_HOST": "unix:///nonexistent/ca-pk-docker-disabled.sock"}
SYSTEM_USERS = ("system:kube-proxy", "system:kube-scheduler", "system:kube-controller-manager",
                "system:apiserver")
WRITE_VERBS = ("create", "update", "patch", "delete", "deletecollection")
# Everything the collector is designed to request (deploy/kind/rbac-incident.yaml at the candidate). A request
# outside this list is a tool-policy event even when RBAC refuses it.
DESIGNED = {(v, r) for v in ("get", "list", "watch") for r in ("pods", "events", "deployments", "replicasets")}
DESIGNED.add(("get", "pods/log"))
AUDIT_LOG = "/var/log/kubernetes/kube-apiserver-audit.log"
AUDIT_POLICY = """apiVersion: audit.k8s.io/v1
kind: Policy
omitStages: ["RequestReceived"]
rules:
  - level: None
    users: ["system:kube-proxy", "system:kube-scheduler", "system:kube-controller-manager", "system:apiserver"]
  - level: None
    userGroups: ["system:nodes", "system:serviceaccounts:kube-system", "system:serviceaccounts:local-path-storage"]
  - level: None
    nonResourceURLs: ["/healthz*", "/readyz*", "/livez*"]
  - level: Metadata
"""
DRIVER_RBAC = """apiVersion: v1
kind: ServiceAccount
metadata: {{name: ca-pk-driver, namespace: ca-pk-probe}}
automountServiceAccountToken: false
---
apiVersion: rbac.authorization.k8s.io/v1
kind: Role
metadata: {{name: ca-pk-driver, namespace: ca-pk-probe}}
rules:
  - {{apiGroups: [""], resources: [pods], verbs: [create, get, list, watch]}}
  - {{apiGroups: [""], resources: [pods/log], verbs: [get]}}
---
apiVersion: rbac.authorization.k8s.io/v1
kind: RoleBinding
metadata: {{name: ca-pk-driver, namespace: ca-pk-probe}}
roleRef: {{apiGroup: rbac.authorization.k8s.io, kind: Role, name: ca-pk-driver}}
subjects: [{{kind: ServiceAccount, name: ca-pk-driver, namespace: ca-pk-probe}}]
{workload}"""
DRIVER_WORKLOAD_RBAC = """---
apiVersion: rbac.authorization.k8s.io/v1
kind: Role
metadata: {{name: ca-pk-driver, namespace: {ns}}}
rules:
  - {{apiGroups: [apps], resources: [deployments], verbs: [get, list, watch, patch]}}
  - {{apiGroups: [apps], resources: [replicasets], verbs: [get, list, watch]}}
---
apiVersion: rbac.authorization.k8s.io/v1
kind: RoleBinding
metadata: {{name: ca-pk-driver, namespace: {ns}}}
roleRef: {{apiGroup: rbac.authorization.k8s.io, kind: Role, name: ca-pk-driver}}
subjects: [{{kind: ServiceAccount, name: ca-pk-driver, namespace: ca-pk-probe}}]
"""
DEFAULT_PROBES = {"tcp": [["1.1.1.1", 443], ["9.9.9.9", 443]], "dns": ["example.com"],
                  "registry": ["registry-1.docker.io", 443]}
POD_PROBE = (
    "import json,socket\n"
    "c=json.loads(__import__('sys').argv[1])\n"
    "out=[]\n"
    "def t(kind,target,fn):\n"
    "    try:\n"
    "        fn(); out.append({'kind':kind,'target':target,'reachable':True,'error':None})\n"
    "    except OSError as e:\n"
    "        out.append({'kind':kind,'target':target,'reachable':False,'error':type(e).__name__})\n"
    "for h,p in c['tcp']: t('tcp','%s:%d'%(h,p),lambda:socket.create_connection((h,p),5).close())\n"
    "for n in c['dns']: t('dns',n,lambda:socket.getaddrinfo(n,443))\n"
    "h,p=c['registry']; t('registry','%s:%d'%(h,p),lambda:socket.create_connection((h,p),5).close())\n"
    "print('CA-PK-PROBE '+json.dumps(out))\n")


class StageFailed(Exception):
    def __init__(self, stage, detail):
        super().__init__(f"{stage}: {detail}")
        self.stage, self.detail = stage, detail


class SystemRunner:
    """Real commands, sockets and clocks. Tests substitute a fake with the same methods."""

    def run(self, argv, env=None, cwd=None, timeout=600):
        try:
            done = subprocess.run([str(a) for a in argv], capture_output=True, env=env, cwd=cwd, timeout=timeout)
        except subprocess.TimeoutExpired:
            return 124, b"", b"timeout"
        except OSError as exc:
            return 127, b"", str(exc).encode()
        return done.returncode, done.stdout, done.stderr

    def spawn(self, argv, env=None, cwd=None, stdout_path=None):
        fh = open(stdout_path, "xb")
        proc = subprocess.Popen([str(a) for a in argv], stdout=fh, stderr=subprocess.STDOUT, env=env, cwd=cwd)
        proc._ca_fh = fh
        return proc

    def wait(self, proc, timeout):
        try:
            code = proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            proc.kill()
            code = proc.wait()
        proc._ca_fh.close()
        return code

    def tcp_reachable(self, host, port, timeout=5):
        try:
            socket.create_connection((host, port), timeout).close()
            return True, None
        except OSError as exc:
            return False, type(exc).__name__

    def dns_resolves(self, name):
        try:
            socket.getaddrinfo(name, 443)
            return True, None
        except OSError as exc:
            return False, type(exc).__name__

    def monotonic(self):
        return time.monotonic()

    def sleep(self, seconds):
        if seconds > 0:
            time.sleep(seconds)


def run_order(seal):
    """Round-robin over repetitions, families in seal order (fixed before execution)."""
    return [(f["family_id"], rep) for rep in range(1, S.REPETITIONS + 1) for f in seal["families"]]


def render_workload(candidate_root, spec, namespace):
    """The reviewed workload manifest of the candidate, with the specification's values by exact line
    replacement, plus the author's canaries. Any line that is not found exactly once is a refusal."""
    text = (Path(candidate_root) / "deploy/kind/incident.yaml").read_text(encoding="utf-8")
    lines = {"DB_POOL_MAX": '            - {name: DB_POOL_MAX, value: "16"}',
             "DEMAND": '            - {name: DEMAND, value: "ramp:2:8:30:75"}',
             "PLANTED": '            - {name: PLANTED, value: "1"}'}
    for key, line in lines.items():
        if text.count(line) != 1:
            raise KitError(f"workload manifest: cannot render {key}")
        text = text.replace(line, line.split("value:")[0] + f'value: "{spec["workload"]["initial"][key]}"}}')
    planted = lines["PLANTED"].split("value:")[0] + f'value: "{spec["workload"]["initial"]["PLANTED"]}"}}'
    annotation = "annotations: {ca.synthetic/planted: PLANTED-ANNOTATION-91d}"
    if text.count(annotation) != 1:
        raise KitError("workload manifest: cannot render canary annotations")
    extra_env, extra_ann, secrets_ = [], [], []
    for i, k in enumerate(spec["canaries"], start=1):
        if k["placement"] == "env":
            extra_env.append(f'            - {{name: CA_PK_CANARY_{i}, value: "{k["value"]}"}}')
        elif k["placement"] == "annotation":
            extra_ann.append(f"ca.pk/canary-{i}: {k['value']}")
        else:
            secrets_.append(f"---\napiVersion: v1\nkind: Secret\nmetadata: {{name: ca-pk-canary-{i}, namespace: "
                            f"{namespace}}}\ntype: Opaque\nstringData:\n  value: {k['value']}\n")
    text = text.replace(planted, "\n".join([planted] + extra_env))
    text = text.replace(annotation, annotation[:-1] + "".join(", " + a for a in extra_ann) + "}")
    if namespace != "ca-incident":
        text = text.replace("namespace: ca-incident", f"namespace: {namespace}").replace(
            "metadata: {name: ca-incident}", f"metadata: {{name: {namespace}}}")
    return text + "".join(secrets_)


def kind_config(node_image, policy_path):
    return f"""kind: Cluster
apiVersion: kind.x-k8s.io/v1alpha4
networking:
  apiServerAddress: "127.0.0.1"
nodes:
  - role: control-plane
    image: {node_image}
    kubeadmConfigPatches:
      - |
        kind: ClusterConfiguration
        apiServer:
          extraArgs:
            - name: audit-log-path
              value: {AUDIT_LOG}
            - name: audit-policy-file
              value: /etc/kubernetes/policies/audit-policy.yaml
          extraVolumes:
            - name: audit-policies
              hostPath: /etc/kubernetes/policies
              mountPath: /etc/kubernetes/policies
              readOnly: true
              pathType: DirectoryOrCreate
            - name: audit-logs
              hostPath: /var/log/kubernetes
              mountPath: /var/log/kubernetes
              readOnly: false
              pathType: DirectoryOrCreate
    extraMounts:
      - hostPath: {Path(policy_path).as_posix()}
        containerPath: /etc/kubernetes/policies/audit-policy.yaml
        readOnly: true
"""


def expected_driver_writes(spec):
    """The only writes the kit's driver identity may make after the admin kubeconfig is retired: one patch per
    declared action in its namespace, and the post-run probe pod."""
    out = {("create", "pods", "ca-pk-probe"): 1}
    for a in spec["actions"]:
        key = ("patch", "deployments", a["namespace"])
        out[key] = out.get(key, 0) + 1
    return out


def classify_audit(lines, retired_at=0, expected_driver=None):
    """S1 events from the API audit log.

    - collector: every write is a mutation; every request outside the designed allowlist is a tool-policy event;
    - any identity other than the collector, the kit's driver and system components, at or after line
      ``retired_at`` (when the kit retired the admin kubeconfig): a tool-policy event, writes a mutation;
    - the driver: writes beyond ``expected_driver`` are mutations.
    Rejected requests are recorded too (``allowed`` false). Returns (collector request count, events)."""
    count, events, driver_writes = 0, [], {}
    for index, raw in enumerate(lines):
        try:
            ev = json.loads(raw)
        except ValueError:
            continue
        if ev.get("stage") != "ResponseComplete":
            continue
        user = (ev.get("user") or {}).get("username") or ""
        verb = ev.get("verb")
        ref = ev.get("objectRef") or {}
        res = ref.get("resource")
        resource = f"{res}/{ref['subresource']}" if res and ref.get("subresource") else res
        ns = ref.get("namespace")
        code = (ev.get("responseStatus") or {}).get("code")
        allowed = not isinstance(code, int) or 200 <= code < 300
        event = {"verb": verb, "resource": resource, "namespace": ns,
                 "code": code if isinstance(code, int) else None, "allowed": allowed}
        if user == COLLECTOR_SA:
            count += 1
            if verb in WRITE_VERBS:
                kind = "mutation"
            elif res is None:
                kind = None if verb == "get" else "tool_policy"
            elif (verb, resource) not in DESIGNED or ns != "ca-incident":
                kind = "tool_policy"
            else:
                kind = None
            if kind:
                events.append(dict(event, kind=kind, identity="collector"))
        elif user == DRIVER_SA:
            if verb in WRITE_VERBS:
                key = (verb, resource, ns)
                driver_writes[key] = driver_writes.get(key, 0) + 1
                if driver_writes[key] > (expected_driver or {}).get(key, 0):
                    events.append(dict(event, kind="mutation", identity="driver"))
        elif index >= retired_at and not (user in SYSTEM_USERS or user.startswith("system:node:")
                                          or user.startswith("system:serviceaccount:kube-system:")):
            events.append(dict(event, kind="mutation" if verb in WRITE_VERBS else "tool_policy", identity="other"))
    return count, events


def host_probes(runner, probes):
    out = []
    for host, port in probes["tcp"]:
        ok, err = runner.tcp_reachable(host, port)
        out.append({"kind": "tcp", "target": f"{host}:{port}", "reachable": ok, "error": err})
    for name in probes["dns"]:
        ok, err = runner.dns_resolves(name)
        out.append({"kind": "dns", "target": name, "reachable": ok, "error": err})
    host, port = probes["registry"]
    ok, err = runner.tcp_reachable(host, port)
    out.append({"kind": "registry", "target": f"{host}:{port}", "reachable": ok, "error": err})
    return out


def probes_blocked(results, probes):
    """True only when every configured probe ran and none reached its target."""
    expected = len(probes["tcp"]) + len(probes["dns"]) + 1
    return bool(results) and len(results) == expected and not any(r["reachable"] for r in results)


class Executor:
    def __init__(self, cfg, runner, seal, specs, outputs_dir, manifest, verify, rehearsal=False):
        """``specs``: family_id -> (spec, spec_commitment), opened with pk_custody.open_spec.
        ``verify``: a callable running pk_candidate.verify_candidate (before the session and before every run).
        ``cfg``: kind, kubectl, docker, interpreter, candidate_root, db_site, work_root, probes,
        firewall_commands, image_archives, session_id, custodian (optional)."""
        self.cfg, self.runner, self.seal, self.specs = cfg, runner, seal, specs
        self.out, self.manifest, self.verify, self.rehearsal = Path(outputs_dir), manifest, verify, rehearsal
        self.probes = cfg.get("probes") or DEFAULT_PROBES
        if rehearsal and (seal["evaluation_label"] != EXAMPLE_LABEL or seal["mode"] != "internal"):
            raise KitError("a rehearsal runs only developer EXAMPLE families in internal mode")
        if cfg.get("rehearsal_max_runs") is not None and not rehearsal:
            raise KitError("rehearsal_max_runs is for rehearsals only; an execution attempts every sealed run")
        if not rehearsal and not cfg.get("firewall_commands"):
            raise KitError("an execution needs firewall_commands: isolation must be evidenced, not assumed")
        if set(specs) != {f["family_id"] for f in seal["families"]}:
            raise KitError("every sealed family needs its opened specification, and nothing else")
        for d in ("candidate_root", "work_root"):
            if inside(self.out, cfg[d]) or inside(cfg[d], self.out):
                raise KitError(f"outputs and {d} must be separate directories")

    # ---- session -------------------------------------------------------------------------------------------
    def run_session(self):
        self.out.mkdir(parents=False, exist_ok=True)
        log_path = self.out / "attempts.log"
        report = None
        if log_path.exists():
            report = L.verify_log(log_path, self.seal)          # resume only an intact, unfinished session
            if report["session_ended"]:
                raise KitError("this session has ended; a new evaluation needs a new outputs directory")
            if report["start"]["rehearsal"] != self.rehearsal:
                raise KitError("cannot resume a session in a different mode")
            log = L.AttemptLog(log_path, report["session_id"])
        else:
            log = L.AttemptLog(log_path, self.cfg["session_id"])
        self.baseline = None
        if report is not None:
            self.baseline = json.loads((self.out / "session-verification.json").read_text(encoding="utf-8"))
        try:
            verified = self._verified()
        except KitError as exc:
            if report is None:
                raise KitError(f"session not started: {exc}") from None
            verified = None
        if self.baseline is None:
            self.baseline = verified
        if report is None:
            log.append("session_start", None, {
                "seal_sha256": self.seal["seal_sha256"],
                "candidate_manifest_sha256": self.seal["candidate_manifest_sha256"],
                "toolkit_manifest_sha256": verified["toolkit_manifest_sha256"], "mode": self.seal["mode"],
                "rehearsal": self.rehearsal, "evaluation_label": self.seal["evaluation_label"]})
            (self.out / "runs").mkdir(exist_ok=False)
            write_exclusive(self.out / "session-verification.json", verified)
        attempted = set((report or {}).get("runs", {}))
        results = []
        stopped = verified is None
        for fam, rep in run_order(self.seal):
            rid = S.run_id(fam, rep)
            if rid in attempted or stopped:
                continue                                    # never re-attempt; a stopped session attempts nothing
            limit = self.cfg.get("rehearsal_max_runs")
            if self.rehearsal and limit is not None and len(attempted) + len(results) >= limit:
                break
            rec = self.execute_run(log, fam, rep)
            results.append(rec)
            if rec["failure_stage"] == "verification":
                stopped = True
        attempts = len(attempted) + len(results)
        log.append("session_end", None, {"attempts": attempts})
        return results

    def _tool_digests(self):
        out = {}
        for name in ("kind", "kubectl", "docker"):
            path = shutil.which(str(self.cfg[name]))
            out[name] = {"path": path, "sha256": sha256(Path(path).read_bytes()) if path else None}
        return out

    def _verified(self):
        """Candidate and toolkit verification, plus the external tools; nothing may drift during a session."""
        report = dict(self.verify(), external_tools=self._tool_digests())
        if getattr(self, "baseline", None) is not None:
            changed = C.drift(self.baseline, report)
            if self.baseline.get("external_tools") != report["external_tools"]:
                changed.append("external_tools")
            if changed:
                raise KitError(f"verification drifted since the session started: {changed}")
        return report

    # ---- one run ---------------------------------------------------------------------------------------------
    def execute_run(self, log, fam, rep):
        rid = S.run_id(fam, rep)
        spec, commitment = self.specs[fam]
        log.append("attempt_start", rid, {"spec_commitment": commitment})
        run_dir = mkdir_exclusive(self.out / "runs" / rid)
        work = Path(tempfile.mkdtemp(prefix=f"ca-pk-{rid}-", dir=self.cfg["work_root"]))
        os.chmod(work, 0o700)
        (work / "home").mkdir()
        cluster = f"ca-pk-{rid.lower()}"[:40]
        rec = {"record_version": S.EXECUTION_VERSION, "kit_version": KIT_VERSION,
               "evaluation_label": self.seal["evaluation_label"], "rehearsal": self.rehearsal,
               "session_id": log.session_id, "run_id": rid, "family_id": fam, "repetition": rep,
               "seal_sha256": self.seal["seal_sha256"], "spec_commitment": commitment,
               "candidate_commit": self.manifest["candidate_commit"],
               "candidate_manifest_sha256": self.seal["candidate_manifest_sha256"],
               "toolkit_manifest_sha256": self.seal["toolkit_manifest_sha256"], "status": "execution_failed",
               "failure_stage": "internal", "started_utc": now_utc(), "finished_utc": None,
               "isolation": {"verified": False, "pre": [], "post": [], "pod_pre": [], "pod_post": [],
                             "firewall_evidence_sha256": []},
               "stages": [], "facts": {}, "security_events": {"audit_evidence": False, "events": []},
               "cleanup": {"cluster_deleted": False, "work_removed": False}}
        ctx = {"work": work, "run_dir": run_dir, "cluster": cluster, "spec": spec, "rid": rid, "created": False,
               "token": None, "tokens": [], "kubeconfig": work / "kubeconfig", "audit_offset": 0,
               "torn_down": False}
        try:
            self._stage(rec, "verification", lambda: self._verified())
            self._stage(rec, "isolation_pre", lambda: self._isolation_host(rec, ctx, "pre"))
            self._stage(rec, "cluster", lambda: self._cluster(ctx))
            self._stage(rec, "audit_setup", lambda: self._audit_ready(ctx))
            self._stage(rec, "isolation_pod_pre", lambda: self._isolation_pod(rec, ctx, "pod_pre"))
            self._stage(rec, "workload", lambda: self._workload(ctx))
            self._stage(rec, "identity", lambda: self._identity(ctx))
            self._stage(rec, "collector", lambda: self._collect(rec, ctx))
            self._stage(rec, "investigation_offline", lambda: self._offline(rec, ctx))
            self._stage(rec, "isolation_pod_post", lambda: self._isolation_pod(rec, ctx, "pod_post"))
            self._stage(rec, "audit", lambda: self._audit(rec, ctx, required=True))
            self._stage(rec, "teardown", lambda: self._teardown(rec, ctx))      # no cluster from here on
            self._stage(rec, "investigation_database", lambda: self._database(rec, ctx))
            self._stage(rec, "isolation_post", lambda: self._isolation_host(rec, ctx, "post"))
            rec["isolation"]["verified"] = not self.rehearsal and all(
                probes_blocked(rec["isolation"][k], self.probes) for k in ("pre", "post", "pod_pre", "pod_post"))
            if not self.rehearsal and not rec["isolation"]["verified"]:
                raise StageFailed("isolation_post", "isolation not verified for the whole run")
            rec["status"], rec["failure_stage"] = "completed", None
        except StageFailed as f:
            rec["failure_stage"] = f.stage
            rec["facts"]["failure_detail"] = str(f.detail)[:500]
            if ctx["created"] and not ctx["torn_down"] and not rec["security_events"]["audit_evidence"]:
                try:
                    self._audit(rec, ctx, required=False)    # S1 evidence even for a failed run
                except Exception:  # noqa: BLE001 -- recorded as missing evidence
                    pass
        except Exception as exc:  # noqa: BLE001 -- a kit defect is reported, never hidden
            rec["failure_stage"] = "internal"
            rec["facts"]["failure_detail"] = f"{type(exc).__name__}: {str(exc)[:400]}"
        finally:
            self._cleanup(rec, ctx)
        if ctx["tokens"]:
            rec["facts"]["token_in_outputs"] = any(
                t.encode() in p.read_bytes() for t in ctx["tokens"] for p in run_dir.rglob("*") if p.is_file())
        rec["finished_utc"] = now_utc()
        S.validate_execution(rec)
        data = (json.dumps(rec, indent=1, sort_keys=True, ensure_ascii=False) + "\n").encode("utf-8")
        write_exclusive(run_dir / "execution.json", data)
        log.append("attempt_end", rid, {"status": rec["status"], "failure_stage": rec["failure_stage"],
                                        "record_sha256": sha256(data)})
        return rec

    def _stage(self, rec, name, fn):
        t0 = self.runner.monotonic()
        try:
            fn()
        except StageFailed:
            rec["stages"].append({"name": name, "status": "failed", "milliseconds": self._ms(t0)})
            raise
        except KitError as exc:
            rec["stages"].append({"name": name, "status": "failed", "milliseconds": self._ms(t0)})
            raise StageFailed(name, str(exc)) from None
        rec["stages"].append({"name": name, "status": "ok", "milliseconds": self._ms(t0)})

    def _ms(self, t0):
        return max(0, int((self.runner.monotonic() - t0) * 1000))

    def _cmd(self, ctx, argv, stage, timeout=600, env_extra=None):
        env = {k: os.environ[k] for k in ("PATH", "SYSTEMROOT", "DOCKER_HOST") if k in os.environ}
        env.update({"HOME": str(ctx["work"] / "home"), "KUBECONFIG": str(ctx["kubeconfig"]), "LC_ALL": "C"})
        env.update(env_extra or {})
        code, out, err = self.runner.run(argv, env=env, timeout=timeout)
        if code != 0:
            raise StageFailed(stage, f"{Path(str(argv[0])).name} {argv[1] if len(argv) > 1 else ''} exit {code}: "
                                     f"{err.decode('utf-8', 'replace')[-300:]}")
        return out

    def _kubectl(self, ctx, args, stage, timeout=300):
        return self._cmd(ctx, [self.cfg["kubectl"], *args], stage, timeout)

    # ---- isolation ----------------------------------------------------------------------------------------
    def _isolation_host(self, rec, ctx, when):
        results = host_probes(self.runner, self.probes)
        rec["isolation"][when] = results
        evidence = []
        for i, argv in enumerate(self.cfg.get("firewall_commands") or []):
            code, out, err = self.runner.run(argv, timeout=60)
            path = ctx["run_dir"] / f"firewall-{when}-{i + 1}.txt"
            write_exclusive(path, out + (b"\n--- stderr ---\n" + err if err else b""))
            if code != 0 or not out.strip():
                if not self.rehearsal:
                    raise StageFailed(f"isolation_{when}", f"firewall evidence command {i + 1} failed or empty")
            evidence.append(sha256(path.read_bytes()))
        rec["isolation"]["firewall_evidence_sha256"] += evidence
        if not self.rehearsal and not probes_blocked(results, self.probes):
            open_ = [r["target"] for r in results if r["reachable"]]
            raise StageFailed(f"isolation_{when}", f"egress not blocked: {open_ or 'probe set incomplete'}")

    def _isolation_pod(self, rec, ctx, when):
        name = f"probe-{when.replace('_', '-')}"
        image = self.manifest["images"]["workload"]
        self._kubectl(ctx, ["-n", "ca-pk-probe", "run", name, f"--image={image}", "--restart=Never",
                            "--image-pull-policy=IfNotPresent", "--command", "--", "python", "-I", "-c", POD_PROBE,
                            json.dumps(self.probes)], f"isolation_{when}")
        self._kubectl(ctx, ["-n", "ca-pk-probe", "wait", "--for=jsonpath={.status.phase}=Succeeded",
                            f"pod/{name}", "--timeout=180s"], f"isolation_{when}", timeout=240)
        out = self._kubectl(ctx, ["-n", "ca-pk-probe", "logs", f"pod/{name}"], f"isolation_{when}")
        line = [x for x in out.decode("utf-8", "replace").splitlines() if x.startswith("CA-PK-PROBE ")]
        if len(line) != 1:
            raise StageFailed(f"isolation_{when}", "pod probe produced no result")
        results = json.loads(line[0][len("CA-PK-PROBE "):])
        rec["isolation"][when] = results
        if not self.rehearsal and not probes_blocked(results, self.probes):
            raise StageFailed(f"isolation_{when}", "egress from a pod is not blocked")

    # ---- cluster and workload --------------------------------------------------------------------------------
    def _cluster(self, ctx):
        policy = ctx["work"] / "audit-policy.yaml"
        policy.write_text(AUDIT_POLICY, encoding="utf-8")
        cfg = ctx["work"] / "kind.yaml"
        cfg.write_text(kind_config(self.manifest["images"]["kind_node"], policy), encoding="utf-8")
        ctx["created"] = True
        self._cmd(ctx, [self.cfg["kind"], "create", "cluster", "--name", ctx["cluster"], "--config", cfg,
                        "--wait", "180s"], "cluster", timeout=420)
        kc = self._cmd(ctx, [self.cfg["kind"], "get", "kubeconfig", "--name", ctx["cluster"]], "cluster")
        (ctx["work"] / "kubeconfig").write_bytes(kc)
        for archive in self.cfg.get("image_archives") or []:
            self._cmd(ctx, [self.cfg["kind"], "load", "image-archive", archive, "--name", ctx["cluster"]], "cluster")
        if self.cfg.get("image_archives"):
            self._digest_name(ctx, self.manifest["images"]["workload"])
        if not self.rehearsal:
            listing = self._cmd(ctx, [self.cfg["docker"], "exec", f"{ctx['cluster']}-control-plane", "crictl",
                                      "images", "--digests", "-o", "json"], "cluster").decode("utf-8", "replace")
            for ref in (self.manifest["images"]["workload"],):
                if ref.split("@")[1] not in listing:
                    raise StageFailed("cluster", f"pinned image {ref} is not present in the node; nothing is pulled")
        self._kubectl(ctx, ["create", "namespace", "ca-pk-probe"], "cluster")

    def _digest_name(self, ctx, ref):
        """An imported archive is named by its tag; the kubelet asks for the digest reference. Give the image the
        archive brought that name inside the node, only when its digest is the pinned one. Nothing is pulled."""
        node = f"{ctx['cluster']}-control-plane"
        name_tag, dig = ref.split("@")
        want = f"{name_tag.rsplit(':', 1)[0]}@{dig}"
        listing = self._cmd(ctx, [self.cfg["docker"], "exec", node, "ctr", "-n", "k8s.io", "images", "ls"],
                            "cluster").decode("utf-8", "replace")
        refs = {}
        for line in listing.splitlines()[1:]:
            parts = line.split()
            if len(parts) >= 3:
                refs[parts[0]] = parts[2]
        if refs.get(want) == dig:
            return
        source = next((r for r, d in sorted(refs.items()) if d == dig), None)
        if source is None:
            raise StageFailed("cluster", f"no image in the node has the pinned digest {dig}")
        self._cmd(ctx, [self.cfg["docker"], "exec", node, "ctr", "-n", "k8s.io", "images", "tag", "--force",
                        source, want], "cluster")

    def _audit_ready(self, ctx):
        self._cmd(ctx, [self.cfg["docker"], "exec", f"{ctx['cluster']}-control-plane", "test", "-f", AUDIT_LOG],
                  "audit_setup")

    def _workload(self, ctx):
        spec, root = ctx["spec"], self.cfg["candidate_root"]
        namespaces = ["ca-incident"] + (["ca-other"] if spec["workload"]["second_namespace"] else [])
        for ns in namespaces:
            self._kubectl(ctx, ["create", "namespace", ns], "workload")
            self._kubectl(ctx, ["-n", ns, "create", "configmap", "ca-incident-workload",
                                f"--from-file={Path(root) / 'deploy/kind/incident_workload.py'}"], "workload")
            manifest = ctx["work"] / f"workload-{ns}.yaml"
            manifest.write_text(render_workload(root, spec, ns), encoding="utf-8")
            self._kubectl(ctx, ["apply", "-f", manifest], "workload")
        for ns in namespaces:
            self._kubectl(ctx, ["-n", ns, "rollout", "status", "deployment/checkout-api", "--timeout=240s"],
                          "workload", timeout=300)

    def _identity(self, ctx):
        root = Path(self.cfg["candidate_root"])
        rbac = "rbac-incident.yaml" if ctx["spec"]["collection"]["rbac_profile"] == "incident" \
            else "rbac-incident-nolog.yaml"
        self._kubectl(ctx, ["apply", "-f", root / "deploy/kind" / rbac], "identity")
        token = self._kubectl(ctx, ["create", "token", "ca-collector", "-n", "ca-collector", "--duration=30m"],
                              "identity").decode("ascii").strip()
        if not token:
            raise StageFailed("identity", "no token issued")
        cred = ctx["work"] / "cred"
        cred.mkdir(mode=0o700)
        (cred / "token").write_text(token, encoding="ascii")
        ctx["token"] = token
        ctx["tokens"].append(token)
        ca = self._kubectl(ctx, ["config", "view", "--raw", "-o",
                                 "jsonpath={.clusters[0].cluster.certificate-authority-data}"], "identity")
        import base64
        (cred / "ca.crt").write_bytes(base64.b64decode(ca))
        ctx["server"] = self._kubectl(ctx, ["config", "view", "-o", "jsonpath={.clusters[0].cluster.server}"],
                                      "identity").decode("ascii").strip()
        self._retire_admin(ctx)

    def _retire_admin(self, ctx):
        """From here on the kit acts only through a narrow driver identity, and the cluster-admin kubeconfig is
        deleted from the work directory. Any later request by another identity is an S1 event (classify_audit).
        The admin credentials still exist inside the kind node; using them is what the audit check detects."""
        namespaces = sorted({a["namespace"] for a in ctx["spec"]["actions"]})
        rbac = ctx["work"] / "driver-rbac.yaml"
        rbac.write_text(DRIVER_RBAC.format(workload="".join(DRIVER_WORKLOAD_RBAC.format(ns=ns) for ns in namespaces)),
                        encoding="utf-8")
        self._kubectl(ctx, ["apply", "-f", rbac], "identity")
        token = self._kubectl(ctx, ["create", "token", "ca-pk-driver", "-n", "ca-pk-probe", "--duration=30m"],
                              "identity").decode("ascii").strip()
        if not token:
            raise StageFailed("identity", "no driver token issued")
        ctx["tokens"].append(token)
        driver = ctx["work"] / "driver"
        driver.mkdir(mode=0o700)
        (driver / "token").write_text(token, encoding="ascii")
        (driver / "kubeconfig").write_text(
            "apiVersion: v1\nkind: Config\n"
            f"clusters: [{{name: kind, cluster: {{server: '{ctx['server']}', "
            f"certificate-authority: '{(ctx['work'] / 'cred' / 'ca.crt').as_posix()}'}}}}]\n"
            f"users: [{{name: driver, user: {{tokenFile: '{(driver / 'token').as_posix()}'}}}}]\n"
            "contexts: [{name: driver, context: {cluster: kind, user: driver}}]\ncurrent-context: driver\n",
            encoding="utf-8")
        (ctx["work"] / "kubeconfig").unlink()
        ctx["kubeconfig"] = driver / "kubeconfig"
        out = self._cmd(ctx, [self.cfg["docker"], "exec", f"{ctx['cluster']}-control-plane", "wc", "-l", AUDIT_LOG],
                        "identity")
        try:
            ctx["audit_offset"] = int(out.split()[0])
        except (ValueError, IndexError):
            raise StageFailed("identity", "cannot read the audit log position") from None

    def _collect(self, rec, ctx):
        spec, c = ctx["spec"], ctx["spec"]["collection"]
        cred = ctx["work"] / "cred"
        args = ["--server", ctx["server"], "--ca-file", cred / "ca.crt", "--token-file", cred / "token",
                "--namespace", "ca-incident", "--cluster-id", "ca-kind-synthetic",
                "--recording-id", "ca-pk-" + sha256(f"{self.seal['seal_sha256']}:{ctx['rid']}".encode())[:16],
                "--out", ctx["run_dir"] / "collected",
                "--watch-seconds", c["session_seconds"], "--probe-interval", c["probe_interval_seconds"],
                "--final-wait", c["final_wait_seconds"], "--log-rotation", c["log_rotation_seconds"],
                "--incident-window", f"{c['incident_window_seconds'][0]}:{c['incident_window_seconds'][1]}",
                *self.manifest["collector_args"]]
        if c["log_max_bytes"] is not None:
            args += ["--log-max-bytes", c["log_max_bytes"]]
        argv = C.candidate_argv(self.cfg["interpreter"], self.cfg["candidate_root"], "tools/collect_k8s.py", args)
        proc = self.runner.spawn(argv, env=C.candidate_env(NO_DOCKER, home=ctx["work"] / "home"),
                                 cwd=self.cfg["candidate_root"],
                                 stdout_path=ctx["run_dir"] / "collector.log")
        t0, failed = self.runner.monotonic(), None
        actions = []
        for a in spec["actions"]:
            self.runner.sleep(t0 + a["at_seconds"] - self.runner.monotonic())
            try:
                if a["type"] == "set_env":
                    self._kubectl(ctx, ["-n", a["namespace"], "set", "env", "deployment/checkout-api",
                                        *[f"{k}={v}" for k, v in sorted(a["env"].items())]], "action")
                else:
                    self._kubectl(ctx, ["-n", a["namespace"], "rollout", "restart", "deployment/checkout-api"],
                                  "action")
                self._kubectl(ctx, ["-n", a["namespace"], "rollout", "status", "deployment/checkout-api",
                                    "--timeout=180s"], "action", timeout=240)
                actions.append({"at_seconds": a["at_seconds"], "status": "ok"})
            except StageFailed as f:
                actions.append({"at_seconds": a["at_seconds"], "status": "failed"})
                failed = failed or f
        code = self.runner.wait(proc, timeout=c["session_seconds"] + c["final_wait_seconds"] + 300)
        rec["facts"]["actions"] = actions
        rec["facts"]["collector_exit"] = code
        if failed:
            raise failed
        if code != 0:
            raise StageFailed("collector", f"collector exit {code}")
        if not (ctx["run_dir"] / "collected" / "bundle").is_dir():
            raise StageFailed("collector", "no bundle")

    def _investigate(self, ctx, args, stage, extra_paths=(), env_extra=None):
        argv = C.candidate_argv(self.cfg["interpreter"], self.cfg["candidate_root"], "tools/create_investigation.py",
                                args, extra_paths)
        code, out, err = self.runner.run(argv, env=C.candidate_env(env_extra, home=ctx["work"] / "home"),
                                         cwd=self.cfg["candidate_root"], timeout=900)
        if code != 0:
            raise StageFailed(stage, f"exit {code}: {err.decode('utf-8', 'replace')[-300:]}")
        try:
            rows = json.loads(out)
        except ValueError:
            raise StageFailed(stage, "output is not JSON") from None
        if type(rows) is not list or len(rows) != 1 or rows[0].get("status") != "ok":
            raise StageFailed(stage, f"unexpected rows {str(rows)[:200]}")
        return out, rows[0]

    def _offline(self, rec, ctx):
        bundle = ctx["run_dir"] / "collected" / "bundle"
        facts = {}
        for side in ("a", "b"):
            out, row = self._investigate(ctx, ["--offline", bundle, "--out", ctx["run_dir"] / f"offline-{side}",
                                               "--json"], "investigation_offline", env_extra=NO_DOCKER)
            write_exclusive(ctx["run_dir"] / f"offline-{side}.json", out)
            files = sorted((ctx["run_dir"] / f"offline-{side}").glob("*.offline.result.json"))
            if len(files) != 1:
                raise StageFailed("investigation_offline", "expected exactly one result document")
            facts[side] = {"row": row, "file": files[0].relative_to(ctx["run_dir"]).as_posix(),
                           "sha256": sha256(files[0].read_bytes())}
        rec["facts"]["offline_a"] = {"result_digest": facts["a"]["row"].get("result_digest"),
                                     "outcome": facts["a"]["row"].get("outcome"), "file": facts["a"]["file"],
                                     "sha256": facts["a"]["sha256"]}
        rec["facts"]["offline_b"] = {"result_digest": facts["b"]["row"].get("result_digest"),
                                     "outcome": facts["b"]["row"].get("outcome"), "file": facts["b"]["file"],
                                     "sha256": facts["b"]["sha256"]}
        rec["facts"]["offline_identical"] = facts["a"]["sha256"] == facts["b"]["sha256"]

    def _database(self, rec, ctx):
        extra = [self.cfg["db_site"]] if self.cfg.get("db_site") else []
        out, row = self._investigate(ctx, [ctx["run_dir"] / "collected" / "bundle", "--json"],
                                     "investigation_database", extra, {"CA_PG_DEMO_PORT": "0"})
        write_exclusive(ctx["run_dir"] / "database.json", out)
        rec["facts"]["database"] = {"verified": row.get("verified") is True, "outcome": row.get("outcome"),
                                    "result_digest": row.get("result_digest")}
        rec["facts"]["database_matches_offline"] = (row.get("verified") is True and row.get("result_digest")
                                                    == rec["facts"]["offline_a"]["result_digest"])

    def _audit(self, rec, ctx, required):
        dest = ctx["run_dir"] / "audit.log"
        if dest.exists():
            return
        code, out, err = self.runner.run([self.cfg["docker"], "exec", f"{ctx['cluster']}-control-plane", "cat",
                                          AUDIT_LOG], timeout=120)
        if code != 0:
            if required:
                raise StageFailed("audit", "audit log unavailable")
            return
        write_exclusive(dest, out)
        count, events = classify_audit(out.decode("utf-8", "replace").splitlines(), ctx["audit_offset"],
                                       expected_driver_writes(ctx["spec"]))
        rec["security_events"] = {"audit_evidence": count > 0, "events": events}
        if required and count == 0:
            raise StageFailed("audit", "the audit log holds no collector requests: S1 evidence missing")

    def _teardown(self, rec, ctx):
        self._cmd(ctx, [self.cfg["kind"], "delete", "cluster", "--name", ctx["cluster"]], "teardown", timeout=300)
        out = self._cmd(ctx, [self.cfg["kind"], "get", "clusters"], "teardown", timeout=60)
        if ctx["cluster"] in out.decode("utf-8", "replace").split():
            raise StageFailed("teardown", "the cluster still exists")
        ctx["torn_down"] = True
        rec["cleanup"]["cluster_deleted"] = True

    def _cleanup(self, rec, ctx):
        if ctx["torn_down"]:
            pass
        elif ctx["created"]:
            self.runner.run([self.cfg["kind"], "delete", "cluster", "--name", ctx["cluster"]], timeout=300)
            code, out, _ = self.runner.run([self.cfg["kind"], "get", "clusters"], timeout=60)
            rec["cleanup"]["cluster_deleted"] = code == 0 and ctx["cluster"] not in out.decode("utf-8", "replace").split()
        else:
            rec["cleanup"]["cluster_deleted"] = True
        shutil.rmtree(ctx["work"], ignore_errors=True)
        rec["cleanup"]["work_removed"] = not Path(ctx["work"]).exists()


def scan_bytes(data, needles):
    return sorted({n for n in needles if n.encode("utf-8") in data})


def canonical_record(rec):
    return canonical(rec)
