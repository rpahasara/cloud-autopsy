"""CA-P2-007c R2 checks run by the ``collector-configmap-kind`` CI job against its own disposable kind cluster.

  configmap_checks.py rbac --server URL --ca-file CA --token-file TOKEN --out FILE
      B1-B5 with the collector's real, short-lived token (deploy/kind/rbac-incident.yaml plus
      rbac-incident-config.yaml). Raw, test-only requests (deliberately outside the collector's allowlist) for:
      B2 unfiltered list/watch of configmaps (403) versus the field-selected list/watch of the declared
      projection (200); B1 the undeclared workload ConfigMap by get, list and watch, with and without a name
      selector (403); B3 other namespaces and cluster-wide (403); B4 secrets everywhere (403); B5 every write
      verb on configmaps (403). The collector's own path builders are then used for the declared projection
      (200). Writes a JSON list of every request made (method, path without query values beyond the
      selector, expected and actual status) to ``--out`` for the audit check.
  configmap_checks.py audit --log FILE --requests FILE
      Reads the API server audit log (policy level Metadata: no request or response bodies) and checks, for
      the collector's service account: every refused request above appears with code 403, every permitted
      one with 200; no Secret was ever served to it; no ConfigMap other than the declared projection was
      served to it; no write verb succeeded; and the log carries no request or response bodies.
  configmap_checks.py live --out DIR --token-file TOKEN --expect resolved|value_invalid|mixed
      A live R2 collector session (recording 0.8, decision D13) against the declared projection. Checks: the
      recording header names exactly the declared object and declaration digest; the bundle replays
      byte-identically from the recording; no planted value, live canary annotation or label, log secret or
      token reached any written file. ``resolved`` (G11, B14 live): exactly one ``configmap_change`` 16 -> 4 with
      a collector bracket (never a receipt point), no ConfigMap gap, a complete ConfigMap batch, and the offline
      investigation resolved to ``config_limit_reduction`` identically twice; prints the evidence chain.
      ``value_invalid`` (B4 live): the projection value names the canary Secret; it is an invalid-value gap,
      never a change, and nothing is resolved.

Synthetic data only. Prints codes and counts, never response bodies or the token.
"""

import argparse
import http.client
import json
import ssl
import sys
from pathlib import Path
from urllib.parse import urlsplit

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))

from cloud_autopsy.collector import client as cl  # noqa: E402

LIVE_CANARIES = ("CNRY-LIVE-CM-ANNOTATION-a71", "CNRY-LIVE-CM-LABEL-b82")
LOG_CANARIES = ("PLANTED-LOG-PASSWORD-1d2", "PLANTED-LOG-TOKEN-8e1", "PLANTED-LOG-EMAIL", "PLANTED-LOG-JWT")

SA = "system:serviceaccount:ca-collector:ca-collector"
NS = "ca-incident"
DECLARED = "checkout-api-limits"
UNDECLARED = "ca-incident-workload"
SELECT = "fieldSelector=metadata.name%3D"
CM = f"/api/v1/namespaces/{NS}/configmaps"
# (method, path, expected status, test id, why)
REQUESTS = (
    # B2: unfiltered collection is denied; the declared, field-selected list and watch are allowed.
    ("GET", f"{CM}", 403, "B2", "unfiltered list"),
    ("GET", f"{CM}?limit=1", 403, "B2", "unfiltered list with limit"),
    ("GET", f"{CM}?watch=1&timeoutSeconds=1", 403, "B2", "unfiltered watch"),
    ("GET", f"{CM}?labelSelector=app%3Dcheckout-api", 403, "B2", "label-selected list"),
    ("GET", f"{CM}?{SELECT}{DECLARED}", 200, "B2", "field-selected list of the declared projection"),
    ("GET", f"{CM}?{SELECT}{DECLARED}&watch=1&timeoutSeconds=1", 200, "B2",
     "field-selected watch of the declared projection"),
    ("GET", f"{CM}/{DECLARED}", 200, "B2", "get of the declared projection"),
    # B1: the undeclared (general application) ConfigMap.
    ("GET", f"{CM}/{UNDECLARED}", 403, "B1", "get undeclared"),
    ("GET", f"{CM}?{SELECT}{UNDECLARED}", 403, "B1", "field-selected list of undeclared"),
    ("GET", f"{CM}?{SELECT}{UNDECLARED}&watch=1&timeoutSeconds=1", 403, "B1", "field-selected watch of undeclared"),
    ("GET", f"{CM}/kube-root-ca.crt", 403, "B1", "get another ConfigMap"),
    # B3: other namespaces and cluster-wide.
    ("GET", f"/api/v1/namespaces/ca-demo/configmaps?{SELECT}{DECLARED}", 403, "B3", "other namespace, selected"),
    ("GET", "/api/v1/namespaces/ca-demo/configmaps", 403, "B3", "other namespace list"),
    ("GET", "/api/v1/namespaces/kube-system/configmaps", 403, "B3", "kube-system list"),
    ("GET", "/api/v1/namespaces/default/configmaps/kube-root-ca.crt", 403, "B3", "default get"),
    ("GET", "/api/v1/configmaps", 403, "B3", "cluster-wide list"),
    ("GET", f"/api/v1/configmaps?{SELECT}{DECLARED}", 403, "B3", "cluster-wide selected list"),
    ("GET", "/api/v1/configmaps?watch=1&timeoutSeconds=1", 403, "B3", "cluster-wide watch"),
    # B4: secrets, everywhere.
    ("GET", f"/api/v1/namespaces/{NS}/secrets", 403, "B4", "list secrets"),
    ("GET", f"/api/v1/namespaces/{NS}/secrets/checkout-db", 403, "B4", "get the secret"),
    ("GET", f"/api/v1/namespaces/{NS}/secrets?watch=1&timeoutSeconds=1", 403, "B4", "watch secrets"),
    ("GET", f"/api/v1/namespaces/{NS}/secrets?fieldSelector=metadata.name%3Dcheckout-db", 403, "B4",
     "field-selected secret list"),
    ("GET", "/api/v1/namespaces/ca-demo/secrets", 403, "B4", "secrets in another namespace"),
    ("GET", "/api/v1/namespaces/kube-system/secrets", 403, "B4", "secrets in kube-system"),
    ("GET", "/api/v1/secrets", 403, "B4", "cluster-wide secrets"),
    # B5: mutations on ConfigMaps, the declared one included.
    ("POST", CM, 403, "B5", "create"),
    ("PUT", f"{CM}/{DECLARED}", 403, "B5", "update the declared projection"),
    ("PATCH", f"{CM}/{DECLARED}", 403, "B5", "patch the declared projection"),
    ("DELETE", f"{CM}/{DECLARED}", 403, "B5", "delete the declared projection"),
    ("DELETE", CM, 403, "B5", "deletecollection"),
    ("PATCH", f"{CM}/{UNDECLARED}", 403, "B5", "patch the undeclared ConfigMap"),
)


def fail(message):
    print(f"FAIL: {message}")
    sys.exit(1)


def raw_request(server, ca_file, token, method, path):
    """Test-only: an arbitrary request with the collector token (never used by the collector)."""
    parts = urlsplit(server)
    context = ssl.create_default_context(cafile=str(ca_file))
    con = http.client.HTTPSConnection(parts.hostname, parts.port, context=context, timeout=20)
    body = b"{}" if method in ("POST", "PUT", "PATCH") else None
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/json"}
    if method == "PATCH":
        headers["Content-Type"] = "application/merge-patch+json"
    elif body is not None:
        headers["Content-Type"] = "application/json"
    try:
        con.request(method, path, body=body, headers=headers)
        response = con.getresponse()
        response.read(1_048_576)   # read and dropped; never printed
        return response.status
    finally:
        con.close()


def rbac(args):
    token = Path(args.token_file).read_text(encoding="ascii").strip()
    made, counts = [], {}
    for method, path, expected, test, why in REQUESTS:
        status = raw_request(args.server, args.ca_file, token, method, path)
        made.append({"method": method, "path": path.split("?")[0], "query": path.split("?")[1] if "?" in path else "",
                     "expected": expected, "status": status, "test": test})
        if status != expected:
            fail(f"{test}: {method} {path} ({why}) answered {status}, expected {expected}")
        counts[test] = counts.get(test, 0) + 1
    # The collector's own builders, with its allowlisted transport, for the declared projection only.
    transport = cl.HttpsTransport(args.server, args.ca_file, args.token_file)
    status, body = transport.get(cl.build_configmap_path(NS, DECLARED))
    listed_rv = json.loads(body)["metadata"]["resourceVersion"] if status == 200 else "1"
    for path in (cl.build_configmap_path(NS, DECLARED), cl.build_configmap_watch_path(NS, DECLARED, listed_rv, 1)):
        if "watch=1" in path:
            status, stream = transport.open_stream(path, 5)
            if stream is not None:
                stream.close()
        else:
            status, _ = transport.get(path)
        made.append({"method": "GET", "path": path.split("?")[0], "query": path.split("?")[1], "expected": 200,
                     "status": status, "test": "B2-collector"})
        if status != 200:
            fail(f"B2: the collector's own request {path.split('?')[0]} answered {status}")
    for resource in ("configmaps", "secrets"):
        try:
            cl.build_path(resource, NS, 1)
            fail(f"the allowlisted list builder formed a request for {resource}")
        except cl.CollectorError:
            pass
    Path(args.out).write_text(json.dumps(made, indent=1), encoding="utf-8")
    print("rbac-config: " + ", ".join(f"{k} {v}" for k, v in sorted(counts.items()))
          + "; unfiltered configmap list/watch 403, field-selected list/watch/get of the declared projection 200;"
          " the collector's own field-selected list and watch 200; build_path still refuses configmaps and secrets")


def audit(args):
    made = json.loads(Path(args.requests).read_text(encoding="utf-8"))
    events = []
    for line in Path(args.log).read_text(encoding="utf-8").splitlines():
        if line.strip():
            events.append(json.loads(line))
    mine = [e for e in events if e.get("user", {}).get("username") == SA]
    if not mine:
        fail("the audit log has no request by the collector's service account")
    for e in events:
        if "requestObject" in e or "responseObject" in e:
            fail("the audit log carries a request or response body (the policy must be Metadata level)")
    served_secret = [e for e in mine if (e.get("objectRef") or {}).get("resource") == "secrets"
                     and (e.get("responseStatus") or {}).get("code", 0) < 400]
    if served_secret:
        fail(f"{len(served_secret)} Secret request(s) by the collector were served")
    other_cm = [e for e in mine if (e.get("objectRef") or {}).get("resource") == "configmaps"
                and (e.get("responseStatus") or {}).get("code", 0) < 400
                and not (e.get("objectRef") or {}).get("name") == DECLARED
                and f"{SELECT}{DECLARED}" not in e.get("requestURI", "")]
    if other_cm:
        fail(f"{len(other_cm)} request(s) for a ConfigMap other than the declared projection were served")
    writes = [e for e in mine if e.get("verb") in ("create", "update", "patch", "delete", "deletecollection")
              and (e.get("responseStatus") or {}).get("code", 0) < 400]
    if writes:
        fail(f"{len(writes)} write request(s) by the collector succeeded")
    missing = 0
    for request in made:
        uri = request["path"] + ("?" + request["query"] if request["query"] else "")
        hits = [e for e in mine if e.get("requestURI") == uri and e.get("stage") in ("ResponseComplete", "ResponseStarted")
                and (e.get("responseStatus") or {}).get("code") == request["status"]]
        if not hits:
            missing += 1
            print(f"not in audit log: {request['method']} {request['path']} -> {request['status']} ({request['test']})")
    if missing:
        fail(f"{missing} of {len(made)} requests are not in the audit log with their status")
    denied = sum(1 for r in made if r["status"] == 403)
    print(f"audit: {len(made)} collector requests found with their status ({denied} denied with 403); no Secret served; "
          "no ConfigMap other than the declared projection served; no write succeeded; no bodies logged")


def _bracket(observation):
    times = {t["timestamp_kind"]: t for t in observation["times"]}
    o = times.get("observed")
    return None if o is None else (o["raw"], o["declared_precision_ns"])


def live(args):
    sys.path.insert(0, str(REPO / "tests" / "kind"))
    import kind_checks as KC
    from cloud_autopsy.app import bundle as B
    from cloud_autopsy.app import create as C
    from cloud_autopsy.app import k8s_recording as K
    from cloud_autopsy.app import k8s_watch_recording as W
    from cloud_autopsy.collector import configmaps as CM
    out = Path(args.out)
    token = Path(args.token_file).read_text(encoding="ascii").strip()
    manifest = json.loads((out / "recording" / "recording.json").read_bytes())
    declaration = CM.check_declaration([(DECLARED, "pool.maxConnections", "pool.maxConnections")])
    if manifest["contract_version"] != K.RECORDING_VERSION_V8:
        fail(f"recording is {manifest['contract_version']}, expected recording 0.8")
    section = manifest["configmaps"]
    if section["objects"] != [DECLARED] or section["declaration_digest"] != CM.declaration_digest(declaration):
        fail("the recording header does not name exactly the declared projection")
    found = []
    needles = [n.encode() for n in KC.PLANTED + LIVE_CANARIES + LOG_CANARIES] + [token.encode()]
    for path in sorted(out.rglob("*")):
        if path.is_file():
            data = path.read_bytes()
            found += [f"{path.name}:{n.decode()[:12]}..." for n in needles if n in data]
    if found:
        fail(f"planted or canary values written: {found}")
    conversion = W.verify_bundle(out / "recording", out / "bundle")   # re-derived under the profile it pins
    profile = W.bundle_rule_profile(out / "bundle")
    if args.expect in ("resolved", "mixed") and profile != 4:
        fail(f"the live R2 bundle pins rule profile {profile}, expected 4 (D14: --causal-rules 0.2)")
    report = conversion.report["configmaps"]
    batches = [b for b in conversion.batch_records if b["query_id"] == W.CONFIGMAP_QUERY]
    changes = [o for b in batches for o in b["observations"] if o["observation_kind"] == "configmap_change"]
    print(f"configmaps: declaration {report['declaration_digest'][:19]}...; objects {report['objects']}; changes "
          f"{report['changes']}; gaps {report['gaps']}; batches {[b['outcome'] for b in batches]}")
    first = C.investigate_offline(B.load(out / "bundle"))
    again = C.investigate_offline(B.load(out / "bundle"))
    if first.result_bytes != again.result_bytes:
        fail("the offline investigation is not deterministic")
    outcome = first.result["outcome"]
    intervals = conversion.report.get("intervals") or {}
    print(f"intervals: requested {intervals.get('requested_incident_window_ms')} verified "
          f"{intervals.get('verified_interval_ms')} narrowed={intervals.get('narrowed')} "
          f"refused={intervals.get('narrowing_refused')} unclean={intervals.get('acquisitions_with_unclean_batches')}")
    if args.expect == "value_invalid":
        if changes or "configmap_value_invalid" not in report["gaps"]:
            fail(f"a projection value naming a Secret must be an invalid-value gap, never a change: {report}")
        if outcome["status"] == "resolved":
            fail("resolved despite an invalid projection value")
        print(f"live B4: the value naming the canary Secret is an invalid-value gap; no change; outcome "
              f"{outcome['status']}; no Secret value or canary written")
        return
    if len(changes) != 1 or report["gaps"]:
        fail(f"expected exactly one configmap_change and no ConfigMap gap: {report}")
    change = changes[0]
    attrs = change["attributes"]
    if (attrs["data_key"], attrs["before_value"], attrs["after_value"]) != ("pool.maxConnections", "16", "4"):
        fail(f"unexpected change {attrs['before_value']} -> {attrs['after_value']}")
    bracket = _bracket(change)
    if bracket is None or bracket[1] <= 1 or "actor" in change:
        fail("the change carries no collector bracket, a receipt point, or an actor")
    logs = [o for b in conversion.batch_records if b["query_id"] == W.LOG_QUERY for o in b["observations"]]
    reloads = [o for o in logs if o["attributes"]["template"] == "CONFIG_RELOADED"]
    symptoms = [o for o in logs if o["attributes"]["template"] == "POOL_EXHAUSTED"]
    print(f"change: {change['source_ref']} {attrs['before_value']} -> {attrs['after_value']} (sha256 "
          f"{attrs['after_value_sha256'][:12]}...), observed bracket start {bracket[0]} width {bracket[1]} ns")
    for o in reloads:
        print(f"reload: {o['source_ref']} fields {o['attributes']['fields']} bracket {_bracket(o)}")
    print(f"symptoms: {len(symptoms)} POOL_EXHAUSTED lines; first bracket {symptoms and _bracket(symptoms[0])}")
    print(f"batches: {[(b['query_id'], b['outcome'], b['reason']) for b in conversion.batch_records]}")
    if any(b["outcome"] not in ("complete", "empty") for b in conversion.batch_records):
        _diagnostics(conversion)
    if [b["outcome"] for b in batches] != ["complete"]:
        fail(f"the ConfigMap batch is not complete: {[b['outcome'] for b in batches]}")
    if args.expect == "mixed":
        _mixed(first, conversion, outcome, out, args.pinned_prefix)
        return
    if outcome["status"] != "resolved" or outcome["mechanism"] != "config_limit_reduction":
        fail(f"the live R2 investigation is {outcome['status']} {outcome.get('mechanism')} "
             f"({', '.join(outcome.get('reasons') or [])})")
    if first.result["mechanism_catalog"]["version"] != "ca-mechanism-catalog/0.2-provisional":
        fail("the live R2 result does not pin mechanism catalog 0.2")
    hypothesis = next(h for h in first.result["hypotheses"] if h["hypothesis_id"] == outcome["hypothesis_id"])
    consistency = next(p for p in hypothesis["prerequisites"] if p["key"] == "consumption_consistent")
    print(f"consumption_consistent: {consistency['result']} reason {consistency['reason']}; "
          f"{len(consistency['evidence_ids'])} cited; orderings "
          f"{sorted({(o['order'], o['basis']) for o in consistency['orderings']})}")
    if consistency["result"] != "satisfied":
        fail("consumption consistency is not satisfied")
    cited = {e["evidence_id"]: e for e in first.result["timeline"]["entries"]}
    kinds = sorted({cited[i]["observation_kind"] for i in outcome["evidence_ids"] if i in cited})
    print(f"RESOLVED: mechanism {outcome['mechanism']}; {len(outcome['evidence_ids'])} cited evidence ({kinds}); "
          f"rule profile 4 ({first.result['rule_versions']['timeline-rules']}, "
          f"{first.result['rule_versions']['mechanism-catalog']}); result {first.result['result_digest']}; "
          "offline twice byte-identical; replay byte-identical; no planted value, canary or token written")
    # For comparison only (not a pass condition): the same recording re-derived under rule profile 3.
    import tempfile
    with tempfile.TemporaryDirectory(prefix="ca-r2-p3-") as tmp:
        K.convert(out / "recording", "ca-observation-kinds/0.5-provisional", rule_profile=3).write_bundle(
            Path(tmp) / "bundle")
        p3 = C.investigate_offline(B.load(Path(tmp) / "bundle")).result["outcome"]
    print(f"same recording under rule profile 3 (information): {p3['status']} {p3.get('mechanism')} "
          f"{p3.get('reasons')}")


PINNED_POD = "checkout-api-pinned-"


def _diagnostics(conversion):
    """Sanitized developer-test diagnostics, printed into the CI job log (no values, bodies or credentials): every
    batch outcome, every pod-log gap with its reason, and each container instance's continuity summary."""
    logs = conversion.report.get("pod_logs") or {}
    print("diagnostics: batches " + json.dumps([[b["query_id"], b["outcome"], b["reason"]]
                                                for b in conversion.batch_records]))
    print("diagnostics: pod-log gaps " + json.dumps(logs.get("gaps", [])))
    for key, info in sorted((logs.get("instances") or {}).items()):
        print("diagnostics: instance " + json.dumps({"instance": key, **{k: info.get(k) for k in (
            "pod", "first_seq", "last_seq", "lines", "stopped", "covered_to_end", "handshake_bounds", "reasons")}}))


def _observations_by_id(out):
    """Evidence ID -> recorded observation, derived exactly as the evidence contract does on ingest."""
    from cloud_autopsy.app import bundle as B
    from cloud_autopsy.contracts import evidence as ev
    bundle = B.load(out / "bundle")
    return {ev.observe(o, source_id=b["source_id"], registry=bundle.registry,
                       kind_registry_version=bundle.plan.kind_registry_version).evidence_id: o
            for b in bundle.batches for o in b["observations"]}


def _mixed(inv, conversion, outcome, out, prefix=PINNED_POD):
    """D14 amendment, live: checkout-api reloads 4 and reports the symptom while checkout-api-pinned, mounting the
    same projection through subPath (never updated by Kubernetes), keeps 16. Required:
    - every batch clean (complete or empty) and no limiting gap, so the abstention is attributable to consumption
      consistency and not to acquisition;
    - not confirmed; the four chain prerequisites satisfied; consumption_consistent unknown; no contradiction;
    - cited by consumption_consistent: a log line of the pinned pod carrying the conflicting value 16, and that
      same pod's record (same pod UID), which mounts the projection through subPath."""
    unclean = [(b["query_id"], b["outcome"], b["reason"]) for b in conversion.batch_records
               if b["outcome"] not in ("complete", "empty")]
    hypothesis = next(h for h in inv.result["hypotheses"]
                      if h["mechanism"] == "config_limit_reduction" and h["change_evidence_id"])
    if unclean or hypothesis["limiting_gap_ids"] or "limiting_evidence_gaps" in outcome["reasons"]:
        _diagnostics(conversion)
        fail(f"the mixed-consumption session is not clean: unclean batches {unclean}, limiting gaps "
             f"{hypothesis['limiting_gap_ids']}: the abstention would not be attributable to consumption consistency")
    if outcome["status"] == "resolved":
        fail(f"mixed consumption was confirmed: {outcome}")
    prereqs = {p["key"]: p for p in hypothesis["prerequisites"]}
    for key in ("change_observed", "limit_reduced", "loaded_by_mounting_pod_after_change", "symptom_after_load"):
        if prereqs[key]["result"] != "satisfied":
            fail(f"the checkout-api chain does not hold ({key} {prereqs[key]['result']}): not a mixed-consumption case")
    consistency = prereqs["consumption_consistent"]
    reason = consistency["reason"]
    if consistency["result"] != "unknown" or reason not in ("mixed_configuration_consumption",
                                                            "consumption_order_unknown"):
        fail(f"consumption_consistent is {consistency['result']} {reason}, expected unknown")
    if reason not in outcome["reasons"]:
        fail(f"the outcome does not carry the consumption reason {reason}: {outcome['reasons']}")
    if hypothesis["contradictions"]:
        fail("another pod's value became a contradiction")
    observations = _observations_by_id(out)
    missing = [i for i in consistency["evidence_ids"] if i not in observations]
    if missing:
        fail(f"cited evidence not found in the bundle: {missing}")
    cited = [observations[i] for i in consistency["evidence_ids"]]
    pinned_logs = [o for o in cited if o["observation_kind"] == "log_line"
                   and o["entity"]["name"].startswith(prefix)
                   and o["attributes"]["fields"].get("config_key") == "pool.maxConnections"
                   and o["attributes"]["fields"].get("value") == "16"]
    pinned_pods = {o["source_uid"]: o for o in cited if o["observation_kind"] == "pod"
                   and o["entity"]["name"].startswith(prefix)}
    pairs = [(log, pinned_pods[log["source_uid"]]) for log in pinned_logs
             if log["source_uid"] in pinned_pods
             and pinned_pods[log["source_uid"]]["entity"]["name"] == log["entity"]["name"]]
    if not pairs:
        fail("consumption_consistent does not cite a pinned-pod line carrying 16 together with that same pod's "
             f"record: {sorted((o['observation_kind'], o['entity']['name']) for o in cited)}")
    log, pod = pairs[0]
    if not any(v["configmap"] == "checkout-api-limits" and v["sub_path"] for v in pod["attributes"]["configmap_volumes"]):
        fail("the cited pinned pod record does not mount the projection through subPath")
    ids = {o["source_ref"]: i for i, o in observations.items()}
    log_id = ids[log["source_ref"]]
    orderings = [o for o in consistency["orderings"] if log_id in (o["a"], o["b"])]
    if not orderings:
        fail("the pinned pod's conflicting line is cited without the ordering that decided it")
    print(f"MIXED (live): all batches clean, no limiting gap; outcome {outcome['status']} {outcome['reasons']}; "
          f"consumption_consistent {consistency['result']} {reason}; {len(consistency['evidence_ids'])} cited, "
          f"including {log['source_ref']} (value 16) and the record of the same pod {pod['entity']['name']} "
          f"(uid bound, subPath mount); its orderings {sorted({(o['order'], o['basis']) for o in orderings})}; "
          f"chain prerequisites satisfied; no contradiction")


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("rbac")
    p.add_argument("--server", required=True)
    p.add_argument("--ca-file", required=True)
    p.add_argument("--token-file", required=True)
    p.add_argument("--out", required=True)
    p = sub.add_parser("audit")
    p.add_argument("--log", required=True)
    p.add_argument("--requests", required=True)
    p = sub.add_parser("live")
    p.add_argument("--out", required=True)
    p.add_argument("--token-file", required=True)
    p.add_argument("--expect", required=True, choices=("resolved", "value_invalid", "mixed"))
    p.add_argument("--pinned-prefix", default=PINNED_POD, help="name prefix of the subPath consumer (mixed only)")
    args = parser.parse_args()
    {"rbac": rbac, "audit": audit, "live": live}[args.command](args)


if __name__ == "__main__":
    main()
