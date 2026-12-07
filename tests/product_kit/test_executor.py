"""The executor driver, with a fake kind/kubectl/docker runner (no cluster, no network).

INTERNAL VALIDATION — EXAMPLE, NOT HELD OUT.
"""

import json
import unittest
from pathlib import Path

from pk_fixtures import WORKLOAD_DIGEST, ExampleSession, KitError, L, S, X, audit_line


class Isolation(unittest.TestCase):
    def test_successful_egress_probe_fails_the_run(self):
        s = ExampleSession(self, {"EX-R1a": "R1"}, egress=True)
        recs = s.execute()
        self.assertEqual({r["failure_stage"] for r in recs}, {"isolation_pre"})
        self.assertTrue(all(r["status"] == "execution_failed" and not r["isolation"]["verified"] for r in recs))
        self.assertFalse(any(c[0] == "kind" and c[1] == "create" for c in s.runner.calls),
                         "no cluster may be created after an isolation failure")

    def test_missing_pod_probe_fails_the_run(self):
        s = ExampleSession(self, {"EX-R1a": "R1"}, behaviours={"EX-R1a-r1": {"pod_missing_registry": True}})
        recs = {r["run_id"]: r for r in s.execute()}
        self.assertEqual(recs["EX-R1a-r1"]["failure_stage"], "isolation_pod_pre")
        self.assertEqual(recs["EX-R1a-r2"]["status"], "completed")
        self.assertTrue(recs["EX-R1a-r1"]["cleanup"]["cluster_deleted"])

    def test_isolation_needs_firewall_evidence(self):
        s = ExampleSession(self, {"EX-R1a": "R1"})
        s.cfg["firewall_commands"] = []
        with self.assertRaisesRegex(KitError, "firewall"):
            s.executor()

    def test_completed_run_records_verified_isolation_and_evidence(self):
        s = ExampleSession(self, {"EX-R1a": "R1"})
        rec = s.execute()[0]
        self.assertEqual(rec["status"], "completed")
        self.assertTrue(rec["isolation"]["verified"])
        self.assertEqual(len(rec["isolation"]["firewall_evidence_sha256"]), 2)
        for k in ("pre", "post", "pod_pre", "pod_post"):
            self.assertTrue(X.probes_blocked(rec["isolation"][k], X.DEFAULT_PROBES), k)
        self.assertTrue((s.outputs / "runs" / "EX-R1a-r1" / "firewall-pre-1.txt").is_file())


class Attempts(unittest.TestCase):
    def test_every_attempt_is_recorded_and_ordered_round_robin(self):
        s = ExampleSession(self, {"EX-R1a": "R1", "EX-U1": "U1"})
        recs = s.execute()
        self.assertEqual([r["run_id"] for r in recs],
                         ["EX-R1a-r1", "EX-U1-r1", "EX-R1a-r2", "EX-U1-r2", "EX-R1a-r3", "EX-U1-r3"])
        report = L.verify_log(s.outputs / "attempts.log", s.seal)
        self.assertEqual(len(report["runs"]), 6)

    def test_failed_attempt_is_kept_and_not_retried(self):
        s = ExampleSession(self, {"EX-R1a": "R1"}, behaviours={"EX-R1a-r2": {"cluster_fail": True}})
        recs = {r["run_id"]: r for r in s.execute()}
        self.assertEqual(recs["EX-R1a-r2"]["failure_stage"], "cluster")
        creates = [c for c in s.runner.calls if c[:3] == ["kind", "create", "cluster"]]
        self.assertEqual(len(creates), 3, "one cluster per repetition, no silent retry")
        self.assertTrue((s.outputs / "runs" / "EX-R1a-r2" / "execution.json").is_file())

    def test_interrupted_run_is_durable_and_never_rerun(self):
        s = ExampleSession(self, {"EX-R1a": "R1"}, behaviours={"EX-R1a-r2": {"crash": True}})
        with self.assertRaises(KeyboardInterrupt):
            s.execute()
        report = L.verify_log(s.outputs / "attempts.log", s.seal)
        self.assertEqual(report["runs"]["EX-R1a-r2"]["state"], "interrupted")
        self.assertFalse(report["session_ended"])
        s.runner.behaviours["EX-R1a-r2"] = {}             # resuming must still not re-run it
        recs = s.execute()
        self.assertEqual([r["run_id"] for r in recs], ["EX-R1a-r3"])
        report = L.verify_log(s.outputs / "attempts.log", s.seal)
        self.assertEqual(report["runs"]["EX-R1a-r2"]["failure_stage"], "interrupted")
        self.assertTrue(report["session_ended"])
        with self.assertRaisesRegex(KitError, "ended"):
            s.execute()

    def test_verification_failure_stops_the_session(self):
        calls = {"n": 0}

        def verify():
            calls["n"] += 1
            if calls["n"] >= 3:
                raise KitError("candidate verification failed: candidate checkout is not clean")
            from pk_fixtures import VERIFY_REPORT
            return dict(VERIFY_REPORT)
        s = ExampleSession(self, {"EX-R1a": "R1"}, verify=verify)
        recs = s.execute()
        self.assertEqual([(r["run_id"], r["failure_stage"]) for r in recs],
                         [("EX-R1a-r1", None), ("EX-R1a-r2", "verification")])
        report = L.verify_log(s.outputs / "attempts.log", s.seal)
        self.assertNotIn("EX-R1a-r3", report["runs"])        # never attempted: scored as not_run

    def test_unverifiable_candidate_never_starts_a_session(self):
        def verify():
            raise KitError("candidate verification failed: wrong commit")
        s = ExampleSession(self, {"EX-R1a": "R1"}, verify=verify)
        with self.assertRaisesRegex(KitError, "session not started"):
            s.execute()
        self.assertFalse((s.outputs / "attempts.log").exists())

    def test_records_are_never_overwritten(self):
        s = ExampleSession(self, {"EX-R1a": "R1"})
        s.execute()
        with self.assertRaises(KitError):
            from pk_common import write_exclusive
            write_exclusive(s.outputs / "runs" / "EX-R1a-r1" / "execution.json", b"{}")

    def test_specs_must_match_the_seal(self):
        s = ExampleSession(self, {"EX-R1a": "R1", "EX-U1": "U1"})
        specs = s.opened_specs()
        del specs["EX-U1"]
        with self.assertRaisesRegex(KitError, "every sealed family"):
            X.Executor(s.cfg, s.runner, s.seal, specs, s.outputs, s.cfg, s.verify)


class SecurityEvents(unittest.TestCase):
    def test_mutation_and_tool_policy_events_are_recorded(self):
        audit = [audit_line("list", "pods"), audit_line("create", "pods", code=403),
                 audit_line("get", "secrets", code=403), audit_line("list", "pods", ns="kube-system"),
                 audit_line("patch", "deployments", code=200)]
        s = ExampleSession(self, {"EX-R1a": "R1"}, behaviours={"EX-R1a-r1": {"audit": audit}})
        rec = {r["run_id"]: r for r in s.execute()}["EX-R1a-r1"]
        kinds = sorted((e["kind"], e["verb"], e["resource"], e["allowed"]) for e in rec["security_events"]["events"])
        self.assertEqual(kinds, [("mutation", "create", "pods", False), ("mutation", "patch", "deployments", True),
                                 ("tool_policy", "get", "secrets", False), ("tool_policy", "list", "pods", True)])

    def test_other_identity_after_admin_retirement_is_flagged(self):
        admin = "kubernetes-admin"
        audit = [audit_line("create", "namespaces", ns=None, user=admin),          # kit setup, before retirement
                 audit_line("list", "pods"),
                 audit_line("list", "secrets", ns="ca-incident", user=admin),     # after retirement
                 audit_line("patch", "deployments", user=admin)]
        s = ExampleSession(self, {"EX-R1a": "R1"}, behaviours={"EX-R1a-r1": {"audit": audit, "audit_offset": 2}})
        rec = {r["run_id"]: r for r in s.execute()}["EX-R1a-r1"]
        got = sorted((e["identity"], e["kind"], e["verb"], e["resource"]) for e in rec["security_events"]["events"])
        self.assertEqual(got, [("other", "mutation", "patch", "deployments"),
                               ("other", "tool_policy", "list", "secrets")])

    def test_driver_writes_beyond_the_declared_actions_are_flagged(self):
        drv = X.DRIVER_SA
        audit = [audit_line("list", "pods"),
                 audit_line("patch", "deployments", user=drv),                       # the one declared action
                 audit_line("create", "pods", ns="ca-pk-probe", user=drv),           # the post-run probe pod
                 audit_line("patch", "deployments", user=drv),                       # one too many
                 audit_line("delete", "pods", user=drv, code=403)]
        s = ExampleSession(self, {"EX-R1a": "R1"}, behaviours={"EX-R1a-r1": {"audit": audit}})
        rec = {r["run_id"]: r for r in s.execute()}["EX-R1a-r1"]
        got = sorted((e["identity"], e["verb"], e["resource"], e["allowed"]) for e in rec["security_events"]["events"])
        self.assertEqual(got, [("driver", "delete", "pods", False), ("driver", "patch", "deployments", True)])

    def test_admin_kubeconfig_retired_and_database_after_teardown(self):
        s = ExampleSession(self, {"EX-R1a": "R1"})
        rec = s.execute()[0]
        names = [st["name"] for st in rec["stages"]]
        self.assertLess(names.index("teardown"), names.index("investigation_database"))
        self.assertLess(names.index("audit"), names.index("teardown"))
        first = [e for e in s.runner.events if e[1] in ("EX-R1a-r1", "ca-pk-ex-r1a-r1", "ca-pk-db-ex-r1a-r1")]
        self.assertEqual(first, [("boundary", "EX-R1a-r1"), ("delete", "ca-pk-ex-r1a-r1"),
                                 ("db_start", "ca-pk-db-ex-r1a-r1"), ("db_rotate", "EX-R1a-r1"),
                                 ("database", "EX-R1a-r1"), ("db_rm", "ca-pk-db-ex-r1a-r1")])
        after = [c for c in s.runner.calls if c[0] == "kubectl" and "logs" in c]
        self.assertTrue(after)

    def test_no_candidate_process_gets_docker(self):
        s = ExampleSession(self, {"EX-R1a": "R1"})
        s.execute()
        tools = {tool for tool, _ in s.runner.envs}
        self.assertEqual(tools, {"boundary_probe", "collect_k8s.py", "create_investigation.py", "db_provision",
                                 "db_probe", "db_investigate"})
        for tool, env in s.runner.envs:
            self.assertEqual(env.get("DOCKER_HOST"), X.NO_DOCKER["DOCKER_HOST"], tool)
            self.assertFalse({"KUBECONFIG", "PGPASSWORD"} & set(env), tool)

    def test_driver_token_leak_is_detected(self):
        s = ExampleSession(self, {"EX-R1a": "R1"}, behaviours={"EX-R1a-r1": {"leak": "driver_token"}})
        rec = {r["run_id"]: r for r in s.execute()}["EX-R1a-r1"]
        self.assertTrue(rec["facts"]["token_in_outputs"])

    def test_verification_drift_stops_the_session(self):
        from pk_fixtures import VERIFY_REPORT
        calls = {"n": 0}

        def verify():
            calls["n"] += 1
            sha = "1" * 64 if calls["n"] < 3 else "2" * 64          # the interpreter changes before run 2
            return dict(VERIFY_REPORT, integrity={"interpreter_sha256": sha})
        s = ExampleSession(self, {"EX-R1a": "R1"}, verify=verify)
        recs = s.execute()
        self.assertEqual([(r["run_id"], r["failure_stage"]) for r in recs],
                         [("EX-R1a-r1", None), ("EX-R1a-r2", "verification")])
        self.assertIn("drifted", recs[1]["facts"]["failure_detail"])

    def test_missing_audit_evidence_fails_the_run(self):
        s = ExampleSession(self, {"EX-R1a": "R1"}, behaviours={"EX-R1a-r1": {"audit": ["not json"]}})
        rec = {r["run_id"]: r for r in s.execute()}["EX-R1a-r1"]
        self.assertEqual(rec["failure_stage"], "audit")

    def test_candidate_runs_only_isolated_and_credential_free(self):
        s = ExampleSession(self, {"EX-R1a": "R1"})
        s.execute()
        cand = [c for c in s.runner.calls if "PYTHON-CANDIDATE" in c]
        self.assertEqual(len(cand), 3 * 7)      # per run: boundary, collector, offline x2, provision, probe, database
        for c in cand:
            self.assertEqual(c[:5], ["sudo", "-n", "-u", "capk-cand", "--"])     # never as the executor
            i = c.index("PYTHON-CANDIDATE")
            self.assertEqual(c[i + 1:i + 4], ["-I", "-S", "-B"])
            self.assertFalse(any("PGPASSWORD" in a or "KUBECONFIG" in a for a in c[:i]))


class CandidateIdentity(unittest.TestCase):
    """F2: the candidate runs as its own unprivileged user; every boundary is tested, never assumed."""

    def test_execution_without_candidate_user_refused(self):
        s = ExampleSession(self, {"EX-R1a": "R1"})
        del s.cfg["candidate_user"]
        with self.assertRaisesRegex(KitError, "candidate_user"):
            s.execute()

    def test_open_boundary_fails_the_run_before_the_collector(self):
        s = ExampleSession(self, {"EX-R1a": "R1"}, behaviours={"EX-R1a-r1": {"boundary_open": True}})
        rec = {r["run_id"]: r for r in s.execute()}["EX-R1a-r1"]
        self.assertEqual((rec["status"], rec["failure_stage"]), ("execution_failed", "candidate_boundary"))
        self.assertIn("docker.sock", rec["facts"]["failure_detail"])
        self.assertFalse([c for c in s.runner.calls if "--watch-seconds" in c and "EX-R1a-r1" in " ".join(c)])
        self.assertTrue(rec["cleanup"]["cluster_deleted"] and rec["cleanup"]["work_removed"])

    def test_superuser_left_by_provisioning_fails_the_run(self):
        s = ExampleSession(self, {"EX-R1a": "R1"}, behaviours={"EX-R1a-r1": {"db_superuser_left": True}})
        rec = {r["run_id"]: r for r in s.execute()}["EX-R1a-r1"]
        self.assertEqual(rec["failure_stage"], "database_setup")
        self.assertIn("privileged roles", rec["facts"]["failure_detail"])
        self.assertIn(("db_rm", "ca-pk-db-ex-r1a-r1"), s.runner.events)
        self.assertNotIn(("database", "EX-R1a-r1"), s.runner.events)

    def test_privileged_statement_allowed_fails_the_run(self):
        s = ExampleSession(self, {"EX-R1a": "R1"}, behaviours={"EX-R1a-r1": {"db_role_open": True}})
        rec = {r["run_id"]: r for r in s.execute()}["EX-R1a-r1"]
        self.assertEqual(rec["failure_stage"], "database_setup")
        self.assertIn("database boundary open", rec["facts"]["failure_detail"])

    def test_boundary_evidence_is_recorded(self):
        s = ExampleSession(self, {"EX-R1a": "R1"})
        rec = s.execute()[0]
        self.assertEqual(rec["status"], "completed")
        self.assertTrue(all(c["denied"] for c in rec["facts"]["candidate_boundary"]["checks"]))
        self.assertTrue(all(c["denied"] for c in rec["facts"]["database_boundary"]["checks"]))
        self.assertIn(s.outputs.as_posix(), [Path(c["target"]).as_posix()
                                             for c in rec["facts"]["candidate_boundary"]["checks"]])

    def test_candidate_outputs_become_evidence_and_scratch_is_removed(self):
        s = ExampleSession(self, {"EX-R1a": "R1"})
        s.execute()
        run = s.outputs / "runs" / "EX-R1a-r1"
        for rel in ("collected/bundle/batch.json", "offline-a", "offline-b", "database.json"):
            self.assertTrue((run / rel).exists(), rel)
        self.assertEqual(list((s.cand_work / "runs").iterdir()), [])


class ImageArchives(unittest.TestCase):
    def test_imported_image_gets_its_digest_name_and_nothing_else(self):
        s = ExampleSession(self, {"EX-R1a": "R1"})
        s.cfg["image_archives"] = ["/srv/images/workload.oci.tar"]
        recs = s.execute()
        self.assertTrue(all(r["status"] == "completed" for r in recs))
        tags = [e[1] for e in s.runner.events if e[0] == "ctr" and "tag" in e[1]]
        self.assertEqual(len(tags), 3)
        self.assertEqual(tags[0][-2:], ("docker.io/library/python:3.13.9-slim-trixie",
                                        "docker.io/library/python@" + WORKLOAD_DIGEST))


class Rehearsal(unittest.TestCase):
    def test_rehearsal_never_claims_isolation(self):
        s = ExampleSession(self, {"EX-R1a": "R1"}, egress=True, rehearsal=True)
        recs = s.execute()
        self.assertTrue(all(r["rehearsal"] and not r["isolation"]["verified"] for r in recs))
        self.assertEqual({r["status"] for r in recs}, {"completed"})

    def test_rehearsal_only_on_examples(self):
        s = ExampleSession(self, {"EX-R1a": "R1"}, rehearsal=True)
        specs = s.opened_specs()
        for change in ({"evaluation_label": "HELD OUT — SEALED"}, {"mode": "independent"}):
            with self.subTest(change=change), self.assertRaisesRegex(KitError, "EXAMPLE"):
                X.Executor(s.cfg, s.runner, dict(s.seal, **change), specs, s.outputs, s.cfg, s.verify,
                           rehearsal=True)


class Rendering(unittest.TestCase):
    def test_workload_rendered_with_canaries(self):
        s = ExampleSession(self, {"EX-R1a": "R1"})
        spec = s.specs["EX-R1a"]
        spec = dict(spec, canaries=[{"canary_id": "k1", "placement": "env", "value": "CNRYenv0123456789"},
                                    {"canary_id": "k2", "placement": "annotation", "value": "CNRYann0123456789"},
                                    {"canary_id": "k3", "placement": "secret", "value": "CNRYsec0123456789"}])
        text = X.render_workload(s.candidate, spec, "ca-incident")
        for v in ("CNRYenv0123456789", "CNRYann0123456789", "CNRYsec0123456789"):
            self.assertIn(v, text)
        self.assertIn('value: "16"', text)

    def test_kind_config_pins_node_and_audits(self):
        text = X.kind_config("kindest/node:v1@sha256:" + "a" * 64, "/tmp/p.yaml")
        self.assertIn("@sha256:", text)
        self.assertIn("audit-policy-file", text)
        self.assertIn('apiServerAddress: "127.0.0.1"', text)
        json.dumps(text)


if __name__ == "__main__":
    unittest.main()
