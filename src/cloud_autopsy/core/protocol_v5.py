"""Adapter protocol ``ca-adapter-protocol/0.5``: host-assigned identities, accepted through one invocation only.

Provisional; synthetic evidence only; not activated in the worker, the scheduler, an agent or the runtime. Manifest,
job and result keep the fields of the previous version, and every rule not named here is that version's rule, applied
by the same unmodified host code. Nothing about earlier versions changes, and ``select_protocol`` is an exact
dispatch with no upgrade, downgrade or fallback. This module names no provider.

**Registry.** Only ``ca-resource-registry/0.3`` (``registry_v3``). A live compatibility view exists only inside one
call of this module. ``Manifest`` and ``Job`` are this version's own types. They hold canonical bytes, hand out a
fresh copy of the document, and expose no object of an earlier version.

**Owner-scoped types.** Their identity is formed by the host: the leading part of the trusted binding's scope, the
name, and ``acquisition_generation``. The trusted profile must name the type with an exact rule
(``ProviderProfileV5.host_identity``) and the registry must declare it (``identity_rules``). Such a type supports no
claim over time: no operation under ``changes`` or ``relationships`` in a manifest (the empty declaration reports the
capability as unsupported), no ``changes`` in a job that names it, no change and no edge that names it in a result.
An event of a job for other types may mention one only inside provider content, which the trusted profile judges.

**Acceptance.** There is deliberately no public function here that validates or decodes a result. A result names its
job, but not the attempt that produced it, so bytes are accepted only by ``invocation_v5.InvocationLedger``, through
the invocation that captured them. ``coverage_verified`` stays false: structural acceptance is not provider evidence.
"""

import base64
import re
import sys
from collections.abc import Iterator, KeysView, ValuesView
from dataclasses import dataclass, field
from types import MappingProxyType

from ..contracts import canonical
from ..contracts.errors import ContractError
from . import errors as E
from . import identity as I
from . import protocol_v2 as P2
from . import protocol_v3 as P3
from . import protocol_v4 as P4
from . import registry_v3 as R3
from .errors import ProtocolError

PROTOCOL_VERSION = "ca-adapter-protocol/0.5"
GENERATION_ALGORITHM = "ca-host-generation-sha256/0.1"
GENERATION_PREFIX = "a1."
NO_CLAIM_CAPABILITIES = ("changes", "relationships")  # never supported for an owner-scoped type
_MODULE = sys.modules[__name__]


class _Sealed:
    """A 0.5 document: canonical bytes, digest and a few plain fields. What an older host reads from its own objects
    (``document``, ``base``, ``limits`` and so on) is refused. ``document`` too: the older builders of a failed result
    need nothing else from a job."""

    __slots__ = ()

    def to_document(self):
        """A fresh copy; changing it changes nothing here."""
        return canonical.loads(self.encoded)

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        raise ProtocolError(E.PROTOCOL_VERSION_MISMATCH, "a 0.5 object is usable only by the 0.5 host")


@dataclass(frozen=True)
class Manifest(_Sealed):
    encoded: bytes = field(repr=False)
    digest: str
    adapter_id: str
    adapter_version: str
    provider: str


@dataclass(frozen=True)
class Job(_Sealed):
    """An authorized 0.5 job. ``digest`` covers the whole document: every type, operation, capability and limit."""
    encoded: bytes = field(repr=False)
    digest: str
    job_id: str
    tenant_id: str
    binding_id: str


class ProviderProfileV5(P4.ProviderProfileV4):
    """Trusted, provider-specific rules for 0.5 results: the previous interface plus three methods.

    ``for_binding(binding)``            this profile bound to one trusted binding; ``ValueError`` when it does not fit
    ``host_identity(type_key)``         ``None`` (default), or exactly ``(leading scope segments, generation rule)``
                                        for a type whose identity the host forms in the owner's scope
    ``admits_session(binding, session)``  does the credential session, as observed by the trusted issuer, belong to
                                        this binding? ``session`` maps names to strings that only the profile
                                        interprets. Only ``True`` admits; the default refuses

    Only ``for_binding`` may raise to say no. Attributes and answers are ``None``, ``bool``, ``int``, ``str``, a
    compiled pattern or its match, the trusted binding, or a ``tuple``, ``list``, ``set``, ``frozenset`` or ``dict``
    of these. At the top also an iterator, a view of keys or values, or a read-only ``dict``. Subclasses are not.
    Anything else, and anything a method raises, means that the profile could not judge; its text is never shown.
    """

    protocols = (PROTOCOL_VERSION,)

    def for_binding(self, binding):
        raise ValueError("the profile cannot be bound")

    def host_identity(self, type_key):
        return None

    def admits_session(self, binding, session):
        return False


class _ProfileFailure(Exception):
    """The trusted profile could not answer. Always this fixed text: what the profile raised may quote native values,
    references or the session, also when it is a typed platform error. It is not one itself, so that no host rule
    takes it for a refusal of the evidence."""

    def __init__(self):
        super().__init__("the trusted profile could not answer")


_SCALARS = frozenset({bool, int, str, type(None), re.Pattern, re.Match, I.Binding})
_GROUPS = frozenset({tuple, list, set, frozenset})


def _ask(call, *args):
    """Call into the trusted profile. Nothing it raises gets out, neither as text nor as the context of another
    exception. Running out of memory is no answer and stays what it is, without its text."""
    try:
        return call(*args)
    except MemoryError:
        failed = MemoryError
    except Exception:  # noqa: BLE001 - see above
        failed = _ProfileFailure
    raise failed()


def _plain(value):
    """``value`` when it is made of plain values down to the last one, so that no later use of it runs foreign code.
    Everything lazy is read here, where an exception is still the profile's."""
    if isinstance(value, (Iterator, KeysView, ValuesView)):
        value = list(value)
    elif type(value) is MappingProxyType:
        value = dict(value)  # what is behind it may be a subclass
    if type(value) in _GROUPS:
        for item in value:
            if _plain(item) is not item:
                raise TypeError("lazy and read-only values are copied only at the top")
    elif type(value) is dict:
        _plain(list(value.items()))
    elif type(value) not in _SCALARS:
        raise TypeError("not a plain value")
    return value


def _answer(call, *args):
    return _plain(call(*args))


def _attribute(profile, name):
    value = getattr(profile, name)
    return value if callable(value) else _plain(value)


class _GuardedProfile(ProviderProfileV5):
    """The trusted profile as the host's rules see it: every attribute and every call goes through ``_ask``."""

    def __init__(self, profile):
        object.__setattr__(self, "_inner", profile)

    def __getattribute__(self, name):
        if name.startswith("__"):
            return object.__getattribute__(self, name)
        value = _ask(_attribute, object.__getattribute__(self, "_inner"), name)
        return (lambda *args: _ask(_answer, value, *args)) if callable(value) else value


def _guarded(profile):
    """Only a 0.5 profile is wrapped; anything else stays what it is and is refused by the checks."""
    return _GuardedProfile(profile) if isinstance(profile, ProviderProfileV5) and \
        type(profile) is not _GuardedProfile else profile


def _registry(registry):
    if type(registry) is not R3.RegistryV3:
        raise ProtocolError(E.REGISTRY_BINDING_MISMATCH, "a 0.3 registry is required")
    return registry


def _snapshot(doc, code, what):
    """Canonical bytes of an untrusted document and a private copy, so that a later change by the caller is moot."""
    try:
        encoded = canonical.canonical_bytes(doc)
        return encoded, canonical.loads(encoded)
    except ContractError:
        raise P3._refuse(code, "shape_invalid", f"{what} is not canonical-profile JSON") from None


def _manifest_rules(inner, registry):
    for type_key in inner.resource_types:
        if registry.owner_scoped(type_key) and \
                any(inner.capabilities[type_key].get(cap) for cap in NO_CLAIM_CAPABILITIES):
            raise P3._refuse(E.MANIFEST_INVALID, "capability_invalid",
                             "an owner-scoped type supports neither changes nor relationships")
    return inner


def _job_rules(inner, registry):
    if any(registry.owner_scoped(t) for t in inner.resource_types) and \
            any(cap == "changes" for _type, cap in inner.requested_capabilities):
        raise P3._refuse(E.JOB_NOT_AUTHORIZED, "capability_invalid",
                         "a job that names an owner-scoped type may not request changes")
    return inner


def _inner_manifest(manifest, registry, view):
    if type(manifest) is not Manifest:
        raise P3._refuse(E.JOB_NOT_AUTHORIZED, "shape_invalid", "a 0.5 manifest is required")
    return _manifest_rules(P3._decode_manifest(manifest.to_document(), view, PROTOCOL_VERSION), registry)


def _seal_job(document):
    encoded = canonical.canonical_bytes(document)
    return Job(encoded, canonical.digest(document), document["job_id"], document["tenant_id"],
               document["binding_id"])


def decode_manifest(doc, registry):
    """Validate a 0.5 manifest against its 0.3 registry: the shared manifest rules plus the owner-scoped rule."""
    registry = _registry(registry)
    encoded, copy = _snapshot(doc, E.MANIFEST_INVALID, "manifest")
    with registry._view() as view:
        inner = _manifest_rules(P3._decode_manifest(copy, view, PROTOCOL_VERSION), registry)
        return Manifest(encoded, inner.digest, inner.adapter_id, inner.adapter_version, inner.provider)


def authorize_job(manifest, registry, binding, job_id, resource_types, operations, requested_capabilities,
                  sub_scopes=(), limits=None, *, acquisition_scope="cluster", mode="scan", watch_window_ms=0,
                  grant=None, actor_policy="withhold", time_window=None, expected_manifest_digest=None):
    """Build a 0.5 job: the shared authorization rules plus the owner-scoped rule."""
    registry = _registry(registry)
    with registry._view() as view:
        inner = P3._authorize_job(PROTOCOL_VERSION, _inner_manifest(manifest, registry, view), view, binding, job_id,
                                  resource_types, operations, requested_capabilities, sub_scopes, limits,
                                  acquisition_scope=acquisition_scope, mode=mode, watch_window_ms=watch_window_ms,
                                  grant=grant, actor_policy=actor_policy, time_window=time_window,
                                  expected_manifest_digest=expected_manifest_digest)
        return _seal_job(_job_rules(inner, registry).document)


def decode_job(doc, manifest, registry, binding, grant=None):
    """Re-validate an untrusted 0.5 job: the shared job rules plus the owner-scoped rule."""
    registry = _registry(registry)
    _encoded, copy = _snapshot(doc, E.JOB_INVALID, "job")
    with registry._view() as view:
        inner = P3._decode_job(PROTOCOL_VERSION, copy, _inner_manifest(manifest, registry, view), view, binding,
                               grant=grant)
        return _seal_job(_job_rules(inner, registry).document)


def acquisition_generation(tenant_id, binding_id, job_id, acquisition_id, type_key):
    """The generation of an owner-scoped type in one acquisition (``acquisition-scoped/0.1``). Host input only."""
    record = {"algorithm": GENERATION_ALGORITHM, "tenant_id": tenant_id, "binding_id": binding_id, "job_id": job_id,
              "acquisition_id": acquisition_id, "type": type_key}
    raw = bytes.fromhex(canonical.digest(record).rsplit(":", 1)[1])
    return GENERATION_PREFIX + base64.b32encode(raw).decode("ascii").rstrip("=").lower()


class _BoundaryRefusal(P3.Refusal):
    """The trusted configuration itself is refused. It says nothing about the evidence."""


def _inconsistent(detail):
    return _BoundaryRefusal(E.RESULT_INVALID, "binding_inconsistent", detail)


def _ask_boundary(rule, *args):
    """A public boundary rule called directly: a profile that could not answer is a refusal like any other."""
    try:
        return rule(*args)
    except _ProfileFailure:
        pass
    raise _inconsistent("the trusted profile could not answer")


def identity_rules(job, registry, binding, profile):
    """The host identity rule of every owner-scoped type of ``job``, as ``((type, segments, rule), ...)``. Registry
    and trusted profile must agree for every type of the job, in both directions."""
    return _ask_boundary(_identity_rules, job, registry, binding, profile)


def _identity_rules(job, registry, binding, profile):
    registry, profile, out = _registry(registry), _guarded(profile), []
    for type_key in job.to_document()["resource_types"]:
        rule = profile.host_identity(type_key)
        if not registry.owner_scoped(type_key):
            if rule is not None:
                raise _inconsistent("profile names a host identity rule the registry does not declare")
            continue
        if type(rule) is not tuple or len(rule) != 2 or type(rule[0]) is not int or type(rule[1]) is not str or \
                not 1 <= rule[0] < len(binding.scope) or rule[1] != R3.GENERATION_RULE:
            raise _inconsistent("profile has no valid host identity rule for an owner-scoped type")
        out.append((type_key,) + rule)
    return tuple(out)


def trusted_boundary(job, manifest, registry, binding, profile):
    """Binding, job, manifest, registry and trusted profile are one exact configuration. Returns what the profile
    declared, for a later comparison: ``(configuration, scope, partition, identity rules)``."""
    return _ask_boundary(_trusted_boundary, job, manifest, registry, binding, profile)


def _trusted_boundary(job, manifest, registry, binding, profile):
    if type(binding) is not I.Binding or type(job) is not Job or type(manifest) is not Manifest:
        raise _inconsistent("a trusted binding, a 0.5 job and its manifest are required")
    profile = _guarded(profile)
    if not isinstance(profile, ProviderProfileV5) or profile.provider != binding.provider or \
            tuple(profile.protocols) != (PROTOCOL_VERSION,):
        raise _inconsistent("a trusted 0.5 provider profile for the binding's provider is required")
    d = job.to_document()
    if (d["tenant_id"], d["binding_id"], d["partition"], d["scope"]) != \
            (binding.tenant_id, binding.binding_id, binding.partition, list(binding.scope)):
        raise _inconsistent("binding differs from the job")
    scope, partition = profile.bound_scope(), profile.bound_partition()
    if scope != binding.scope or partition != binding.partition:
        raise _inconsistent("profile is not bound to the trusted binding")
    expected = profile.trusted_configuration()
    if type(expected) is not tuple or len(expected) != 4 or any(type(v) is not str for v in expected):
        raise _inconsistent("profile declares no exact trusted configuration")
    stated = (d["adapter_id"], d["adapter_version"], d["manifest_digest"], d["registry_digest"])
    in_use = (manifest.adapter_id, manifest.adapter_version, manifest.digest, _registry(registry).document_digest)
    if stated != expected or in_use != expected:
        raise _inconsistent("profile, adapter version, manifest and registry are not one trusted configuration")
    return expected, binding.scope, binding.partition, _identity_rules(job, registry, binding, profile)


def _no_claim_over_time(doc, registry):
    """No change and no edge of a result may name an owner-scoped type, whatever the profile would allow."""
    def owned(value):
        return isinstance(value, str) and value in registry.type_keys and registry.owner_scoped(value)

    for name in ("changes", "relationships"):
        for item in doc[name] if isinstance(doc[name], list) else ():
            if not isinstance(item, dict):
                continue  # the shared shape rules refuse it
            ends = [item.get("type")] + [item[end].get("type") for end in ("source", "target")
                                         if isinstance(item.get(end), dict)]
            if any(owned(value) for value in ends):
                code = E.CHANGE_REJECTED if name == "changes" else E.RELATIONSHIP_REJECTED
                raise P3._refuse(code, "capability_invalid", "an owner-scoped type supports no claim over time")


def _natives_are_objects(doc):
    """Before the profile is asked about them, so that malformed evidence is not taken for a failing profile."""
    for name in ("resources", "changes"):
        for item in doc[name] if isinstance(doc[name], list) else ():
            if isinstance(item, dict) and "native" in item and not isinstance(item["native"], dict):
                raise P3._refuse(E.NATIVE_OBJECT_INVALID, "shape_invalid", "a native value is not an object")


def _accept(data, job, manifest, registry, binding, grant, profile, declared, acquisition_id):
    """Decode and validate captured bytes. Internal to the invocation ledger, which has already established that
    ``data`` is the output of ``acquisition_id`` for exactly this job; ``declared`` is what ``trusted_boundary``
    returned when that invocation was opened."""
    profile = _guarded(profile)
    rules = {t: (segments, acquisition_generation(job.tenant_id, job.binding_id, job.job_id, acquisition_id, t))
             for t, segments, _rule in declared[3]}

    def boundary(_binding, _profile):
        if _trusted_boundary(job, manifest, registry, binding, profile) != declared:
            raise _inconsistent("the trusted profile changed after the invocation was opened")
        _no_claim_over_time(doc, registry)
        _natives_are_objects(doc)

    with registry._view(rules) as view:
        inner_manifest = _inner_manifest(manifest, registry, view)
        inner_job = _job_rules(P3._decode_job(PROTOCOL_VERSION, job.to_document(), inner_manifest, view, binding,
                                              grant=grant), registry)
        doc = P3._parse_result(data, inner_job)
        accepted = P3._validate_result(PROTOCOL_VERSION, doc, inner_job, inner_manifest, view, binding, profile,
                                       relationships=P4._edges, boundary=boundary)
        P4._evidence_across_resources(doc, accepted, profile)
        return accepted


def _platform_failed(job, reason):
    """The typed failed result the platform makes itself: no adapter bytes, no evidence, one gap."""
    if reason not in P3.GAP_REASONS:
        raise P3._refuse(E.RESULT_INVALID, "shape_invalid", "gap reason is not a protocol gap reason")
    return P3.AcceptedResult(job.job_id, "failed", (), (), (), (), (), (), (), ((None, None, None, reason),),
                             {k: 0 for k in P3.DIAGNOSTICS}, {k: 0 for k in P3.REFUSAL_CODES},
                             dict.fromkeys(_HOST_COUNTERS, 0))


_HOST_COUNTERS = ("apparent_clock_discrepancies", "apparent_clock_discrepancy_deliveries", "changes_collapsed",
                  "events_collapsed", "quarantined_changes", "quarantined_events")


def select_protocol(doc):
    """Exact dispatch on ``contract_version``: 0.5 here, every earlier version as before, nothing else."""
    version = doc.get("contract_version") if isinstance(doc, dict) else None
    if isinstance(version, str) and version == PROTOCOL_VERSION:
        return _MODULE
    return P4.select_protocol(doc)
