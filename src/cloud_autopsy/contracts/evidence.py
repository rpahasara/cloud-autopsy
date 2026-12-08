"""Observation, evidence identity and conflict contracts (CA-P2-002c). All provisional.

Contracts:
  ``ca-observation/0.1-provisional``          untrusted observation input from an acquisition
  ``ca-evidence/0.1-provisional``             observed-evidence records and ledger snapshots
  ``ca-observation-kinds/0.1-provisional``    the kind registry and its bounded field schemas
  ``ca-evidence-id-sha256/0.1-provisional``   evidence identity algorithm
  ``ca-evidence-content-sha256/0.1-provisional`` content digest algorithm

Identity. ``evidence_id = <id algorithm>:<SHA-256 hex>`` of the canonical bytes of
``{algorithm, source_id, cluster_id, namespace, observation_kind, source_uid, source_version}``.
``cluster_id`` and ``namespace`` come from the source registry binding, never from the
observation. The same source object observed through a differently bound source is a
different identity. Prototype IDs (``ev:<class>:<24 hex>``) are never accepted.

Content. ``content_digest = <content algorithm>:<SHA-256 hex>`` of the canonical bytes of
``{algorithm, observation_kind, source_ref, source_uid, source_version, entity, times,
attributes}``. Times contribute only their source inputs (timestamp kind, raw text, clock
domain, declared precision), sorted by timestamp kind; parsed intervals are derived and
excluded. Set-valued attributes are sorted. Delivery metadata (query ID, batch ID, attempt)
is validated and then discarded: it is in neither the ID nor the digest. Registry binding
data is recorded on the evidence but is not content.

Conflicts. ``EvidenceLedger`` is a pure in-memory classifier. One identity with one content
digest is ``authoritative``; identical redelivery is a ``duplicate``. A second, different
digest for the same identity makes the identity ``conflicted``: every variant is retained
in quarantine and none is authoritative. The final state does not depend on delivery order.
This is not concurrency protection; atomic conflict handling in storage is CA-P2-003.

Observed versus derived. Only ``origin: observed`` records exist here. Derived evidence,
provenance edges and causal relations are later contracts.

Error messages name schema fields only; they never include observed values or unknown keys.
"""

import hashlib
import re
from dataclasses import dataclass
from types import MappingProxyType

from . import canonical
from . import errors as E
from . import timeinterval as ti
from .errors import EvidenceError, RecordError
from .sources import IDENTIFIER, NAMESPACE, SourceRegistry
from .versioning import check_envelope

OBSERVATION_VERSION = "ca-observation/0.1-provisional"
EVIDENCE_VERSION = "ca-evidence/0.1-provisional"
KIND_REGISTRY_VERSION = "ca-observation-kinds/0.1-provisional"      # the baseline; unchanged
KIND_REGISTRY_VERSION_V2 = "ca-observation-kinds/0.2-provisional"   # CA-P2-004d: 0.1 plus two Kubernetes kinds
KIND_REGISTRY_VERSION_V3 = "ca-observation-kinds/0.3-provisional"   # CA-P2-004f: observed times, deletions
KIND_REGISTRY_VERSION_V4 = "ca-observation-kinds/0.4-provisional"   # CA-P2-002e: pod logs from the Kubernetes API
KIND_REGISTRY_VERSION_V5 = "ca-observation-kinds/0.5-provisional"   # CA-P2-007c R2 (D13): ConfigMap change brackets
ID_ALGORITHM = "ca-evidence-id-sha256/0.1-provisional"
CONTENT_ALGORITHM = "ca-evidence-content-sha256/0.1-provisional"
ORIGIN_OBSERVED = "observed"

# PROVISIONAL bounds (unreviewed).
MAX_OBSERVATION_BYTES = 65_536
MAX_TIMES = 4
MAX_LIST_ITEMS = 32
MAX_LOG_FIELDS = 16
MAX_DELIVERY_ATTEMPT = 100

# C0/C1 controls, DEL, line/paragraph separators, bidirectional overrides and BOM.
_UNSAFE_TEXT = re.compile("[\x00-\x1f\x7f-\x9f\u2028\u2029\u202a-\u202e\u2066-\u2069\ufeff\ud800-\udfff]")
_CREDENTIAL_KEY = re.compile(r"passw|secret|token|api[_-]?key|credential|private[_-]?key|authori[sz]|bearer|"
                             r"session|cookie|signature", re.I)


def _attr_error(path, detail):
    return EvidenceError(E.ATTRIBUTE_INVALID, f"{path} {detail}")


class _Text:
    def __init__(self, max_len, pattern=None):
        self.max_len = max_len
        self.pattern = re.compile(pattern, re.ASCII) if pattern else None

    def check(self, value, path):
        if not isinstance(value, str) or not 1 <= len(value) <= self.max_len:
            raise _attr_error(path, f"must be a string of 1..{self.max_len} characters")
        if _UNSAFE_TEXT.search(value):
            raise _attr_error(path, "contains control, separator or bidirectional characters")
        if self.pattern and not self.pattern.fullmatch(value):
            raise _attr_error(path, "does not match its allowed character set")
        return value


class _Int:
    def __init__(self, low, high):
        self.low, self.high = low, high

    def check(self, value, path):
        if type(value) is not int or not self.low <= value <= self.high:
            raise _attr_error(path, f"must be an integer in {self.low}..{self.high}")
        return value


class _Bool:
    def check(self, value, path):
        if type(value) is not bool:
            raise _attr_error(path, "must be a boolean")
        return value


class _List:
    def __init__(self, item, max_items=MAX_LIST_ITEMS, as_set=False):
        self.item, self.max_items, self.as_set = item, max_items, as_set

    def check(self, value, path):
        if not isinstance(value, list) or len(value) > self.max_items:
            raise _attr_error(path, f"must be a list of at most {self.max_items} items")
        items = [self.item.check(v, f"{path}[]") for v in value]
        if self.as_set:  # set-valued: delivery order is not content
            if len(set(items)) != len(items):
                raise _attr_error(path, "has duplicate entries")
            items.sort()
        return items


class _Object:
    def __init__(self, fields):
        self.fields = fields  # name -> (spec, required)

    def check(self, value, path):
        if not isinstance(value, dict):
            raise _attr_error(path, "must be an object")
        for name, (_, required) in self.fields.items():
            if required and name not in value:
                raise EvidenceError(E.ATTRIBUTE_MISSING, f"{path}.{name} is required")
        if set(value) - set(self.fields):
            raise EvidenceError(E.ATTRIBUTE_UNKNOWN, f"{path} has an attribute outside its schema")
        return {name: self.fields[name][0].check(v, f"{path}.{name}") for name, v in value.items()}


class _Nullable:
    """``null`` or a value of the wrapped spec; ``null`` is part of the content, not an omission."""

    def __init__(self, spec):
        self.spec = spec

    def check(self, value, path):
        return None if value is None else self.spec.check(value, path)


class _LogFields:
    """Template fields of a log line: bounded string map with credential-like keys refused."""

    KEY = re.compile(r"[a-z][a-z0-9_]{0,63}", re.ASCII)
    VALUE = _Text(256)

    def check(self, value, path):
        if not isinstance(value, dict) or len(value) > MAX_LOG_FIELDS:
            raise _attr_error(path, f"must be an object of at most {MAX_LOG_FIELDS} fields")
        out = {}
        for key, item in value.items():
            if not self.KEY.fullmatch(key):
                raise _attr_error(path, "has a field name outside [a-z][a-z0-9_]{0,63}")
            if _CREDENTIAL_KEY.search(key):
                raise EvidenceError(E.ATTRIBUTE_FORBIDDEN, f"{path} has a credential-like field name")
            out[key] = self.VALUE.check(item, f"{path}.<field>")
        return out


K8S_NAME = _Text(253, r"[a-z0-9]([-a-z0-9.]{0,251}[a-z0-9])?")
DIGITS = _Text(20, r"[0-9]{1,20}")
SHA256_HEX = _Text(64, r"[0-9a-f]{64}")
CONFIG_KEY = _Text(253, r"[A-Za-z0-9._-]{1,253}")
VALUE = _Text(256)
IMAGE = _Text(512, r"[A-Za-z0-9._/:@-]{1,512}")
FIELD_PATH = _Text(256, r"[A-Za-z0-9._/\[\]-]{1,256}")
ACTOR = _Text(128, r"[A-Za-z0-9._:@/-]{1,128}")
MOUNT_PATH = _Text(1024, r"/[A-Za-z0-9._/-]{0,1023}")
TEMPLATE = _Text(64, r"[A-Z][A-Z0-9_]{0,63}")
MESSAGE = _Text(1024)
METRIC = _Text(200, r"[a-zA-Z_:][a-zA-Z0-9_:]{0,199}")
LABELS = _Text(512, r"[A-Za-z0-9_=,.:/-]{1,512}")
DECIMAL = _Text(33, r"-?(0|[1-9][0-9]{0,15})(\.[0-9]{1,15})?")
RULE = _Text(128, r"[A-Za-z][A-Za-z0-9_]{0,127}")
DURATION = _Text(16, r"[0-9]{1,9}(ms|s|m|h)")
SOURCE_REF = _Text(512)
SOURCE_UID = _Text(256)
SOURCE_VERSION = _Text(128)

_VALUE_CHANGE = {"before_value": (VALUE, True), "after_value": (VALUE, True),
                 "before_value_sha256": (SHA256_HEX, True), "after_value_sha256": (SHA256_HEX, True)}


@dataclass(frozen=True)
class KindSpec:
    observation_kind: str
    evidence_class: str
    source_kind: str
    entity_kind: object      # one entity kind, or a tuple of them (k8s_object_deleted only)
    required_times: tuple
    optional_times: tuple
    attributes: _Object
    since: str = "ca-observation-kinds/0.1-provisional"  # the kind registry version that introduced this kind


KINDS = {spec.observation_kind: spec for spec in (
    KindSpec("configmap_change", "K8S-CONFIG", "kubernetes_api", "ConfigMap", ("event",), (), _Object({
        "data_key": (CONFIG_KEY, True), **_VALUE_CHANGE,
        "previous_resource_version": (DIGITS, True), "actor": (ACTOR, False)})),
    KindSpec("deployment_rollout", "K8S-DEPLOY", "kubernetes_api", "Deployment", ("event",), ("completed",), _Object({
        "revision": (DIGITS, True), "previous_revision": (DIGITS, False),
        "changed_fields": (_List(FIELD_PATH, as_set=True), True),
        "image_before": (IMAGE, True), "image_after": (IMAGE, True),
        "config_refs_before": (_List(K8S_NAME, as_set=True), True),
        "config_refs_after": (_List(K8S_NAME, as_set=True), True),
        "old_replicaset": (K8S_NAME, True), "new_replicaset": (K8S_NAME, True), "actor": (ACTOR, False),
        "field_changes": (_List(_Object({"field": (FIELD_PATH, True), "config_key": (CONFIG_KEY, True),
                                         **_VALUE_CHANGE})), False)})),
    KindSpec("replicaset", "K8S-DEPLOY", "kubernetes_api", "ReplicaSet", ("event",), (), _Object({
        "owner_deployment": (K8S_NAME, True), "revision": (DIGITS, True), "image": (IMAGE, True)})),
    KindSpec("pod", "K8S-POD", "kubernetes_api", "Pod", ("event",), ("terminated",), _Object({
        "owner_replicaset": (K8S_NAME, True), "node": (K8S_NAME, True),
        "restart_count": (_Int(0, 1_000_000), True),
        "configmap_volumes": (_List(_Object({"configmap": (K8S_NAME, True), "mount_path": (MOUNT_PATH, True),
                                             "sub_path": (_Bool(), True)})), True)})),
    KindSpec("log_line", "LOG", "loki", "Pod", ("event",), (), _Object({
        "pod": (K8S_NAME, True), "template": (_Nullable(TEMPLATE), True), "fields": (_LogFields(), True),
        "message": (MESSAGE, True)})),
    KindSpec("metric_sample", "METRIC", "prometheus", "Service", ("event",), (), _Object({
        "series": (METRIC, True), "labels": (LABELS, True), "value": (DECIMAL, True)})),
    KindSpec("alert_firing", "ALERT", "prometheus", "Service", ("event",), ("active_since",), _Object({
        "rule": (RULE, True), "rule_version": (DIGITS, True), "expr_series": (METRIC, True),
        "threshold": (DECIMAL, True), "for": (DURATION, True)})),
)}

# ``ca-observation-kinds/0.2-provisional`` (CA-P2-004d): every 0.1 kind, unchanged, plus two kinds.
# A record's ``kind_registry_version`` is the version that *introduced* its kind (``KindSpec.since``),
# not the version of the plan it was delivered under. So a 0.1 kind produces byte-identical records
# under a 0.1 or a 0.2 plan, and stored evidence is never re-labelled or reinterpreted; a 0.2 kind
# is refused under a 0.1 plan.
EVENT_TYPE = _Text(7, r"Normal|Warning")
EVENT_REASON = _Text(128, r"[A-Za-z][A-Za-z0-9]{0,127}")
OBJECT_KIND = _Text(63, r"[A-Z][A-Za-z0-9]{0,62}")
COMPONENT = _Text(128, r"[A-Za-z0-9][A-Za-z0-9._/:-]{0,127}")


class _ConfigKeyNames(_List):
    """ConfigMap key *names* only, as a set. Credential-like names are refused here: an adapter
    must withhold them and count them (``withheld_key_count``), never store them."""

    def __init__(self):
        super().__init__(CONFIG_KEY, max_items=256, as_set=True)

    def check(self, value, path):
        names = super().check(value, path)
        if any(_CREDENTIAL_KEY.search(n) for n in names):
            raise EvidenceError(E.ATTRIBUTE_FORBIDDEN, f"{path} has a credential-like key name")
        return names


KINDS_ADDED_IN_V2 = {spec.observation_kind: spec for spec in (
    # A Kubernetes Event, without its free-text message. It is context: no mechanism in the 0.1
    # catalog evaluates it, so it can never establish a cause by itself.
    KindSpec("k8s_event", "K8S-EVENT", "kubernetes_api", "Event", ("event",), ("first_seen",), _Object({
        "involved_kind": (OBJECT_KIND, True), "involved_name": (K8S_NAME, True), "type": (EVENT_TYPE, True),
        "reason": (EVENT_REASON, True), "count": (_Int(1, 1_000_000_000), True),
        "reporting_component": (_Nullable(COMPONENT), True)}), since=KIND_REGISTRY_VERSION_V2),
    # ConfigMap metadata: key names and flags only. No values and no value digests (a digest of a
    # low-entropy value reveals it). It is not a configuration change and is never treated as one.
    KindSpec("configmap_metadata", "K8S-CONFIG-METADATA", "kubernetes_api", "ConfigMap", ("event",), (), _Object({
        "data_key_names": (_ConfigKeyNames(), True), "binary_key_names": (_ConfigKeyNames(), True),
        "withheld_key_count": (_Int(0, 512), True), "immutable": (_Bool(), True)}), since=KIND_REGISTRY_VERSION_V2),
)}
# ``ca-observation-kinds/0.3-provisional`` (CA-P2-004f): every 0.2 kind, plus
# - the optional timestamp kind ``observed`` for the four Kubernetes object kinds below, allowed only
#   under a plan pinning 0.3. It is a collector-clock bracket: the commit of the observed change lies
#   in ``[raw, raw + declared precision)`` (the unchanged time contract's meaning; see the CA-P2-004f
#   plan section 6.2 and tests/contracts/test_observed_bracket.py);
# - ``k8s_object_deleted``: a Kubernetes DELETED watch event, with required ``event`` and ``observed``
#   times (the same collector bracket).
# Labelling (rev. 2 of the 004d rule): a record carries the earliest registry version under which that
# exact record is valid. A record without ``observed`` keeps its 0.1 or 0.2 label and stays
# byte-identical; a record with ``observed`` is labelled 0.3 and refused under 0.1 and 0.2 plans.
OBSERVED_TIME = "observed"
OBSERVED_TIME_KINDS = frozenset({"pod", "replicaset", "deployment_rollout", "k8s_event"})
DELETED_OBJECT_KINDS = ("Pod", "ReplicaSet", "Deployment", "Event")
KINDS_ADDED_IN_V3 = {spec.observation_kind: spec for spec in (
    # A deletion seen on a watch: which object, the deletion's resourceVersion (source_version) and
    # when it was observed. Nothing else of the deleted object is carried. A deletion has no other
    # time, so its required ``event`` time is the same collector bracket as its ``observed`` time
    # (every kind has an ``event`` time; the engine relies on that).
    KindSpec("k8s_object_deleted", "K8S-DELETE", "kubernetes_api", DELETED_OBJECT_KINDS, ("event", OBSERVED_TIME), (),
             _Object({"object_kind": (_Text(10, r"Pod|ReplicaSet|Deployment|Event"), True)}),
             since=KIND_REGISTRY_VERSION_V3),
)}
# ``ca-observation-kinds/0.4-provisional`` (CA-P2-002e): every 0.3 kind, with ``log_line`` widened so a
# container log read through the Kubernetes API (``pods/log``) can be recorded. Under 0.4 a ``log_line``
# - may come from a ``loki`` source (exactly as in 0.1) or a ``kubernetes_api`` source;
# - may carry an ``observed`` time (the same collector-clock bracket meaning as 0.3);
# - may omit ``message``, and may carry the sequence-envelope attributes ``container``, ``boot`` and
#   ``seq`` (see docs/phase2/milestone-incident/plan.md, section 4.2).
# A ``kubernetes_api`` log line must carry the envelope and must never carry ``message``: free text read
# from a container is never stored (plan section 6.3). Labelling is unchanged in principle: a record
# carries the earliest version under which it is valid, so a 0.1-shaped ``loki`` line keeps its 0.1
# label and its bytes.
CONTAINER = _Text(63, r"[a-z0-9]([-a-z0-9]{0,61}[a-z0-9])?")
BOOT = _Text(8, r"[0-9a-f]{8}")
LOG_LINE_V4 = KindSpec("log_line", "LOG", ("loki", "kubernetes_api"), "Pod", ("event",), (OBSERVED_TIME,), _Object({
    "pod": (K8S_NAME, True), "template": (_Nullable(TEMPLATE), True), "fields": (_LogFields(), True),
    "message": (MESSAGE, False), "container": (CONTAINER, False), "boot": (BOOT, False),
    "seq": (_Int(1, 1_000_000_000), False)}), since=KIND_REGISTRY_VERSION_V4)
_ENVELOPE_ATTRIBUTES = ("container", "boot", "seq")
# ``ca-observation-kinds/0.5-provisional`` (CA-P2-007c R2, decision D13): every 0.4 kind and field, unchanged,
# with one addition: ``configmap_change`` may carry the optional ``observed`` time (the same collector-clock
# bracket meaning as 0.3). Only the recording 0.8 converter produces one, from a declared projection ConfigMap
# watched continuously: the change committed after the send time of the latest consistent read below its
# resourceVersion and before its receipt (never a receipt time alone). Labelling is unchanged in principle: a
# ``configmap_change`` without ``observed`` keeps its 0.1 label and its bytes; with ``observed`` it is labelled
# 0.5 and refused under every earlier plan. No other kind changes, so every 0.1-0.4 record is byte-identical
# under a 0.5 plan.
OBSERVED_TIME_KINDS_V5 = frozenset({"configmap_change"})
KIND_REGISTRIES = {KIND_REGISTRY_VERSION: KINDS, KIND_REGISTRY_VERSION_V2: {**KINDS, **KINDS_ADDED_IN_V2},
                   KIND_REGISTRY_VERSION_V3: {**KINDS, **KINDS_ADDED_IN_V2, **KINDS_ADDED_IN_V3},
                   KIND_REGISTRY_VERSION_V4: {**KINDS, **KINDS_ADDED_IN_V2, **KINDS_ADDED_IN_V3,
                                              "log_line": LOG_LINE_V4},
                   KIND_REGISTRY_VERSION_V5: {**KINDS, **KINDS_ADDED_IN_V2, **KINDS_ADDED_IN_V3,
                                              "log_line": LOG_LINE_V4}}
_OBSERVED_TIME_VERSIONS = (KIND_REGISTRY_VERSION_V3, KIND_REGISTRY_VERSION_V4, KIND_REGISTRY_VERSION_V5)


def source_kinds_of(spec):
    """The source kinds that may produce ``spec`` (one, or a tuple for 0.4 ``log_line``)."""
    return spec.source_kind if isinstance(spec.source_kind, tuple) else (spec.source_kind,)


def kinds_for(kind_registry_version):
    """The kinds a plan pinning ``kind_registry_version`` accepts; any other version is refused."""
    kinds = KIND_REGISTRIES.get(kind_registry_version)
    if kinds is None:
        raise EvidenceError(E.OBSERVATION_KIND_UNSUPPORTED, "the kind registry version is not supported")
    return kinds


_OBSERVATION_FIELDS = ("source_ref", "observation_kind", "source_uid", "source_version", "entity", "times",
                       "attributes")
_TIME_FIELDS = ("timestamp_kind", "raw", "clock_domain_id", "declared_precision_ns")
_DELIVERY_FIELDS = ("query_id", "batch_id", "attempt")


def _exact_fields(record, names, what):
    if not isinstance(record, dict):
        raise RecordError(E.RECORD_NOT_OBJECT, f"{what} must be an object")
    missing = [n for n in names if n not in record]
    if missing:
        raise RecordError(E.RECORD_FIELD_MISSING, f"{what}.{missing[0]} is required")
    if set(record) - set(names):
        raise RecordError(E.RECORD_FIELD_UNKNOWN, f"{what} has an unknown field")


def _freeze(value):
    """Deep read-only copy: objects become read-only mappings, lists become tuples."""
    if isinstance(value, (dict, MappingProxyType)):
        return MappingProxyType({key: _freeze(item) for key, item in value.items()})
    if isinstance(value, (list, tuple)):
        return tuple(_freeze(item) for item in value)
    return value


def _thaw(value):
    """Fresh plain dict/list copy of a frozen value, for serialization and callers."""
    if isinstance(value, (dict, MappingProxyType)):
        return {key: _thaw(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_thaw(item) for item in value]
    return value


def _sha_id(algorithm, material):
    return f"{algorithm}:{hashlib.sha256(canonical.canonical_bytes(material)).hexdigest()}"


def identity_material(source, observation_kind, source_uid, source_version):
    """The exact identity input; ``source`` is a registry ``SourceDefinition``."""
    return {"algorithm": ID_ALGORITHM, "source_id": source.source_id, "cluster_id": source.cluster_id,
            "namespace": source.namespace, "observation_kind": observation_kind,
            "source_uid": source_uid, "source_version": source_version}


def content_material(observation_kind, source_ref, source_uid, source_version, entity, time_inputs, attributes):
    """The exact content-digest input. ``time_inputs`` are source inputs, sorted by timestamp kind."""
    return {"algorithm": CONTENT_ALGORITHM, "observation_kind": observation_kind, "source_ref": source_ref,
            "source_uid": source_uid, "source_version": source_version, "entity": entity,
            "times": sorted(time_inputs, key=lambda t: t["timestamp_kind"]), "attributes": attributes}


def parse_evidence_id(text):
    """Return the hex part of an evidence ID of this algorithm; reject any other format."""
    match = re.fullmatch(r"([^:]+):([0-9a-f]{64})", text) if isinstance(text, str) else None
    if not match:
        raise EvidenceError(E.EVIDENCE_ID_MISMATCH, "evidence ID must be <algorithm>:<64 lowercase hex>")
    if match.group(1) != ID_ALGORITHM:
        raise EvidenceError(E.EVIDENCE_ID_MISMATCH, f"evidence ID algorithm must be {ID_ALGORITHM}")
    return match.group(2)


def validate_delivery(delivery, source):
    """Check transient delivery metadata against the source binding; it never reaches the record."""
    _exact_fields(delivery, _DELIVERY_FIELDS, "delivery")
    if delivery["query_id"] not in source.query_ids:
        raise EvidenceError(E.SOURCE_SCOPE_MISMATCH, "query_id is not bound to this source")
    if not isinstance(delivery["batch_id"], str) or not IDENTIFIER.fullmatch(delivery["batch_id"]):
        raise RecordError(E.RECORD_FIELD_INVALID, "delivery.batch_id must be a lowercase identifier")
    if type(delivery["attempt"]) is not int or not 1 <= delivery["attempt"] <= MAX_DELIVERY_ATTEMPT:
        raise RecordError(E.RECORD_FIELD_INVALID, f"delivery.attempt must be an integer in 1..{MAX_DELIVERY_ATTEMPT}")


@dataclass(frozen=True)
class ObservedEvidence:
    """Immutable observed evidence. ``entity`` and ``attributes`` are deep read-only views;
    ``to_record`` and ``observation`` return fresh plain copies, so nothing a caller holds can
    change accepted content after its digest was verified."""

    evidence_id: str
    origin: str
    source_id: str
    cluster_id: str
    namespace: str
    source_binding_digest: str
    kind_registry_version: str
    observation_kind: str
    evidence_class: str
    source_ref: str
    source_uid: str
    source_version: str
    entity: dict
    times: tuple  # ti.SourceTimestamp, sorted by timestamp kind
    attributes: dict
    content_digest: str

    def __post_init__(self):
        object.__setattr__(self, "entity", _freeze(self.entity))
        object.__setattr__(self, "attributes", _freeze(self.attributes))
        object.__setattr__(self, "times", tuple(self.times))

    def to_record(self):
        return {"contract_version": EVIDENCE_VERSION, "evidence_id": self.evidence_id, "origin": self.origin,
                "source_id": self.source_id, "cluster_id": self.cluster_id, "namespace": self.namespace,
                "source_binding_digest": self.source_binding_digest,
                "kind_registry_version": self.kind_registry_version, "observation_kind": self.observation_kind,
                "evidence_class": self.evidence_class, "source_ref": self.source_ref,
                "source_uid": self.source_uid, "source_version": self.source_version, "entity": _thaw(self.entity),
                "times": [t.to_record() for t in self.times], "attributes": _thaw(self.attributes),
                "content_digest": self.content_digest}

    def observation(self):
        """The observation input this record was built from (inverse of ``observe``)."""
        return {"contract_version": OBSERVATION_VERSION, "source_ref": self.source_ref,
                "observation_kind": self.observation_kind, "source_uid": self.source_uid,
                "source_version": self.source_version, "entity": _thaw(self.entity),
                "times": [_time_input(t) for t in self.times], "attributes": _thaw(self.attributes)}

    @classmethod
    def from_record(cls, record, registry, kind_registry_version=KIND_REGISTRY_VERSION):
        """Strictly decode a stored record and re-derive identity, digest and every derived field.

        ``kind_registry_version`` is the version the run's plan pins. The record must be of a kind
        that version accepts, and must carry exactly the version that introduced its kind."""
        if not isinstance(registry, SourceRegistry):
            raise RecordError(E.RECORD_FIELD_INVALID, "a SourceRegistry is required")
        if not isinstance(record, dict):
            raise RecordError(E.RECORD_NOT_OBJECT, "evidence record must be an object")
        check_envelope(record, EVIDENCE_VERSION)
        names = tuple(n for n in cls.__dataclass_fields__)
        _exact_fields({k: v for k, v in record.items() if k != "contract_version"}, names, "ObservedEvidence")
        if record["origin"] != ORIGIN_OBSERVED:
            raise RecordError(E.RECORD_FIELD_INVALID, "origin must be observed; derived evidence is not supported")
        if not isinstance(record["times"], list):
            raise RecordError(E.RECORD_FIELD_INVALID, "times must be a list")
        stored_times = [ti.SourceTimestamp.from_record(t) for t in record["times"]]
        rebuilt = observe(
            {"contract_version": OBSERVATION_VERSION, "source_ref": record["source_ref"],
             "observation_kind": record["observation_kind"], "source_uid": record["source_uid"],
             "source_version": record["source_version"], "entity": record["entity"],
             "times": [_time_input(t) for t in stored_times], "attributes": record["attributes"]},
            source_id=record["source_id"], registry=registry, kind_registry_version=kind_registry_version)
        if record["evidence_id"] != rebuilt.evidence_id:
            raise EvidenceError(E.EVIDENCE_ID_MISMATCH, "evidence_id does not match the identity fields")
        if record["content_digest"] != rebuilt.content_digest:
            raise EvidenceError(E.CONTENT_DIGEST_MISMATCH, "content_digest does not match the content fields")
        if canonical.canonical_bytes(record) != canonical.canonical_bytes(rebuilt.to_record()):
            raise RecordError(E.RECORD_INCONSISTENT, "binding, class or derived fields do not match")
        return rebuilt


def _time_input(timestamp):
    return {"timestamp_kind": timestamp.timestamp_kind, "raw": timestamp.raw,
            "clock_domain_id": timestamp.clock_domain_id, "declared_precision_ns": timestamp.declared_precision_ns}


def observe(observation, *, source_id, registry, delivery=None, kind_registry_version=KIND_REGISTRY_VERSION):
    """Validate an untrusted observation for a registered source and build its evidence record.

    ``kind_registry_version`` is the version the plan pins (0.1 unless a plan says otherwise).

    ``delivery`` (query_id, batch_id, attempt) is validated against the source binding when
    given and then discarded. Invalid timestamp text is retained with its parse status; it
    never produces a parsed instant or an ordering.
    """
    if not isinstance(registry, SourceRegistry):
        raise RecordError(E.RECORD_FIELD_INVALID, "a SourceRegistry is required")
    if not isinstance(observation, dict):
        raise RecordError(E.RECORD_NOT_OBJECT, "observation must be an object")
    try:
        canonical.canonical_bytes(observation, canonical.Limits(max_bytes=MAX_OBSERVATION_BYTES))
    except canonical.CanonicalError as exc:
        if exc.code == E.DOCUMENT_TOO_LARGE:
            raise EvidenceError(E.OBSERVATION_TOO_LARGE,
                                f"observation exceeds {MAX_OBSERVATION_BYTES} canonical bytes") from None
        raise
    check_envelope(observation, OBSERVATION_VERSION)
    _exact_fields({k: v for k, v in observation.items() if k != "contract_version"}, _OBSERVATION_FIELDS,
                  "observation")
    kinds = kinds_for(kind_registry_version)
    spec = kinds.get(observation["observation_kind"]) if isinstance(observation["observation_kind"], str) else None
    if spec is None:
        raise EvidenceError(E.OBSERVATION_KIND_UNSUPPORTED, "observation_kind is not in the plan's kind registry")
    source = registry.get(source_id)
    if source.source_kind not in source_kinds_of(spec):
        raise EvidenceError(E.SOURCE_SCOPE_MISMATCH, "observation_kind is not produced by this source kind")
    if delivery is not None:
        validate_delivery(delivery, source)

    source_ref = SOURCE_REF.check(observation["source_ref"], "source_ref")
    source_uid = SOURCE_UID.check(observation["source_uid"], "source_uid")
    source_version = SOURCE_VERSION.check(observation["source_version"], "source_version")

    entity = observation["entity"]
    _exact_fields(entity, ("kind", "namespace", "name"), "entity")
    entity_kinds = spec.entity_kind if isinstance(spec.entity_kind, tuple) else (spec.entity_kind,)
    if entity["kind"] not in entity_kinds:
        raise _attr_error("entity.kind", "is not allowed for this observation kind")
    if not isinstance(entity["namespace"], str) or not NAMESPACE.fullmatch(entity["namespace"]):
        raise _attr_error("entity.namespace", "must be a DNS-1123 label")
    if entity["namespace"] != source.namespace:
        raise EvidenceError(E.SOURCE_SCOPE_MISMATCH, "entity.namespace is outside the source binding")
    entity = {"kind": entity["kind"], "namespace": entity["namespace"],
              "name": K8S_NAME.check(entity["name"], "entity.name")}

    times = observation["times"]
    if not isinstance(times, list) or not 1 <= len(times) <= MAX_TIMES:
        raise RecordError(E.RECORD_FIELD_INVALID, f"times must list 1..{MAX_TIMES} timestamps")
    stamps = []
    for item in times:
        _exact_fields(item, _TIME_FIELDS, "times[]")
        if item["timestamp_kind"] not in spec.required_times + spec.optional_times + _extra_times(spec, kind_registry_version):
            raise _attr_error("times[].timestamp_kind", "is not allowed for this observation kind")
        if item["clock_domain_id"] not in source.clock_domain_ids:
            raise EvidenceError(E.SOURCE_SCOPE_MISMATCH, "clock_domain_id is not bound to this source")
        stamps.append(ti.source_timestamp(item["raw"], timestamp_kind=item["timestamp_kind"],
                                          clock_domain_id=item["clock_domain_id"],
                                          declared_precision_ns=item["declared_precision_ns"]))
    kinds = [s.timestamp_kind for s in stamps]
    if len(set(kinds)) != len(kinds):
        raise _attr_error("times", "has a repeated timestamp_kind")
    if set(spec.required_times) - set(kinds):
        raise EvidenceError(E.ATTRIBUTE_MISSING, "times is missing a required timestamp_kind")
    stamps.sort(key=lambda s: s.timestamp_kind)

    attributes = spec.attributes.check(observation["attributes"], "attributes")
    _cross_checks(spec, entity, attributes)
    if spec is LOG_LINE_V4:
        _log_line_v4_checks(source.source_kind, attributes)

    content = content_material(spec.observation_kind, source_ref, source_uid, source_version, entity,
                               [_time_input(s) for s in stamps], attributes)
    return ObservedEvidence(
        evidence_id=_sha_id(ID_ALGORITHM, identity_material(source, spec.observation_kind, source_uid,
                                                            source_version)),
        origin=ORIGIN_OBSERVED, source_id=source.source_id, cluster_id=source.cluster_id,
        namespace=source.namespace, source_binding_digest=source.binding_digest,
        kind_registry_version=_label(spec, kinds, source.source_kind, attributes), observation_kind=spec.observation_kind,
        evidence_class=spec.evidence_class, source_ref=source_ref, source_uid=source_uid,
        source_version=source_version, entity=entity, times=tuple(stamps), attributes=attributes,
        content_digest=_sha_id(CONTENT_ALGORITHM, content))


def _extra_times(spec, kind_registry_version):
    """Timestamp kinds a later registry version adds to an existing kind (only under that version)."""
    if kind_registry_version in _OBSERVED_TIME_VERSIONS and spec.observation_kind in OBSERVED_TIME_KINDS:
        return (OBSERVED_TIME,)
    if kind_registry_version == KIND_REGISTRY_VERSION_V5 and spec.observation_kind in OBSERVED_TIME_KINDS_V5:
        return (OBSERVED_TIME,)
    return ()


def _log_line_v4_checks(source_kind, attributes):
    """A pod log read through the Kubernetes API carries the full sequence envelope and no free text."""
    present = [a for a in _ENVELOPE_ATTRIBUTES if a in attributes]
    if present and len(present) != len(_ENVELOPE_ATTRIBUTES):
        raise EvidenceError(E.ATTRIBUTE_MISSING, "attributes must carry container, boot and seq together")
    if source_kind == "kubernetes_api":
        if not present:
            raise EvidenceError(E.ATTRIBUTE_MISSING, "a Kubernetes API log line must carry its sequence envelope")
        if "message" in attributes:
            raise EvidenceError(E.ATTRIBUTE_FORBIDDEN, "a Kubernetes API log line must not carry free text")
    elif "message" not in attributes:
        raise EvidenceError(E.ATTRIBUTE_MISSING, "attributes.message is required")


def _label(spec, timestamp_kinds, source_kind, attributes):
    """The earliest registry version under which this exact record is valid."""
    if spec is LOG_LINE_V4:
        shaped_as_0_1 = (source_kind == "loki" and OBSERVED_TIME not in timestamp_kinds
                         and not any(a in attributes for a in _ENVELOPE_ATTRIBUTES))
        return KINDS["log_line"].since if shaped_as_0_1 else KIND_REGISTRY_VERSION_V4
    if spec.observation_kind in OBSERVED_TIME_KINDS and OBSERVED_TIME in timestamp_kinds:
        return KIND_REGISTRY_VERSION_V3
    if spec.observation_kind in OBSERVED_TIME_KINDS_V5 and OBSERVED_TIME in timestamp_kinds:
        return KIND_REGISTRY_VERSION_V5
    return spec.since


def _sha256_text(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _cross_checks(spec, entity, attributes):
    changes = [attributes] if spec.observation_kind == "configmap_change" else attributes.get("field_changes", [])
    for change in changes:
        for side in ("before", "after"):
            if _sha256_text(change[f"{side}_value"]) != change[f"{side}_value_sha256"]:
                raise _attr_error(f"attributes.{side}_value_sha256", "does not match the value")
    if spec.observation_kind == "k8s_object_deleted" and attributes["object_kind"] != entity["kind"]:
        raise _attr_error("attributes.object_kind", "must equal entity.kind")
    if spec.observation_kind == "configmap_metadata" \
            and set(attributes["data_key_names"]) & set(attributes["binary_key_names"]):
        raise _attr_error("attributes.binary_key_names", "must not repeat a data key name")
    if spec.observation_kind == "log_line":
        if attributes["pod"] != entity["name"]:
            raise _attr_error("attributes.pod", "must equal entity.name")
        if attributes["template"] is None and attributes["fields"]:
            raise _attr_error("attributes.fields", "must be empty when no log template matched")


ACCEPTED_NEW = "accepted_new"
DUPLICATE = "duplicate"
CONFLICT_QUARANTINED = "conflict_quarantined"
AUTHORITATIVE = "authoritative"
CONFLICTED = "conflicted"


@dataclass(frozen=True)
class Admission:
    outcome: str
    evidence_id: str
    content_digest: str
    state: str


class EvidenceLedger:
    """Order-independent in-memory duplicate/conflict classifier; not a concurrency control."""

    def __init__(self, registry):
        if not isinstance(registry, SourceRegistry):
            raise RecordError(E.RECORD_FIELD_INVALID, "a SourceRegistry is required")
        self._registry = registry
        self._variants = {}    # evidence_id -> {content_digest: ObservedEvidence}
        self._deliveries = {}  # evidence_id -> delivery count

    def admit(self, evidence):
        """Classify one delivery. The record is re-verified, so a tampered digest is rejected."""
        if not isinstance(evidence, ObservedEvidence):
            raise RecordError(E.RECORD_FIELD_INVALID, "admit requires an ObservedEvidence record")
        verified = ObservedEvidence.from_record(evidence.to_record(), self._registry)
        variants = self._variants.setdefault(verified.evidence_id, {})
        known = verified.content_digest in variants
        variants.setdefault(verified.content_digest, verified)
        self._deliveries[verified.evidence_id] = self._deliveries.get(verified.evidence_id, 0) + 1
        if len(variants) > 1:
            outcome = CONFLICT_QUARANTINED
        else:
            outcome = DUPLICATE if known else ACCEPTED_NEW
        return Admission(outcome, verified.evidence_id, verified.content_digest, self.state(verified.evidence_id))

    def admit_constructed(self, evidence):
        """Classify evidence that the caller has just built with ``observe`` in this process.

        Skips the re-verification ``admit`` performs, because ``observe`` derived the ID and digest
        from validated input and the record is immutable. Never use it for records read from
        storage or received from elsewhere; use ``admit``.
        """
        if not isinstance(evidence, ObservedEvidence):
            raise RecordError(E.RECORD_FIELD_INVALID, "admit_constructed requires an ObservedEvidence record")
        variants = self._variants.setdefault(evidence.evidence_id, {})
        known = evidence.content_digest in variants
        variants.setdefault(evidence.content_digest, evidence)
        self._deliveries[evidence.evidence_id] = self._deliveries.get(evidence.evidence_id, 0) + 1
        outcome = CONFLICT_QUARANTINED if len(variants) > 1 else (DUPLICATE if known else ACCEPTED_NEW)
        return Admission(outcome, evidence.evidence_id, evidence.content_digest, self.state(evidence.evidence_id))

    def state(self, evidence_id):
        variants = self._variants.get(evidence_id)
        if not variants:
            return None
        return AUTHORITATIVE if len(variants) == 1 else CONFLICTED

    def authoritative(self, evidence_id):
        """The single accepted record, or ``None`` if unknown or conflicted."""
        variants = self._variants.get(evidence_id, {})
        return next(iter(variants.values())) if len(variants) == 1 else None

    def quarantined(self, evidence_id):
        """Every retained variant of a conflicted identity, ordered by content digest."""
        variants = self._variants.get(evidence_id, {})
        return tuple(variants[d] for d in sorted(variants)) if len(variants) > 1 else ()

    def snapshot(self):
        """Canonical-compatible summary; identical for any delivery order of the same deliveries."""
        return {"contract_version": EVIDENCE_VERSION, "ledger": "in-memory-classifier",
                "entries": [{"evidence_id": eid, "state": self.state(eid),
                             "content_digests": sorted(self._variants[eid]),
                             "deliveries": self._deliveries[eid]}
                            for eid in sorted(self._variants)]}
