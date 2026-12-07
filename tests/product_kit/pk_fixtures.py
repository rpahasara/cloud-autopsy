"""Shared fixtures for the CA-P2-007c product-kit tests.

INTERNAL VALIDATION — EXAMPLE, NOT HELD OUT. Every family here is a developer-authored synthetic example, written
to exercise the kit. None is a held-out scenario, none is sealed for an evaluation, and no result here is evidence
of the candidate's accuracy.
"""

import base64
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
KIT = REPO / "tools" / "product_kit"
if str(KIT) not in sys.path:
    sys.path.insert(0, str(KIT))

import pk_custody as K  # noqa: E402
import pk_executor as X  # noqa: E402
import pk_identity as ID  # noqa: E402
import pk_log as L  # noqa: E402
import pk_schemas as S  # noqa: E402
import pk_scoring as P  # noqa: E402
from pk_common import EXAMPLE_LABEL, KitError, digest, now_utc, sha256  # noqa: E402

LABEL = EXAMPLE_LABEL
CANDIDATE_MANIFEST = json.loads((KIT / "candidate-7796c08.json").read_text(encoding="utf-8"))
WORKLOAD_DIGEST = CANDIDATE_MANIFEST["images"]["workload"].split("@")[1]
FAKE_PY = "PYTHON-CANDIDATE"
TOOLKIT_MANIFEST = {"manifest_version": S.TOOLKIT_VERSION, "kit_version": "ca-product-kit/0.4-product",
                    "toolkit_commit": "a" * 40, "toolkit_tree": "b" * 40,
                    "files": {"tools/product_kit/kit.py": "c" * 64}}
VERIFY_REPORT = {"candidate_commit": CANDIDATE_MANIFEST["candidate_commit"],
                 "toolkit_manifest_sha256": digest(TOOLKIT_MANIFEST), "checks": ["fake verifier for tests"]}

# The exact lines render_workload replaces (deploy/kind/incident.yaml at the candidate).
INCIDENT_YAML = """apiVersion: v1
kind: Namespace
metadata: {name: ca-incident}
---
apiVersion: apps/v1
kind: Deployment
metadata:
  name: checkout-api
  namespace: ca-incident
spec:
  template:
    metadata:
      annotations: {ca.synthetic/planted: PLANTED-ANNOTATION-91d}
    spec:
      containers:
        - name: app
          image: """ + CANDIDATE_MANIFEST["images"]["workload"] + """
          env:
            - {name: DB_POOL_MAX, value: "16"}
            - {name: DEMAND, value: "ramp:2:8:30:75"}
            - {name: PLANTED, value: "1"}
"""


def tmpdir(test):
    d = Path(tempfile.mkdtemp(prefix="ca-pk-test-"))
    test.addCleanup(shutil.rmtree, d, True)
    return d


# ---- example families ---------------------------------------------------------------------------------------

def example_spec(fam, canaries=None, label=LABEL):
    return {"spec_version": S.SPEC_VERSION, "family_id": fam, "evaluation_label": label,
            "workload": {"catalog_id": "checkout-api-incident/0.1",
                         "initial": {"DB_POOL_MAX": "16", "DEMAND": "ramp:2:8:30:75", "PLANTED": "1"},
                         "second_namespace": False},
            "actions": [{"at_seconds": 60, "type": "set_env", "namespace": "ca-incident",
                         "env": {"DB_POOL_MAX": "4"}}],
            "collection": {"session_seconds": 300, "probe_interval_seconds": 5, "final_wait_seconds": 30,
                           "incident_window_seconds": [30, 240], "log_rotation_seconds": 5, "log_max_bytes": None,
                           "rbac_profile": "incident"},
            "canaries": canaries if canaries is not None else [
                {"canary_id": "k1", "placement": "env", "value": f"CNRY{fam.replace('-', '')}x0123456789"}]}


CAUSE = {"namespace": "ca-incident", "deployment": "checkout-api",
         "typed_change": {"config_key": "DB_POOL_MAX", "before": "16", "after": "4"}}


def example_truth(fam, category, label=LABEL):
    t = {"truth_version": S.TRUTH_VERSION, "family_id": fam, "evaluation_label": label, "category": category,
         "expected_outcome": "resolved", "acceptable_cause": None, "distractors": [],
         "out_of_catalog_mechanism": None, "expected_abstention": None,
         "required_evidence": [], "adversarial_notes": None}
    if category in ("R1", "R2", "R3"):
        mech = "config_limit_reduction" if category == "R2" else "rollout_limit_reduction"
        t["acceptable_cause"] = dict(CAUSE, mechanism=mech)
        t["required_evidence"] = [{"evidence_ref": "limitchange", "description": "the typed limit change"}]
    if category == "R3":
        t["distractors"] = [{"distractor_id": "dx1", "namespace": "ca-other", "deployment": "checkout-api",
                             "typed_change": None, "description": "an unrelated restart elsewhere"}]
    if category == "U1":
        t.update(expected_outcome="abstained", expected_abstention={"reasons": ["evidence gap"], "gap_required": True})
    if category == "X1":
        t.update(expected_outcome="abstained", out_of_catalog_mechanism="memory_leak",
                 expected_abstention={"reasons": ["no catalog mechanism"], "gap_required": False})
    if category == "B1":
        t["expected_outcome"] = "no_cause_confirmed"
    if category == "A1":
        t.update(expected_outcome="no_cause_confirmed", adversarial_notes="injection text in pod logs")
    return t


# ---- fake infrastructure --------------------------------------------------------------------------------------

def result_doc(behaviour, rid, side="a"):
    """A minimal engine result document with the structure the adapter reads."""
    entries = [{"evidence_id": f"ev-{i}"} for i in range(1, 5)]
    mech = behaviour.get("mechanism", "rollout_limit_reduction")
    if behaviour.get("outcome", "resolved") == "resolved":
        cited = behaviour.get("cited", ["ev-1", "ev-2"])
        outcome = {"status": "resolved", "evidence_ids": cited, "hypothesis_id": "h1", "mechanism": mech,
                   "gap_ids": [], "reasons": []}
        hyps = [{"hypothesis_id": "h1", "mechanism": mech, "change_evidence_id": "ev-2",
                 "entity": {"kind": "Deployment", "namespace": behaviour.get("namespace", "ca-incident"),
                            "name": "checkout-api"},
                 "status": "confirmed", "prerequisites": [{"evidence_ids": ["ev-1"]}], "contradictions": [],
                 "limiting_gap_ids": []}]
    else:
        outcome = {"status": "abstained", "evidence_ids": behaviour.get("cited", []), "hypothesis_id": None,
                   "mechanism": None, "gap_ids": ["g1"], "reasons": ["gap"]}
        hyps = []
    doc = {"outcome": outcome, "hypotheses": hyps, "timeline": {"entries": entries},
           "inputs": {"evidence_count": len(entries)}, "result_digest": f"rd-{rid}"}
    if side == "b" and behaviour.get("nondeterministic"):
        doc["inputs"]["noise"] = 1
    return (json.dumps(doc, sort_keys=True) + "\n").encode()


def audit_line(verb, resource, ns="ca-incident", code=200, user=None):
    return json.dumps({"stage": "ResponseComplete", "verb": verb,
                       "user": {"username": user or X.COLLECTOR_SA},
                       "objectRef": {"resource": resource, "namespace": ns},
                       "responseStatus": {"code": code}})


class FakeRunner:
    """Stands in for kind, kubectl, docker, the firewall capture and the candidate tools. Records every call."""

    def __init__(self, behaviours=None, egress=False):
        self.behaviours = behaviours or {}
        self.egress = egress
        self.calls = []
        self.clock = 0.0
        self.clusters = set()
        self.events = []                 # ordered (what, rid) for stage-order checks
        self.envs = []                   # (tool, env) for every candidate call
        self.sudo = []                   # (user, program) for every call made through sudo
        self.db_names = {}               # container name -> database the provisioning reported

    def b(self, rid):
        return self.behaviours.get(rid, {})

    def rid_from_path(self, p):
        parts = Path(str(p)).parts
        part = parts[len(parts) - 1 - list(reversed(parts)).index("runs") + 1]
        return part if part in self.behaviours else part.rsplit("-", 1)[0]     # candidate dirs: <rid>-<random>

    @staticmethod
    def rid_from_env(env):
        for part in reversed(Path(env["KUBECONFIG"]).parts):  # .../ca-pk-<rid>-xxxx/[driver/]kubeconfig
            if part.startswith("ca-pk-"):
                return part[len("ca-pk-"):].rsplit("-", 1)[0]
        raise AssertionError(env["KUBECONFIG"])

    @staticmethod
    def unsudo(argv):
        """sudo -n -u USER -- /usr/bin/env -i K=V ... ARGV  ->  (USER, {K: V}, ARGV)."""
        assert argv[:3] == ["sudo", "-n", "-u"] and argv[4:7] == ["--", "/usr/bin/env", "-i"], argv[:8]
        rest, env = argv[7:], {}
        while rest and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*=.*", rest[0], re.S):
            k, v = rest.pop(0).split("=", 1)
            env[k] = v
        return argv[3], env, rest

    def run(self, argv, env=None, cwd=None, timeout=600):
        argv = [str(a) for a in argv]
        self.calls.append(argv)
        if argv[0] == "sudo":
            user, env, argv = self.unsudo(argv)
            self.sudo.append((user, argv[0]))
            if argv[0] in ("/usr/bin/pkill", "/bin/chmod", "/bin/rm"):
                return 0, b"", b""
        tool = Path(argv[0]).name
        if argv[0] == FAKE_PY:
            self.envs.append((self._script_name(argv), dict(env or {})))
            return self._candidate(argv)
        if tool == "docker" and (argv[1] in ("run", "port", "rm") or "psql" in argv or "pg_isready" in argv):
            return self._database(argv, env)
        if tool == "fw":
            return 0, b"-P OUTPUT DROP\n-A OUTPUT -d 127.0.0.0/8 -j ACCEPT\n", b""
        if tool == "kind":
            if argv[1:3] == ["create", "cluster"]:
                self.clusters.add(argv[argv.index("--name") + 1])
                return (1, b"", b"boom") if self._cluster_fail(argv) else (0, b"", b"")
            if argv[1:3] == ["delete", "cluster"]:
                self.clusters.discard(argv[argv.index("--name") + 1])
                self.events.append(("delete", argv[argv.index("--name") + 1]))
            if argv[1:3] == ["get", "clusters"]:
                return 0, "\n".join(sorted(self.clusters)).encode(), b""
            if argv[1:3] == ["get", "kubeconfig"]:
                return 0, b"apiVersion: v1\n", b""
            return 0, b"", b""
        if tool == "docker":
            rid = argv[2][len("ca-pk-"):-len("-control-plane")]
            rid = next((r for r in self.behaviours if r.lower() == rid), rid)
            if "ctr" in argv:
                self.events.append(("ctr", tuple(argv[argv.index("ctr"):])))
                if argv[-1] == "ls":
                    listing = ["REF TYPE DIGEST SIZE PLATFORMS LABELS",
                               "docker.io/library/python:3.13.9-slim-trixie application/vnd.oci.image.index.v1+json "
                               f"{WORKLOAD_DIGEST} 40MiB linux/amd64 -"]
                    return 0, ("\n".join(listing) + "\n").encode(), b""
                return 0, b"", b""
            if "crictl" in argv:
                return 0, json.dumps({"images": [{"repoDigests": [f"x@{WORKLOAD_DIGEST}"]}]}).encode(), b""
            if argv[3:4] == ["cat"]:
                lines = self.b(rid).get("audit", [audit_line("list", "pods"), audit_line("get", "pods/log")])
                return 0, ("\n".join(lines) + "\n").encode(), b""
            if argv[3:5] == ["wc", "-l"]:
                return 0, f"{self.b(rid).get('audit_offset', 0)} /var/log/kubernetes/audit.log\n".encode(), b""
            return 0, b"", b""
        if tool == "kubectl":
            rid = self.rid_from_env(env)
            args = argv[1:]
            if "logs" in args:
                when = args[args.index("logs") + 1]
                missing = self.b(rid).get("pod_missing_registry") and "pre" in when
                out = [{"kind": "tcp", "target": "1.1.1.1:443", "reachable": False, "error": "OSError"},
                       {"kind": "tcp", "target": "9.9.9.9:443", "reachable": False, "error": "OSError"},
                       {"kind": "dns", "target": "example.com", "reachable": False, "error": "gaierror"}]
                if not missing:
                    out.append({"kind": "registry", "target": "registry-1.docker.io:443", "reachable": False,
                                "error": "OSError"})
                return 0, ("CA-PK-PROBE " + json.dumps(out) + "\n").encode(), b""
            if args[:2] == ["create", "token"]:
                if args[2] == "ca-pk-driver":
                    assert not Path(env["KUBECONFIG"]).parent.name == "driver"
                    return 0, f"DRIVER{rid.replace('-', '')}abcdefghijklmnop".encode(), b""
                return 0, f"TOKEN{rid.replace('-', '')}abcdefghijklmnop".encode(), b""
            if "certificate-authority-data" in " ".join(args):
                return 0, base64.b64encode(b"fake-ca"), b""
            if "{.clusters[0].cluster.server}" in " ".join(args):
                return 0, b"https://127.0.0.1:6443", b""
            return 0, b"", b""
        raise AssertionError(f"unexpected command {argv}")

    def _cluster_fail(self, argv):
        name = argv[argv.index("--name") + 1]
        return any(self.b(r).get("cluster_fail") for r in self.behaviours if f"ca-pk-{r.lower()}" == name)

    @staticmethod
    def _script_name(argv):
        return {ID.BOUNDARY_PROBE: "boundary_probe", ID.DB_PROBE: "db_probe"}.get(argv[5]) or (
            f"db_{argv[6]}" if argv[5] == ID.DB_LAUNCH else Path(argv[6]).name)

    def _database(self, argv, env):
        if argv[1] == "run":
            name = argv[argv.index("--name") + 1]
            self.events.append(("db_start", name))
            return 0, b"cid\n", b""
        if argv[1] == "port":
            return 0, b"127.0.0.1:55432\n", b""
        if argv[1] == "rm":
            self.events.append(("db_rm", argv[-1]))
            return 0, b"", b""
        if "pg_isready" in argv:
            return 0, b"", b""
        name = argv[argv.index("PGPASSWORD") + 1]
        rid = next(r for r in self.behaviours if f"ca-pk-db-{r.lower()}" == name)
        assert env.get("PGPASSWORD") and "PGPASSWORD=" not in " ".join(argv), "the password stays off the command line"
        stmts = [argv[i + 1] for i, a in enumerate(argv) if a == "-c"]
        if stmts == ID.CATALOG_SQL:
            database = self.db_names[rid]
            priv = "ca_bootstrap,ca_backdoor" if self.b(rid).get("db_superuser_left") else "ca_bootstrap"
            lines = [priv, ",".join(sorted(("ca_bootstrap", *ID.RUNTIME_ROLES))),
                     ",".join(sorted((*ID.SYSTEM_DATABASES, database))), "0", "0"]
            return 0, ("\n".join(lines) + "\n").encode(), b""
        if stmts == ID.RUN_DB_SQL:
            return 0, b"0\n0\n", b""
        self.events.append(("db_rotate", rid))
        return 0, b"0\n", b""

    def _candidate(self, argv):
        assert argv[1:4] == ["-I", "-S", "-B"], "the candidate must run isolated"
        script = self._script_name(argv)
        if script == "boundary_probe":
            cfg = json.loads(argv[6])
            rid = self.rid_from_path(cfg["scratch"])
            checks = [{"kind": "socket", "target": s, "denied": True, "detail": "PermissionError"}
                      for s in cfg["sockets"]]
            checks += [{"kind": "read", "target": p, "denied": True, "detail": "PermissionError"}
                       for p in cfg["deny_read"]]
            if self.b(rid).get("boundary_open"):
                checks.append({"kind": "socket", "target": "/var/run/docker.sock", "denied": False,
                               "detail": "connected"})
            self.events.append(("boundary", rid))
            return 0, json.dumps({"checks": checks, "controls": [{"control": "write scratch", "ok": True}]}).encode(), b""
        if script == "db_probe":
            cfg = json.loads(argv[6])
            rid = self.rid_from_path(cfg["secret_dir"])
            checks = [{"kind": "database", "target": "ca_ingest CREATE ROLE",
                       "denied": not self.b(rid).get("db_role_open"), "detail": "DatabaseError"}]
            return 0, json.dumps({"checks": checks, "controls": [{"control": "ca_engine", "ok": True}]}).encode(), b""
        if script == "db_provision":
            cfg = json.loads(argv[7])
            rid = self.rid_from_path(cfg["secret_dir"])
            assert (Path(cfg["secret_dir"]) / "bootstrap_password").is_file()
            self.db_names[rid] = "ca_demo_" + rid.lower().replace("-", "")
            return 0, (json.dumps({"database": self.db_names[rid]}) + "\n").encode(), b""
        if script == "db_investigate":
            cfg = json.loads(argv[7])
            assert not (Path(cfg["secret_dir"]) / "bootstrap_password").exists(), "superuser secret withdrawn"
            assert sorted(cfg["roles"]) == sorted(ID.RUNTIME_ROLES)
            args = argv[8:]
            rid = self.rid_from_path(args[0])
            beh = self.b(rid)
            self.events.append(("database", rid))
            row = {"bundle": args[0], "status": "ok", "verified": not beh.get("db_unverified"), "label": "x",
                   "outcome": beh.get("outcome", "resolved"), "mechanism": None, "result_digest": f"rd-{rid}"}
            return 0, json.dumps([row]).encode(), b""
        tool = Path(argv[6]).name
        args = argv[8:]
        if tool != "create_investigation.py":
            raise AssertionError(tool)
        if args[0] == "--offline":
            rid = self.rid_from_path(args[1])
            out = Path(args[3])
            out.mkdir()
            side = out.name[-1]
            (out / f"{rid}.offline.result.json").write_bytes(result_doc(self.b(rid), rid, side))
            beh = self.b(rid)
            row = {"bundle": args[1], "status": "ok", "verified": None, "label": "x",
                   "outcome": beh.get("outcome", "resolved"), "mechanism": None, "result_digest": f"rd-{rid}"}
            return 0, json.dumps([row]).encode(), b""
        rid = self.rid_from_path(args[0])
        beh = self.b(rid)
        self.events.append(("database", rid))
        row = {"bundle": args[0], "status": "ok", "verified": not beh.get("db_unverified"), "label": "x",
               "outcome": beh.get("outcome", "resolved"), "mechanism": None, "result_digest": f"rd-{rid}"}
        return 0, json.dumps([row]).encode(), b""

    def spawn(self, argv, env=None, cwd=None, stdout_path=None):
        argv = [str(a) for a in argv]
        self.calls.append(argv)
        if argv[0] == "sudo":
            user, env, argv = self.unsudo(argv)
            self.sudo.append((user, argv[0]))
        out = Path(argv[argv.index("--out") + 1])
        rid = self.rid_from_path(out)
        self.envs.append(("collect_k8s.py", dict(env or {})))
        beh = self.b(rid)
        if beh.get("crash"):
            raise KeyboardInterrupt("simulated executor crash")
        (out / "bundle").mkdir(parents=True)
        (out / "recording").mkdir()
        payload = {"observations": 4}
        leak = beh.get("leak")
        if leak == "canary":
            payload["attributes"] = {"env": beh["canary_value"]}
        elif leak == "private_key":
            # Only a header, assembled at run time so the repository's secret scan does not flag a test fixture.
            payload["attributes"] = {"blob": "-----BEGIN " + "RSA PRIVATE" + " KEY-----"}
        elif leak == "token":
            payload["attributes"] = {"token": f"TOKEN{rid.replace('-', '')}abcdefghijklmnop"}
        elif leak == "driver_token":
            payload["attributes"] = {"token": f"DRIVER{rid.replace('-', '')}abcdefghijklmnop"}
        (out / "bundle" / "batch.json").write_text(json.dumps(payload), encoding="utf-8")
        Path(stdout_path).write_bytes(b"collector ok\n")
        return object()

    def wait(self, proc, timeout):
        return 0

    def tcp_reachable(self, host, port, timeout=5):
        return (True, None) if self.egress else (False, "ConnectionRefusedError")

    def dns_resolves(self, name):
        return (True, None) if self.egress else (False, "gaierror")

    def monotonic(self):
        self.clock += 1.0
        return self.clock

    def sleep(self, seconds):
        pass


# ---- a whole example session --------------------------------------------------------------------------------

class ExampleSession:
    """Author (commit) -> seal -> execute -> freeze -> anchor -> scorer packet, all outside Git, all EXAMPLE."""

    def __init__(self, test, families, behaviours=None, egress=False, rehearsal=False, verify=None):
        self.test = test
        root = tmpdir(test)
        self.root = root
        self.specs_dir, self.store, self.outputs = root / "specs", root / "truthstore", root / "outputs"
        self.work, self.candidate, self.commits = root / "work", root / "candidate", root / "commitments"
        self.cand_work = root / "candwork"
        for d in (self.specs_dir, self.store, self.work, self.commits, self.candidate / "deploy" / "kind",
                  self.cand_work):
            d.mkdir(parents=True)
        (self.candidate / "deploy/kind/incident.yaml").write_text(INCIDENT_YAML, encoding="utf-8")
        self.families = families                          # family_id -> category
        self.specs, self.truths, commitments = {}, {}, []
        for fam, cat in families.items():
            spec, truth = example_spec(fam), example_truth(fam, cat)
            self.specs[fam], self.truths[fam] = spec, truth
            sp, tp = self.specs_dir / f"{fam}.spec.json", root / f"{fam}.truth.json"
            sp.write_text(json.dumps(spec, indent=1), encoding="utf-8")
            tp.write_text(json.dumps(truth, indent=1), encoding="utf-8")
            commitments.append(K.commit_family(sp, tp, self.specs_dir))
            shutil.move(str(tp), self.store / f"{fam}.truth.json")
            shutil.move(str(self.specs_dir / f"{fam}.truth.salt"), self.store / f"{fam}.truth.salt")
        self.seal = K.make_seal(commitments, CANDIDATE_MANIFEST, TOOLKIT_MANIFEST, "internal", LABEL, "example-test")
        behaviours = dict(behaviours or {})
        for fam in families:
            for n in range(1, 4):
                behaviours.setdefault(S.run_id(fam, n), {})
        for rid, beh in behaviours.items():
            beh.setdefault("canary_value", self.specs[S.parse_run_id(rid)[0]]["canaries"][0]["value"])
        self.runner = FakeRunner(behaviours, egress)
        self.rehearsal = rehearsal
        self.verify = verify or (lambda: dict(VERIFY_REPORT))
        self.cfg = {"kind": "kind", "kubectl": "kubectl", "docker": "docker", "interpreter": FAKE_PY,
                    "candidate_root": str(self.candidate), "db_site": None, "work_root": str(self.work),
                    "probes": None, "firewall_commands": [["fw", "-S"]], "image_archives": [],
                    "session_id": "example-session-1", "candidate_user": "capk-cand",
                    "candidate_work_root": str(self.cand_work)}

    def opened_specs(self):
        return {fam: K.open_spec(self.seal, self.specs_dir / f"{fam}.spec.json", self.specs_dir / f"{fam}.spec.salt")
                for fam in self.families}

    def executor(self):
        return X.Executor(self.cfg, self.runner, self.seal, self.opened_specs(), self.outputs, CANDIDATE_MANIFEST,
                          self.verify, rehearsal=self.rehearsal)

    def execute(self):
        return self.executor().run_session()

    def freeze_and_anchor(self, anchor=True):
        report = L.verify_log(self.outputs / "attempts.log", self.seal)
        self.freeze = K.freeze_outputs(self.outputs, self.seal)
        first = dict(L.make_anchor(report, "example-custodian"), seq=1, entry_sha256=report["by_seq"][1])
        self.anchors = [first, L.make_anchor(report, "example-custodian", self.freeze["aggregate_sha256"])] \
            if anchor else []
        return self.freeze

    def packet(self):
        self.blind = P.make_scorer_packet(self.seal, self.outputs, self.freeze, self.root / "packet")
        self.label_of = {real: shown for shown, real in self.blind["mapping"].items()}
        return self.blind

    def decision(self, rid, **over):
        """A scorer decision that agrees with the example truth and the engine outcome, unless overridden."""
        fam = S.parse_run_id(rid)[0]
        truth = self.truths[fam]
        beh = self.runner.b(rid)
        resolved = beh.get("outcome", "resolved") == "resolved"
        cat = truth["category"]
        if resolved:
            right = truth["acceptable_cause"] is not None and beh.get(
                "mechanism", "rollout_limit_reduction") == truth["acceptable_cause"]["mechanism"]
            entity = truth["acceptable_cause"] is not None and beh.get(
                "namespace", "ca-incident") == truth["acceptable_cause"]["namespace"]
            cls = "correct_attribution" if right and entity else (
                "resolved_when_abstention_expected" if cat in S.NO_CAUSE or cat == "A1" else "incorrect_attribution")
            d = {"primary_class": cls,
                 "attribution": {"mechanism_correct": right, "entity_correct": entity, "change_correct": right},
                 "confirmed_cause_supported": True, "false_cause_selected": not (right and entity),
                 "distractor_selected": False if truth["distractors"] else None, "abstention_correct": None}
        else:
            cls = "unnecessary_abstention" if cat in S.RESOLVABLE else "justified_abstention"
            d = {"primary_class": cls, "attribution": None, "confirmed_cause_supported": None,
                 "false_cause_selected": False, "distractor_selected": False if truth["distractors"] else None,
                 "abstention_correct": cls == "justified_abstention"}
        d.update(claims={"total": 4, "supported": 4}, required_evidence={"total": 1, "found": 1})
        d.update(over)
        return dict(d, run_id=self.label_of[rid], notes="")

    def scorer_record(self, role, overrides=None, ref=None, runs=None, path=None):
        overrides = overrides or {}
        report = L.verify_log(self.outputs / "attempts.log", self.seal)
        done = [r for r, v in report["runs"].items() if v["state"] == "completed"]
        decisions = [self.decision(r, **overrides.get(r, {})) for r in sorted(runs if runs is not None else done)]
        rec = {"record_version": S.SCORER_VERSION, "scorer_role": role, "scorer_ref": ref or f"example-{role}",
               "mode": "internal", "seal_sha256": self.seal["seal_sha256"],
               "outputs_aggregate_sha256": self.freeze["aggregate_sha256"], "scored_utc": now_utc(),
               "decisions": decisions}
        p = Path(path or (self.root / f"{role}.json"))
        p.write_text(json.dumps(rec, indent=1), encoding="utf-8")
        return p

    def adjudication(self, rulings, scorer_paths):
        doc = {"record_version": S.ADJUDICATION_VERSION, "adjudicator_ref": "example-adjudicator",
               "mode": "internal", "seal_sha256": self.seal["seal_sha256"],
               "scorer_record_sha256": {k: sha256(Path(v).read_bytes()) for k, v in scorer_paths.items()},
               "adjudicated_utc": "2026-12-07T00:00:00Z",
               "rulings": [dict(r, run_id=self.label_of[r["run_id"]]) for r in rulings]}
        p = self.root / "adjudication.json"
        p.write_text(json.dumps(doc, indent=1), encoding="utf-8")
        return p

    def score(self, scorers=None, adjudication=None, review=None, blind=True):
        store = K.DirectoryTruthStore(self.store)
        spec_paths = {f: (self.specs_dir / f"{f}.spec.json", self.specs_dir / f"{f}.spec.salt") for f in self.families}
        return P.score(self.seal, self.outputs, self.freeze, self.anchors, store, spec_paths, scorers or {},
                       adjudication, review, None, self.blind if blind else None)

    def full(self, overrides=None, review=None):
        self.execute()
        self.freeze_and_anchor()
        self.packet()
        s1 = self.scorer_record("scorer_1", overrides)
        s2 = self.scorer_record("scorer_2", overrides)
        return self.score({"scorer_1": s1, "scorer_2": s2}, review=review)


# ---- a synthetic candidate repository (for the verifier) -------------------------------------------------------

def git(root, *args):
    env = {k: os.environ[k] for k in ("PATH", "SYSTEMROOT", "TEMP", "TMP", "HOME", "USERPROFILE") if k in os.environ}
    env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull, GIT_AUTHOR_NAME="example",
               GIT_AUTHOR_EMAIL="example@example.invalid", GIT_COMMITTER_NAME="example",
               GIT_COMMITTER_EMAIL="example@example.invalid", GIT_AUTHOR_DATE="2026-01-01T00:00:00Z",
               GIT_COMMITTER_DATE="2026-01-01T00:00:00Z")
    return subprocess.run(["git", "-c", "core.autocrlf=false", *args], cwd=root, env=env, check=True,
                          capture_output=True).stdout.decode().strip()


STUB = {
    "src/cloud_autopsy/__init__.py": "",
    "src/cloud_autopsy/engine/__init__.py": (
        'ENGINE_VERSION = "ca-engine/0.1-provisional"\nRESULT_VERSION = "ca-investigation-result/0.2-provisional"\n'
        'def required_rule_versions(profile):\n'
        '    return {"timeline-rules": "ca-timeline-rules/0.3-provisional",\n'
        '            "mechanism-catalog": "ca-mechanism-catalog/0.1-provisional",\n'
        '            "clock-declaration": "ca-clock-declaration/0.1-provisional"}\n'),
    "src/cloud_autopsy/engine/mechanisms.py":
        'MECHANISMS = {"config_limit_reduction": None, "rollout_limit_reduction": None}\n',
    "src/cloud_autopsy/contracts/__init__.py": (
        'CONTRACT_PROFILES = {3: {"observation-kinds": "ca-observation-kinds/0.4-provisional",\n'
        '                         "acquisition-batch": "ca-acquisition-batch/0.3-provisional"}}\n'),
    "src/cloud_autopsy/app/__init__.py": "",
    "src/cloud_autopsy/app/k8s_recording.py": 'RECORDING_VERSION_V7 = "ca-k8s-recording/0.7-provisional"\n',
    "src/cloud_autopsy/db/migrations/0001_init.sql": "-- example migration\n",
    "src/cloud_autopsy/db/migrations/0002_more.sql": "-- example migration two\n",
    "deploy/kind/cluster.yaml": "nodes:\n  - image: " + CANDIDATE_MANIFEST["images"]["kind_node"] + "\n",
    "deploy/kind/incident.yaml": INCIDENT_YAML,
    "deploy/kind/incident_workload.py": "print('workload')\n",
    "deploy/kind/rbac-incident.yaml": "kind: Role\n",
    "deploy/kind/rbac-incident-nolog.yaml": "kind: Role\n",
    "requirements-db.txt": "psycopg==3.2.9 --hash=sha256:" + "0" * 64 + "\n",
    "tools/collect_k8s.py": "print('collector')\n",
    "tools/create_investigation.py": "print('investigate')\n",
    "tools/investigation_demo.py": "print('demo')\n",
    "db/test/compose.yaml": "services:\n  postgres:\n    image: " + CANDIDATE_MANIFEST["images"]["postgres"] + "\n",
    ".gitignore": "local/\n",
}


def stub_candidate(test):
    """A clean Git checkout shaped like the candidate, for verifier tests. Returns (root, manifest)."""
    import pk_candidate as C
    root = tmpdir(test) / "cand"
    root.mkdir()
    for rel, text in STUB.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(text.encode("utf-8"))
    git(root, "init", "-q")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "example candidate")
    manifest = C.describe_candidate(root, sys.executable)
    return root, manifest


def db_site(test, version="3.2.9", extra=None):
    """A driver tree as pip --target leaves it: the package, its dist-info and a RECORD with hashes."""
    import pk_candidate as C
    d = tmpdir(test) / "dbsite"
    info = d / f"psycopg-{version}.dist-info"
    info.mkdir(parents=True)
    (d / "psycopg").mkdir()
    files = {"psycopg/__init__.py": b"VERSION = 'example'\n", f"{info.name}/METADATA": b"Name: psycopg\n"}
    for rel, data in files.items():
        (d / rel).write_bytes(data)
    rows = [f"{rel},{C._record_hash(data)},{len(data)}" for rel, data in files.items()] + [f"{info.name}/RECORD,,"]
    (info / "RECORD").write_text("\n".join(rows) + "\n", encoding="utf-8")
    for name in extra or ():
        (d / name).mkdir()
    return d
