"""Collect sanitized evidence from a disposable local Kubernetes cluster (CA-P2-004e). Synthetic only.

  python -I tools/collect_k8s.py --server https://127.0.0.1:PORT --ca-file CA.crt --token-file TOKEN \
      --namespace ca-demo --cluster-id ca-kind-synthetic --recording-id ID --out NEW_DIR [--json]

The API server must be HTTPS on the loopback interface (a local ``kind`` cluster); anything else is
refused. The collector issues only allowlisted GET list requests for Pods, Deployments, ReplicaSets
and Events in one namespace, projects every object to an allowlist in memory, and writes
``NEW_DIR/recording`` (ca-k8s-recording/0.3-provisional), ``NEW_DIR/bundle`` and
``NEW_DIR/report.json``. Tokens, raw responses and Event messages are never written or printed.

CA-P2-004f watch mode (``--watch-seconds N``, at most 600): lists, then watches with bookmarks and
consistent-read progress probes, and writes ``ca-k8s-recording/0.4-provisional`` (facts only), a
contract-profile-3 bundle re-checked by replay, and the report. SIGINT/SIGTERM end the session
gracefully (a final probe, a bounded wait). The Role must also grant ``watch``.

CA-MS-03 (FND-011): ``--telemetry NEW_FILE`` also writes the collector's operational signals there as JSON
lines (request counts and failures by operation category, session duration, collection and batch outcomes,
typed gap categories, restarts, withheld counts) and a final metrics snapshot. It is observational only:
the recording, bundle and report are byte-identical with and without it, and nothing user-supplied, no
path, token, response body or evidence payload is written. Without the option nothing changes.

Exit status: 0 when the run completed (collections may still be denied or failed: see the report);
1 when the run was refused; 2 for usage errors.
"""

import argparse
import json
import signal
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from cloud_autopsy.app import k8s_recording as K  # noqa: E402
from cloud_autopsy.collector import client as cl  # noqa: E402
from cloud_autopsy.collector import collect as co  # noqa: E402
from cloud_autopsy.collector import watch as wt  # noqa: E402
from cloud_autopsy.app import collector_telemetry as CT  # noqa: E402
from cloud_autopsy.core.observability import Observer  # noqa: E402


class _Telemetry:
    """Optional collector telemetry into a new JSON-lines file; a no-op without ``--telemetry``."""

    def __init__(self, path):
        self.path, self.observer, self._fh = path, None, None
        if path is not None:
            self._fh = open(path, "x", encoding="utf-8")
            self.observer = Observer(sink=lambda line: (self._fh.write(line + "\n"), self._fh.flush()))

    def transport(self, config):
        if self.observer is None:
            return None  # the collector builds its own transport, exactly as before
        return CT.ObservedTransport(cl.HttpsTransport(config.server, config.ca_file, config.token_file,
                                                      config.timeout_s), self.observer)

    def close(self):
        if self._fh is not None:
            self.observer.guard(lambda: self._fh.write(json.dumps(
                {"event": "metrics_snapshot", "metrics": self.observer.metrics.snapshot()}, sort_keys=True) + "\n"))
            self._fh.close()


def main(argv=None):
    parser = argparse.ArgumentParser(description="Read-only collector for a disposable local cluster (synthetic only)")
    for name in ("server", "namespace", "cluster-id", "recording-id"):
        parser.add_argument(f"--{name}", required=True)
    for name in ("ca-file", "token-file", "out"):
        parser.add_argument(f"--{name}", required=True, type=Path)
    parser.add_argument("--page-limit", type=int, default=100)
    parser.add_argument("--max-pages", type=int, default=20)
    parser.add_argument("--max-restarts", type=int, default=1)
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--telemetry", type=Path, default=None, metavar="NEW_FILE",
                        help="write operational signals (JSON lines) to this new file (CA-MS-03 FND-011)")
    parser.add_argument("--watch-seconds", type=float, default=None, help="list + watch for this long (004f)")
    parser.add_argument("--probe-interval", type=float, default=15.0)
    parser.add_argument("--max-events", type=int, default=10_000)
    parser.add_argument("--final-wait", type=float, default=90.0)
    parser.add_argument("--watch-timeout", type=int, default=600, help="max timeoutSeconds per watch request")
    parser.add_argument("--max-reconnects", type=int, default=3)
    parser.add_argument("--no-events", action="store_true",
                        help="incident mode only (with --incident-window): do not collect Kubernetes Events; declared "
                             "before collection and recorded (recording 0.7). Scoped to the CA-P2 synthetic milestone")
    parser.add_argument("--ordering-rules", choices=("0.1", "0.2", "0.3"), default="0.1",
                        help="timeline rules the plan pins: 0.1 (event ordering, default) or 0.2 (observed-first, CA-P2-005b)")
    parser.add_argument("--causal-rules", choices=("0.1", "0.2"), default="0.1",
                        help="mechanism catalog the plan pins: 0.1 (default) or 0.2 (D14, rule profile 4: consumption "
                             "consistency); 0.2 needs --ordering-rules 0.3 and --configmap-declaration")
    parser.add_argument("--pod-logs", action="store_true",
                        help="also follow the namespace's pod logs (CA-P2-004g; recording 0.5, observation kinds 0.4)")
    parser.add_argument("--log-rotation", type=float, default=5.0, help="seconds between overlapping log streams")
    parser.add_argument("--log-drain-wait", type=float, default=10.0)
    parser.add_argument("--log-max-bytes", type=int, default=65_536, help="bytes per container instance (bound)")
    parser.add_argument("--incident-window", default=None, metavar="START:END",
                        help="seconds after the session starts; fixed before collection (recording 0.6, M12)")
    parser.add_argument("--configmap-declaration", type=Path, default=None, metavar="PATH",
                        help="CA-P2-007c R2 (D8, D13), opt-in: a JSON list of declared projection ConfigMaps "
                             "[{configmap, data_key, config_key}] read by field-selected list and watch (recording 0.8; "
                             "needs --pod-logs, --incident-window and --no-events, and the opt-in RBAC "
                             "deploy/kind/rbac-incident-config.yaml)")
    parser.add_argument("--declare-limit", action="append", default=[], metavar="CONTAINER:ENV:CATALOG_KEY",
                        help="a declared numeric limit (only with --pod-logs), e.g. checkout-api:DB_POOL_MAX:pool.maxConnections")
    args = parser.parse_args(argv)
    config = co.CollectorConfig(server=args.server, ca_file=args.ca_file, token_file=args.token_file,
                                namespace=args.namespace, cluster_id=args.cluster_id, recording_id=args.recording_id,
                                page_limit=args.page_limit, max_pages=args.max_pages, max_restarts=args.max_restarts)
    telemetry = _Telemetry(args.telemetry)
    try:
        if args.watch_seconds is not None:
            return _watch(args, config, telemetry)
        return _list(args, config, telemetry)
    finally:
        telemetry.close()


def _list(args, config, telemetry):
    start = time.monotonic()
    try:
        collections, conversion, report = co.run(config, args.out, transport=telemetry.transport(config))
    except (cl.CollectorError, K.RecordingError) as exc:  # codes only; never a response body
        print(json.dumps({"status": "refused", "code": exc.code}) if args.json else f"REFUSED: {exc.code}")
        return 1
    if telemetry.observer is not None:
        CT.record_list_session(telemetry.observer, int((time.monotonic() - start) * 1000), collections, conversion)
    if args.json:
        print(json.dumps({"status": "collected", "out": str(args.out), "report": report}, indent=2, sort_keys=True))
    else:
        for c in report["collections"]:
            print(f"{c['resource']:12} {c['outcome']:12} items={c['items']:<4} pages={c['pages']} "
                  f"restarts={c['restarts']} rv={c['collection_resource_version']}")
        for a in conversion.report["acquisitions"]:
            print(f"  {a['query_id']:16} {a['outcome']:8} {str(a['reason']):20} coverage "
                  f"{'claimed' if a['coverage_claimed'] else 'not claimed'}")
    return 0


def _watch(args, config, telemetry):
    stop, signalled = threading.Event(), []

    def handler(signum, frame):  # noqa: ARG001 -- graceful end: a final probe and a bounded wait
        signalled.append(signum)
        stop.set()

    for name in ("SIGINT", "SIGTERM"):
        if hasattr(signal, name):
            signal.signal(getattr(signal, name), handler)
    wconfig = wt.WatchConfig(session_seconds=args.watch_seconds, probe_interval_s=args.probe_interval,
                             max_events=args.max_events, final_wait_s=args.final_wait, page_limit=args.page_limit,
                             watch_timeout_s=args.watch_timeout, max_reconnects=args.max_reconnects,
                             max_pages=args.max_pages, max_restarts=args.max_restarts)
    configmaps = None
    if args.configmap_declaration is not None:
        try:
            configmaps = json.loads(args.configmap_declaration.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            print(json.dumps({"status": "refused", "code": "configmap_declaration_unreadable"}) if args.json
                  else "REFUSED: configmap_declaration_unreadable")
            return 1
    pod_logs = None
    if args.pod_logs:
        from cloud_autopsy.collector import logline, podlogs
        pod_logs = podlogs.LogConfig(rotation_s=args.log_rotation, drain_wait_s=args.log_drain_wait,
                                     max_bytes_per_instance=args.log_max_bytes,
                                     catalog_version=logline.CATALOG_VERSION_V2 if configmaps is not None
                                     else logline.CATALOG_VERSION)
    declared = [tuple(d.split(":")) for d in args.declare_limit]
    profile = {"0.1": 1, "0.2": 2, "0.3": 3}[args.ordering_rules]
    if args.causal_rules == "0.2":
        # D14: rule profile 4 = timeline rules 0.3 with mechanism catalog 0.2, on contract profile 5 only.
        if args.ordering_rules != "0.3" or configmaps is None:
            print(json.dumps({"status": "refused", "code": "causal_rules_need_profile_5"}) if args.json
                  else "REFUSED: causal_rules_need_profile_5")
            return 1
        profile = 4
    window = None
    if args.incident_window is not None:
        try:
            window = tuple(int(v) for v in args.incident_window.split(":"))
        except ValueError:
            window = ("invalid",)
    start = time.monotonic()
    try:
        _, conversion, report = co.run_watch(config, wconfig, args.out, transport=telemetry.transport(config),
                                             stop=stop, on_signal=lambda: bool(signalled),
                                             rule_profile=profile,
                                             pod_logs=pod_logs, declared_limits=declared, incident_window=window,
                                             no_events=args.no_events, configmap_declaration=configmaps)
    except (cl.CollectorError, K.RecordingError) as exc:  # codes only; never a response body
        print(json.dumps({"status": "refused", "code": exc.code}) if args.json else f"REFUSED: {exc.code}")
        return 1
    if telemetry.observer is not None:
        CT.record_watch_session(telemetry.observer, int((time.monotonic() - start) * 1000), conversion, report)
    if args.json:
        print(json.dumps({"status": "collected", "out": str(args.out), "report": report}, indent=2, sort_keys=True))
    else:
        for a in conversion.report["acquisitions"]:
            ends = ",".join(s["end"] for s in a["segments"] if "end" in s)
            print(f"{a['query_id']:16} outcomes={'/'.join(a['outcomes']):28} verified_ms={a['verified_coverage_ms']:<7} "
                  f"segments={len(a['segments'])} ends={ends} withheld={a['withheld']} unconverted={a['unconverted']}")
        print(f"verified coverage: {report['verified_coverage_ms']} ms (collector clock; API-server clock unknown)")
        logs = conversion.report.get("pod_logs")
        if logs is not None:
            print(f"pod logs: coverage proven={logs['coverage_proven']} instances={len(logs['instances'])} "
                  f"gaps={sorted({g[2] for g in logs['gaps']})} log basis emitted={logs['basis_emitted']}"
                  f"{'' if logs['basis_emitted'] else ' (' + str(logs['not_emitted_because']) + ')'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
