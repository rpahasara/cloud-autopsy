"""Adapter protocol ``ca-adapter-protocol/0.4``: the restricted relationship-identity increment (CA-MS-06, B-1).

0.4 is 0.3 with one change: a relationship target may name its resource by a canonical resource identifier
(CAR) instead of a native uid. Every other manifest, job and result rule is the 0.3 rule, applied by the same
host code (``protocol_v3``'s version-parametrized internals), and nothing about 0.1, 0.2 or 0.3 changes: a 0.3
document is never accepted here, a 0.4 document is never accepted by 0.3, and ``select_protocol`` is an exact
dispatch with no upgrade, downgrade or fallback. Provisional; synthetic evidence only; not activated in the
worker, the scheduler, an agent or the runtime.

**Relationship targets.** Exactly one of two forms:

* legacy ``{"type", "uid", "name", "namespace"}``: the 0.2/0.3 rules, unchanged (``protocol_v2._edges``);
* canonical ``{"type", "car"}``: ``car`` is a CAR in the ``identity`` grammar (``format_car``/``parse_car``).

A canonical target is accepted only when all of these hold (``resolve_car_target``):

1. ``car`` is a string of at most ``MAX_CAR_BYTES`` UTF-8 bytes that ``identity.parse_car`` accepts (strict,
   canonical, reversible: one spelling per identifier, no alias, no shortened or hashed substitute);
2. its type equals the target ``type``; the relationship is declared by the registry for the source type, and
   the target type is permitted by the manifest (it need not be requested by the job);
3. its provider and partition are the trusted binding's; its scope is the binding scope, or the binding scope
   plus the source's own sub-scope for a sub-scoped type, which must also be one of the job's sub-scopes (no
   cross-namespace or cross-resource-group target, no scope widening);
4. the host, from the trusted binding, rebuilds exactly the same identifier (``identity.make_identity``): the
   host formatter is authoritative and the adapter's spelling must agree with it;
5. the trusted 0.4 profile accepts the native identifier for that type and binding scope
   (``ProviderProfileV4.car_target_native``): a provider-specific check, so that native identifiers that
   contradict the scope (an ARN naming another account, region or partition) are refused. A syntactically
   valid CAR is never trusted on its syntax alone;
6. the target type is not name-based: a CAR carries no generation, so it cannot distinguish incarnations.
   Name-based targets keep the legacy form.

A CAR does not establish tenant authorization: it has no tenant, and the identity it resolves to is always
formed under the trusted binding of the job, so the same CAR under two tenants is two distinct identities
(``ResourceIdentity.key``). Cross-account and cross-provider relationships stay unsupported (rule 3).

**Dangling references.** A canonical target that names no resource of the result is accepted as a reference
(``AcceptedEdge.target`` is the host-formed identity), as the 0.2 rules already accept a legacy uid that names
no resource of the result. A dangling reference does not create a resource and does not establish existence,
connectivity, reachability, health or causation, and coverage is never derived from it. ``dangling(accepted)``
lists them; their later resolution is CA-MS-08 work (see the relationship-identity implementation record).

**Derivation and duplicates.** Every accepted edge must be one the trusted profile derives from the accepted
objects (byte-for-byte in its wire form). Duplicates are refused by accepted identity, not by spelling: a legacy
and a canonical target naming the same resource for the same source and relationship are one edge, refused as
a duplicate. A target resolved to a ``ResourceIdentity`` is compared by that identity alone, so differing
optional target names do not make two edges (F-3). A target unresolved by name (legacy, no uid) is compared by
its name: the 0.2 rules already pin its namespace to the source's sub-scope, which the source identity carries.
A resolved and an unresolved target are never the same edge. Names are never canonical targets.

**Trusted boundary (F-2).** The trusted profile must be a 0.4 profile bound to the binding's partition
(``ProviderProfileV4.bound_partition``). ``bound_scope`` carries no partition, so without this check a profile
bound to another partition with the same account and region would admit native identifiers of that partition
under identities formed in the binding's partition. The shared 0.3 boundary now makes the same comparison; this
0.4 check is kept as an independent second layer (see the implementation record).

**Exact trusted configuration (EBS-1).** Several adapter versions share 0.4, each with its own manifest, registry and
trusted profile. The profile must name the one configuration it was reviewed for
(``ProviderProfileV4.trusted_configuration``), and the job, its manifest and the registry used for validation must be
exactly that one. Whether a result happens to hold a resource type that only one of them knows decides nothing:
empty, failed and partial results are refused in the same way. The 0.3 boundary makes its own, separate comparison.

**Evidence across resources (EBS-2).** ``relationships_observed`` sees one projection at a time. A profile whose
relationship evidence can be contradicted by another resource of the same result says so in
``relationships_consistent``, and a ``complete`` relationships claim over such a contradiction is refused.
"""

import sys

from . import errors as E
from . import identity as I
from . import protocol as P1
from . import protocol_v2 as P2
from . import protocol_v3 as P3
from .errors import PlatformError, ProtocolError

PROTOCOL_VERSION = "ca-adapter-protocol/0.4"
MAX_CAR_BYTES = 1024  # PROVISIONAL: a relationship target CAR (the identity contract allows 4096)
LEGACY_TARGET = ("type", "uid", "name", "namespace")
CANONICAL_TARGET = ("type", "car")

Manifest = P3.Manifest
Job = P3.Job
AcceptedResult = P3.AcceptedResult
AcceptedEdge = P2.AcceptedEdge


class ProviderProfileV4(P3.ProviderProfileV3):
    """Trusted, provider-specific rules for 0.4 results: the 0.3 interface plus ``car_target_native``.

    ``car_target_native(type_key, native_id)``  True when ``native_id`` is a valid native identifier of
                                                ``type_key`` inside this profile's bound scope (default: none)
    ``bound_partition()``                       the partition of the trusted binding this profile was bound to;
                                                ``None`` (default, unbound) is refused
    ``trusted_configuration()``                 the one ``(adapter_id, adapter_version, manifest digest, registry
                                                digest)`` this profile may validate; ``None`` (default) is refused
    ``relationships_consistent(type_key, objects)``  False when the accepted ``(type, native)`` objects contradict
                                                each other about ``type_key``'s relationships (default: True, no
                                                rule across resources)
    """

    protocols = (PROTOCOL_VERSION,)

    def car_target_native(self, type_key, native_id):
        return False

    def bound_partition(self):
        return None

    def trusted_configuration(self):
        return None

    def relationships_consistent(self, type_key, objects):
        return True


def _reject(detail, code=E.RELATIONSHIP_REJECTED):
    return ProtocolError(code, detail)


def decode_manifest(doc, registry):
    """Validate a 0.4 manifest: exactly the 0.3 manifest rules under the 0.4 version."""
    return P3._decode_manifest(doc, registry, PROTOCOL_VERSION)


def authorize_job(manifest, registry, binding, job_id, resource_types, operations, requested_capabilities,
                  sub_scopes=(), limits=None, *, acquisition_scope="cluster", mode="scan", watch_window_ms=0,
                  grant=None, actor_policy="withhold", time_window=None, expected_manifest_digest=None):
    """Build a 0.4 job: exactly the 0.3 authorization rules under the 0.4 version and a 0.4 manifest."""
    return P3._authorize_job(PROTOCOL_VERSION, manifest, registry, binding, job_id, resource_types, operations,
                             requested_capabilities, sub_scopes, limits, acquisition_scope=acquisition_scope,
                             mode=mode, watch_window_ms=watch_window_ms, grant=grant, actor_policy=actor_policy,
                             time_window=time_window, expected_manifest_digest=expected_manifest_digest)


def decode_job(doc, manifest, registry, binding, grant=None):
    """Re-validate an untrusted 0.4 job: exactly the 0.3 job rules under the 0.4 version."""
    return P3._decode_job(PROTOCOL_VERSION, doc, manifest, registry, binding, grant=grant)


def resolve_car_target(car, type_key, registry, binding, job_sub_scopes, source_sub, native_ok):
    """The host identity of a canonical relationship target (rules 1 and 3 to 6 of the module docstring), or a
    ``ProtocolError``. ``native_ok(type_key, native_id)`` is the trusted provider check. Pure."""
    if not isinstance(car, str) or not isinstance(type_key, str):
        raise _reject("relationship target fields are strings")
    try:
        size = len(car.encode("utf-8"))
    except UnicodeEncodeError:
        raise _reject("relationship target car rejected: identity_text_invalid") from None
    if size > MAX_CAR_BYTES:
        raise _reject(f"relationship target car exceeds {MAX_CAR_BYTES} bytes")
    try:
        provider, partition, scope, car_type, native = I.parse_car(car)
    except PlatformError as exc:
        raise _reject("relationship target car rejected: " + exc.code) from None
    if car_type != type_key:
        raise _reject("relationship target type does not agree with the car type")
    if type_key not in registry.types:
        raise _reject("relationship target type is not registered")
    entry = registry.entry(type_key)
    if provider != binding.provider or partition != binding.partition:
        raise _reject("relationship target provider or partition is outside the binding", E.RESULT_OUT_OF_SCOPE)
    if entry.name_based:
        raise _reject("a name-based target has no generation in a car; use the legacy target form")
    sub_scoped = entry.sub_scope_path is not None
    if not sub_scoped:
        if scope != binding.scope:
            raise _reject("relationship target scope is outside the binding", E.RESULT_OUT_OF_SCOPE)
        sub = None
    else:
        if len(scope) != len(binding.scope) + 1 or scope[:-1] != binding.scope:
            raise _reject("relationship target scope is outside the binding", E.RESULT_OUT_OF_SCOPE)
        sub = scope[-1]
        if sub != source_sub:
            raise _reject("cross-sub-scope relationships are not accepted")
        if sub not in job_sub_scopes:
            raise _reject("relationship target is outside the job", E.RESULT_OUT_OF_SCOPE)
    try:
        ident = I.make_identity(binding, type_key, native, sub_scope=sub, sub_scoped=sub_scoped,
                                case_insensitive=entry.case_insensitive)
    except PlatformError as exc:
        raise _reject("relationship target identity rejected: " + exc.code) from None
    if ident.car != car:
        raise _reject("relationship target car is not the host's canonical identifier for the binding")
    if not native_ok(type_key, native):
        raise _reject("relationship target native identifier is not valid for its type and the binding scope")
    return ident


def _target_shape(item):
    bad = E.RELATIONSHIP_REJECTED
    P3._exact(item, ("name", "source", "target", "basis", "evidence"), bad, "shape_invalid", "relationship")
    P3._exact(item["source"], ("type", "uid"), bad, "shape_invalid", "relationship source")
    target = item["target"]
    if not isinstance(target, dict):
        raise _reject("relationship target must be an object")
    if set(target) == set(LEGACY_TARGET):
        return "legacy"
    if set(target) == set(CANONICAL_TARGET):
        if not P3._strs(item["name"], item["basis"], item["evidence"], item["source"]["type"],
                        item["source"]["uid"], target["type"], target["car"]):
            raise _reject("relationship fields are strings")
        return "canonical"
    raise _reject("relationship target must have exactly one form: {type, uid, name, namespace} or {type, car}")


def _edge_key(edge):
    """Duplicate key of an accepted edge: the target identity when resolved (optional names ignored), else the
    target name (an unresolved reference by name)."""
    if edge.target is not None:
        return (edge.name, edge.source.key(), edge.target_type, "identity", edge.target.key())
    return (edge.name, edge.source.key(), edge.target_type, "name", edge.target_name)


def _edges(items, job, manifest, registry, binding, profile, by_uid):
    """The 0.4 edge rule: legacy targets through the 0.2 rules, canonical targets through
    ``resolve_car_target``; derivation and identity-level duplicates over both."""
    forms = [_target_shape(item) for item in items]
    legacy = [item for item, form in zip(items, forms) if form == "legacy"]
    P3._edge_shapes(legacy)
    accepted = list(P2._edges(legacy, job, registry, binding, profile, by_uid)) if legacy else []
    claimed = []
    for item in (i for i, form in zip(items, forms) if form == "canonical"):
        src, tgt = item["source"], item["target"]
        if item["basis"] not in P2.EDGE_BASES or not P2.EVIDENCE.fullmatch(item["evidence"]):
            raise _reject("relationship basis or evidence is malformed")
        source = by_uid.get((src["type"], src["uid"]))
        if source is None:
            raise _reject("relationship source is not a resource of this result")
        src_ident, src_sub, _native = source
        if (item["name"], tgt["type"]) not in {(n, t) for n, t, _c in registry.entry(src["type"]).relationships}:
            raise _reject("relationship is not declared by the registry for the source type")
        if tgt["type"] not in manifest.resource_types:
            raise _reject("relationship target type is not permitted by the manifest")
        ident = resolve_car_target(tgt["car"], tgt["type"], registry, binding, job.sub_scopes, src_sub,
                                   profile.car_target_native)
        known = by_uid.get((tgt["type"], I.parse_car(ident.car)[4]))
        target = known[0] if known is not None and known[0].car == ident.car else ident
        claimed.append((item, AcceptedEdge(item["name"], src_ident, tgt["type"], target, None, item["basis"],
                                           item["evidence"])))
    seen = {_edge_key(e) for e in accepted}
    if len(seen) != len(accepted):
        raise _reject("duplicate relationship")
    for _item, edge in claimed:
        key = _edge_key(edge)
        if key in seen:
            raise _reject("duplicate relationship")
        seen.add(key)
    if claimed:
        derived = profile.derive([(t, native) for (t, _uid), (_i, _s, native) in sorted(by_uid.items())])
        derived_keys = {P3.canonical.digest(e) for e in derived}
        for item, _edge in claimed:
            if P3.canonical.digest(item) not in derived_keys:
                raise _reject("relationship is not derivable from the accepted objects")
    order = {id(item): n for n, item in enumerate(items)}
    by_item = dict(zip((id(i) for i in legacy), accepted))
    by_item.update((id(item), edge) for item, edge in claimed)
    return [by_item[k] for k in sorted(by_item, key=order.__getitem__)]


def _partition_boundary(binding, profile):
    """F-2: the trusted 0.4 profile is bound to the binding's partition (``bound_scope`` has none)."""
    if not isinstance(profile, ProviderProfileV4):
        raise ProtocolError(E.RESULT_INVALID, "a trusted 0.4 provider profile is required")
    if profile.bound_partition() != binding.partition:
        raise P3._refuse(E.RESULT_INVALID, "binding_inconsistent", "profile is not bound to the binding's partition")


def _exact_configuration(job, registry, profile):
    """EBS-1: the job (whose manifest the shared rules already compared) and the registry are exactly the ones the
    trusted profile was reviewed for."""
    d, expected = job.document, profile.trusted_configuration()
    stated = (d["adapter_id"], d["adapter_version"], d["manifest_digest"], d["registry_digest"])
    if expected is None or stated != expected or registry.digest != d["registry_digest"]:
        raise P3._refuse(E.RESULT_INVALID, "binding_inconsistent",
                         "profile, adapter version, manifest and registry are not one trusted configuration")


def _evidence_across_resources(doc, accepted, profile):
    """EBS-2: no complete relationships claim over resources that contradict each other."""
    objects = [(r["type"], r["native"]) for r in doc["resources"]]
    for type_key, _sub, capability, outcome, _basis in accepted.coverage:
        if (capability, outcome) == ("relationships", "complete") and \
                not profile.relationships_consistent(type_key, objects):
            raise P3._refuse(E.RESULT_INVALID, "coverage_outcome_invalid",
                             "complete relationships are contradicted by another resource of the result")


def validate_result(doc, job, manifest, registry, binding, profile):
    """Accept a 0.4 result only inside its job, manifest, registry, binding and the trusted 0.4 profile."""
    def boundary(trusted_binding, trusted_profile):
        _partition_boundary(trusted_binding, trusted_profile)
        _exact_configuration(job, registry, trusted_profile)

    accepted = P3._validate_result(PROTOCOL_VERSION, doc, job, manifest, registry, binding, profile,
                                   relationships=_edges, boundary=boundary)
    _evidence_across_resources(doc, accepted, profile)
    return accepted


def decode_result(data, job, manifest, registry, binding, profile):
    """Parse 0.4 result bytes within the job's output limit (the 0.3 canonical profile) and validate them."""
    return validate_result(P3._parse_result(data, job), job, manifest, registry, binding, profile)


def failed_result(job, reason):
    """A platform-side failed 0.4 result for a job whose adapter produced no acceptable output."""
    return P3._failed_result(PROTOCOL_VERSION, job, reason)


def dangling(accepted):
    """The accepted edges whose target names no resource of the result: references, never resources."""
    present = {r.identity.key() for r in accepted.resources}
    return tuple(e for e in accepted.relationships if e.target is not None and e.target.key() not in present)


_PROTOCOLS = (P1.PROTOCOL_VERSION, P2.PROTOCOL_VERSION, P3.PROTOCOL_VERSION, PROTOCOL_VERSION)


def select_protocol(doc):
    """Exact dispatch on ``contract_version`` across 0.1 to 0.4: no upgrade, downgrade or fallback."""
    version = doc.get("contract_version") if isinstance(doc, dict) else None
    if version not in _PROTOCOLS:
        raise ProtocolError(E.PROTOCOL_VERSION_MISMATCH, "unsupported protocol version")
    return {P1.PROTOCOL_VERSION: P1, P2.PROTOCOL_VERSION: P2, P3.PROTOCOL_VERSION: P3,
            PROTOCOL_VERSION: sys.modules[__name__]}[version]
