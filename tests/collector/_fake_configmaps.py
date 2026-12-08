"""A fake Kubernetes API with declared projection ConfigMaps (test-only, CA-P2-007c R2), on ``_fake_podlogs``.

ConfigMaps are served the way the opt-in Role (``deploy/kind/rbac-incident-config.yaml``) and Kubernetes
authorization behave on kind (B2, demonstrated in the ``collector-configmap-kind`` job):
- a ConfigMap list or watch **without** ``fieldSelector=metadata.name=<name>`` answers 403;
- a list or watch selecting a name outside ``allowed`` answers 403;
- a field-selected list (the collector's list and its ``limit=1`` probes) returns at most that object, whole:
  planted annotations, labels and ``managedFields`` included (Kubernetes has no field-level authorization);
- a field-selected watch streams that object's history only (each name has its own history, so other objects'
  changes advance the global revision without appearing: non-contiguous resourceVersions).
Mutations (``set_data``, ``delete_cm``, ``create_cm``) are the test's, never the collector's. Every request the
collector makes is in ``requests``; nothing here can serve a Secret.

The workload: ``config_line`` writes catalog 0.2 ``CONFIG_LOADED`` / ``CONFIG_RELOADED`` lines into a fake pod's log.
"""

import copy
import hashlib
import json
from urllib.parse import parse_qsl, urlsplit

import _fake_api as F
import _fake_podlogs as FL
import _fake_watch as FW

CM_PATH = f"/api/v1/namespaces/{F.NAMESPACE}/configmaps"
CANARIES = ("CNRY-CM-ANNOTATION-5a1", "CNRY-CM-LABEL-6b2", "CNRY-CM-MANAGER-kube-system-admin", "CNRY-UNDECLARED-KEY-7c3",
            "CNRY-UNDECLARED-VALUE-8d4", "CNRY-BINARY-9e5", "CNRY-SECRET-REF-checkout-db-0f6")


def config_line(template, value, key="pool.maxConnections", digest=None):
    digest = digest or hashlib.sha256(value.encode()).hexdigest()
    return f"{template} config_key={key} value={value} value_sha256={digest}"


def stream_resource(name):
    return f"configmaps:{name}"


class ConfigMapCluster(FL.LogCluster):
    def __init__(self, allowed=("checkout-api-limits",), **kw):
        self.sub_path_pods = set()
        super().__init__(**kw)
        self.allowed = tuple(allowed)
        self.cm_denied = []

    # ---------------------------------------------------------------------- mutations
    def _cm(self, name, uid, data, binary=None, extra_meta=True):
        meta = {"name": name, "namespace": F.NAMESPACE, "uid": uid, "creationTimestamp": "2026-12-08T10:00:00Z"}
        if extra_meta:
            meta["annotations"] = {"ca.synthetic/note": CANARIES[0]}
            meta["labels"] = {"app": "checkout-api", "canary": CANARIES[1]}
            meta["managedFields"] = [{"manager": CANARIES[2], "operation": "Update", "fieldsType": "FieldsV1",
                                      "fieldsV1": {"f:data": {}}}]
        obj = {"apiVersion": "v1", "kind": "ConfigMap", "metadata": meta, "data": dict(data)}
        if binary is not None:
            obj["binaryData"] = binary
        return obj

    def _resource(self, name):
        resource = stream_resource(name)
        FW.KINDS.setdefault(resource, ("v1", "ConfigMapList", "ConfigMap"))
        self.objects.setdefault(resource, {})
        self.watch_opens.setdefault(resource, 0)
        return resource

    def create_cm(self, name="checkout-api-limits", value="16", uid="0c0c0c0c-0000-4000-8000-00000000c001", data=None,
                  binary=None):
        data = {"pool.maxConnections": value} if data is None else data
        return self._record(self._resource(name), "ADDED", self._cm(name, uid, data, binary))

    def set_data(self, name="checkout-api-limits", value=None, data=None, binary=None):
        resource = self._resource(name)
        with self.cond:
            obj = copy.deepcopy(next(iter(self.objects[resource].values())))
        obj["data"] = {"pool.maxConnections": value} if data is None else data
        if binary is not None:
            obj["binaryData"] = binary
        return self._record(resource, "MODIFIED", obj)

    def touch_labels(self, name="checkout-api-limits"):
        """An update that changes no declared value (a label): neither a change nor a gap."""
        resource = self._resource(name)
        with self.cond:
            obj = copy.deepcopy(next(iter(self.objects[resource].values())))
        obj["metadata"]["labels"]["touched"] = str(self.rev)
        return self._record(resource, "MODIFIED", obj)

    def delete_cm(self, name="checkout-api-limits"):
        resource = self._resource(name)
        with self.cond:
            obj = copy.deepcopy(next(iter(self.objects[resource].values())))
        return self._record(resource, "DELETED", obj)

    # -------------------------------------------------------------------------- reads
    def _selected(self, query):
        selector = query.get("fieldSelector", "")
        if not selector.startswith("metadata.name="):
            return None
        name = selector[len("metadata.name="):]
        return name if name in self.allowed else None

    def get(self, path):
        parts = urlsplit(path)
        if parts.path != CM_PATH:
            if "configmaps" in parts.path or "secrets" in parts.path:
                self.requests.append(path)
                self.cm_denied.append(path)
                return 403, b'{"kind":"Status","code":403,"message":"PLANTED-STATUS-MESSAGE-5e8"}'
            return super().get(path)
        self.requests.append(path)
        query = dict(parse_qsl(parts.query, keep_blank_values=True))
        name = self._selected(query)
        if name is None:
            self.cm_denied.append(path)
            return 403, b'{"kind":"Status","code":403,"message":"PLANTED-STATUS-MESSAGE-5e8"}'
        resource = self._resource(name)
        fault = self.faults.get(resource, {})
        status = fault.get("probe_status" if query.get("limit") == "1" and self.watch_opens[resource] else "list_status")
        if status:
            return status, b'{"kind":"Status","code":%d}' % status
        if "raw" in fault:
            return 200, fault["raw"]
        with self.cond:
            items = [copy.deepcopy(o) for _, o in sorted(self.objects[resource].items())]
            meta = {"resourceVersion": str(self.rev)}
        return 200, json.dumps({"apiVersion": "v1", "kind": "ConfigMapList", "metadata": meta, "items": items}).encode()

    def open_stream(self, path, idle_timeout):
        parts = urlsplit(path)
        if parts.path != CM_PATH:
            if "configmaps" in parts.path or "secrets" in parts.path:
                self.cm_denied.append(path)
                return 403, None
            return super().open_stream(path, idle_timeout)
        query = dict(parse_qsl(parts.query, keep_blank_values=True))
        name = self._selected(query)
        self.requests.append(path)
        if name is None:
            self.cm_denied.append(path)
            return 403, None
        resource = self._resource(name)
        assert query.get("watch") == "1" and query.get("allowWatchBookmarks") == "true", "only allowlisted watches"
        fault = self.faults.get(resource, {})
        self.watch_opens[resource] += 1
        if fault.get("gone_on_resume") and self.watch_opens[resource] > 1:
            fault.pop("gone_on_resume")
            return 410, None
        return 200, FW.FakeStream(self, resource, int(query["resourceVersion"]), idle_timeout, fault)

    def pod_object(self, name, uid, rs=FL.RS_NEW, mounts=("checkout-api-limits",)):
        obj = super().pod_object(name, uid, rs)
        obj["spec"]["volumes"] = [{"name": f"v{n}", "configMap": {"name": m}} for n, m in enumerate(mounts)]
        obj["spec"]["containers"][0]["volumeMounts"] = [{"name": f"v{n}", "mountPath": f"/etc/ca-limits-{n}",
                                                         "readOnly": True} for n, _ in enumerate(mounts)]
        if name in self.sub_path_pods:   # mounted through subPath, as the live pinned consumer is
            for mount in obj["spec"]["containers"][0]["volumeMounts"]:
                mount["subPath"] = "pool.maxConnections"
        return obj


# ------------------------------------------------------------------ the positive R2 scenario (shared, test-only)
POD = "checkout-api-7c9f8-c1"
POD_UID = "0b8e7c1e-0000-4000-8000-0000000c0001"
PINNED_POD, PINNED_UID = "checkout-api-7c9f8-c2", "0b8e7c1e-0000-4000-8000-0000000c0002"
DECLARATION = [("checkout-api-limits", "pool.maxConnections", "pool.maxConnections")]


def drop_competing_replicaset(cluster):
    """The fixture's earlier ReplicaSet is a second Deployment revision: a competing rollout hypothesis that this
    ConfigMap-only incident does not have (incident-r2.yaml never rolls out)."""
    rs = cluster.objects["replicasets"]
    for uid in [u for u, o in rs.items() if o["metadata"]["name"] != FL.RS_NEW]:
        del rs[uid]


def run_timed(steps):
    """Runs (seconds after start, step) pairs on a thread, in order; returns (thread, errors)."""
    import threading
    import time
    errors = []

    def run():
        start = time.monotonic()
        for at, step in sorted(steps, key=lambda s: s[0]):
            time.sleep(max(0.0, start + at - time.monotonic()))
            try:
                step()
            except Exception as e:  # noqa: BLE001 -- surfaced by the caller
                errors.append(e)
    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    return thread, errors


def forge_duplicate_reload(workload, value="16"):
    """D14 amendment: a second, conflicting copy of the latest line's sequence number (a forged or corrupted
    duplicate claiming the old value was reloaded at the same position)."""
    with workload.cluster.cond:
        seq = workload.seq
        workload.lines.append(f"{FL._ts()} CA1 boot={workload.boot} seq={seq} synced={seq - 1} lag_ms=0 "
                              f"{config_line('CONFIG_RELOADED', value)}\n".encode())
        workload.cluster.cond.notify_all()


def record_positive(tmp, name="out", rule_profile=3, cm_uid="0c0c0c0c-0000-4000-8000-00000000c001",
                    log_faults=None, duplicate_reload=False, pinned=False):
    """Collects the positive R2 scenario against a fake API into ``tmp/name`` (recording 0.8 and its profile-5
    bundle): ConfigMap 16 -> 4 at +1.6 s, CONFIG_RELOADED 4 at +2.4 s, a bounded POOL_EXHAUSTED episode from +2.8 s
    to +3.1 s, HEARTBEAT throughout (nothing touches the pod or Deployment, as in the live job), incident window
    1-4 s of a 4 s session. Returns (out_dir, conversion)."""
    from cloud_autopsy.collector import collect as co
    from cloud_autopsy.collector import logline
    from cloud_autopsy.collector import podlogs as PLC
    from cloud_autopsy.collector import watch as wt
    F.write_token(tmp)
    cluster = ConfigMapCluster(log_faults=log_faults)
    try:
        drop_competing_replicaset(cluster)
        cluster.create_cm(value="16", uid=cm_uid)
        workload = cluster.spawn(POD, POD_UID)
        workload.write(config_line("CONFIG_LOADED", "16"))
        if pinned:   # D14 amendment: a second consumer that keeps 16 (as a subPath mount does) and never reloads
            cluster.sub_path_pods.add(PINNED_POD)
            cluster.spawn(PINNED_POD, PINNED_UID).write(config_line("CONFIG_LOADED", "16"))
        thread, errors = run_timed([
            (1.6, lambda: cluster.set_data(value="4")),
            (2.4, lambda: workload.write(config_line("CONFIG_RELOADED", "4"))),
            *([(2.5, lambda: forge_duplicate_reload(workload))] if duplicate_reload else []),
            (2.8, lambda: setattr(workload, "symptom", True)),
            (3.1, lambda: setattr(workload, "symptom", False))])
        cfg = co.CollectorConfig(server="https://127.0.0.1:6443", ca_file=tmp / "ca", token_file=tmp / "token",
                                 namespace=F.NAMESPACE, cluster_id="ca-kind-synthetic", recording_id="ca-configmaps")
        watch = wt.WatchConfig(session_seconds=4.0, probe_interval_s=0.2, idle_timeout_s=0.5, final_wait_s=1.5)
        logs = PLC.LogConfig(rotation_s=0.25, drain_wait_s=1.0, idle_timeout_s=1.0,
                             catalog_version=logline.CATALOG_VERSION_V2)
        _, conversion, _ = co.run_watch(cfg, watch, tmp / name, transport=cluster, rule_profile=rule_profile,
                                        pod_logs=logs,
                                        incident_window=(1, 4), no_events=True, configmap_declaration=DECLARATION)
        thread.join(5)
        if errors:
            raise errors[0]
        return tmp / name, conversion
    finally:
        cluster.stop_all()
