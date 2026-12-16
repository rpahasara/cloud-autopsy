"""Collector list + watch recordings, ``ca-k8s-recording/0.4-provisional`` (CA-P2-004f, provisional).

Strictly offline. A 0.4 recording holds **facts only**: what the collector sent and received, on its
own clock. It contains no batch outcome, coverage or coverage basis. This module derives all of
them, and the same derivation is the replay check: converting a recording again gives a
byte-identical bundle, and ``verify_bundle`` refuses any bundle that differs.

Layout::

  recording.json                 the manifest
  streams/<resource>-<nnnn>.json the entries of one resource, in parts of at most 1 MiB

  recording.json = {
    "contract_version": "ca-k8s-recording/0.4-provisional", "recording_id", "data_classification": "synthetic",
    "provenance": "collector", "source_id", "cluster_id", "namespace", "session_id": "cs-<16 hex>",
    "rv_comparison": "k8s-1.37-decimal",
    "clocks": {"collector": {"clock_domain_id": "ca-collector-<session_id>", "anchor_wall", "max_drift_ms",
                             "step_detected"},
               "api_server": {"clock_domain_id"}},
    "streams": [{"resource": "pods" | "replicasets" | "deployments" | "events",
                 "parts": [{"file": "streams/<resource>-<nnnn>.json", "sha256"}, ...]}, ...]}

  a part = {"resource", "part": n, "entries": [entry, ...]}, entries numbered by ``seq`` from 1
  across the parts of one resource. ``anchor_wall`` is the collector's one wall-clock reading (RFC 3339
  UTC, nine fraction digits); every ``*_ns`` time is integer nanoseconds of the collector's monotonic
  clock since that reading (the canonical profile bounds integers, so absolute nanoseconds are never
  written). The converter adds the anchor back.

  {"seq", "segment", "type": "list", "sent_ns", "first_page_ns", "last_page_ns", "outcome",
   "http_status", "error", "collection_resource_version", "pages", "restarts", "items", "withheld"}
  {"seq", "segment", "type": "watch_open", "sent_ns", "from_resource_version", "http_status", "error"}
  {"seq", "segment", "type": "event", "received_ns", "event": "ADDED" | "MODIFIED" | "DELETED",
   "resource_version", "object": <projected object> | null, "withheld": null | "<code>"}
  {"seq", "segment", "type": "bookmark", "received_ns", "resource_version"}
  {"seq", "segment", "type": "probe", "sent_ns", "received_ns", "resource_version" | null, "http_status", "error"}
  {"seq", "segment", "type": "disconnect", "at_ns", "code"}
  {"seq", "segment", "type": "end", "at_ns", "code", "http_status"}

What is derived (per resource, per segment; a segment is one consistent list and the watch that
continues from it, including resumes from the last delivered resourceVersion):
- **Proof.** A probe with resourceVersion ``p`` (a consistent read sent at ``t_p``) is *proven* when
  the same segment delivers an event or bookmark with resourceVersion >= ``p`` (F3 rule). Verified
  coverage is ``[ceil(first list page received), floor(t_p))`` for the latest proven probe, carried
  as a ``watch_continuity`` basis. Bookmarks, events or an open connection alone never cover time.
- **Batches.** The list state: ``partial`` / ``continuity_lost`` (a state, not changes). Changes up to
  the proving resourceVersion: ``complete`` (or ``empty`` when no change at all arrived), unless any
  change was withheld or could not be converted: then ``partial`` / ``changes_withheld``. Later
  changes: ``partial`` / ``continuity_unproven`` (``event_limit``, truncated, when a bound stopped the
  segment). A failed first list: the 004e failed/denied mapping. Nothing else.
- **Observed times.** A change with resourceVersion ``e`` committed after the send time of the
  latest consistent read (list or probe) of its segment with a resourceVersion below ``e``, and
  before its receipt: ``observed`` = ``[that send time, receipt)``, encoded with the unchanged time
  contract (raw = lower bound, declared precision = width).
- **Clock.** The collector domain is declared ``unknown`` (no offset to any clock) with continuity
  ``declared_continuous``, or ``step_declared`` when the collector detected a wall-clock step. The
  API-server domain is ``unknown``.

Refused outright (``RecordingError``): anything but synthetic collector provenance; unknown fields;
stream entries out of order, regressing resourceVersions, invalid resourceVersions, an event object
that disagrees with its entry, an object outside the namespace, a resume from another resourceVersion,
times that contradict causality, unsafe files or digests that do not match.
"""

import hashlib
import os
import re
from pathlib import Path

from ..contracts import acquisition as acq
from ..contracts import canonical
from ..contracts import evidence as ev
from ..contracts import plan as pl
from ..contracts import resourceversion as rv
from ..contracts import timeinterval as ti
from ..contracts.errors import ContractError
from ..contracts.sources import SOURCE_REGISTRY_VERSION, SourceRegistry
from ..engine import clocks, required_rule_versions
from . import bundle as B
from . import k8s_recording as K

RECORDING_VERSION = K.RECORDING_VERSION_V4
REPORT_VERSION = "ca-k8s-watch-conversion-report/0.1-provisional"
QUERIES = {"k8s.deployments": "deployments", "k8s.events": "events", "k8s.pods": "pods",
           "k8s.replicasets": "replicasets"}
MANDATORY = {"k8s.deployments": True, "k8s.events": False, "k8s.pods": True, "k8s.replicasets": True}
RESOURCE_TYPES = {"pods": "v1/pods", "replicasets": "apps/v1/replicasets", "deployments": "apps/v1/deployments",
                  "events": "v1/events"}
ENTITY = {"pods": "Pod", "replicasets": "ReplicaSet", "deployments": "Deployment", "events": "Event"}
LIMITS = {"max_window_ms": 3_600_000, "max_batches_per_acquisition": 1_000, "max_batch_deliveries": 10_000,
          "max_observations_per_batch": 200, "max_observations_total": 50_000, "max_batch_bytes": 1_048_576,
          "max_total_bytes": 100_000_000}
MAX_PARTS = 48
_MANIFEST_KEYS = {"contract_version", "recording_id", "data_classification", "provenance", "source_id", "cluster_id",
                  "namespace", "session_id", "rv_comparison", "clocks", "streams"}
_ENTRY_KEYS = {
    "list": {"seq", "segment", "type", "sent_ns", "first_page_ns", "last_page_ns", "outcome", "http_status", "error",
             "collection_resource_version", "pages", "restarts", "items", "withheld"},
    "watch_open": {"seq", "segment", "type", "sent_ns", "from_resource_version", "http_status", "error"},
    "event": {"seq", "segment", "type", "received_ns", "event", "resource_version", "object", "withheld"},
    "bookmark": {"seq", "segment", "type", "received_ns", "resource_version"},
    "probe": {"seq", "segment", "type", "sent_ns", "received_ns", "resource_version", "http_status", "error"},
    "disconnect": {"seq", "segment", "type", "at_ns", "code"},
    "end": {"seq", "segment", "type", "at_ns", "code", "http_status"},
}
END_CODES = ("expired", "denied", "unavailable", "timeout", "rate_limited", "invalid_line", "line_too_large",
             "rv_invalid", "rv_regression", "namespace_mismatch", "reconnects_exhausted", "relists_exhausted",
             "event_limit", "buffer_limit", "session_end", "signal", "list_failed", "list_truncated",
             "reader_failed", "reader_stalled")
_PART = re.compile(r"streams/(pods|replicasets|deployments|events|pod_logs|configmaps-[1-8])-[0-9]{4}\.json", re.ASCII)
# CA-P2-004g, recording 0.5: the 0.4 manifest plus ``pod_logs`` and a fifth stream, ``pod_logs``.
RECORDING_VERSION_V5 = K.RECORDING_VERSION_V5
# CA-P2-004g, recording 0.6: 0.5 plus the M12a-c completeness classification (app/completeness.py) and a
# predefined ``incident_window`` (offsets from the anchor, fixed before collection). The verified interval is
# computed from bases only and reported beside it; the plan window is not narrowed (see M12d in
# docs/phase2/ca-p2-004/ca-p2-004g-completeness.md).
RECORDING_VERSION_V6 = K.RECORDING_VERSION_V6
# Recording 0.7 (product-owner decision 2026-11-14, scoped to the CA-P2 synthetic rollout milestone): 0.6 with the
# ``k8s.events`` acquisition explicitly not collected, declared before collection. The manifest names it in
# ``not_collected`` with its reason; the stream is absent; the source registry and the run plan do not list the
# query (the registry ID says so); the report repeats it. Nothing is claimed about Events -- no coverage and no
# gap -- and the verified interval is computed over the acquisitions actually declared for the run. No mechanism
# in catalog 0.1 reads ``k8s_event``. Recordings 0.4-0.6 keep the Events acquisition and convert unchanged.
RECORDING_VERSION_V7 = K.RECORDING_VERSION_V7
# Recording 0.8 (CA-P2-007c R2, decisions D8 and D13): 0.7 plus declared projection ConfigMaps. The manifest adds a
# ``configmaps`` section -- the validated declaration, its digest and the declared object names -- and one stream
# ``configmaps-<n>`` per declared object (n: its 1-based position in ``objects``), with exactly the 0.4 entry
# types. Each event and list object is the collector's in-memory projection (``collector/configmaps.py``): metadata
# name, namespace, UID and resourceVersion, the declared numeric values, the invalid keys and a refusal code, and
# nothing else. Pod logs are sanitized under log template catalog 0.2, and the plan pins observation kinds 0.5
# (contract profile 5). See ``_configmap_acquisition`` for what a ``configmap_change`` needs. 0.4-0.7 are unchanged.
RECORDING_VERSION_V8 = K.RECORDING_VERSION_V8
LOG_VERSIONS = (RECORDING_VERSION_V5, RECORDING_VERSION_V6, RECORDING_VERSION_V7, RECORDING_VERSION_V8)
WINDOW_VERSIONS = (RECORDING_VERSION_V6, RECORDING_VERSION_V7, RECORDING_VERSION_V8)
NO_EVENTS_VERSIONS = (RECORDING_VERSION_V7, RECORDING_VERSION_V8)
EVENTS_EXCLUSION = {"query_id": "k8s.events",
                    "reason": "no_bookmarks_cannot_prove_quiet_periods; product-owner decision, CA-P2 synthetic rollout milestone only"}
CONFIGMAP_QUERY = "k8s.configmaps"
CONFIGMAP_RESOURCE_TYPE = "v1/configmaps"
CONFIGMAP_STREAM = re.compile(r"configmaps-[1-8]", re.ASCII)
# Why a ConfigMap acquisition has a gap (reported per acquisition; each makes its batch partial, so the engine treats
# it as a limiting gap and can never confirm a ConfigMap cause across it).
CONFIGMAP_GAP_REASONS = ("configmap_continuity_lost", "configmap_recreated", "configmap_value_invalid",
                         "configmap_history_incomplete", "configmap_projection_refused", "configmap_multiple_objects")


def run_queries(manifest):
    """The acquisitions declared for this recording: all four Kubernetes queries, except under 0.7 and 0.8 (no
    Events). ConfigMaps (0.8) and pod logs (0.5+) are separate acquisitions, derived separately."""
    if manifest.get("contract_version") in NO_EVENTS_VERSIONS:
        return {q: r for q, r in QUERIES.items() if q != "k8s.events"}
    return dict(QUERIES)
LOG_QUERY = "k8s.pods.log"
RUNTIME_DOMAIN = "k8s-container-runtime"
ENVELOPE = "CA1"
_CODE = re.compile(r"[a-z][a-z0-9_]{0,63}", re.ASCII)
NS_PER_MS = 1_000_000
MAX_NS = 32_503_680_000 * 10 ** 9  # year 3000: a bound, never a meaning
MAX_OFFSET_NS = 2 * 3600 * 10 ** 9  # a recording's times lie within two hours of its anchor
# R1 (CA-P2-005b E6): one physical collection session = one generated identity = one collector clock
# domain. The recording ID is user-supplied and may repeat; the session identity may not be derived
# from it. Replay reads the recorded identity and never generates one.
SESSION_ID = re.compile(r"cs-[0-9a-f]{16}", re.ASCII)
COLLECTOR_DOMAIN_PREFIX = "ca-collector-"


def _bad(detail):
    return K.RecordingError("recording_stream_invalid", detail)


def _ceil_ms(ns):
    return -(-ns // NS_PER_MS)


def _ns_text(epoch_ns):
    """UTC RFC 3339 with nine fraction digits (the observed lower bound, exactly)."""
    seconds, frac = divmod(epoch_ns, 1_000_000_000)
    return K._ms_text(seconds * 1000)[:-5] + f".{frac:09d}Z"


def _int(value, where, low=0, high=MAX_NS):
    if type(value) is not int or not low <= value <= high:
        raise _bad(f"{where} must be an integer in range")
    return value


# ------------------------------------------------------------------------------------- reading

def _manifest(manifest):
    version = manifest.get("contract_version") if isinstance(manifest, dict) else None
    v5 = version in LOG_VERSIONS
    keys = _MANIFEST_KEYS | ({"pod_logs"} if v5 else set()) | ({"incident_window"} if version in WINDOW_VERSIONS else set()) \
        | ({"not_collected"} if version in NO_EVENTS_VERSIONS else set()) \
        | ({"configmaps"} if version == RECORDING_VERSION_V8 else set())
    if not isinstance(manifest, dict) or set(manifest) != keys:
        raise K.RecordingError("recording_manifest_invalid", "the manifest must have exactly the documented fields")
    if manifest["data_classification"] != "synthetic":
        raise K.RecordingError("recording_classification_refused", "only synthetic recordings are accepted")
    if manifest["provenance"] != "collector" or manifest["rv_comparison"] != rv.RV_COMPARISON:
        raise K.RecordingError("recording_manifest_invalid", "a 0.4 recording comes from the collector under the F3 rule")
    for field in ("recording_id", "source_id", "cluster_id"):
        if not isinstance(manifest[field], str) or not K._ID.fullmatch(manifest[field]):
            raise K.RecordingError("recording_manifest_invalid", f"{field} must be a lowercase identifier")
    if not isinstance(manifest["session_id"], str) or not SESSION_ID.fullmatch(manifest["session_id"]):
        raise K.RecordingError("recording_manifest_invalid", "session_id must be a generated session identity")
    clocks_ = manifest["clocks"]
    if not isinstance(clocks_, dict) or set(clocks_) != {"collector", "api_server"}:
        raise K.RecordingError("recording_manifest_invalid", "clocks must name the collector and the API server")
    collector, server = clocks_["collector"], clocks_["api_server"]
    if not isinstance(collector, dict) or set(collector) != {"clock_domain_id", "anchor_wall", "max_drift_ms",
                                                              "step_detected"} \
            or not isinstance(server, dict) or set(server) != {"clock_domain_id"}:
        raise K.RecordingError("recording_manifest_invalid", "clock entries must have exactly the documented fields")
    for domain in (collector["clock_domain_id"], server["clock_domain_id"]):
        if not isinstance(domain, str) or not K._ID.fullmatch(domain):
            raise K.RecordingError("recording_manifest_invalid", "clock_domain_id must be an identifier")
    if collector["clock_domain_id"] != COLLECTOR_DOMAIN_PREFIX + manifest["session_id"]:
        raise K.RecordingError("recording_manifest_invalid", "the collector clock domain must be the session's own")
    if collector["clock_domain_id"] == server["clock_domain_id"] or type(collector["step_detected"]) is not bool:
        raise K.RecordingError("recording_manifest_invalid", "the collector and API-server clocks are separate domains")
    anchor = collector["anchor_wall"]
    try:
        parsed = ti.parse_rfc3339(anchor) if isinstance(anchor, str) else None
    except ti.TimeError:
        parsed = None
    if parsed is None or not anchor.endswith("Z") or parsed.text_precision_ns != 1:
        raise K.RecordingError("recording_manifest_invalid", "anchor_wall must be RFC 3339 UTC with nine fraction digits")
    _int(collector["max_drift_ms"], "clocks.collector.max_drift_ms", 0, 10 ** 12)
    streams = manifest["streams"]
    if version in NO_EVENTS_VERSIONS and manifest["not_collected"] != [EVENTS_EXCLUSION]:
        raise K.RecordingError("recording_manifest_invalid", "a 0.7 or 0.8 recording declares exactly the Events exclusion")
    objects = _configmap_manifest(manifest["configmaps"])[1] if version == RECORDING_VERSION_V8 else ()
    expected = sorted(list(run_queries(manifest).values()) + (["pod_logs"] if v5 else [])
                      + [f"configmaps-{n}" for n in range(1, len(objects) + 1)])
    if not isinstance(streams, list) or sorted(s.get("resource") if isinstance(s, dict) else None
                                               for s in streams) != expected:
        raise K.RecordingError("recording_manifest_invalid", "streams must list each resource once")
    if v5:
        _pod_log_manifest(manifest["pod_logs"], log_catalog(version))
    if version in WINDOW_VERSIONS:
        _incident_window(manifest["incident_window"])
    files = []
    for s in streams:
        if set(s) != {"resource", "parts"} or not isinstance(s["parts"], list) or not 1 <= len(s["parts"]) <= MAX_PARTS:
            raise K.RecordingError("recording_manifest_invalid", "a stream lists 1..48 parts")
        for part in s["parts"]:
            if not isinstance(part, dict) or set(part) != {"file", "sha256"} or not isinstance(part["file"], str) \
                    or not _PART.fullmatch(part["file"]) or not part["file"].startswith(f"streams/{s['resource']}-") \
                    or not isinstance(part["sha256"], str) or not K._HEX64.fullmatch(part["sha256"]):
                raise K.RecordingError("recording_path_refused", "a stream part needs streams/<resource>-<nnnn>.json")
            if part["file"] in files:
                raise K.RecordingError("recording_manifest_conflict", "a stream part is listed twice")
            files.append(part["file"])
    return files, parsed.epoch_ns


def log_catalog(version):
    """The log template catalog a recording version pins: 0.2 for recording 0.8, 0.1 for 0.5-0.7."""
    from ..collector import logline
    return logline.CATALOG_VERSION_V2 if version == RECORDING_VERSION_V8 else logline.CATALOG_VERSION


def _configmap_manifest(section):
    """The 0.8 ``configmaps`` section: (validated declaration, object names). Refuses anything else."""
    from ..collector import configmaps as CMD
    if not isinstance(section, dict) or set(section) != {"declaration", "declaration_digest", "objects"}:
        raise K.RecordingError("recording_manifest_invalid", "configmaps has exactly the documented fields")
    record = section["declaration"]
    if not isinstance(record, dict) or set(record) != {"version", "entries"} \
            or record["version"] != CMD.DECLARATION_VERSION:
        raise K.RecordingError("recording_manifest_invalid", "configmaps names another declaration version")
    try:
        declaration = CMD.check_declaration(record["entries"])
    except CMD.ConfigMapError as exc:
        raise K.RecordingError("recording_manifest_invalid", exc.code) from None
    if CMD.declaration_record(declaration) != record or section["declaration_digest"] != CMD.declaration_digest(declaration) \
            or section["objects"] != list(CMD.names(declaration)):
        raise K.RecordingError("recording_manifest_invalid", "the ConfigMap declaration, digest or objects disagree")
    return declaration, tuple(section["objects"])


def _pod_log_manifest(section, catalog_version=None):
    """The 0.5 ``pod_logs`` section: the pinned template catalog, the envelope and the declared limits."""
    from ..collector import limits as LIM
    from ..collector import logline
    catalog_version = catalog_version or logline.CATALOG_VERSION
    if not isinstance(section, dict) or set(section) != {"catalog", "envelope", "declared_limits", "runtime_clock"}:
        raise K.RecordingError("recording_manifest_invalid", "pod_logs has exactly the documented fields")
    if section["catalog"] != {"version": catalog_version, "digest": logline.catalog_digest(catalog_version)}:
        raise K.RecordingError("recording_manifest_invalid", "pod_logs names another template catalog")
    if section["envelope"] != ENVELOPE or section["runtime_clock"] != {"clock_domain_id": RUNTIME_DOMAIN}:
        raise K.RecordingError("recording_manifest_invalid", "pod_logs names another envelope or runtime clock")
    try:
        declared = LIM.check_declarations(section["declared_limits"])
    except LIM.LimitDeclarationError as exc:
        raise K.RecordingError("recording_manifest_invalid", str(exc)) from None
    if LIM.as_records(declared) != section["declared_limits"]:
        raise K.RecordingError("recording_manifest_invalid", "declared_limits must be sorted and unique")
    return declared


def _incident_window(window):
    """The predefined incident window: offsets in ms from the anchor, fixed before collection."""
    if not isinstance(window, dict) or set(window) != {"start_offset_ms", "end_offset_ms"}:
        raise K.RecordingError("recording_manifest_invalid", "incident_window has exactly start_offset_ms and end_offset_ms")
    start, end = window["start_offset_ms"], window["end_offset_ms"]
    if type(start) is not int or type(end) is not int or not 0 <= start < end <= MAX_OFFSET_NS // NS_PER_MS:
        raise K.RecordingError("recording_manifest_invalid", "incident_window is a non-empty interval after the anchor")
    return start, end


def _check_layout(root, files):
    """The directory holds exactly the manifest and the listed parts: no links, nothing else."""
    try:
        B._check_node(root, directory=True)
        expected = {K.MANIFEST, "streams"}
        with os.scandir(root) as it:
            for item in it:
                if item.is_symlink() or item.name not in expected:
                    raise K.RecordingError("recording_unexpected_entry", item.name)
        B._check_node(root / "streams", directory=True)
        names = {f.split("/", 1)[1] for f in files}
        with os.scandir(root / "streams") as it:
            for n, item in enumerate(it):
                if n > 4 * MAX_PARTS or item.is_symlink() or item.name not in names:
                    raise K.RecordingError("recording_unexpected_entry", item.name)
        for rel in files:
            if B._check_node(root / rel, directory=False).st_size > K.MAX_RESPONSE_BYTES:
                raise K.RecordingError("recording_file_too_large", Path(rel).name)
    except B.BundleError as exc:
        raise K.RecordingError(exc.code.replace("bundle_", "recording_"), str(exc)) from None


def _entries(root, stream, catalog_version=None):
    entries = []
    for n, part in enumerate(stream["parts"], 1):
        try:
            data = B._read(root / part["file"], K.MAX_RESPONSE_BYTES, part["sha256"])
            doc = canonical.loads(data, canonical.Limits(max_bytes=K.MAX_RESPONSE_BYTES))
        except B.BundleError as exc:
            raise K.RecordingError(exc.code.replace("bundle_", "recording_"), Path(part["file"]).name) from None
        except ContractError:
            raise K.RecordingError("recording_json_invalid", Path(part["file"]).name) from None
        if not isinstance(doc, dict) or set(doc) != {"resource", "part", "entries"} or doc["resource"] != stream["resource"] \
                or doc["part"] != n or not isinstance(doc["entries"], list):
            raise _bad("a stream part must name its resource and number")
        entries += doc["entries"]
    if stream["resource"] == "pod_logs":
        from . import pod_logs as PL
        try:
            PL.check_entries(entries, catalog_version)
        except PL.LogEntryError as exc:
            raise _bad(f"pod_logs: {exc}") from None
        return entries
    for i, entry in enumerate(entries, 1):
        if not isinstance(entry, dict) or entry.get("type") not in _ENTRY_KEYS or set(entry) != _ENTRY_KEYS[entry["type"]]:
            raise _bad("an entry has an unknown type or fields")
        if entry["seq"] != i:
            raise _bad("entries are numbered 1, 2, ... in order")
        _int(entry["segment"], "segment", 1, 10_000)
    return entries


def _absolute(entries, anchor_ns):
    """Entries with every ``*_ns`` offset turned into absolute collector-clock nanoseconds."""
    out = []
    for entry in entries:
        entry = dict(entry)
        for key, value in entry.items():
            if key.endswith("_ns") and value is not None:
                entry[key] = anchor_ns + _int(value, key, 0, MAX_OFFSET_NS)
        out.append(entry)
    return out


# ---------------------------------------------------------------------------------- deriving

class _Segment:
    def __init__(self, number, listing):
        self.number, self.listing = number, listing
        self.delivered = []        # (rv, entry) of events and bookmarks, in delivery order
        self.events = []           # event entries
        self.probes = []           # 200 probes with a resourceVersion
        self.order = []            # event and disconnect entries, in stream order (recording 0.8 ConfigMaps)
        self.end = None
        self.disconnects = 0
        self.bound = None


def _segments(entries, resource, namespace, configmap=None):
    """Validate the stream's structure and causality; return its segments in order. ``configmap``: (object name,
    declared data keys) of a recording 0.8 ``configmaps-<n>`` stream."""
    segments, current, last_delivered, last_receipt = [], None, None, None
    for e in entries:
        kind = e["type"]
        if kind == "list":
            if current is not None and current.end is None:
                raise _bad("a new segment starts only after the previous one ended")
            if e["segment"] != len(segments) + 1:
                raise _bad("segments are numbered 1, 2, ... in order")
            for f in ("sent_ns", "first_page_ns", "last_page_ns"):
                if e[f] is not None:
                    _int(e[f], f)
            if e["outcome"] not in K.V3_OUTCOMES or not isinstance(e["items"], list):
                raise _bad("a list entry has an outcome and items")
            _int(e["pages"], "pages", 0, 100_000)
            _int(e["restarts"], "restarts", 0, 100)
            _int(e["withheld"], "withheld", 0, 10 ** 9)
            collected = e["outcome"] in ("consistent", "truncated")
            if collected:
                if None in (e["sent_ns"], e["first_page_ns"], e["last_page_ns"]) or e["http_status"] != 200 \
                        or not e["sent_ns"] <= e["first_page_ns"] <= e["last_page_ns"]:
                    raise _bad("a collected list has ordered send and receipt times")
                try:
                    rv.check(e["collection_resource_version"])
                except rv.ResourceVersionError as exc:
                    raise _bad(f"list resourceVersion: {exc.code}") from None
                if configmap is not None and len(e["items"]) > 1:
                    raise _bad("a field-selected ConfigMap list holds at most one object")
                for item in e["items"]:
                    _object(item, resource, namespace, configmap)
            elif e["items"] or e["collection_resource_version"] is not None:
                raise _bad("a failed list has no items or resourceVersion")
            current = _Segment(e["segment"], e)
            segments.append(current)
            last_delivered = e["collection_resource_version"] if collected else None
            last_receipt = e["last_page_ns"]
            if not collected:
                current.end = {"code": "list_failed", "at_ns": e["last_page_ns"]}
            continue
        if current is None or e["segment"] != current.number:
            raise _bad("every entry belongs to the current segment")
        if kind == "probe":
            _int(e["sent_ns"], "probe.sent_ns")
            _int(e["received_ns"], "probe.received_ns")
            if e["received_ns"] < e["sent_ns"]:
                raise _bad("a probe is received after it is sent")
            if e["http_status"] == 200 and e["resource_version"] is not None:
                try:
                    rv.check(e["resource_version"])
                except rv.ResourceVersionError as exc:
                    raise _bad(f"probe resourceVersion: {exc.code}") from None
                if current.listing["collection_resource_version"] is not None:
                    current.probes.append(e)
            elif e["resource_version"] is not None:
                raise _bad("a failed probe has no resourceVersion")
            continue
        if current.end is not None:
            raise _bad("nothing but probes follows the end of a segment")
        if kind == "watch_open":
            _int(e["sent_ns"], "watch_open.sent_ns")
            if e["from_resource_version"] != last_delivered:
                raise _bad("a watch starts or resumes exactly from the last delivered resourceVersion")
        elif kind in ("event", "bookmark"):
            received = _int(e["received_ns"], f"{kind}.received_ns")
            if last_receipt is not None and received < last_receipt:
                raise _bad("watch entries are received in order")
            last_receipt = received
            try:
                value = rv.check(e["resource_version"])
            except rv.ResourceVersionError as exc:
                raise _bad(f"{kind} resourceVersion: {exc.code}") from None
            order = rv.compare(value, last_delivered)
            if order < 0 or (order == 0 and kind == "event"):
                raise _bad("watch resourceVersions never go back, and events never repeat one")
            last_delivered = value
            current.delivered.append((value, e))
            if kind == "event":
                if e["event"] not in ("ADDED", "MODIFIED", "DELETED"):
                    raise _bad("an event is ADDED, MODIFIED or DELETED")
                if e["object"] is None:
                    if not isinstance(e["withheld"], str) or not _CODE.fullmatch(e["withheld"]):
                        raise _bad("a withheld event names a code")
                else:
                    if e["withheld"] is not None:
                        raise _bad("a kept event is not withheld")
                    meta = _object(e["object"], resource, namespace, configmap)
                    if meta.get("resourceVersion") != value:
                        raise _bad("an event object carries its entry's resourceVersion")
                current.events.append(e)
                current.order.append(e)
        elif kind == "disconnect":
            _int(e["at_ns"], "disconnect.at_ns")
            if not isinstance(e["code"], str) or not _CODE.fullmatch(e["code"]):
                raise _bad("a disconnect names a code")
            current.disconnects += 1
            current.order.append(e)
        elif kind == "end":
            _int(e["at_ns"], "end.at_ns")
            if e["code"] not in END_CODES:
                raise _bad("an end has a known code")
            current.end = e
    if current is not None and current.end is None:
        raise _bad("the last segment has an end")
    return segments


def _object(item, resource, namespace, configmap=None):
    if configmap is not None:
        return _configmap_object(item, namespace, *configmap)
    if not isinstance(item, dict) or not isinstance(item.get("metadata"), dict):
        raise _bad("an object has metadata")
    K._refuse_secrets(item)
    meta = item["metadata"]
    if meta.get("namespace") != namespace:
        raise K.RecordingError("recording_namespace_mismatch", "a recorded object is outside the recording's namespace")
    if item.get("kind", ENTITY[resource]) != ENTITY[resource]:
        raise _bad("an object is of its stream's kind")
    return meta


def _configmap_object(item, namespace, name, keys):
    """A recorded ConfigMap object must be exactly what ``configmaps.project`` can produce for this declared object."""
    from ..collector import configmaps as CMD
    if not isinstance(item, dict) or set(item) != {"metadata", "values", "invalid", "refused"}:
        raise _bad("a ConfigMap object is a projection: metadata, values, invalid and refused only")
    meta = item["metadata"]
    if not isinstance(meta, dict) or not set(meta) <= {"name", "namespace", "uid", "resourceVersion"} \
            or not all(isinstance(v, str) and 0 < len(v) <= 253 for v in meta.values()):
        raise _bad("a ConfigMap projection has bounded metadata text only")
    refused, values, invalid = item["refused"], item["values"], item["invalid"]
    if refused is not None:
        if refused not in CMD.REFUSALS or values != {} or invalid != []:
            raise _bad("a refused ConfigMap projection carries a known code and no values")
        return meta
    if set(meta) != {"name", "namespace", "uid", "resourceVersion"}:
        raise _bad("a kept ConfigMap projection has its full metadata")
    if meta["namespace"] != namespace:
        raise K.RecordingError("recording_namespace_mismatch", "a recorded object is outside the recording's namespace")
    if meta["name"] != name:
        raise _bad("a ConfigMap stream holds its declared object only")
    if not isinstance(values, dict) or sorted(values) != sorted(keys) \
            or not all(v is None or (isinstance(v, str) and CMD.VALUE.fullmatch(v)) for v in values.values()):
        raise _bad("a ConfigMap projection holds each declared key once, a canonical integer or null")
    if invalid != sorted(k for k, v in values.items() if v is None):
        raise _bad("a ConfigMap projection lists exactly its invalid keys")
    return meta


def _proof(segment):
    """(latest proven probe, proving resourceVersion) of a collected segment, or (None, None)."""
    start_ns = segment.listing["first_page_ns"]
    start_rv = segment.listing["collection_resource_version"]
    best = None
    for probe in segment.probes:
        p = probe["resource_version"]
        if rv.compare(p, start_rv) < 0 or probe["sent_ns"] // NS_PER_MS <= _ceil_ms(start_ns):
            continue
        proving = next((value for value, _ in segment.delivered if rv.at_least(value, p)), None)
        if proving is not None and (best is None or probe["sent_ns"] > best[0]["sent_ns"]):
            best = (probe, proving)
    return best if best else (None, None)


def _lower_bound(segment, event_rv):
    """Send time of the latest consistent read of the segment with a resourceVersion below the event's."""
    lower = segment.listing["sent_ns"]
    for probe in segment.probes:
        if rv.compare(probe["resource_version"], event_rv) < 0 and probe["sent_ns"] > lower:
            lower = probe["sent_ns"]
    return lower


# ------------------------------------------------------------------------------- observations

def _observed(lower_ns, upper_ns, domain):
    width = upper_ns - lower_ns
    if not 1 <= width <= ti.MAX_PRECISION_NS:
        raise _bad("an observed bracket must be 1 ns to one day wide")
    return {"timestamp_kind": ev.OBSERVED_TIME, "raw": _ns_text(lower_ns), "clock_domain_id": domain,
            "declared_precision_ns": width}


class _State:
    """What the whole recording says about ReplicaSets and Deployment revisions (deterministic)."""

    def __init__(self, ctx):
        self.ctx = ctx
        self.replicasets = {}      # deployment uid -> {revision: rs}
        self.revisions = {}        # deployment uid -> last known revision
        self.seen = set()          # (uid, resourceVersion) already turned into evidence

    def learn_replicaset(self, item):
        try:
            _, by_deployment, _ = K._replicasets([item], self.ctx)
        except (K._ItemInvalid, K.RecordingError):
            return
        for uid, sets in by_deployment.items():
            for rs in sets:
                self.replicasets.setdefault(uid, {})[rs["revision"]] = rs


def _revision(item):
    meta = item.get("metadata") or {}
    value = (meta.get("annotations") or {}).get(K.REVISION_ANNOTATION)
    return int(value) if isinstance(value, str) and K._DIGITS.fullmatch(value) else None


def _convert_object(resource, item, state, change=True):
    """Observations of one object; raises K._ItemInvalid when it cannot.

    A Deployment *change* is a rollout only when its revision rises above the last known one; other
    Deployment changes (status or spec updates) are not converted and are counted. In a list state
    (``change=False``) a Deployment yields its rollout as in CA-P2-004e, unless that revision was
    already known (a relist), which is counted ``already_observed``."""
    ctx = state.ctx
    if resource == "pods":
        observations, out_of_scope = K._pods([item], ctx)
        if out_of_scope:
            raise K._ItemInvalid("out_of_scope")
        return observations
    if resource == "replicasets":
        observations, _, out_of_scope = K._replicasets([item], ctx)
        if out_of_scope:
            raise K._ItemInvalid("out_of_scope")
        return observations
    if resource == "events":
        return K._event_observations([item], ctx)
    uid = K.valid_uid(item.get("metadata"))
    revision = _revision(item)
    if revision is None:
        raise K._ItemInvalid("revision_missing")
    if uid is None:
        # G13-F6: an object without a valid identity never reads or updates revision tracking (a shared or
        # colliding key could otherwise call it already observed); the item check refuses it with its own code.
        K._deployments([item], {}, ctx)
        raise K._ItemInvalid("uid_invalid")
    previous = state.revisions.get(uid)
    state.revisions[uid] = max(revision, previous or 0)
    if previous is not None and revision <= previous:
        raise K._ItemInvalid("no_new_revision" if change else "already_observed")
    sets = [rs for _, rs in sorted(state.replicasets.get(uid, {}).items())]
    observations, notes = K._deployments([item], {uid: sets}, ctx)
    if not observations:
        raise K._ItemInvalid("no_previous_revision" if notes.get("no_previous_revision") else "rollout_unknown")
    return observations


def _change_observations(resource, event, observed, state):
    """(observations, None) or ([], reason) for one watch event entry."""
    if event["object"] is None:
        return [], event["withheld"]
    item = event["object"]
    meta = item["metadata"]
    uid = K.valid_uid(meta)
    key = (uid, event["resource_version"]) if uid is not None else None   # G13-F6: no key without an identity
    if key is not None and key in state.seen:
        return [], None  # already evidence (a relist met a version the watch delivered)
    if event["event"] == "DELETED":
        name = meta.get("name")
        if not isinstance(name, str) or uid is None:
            return [], "deleted_object_invalid"
        state.seen.add(key)
        return [K._observation("k8s_object_deleted", f"k8s:deleted/{state.ctx['namespace']}/{ENTITY[resource].lower()}/"
                               f"{name}@{event['resource_version']}", uid, event["resource_version"], ENTITY[resource],
                               state.ctx["namespace"], name, [{**observed, "timestamp_kind": "event"}, observed],
                               {"object_kind": ENTITY[resource]})], None
    if resource == "replicasets":
        state.learn_replicaset(item)
    try:
        observations = _convert_object(resource, item, state)
    except K._ItemInvalid as exc:
        return [], exc.code
    for observation in observations:
        observation["times"].append(observed)
    if key is not None:   # a converted object always has a valid identity; never a key without one
        state.seen.add(key)
    return observations, None


# ------------------------------------------------------------------------------------- convert

def convert(root, manifest, manifest_sha, rule_profile=1, _incident_window_ms=None):
    """``rule_profile``: 1 (the default; timeline rules 0.1, ``event`` ordering) or 2 (CA-P2-005b,
    timeline rules 0.2, ``observed``-first ordering). Chosen explicitly; never inferred.

    Recording 0.6 (M12d): when ``_window_decision`` allows it, the conversion is derived a second time with the
    plan window set to the incident window declared before collection (``_incident_window_ms``, internal)."""
    if rule_profile not in (1, 2, 3, 4):
        raise K.RecordingError("recording_rules_unsupported", "rule profile must be 1, 2, 3 or 4")
    if rule_profile == 4 and manifest.get("contract_version") != RECORDING_VERSION_V8:
        # D14: rule profile 4 needs contract profile 5, which only recording 0.8 produces.
        raise K.RecordingError("recording_rules_unsupported", "rule profile 4 needs recording 0.8")
    files, anchor_ns = _manifest(manifest)
    _check_layout(root, files)
    v5 = manifest["contract_version"] in LOG_VERSIONS
    v6 = manifest["contract_version"] in WINDOW_VERSIONS
    v7 = manifest["contract_version"] in NO_EVENTS_VERSIONS
    v8 = manifest["contract_version"] == RECORDING_VERSION_V8
    queries_run = run_queries(manifest)
    kinds = ev.KIND_REGISTRY_VERSION_V5 if v8 else ev.KIND_REGISTRY_VERSION_V4 if v5 else ev.KIND_REGISTRY_VERSION_V3
    declaration, objects = _configmap_manifest(manifest["configmaps"]) if v8 else ((), ())
    catalog_version = log_catalog(manifest["contract_version"])
    collector, server = manifest["clocks"]["collector"], manifest["clocks"]["api_server"]
    domain, server_domain = collector["clock_domain_id"], server["clock_domain_id"]
    ctx = {"namespace": manifest["namespace"], "source_id": manifest["source_id"], "clock": server_domain,
           "rv_pattern": re.compile(r"[1-9][0-9]{0,127}", re.ASCII)}
    if not isinstance(ctx["namespace"], str):
        raise K.RecordingError("recording_manifest_invalid", "namespace must be a string")
    if v5:
        ctx["declared_limits"] = _pod_log_manifest(manifest["pod_logs"], catalog_version)
    ctx["catalog_version"] = catalog_version
    ctx["v6"] = v6
    log_entries = None
    streams = {}
    configmap_streams = {f"configmaps-{n}": name for n, name in enumerate(objects, 1)}
    for s in manifest["streams"]:
        entries = _absolute(_entries(root, s, catalog_version), anchor_ns)
        if s["resource"] == "pod_logs":
            log_entries = entries
        elif s["resource"] in configmap_streams:
            name = configmap_streams[s["resource"]]
            keys = sorted(d for c, d, _ in declaration if c == name)
            streams[s["resource"]] = _segments(entries, s["resource"], ctx["namespace"], (name, keys))
        else:
            streams[s["resource"]] = _segments(entries, s["resource"], ctx["namespace"])

    times = [t for segs in streams.values() for s in segs for t in
             [s.listing["sent_ns"], s.listing["last_page_ns"], s.end.get("at_ns")]
             + [e["received_ns"] for e in s.events] + [p["received_ns"] for p in s.probes] if t is not None]
    for e in log_entries or []:
        times += [e[k] for k in ("sent_ns", "received_ns", "at_ns") if k in e]
    if not times:
        raise K.RecordingError("recording_manifest_invalid", "a recording has at least one timed entry")
    window = (min(times) // NS_PER_MS, _ceil_ms(max(times)) + 1)
    if window[1] - window[0] > LIMITS["max_window_ms"]:
        raise K.RecordingError("recording_manifest_invalid", "a recording spans at most one hour")
    if _incident_window_ms is not None:
        window = tuple(_incident_window_ms)

    recording_id = manifest["recording_id"]
    try:
        clock_records = [
            ti.clock_domain(domain, ti.UNKNOWN, continuity=ti.STEP_DECLARED if collector["step_detected"]
                            else ti.CONTINUOUS).to_record(),
            ti.clock_domain(server_domain, ti.UNKNOWN).to_record()]
        domains, queries = [domain, server_domain], sorted(queries_run)
        if v5:  # the container runtime's own timestamps: a separate domain, declared unknown, never ordered
            clock_records.append(ti.clock_domain(RUNTIME_DOMAIN, ti.UNKNOWN).to_record())
            domains.append(RUNTIME_DOMAIN)
            queries = sorted(queries + [LOG_QUERY])
        if v8:
            queries = sorted(queries + [CONFIGMAP_QUERY])
        clock_records.sort(key=lambda c: c["clock_domain_id"])
        registry_record = {"contract_version": SOURCE_REGISTRY_VERSION,
                           "registry_id": f"{recording_id}-src-noevents" if v7 else f"{recording_id}-sources",
                           "sources": [{"source_id": ctx["source_id"], "source_kind": "kubernetes_api",
                                        "cluster_id": manifest["cluster_id"], "namespace": ctx["namespace"],
                                        "clock_domain_ids": sorted(domains), "query_ids": queries}]}
        registry = SourceRegistry.from_record(registry_record)
        clocks.declare(registry, clock_records)
    except (ContractError, clocks.ClockDeclarationError) as exc:
        raise K.RecordingError("recording_manifest_invalid", getattr(exc, "code", "clock_invalid")) from None
    plan_record = {"contract_version": pl.RUN_PLAN_VERSION, "plan_id": recording_id, "registry_id": registry.registry_id,
                   "registry_digest": registry.digest,
                   "window": {"start": K._ms_text(window[0]), "end": K._ms_text(window[1])},
                   "expected_acquisitions": [{"source_id": ctx["source_id"], "query_id": q,
                                              "mandatory": MANDATORY.get(q, True)} for q in queries],
                   "contract_versions": pl.required_contract_versions(kinds),
                   "rule_versions": required_rule_versions(rule_profile), "synthesis_mode": "disabled", "limits": dict(LIMITS)}
    try:
        plan = pl.RunPlan.from_record(plan_record, registry)
    except ContractError as exc:
        raise K.RecordingError("recording_manifest_invalid", exc.code) from None

    state = _State(ctx)
    for segment in streams["replicasets"]:  # rollouts need ReplicaSet templates, which never change
        for item in segment.listing["items"]:
            state.learn_replicaset(item)
        for event in segment.events:
            if event["object"] is not None and event["event"] != "DELETED":
                state.learn_replicaset(event["object"])

    acquisitions, batches = [], []
    for query in sorted(queries_run):
        resource = queries_run[query]
        entry, records = _acquisition(plan, ctx, domain, manifest["session_id"], query, resource,
                                      streams[resource], state)
        for record in records:
            observations = record["observations"]
            for observation in observations:  # the evidence contract, before anything is written
                ev.observe(observation, source_id=ctx["source_id"], registry=registry,
                           delivery={"query_id": query, "batch_id": "check", "attempt": 1},
                           kind_registry_version=kinds)
        acquisitions.append(entry)
        batches += records
    log_report = None
    if v5:
        entry, records, log_report = _log_acquisition(plan, ctx, domain, manifest["session_id"], streams["pods"],
                                                      log_entries, window)
        for record in records:
            for observation in record["observations"]:
                ev.observe(observation, source_id=ctx["source_id"], registry=registry,
                           delivery={"query_id": LOG_QUERY, "batch_id": "check", "attempt": 1},
                           kind_registry_version=kinds)
        acquisitions.append(entry)
        batches += records
    configmap_report = None
    if v8:
        entry, records = _configmap_acquisition(plan, ctx, domain, manifest["session_id"], configmap_streams,
                                                {s: streams[s] for s in configmap_streams}, declaration)
        for record in records:
            for observation in record["observations"]:
                ev.observe(observation, source_id=ctx["source_id"], registry=registry,
                           delivery={"query_id": CONFIGMAP_QUERY, "batch_id": "check", "attempt": 1},
                           kind_registry_version=kinds)
        acquisitions.append(entry)
        batches += records
        configmap_report = {"declaration_digest": manifest["configmaps"]["declaration_digest"],
                            "objects": list(objects), "changes": entry["changes"], "gaps": entry["gaps"],
                            "note": ("A configmap_change is derived only from two consecutive states of one ConfigMap UID "
                                     "in one continuous watch segment, each with a valid declared value, that differ; "
                                     "its observed bracket runs from the send time of the latest consistent read below "
                                     "its resourceVersion to its receipt. A relist, a re-creation, an invalid or refused "
                                     "value, or a state without known history is a gap, never a change. resourceVersions "
                                     "are compared for order only; no arithmetic. No actor is recorded.")}
    for record in batches:
        try:
            acq.decode_batch(record, plan, registry)
        except ContractError as exc:
            raise K.RecordingError("recording_conversion_invalid", exc.code) from None
    verified = sum(a["verified_coverage_ms"] for a in acquisitions)
    report = {"contract_version": REPORT_VERSION, "recording_id": recording_id, "recording_sha256": manifest_sha,
              "recording_version": manifest["contract_version"], "kind_registry_version": kinds,
              "bundle_id": recording_id, "source_id": ctx["source_id"], "cluster_id": manifest["cluster_id"],
              "namespace": ctx["namespace"], "plan_digest": plan.digest, "session_id": manifest["session_id"],
              "collector_clock": {"clock_domain_id": domain, "step_detected": collector["step_detected"],
                                  "max_drift_ms": collector["max_drift_ms"]},
              "api_server_clock": "unknown", "rv_comparison": rv.RV_COMPARISON, "verified_coverage_ms": verified,
              "rule_profile": rule_profile,
              "acquisitions": acquisitions,
              "note": ("Coverage is verified only between the receipt of a consistent list and the send time of a "
                       "consistent-read probe that the watch later reached; bookmarks, events or an open connection "
                       "alone cover nothing. Withheld or unconverted changes make a segment partial "
                       "(changes_withheld). Every other period is a gap.")}
    if log_report is not None:
        report["pod_logs"] = log_report
    if configmap_report is not None:
        report["configmaps"] = configmap_report
    if v7:
        report["not_collected"] = [dict(EVENTS_EXCLUSION, statement="Kubernetes Events: Not collected")]
    if v6:
        report["intervals"] = _intervals(manifest, anchor_ns, batches, plan)
        decision = _window_decision(report["intervals"], batches, domain)
        report["intervals"].update(decision)
        if decision["narrowed"] and _incident_window_ms is None:
            again = convert(root, manifest, manifest_sha, rule_profile,
                            _incident_window_ms=tuple(report["intervals"]["requested_incident_window_ms"]))
            # The second derivation keeps the first one's measurement: V and the decision come from the
            # full-span derivation, where every proof is visible whole.
            plan_window = again.plan_record["window"]
            again.report["intervals"] = dict(report["intervals"])
            again.report["intervals"]["plan_window_ms"] = [pl.exact_ms(plan_window["start"], "start"),
                                                           pl.exact_ms(plan_window["end"], "end")]
            canonical.canonical_bytes(again.report)
            return again
        if _incident_window_ms is not None and not decision["narrowed"]:
            raise K.RecordingError("recording_conversion_invalid", "the narrowed derivation disagrees with the decision")
    canonical.canonical_bytes(report)
    return K.Conversion(recording_id, registry_record, plan_record, tuple(clock_records), tuple(batches), report)


def _acquisition(plan, ctx, domain, session_id, query, resource, segments, state):
    if ctx.get("v6"):
        return _acquisition_v6(plan, ctx, domain, session_id, query, resource, segments, state)
    stem = query.replace("k8s.", "")
    entry = {"query_id": query, "resource": resource, "segments": [], "verified_coverage_ms": 0,
             "observations": 0, "withheld": {}, "unconverted": {}, "outcomes": []}
    plans = []   # (outcome, reason, coverage_ms, observations, basis, cursor_after, truncated)
    first = segments[0] if segments else None
    if first is None or first.listing["outcome"] not in ("consistent", "truncated"):
        code = first.listing["outcome"] if first else "invalid"
        outcome, reason = K._V3_FAILURES.get(code, (acq.FAILED, "source_unavailable"))
        records = _records(plan, ctx, query, stem, [(outcome, reason, None, [], None, None, False)])
        entry["outcomes"] = [outcome]
        entry["segments"].append({"segment": 1, "list": code, "proven": False})
        return entry, records

    for segment in segments:
        listing = segment.listing
        info = {"segment": segment.number, "list": listing["outcome"], "reconnects": segment.disconnects,
                "end": segment.end["code"], "proven": False, "probes": len(segment.probes)}
        entry["segments"].append(info)
        if listing["outcome"] not in ("consistent", "truncated"):
            continue  # a failed relist: the rest of the window is a gap
        start_rv = listing["collection_resource_version"]
        # The list state: a state at an unplaced moment, never coverage of changes.
        baseline, withheld = [], listing["withheld"]
        for item in listing["items"]:
            meta = item["metadata"]
            uid = K.valid_uid(meta)
            key = (uid, meta.get("resourceVersion")) if uid is not None else None   # G13-F6
            if key is not None and key in state.seen:
                continue
            try:
                baseline += _convert_object(resource, item, state, change=False)
                if key is not None:
                    state.seen.add(key)
            except K._ItemInvalid as exc:
                entry["unconverted"][exc.code] = entry["unconverted"].get(exc.code, 0) + 1
        if withheld:
            entry["withheld"]["list"] = entry["withheld"].get("list", 0) + withheld
        plans.append((acq.PARTIAL, "page_limit" if listing["outcome"] == "truncated" else "continuity_lost",
                      (listing["sent_ns"] // NS_PER_MS, _ceil_ms(listing["first_page_ns"]) + 1), baseline, None,
                      None, listing["outcome"] == "truncated"))
        if listing["outcome"] == "truncated":
            continue  # an incomplete starting state cannot anchor continuity

        probe, proving = _proof(segment)
        proven, tail, missing = [], [], 0
        for event in segment.events:
            lower = _lower_bound(segment, event["resource_version"])
            observed = _observed(lower, event["received_ns"], domain)
            observations, reason = _change_observations(resource, event, observed, state)
            in_proof = proving is not None and rv.compare(event["resource_version"], proving) <= 0
            if reason:
                bucket = entry["withheld"] if event["object"] is None else entry["unconverted"]
                bucket[reason] = bucket.get(reason, 0) + 1
                if in_proof:
                    missing += 1
            (proven if in_proof else tail).extend(observations)
        last_ns = max([segment.end["at_ns"]] + [e["received_ns"] for e in segment.events])
        if probe is not None:
            start_ms, end_ms = _ceil_ms(listing["first_page_ns"]), probe["sent_ns"] // NS_PER_MS
            coverage = (start_ms, end_ms)
            if missing:
                plans.append((acq.PARTIAL, "changes_withheld", coverage, proven, None, None, False))
            else:
                basis = {"kind": acq.WATCH_CONTINUITY, "resource_type": RESOURCE_TYPES[resource],
                         "session_id": session_id, "clock_domain_id": domain, "rv_comparison": rv.RV_COMPARISON,
                         "start_anchor": {"kind": "list_first_page_received", "at": K._ms_text(start_ms),
                                          "resource_version": start_rv},
                         "end_anchor": {"kind": "probe_sent", "at": K._ms_text(end_ms),
                                        "resource_version": probe["resource_version"],
                                        "proven_by_resource_version": proving}}
                plans.append((acq.COMPLETE, None, coverage, proven, basis, f"rv:{proving}", False))
                info["proven"] = True
                entry["verified_coverage_ms"] += end_ms - start_ms
            tail_start = end_ms
        else:
            tail_start = _ceil_ms(listing["first_page_ns"])
        limited = segment.end["code"] in ("event_limit", "buffer_limit")
        if tail or limited or probe is None:
            reason = "event_limit" if limited else "continuity_unproven"
            tail_end = max(_ceil_ms(last_ns) + 1, tail_start + 1)
            plans.append((acq.PARTIAL, reason, (tail_start, tail_end), tail, None, None, limited))
    records = _records(plan, ctx, query, stem, plans)
    entry["outcomes"] = sorted({r["outcome"] for r in records})
    entry["observations"] = sum(len(r["observations"]) for r in records)
    return entry, records


RELEVANT_KINDS = ("deployment_rollout", "configmap_change", "k8s_object_deleted", "alert_firing")


def _bracket_ms(observation, domain):
    """The observation's ``observed`` bracket on the session clock as inclusive ms, or None."""
    for t in observation["times"]:
        if t["timestamp_kind"] == ev.OBSERVED_TIME and t["clock_domain_id"] == domain:
            stamp = ti.source_timestamp(t["raw"], timestamp_kind=t["timestamp_kind"], clock_domain_id=domain,
                                        declared_precision_ns=t["declared_precision_ns"])
            return stamp.local_lower_ms, stamp.local_upper_ms
    return None


def _window_decision(intervals, batches, domain):
    """M12d: may the plan window be the incident window declared before collection? Only when all hold:
    1. a common verified interval exists, computed from the batches' proofs (basis anchors) alone, and it
       contains the whole incident window;
    2. every batch of every acquisition is clean (complete or empty): no partial tail, no unproven segment;
    3. causal-scope safeguard: every causally relevant observation that carries an ``observed`` bracket -- a
       change (rollout, ConfigMap change, deletion), an alert, or a symptom log line -- has that bracket
       entirely inside the incident window. A cause, a symptom or a contradiction outside the window therefore
       keeps the full-span window (and its gaps): it is never narrowed away, and evidence outside the window
       can never resolve it.
    Nothing is ever dropped: when the window is narrowed, every observation stays in its batch and in front of
    the engine. Returns the decision and every reason it was refused."""
    from ..engine.mechanisms import SYMPTOM_BY_CONFIG_KEY
    requested, verified = intervals["requested_incident_window_ms"], intervals["verified_interval_ms"]
    reasons, outside = [], []
    if verified is None:
        reasons.append("no_common_verified_interval")
    elif not (verified[0] <= requested[0] and requested[1] <= verified[1]):
        reasons.append("incident_window_not_inside_verified_interval")
    if intervals["acquisitions_with_unclean_batches"]:
        reasons.append("unclean_batches")
    symptoms = set(SYMPTOM_BY_CONFIG_KEY.values())
    for b in batches:
        for o in b["observations"]:
            relevant = o["observation_kind"] in RELEVANT_KINDS or (
                o["observation_kind"] == "log_line" and o["attributes"].get("template") in symptoms)
            bracket = _bracket_ms(o, domain) if relevant else None
            if bracket is not None and not (requested[0] <= bracket[0] and bracket[1] < requested[1]):
                outside.append({"source_ref": o["source_ref"], "observation_kind": o["observation_kind"],
                                "bracket_ms": list(bracket), "query_id": b["query_id"]})
    if outside:
        reasons.append("relevant_evidence_outside_incident_window")
    outside.sort(key=lambda d: (d["bracket_ms"], d["source_ref"]))
    return {"narrowed": not reasons, "narrowing_refused": reasons,
            "relevant_outside_count": len(outside), "relevant_outside": outside[:50]}


def _intervals(manifest, anchor_ns, batches, plan):
    """Recording 0.6 (M12d, measurement only): the predefined incident window beside the jointly verified
    interval, computed solely from complete and empty batches (their bases). The plan window is not changed:
    under batch 0.3 a basis's coverage must equal its anchors and lie inside the plan window, so a window
    strictly inside the verified interval is not expressible without a contract change."""
    start, end = _incident_window(manifest["incident_window"])
    requested = [anchor_ns // NS_PER_MS + start, anchor_ns // NS_PER_MS + end]
    per_query = {}
    for b in batches:
        if b["outcome"] in (acq.COMPLETE, acq.EMPTY):
            basis = b["coverage_basis"]   # the proof: its anchors, never the claimed (possibly narrower) coverage
            lo = pl.exact_ms(basis["start_anchor"]["at"], "start")
            hi = pl.exact_ms(basis["end_anchor"]["at"], "end")
            per_query.setdefault(b["query_id"], []).append((lo, hi))
    unclean = sorted({b["query_id"] for b in batches if b["outcome"] not in (acq.COMPLETE, acq.EMPTY)})
    verified = None
    queries = [a["query_id"] for a in plan.to_record()["expected_acquisitions"]]
    if all(q in per_query for q in queries):
        lo = max(min(i[0] for i in per_query[q]) for q in queries)
        hi = min(max(i[1] for i in per_query[q]) for q in queries)
        # one interval only: every acquisition's clean coverage must be contiguous over [lo, hi]
        contiguous = all(_covers(per_query[q], lo, hi) for q in queries)
        verified = [lo, hi] if lo < hi and contiguous else None
    inside = verified is not None and verified[0] <= requested[0] and requested[1] <= verified[1]
    return {"requested_incident_window_ms": requested, "verified_interval_ms": verified,
            "requested_inside_verified": inside, "acquisitions_with_unclean_batches": unclean,
            "plan_window_ms": [plan.window_start_ms, plan.window_end_ms],
            "note": ("The verified interval is computed only from complete and empty batches. The plan window is "
                     "the recording's span and is not narrowed; outside the verified interval, coverage is a gap.")}


def _covers(intervals, lo, hi):
    at = lo
    for a, b in sorted(intervals):
        if a > at:
            break
        at = max(at, b)
    return at >= hi


def _acquisition_v6(plan, ctx, domain, session_id, query, resource, segments, state):
    """Recording 0.6 (M12a-c). As ``_acquisition``, except:
    - a consistent list opens the first proven batch as its starting state (listed objects keep only their
      API-server ``event`` time, so they stay distinguishable from changes witnessed with an ``observed``
      bracket); a truncated list or an unproven segment keeps the 0.4 partial batches;
    - unconverted changes classified by ``completeness.classify`` are counted by class, with provenance, and
      do not make the batch partial; every other unconverted change is withheld exactly as before."""
    from . import completeness as CM
    stem = query.replace("k8s.", "")
    entry = {"query_id": query, "resource": resource, "segments": [], "verified_coverage_ms": 0,
             "observations": 0, "withheld": {}, "unconverted": {}, "outcomes": [], "classified": {},
             "classified_items": []}
    plans = []
    first = segments[0] if segments else None
    if first is None or first.listing["outcome"] not in ("consistent", "truncated"):
        code = first.listing["outcome"] if first else "invalid"
        outcome, reason = K._V3_FAILURES.get(code, (acq.FAILED, "source_unavailable"))
        records = _records(plan, ctx, query, stem, [(outcome, reason, None, [], None, None, False)])
        entry["outcomes"] = [outcome]
        entry["segments"].append({"segment": 1, "list": code, "proven": False})
        return entry, records

    for segment in segments:
        listing = segment.listing
        info = {"segment": segment.number, "list": listing["outcome"], "reconnects": segment.disconnects,
                "end": segment.end["code"], "proven": False, "probes": len(segment.probes)}
        entry["segments"].append(info)
        if listing["outcome"] not in ("consistent", "truncated"):
            continue
        start_rv = listing["collection_resource_version"]
        probe, proving = _proof(segment) if listing["outcome"] == "consistent" else (None, None)
        steps = []   # (step for completeness.classify, observations)
        for item in listing["items"]:
            meta = item["metadata"]
            uid = K.valid_uid(meta)
            key = (uid, meta.get("resourceVersion")) if uid is not None else None   # G13-F6
            if key is not None and key in state.seen:
                continue
            reason, observations = None, []
            try:
                observations = _convert_object(resource, item, state, change=False)
                if key is not None:
                    state.seen.add(key)
            except K._ItemInvalid as exc:
                reason = exc.code
            # G13-F6: completeness sees only a valid identity (None otherwise): an object without one is never
            # linked to another step, never classified and never reported by its UID value.
            steps.append(({"uid": uid, "rv": meta.get("resourceVersion"), "event": "LISTED",
                           "object": item, "reason": reason, "in_proof": probe is not None}, observations))
        withheld = listing["withheld"]
        if withheld:
            entry["withheld"]["list"] = entry["withheld"].get("list", 0) + withheld
        n_listed = len(steps)
        for event in segment.events:
            lower = _lower_bound(segment, event["resource_version"])
            observed = _observed(lower, event["received_ns"], domain)
            observations, reason = _change_observations(resource, event, observed, state)
            in_proof = proving is not None and rv.compare(event["resource_version"], proving) <= 0
            obj = event["object"]
            steps.append(({"uid": K.valid_uid((obj or {}).get("metadata")), "rv": event["resource_version"],
                           "event": event["event"], "object": obj, "reason": reason, "in_proof": in_proof,
                           "withheld_object": obj is None}, observations))
        classes = CM.classify(resource, [s for s, _ in steps])
        baseline, proven, tail, missing = [], [], [], 0
        for i, (step, observations) in enumerate(steps):
            listed = i < n_listed
            if step["reason"]:
                cls = classes.get(i)
                if cls is not None:
                    entry["classified"][cls] = entry["classified"].get(cls, 0) + 1
                    entry["classified_items"].append([step["uid"], step["rv"], step["event"], cls])
                else:
                    bucket = entry["withheld"] if step.get("withheld_object") else entry["unconverted"]
                    bucket[step["reason"]] = bucket.get(step["reason"], 0) + 1
                    if step["in_proof"]:
                        missing += 1
            if listed:
                baseline.extend(observations)
            else:
                (proven if step["in_proof"] else tail).extend(observations)
        last_ns = max([segment.end["at_ns"]] + [e["received_ns"] for e in segment.events])
        if probe is not None and not withheld:
            start_ms, end_ms = _ceil_ms(listing["first_page_ns"]), probe["sent_ns"] // NS_PER_MS
            coverage = (start_ms, end_ms)
            if missing:
                plans.append((acq.PARTIAL, "changes_withheld", coverage, baseline + proven, None, None, False))
            else:
                basis = {"kind": acq.WATCH_CONTINUITY, "resource_type": RESOURCE_TYPES[resource],
                         "session_id": session_id, "clock_domain_id": domain, "rv_comparison": rv.RV_COMPARISON,
                         "start_anchor": {"kind": "list_first_page_received", "at": K._ms_text(start_ms),
                                          "resource_version": start_rv},
                         "end_anchor": {"kind": "probe_sent", "at": K._ms_text(end_ms),
                                        "resource_version": probe["resource_version"],
                                        "proven_by_resource_version": proving}}
                plans.append((acq.COMPLETE, None, coverage, baseline + proven, basis, f"rv:{proving}", False))
                info["proven"] = True
                entry["verified_coverage_ms"] += end_ms - start_ms
            tail_start = end_ms
        else:   # the 0.4 shape: the list state is unplaced, nothing is proven
            plans.append((acq.PARTIAL, "page_limit" if listing["outcome"] == "truncated" else "continuity_lost",
                          (listing["sent_ns"] // NS_PER_MS, _ceil_ms(listing["first_page_ns"]) + 1), baseline, None,
                          None, listing["outcome"] == "truncated"))
            if listing["outcome"] == "truncated":
                continue
            tail_start = _ceil_ms(listing["first_page_ns"])
            if probe is not None:   # proven but the list withheld objects: changes stay partial too
                tail = proven + tail
        limited = segment.end["code"] in ("event_limit", "buffer_limit")
        if tail or limited or probe is None:
            reason = "event_limit" if limited else "continuity_unproven"
            tail_end = max(_ceil_ms(last_ns) + 1, tail_start + 1)
            plans.append((acq.PARTIAL, reason, (tail_start, tail_end), tail, None, None, limited))
    records = _records(plan, ctx, query, stem, plans)
    entry["outcomes"] = sorted({r["outcome"] for r in records})
    entry["observations"] = sum(len(r["observations"]) for r in records)
    entry["classified_items"].sort()
    return entry, records


def _pod_facts(segments):
    """What the Pod watch says about each pod and name (plan section 5), for the log derivation."""
    pods, names = {}, {}
    invalid = [0]   # G13-F6: Pod objects without a valid identity; they make log coverage unprovable

    def seen(item, at, kind, created_lower=None):
        meta = item.get("metadata") or {}
        uid, name = K.valid_uid(meta), meta.get("name")
        if uid is None:
            invalid[0] += 1
            return
        if not isinstance(name, str):
            return
        containers = sorted({c.get("name") for c in (item.get("spec") or {}).get("containers") or []
                             if isinstance(c, dict) and isinstance(c.get("name"), str)})
        restarts = sum(s.get("restartCount", 0) for s in (item.get("status") or {}).get("containerStatuses") or []
                       if isinstance(s, dict) and type(s.get("restartCount")) is int)
        pod = pods.get(uid)
        if pod is None:
            pod = pods[uid] = {"name": name, "containers": containers, "created_lower_ns": created_lower,
                               "restarts_first": restarts, "restarts_max": restarts, "deleted": False,
                               "init_containers": False}
        if (item.get("spec") or {}).get("initContainers"):
            pod["init_containers"] = True
        pod["containers"] = sorted(set(pod["containers"]) | set(containers))
        pod["restarts_max"] = max(pod["restarts_max"], restarts)
        if kind == "DELETED":
            pod["deleted"] = True
        names.setdefault(name, []).append((at, uid, kind))

    p_end = None
    for segment in segments:
        listing = segment.listing
        if listing["outcome"] not in ("consistent", "truncated"):
            continue
        for item in listing["items"]:
            seen(item, listing["last_page_ns"], "LISTED")
        for event in segment.events:
            if event["object"] is None:
                continue
            lower = _lower_bound(segment, event["resource_version"]) if event["event"] == "ADDED" else None
            seen(event["object"], event["received_ns"], event["event"], lower)
        probe, _ = _proof(segment)
        if probe is not None:
            p_end = probe["sent_ns"] if p_end is None else max(p_end, probe["sent_ns"])
    return pods, {k: sorted(v) for k, v in names.items()}, p_end, invalid[0]


def _log_acquisition(plan, ctx, domain, session_id, pod_segments, log_entries, window):
    """The ``k8s.pods.log`` acquisition (CA-P2-004g, M11): evidence lines and their coverage, as derived.

    Complete (or empty) batches with a ``log_sequence_continuity`` basis (batch 0.3) only when all hold:
    - the Pod watch has exactly one collected segment, and it is proven (a probe the watch reached): its
      anchors bound the interval, and the set of pods it reported is the set of instances claimed;
    - the derivation has no gap at all: every container instance of every reported pod is attributed
      (watch, recheck and content binding), continuous from ``seq=1``, handshake-consistent, and ends
      ``stopped`` or ``drained`` past the final probe.
    Those batches hold the lines received up to the end anchor; lines received later go to a partial tail
    batch (``continuity_unproven``), as watch events after the proving probe do. Otherwise every log batch
    is partial / ``continuity_unproven``. Log continuity never makes a Pod or Deployment batch complete."""
    from . import pod_logs as PL
    pods, names, p_end, identity_invalid = _pod_facts(pod_segments)
    collected = [s for s in pod_segments if s.listing["outcome"] in ("consistent", "truncated")]
    probe, proving = _proof(collected[0]) if len(collected) == 1 and collected[0].listing["outcome"] == "consistent" \
        else (None, None)
    if probe is not None:
        p_end = probe["sent_ns"]   # the end anchor the basis states
    derived = PL.derive(log_entries, pods, names, p_end if p_end is not None else MAX_NS,
                        PL.evidence_templates(ctx.get("catalog_version")))
    if ctx.get("v6"):
        # Recording 0.6: init containers are never followed, so a pod with any has unproven logs; and a symptom
        # line whose write time has no protocol lower bound could precede the change unseen (it cannot be
        # ordered), so it is a gap, never a silently unordered line.
        from ..engine.mechanisms import SYMPTOM_BY_CONFIG_KEY
        extra = {(uid, c, "init_containers_not_collected") for uid, p in pods.items() if p.get("init_containers")
                 for c in p["containers"]}
        extra |= {(line["uid"], line["container"], "symptom_unplaced") for line in derived.lines
                  if line["template"] in SYMPTOM_BY_CONFIG_KEY.values() and line["lower_ns"] is None}
        derived.gaps = sorted(set(derived.gaps) | extra)
    observations, tail = [], []
    for line in derived.lines:
        times = [{"timestamp_kind": "event", "raw": line["ts"], "clock_domain_id": RUNTIME_DOMAIN,
                  "declared_precision_ns": None}]
        if line["lower_ns"] is not None:
            times.append(_observed(line["lower_ns"], line["upper_ns"], domain))
        version = f"{line['boot']}.{line['seq']}"
        observation = K._observation(
            "log_line", f"k8s:pods/log/{ctx['namespace']}/{line['pod']}/{line['container']}#{version}", line["uid"],
            version, "Pod", ctx["namespace"], line["pod"], times,
            {"pod": line["pod"], "template": line["template"], "fields": line["fields"],
             "container": line["container"], "boot": line["boot"], "seq": line["seq"]})
        (tail if probe is not None and line["upper_ns"] > p_end else observations).append(observation)
    batch_v3 = acq.plan_batch_version(plan) == acq.BATCH_VERSION_V3
    # G13-F6: a Pod the watch reported without a valid identity cannot be attributed, so the set of pods is not
    # known and log coverage is never proven (its UID value is neither kept nor reported, only counted).
    proven = batch_v3 and probe is not None and not derived.gaps and not identity_invalid
    verified_ms = 0
    if proven:
        listing = collected[0].listing
        start_ms, end_ms = _ceil_ms(listing["first_page_ns"]), probe["sent_ns"] // NS_PER_MS
        instances = sorted(({"pod_uid": key.split("/")[0], "container": key.split("/")[1], "boot": key.split("/")[2],
                             "last_seq": info["last_seq"], "ending": "stopped" if info["stopped"] else "drained"}
                            for key, info in derived.instances.items()),
                           key=lambda i: (i["pod_uid"], i["container"], i["boot"]))
        basis = {"kind": acq.LOG_SEQUENCE_CONTINUITY, "resource_type": acq.LOG_RESOURCE_TYPE,
                 "session_id": session_id, "clock_domain_id": domain, "rv_comparison": rv.RV_COMPARISON,
                 "start_anchor": {"kind": "list_first_page_received", "at": K._ms_text(start_ms),
                                  "resource_version": listing["collection_resource_version"]},
                 "end_anchor": {"kind": "probe_sent", "at": K._ms_text(end_ms),
                                "resource_version": probe["resource_version"],
                                "proven_by_resource_version": proving},
                 "instances": instances}
        plans = [(acq.COMPLETE, None, (start_ms, end_ms), observations, basis, f"rv:{proving}", False)]
        if tail:
            last_ms = max(_ceil_ms(o_line["upper_ns"]) for o_line in derived.lines) + 1
            plans.append((acq.PARTIAL, "continuity_unproven", (end_ms, max(last_ms, end_ms + 1)), tail, None, None,
                          False))
        verified_ms = end_ms - start_ms
    else:
        plans = [(acq.PARTIAL, "continuity_unproven", window, observations + tail, None, None, False)]
    records = _records(plan, ctx, LOG_QUERY, "pods-log", plans)
    entry = {"query_id": LOG_QUERY, "resource": "pod_logs", "segments": [], "verified_coverage_ms": verified_ms,
             "observations": len(observations) + len(tail), "withheld": {}, "unconverted": {},
             "outcomes": sorted({r["outcome"] for r in records})}
    why = None
    if not proven:
        why = ("batch_version" if not batch_v3 else "pod_watch_unproven" if probe is None
               else "log_gaps" if derived.gaps else "pod_identity_invalid")
    report = {"coverage_proven": not derived.gaps and not identity_invalid, "basis_emitted": proven,
              "not_emitted_because": why,
              "gaps": [list(g) for g in derived.gaps],
              "instances": derived.instances, "streams": {str(k): v for k, v in sorted(derived.streams.items())},
              "counts": derived.counts, "p_end_known": p_end is not None, "tail_lines": len(tail) if proven else 0,
              "note": ("Log batches are complete only with a log_sequence_continuity basis (batch 0.3): one proven Pod "
                       "watch segment and no log gap. That basis covers container logs only; it never makes a Pod "
                       "or Deployment batch complete.")}
    if identity_invalid:   # only then: recordings without one keep their report unchanged
        report["pod_objects_identity_invalid"] = identity_invalid
    return entry, records, report


def _configmap_change(ctx, name, key, before, after, uid, event_rv, previous_rv, observed):
    """One ``configmap_change`` (observation kinds 0.5). Its ``event`` time is the same collector bracket as its
    ``observed`` time: a ConfigMap carries no time of change, and a receipt alone is never presented as one."""
    namespace = ctx["namespace"]
    return K._observation(
        "configmap_change", f"k8s:configmap/{namespace}/{name}@{event_rv}#{key}", uid, event_rv, "ConfigMap", namespace,
        name, [{**observed, "timestamp_kind": "event"}, observed],
        {"data_key": key, "before_value": before, "after_value": after,
         "before_value_sha256": hashlib.sha256(before.encode("ascii")).hexdigest(),
         "after_value_sha256": hashlib.sha256(after.encode("ascii")).hexdigest(),
         "previous_resource_version": previous_rv})


def _configmap_transitions(segment, keys, domain, ctx, name, proving):
    """(proven observations, tail observations, gap reasons with in-proof flags) of one collected segment.

    The segment's list item is the baseline state (never a change). Then, per entry in stream order:
    - a disconnect (any reconnect, even a resume from the last delivered resourceVersion): no transition is ever
      inferred across it. The next object of the same UID with the same values continues quietly (the resume
      delivered every later event, F3); with any different value it is ``configmap_continuity_lost`` (a change
      may have crossed the reconnect), never a change. Reconnects are counted in the report either way;
    - DELETED, or a refused projection: the state is lost (``configmap_recreated`` / ``configmap_projection_refused``);
    - an object whose UID differs from the known state, or with no known state: no transition
      (``configmap_recreated`` when a state existed or was deleted, else ``configmap_history_incomplete``);
    - the same UID: for each declared key whose value differs, a ``configmap_change`` when both values are valid,
      else ``configmap_value_invalid``. Equal values (an unrelated update) are neither a change nor a gap.
    A baseline with an invalid or refused value is a gap too. resourceVersions are only compared for order."""
    gaps = []          # (reason, in_proof)
    proven, tail = [], []
    state, deleted, broken, before_break = None, False, False, None
    items = segment.listing["items"]
    if items:
        item = items[0]
        if item["refused"] is not None:
            gaps.append(("configmap_projection_refused", True))
        else:
            meta = item["metadata"]
            state = (meta["uid"], meta["resourceVersion"], item["values"])
            if item["invalid"]:
                gaps.append(("configmap_value_invalid", True))
    for event in segment.order:
        if event["type"] == "disconnect":
            if state is not None:
                before_break = state
            state, broken = None, True
            continue
        obj, event_rv = event["object"], event["resource_version"]
        in_proof = proving is not None and rv.compare(event_rv, proving) <= 0
        reasons, out = [], []
        if event["event"] == "DELETED":
            reasons.append("configmap_recreated")
            state, deleted = None, True
        elif obj["refused"] is not None:
            reasons.append("configmap_projection_refused")
            state = None
        else:
            meta, values = obj["metadata"], obj["values"]
            resumed = state is None and broken and before_break is not None and before_break[0] == meta["uid"]                 and before_break[2] == values
            if resumed:
                pass   # the same UID and values after a reconnect: continuity of the value, no transition
            elif state is None or state[0] != meta["uid"]:
                reasons.append("configmap_recreated" if deleted or state is not None else
                               "configmap_continuity_lost" if broken else "configmap_history_incomplete")
                if obj["invalid"]:
                    reasons.append("configmap_value_invalid")
            else:
                observed = None
                for key in keys:
                    before, after = state[2].get(key), values.get(key)
                    if before == after:
                        continue
                    if before is None or after is None:
                        reasons.append("configmap_value_invalid")
                    elif not ev.DIGITS.pattern.fullmatch(state[1]):
                        reasons.append("configmap_history_incomplete")   # not representable; never truncated
                    else:
                        observed = observed or _observed(_lower_bound(segment, event_rv), event["received_ns"], domain)
                        out.append(_configmap_change(ctx, meta["name"], key, before, after, meta["uid"], event_rv,
                                                     state[1], observed))
            state, broken, before_break = (meta["uid"], event_rv, values), False, None
        for reason in sorted(set(reasons)):
            gaps.append((reason, in_proof))
        (proven if in_proof else tail).extend(out)
    return proven, tail, gaps


def _configmap_acquisition(plan, ctx, domain, session_id, configmap_streams, segments_by_stream, declaration):
    """The ``k8s.configmaps`` acquisition (recording 0.8). Per declared object, exactly the 0.6 segment logic: a
    consistent list plus a proven watch (a probe the watch reached) gives a complete (or empty) batch with a
    ``watch_continuity`` basis over ``v1/configmaps``; changes after the proof, an unproven segment or a failed list
    are partial. Any gap reason inside the proof makes that batch partial (``changes_withheld``). With more than
    one declared object every batch is partial (``configmap_multiple_objects``): one acquisition cannot state a
    coverage that holds for every object, so none is claimed."""
    entry = {"query_id": CONFIGMAP_QUERY, "resource": "configmaps", "segments": [], "verified_coverage_ms": 0,
             "observations": 0, "withheld": {}, "unconverted": {}, "outcomes": [], "changes": 0, "gaps": {}}
    multi = len(configmap_streams) > 1

    def gap(reason):
        entry["gaps"][reason] = entry["gaps"].get(reason, 0) + 1

    if multi:
        gap("configmap_multiple_objects")
    plans = []
    for stream in sorted(configmap_streams, key=lambda s: int(s.split("-")[1])):
        name = configmap_streams[stream]
        keys = sorted(d for c, d, _ in declaration if c == name)
        segments = segments_by_stream[stream]
        first = segments[0] if segments else None
        if first is None or first.listing["outcome"] not in ("consistent", "truncated"):
            code = first.listing["outcome"] if first else "invalid"
            outcome, reason = K._V3_FAILURES.get(code, (acq.FAILED, "source_unavailable"))
            plans.append((outcome, reason, None, [], None, None, False))
            entry["segments"].append({"object": name, "segment": 1, "list": code, "proven": False})
            gap("configmap_continuity_lost")
            continue
        for segment in segments:
            listing = segment.listing
            info = {"object": name, "segment": segment.number, "list": listing["outcome"],
                    "reconnects": segment.disconnects, "end": segment.end["code"], "proven": False,
                    "probes": len(segment.probes)}
            entry["segments"].append(info)
            if segment.number > 1:
                gap("configmap_continuity_lost")   # a relist: a new baseline; nothing is inferred across it
            if listing["outcome"] != "consistent":
                continue
            probe, proving = _proof(segment)
            proven, tail, gaps = _configmap_transitions(segment, keys, domain, ctx, name, proving)
            missing = 0
            for reason, in_proof in gaps:
                gap(reason)
                missing += 1 if in_proof else 0
            entry["changes"] += len(proven) + len(tail)
            entry["reconnects"] = entry.get("reconnects", 0) + segment.disconnects
            last_ns = max([segment.end["at_ns"]] + [e["received_ns"] for e in segment.events])
            if probe is not None:
                start_ms, end_ms = _ceil_ms(listing["first_page_ns"]), probe["sent_ns"] // NS_PER_MS
                if missing or multi:
                    plans.append((acq.PARTIAL, "changes_withheld" if missing else "continuity_unproven",
                                  (start_ms, end_ms), proven, None, None, False))
                else:
                    basis = {"kind": acq.WATCH_CONTINUITY, "resource_type": CONFIGMAP_RESOURCE_TYPE,
                             "session_id": session_id, "clock_domain_id": domain, "rv_comparison": rv.RV_COMPARISON,
                             "start_anchor": {"kind": "list_first_page_received", "at": K._ms_text(start_ms),
                                              "resource_version": listing["collection_resource_version"]},
                             "end_anchor": {"kind": "probe_sent", "at": K._ms_text(end_ms),
                                            "resource_version": probe["resource_version"],
                                            "proven_by_resource_version": proving}}
                    plans.append((acq.COMPLETE, None, (start_ms, end_ms), proven, basis, f"rv:{proving}", False))
                    info["proven"] = True
                    entry["verified_coverage_ms"] += end_ms - start_ms
                tail_start = end_ms
            else:
                plans.append((acq.PARTIAL, "continuity_lost",
                              (listing["sent_ns"] // NS_PER_MS, _ceil_ms(listing["first_page_ns"]) + 1), [], None,
                              None, False))
                tail_start = _ceil_ms(listing["first_page_ns"])
                tail = proven + tail
            limited = segment.end["code"] in ("event_limit", "buffer_limit")
            if tail or limited or probe is None:
                tail_end = max(_ceil_ms(last_ns) + 1, tail_start + 1)
                plans.append((acq.PARTIAL, "event_limit" if limited else "continuity_unproven",
                              (tail_start, tail_end), tail, None, None, limited))
    records = _records(plan, ctx, CONFIGMAP_QUERY, "configmaps", plans)
    entry["outcomes"] = sorted({r["outcome"] for r in records})
    entry["observations"] = sum(len(r["observations"]) for r in records)
    entry["gaps"] = dict(sorted(entry["gaps"].items()))
    return entry, records


def _records(plan, ctx, query, stem, plans):
    per_batch = LIMITS["max_observations_per_batch"]
    records, before, n = [], None, 0
    for outcome, reason, coverage_ms, observations, basis, after, truncated in plans:
        observations = K._sort(observations)
        chunks = [observations[i:i + per_batch] for i in range(0, len(observations), per_batch)] or [[]]
        for chunk in chunks:
            n += 1
            chunk_outcome = outcome
            if outcome in (acq.COMPLETE, acq.EMPTY):
                chunk_outcome = acq.COMPLETE if chunk else acq.EMPTY
            coverage = None
            if coverage_ms is not None:
                lo = max(coverage_ms[0], plan.window_start_ms)
                hi = min(max(coverage_ms[1], lo + 1), plan.window_end_ms)
                coverage = {"start": K._ms_text(lo), "end": K._ms_text(hi)}
            cursor_after = after or f"{stem}-{n}"
            records.append({
                "contract_version": acq.plan_batch_version(plan), "plan_digest": plan.digest,
                "source_id": ctx["source_id"],
                "query_id": query, "batch_key": f"{stem}-{n}", "sequence": n, "outcome": chunk_outcome,
                "reason": reason, "coverage": coverage, "cursor": {"before": before, "after": cursor_after},
                "truncation": {"truncated": bool(truncated), "reason": "event_limit" if truncated and reason == "event_limit"
                               else ("page_limit" if truncated else None), "omitted_count": None},
                "observations": chunk, "coverage_basis": basis if chunk_outcome in (acq.COMPLETE, acq.EMPTY) else None,
                "delivery": {"attempt": 1}})
            before = cursor_after
    return records


def bundle_rule_profile(bundle_dir):
    """The rule profile a bundle's plan pins (1-4), read from its plan file; never guessed."""
    from ..engine import rule_profile
    try:
        plan = canonical.loads(B._read(Path(bundle_dir) / "plan.json", K.MAX_MANIFEST_BYTES))
    except (B.BundleError, ContractError):
        raise K.RecordingError("replay_mismatch", "the bundle has no readable plan") from None
    profile = rule_profile(plan.get("rule_versions") or {}) if isinstance(plan, dict) else None
    if profile is None:
        raise K.RecordingError("replay_mismatch", "the bundle pins no known rule profile")
    return profile


def verify_bundle(recording_dir, bundle_dir):
    """Replay check: re-derive the bundle from the recording, under the rule profile the bundle pins,
    and require byte-identical files."""
    try:
        manifest = canonical.loads(B._read(Path(recording_dir) / K.MANIFEST, K.MAX_MANIFEST_BYTES))
    except (B.BundleError, ContractError):
        raise K.RecordingError("replay_mismatch", "the recording has no readable manifest") from None
    version = manifest.get("contract_version") if isinstance(manifest, dict) else None
    kinds = ev.KIND_REGISTRY_VERSION_V5 if version == RECORDING_VERSION_V8 else \
        ev.KIND_REGISTRY_VERSION_V4 if version in LOG_VERSIONS else ev.KIND_REGISTRY_VERSION_V3
    conversion = K.convert(recording_dir, kinds, rule_profile=bundle_rule_profile(bundle_dir))
    import tempfile
    with tempfile.TemporaryDirectory(prefix="ca-replay-") as tmp:
        fresh = Path(tmp) / "bundle"
        conversion.write_bundle(fresh)
        expected = {p.relative_to(fresh).as_posix(): p.read_bytes() for p in sorted(fresh.rglob("*")) if p.is_file()}
    given_root = Path(bundle_dir)
    given = {p.relative_to(given_root).as_posix(): p.read_bytes() for p in sorted(given_root.rglob("*")) if p.is_file()}
    if given != expected:
        raise K.RecordingError("replay_mismatch", "the bundle is not the recording's derivation")
    return conversion


def recording_digest(files):
    """SHA-256 over a recording's {relative path: bytes}, for reports."""
    h = hashlib.sha256()
    for rel in sorted(files):
        h.update(rel.encode() + b"\0" + hashlib.sha256(files[rel]).digest())
    return h.hexdigest()
