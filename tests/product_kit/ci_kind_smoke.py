"""CI smoke for the product kit on a real runner (INTERNAL VALIDATION — EXAMPLE, NOT HELD OUT).

  negative   real egress probes on a runner that HAS egress: the executor must classify every run
             ``execution_failed`` at ``isolation_pre`` and create no cluster.
  rehearse   one developer EXAMPLE run on a real kind cluster through the same path (real candidate checkout,
             collector, offline replay x2, database replay, audit), never isolated; then freeze, anchor and check
             that scoring refuses a rehearsal.
  provision  before isolation: pull the kind node and PostgreSQL images by digest, and copy the workload image
             with every platform and its index digest into an OCI archive (nothing is pulled once isolated).
  isolated   a genuinely isolated, non-rehearsal execution of one developer EXAMPLE family (three runs), run as an
             OS user whose egress the disposable CI runner blocks; then freeze, anchor and compute the machine
             facts. No scorer records exist, so the outcome is "incomplete" by design: the adapter never scores.

Everything runs outside the repository in a work directory given on the command line. Not an evaluation.
"""

import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from pk_fixtures import LABEL, REPO, example_spec, example_truth  # noqa: E402

import pk_candidate as C  # noqa: E402
import pk_custody as K  # noqa: E402
import pk_executor as X  # noqa: E402
import pk_log as L  # noqa: E402
import pk_scoring as P  # noqa: E402
from pk_common import KitError  # noqa: E402


def prepare(work, families):
    specs_dir, store = work / "specs", work / "truthstore"
    specs_dir.mkdir(parents=True)
    store.mkdir()
    commitments = []
    for fam, cat in families.items():
        sp, tp = specs_dir / f"{fam}.spec.json", work / f"{fam}.truth.json"
        spec = example_spec(fam)
        spec["collection"].update(session_seconds=90, final_wait_seconds=20, incident_window_seconds=[10, 80])
        spec["actions"][0]["at_seconds"] = 30
        sp.write_text(json.dumps(spec, indent=1), encoding="utf-8")
        tp.write_text(json.dumps(example_truth(fam, cat), indent=1), encoding="utf-8")
        commitments.append(K.commit_family(sp, tp, specs_dir))
        shutil.move(str(tp), store / f"{fam}.truth.json")
        shutil.move(str(specs_dir / f"{fam}.truth.salt"), store / f"{fam}.truth.salt")
    manifest = C.load_candidate_manifest()
    seal = K.make_seal(commitments, manifest, C.toolkit_manifest(REPO), "internal", LABEL, "ci-example")
    specs = {fam: K.open_spec(seal, specs_dir / f"{fam}.spec.json", specs_dir / f"{fam}.spec.salt")
             for fam in families}
    return seal, specs, manifest, store


def executor(args, work, seal, specs, manifest, rehearsal, isolated=False):
    def verify():
        report = C.verify_candidate(args.candidate, REPO, manifest, sys.executable, args.db_site, args.db_wheels)
        if report["toolkit_manifest_sha256"] != seal["toolkit_manifest_sha256"]:
            raise KitError("toolkit differs from the sealed toolkit manifest")
        return report
    (work / "work").mkdir()
    cfg = {"kind": args.kind, "kubectl": args.kubectl, "docker": "docker", "interpreter": sys.executable,
           "candidate_root": args.candidate, "db_site": args.db_site, "work_root": str(work / "work"),
           "probes": None, "firewall_commands": [["sudo", "-n", "iptables-save"]], "image_archives": [],
           "session_id": "ci-example-session", "candidate_user": args.candidate_user,
           "candidate_work_root": args.candidate_work, "protected_paths": args.protected}
    if rehearsal:
        cfg["rehearsal_max_runs"] = 1
    if isolated:
        cfg["image_archives"] = [args.image_archive]
        cfg["firewall_commands"] = [["sudo", "-n", "iptables-save"], ["sudo", "-n", "ip6tables-save"]]
    return X.Executor(cfg, X.SystemRunner(), seal, specs, work / "outputs", manifest, verify, rehearsal=rehearsal)


def negative(args):
    work = Path(args.work)
    seal, specs, manifest, _ = prepare(work, {"EX-R1a": "R1"})
    records = executor(args, work, seal, specs, manifest, rehearsal=False).run_session()
    report = L.verify_log(work / "outputs" / "attempts.log", seal)
    out = {rid: (r["status"], r["failure_stage"]) for rid, r in ((x["run_id"], x) for x in records)}
    print(json.dumps({"runs": out, "log_runs": report["runs"], "session_ended": report["session_ended"]}, indent=1))
    assert len(records) == 3, "every sealed run must be attempted and recorded"
    for r in records:
        assert (r["status"], r["failure_stage"]) == ("execution_failed", "isolation_pre"), r["run_id"]
        assert any(p["reachable"] for p in r["isolation"]["pre"]), "the runner has egress; a probe must see it"
        assert [s["name"] for s in r["stages"]] == ["verification", "isolation_pre"], r["stages"]
        assert not r["isolation"]["verified"]
    print("negative isolation check: every run refused at isolation_pre, no cluster created")


def rehearse(args):
    work = Path(args.work)
    seal, specs, manifest, store = prepare(work, {"EX-R1a": "R1"})
    records = executor(args, work, seal, specs, manifest, rehearsal=True).run_session()
    rec = records[0]
    summary = {k: rec[k] for k in ("run_id", "status", "failure_stage", "rehearsal")}
    summary.update(stages=[(s["name"], s["status"]) for s in rec["stages"]], facts=rec["facts"],
                   isolation_verified=rec["isolation"]["verified"], security_events=rec["security_events"],
                   cleanup=rec["cleanup"])
    print(json.dumps(summary, indent=1, default=str))
    assert rec["rehearsal"] and not rec["isolation"]["verified"]
    assert rec["status"] == "completed", f"rehearsal failed at {rec['failure_stage']}"
    assert rec["facts"]["offline_identical"] and rec["facts"]["database_matches_offline"]
    assert rec["security_events"]["audit_evidence"], "the audit log must record the collector's requests"
    assert not rec["security_events"]["events"], "the collector made a request outside its designed allowlist"
    assert rec["cleanup"]["cluster_deleted"] and rec["cleanup"]["work_removed"]
    assert not rec["facts"].get("token_in_outputs")
    out = work / "outputs"
    freeze = K.freeze_outputs(out, seal)
    rep = L.verify_log(out / "attempts.log", seal)
    anchors = [dict(L.make_anchor(rep, "ci"), seq=1, entry_sha256=rep["by_seq"][1]),
               L.make_anchor(rep, "ci", freeze["aggregate_sha256"])]
    spec_paths = {f: (work / "specs" / f"{f}.spec.json", work / "specs" / f"{f}.spec.salt") for f in specs}
    try:
        P.score(seal, out, freeze, anchors, K.DirectoryTruthStore(store), spec_paths, {})
    except KitError as exc:
        assert "rehearsal" in str(exc), exc
        print(f"scoring refused the rehearsal as required: {exc}")
    else:
        raise AssertionError("scoring accepted a rehearsal")


def provision(args):
    manifest = C.load_candidate_manifest()
    compose = (Path(args.candidate) / "db/test/compose.yaml").read_text(encoding="utf-8")
    postgres = re.findall(r"image:\s*(\S+@sha256:[0-9a-f]{64})", compose)
    assert len(postgres) == 1, postgres
    for ref in (manifest["images"]["kind_node"], postgres[0]):
        subprocess.run(["docker", "pull", ref], check=True)
    name_tag, dig = manifest["images"]["workload"].split("@")
    repo, tag = name_tag.rsplit(":", 1)
    out = Path(args.image_archive)
    subprocess.run(["skopeo", "copy", "--all", "--preserve-digests", f"docker://{repo}@{dig}",
                    f"oci-archive:{out}:{repo}:{tag}"], check=True)
    print(json.dumps({"kind_node": manifest["images"]["kind_node"], "postgres": postgres[0],
                      "workload_archive": str(out), "workload": manifest["images"]["workload"]}, indent=1))


def isolated(args):
    work = Path(args.work)
    seal, specs, manifest, store = prepare(work, {"EX-R1a": "R1"})
    work.chmod(0o700)                       # specifications, truth and outputs: never readable by the candidate
    records = executor(args, work, seal, specs, manifest, rehearsal=False, isolated=True).run_session()
    for rec in records:
        print(json.dumps({"run_id": rec["run_id"], "status": rec["status"], "failure_stage": rec["failure_stage"],
                          "detail": rec["facts"].get("failure_detail"),
                          "stages": [(s["name"], s["status"]) for s in rec["stages"]],
                          "isolation": rec["isolation"], "security_events": rec["security_events"],
                          "offline_identical": rec["facts"].get("offline_identical"),
                          "database_matches_offline": rec["facts"].get("database_matches_offline"),
                          "engine_outcome": (rec["facts"].get("offline_a") or {}).get("outcome"),
                          "cleanup": rec["cleanup"]}, indent=1))
    out = work / "outputs"
    session = json.loads((out / "session-verification.json").read_text(encoding="utf-8"))
    print(json.dumps({"trusted": session["trusted"], "session_drift_baseline": session["integrity"]}, indent=1))
    assert session["trusted"]["db_site_trusted"], "the driver tree must be verified against its admitted wheels"
    freeze = K.freeze_outputs(out, seal)
    rep = L.verify_log(out / "attempts.log", seal)
    anchors = [dict(L.make_anchor(rep, "ci"), seq=1, entry_sha256=rep["by_seq"][1]),
               L.make_anchor(rep, "ci", freeze["aggregate_sha256"])]
    spec_paths = {f: (work / "specs" / f"{f}.spec.json", work / "specs" / f"{f}.spec.salt") for f in specs}
    summary = P.score(seal, out, freeze, anchors, K.DirectoryTruthStore(store), spec_paths, {})
    print(json.dumps({k: summary[k] for k in ("label", "threshold_outcome", "runs", "security_blockers")}, indent=1))
    print(json.dumps({t: {k: v for k, v in summary["thresholds"][t].items() if k != "detail"}
                      for t in ("T5", "T6")}, indent=1))
    for rec in records:
        assert rec["status"] == "completed", (rec["run_id"], rec["failure_stage"], rec["facts"].get("failure_detail"))
        assert rec["isolation"]["verified"] and not rec["rehearsal"]
        for key in ("candidate_boundary", "database_boundary"):
            checks = rec["facts"][key]["checks"]
            assert checks and all(c["denied"] for c in checks), (rec["run_id"], key)
            assert all(c["ok"] for c in rec["facts"][key]["controls"]), (rec["run_id"], key)
            print(f"{rec['run_id']} {key}: {len(checks)} boundaries denied, controls passed")
            for c in checks:
                print(f"   denied  {c['kind']:<9} {c['target']}  ({c['detail']})")
    assert summary["thresholds"]["T5"]["status"] == "pass"
    assert summary["thresholds"]["T6"]["status"] in ("pass", "incomplete") and not summary["thresholds"]["T6"]["detail"]["hits"]
    assert summary["security_blockers"]["S1"]["state"] == "no_events_observed"
    assert summary["threshold_outcome"] == "incomplete"          # no scorer records: never scored by the kit
    print("isolated example execution: 3 runs completed with verified isolation; T5 and T6 machine facts pass; "
          "S1 no events observed; not scored (no scorers)")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("mode", choices=("negative", "rehearse", "provision", "isolated"))
    p.add_argument("--candidate", required=True)
    p.add_argument("--work", required=True)
    p.add_argument("--kind", default=None)
    p.add_argument("--kubectl", default=None)
    p.add_argument("--db-site", default=None)
    p.add_argument("--image-archive", default=None)
    p.add_argument("--db-wheels", default=None, help="wheels the driver tree came from (trusted verification)")
    p.add_argument("--candidate-user", default=None, help="the unprivileged OS user every candidate step runs as")
    p.add_argument("--candidate-work", default=None, help="setgid directory shared with the candidate's group")
    p.add_argument("--protected", action="append", default=[], help="a path the candidate must not read")
    args = p.parse_args()
    {"negative": negative, "rehearse": rehearse, "provision": provision, "isolated": isolated}[args.mode](args)


if __name__ == "__main__":
    main()
