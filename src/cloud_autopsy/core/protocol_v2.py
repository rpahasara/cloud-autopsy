"""Adapter protocol ``ca-adapter-protocol/0.2`` (CA-MS-05, ING-004). Provisional, unreviewed, additive.

Version 0.2 extends 0.1 (``core.protocol``, unchanged and still accepted for 0.1 documents) with what a
provider adapter needs beyond an inventory snapshot. Compatibility stays exact-version: a 0.2 decoder
refuses 0.1 documents and the 0.1 decoder refuses 0.2 documents (``protocol_version_mismatch``).

Manifest (``adapter-manifest``): the 0.1 fields, plus
``acquisition_scopes``     a subset of ``namespaced`` and ``cluster``: the job scopes the adapter supports;
``operation_permissions``  ``{operation: [permission, ...]}`` for exactly the declared operations; the union
                           of its permissions must equal ``required_permissions``.

Job (``job``): the 0.1 fields, plus
``acquisition_scope``  ``namespaced`` (every type sub-scoped; at least one sub-scope) or ``cluster`` (every
                       type cluster-scoped; no sub-scopes). A cluster job needs an explicit trusted
                       ``ClusterGrant`` for its binding and types; a namespaced job never implies one;
``mode``               ``scan`` (list only) or ``watch`` (list, then observe changes for a bounded window);
``watch_window_ms``    0 for ``scan``; 1..``limits.max_runtime_ms`` for ``watch``.
Event-source operations (watches) may be requested only in ``watch`` mode, and each requested type needs
its list operation.

Result (``result``): the 0.1 fields, plus
``changes``        ``[{type, operation, change, basis, segment, sequence, native}]``: ``change`` is
                   ``added``, ``modified`` or ``deleted``; ``basis`` is ``observed`` (delivered by an event
                   source, ``watch`` mode only) or ``inferred`` (the difference between two consistent complete
                   lists across a continuity gap). Inferred changes are accepted only for a stream that
                   reports a ``continuity_gap`` gap *and* full-scan coverage, so a failed, throttled or
                   incomplete scan can never produce an inferred deletion. Per stream, ``sequence`` strictly
                   increases and ``segment`` never decreases. Changes carry no actor.
``relationships``  ``[{name, source: {type, uid}, target: {type, uid, name, namespace}, basis, evidence}]``:
                   ``basis`` ``declared``, ``observed`` or ``inferred``. The relationship must be declared
                   by the registry for the source type, the source must be a resource of this result, the
                   target must stay inside the job's binding and the source's namespace (cluster-scoped
                   targets have none), and the trusted provider profile must derive exactly this edge from
                   the accepted objects. Edges are evidence of declared or observed structure only; an
                   inferred edge is not evidence of connectivity, and no edge is causal evidence.
``diagnostics``    integer counters only (no values): ``fields_dropped``, ``duplicates``, ``list_restarts``,
                   ``watch_resumes``, ``ordering_anomalies``, ``retry_after_ms``.

Coverage bases: ``full_scan`` (a consistent complete list), ``event_continuity`` (``watch`` mode: a complete
list followed by an uninterrupted watch window) and ``sampled``. A ``continuity_gap`` gap may coexist with
``full_scan`` coverage of the same stream (the inventory is complete, the change history is not); every
other gap excludes coverage of its stream. Coverage remains adapter-asserted, never verified here.

Native objects are checked twice by the platform: against the registry (identity from the trusted binding,
sensitive paths dropped) and against the trusted provider profile's field allowlist
(``result_field_not_allowed`` for any field outside it). Identities of resources, changes and relationship
endpoints are derived from the trusted binding, never from adapter-supplied scope.
"""

import re
from dataclasses import dataclass

from ..contracts import canonical
from ..contracts import errors as CE
from ..contracts.errors import ContractError
from . import errors as E
from . import identity as I
from . import protocol as P1
from . import registry as R
from .errors import PlatformError, ProtocolError

PROTOCOL_VERSION = "ca-adapter-protocol/0.2"
COVERAGE_BASES = P1.COVERAGE_BASES
GAP_REASONS = P1.GAP_REASONS + ("continuity_gap", "invalid_response", "resource_type_unsupported",
                                "resource_version_expired")
STATUSES = P1.STATUSES
COVERAGE_ASSERTION = P1.COVERAGE_ASSERTION
DEPENDENCIES = P1.DEPENDENCIES
CEILINGS = P1.CEILINGS
MAX_ITEMS = P1.MAX_ITEMS
ACQUISITION_SCOPES = ("cluster", "namespaced")
MODES = ("scan", "watch")
CHANGES = ("added", "deleted", "modified")
CHANGE_BASES = ("inferred", "observed")
EDGE_BASES = ("declared", "inferred", "observed")
DIAGNOSTICS = ("duplicates", "fields_dropped", "list_restarts", "ordering_anomalies", "retry_after_ms",
               "watch_resumes")
MAX_DIAGNOSTIC = 2**31 - 1
MAX_SEGMENTS = 64
EVIDENCE = re.compile(r"[a-z][A-Za-z0-9]{0,63}(?:\.[a-z][A-Za-z0-9]{0,63}){0,7}", re.ASCII)
NATIVE_UID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}", re.ASCII)
K8S_NAME = re.compile(r"[a-z0-9]([-a-z0-9.]{0,251}[a-z0-9])?", re.ASCII)

_MANIFEST = P1._MANIFEST + ("acquisition_scopes", "operation_permissions")
_JOB = P1._JOB + ("acquisition_scope", "mode", "watch_window_ms")
_RESULT = P1._RESULT + ("changes", "relationships", "diagnostics")


def _err(code, detail):
    return ProtocolError(code, detail)


def _envelope(doc, kind, fields, invalid):
    if not isinstance(doc, dict):
        raise _err(invalid, f"{kind} must be an object")
    if doc.get("contract_version") != PROTOCOL_VERSION:
        raise _err(E.PROTOCOL_VERSION_MISMATCH, f"expected {PROTOCOL_VERSION}")
    if doc.get("kind") != kind:
        raise _err(invalid, f"kind must be {kind}")
    if set(doc) != set(fields):
        raise _err(invalid, f"{kind} must have exactly: {', '.join(fields)}")


@dataclass(frozen=True)
class Manifest:
    document: dict
    digest: str
    adapter_id: str
    adapter_version: str
    provider: str
    partitions: tuple
    resource_types: tuple
    operations: tuple
    event_sources: tuple
    acquisition_scopes: tuple
    operation_permissions: dict
    limits: dict


def decode_manifest(doc, registry):
    """Validate a 0.2 manifest against the registry it names; return a ``Manifest`` bound to its digest."""
    bad = E.MANIFEST_INVALID
    _envelope(doc, "adapter-manifest", _MANIFEST, bad)
    base = dict(doc, contract_version=P1.PROTOCOL_VERSION)
    for extra in ("acquisition_scopes", "operation_permissions"):
        base.pop(extra)
    m1 = P1.decode_manifest(base, registry)  # every 0.1 rule, applied to the shared fields
    scopes = P1._strings(doc["acquisition_scopes"], "acquisition_scopes", bad, minimum=1, maximum=2)
    if not set(scopes) <= set(ACQUISITION_SCOPES):
        raise _err(bad, "acquisition_scopes must be namespaced and/or cluster")
    perms = doc["operation_permissions"]
    if not isinstance(perms, dict) or set(perms) != set(m1.operations):
        raise _err(bad, "operation_permissions must name exactly the declared operations")
    union = set()
    for op in sorted(perms):
        union.update(P1._strings(perms[op], "operation permission", bad, P1.PERMISSION, minimum=1, maximum=8))
    if union != set(doc["required_permissions"]):
        raise _err(bad, "required_permissions must equal the union of operation_permissions")
    for t in m1.resource_types:
        scoped = registry.entry(t).sub_scope_path is not None
        if ("namespaced" if scoped else "cluster") not in scopes:
            raise _err(bad, "a declared type needs its acquisition scope")
    try:
        digest = canonical.digest(doc)
    except ContractError:
        raise _err(bad, "manifest is not canonical-profile JSON") from None
    return Manifest(doc, digest, m1.adapter_id, m1.adapter_version, m1.provider, m1.partitions, m1.resource_types,
                    m1.operations, tuple(doc["event_sources"]), scopes, {k: tuple(v) for k, v in perms.items()},
                    m1.limits)


@dataclass(frozen=True)
class ClusterGrant:
    """Trusted configuration: the cluster-scoped types one binding may acquire. Never derived from a job."""
    tenant_id: str
    binding_id: str
    resource_types: frozenset


@dataclass(frozen=True)
class Job:
    document: dict
    job_id: str
    tenant_id: str
    binding_id: str
    resource_types: tuple
    operations: tuple
    sub_scopes: tuple
    limits: dict
    manifest_digest: str
    acquisition_scope: str
    mode: str
    watch_window_ms: int
    event_sources: tuple  # the manifest's event-source operations among the job's operations


def _authorize(manifest, registry, binding, types, ops, subs, limits, scope, mode, window, grant):
    deny = E.JOB_NOT_AUTHORIZED
    if not isinstance(manifest, Manifest):
        raise _err(deny, "a 0.2 manifest is required")
    m1 = P1.Manifest(manifest.document, manifest.digest, manifest.adapter_id, manifest.adapter_version,
                     manifest.provider, manifest.partitions, manifest.resource_types, manifest.operations,
                     manifest.limits)
    limits = P1._authorize(m1, registry, binding, types, ops, subs, limits)
    if scope not in ACQUISITION_SCOPES or scope not in manifest.acquisition_scopes:
        raise _err(deny, "acquisition scope is not supported by the manifest")
    scoped = {t: registry.entry(t).sub_scope_path is not None for t in types}
    if scope == "namespaced":
        if not all(scoped.values()):
            raise _err(E.CLUSTER_SCOPE_NOT_GRANTED, "a namespaced job may not request cluster-scoped types")
        if not subs:
            raise _err(deny, "a namespaced job needs at least one sub-scope")
    else:
        if any(scoped.values()) or subs:
            raise _err(deny, "a cluster job requests only cluster-scoped types and no sub-scopes")
        if (not isinstance(grant, ClusterGrant) or (grant.tenant_id, grant.binding_id) !=
                (binding.tenant_id, binding.binding_id) or not set(types) <= set(grant.resource_types)):
            raise _err(E.CLUSTER_SCOPE_NOT_GRANTED, "no trusted cluster-scope grant covers this job")
    if mode not in MODES:
        raise _err(deny, "mode must be scan or watch")
    watches = set(ops) & set(manifest.event_sources)
    if mode == "scan":
        if watches or window != 0:
            raise _err(deny, "a scan job requests no event source and no watch window")
    elif (isinstance(window, bool) or not isinstance(window, int) or not 1 <= window <= limits["max_runtime_ms"]
          or not watches):
        raise _err(deny, "a watch job needs an event source and a window within max_runtime_ms")
    for t in types:
        listing = set(registry.entry(t).operations) - set(manifest.event_sources)
        if not listing & set(ops):
            raise _err(deny, "each requested type needs its list operation")
    return limits


def authorize_job(manifest, registry, binding, job_id, resource_types, operations, sub_scopes=(), limits=None, *,
                  acquisition_scope="namespaced", mode="scan", watch_window_ms=0, grant=None,
                  expected_manifest_digest=None):
    """Build a 0.2 job only if everything requested is inside the manifest, registry, binding and grant."""
    if expected_manifest_digest is not None and manifest.digest != expected_manifest_digest:
        raise _err(E.MANIFEST_DIGEST_MISMATCH, "manifest digest differs from the approved digest")
    resource_types, operations, sub_scopes = tuple(resource_types), tuple(operations), tuple(sub_scopes)
    limits = dict(manifest.limits) if limits is None else limits
    _authorize(manifest, registry, binding, resource_types, operations, sub_scopes, limits, acquisition_scope,
               mode, watch_window_ms, grant)
    document = {"contract_version": PROTOCOL_VERSION, "kind": "job", "job_id": job_id,
                "tenant_id": binding.tenant_id, "binding_id": binding.binding_id, "adapter_id": manifest.adapter_id,
                "adapter_version": manifest.adapter_version, "manifest_digest": manifest.digest,
                "registry_digest": registry.digest, "partition": binding.partition, "scope": list(binding.scope),
                "sub_scopes": sorted(sub_scopes), "resource_types": sorted(resource_types),
                "operations": sorted(operations), "limits": dict(limits), "acquisition_scope": acquisition_scope,
                "mode": mode, "watch_window_ms": watch_window_ms}
    return decode_job(document, manifest, registry, binding, grant=grant)


def decode_job(doc, manifest, registry, binding, grant=None):
    """Re-validate an untrusted 0.2 job document; every authorization invariant is checked again."""
    bad = E.JOB_INVALID
    _envelope(doc, "job", _JOB, bad)
    if not isinstance(binding, I.Binding):
        raise _err(E.JOB_NOT_AUTHORIZED, "a trusted binding is required")
    if not isinstance(doc["job_id"], str) or not I.TENANT_ID.fullmatch(doc["job_id"]):
        raise _err(bad, "job_id must be a lowercase UUID")
    if doc["manifest_digest"] != manifest.digest:
        raise _err(E.MANIFEST_DIGEST_MISMATCH, "job names another manifest")
    if doc["registry_digest"] != registry.digest:
        raise _err(E.REGISTRY_BINDING_MISMATCH, "job names another registry")
    if (doc["tenant_id"], doc["binding_id"], doc["partition"], doc["scope"]) != \
            (binding.tenant_id, binding.binding_id, binding.partition, list(binding.scope)):
        raise _err(E.JOB_NOT_AUTHORIZED, "job tenant, binding or scope differs from the trusted binding")
    if (doc["adapter_id"], doc["adapter_version"]) != (manifest.adapter_id, manifest.adapter_version):
        raise _err(bad, "job names another adapter or version")
    types = P1._strings(doc["resource_types"], "resource_types", bad, minimum=1)
    ops = P1._strings(doc["operations"], "operations", bad, minimum=1)
    subs = P1._strings(doc["sub_scopes"], "sub_scopes", bad)
    limits = _authorize(manifest, registry, binding, types, ops, subs, doc["limits"], doc["acquisition_scope"],
                        doc["mode"], doc["watch_window_ms"], grant)
    return Job(doc, doc["job_id"], doc["tenant_id"], doc["binding_id"], types, ops, subs, limits, manifest.digest,
               doc["acquisition_scope"], doc["mode"], doc["watch_window_ms"],
               tuple(sorted(set(ops) & set(manifest.event_sources))))


@dataclass(frozen=True)
class AcceptedChange:
    identity: I.ResourceIdentity
    type_key: str
    operation: str
    change: str
    basis: str       # observed | inferred
    segment: int
    sequence: int
    native: dict


@dataclass(frozen=True)
class AcceptedEdge:
    name: str
    source: I.ResourceIdentity
    target_type: str
    target: object   # ResourceIdentity, or None for an unresolved reference by name
    target_name: object
    basis: str
    evidence: str


@dataclass(frozen=True)
class AcceptedResult:
    """A 0.2 result accepted inside its job. Coverage is adapter-asserted, never verified here."""
    job_id: str
    status: str
    resources: tuple
    coverage: tuple
    gaps: tuple
    changes: tuple
    relationships: tuple
    diagnostics: dict
    coverage_assertion: str = COVERAGE_ASSERTION
    coverage_verified: bool = False

    @property
    def complete_coverage_asserted(self):
        return self.status == "complete"


class ProviderProfile:
    """Trusted, provider-specific checks the platform applies to every 0.2 result (interface).

    ``conforms(type_key, native)`` is true only when ``native`` holds nothing outside the type's field
    allowlist. ``derive(objects)`` returns every edge the platform itself derives from accepted
    ``(type_key, native)`` pairs, in the result's relationship shape.

    Three optional, provider-specific restrictions may narrow (never widen) what the generic checks accept.
    Their defaults restrict nothing, so a profile that does not override them (the Kubernetes profile) is
    validated exactly as before:

    ``admits_resource(type_key, operation, native)``  may this inventory projection come from this operation?
    ``admits_change(type_key, operation, native)``    may this change projection come from this operation?
    ``admits_coverage(type_key, basis, mode)``        may this provider claim this coverage basis?
    """

    provider = None

    def conforms(self, type_key, native):
        raise NotImplementedError

    def derive(self, objects):
        raise NotImplementedError

    def admits_resource(self, type_key, operation, native):
        return True

    def admits_change(self, type_key, operation, native):
        return True

    def admits_coverage(self, type_key, basis, mode):
        return True


def _sub_scope_of(entry, ident):
    return I.parse_car(ident.car)[2][-1] if entry.sub_scope_path is not None else None


def _accept_native(item, job, registry, binding, profile, ops, what):
    type_key = item["type"]
    if type_key not in job.resource_types:
        raise _err(E.RESULT_OUT_OF_SCOPE, f"{what} type was not requested by the job")
    entry = registry.entry(type_key)
    if item["operation"] not in ops or item["operation"] not in job.operations or \
            item["operation"] not in entry.operations:
        raise _err(E.RESULT_OUT_OF_SCOPE, f"{what} came from an operation the job did not allow")
    if not profile.conforms(type_key, item["native"]):
        raise _err(E.RESULT_FIELD_NOT_ALLOWED, f"{what} holds a field outside the provider allowlist")
    try:
        ident = registry.extract(binding, type_key, item["native"])
    except PlatformError as exc:
        code = E.RESULT_OUT_OF_SCOPE if exc.code == E.IDENTITY_SCOPE_VIOLATION else E.RESULT_INVALID
        raise _err(code, f"{what} identity rejected: " + exc.code) from None
    sub = _sub_scope_of(entry, ident)
    if entry.sub_scope_path is not None and sub not in job.sub_scopes:
        raise _err(E.RESULT_OUT_OF_SCOPE, f"{what} sub-scope is outside the job")
    try:
        attributes = registry.normalize(type_key, item["native"])
        native = registry.sanitize(type_key, item["native"])
    except PlatformError as exc:
        raise _err(E.RESULT_INVALID, f"{what} attributes rejected: " + exc.code) from None
    return entry, ident, sub, attributes, native


def _scope_value(value, job, entry, what):
    if entry.sub_scope_path is None:
        if value is not None:
            raise _err(E.RESULT_OUT_OF_SCOPE, f"{what} names a sub-scope for a type without one")
        return None
    if value not in job.sub_scopes:
        raise _err(E.RESULT_OUT_OF_SCOPE, f"{what} sub-scope is outside the job")
    return value


def _int(value, lo, hi):
    return not isinstance(value, bool) and isinstance(value, int) and lo <= value <= hi


def validate_result(doc, job, registry, binding, profile):
    """Accept a 0.2 result only inside its job, the registry, the binding and the trusted provider profile."""
    bad = E.RESULT_INVALID
    _envelope(doc, "result", _RESULT, bad)
    if not isinstance(job, Job):
        raise _err(E.RESULT_JOB_MISMATCH, "a 0.2 job is required")
    if not isinstance(profile, ProviderProfile) or profile.provider != binding.provider:
        raise _err(bad, "a trusted provider profile for the binding's provider is required")
    expected = job.document
    for name in ("job_id", "tenant_id", "binding_id", "adapter_id", "adapter_version", "manifest_digest"):
        if doc[name] != expected[name]:
            raise _err(E.RESULT_JOB_MISMATCH, f"{name} differs from the originating job")
    if (binding.tenant_id, binding.binding_id) != (job.tenant_id, job.binding_id):
        raise _err(E.RESULT_JOB_MISMATCH, "binding differs from the originating job")
    if doc["status"] not in STATUSES:
        raise _err(bad, "status must be complete, partial or failed")
    for name in ("resources", "coverage", "gaps", "changes", "relationships"):
        if not isinstance(doc[name], list):
            raise _err(bad, f"{name} must be an array")
    for name in ("resources", "changes"):
        if len(doc[name]) > job.limits["max_resources"]:
            raise _err(E.RESULT_LIMIT_EXCEEDED, f"more {name} than the job allows")
    if len(doc["relationships"]) > 8 * job.limits["max_resources"]:
        raise _err(E.RESULT_LIMIT_EXCEEDED, "more relationships than the job allows")
    diag = doc["diagnostics"]
    if not isinstance(diag, dict) or set(diag) != set(DIAGNOSTICS) or \
            not all(_int(v, 0, MAX_DIAGNOSTIC) for v in diag.values()):
        raise _err(bad, "diagnostics must hold exactly the protocol counters as non-negative integers")

    resources, keys, by_uid = [], set(), {}
    for item in doc["resources"]:
        if not isinstance(item, dict) or set(item) != {"type", "operation", "native"}:
            raise _err(bad, "resource must have exactly: native, operation, type")
        entry, ident, sub, attributes, native = _accept_native(item, job, registry, binding, profile,
                                                               set(job.operations), "resource")
        if not profile.admits_resource(item["type"], item["operation"], item["native"]):
            raise _err(E.RESULT_FIELD_NOT_ALLOWED, "resource projection is not an inventory projection of its operation")
        if ident.key() in keys:
            raise _err(bad, "duplicate resource identity in one result")
        keys.add(ident.key())
        native_uid = I.parse_car(ident.car)[4]
        by_uid[(item["type"], native_uid)] = (ident, sub, item["native"])
        resources.append(P1.AcceptedResource(ident, item["type"], item["operation"], attributes, native))

    coverage, seen = [], set()
    for item in doc["coverage"]:
        if not isinstance(item, dict) or set(item) != {"type", "sub_scope", "basis"}:
            raise _err(bad, "coverage must have exactly: basis, sub_scope, type")
        if item["type"] not in job.resource_types:
            raise _err(E.RESULT_OUT_OF_SCOPE, "coverage claimed for a type the job did not request")
        sub = _scope_value(item["sub_scope"], job, registry.entry(item["type"]), "coverage")
        if item["basis"] not in COVERAGE_BASES:
            raise _err(bad, "coverage basis must be full_scan, event_continuity or sampled")
        if item["basis"] == "event_continuity" and job.mode != "watch":
            raise _err(bad, "event_continuity coverage needs a watch job")
        if not profile.admits_coverage(item["type"], item["basis"], job.mode):
            raise _err(bad, "coverage basis is not supported by the provider profile")
        if (item["type"], sub) in seen:
            raise _err(bad, "duplicate coverage claim")
        seen.add((item["type"], sub))
        coverage.append((item["type"], sub, item["basis"]))

    gaps = []
    for item in doc["gaps"]:
        if not isinstance(item, dict) or set(item) != {"type", "sub_scope", "reason"}:
            raise _err(bad, "gap must have exactly: reason, sub_scope, type")
        if item["reason"] not in GAP_REASONS:
            raise _err(bad, "gap reason is not a protocol gap reason")
        if item["type"] is None:
            if item["sub_scope"] is not None and item["sub_scope"] not in job.sub_scopes:
                raise _err(E.RESULT_OUT_OF_SCOPE, "gap sub-scope is outside the job")
            gaps.append((None, item["sub_scope"], item["reason"]))
            continue
        if item["type"] not in job.resource_types:
            raise _err(E.RESULT_OUT_OF_SCOPE, "gap reported for a type the job did not request")
        sub = _scope_value(item["sub_scope"], job, registry.entry(item["type"]), "gap")
        gaps.append((item["type"], sub, item["reason"]))
    if len(set(gaps)) != len(gaps):
        raise _err(bad, "duplicate gap")
    if any(r == "continuity_gap" and job.mode != "watch" for _, _, r in gaps):
        raise _err(bad, "a continuity gap needs a watch job")

    for t, s, basis in coverage:
        for gap_type, gap_sub, reason in gaps:
            if (gap_type in (None, t)) and (gap_sub == s or (gap_type is None and gap_sub is None)):
                if not (reason == "continuity_gap" and basis == "full_scan"):
                    raise _err(bad, "coverage is claimed for a scope that the result also reports as a gap")

    changes = _changes(doc["changes"], job, registry, binding, profile, coverage, gaps)
    edges = _edges(doc["relationships"], job, registry, binding, profile, by_uid)

    status = doc["status"]
    required = {(t, s) for t in job.resource_types
                for s in ((None,) if registry.entry(t).sub_scope_path is None else job.sub_scopes)}
    if status == "complete":
        full = {(t, s) for t, s, basis in coverage if basis != "sampled"}
        if gaps or not required <= full:
            raise _err(bad, "complete result needs non-sampled coverage of every requested scope and no gaps")
    elif status == "partial":
        if not gaps:
            raise _err(bad, "partial result must report at least one typed gap")
    elif resources or coverage or changes or edges or not gaps:
        raise _err(bad, "failed result carries no resources, coverage, changes or relationships and at least one gap")
    return AcceptedResult(job.job_id, status, tuple(resources), tuple(coverage), tuple(gaps), tuple(changes),
                          tuple(edges), dict(diag))


def _changes(items, job, registry, binding, profile, coverage, gaps):
    bad = E.CHANGE_REJECTED
    watch_ops = set(job.event_sources)
    list_ops = set(job.operations) - watch_ops
    last = {}
    out = []
    for item in items:
        if not isinstance(item, dict) or set(item) != {"type", "operation", "change", "basis", "segment",
                                                       "sequence", "native"}:
            raise _err(bad, "change must have exactly: basis, change, native, operation, segment, sequence, type")
        if item["change"] not in CHANGES or item["basis"] not in CHANGE_BASES:
            raise _err(bad, "change and basis must be protocol values")
        if not _int(item["segment"], 0, MAX_SEGMENTS) or not _int(item["sequence"], 1, 10**9):
            raise _err(bad, "segment and sequence must be bounded integers")
        if job.mode != "watch":
            raise _err(bad, "changes need a watch job")
        ops = watch_ops if item["basis"] == "observed" else list_ops
        try:
            entry, ident, sub, _attrs, native = _accept_native(item, job, registry, binding, profile, ops, "change")
        except ProtocolError as exc:
            if exc.code == E.RESULT_INVALID:
                raise _err(bad, exc.detail) from None
            raise
        if not profile.admits_change(item["type"], item["operation"], item["native"]):
            raise _err(bad, "change projection is not supported for its operation by the provider profile")
        stream = (item["type"], sub)
        if item["basis"] == "inferred":
            has_gap = any(g[0] == item["type"] and g[1] == sub and g[2] == "continuity_gap" for g in gaps)
            has_full = any(c[0] == item["type"] and c[1] == sub and c[2] == "full_scan" for c in coverage)
            if not (has_gap and has_full):
                raise _err(bad, "an inferred change needs a continuity gap and a complete relist of its stream")
            if item["segment"] < 1:
                raise _err(bad, "an inferred change belongs to a segment after a continuity gap")
        prev = last.get(stream)
        if prev is not None and (item["sequence"] <= prev[1] or item["segment"] < prev[0]):
            raise _err(bad, "change order within a stream must be strictly increasing")
        last[stream] = (item["segment"], item["sequence"])
        out.append(AcceptedChange(ident, item["type"], item["operation"], item["change"], item["basis"],
                                  item["segment"], item["sequence"], native))
    return out


def _edges(items, job, registry, binding, profile, by_uid):
    bad = E.RELATIONSHIP_REJECTED
    claimed = []
    for item in items:
        if not isinstance(item, dict) or set(item) != {"name", "source", "target", "basis", "evidence"}:
            raise _err(bad, "relationship must have exactly: basis, evidence, name, source, target")
        src, tgt = item["source"], item["target"]
        if not isinstance(src, dict) or set(src) != {"type", "uid"} or \
                not isinstance(tgt, dict) or set(tgt) != {"type", "uid", "name", "namespace"}:
            raise _err(bad, "relationship endpoints are malformed")
        if item["basis"] not in EDGE_BASES or not isinstance(item["evidence"], str) or \
                not EVIDENCE.fullmatch(item["evidence"]):
            raise _err(bad, "relationship basis or evidence is malformed")
        source = by_uid.get((src["type"], src["uid"])) if isinstance(src["uid"], str) else None
        if source is None:
            raise _err(bad, "relationship source is not a resource of this result")
        src_ident, src_sub, _native = source
        entry = registry.entry(src["type"])
        if (item["name"], tgt["type"]) not in {(n, t) for n, t, _c in entry.relationships}:
            raise _err(bad, "relationship is not declared by the registry for the source type")
        target_entry = registry.entry(tgt["type"])
        if tgt["uid"] is not None and (not isinstance(tgt["uid"], str) or not NATIVE_UID.fullmatch(tgt["uid"])):
            raise _err(bad, "relationship target uid is malformed")
        if tgt["name"] is not None and (not isinstance(tgt["name"], str) or not K8S_NAME.fullmatch(tgt["name"])):
            raise _err(bad, "relationship target name is malformed")
        if tgt["uid"] is None and tgt["name"] is None:
            raise _err(bad, "relationship target needs a uid or a name")
        if target_entry.sub_scope_path is None:
            if tgt["namespace"] is not None:
                raise _err(bad, "a cluster-scoped target has no namespace")
            target_sub = None
        else:
            if tgt["namespace"] != src_sub:
                raise _err(bad, "cross-namespace relationships are not accepted")
            if tgt["namespace"] not in job.sub_scopes:
                raise _err(E.RESULT_OUT_OF_SCOPE, "relationship target is outside the job")
            target_sub = tgt["namespace"]
        target_ident = None
        if tgt["uid"] is not None:
            known = by_uid.get((tgt["type"], tgt["uid"]))
            if known is not None:
                target_ident = known[0]
            else:
                try:
                    target_ident = I.make_identity(binding, tgt["type"], tgt["uid"], sub_scope=target_sub,
                                                   sub_scoped=target_entry.sub_scope_path is not None)
                except PlatformError as exc:
                    raise _err(bad, "relationship target identity rejected: " + exc.code) from None
        claimed.append((item, AcceptedEdge(item["name"], src_ident, tgt["type"], target_ident, tgt["name"],
                                           item["basis"], item["evidence"])))
    if not claimed:
        return []
    derived = profile.derive([(t, native) for (t, _uid), (_i, _s, native) in sorted(by_uid.items())])
    derived_keys = {canonical.digest(e) for e in derived}
    seen = set()
    out = []
    for item, edge in claimed:
        key = canonical.digest(item)
        if key not in derived_keys:
            raise _err(bad, "relationship is not derivable from the accepted objects")
        if key in seen:
            raise _err(bad, "duplicate relationship")
        seen.add(key)
        out.append(edge)
    return out


def decode_result(data, job, registry, binding, profile):
    """Parse 0.2 result bytes within the job's output limit and validate them."""
    limits = canonical.Limits(max_bytes=min(job.limits["max_output_bytes"], canonical.CEILING_BYTES))
    try:
        doc = canonical.loads(data, limits)
    except ContractError as exc:
        code = E.RESULT_LIMIT_EXCEEDED if exc.code == CE.DOCUMENT_TOO_LARGE else E.RESULT_INVALID
        raise _err(code, "result is not canonical-profile JSON within the job limit: " + exc.code) from None
    return validate_result(doc, job, registry, binding, profile)


def failed_result(job, reason):
    """A platform-side failed 0.2 result for a job whose adapter produced no acceptable output."""
    if reason not in GAP_REASONS:
        raise _err(E.RESULT_INVALID, "gap reason is not a protocol gap reason")
    d = job.document
    return {"contract_version": PROTOCOL_VERSION, "kind": "result", "job_id": d["job_id"],
            "tenant_id": d["tenant_id"], "binding_id": d["binding_id"], "adapter_id": d["adapter_id"],
            "adapter_version": d["adapter_version"], "manifest_digest": d["manifest_digest"], "status": "failed",
            "resources": [], "coverage": [], "gaps": [{"type": None, "sub_scope": None, "reason": reason}],
            "changes": [], "relationships": [], "diagnostics": {k: 0 for k in DIAGNOSTICS}}
