"""Adapter protocol ``ca-adapter-protocol/0.1`` (CA-MS-03, ING-001). Provisional, unreviewed, additive.

Three documents, each a canonical-profile JSON object with ``contract_version`` and ``kind``:

``adapter-manifest``  what an adapter is and may do: ``adapter_id``, ``adapter_version``, ``provider``,
                      ``partitions``, the ``registry`` it was written against (ID and digest),
                      ``resource_types``, ``operations`` (the exhaustive read-operation allowlist),
                      ``required_permissions``, ``event_sources``, ``limits``, ``sensitive_fields`` and
                      ``dependencies``. A manifest is bound to its canonical digest.
``job``               one authorized acquisition: tenant, binding, the manifest digest and registry
                      digest it was authorized against, partition and binding scope, the sub-scopes,
                      resource types and operations requested, and limits no larger than the manifest's.
``result``            what came back: resources (type, operation, native object), coverage claims
                      (basis ``full_scan``, ``event_continuity`` or ``sampled``), typed gaps, and a status
                      of ``complete``, ``partial`` or ``failed``.

Compatibility is exact-version: any other ``contract_version`` is ``protocol_version_mismatch``; a job is
only valid against the manifest digest and registry digest it names. A result is accepted only when
every resource, coverage claim and gap stays inside the originating job's tenant, binding, sub-scopes,
resource types, operations and limits. Identities of accepted resources are derived from the trusted
binding (``registry.extract``), never from fields an adapter supplies.

Historical acquisition contracts (``ca-acquisition-batch`` 0.1-0.3, contract profiles 1-5) are
unchanged; this protocol is separately versioned and is not part of any evidence contract profile.
Coverage claims here are adapter assertions recorded for later checking, not verified coverage.
"""

import re
from dataclasses import dataclass

from ..contracts import canonical
from ..contracts import errors as CE
from ..contracts.errors import ContractError
from . import errors as E
from . import identity as I
from . import registry as R
from .errors import PlatformError, ProtocolError

PROTOCOL_VERSION = "ca-adapter-protocol/0.1"
COVERAGE_BASES = ("event_continuity", "full_scan", "sampled")
GAP_REASONS = ("adapter_error", "api_unavailable", "limit_reached", "permission_denied", "throttled", "timeout")
STATUSES = ("complete", "failed", "partial")
COVERAGE_ASSERTION = "adapter_asserted"  # coverage claims are the adapter's assertion, never verified here
DEPENDENCIES = ("python-stdlib",)  # F-1: no third-party adapter dependency may be declared
CEILINGS = {"max_resources": 10_000, "max_output_bytes": canonical.CEILING_BYTES, "max_runtime_ms": 600_000}
MAX_ITEMS = 256  # PROVISIONAL: list lengths in manifests and jobs

ADAPTER_ID = re.compile(r"[a-z0-9][a-z0-9._-]{0,63}", re.ASCII)
SEMVER = re.compile(r"(0|[1-9][0-9]{0,5})\.(0|[1-9][0-9]{0,5})\.(0|[1-9][0-9]{0,5})", re.ASCII)
PERMISSION = re.compile(r"[A-Za-z0-9][A-Za-z0-9*:._/-]{0,127}", re.ASCII)

_MANIFEST = ("contract_version", "kind", "adapter_id", "adapter_version", "provider", "partitions", "registry",
             "resource_types", "operations", "required_permissions", "event_sources", "limits",
             "sensitive_fields", "dependencies")
_JOB = ("contract_version", "kind", "job_id", "tenant_id", "binding_id", "adapter_id", "adapter_version",
        "manifest_digest", "registry_digest", "partition", "scope", "sub_scopes", "resource_types", "operations",
        "limits")
_RESULT = ("contract_version", "kind", "job_id", "tenant_id", "binding_id", "adapter_id", "adapter_version",
           "manifest_digest", "status", "resources", "coverage", "gaps")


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


def _strings(value, what, invalid, pattern=None, minimum=0, maximum=MAX_ITEMS):
    if not isinstance(value, list) or not minimum <= len(value) <= maximum:
        raise _err(invalid, f"{what} must be an array of {minimum}..{maximum} strings")
    for item in value:
        if not isinstance(item, str) or (pattern is not None and not pattern.fullmatch(item)):
            raise _err(invalid, f"{what} has a malformed entry")
    if len(set(value)) != len(value):
        raise _err(invalid, f"{what} has duplicate entries")
    return tuple(value)


def _limits(value, invalid, ceilings):
    if not isinstance(value, dict) or set(value) != set(CEILINGS):
        raise _err(invalid, "limits must have exactly: " + ", ".join(sorted(CEILINGS)))
    for name, ceiling in ceilings.items():
        v = value[name]
        if isinstance(v, bool) or not isinstance(v, int) or not 1 <= v <= ceiling:
            raise _err(invalid, f"limits.{name} must be an integer in 1..{ceiling}")
    return dict(value)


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
    limits: dict


def decode_manifest(doc, registry):
    """Validate a manifest against the registry it names; return a ``Manifest`` bound to its digest."""
    bad = E.MANIFEST_INVALID
    _envelope(doc, "adapter-manifest", _MANIFEST, bad)
    if not isinstance(doc["adapter_id"], str) or not ADAPTER_ID.fullmatch(doc["adapter_id"]):
        raise _err(bad, "adapter_id is malformed")
    if not isinstance(doc["adapter_version"], str) or not SEMVER.fullmatch(doc["adapter_version"]):
        raise _err(bad, "adapter_version must be MAJOR.MINOR.PATCH")
    provider = doc["provider"]
    if not isinstance(provider, str) or not I.PROVIDER.fullmatch(provider):
        raise _err(bad, "provider is malformed")
    partitions = _strings(doc["partitions"], "partitions", bad, minimum=1)
    for p in partitions:
        try:
            I.encode_component(p, "partition")
        except PlatformError:
            raise _err(bad, "partitions has a malformed entry") from None
    reg = doc["registry"]
    if not isinstance(reg, dict) or set(reg) != {"registry_id", "registry_digest"}:
        raise _err(bad, "registry must have exactly: registry_digest, registry_id")
    if (reg["registry_id"], reg["registry_digest"]) != (registry.registry_id, registry.digest):
        raise _err(E.REGISTRY_BINDING_MISMATCH, "manifest was written against another registry")
    types = _strings(doc["resource_types"], "resource_types", bad, minimum=1)
    allowed_ops = set()
    for t in types:
        try:
            entry = registry.entry(t)
        except PlatformError:
            raise _err(bad, "resource_types names an unregistered type") from None
        if entry.provider != provider:
            raise _err(bad, "resource type belongs to another provider")
        allowed_ops.update(entry.operations)
    operations = _strings(doc["operations"], "operations", bad, R.OPERATION, minimum=1)
    if not set(operations) <= allowed_ops:
        raise _err(bad, "operations must be registry acquisition operations of the declared types")
    _strings(doc["required_permissions"], "required_permissions", bad, PERMISSION)
    events = _strings(doc["event_sources"], "event_sources", bad, R.OPERATION)
    if not set(events) <= set(operations):
        raise _err(bad, "event_sources must be declared operations")
    limits = _limits(doc["limits"], bad, CEILINGS)
    sensitive = _strings(doc["sensitive_fields"], "sensitive_fields", bad)
    declared_sensitive = {f"{t}#{path}" for t in types for path, _ in registry.entry(t).sensitive}
    if not set(sensitive) <= declared_sensitive:
        raise _err(bad, "sensitive_fields must name registry sensitive fields of the declared types")
    deps = _strings(doc["dependencies"], "dependencies", bad)
    if not set(deps) <= set(DEPENDENCIES):
        raise _err(bad, "dependencies may only be: " + ", ".join(DEPENDENCIES))
    try:
        digest = canonical.digest(doc)
    except ContractError:
        raise _err(bad, "manifest is not canonical-profile JSON") from None
    return Manifest(doc, digest, doc["adapter_id"], doc["adapter_version"], provider, partitions, types,
                    operations, limits)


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


def _authorize(manifest, registry, binding, resource_types, operations, sub_scopes, limits):
    """Every authorization invariant of a job, shared by ``authorize_job`` and ``decode_job``.

    A job is authorized only when its binding is a trusted ``Binding`` of the manifest's provider and of a
    partition the manifest serves, the manifest was written against this registry, and every requested
    type, operation, sub-scope and limit is inside the manifest, the registry and the binding.
    """
    deny = E.JOB_NOT_AUTHORIZED
    if not isinstance(binding, I.Binding):
        raise _err(deny, "a trusted binding is required")
    written_against = manifest.document["registry"]
    if (written_against["registry_id"], written_against["registry_digest"]) != (registry.registry_id, registry.digest):
        raise _err(E.REGISTRY_BINDING_MISMATCH, "manifest was written against another registry")
    if binding.provider != manifest.provider or binding.partition not in manifest.partitions:
        raise _err(deny, "binding provider or partition is not served by this adapter")
    if not resource_types or not set(resource_types) <= set(manifest.resource_types):
        raise _err(deny, "resource types are not declared by the manifest")
    requested_ops = set()
    for t in resource_types:
        requested_ops.update(registry.entry(t).operations)
    if not operations or not set(operations) <= (set(manifest.operations) & requested_ops):
        raise _err(deny, "operations are not allowlisted for these resource types")
    if not set(sub_scopes) <= binding.sub_scopes:
        raise _err(deny, "sub-scopes are not authorized by the binding")
    if not sub_scopes and any(registry.entry(t).sub_scope_path is not None for t in resource_types):
        raise _err(deny, "sub-scoped resource types need at least one sub-scope")
    return _limits(limits, deny, manifest.limits)


def authorize_job(manifest, registry, binding, job_id, resource_types, operations, sub_scopes=(), limits=None,
                  expected_manifest_digest=None):
    """Build a job only if everything requested is inside the manifest, registry and trusted binding."""
    if expected_manifest_digest is not None and manifest.digest != expected_manifest_digest:
        raise _err(E.MANIFEST_DIGEST_MISMATCH, "manifest digest differs from the approved digest")
    resource_types, operations, sub_scopes = tuple(resource_types), tuple(operations), tuple(sub_scopes)
    limits = dict(manifest.limits) if limits is None else limits
    _authorize(manifest, registry, binding, resource_types, operations, sub_scopes, limits)
    document = {"contract_version": PROTOCOL_VERSION, "kind": "job", "job_id": job_id,
                "tenant_id": binding.tenant_id, "binding_id": binding.binding_id, "adapter_id": manifest.adapter_id,
                "adapter_version": manifest.adapter_version, "manifest_digest": manifest.digest,
                "registry_digest": registry.digest, "partition": binding.partition, "scope": list(binding.scope),
                "sub_scopes": sorted(sub_scopes), "resource_types": sorted(resource_types),
                "operations": sorted(operations), "limits": dict(limits)}
    return decode_job(document, manifest, registry, binding)


def decode_job(doc, manifest, registry, binding):
    """Re-validate an untrusted job document against the manifest, registry and binding it must come from.

    Every ``authorize_job`` invariant is checked again here (``_authorize``), so a job read back from storage
    is refused before any adapter runs; nothing relies on result validation to catch an unauthorized job.
    """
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
    types = _strings(doc["resource_types"], "resource_types", bad, minimum=1)
    ops = _strings(doc["operations"], "operations", bad, minimum=1)
    subs = _strings(doc["sub_scopes"], "sub_scopes", bad)
    limits = _authorize(manifest, registry, binding, types, ops, subs, doc["limits"])
    return Job(doc, doc["job_id"], doc["tenant_id"], doc["binding_id"], types, ops, subs, limits, manifest.digest)


@dataclass(frozen=True)
class AcceptedResource:
    identity: I.ResourceIdentity
    type_key: str
    operation: str
    attributes: dict
    native: dict  # sanitized: registry sensitive fields dropped or digested


@dataclass(frozen=True)
class AcceptedResult:
    """A result accepted inside its job. Coverage here is what the adapter asserts, never verified coverage.

    ``complete_coverage_asserted`` is true only for a ``complete`` result (non-sampled coverage of every
    requested scope and no gap); a ``partial`` or ``failed`` result never asserts complete coverage.
    ``coverage_verified`` is always false: no CA-MS-03 component verifies an adapter's coverage claims.
    """
    job_id: str
    status: str
    resources: tuple
    coverage: tuple  # ((type, sub_scope, basis), ...) adapter claims, not verified coverage
    gaps: tuple      # ((type, sub_scope, reason), ...)
    coverage_assertion: str = COVERAGE_ASSERTION
    coverage_verified: bool = False

    @property
    def complete_coverage_asserted(self):
        return self.status == "complete"


def _scope_value(value, job, entry, what):
    if entry.sub_scope_path is None:
        if value is not None:
            raise _err(E.RESULT_OUT_OF_SCOPE, f"{what} names a sub-scope for a type without one")
        return None
    if value not in job.sub_scopes:
        raise _err(E.RESULT_OUT_OF_SCOPE, f"{what} sub-scope is outside the job")
    return value


def validate_result(doc, job, registry, binding):
    """Accept a result only inside the originating job; derive identities from the trusted binding."""
    bad = E.RESULT_INVALID
    _envelope(doc, "result", _RESULT, bad)
    expected = job.document
    for name in ("job_id", "tenant_id", "binding_id", "adapter_id", "adapter_version", "manifest_digest"):
        if doc[name] != expected[name]:
            raise _err(E.RESULT_JOB_MISMATCH, f"{name} differs from the originating job")
    if (binding.tenant_id, binding.binding_id) != (job.tenant_id, job.binding_id):
        raise _err(E.RESULT_JOB_MISMATCH, "binding differs from the originating job")
    if doc["status"] not in STATUSES:
        raise _err(bad, "status must be complete, partial or failed")
    for name in ("resources", "coverage", "gaps"):
        if not isinstance(doc[name], list):
            raise _err(bad, f"{name} must be an array")
    if len(doc["resources"]) > job.limits["max_resources"]:
        raise _err(E.RESULT_LIMIT_EXCEEDED, "more resources than the job allows")

    resources, keys = [], set()
    for item in doc["resources"]:
        if not isinstance(item, dict) or set(item) != {"type", "operation", "native"}:
            raise _err(bad, "resource must have exactly: native, operation, type")
        type_key = item["type"]
        if type_key not in job.resource_types:
            raise _err(E.RESULT_OUT_OF_SCOPE, "resource type was not requested by the job")
        entry = registry.entry(type_key)
        if item["operation"] not in job.operations or item["operation"] not in entry.operations:
            raise _err(E.RESULT_OUT_OF_SCOPE, "resource came from an operation the job did not allow")
        try:
            ident = registry.extract(binding, type_key, item["native"])
        except PlatformError as exc:
            code = E.RESULT_OUT_OF_SCOPE if exc.code == E.IDENTITY_SCOPE_VIOLATION else bad
            raise _err(code, "resource identity rejected: " + exc.code) from None
        if entry.sub_scope_path is not None and I.parse_car(ident.car)[2][-1] not in job.sub_scopes:
            raise _err(E.RESULT_OUT_OF_SCOPE, "resource sub-scope is outside the job")
        if ident.key() in keys:
            raise _err(bad, "duplicate resource identity in one result")
        keys.add(ident.key())
        try:
            attributes = registry.normalize(type_key, item["native"])
            native = registry.sanitize(type_key, item["native"])
        except PlatformError as exc:
            raise _err(bad, "resource attributes rejected: " + exc.code) from None
        resources.append(AcceptedResource(ident, type_key, item["operation"], attributes, native))

    coverage, seen = [], set()
    for item in doc["coverage"]:
        if not isinstance(item, dict) or set(item) != {"type", "sub_scope", "basis"}:
            raise _err(bad, "coverage must have exactly: basis, sub_scope, type")
        if item["type"] not in job.resource_types:
            raise _err(E.RESULT_OUT_OF_SCOPE, "coverage claimed for a type the job did not request")
        sub = _scope_value(item["sub_scope"], job, registry.entry(item["type"]), "coverage")
        if item["basis"] not in COVERAGE_BASES:
            raise _err(bad, "coverage basis must be full_scan, event_continuity or sampled")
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

    for t, s, _basis in coverage:
        for gap_type, gap_sub, _reason in gaps:
            if (gap_type in (None, t)) and (gap_sub == s or (gap_type is None and gap_sub is None)):
                raise _err(bad, "coverage is claimed for a scope that the result also reports as a gap")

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
    elif resources or coverage or not gaps:
        raise _err(bad, "failed result carries no resources or coverage and at least one gap")
    return AcceptedResult(job.job_id, status, tuple(resources), tuple(coverage), tuple(gaps))


def decode_result(data, job, registry, binding):
    """Parse result bytes within the job's output limit and validate them."""
    limits = canonical.Limits(max_bytes=min(job.limits["max_output_bytes"], canonical.CEILING_BYTES))
    try:
        doc = canonical.loads(data, limits)
    except ContractError as exc:
        code = E.RESULT_LIMIT_EXCEEDED if exc.code == CE.DOCUMENT_TOO_LARGE else E.RESULT_INVALID
        raise _err(code, "result is not canonical-profile JSON within the job limit: " + exc.code) from None
    return validate_result(doc, job, registry, binding)


def failed_result(job, reason):
    """A platform-side failed result for a job whose adapter produced no acceptable output."""
    if reason not in GAP_REASONS:
        raise _err(E.RESULT_INVALID, "gap reason is not a protocol gap reason")
    d = job.document
    return {"contract_version": PROTOCOL_VERSION, "kind": "result", "job_id": d["job_id"],
            "tenant_id": d["tenant_id"], "binding_id": d["binding_id"], "adapter_id": d["adapter_id"],
            "adapter_version": d["adapter_version"], "manifest_digest": d["manifest_digest"], "status": "failed",
            "resources": [], "coverage": [], "gaps": [{"type": None, "sub_scope": None, "reason": reason}]}
