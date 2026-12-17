"""Deterministic watch recordings for the G13-F6 identity tests. Synthetic only.

- ``record``: a hand-built recording 0.4 (``test_watch_recording.write``) whose streams hold collector-projected
  objects (taken once from a collector list-mode run against ``_fake_api``), so every conversion path sees
  objects it can really convert.
- ``base_sessions``: one quiet list + watch session per recording version 0.5 to 0.8 against the fakes
  (no change, no pod, no log); ``into`` copies one and replaces whole streams with deterministic entries, so
  the replaced acquisitions do not depend on timing.
"""

import copy
import hashlib
import json
import shutil
import tempfile
from pathlib import Path

import _fake_api as F
import _fake_configmaps as FC
import _fake_podlogs as FL
import test_watch_recording as TW

from cloud_autopsy.collector import collect as co
from cloud_autopsy.collector import logline
from cloud_autopsy.collector import podlogs as PLC
from cloud_autopsy.collector import watch as wt
from cloud_autopsy.contracts import canonical

MS = TW.MS
MISSING = object()
_ITEMS = None


def items():
    """Collector-projected objects per resource (a deep copy each call)."""
    global _ITEMS
    if _ITEMS is None:
        tmp = Path(tempfile.mkdtemp(prefix="ca-g13-items-"))
        try:
            clock = F.Clock()
            co.run(co.CollectorConfig(server="https://127.0.0.1:6443", ca_file=Path("unused"),
                                      token_file=Path("unused"), namespace="ca-demo", cluster_id="ca-kind-synthetic",
                                      recording_id="ca-g13-f6", page_limit=50),
                   tmp / "run", transport=F.FakeApi(), wall_ms=clock.wall_ms, monotonic=clock.monotonic)
            rec = tmp / "run" / "recording"
            manifest = json.loads((rec / "recording.json").read_text())
            _ITEMS = {r["resource"]: json.loads((rec / r["file"]).read_text())["items"] for r in manifest["responses"]}
        finally:
            shutil.rmtree(tmp, True)
    return copy.deepcopy(_ITEMS)


def with_uid(obj, uid):
    obj = copy.deepcopy(obj)
    if uid is MISSING:
        obj["metadata"].pop("uid", None)
    else:
        obj["metadata"]["uid"] = uid
    return obj


def at(obj, rv, **meta):
    obj = copy.deepcopy(obj)
    obj["metadata"]["resourceVersion"] = rv
    obj["metadata"].update(meta)
    return obj


def revision(obj, value):
    obj = copy.deepcopy(obj)
    obj["metadata"]["annotations"] = {"deployment.kubernetes.io/revision": value}
    return obj


def stream(list_items, events=(), relist=None):
    """List at 1000 (first page 5 ms); ``events`` as (rv, received_ms, object, kind); probes 1003 (sent 100 ms)
    and 1006 (sent 400 ms), the second proven by bookmark 1006 at 450 ms: events up to 1006 are inside the proof,
    later ones outside. ``relist``: the stream ends ``expired`` and a second segment lists these items at 1050."""
    entries = [TW.listing(1, items=list(list_items)), TW.opened(2, "1000")]
    timeline = [(ms, int(rv), ("event", rv, obj, kind)) for rv, ms, obj, kind in events]
    timeline += [(100, 1003, ("probe", "1003")), (400, 1006, ("probe", "1006")), (450, 1006, ("bookmark", "1006"))]
    seq = 3
    for ms, _, entry in sorted(timeline, key=lambda t: (t[0], t[1])):
        if entry[0] == "event":
            entries.append(TW.event(seq, entry[1], ms * MS, obj=entry[2], kind=entry[3]))
        elif entry[0] == "probe":
            entries.append(TW.probe(seq, entry[1], ms * MS))
        else:
            entries.append(TW.bookmark(seq, entry[1], ms * MS))
        seq += 1
    if relist is None:
        return entries + [TW.end(seq, 600 * MS)]
    return entries + [TW.end(seq, 600 * MS, "expired"),
                      TW.listing(seq + 1, segment=2, rv="1050", sent=700 * MS, first=710 * MS, last=711 * MS,
                                 items=list(relist)),
                      TW.opened(seq + 2, "1050", segment=2, sent=712 * MS),
                      TW.probe(seq + 3, "1060", 800 * MS, segment=2),
                      TW.bookmark(seq + 4, "1060", 850 * MS, segment=2), TW.end(seq + 5, 900 * MS, segment=2)]


def record(directory, pods=None, deployments=None):
    """A recording 0.4 in ``directory``; unspecified streams list the collector-projected objects, nothing more."""
    it = items()
    others = {"replicasets": stream(it["replicasets"]), "deployments": deployments or stream(it["deployments"]),
              "events": stream(it["events"])}
    return TW.write(Path(directory) / "rec", pods or stream(it["pods"]), others=others)


WATCH = wt.WatchConfig(session_seconds=2.0, probe_interval_s=0.2, idle_timeout_s=0.5, final_wait_s=1.0)
_LOGS = dict(rotation_s=0.25, drain_wait_s=1.0, idle_timeout_s=1.0)
DECLARATION = [("checkout-api-limits", "pool.maxConnections", "pool.maxConnections")]


def base_sessions(directory):
    """{"0.5" .. "0.8": recording directory} of quiet sessions against the fakes."""
    directory = Path(directory)
    F.write_token(directory)
    cfg = co.CollectorConfig(server="https://127.0.0.1:6443", ca_file=directory / "ca",
                             token_file=directory / "token", namespace=F.NAMESPACE, cluster_id="ca-kind-synthetic",
                             recording_id="ca-g13-f6")
    plans = {
        "0.5": (FL.LogCluster, dict(rule_profile=2, pod_logs=PLC.LogConfig(**_LOGS))),
        "0.6": (FL.LogCluster, dict(rule_profile=2, pod_logs=PLC.LogConfig(**_LOGS), incident_window=(0, 2))),
        "0.7": (FL.LogCluster, dict(rule_profile=3, pod_logs=PLC.LogConfig(**_LOGS), incident_window=(0, 2),
                                    no_events=True)),
        "0.8": (None, dict(rule_profile=3, pod_logs=PLC.LogConfig(**_LOGS, catalog_version=logline.CATALOG_VERSION_V2),
                           incident_window=(0, 2), no_events=True, configmap_declaration=DECLARATION)),
    }
    out = {}
    for version, (factory, kw) in plans.items():
        if factory is None:
            cluster = FC.ConfigMapCluster(allowed=("checkout-api-limits",))
            FC.drop_competing_replicaset(cluster)
            cluster.create_cm(value="16")
        else:
            cluster = factory()
        try:
            co.run_watch(cfg, WATCH, directory / version, transport=cluster, **kw)
        finally:
            cluster.stop_all()
        out[version] = directory / version / "recording"
    return out


def into(base, directory, streams):
    """A copy of ``base`` in ``directory`` with whole streams replaced ({resource: entries}), hashes updated."""
    root = Path(directory) / "rec"
    shutil.copytree(base, root)
    manifest = json.loads((root / "recording.json").read_text())
    for s in manifest["streams"]:
        if s["resource"] in streams:
            data = canonical.canonical_bytes({"resource": s["resource"], "part": 1, "entries": streams[s["resource"]]})
            (root / s["parts"][0]["file"]).write_bytes(data)
            s["parts"][0]["sha256"] = hashlib.sha256(data).hexdigest()
    (root / "recording.json").write_text(json.dumps(manifest))
    return root


def entries_of(base, resource):
    manifest = json.loads((Path(base) / "recording.json").read_text())
    s = next(x for x in manifest["streams"] if x["resource"] == resource)
    return json.loads((Path(base) / s["parts"][0]["file"]).read_text())["entries"]
