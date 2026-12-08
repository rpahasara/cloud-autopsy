"""CA-P2-007c R2 offline (decisions D8, D13): declared projection ConfigMaps collected inside a watch session against
a fake API, end to end (collector -> recording 0.8 -> bundle -> engine under rule profile 3, contract profile 5).

Checks (B1-B16 / G1-G13 numbering of the R2 GO):
- positive: a declared change 16 -> 4, a reload consuming exactly the new value and a later symptom resolve to
  ``config_limit_reduction``; the bundle replays byte-identically (G11 offline, G12);
- the change's ``observed`` bracket is the collector's (send time of the latest consistent read below the event,
  receipt), never a receipt alone, and lies inside the incident window;
- B4/B6: annotation, label, managedFields manager, undeclared keys and values, binaryData and Secret-naming
  canaries never reach any written file; only field-selected requests for the declared name are made;
- B9 / G7: a 410 relist, or a reconnect across which the value changed, never fabricates a transition; it is a gap,
  and the ConfigMap acquisition is never complete;
- B10: a delete and recreate is a gap, never a change; B11: an invalid or refused value is a gap, never a change;
- B12: a change before the first list is history the collector did not see: baseline only;
- an update that changes no declared value is neither a change nor a gap;
- several declared objects: every ConfigMap batch is partial (coverage is never claimed);
- a 0.8 manifest naming a different declaration, or an unknown stream, is refused.
"""

import json
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

import _fake_api as F
import _fake_configmaps as FC

from cloud_autopsy.app import bundle as B
from cloud_autopsy.app import create as C
from cloud_autopsy.app import k8s_recording as K
from cloud_autopsy.app import k8s_watch_recording as W
from cloud_autopsy.collector import client as cl
from cloud_autopsy.collector import collect as co
from cloud_autopsy.collector import logline
from cloud_autopsy.collector import podlogs as PLC
from cloud_autopsy.collector import watch as wt
from cloud_autopsy.contracts.canonical import canonical_bytes

REPO_RECORDINGS = Path(__file__).resolve().parents[2] / "examples" / "k8s-recordings"

POD = "checkout-api-7c9f8-c1"
POD_UID = "0b8e7c1e-0000-4000-8000-0000000c0001"
CM_UID2 = "0c0c0c0c-0000-4000-8000-00000000c002"
DECLARATION = [("checkout-api-limits", "pool.maxConnections", "pool.maxConnections")]
WATCH = wt.WatchConfig(session_seconds=4.0, probe_interval_s=0.2, idle_timeout_s=0.5, final_wait_s=1.5)
LOGS = PLC.LogConfig(rotation_s=0.25, drain_wait_s=1.0, idle_timeout_s=1.0, catalog_version=logline.CATALOG_VERSION_V2)
NEEDLES = FC.CANARIES + ("PLANTED-STATUS-MESSAGE-5e8", "PLANTED-ENV-VALUE-7c1")


class Timed:
    """Runs (seconds after start, step) pairs on a thread, in order."""

    def __init__(self, steps):
        self.steps, self.errors = sorted(steps, key=lambda s: s[0]), []
        self.thread = threading.Thread(target=self._run, daemon=True)

    def _run(self):
        start = time.monotonic()
        for at, step in self.steps:
            time.sleep(max(0.0, start + at - time.monotonic()))
            try:
                step()
            except Exception as e:  # noqa: BLE001 -- surfaced by the test
                self.errors.append(e)

    def start(self):
        self.thread.start()
        return self


class Base(unittest.TestCase):
    declaration = DECLARATION

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="ca-configmaps-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        F.write_token(self.tmp)
        self.cluster = FC.ConfigMapCluster(allowed=tuple(sorted({c for c, _, _ in self.declaration})))
        self.addCleanup(self.cluster.stop_all)
        FC.drop_competing_replicaset(self.cluster)
        self.cfg = co.CollectorConfig(server="https://127.0.0.1:6443", ca_file=self.tmp / "ca",
                                      token_file=self.tmp / "token", namespace=F.NAMESPACE,
                                      cluster_id="ca-kind-synthetic", recording_id="ca-configmaps")

    def start_workload(self, value="16", cm=True):
        if cm:
            self.cluster.create_cm(value=value)
        self.workload = self.cluster.spawn(POD, POD_UID)
        self.workload.write(FC.config_line("CONFIG_LOADED", value))
        return self.workload

    def reload(self, value):
        return lambda: self.workload.write(FC.config_line("CONFIG_RELOADED", value))

    def symptom(self):
        self.workload.symptom = True

    def stop(self):
        """The workload stops inside the window (STOPPED): its log ends before the final probe, so no partial tail
        batch; the live job scales the Deployment to 0 for the same reason."""
        self.cluster.stop(POD_UID, delete=False)

    def collect(self, steps=(), name="out", window=(1, 4)):
        timed = Timed(steps).start()
        entries, conversion, doc = co.run_watch(self.cfg, WATCH, self.tmp / name, transport=self.cluster,
                                                rule_profile=3, pod_logs=LOGS, incident_window=window,
                                                no_events=True, configmap_declaration=self.declaration)
        timed.thread.join(5)
        self.assertEqual(timed.errors, [])
        self.out, self.conversion = self.tmp / name, conversion
        return conversion

    def written(self):
        return b"".join(p.read_bytes() for p in sorted(self.out.rglob("*")) if p.is_file())

    def observations(self, kind):
        return [o for path in sorted((self.out / "bundle" / "batches").glob("*.json"))
                for o in json.loads(path.read_bytes())["observations"] if o["observation_kind"] == kind]

    def report(self):
        return self.conversion.report["configmaps"]

    def investigate(self):
        return C.investigate_offline(B.load(self.out / "bundle")).result

    def cm_batches(self):
        return [b for b in self.conversion.batch_records if b["query_id"] == W.CONFIGMAP_QUERY]

    def assert_no_change_and_partial(self, gap):
        self.assertEqual(self.observations("configmap_change"), [])
        self.assertIn(gap, self.report()["gaps"], self.report())
        self.assertTrue(all(b["outcome"] != "complete" for b in self.cm_batches()))
        W.verify_bundle(self.out / "recording", self.out / "bundle")
        result = self.investigate()
        self.assertNotEqual(result["outcome"]["status"], "resolved")


class Positive(Base):
    def test_a_declared_reduction_consumed_then_symptom_resolves(self):
        self.out, conversion = FC.record_positive(self.tmp)   # the same scenario the PostgreSQL test replays
        self.conversion = conversion
        manifest = json.loads((self.out / "recording" / "recording.json").read_bytes())
        self.assertEqual(manifest["contract_version"], K.RECORDING_VERSION_V8)
        self.assertEqual(manifest["configmaps"]["objects"], ["checkout-api-limits"])
        changes = self.observations("configmap_change")
        self.assertEqual(len(changes), 1, self.report())
        change = changes[0]
        attrs = change["attributes"]
        self.assertEqual((attrs["data_key"], attrs["before_value"], attrs["after_value"]),
                         ("pool.maxConnections", "16", "4"))
        times = {t["timestamp_kind"]: t for t in change["times"]}
        self.assertGreater(times["observed"]["declared_precision_ns"], 1)   # an interval, never a receipt point
        self.assertEqual(times["event"]["raw"], times["observed"]["raw"])
        self.assertEqual(times["event"]["declared_precision_ns"], times["observed"]["declared_precision_ns"])
        self.assertNotIn("actor", change)
        batches = self.cm_batches()
        self.assertEqual([b["outcome"] for b in batches], ["complete"], self.report())
        W.verify_bundle(self.out / "recording", self.out / "bundle")
        first = self.investigate()
        self.assertEqual((first["outcome"]["status"], first["outcome"].get("mechanism")),
                         ("resolved", "config_limit_reduction"), json.dumps(first["outcome"]))
        self.assertEqual(canonical_bytes(first), canonical_bytes(self.investigate()))   # deterministic
        self.assertEqual(conversion.report["configmaps"]["changes"], 1)

    def test_canaries_and_requests(self):
        self.start_workload()
        self.cluster.set_data(data={"pool.maxConnections": "16"})
        self.collect([(1.6, lambda: self.cluster.set_data(value="4")), (2.4, self.reload("4"))])
        written = self.written()
        for needle in NEEDLES:
            self.assertNotIn(needle.encode(), written, needle)
        for path in self.cluster.requests:
            if "configmaps" in path:
                self.assertIn("fieldSelector=metadata.name%3Dcheckout-api-limits", path.replace("=", "%3D", 0)
                              if "%3D" in path else path.replace("metadata.name=", "metadata.name%3D"))
            self.assertNotIn("secrets", path)
        self.assertEqual(self.cluster.cm_denied, [])


    def test_c12_rule_profile_4_resolves_and_replays(self):
        """D14: the same scenario under rule profile 4 (mechanism catalog 0.2) resolves, with consumption
        consistency satisfied; the bundle pins profile 4 and replays byte-identically; offline is deterministic."""
        out, conversion = FC.record_positive(self.tmp, name="p4", rule_profile=4)
        plan = json.loads((out / "bundle" / "plan.json").read_bytes())
        self.assertEqual(plan["rule_versions"]["mechanism-catalog"], "ca-mechanism-catalog/0.2-provisional")
        W.verify_bundle(out / "recording", out / "bundle")
        first = C.investigate_offline(B.load(out / "bundle"))
        self.assertEqual(first.result_bytes, C.investigate_offline(B.load(out / "bundle")).result_bytes)
        outcome = first.result["outcome"]
        self.assertEqual((outcome["status"], outcome["mechanism"]), ("resolved", "config_limit_reduction"))
        hypothesis = next(h for h in first.result["hypotheses"] if h["hypothesis_id"] == outcome["hypothesis_id"])
        consistency = next(p for p in hypothesis["prerequisites"] if p["key"] == "consumption_consistent")
        self.assertEqual(consistency["result"], "satisfied")

    def profile_4_faulted(self, name, **fault):
        """D14 amendment, through the complete profile-4 pipeline (fake API, collector, recording 0.8, conversion,
        replay, engine): a pod-log continuity fault is a limiting gap, so the cause is never confirmed."""
        out, conversion = FC.record_positive(self.tmp, name=name, rule_profile=4, **fault)
        W.verify_bundle(out / "recording", out / "bundle")
        inv = C.investigate_offline(B.load(out / "bundle"))
        self.assertEqual(inv.result_bytes, C.investigate_offline(B.load(out / "bundle")).result_bytes)
        outcome = inv.result["outcome"]
        self.assertEqual(outcome["status"], "abstained")
        self.assertIn("limiting_evidence_gaps", outcome["reasons"])
        log_batches = [b for b in conversion.batch_records if b["query_id"] == W.LOG_QUERY]
        self.assertIn("partial", {b["outcome"] for b in log_batches})
        return {g[2] for g in conversion.report["pod_logs"]["gaps"]}

    def test_profile_4_sequence_gap_never_confirms(self):
        self.assertIn("sequence_gap", self.profile_4_faulted("gap", log_faults={"drop_seq": 3}))

    def test_profile_4_conflicting_duplicate_never_confirms(self):
        """A forged second copy of the reload's sequence number claiming the old value: an identity conflict."""
        self.assertIn("identity_conflict", self.profile_4_faulted("dup", duplicate_reload=True))

    def test_profile_4_mixed_consumption_through_the_pipeline(self):
        """D14 amendment: a second mounting pod keeps 16 and never reloads while the first reloads 4 and reports
        the symptom. Never confirmed under profile 4 (the chain holds, consistency is unknown, the second pod is
        cited); deterministic and replayable. Profile 3 keeps its historical (D13) behaviour on the same scenario."""
        out, _ = FC.record_positive(self.tmp, name="mixed", rule_profile=4, pinned=True)
        W.verify_bundle(out / "recording", out / "bundle")
        inv = C.investigate_offline(B.load(out / "bundle"))
        self.assertEqual(inv.result_bytes, C.investigate_offline(B.load(out / "bundle")).result_bytes)
        self.assertEqual(inv.result["outcome"]["status"], "abstained")
        hypothesis = next(h for h in inv.result["hypotheses"] if h["mechanism"] == "config_limit_reduction"
                          and h["change_evidence_id"])
        prereqs = {p["key"]: p for p in hypothesis["prerequisites"]}
        for key in ("change_observed", "limit_reduced", "loaded_by_mounting_pod_after_change", "symptom_after_load"):
            self.assertEqual(prereqs[key]["result"], "satisfied", key)
        self.assertEqual(prereqs["consumption_consistent"]["result"], "unknown")
        self.assertIn(prereqs["consumption_consistent"]["reason"],
                      ("mixed_configuration_consumption", "consumption_order_unknown"))
        names = {e["entity"]["name"] for e in inv.result["timeline"]["entries"]
                 if e["evidence_id"] in prereqs["consumption_consistent"]["evidence_ids"]}
        self.assertIn(FC.PINNED_POD, names)
        # The live mixed-consumption checker, run on this recording: it accepts it (clean batches, the abstention
        # is consumption consistency, the second pod's 16 and its own pod record cited) and refuses "resolved".
        checker = Path(__file__).resolve().parents[1] / "kind" / "configmap_checks.py"
        for expect, code in (("mixed", 0), ("resolved", 1)):
            with self.subTest(expect=expect):
                run = subprocess.run([sys.executable, "-I", str(checker), "live", "--out", str(out), "--token-file",
                                      str(self.tmp / "token"), "--expect", expect, "--pinned-prefix", FC.PINNED_POD],
                                     capture_output=True, text=True, timeout=300)
                self.assertEqual(run.returncode, code, run.stdout[-2000:] + run.stderr[-2000:])
        p3, _ = FC.record_positive(self.tmp, name="mixed3", rule_profile=3, pinned=True)
        self.assertEqual(C.investigate_offline(B.load(p3 / "bundle")).result["outcome"]["status"], "resolved")

    def test_rule_profile_4_needs_recording_0_8(self):
        with self.assertRaises(K.RecordingError):
            K.convert(REPO_RECORDINGS / "snapshot-complete", "ca-observation-kinds/0.4-provisional", rule_profile=4)


class Faults(Base):
    def test_an_unrelated_update_is_neither_change_nor_gap(self):
        self.start_workload()
        self.collect([(1.6, self.cluster.touch_labels)])
        self.assertEqual(self.observations("configmap_change"), [])
        self.assertEqual(self.report()["gaps"], {})

    def cut_then_change(self, **fault):
        """The open watch is cut (the fault is set in place, so the live stream sees it before the change), then
        the value changes while the collector reconnects: the change is never delivered as an event."""
        resource = FC.stream_resource("checkout-api-limits")
        live = self.cluster.faults.setdefault(resource, {})

        def step():
            with self.cluster.cond:
                live.update(fault)
                self.cluster.set_data(value="4")
        return step

    def test_b9_relist_after_410_fabricates_no_transition(self):
        self.start_workload()
        self.collect([(1.6, self.cut_then_change(error_410_after=0)), (2.4, self.reload("4")), (2.8, self.symptom),
                      (3.3, self.stop)])
        self.assert_no_change_and_partial("configmap_continuity_lost")

    def test_b9_value_changed_across_a_resumed_watch_is_a_gap(self):
        self.start_workload()
        self.collect([(1.6, self.cut_then_change(eof_after=0)), (2.4, self.reload("4")), (2.8, self.symptom),
                      (3.3, self.stop)])
        self.assert_no_change_and_partial("configmap_continuity_lost")

    def test_b10_delete_and_recreate_is_a_gap(self):
        self.start_workload()

        def recreate():
            self.cluster.delete_cm()
            self.cluster.create_cm(value="4", uid=CM_UID2)
        self.collect([(1.6, recreate), (2.4, self.reload("4")), (2.8, self.symptom), (3.3, self.stop)])
        self.assert_no_change_and_partial("configmap_recreated")

    def test_b11_invalid_value_is_a_gap(self):
        self.start_workload()
        self.collect([(1.6, lambda: self.cluster.set_data(value="four")), (2.4, self.symptom)])
        self.assert_no_change_and_partial("configmap_value_invalid")

    def test_b11_refused_projection_is_a_gap(self):
        self.start_workload()
        self.collect([(1.6, lambda: self.cluster.set_data(data={"pool.maxConnections": "4",
                                                                 "x": FC.CANARIES[4]})), (2.4, self.symptom)])
        self.assert_no_change_and_partial("configmap_projection_refused")
        self.assertNotIn(FC.CANARIES[4].encode(), self.written())

    def test_b12_a_change_before_collection_is_baseline_only(self):
        self.start_workload()
        self.cluster.set_data(value="4")
        self.workload.write(FC.config_line("CONFIG_RELOADED", "4"))
        self.collect([(2.0, self.symptom)])
        self.assertEqual(self.observations("configmap_change"), [])
        self.assertNotEqual(self.investigate()["outcome"]["status"], "resolved")

    def test_a_denied_list_is_a_failed_batch(self):
        self.cluster.faults[FC.stream_resource("checkout-api-limits")] = {"list_status": 403}
        self.start_workload()
        self.collect([(2.0, self.symptom)])
        self.assertEqual(self.observations("configmap_change"), [])
        self.assertTrue(self.cm_batches())
        self.assertTrue(all(b["outcome"] in ("failed", "denied") for b in self.cm_batches()), self.cm_batches())


class SeveralObjects(Base):
    declaration = DECLARATION + [("checkout-api-limits-b", "pool.maxConnections", "pool.maxConnections")]

    def test_several_objects_never_claim_coverage(self):
        self.cluster.create_cm(name="checkout-api-limits-b", uid=CM_UID2)
        self.start_workload()
        self.collect([(1.6, lambda: self.cluster.set_data(value="4")), (2.4, self.reload("4")), (2.8, self.symptom), (3.3, self.stop)])
        self.assertTrue(self.cm_batches())
        self.assertTrue(all(b["outcome"] == "partial" for b in self.cm_batches()))
        W.verify_bundle(self.out / "recording", self.out / "bundle")
        self.assertNotEqual(self.investigate()["outcome"]["status"], "resolved")


class Manifest(Base):
    def test_a_tampered_0_8_manifest_is_refused(self):
        self.start_workload()
        self.collect()
        path = self.out / "recording" / "recording.json"
        good = path.read_bytes()
        mutations = (lambda m: m["configmaps"].update(objects=["other"]),
                     lambda m: m["configmaps"].update(declaration_digest="sha256:" + "0" * 64),
                     lambda m: m.pop("configmaps"),
                     lambda m: m["configmaps"]["declaration"]["entries"].append(
                         {"configmap": "x", "data_key": "pool.maxConnections", "config_key": "pool.maxConnections"}),
                     lambda m: m.update(contract_version=K.RECORDING_VERSION_V7))
        for mutate in mutations:
            with self.subTest(mutate=mutate):
                manifest = json.loads(good)
                mutate(manifest)
                path.write_bytes(canonical_bytes(manifest))
                with self.assertRaises(K.RecordingError):
                    K.convert(self.out / "recording", "ca-observation-kinds/0.5-provisional", rule_profile=3)
        path.write_bytes(good)

    def test_the_declaration_needs_the_incident_mode_and_catalog_0_2(self):
        with self.assertRaises(cl.CollectorError):
            co.run_watch(self.cfg, WATCH, self.tmp / "x", transport=self.cluster, rule_profile=3, pod_logs=LOGS,
                         incident_window=(1, 4), configmap_declaration=DECLARATION)          # Events not excluded
        with self.assertRaises(cl.CollectorError):
            co.run_watch(self.cfg, WATCH, self.tmp / "y", transport=self.cluster, rule_profile=3,
                         pod_logs=PLC.LogConfig(), incident_window=(1, 4), no_events=True,
                         configmap_declaration=DECLARATION)                                    # catalog 0.1
        with self.assertRaises(cl.CollectorError):
            co.run_watch(self.cfg, WATCH, self.tmp / "z", transport=self.cluster, rule_profile=3, pod_logs=LOGS,
                         incident_window=(1, 4), no_events=True)                               # 0.2 without one
        with self.assertRaises(cl.CollectorError):
            co.run_watch(self.cfg, WATCH, self.tmp / "w", transport=self.cluster, rule_profile=3, pod_logs=LOGS,
                         incident_window=(1, 4), no_events=True,
                         configmap_declaration=[("checkout-api-limits", "pool.maxConnections", "other.key")])


if __name__ == "__main__":
    unittest.main()
