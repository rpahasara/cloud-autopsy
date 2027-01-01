"""Adapter protocol ``ca-adapter-protocol/0.3``, first increment (acceptance profile ``restricted-1``).

Provisional, unreviewed, synthetic only. Implements the design in ``docs/architecture/protocol-0.3`` as
reconciled on 2026-12-17 (owner dispositions D-1 to D-14; findings P3-GPT-001 to 006). CA-DEC-010 stays
Proposed. Nothing here is activated in the worker or runtime: ``select_protocol`` is an isolated, testable
version-dispatch boundary only.

Compatibility is exact-version. 0.1 (``core.protocol``) and 0.2 (``core.protocol_v2``) are unchanged and still
accept only their own documents; this module refuses theirs (``protocol_version_mismatch``) and they refuse
0.3. Nothing is upgraded automatically.

One wire format, restricted acceptance. The decoder knows every 0.3 field, including the principal channel,
``actor_schemes`` and actor ``principal``/``issuer``. ``restricted-1`` accepts only:

* actors whose ``availability`` is ``unavailable``, ``withheld`` or ``unknown``, with ``kind`` ``unknown``,
  ``principal`` and ``issuer`` null and ``via_service`` false; ``present`` actors are refused;
* an empty principal channel, empty ``actor_schemes`` and the ``withhold`` actor policy (WP3 is not
  authorized: no canonicalization, keyed references, key service, retention or lookup exists here);
* no inferred change (the first increment cannot validate the comparison of two complete inventories);
* provider clock continuity only as declared by a trusted profile (D-3); the AWS profile declares none.

Host rules (every one refuses the whole result; the host never repairs or partially accepts):

* manifest, job and native objects: every 0.2 rule, reused through ``protocol_v2``;
* events: scope assertion equals the trusted binding scope (a projected assertion, not authentication of the
  provider record); identity scheme and pattern from the manifest and profile; API outcome and event
  admitted by the profile; timestamp source inputs only (the host derives every interval through
  ``ca-time-interval/0.2-provisional``); occurrence within the job's time window;
* changes: ``(type, change, effect)`` must be in the profile's reviewed table for the cited event; a change
  without an event must be ``observed_state`` supported by the projected state of a resource observation of
  the same identity in the same result; a failed or in-progress operation supports no change;
* coverage (P-2): every requested ``(type, sub_scope, capability)`` unit has exactly one outcome; a missing
  outcome is never read as complete; gaps and outcomes must agree; ``query_window`` is never complete.

Identities (algorithm labels are new; no existing label is reinterpreted): provider event identity
``ca-provider-event-id-sha256/0.1``, observation identity ``ca-observation-id-sha256/0.1`` and resource-change
identity ``ca-resource-change-id-sha256/0.1``. Event content is digested twice: the projection digest (every
projected field except the result-local key and delivery metadata) and the provider-core digest (provider
facts only, for later cross-result comparison under CA-MS-08; no cross-result handling exists here).

Determinism. Wire encoding, delivery order (array order, page, position), observation identity, evidence
identity, content identity, acquisition sequence and causal order are kept apart. The accepted result is a
function of the multiset of delivered items: permuting ``events``, ``changes``, ``resources``, ``coverage``
or ``gaps`` yields an identical accepted result. Delivery metadata is retained per event (sorted), so two
deliveries that differ only in delivery metadata yield identical identities and digests but not identical
delivery records. ``sequence`` is validated per stream order-independently and is never chronology.
"""

import re
from dataclasses import dataclass

from ..contracts import canonical
from ..contracts import errors as CE
from ..contracts import timeinterval as T
from ..contracts.errors import ContractError
from . import errors as E
from . import identity as I
from . import protocol as P1
from . import protocol_v2 as P2
from .errors import ProtocolError

PROTOCOL_VERSION = "ca-adapter-protocol/0.3"
ACCEPTANCE_PROFILE = "restricted-1"
PEI_ALGORITHM = "ca-provider-event-id-sha256/0.1"
OBSERVATION_ALGORITHM = "ca-observation-id-sha256/0.1"
RCI_ALGORITHM = "ca-resource-change-id-sha256/0.1"
PROJECTION_ALGORITHM = "ca-event-projection-sha256/0.1"
CORE_ALGORITHM = "ca-event-provider-core-sha256/0.1"

CAPABILITIES = ("changes", "health", "inventory", "relationships")
OUTCOMES = ("complete", "partial", "sampled", "unknown", "unsupported")
BASES = ("event_continuity", "full_scan", "none", "query_window", "sampled")
OUTCOME_BASES = {"complete": ("event_continuity", "full_scan"), "partial": ("full_scan", "query_window"),
                 "sampled": ("sampled",), "unknown": ("none",), "unsupported": ("none",)}
GAP_REASONS = P2.GAP_REASONS
STATUSES = P1.STATUSES
DIAGNOSTICS = P2.DIAGNOSTICS
COVERAGE_ASSERTION = P1.COVERAGE_ASSERTION
CHANGES = P2.CHANGES
EFFECTS = ("inferred", "observed_state", "requested", "transition_started", "transitioned")
CHANGE_BASES = P2.CHANGE_BASES
API_OUTCOMES = ("accepted", "failed", "in_progress", "not_applicable", "unknown")
ID_STATUSES = ("present", "unavailable")
ACTOR_POLICIES = ("project", "withhold")
AVAILABILITY = ("present", "unavailable", "unknown", "withheld")
ACCEPTED_AVAILABILITY = ("unavailable", "unknown", "withheld")  # restricted-1
ACTOR_KINDS = ("account_root", "anonymous", "federated_user", "provider_managed_identity", "provider_service",
               "role_session", "service_principal", "unknown", "user_account", "workload_identity")
ATTRIBUTIONS = ("inferred", "provider_recorded")
# The adapter-reported refusal counters: a closed set; values only, never content.
REFUSAL_CODES = ("change_semantics_unsupported", "event_conflicting_duplicate", "event_record_inconsistent",
                 "event_resource_out_of_scope", "event_scope_mismatch", "event_time_invalid", "event_unresolved",
                 "principal_invalid")
# Host reasons attached to a refusal (``Refusal.reason``): a closed set of fixed tokens.
REASONS = ("actor_invalid", "actor_policy_unsupported", "actor_present_unsupported", "actor_schemes_unsupported",
           "capability_invalid", "change_semantics_unsupported", "coverage_gap_contradiction",
           "coverage_outcome_invalid", "coverage_unit_duplicate", "coverage_unit_missing",
           "coverage_unit_unrequested", "duplicate_change", "event_identity_invalid", "event_invalid",
           "event_outside_window", "event_scope_mismatch", "event_time_invalid", "event_unknown",
           "evidence_source_invalid", "inferred_unsupported", "limit_exceeded", "principal_channel_not_empty",
           "refusal_code_unknown", "binding_inconsistent", "shape_invalid", "state_not_supported", "status_inconsistent",
           "time_contradiction", "time_window_invalid")
APPARENT_DISCREPANCY_MS = 300_000   # D-10: provisional synthetic diagnostic threshold, never a contradiction
MAX_COUNTER = P2.MAX_DIAGNOSTIC
MAX_PRINCIPALS = 256
MAX_EPOCH_MS = 2**53 - 1
MAX_PAGE = 1_000_000
EVENT_KEY = re.compile(r"[a-z][a-z0-9]{0,15}", re.ASCII)
NAME = re.compile(r"[a-z0-9][a-z0-9_.:-]{0,63}", re.ASCII)
KIND = re.compile(r"[a-z0-9][a-z0-9._-]{0,63}", re.ASCII)  # the time contract's identifier pattern
PROJECTION = re.compile(r"[a-z0-9][a-z0-9._-]{0,63}/[0-9]+\.[0-9]+", re.ASCII)
UNAVAILABLE_SCHEME = "unavailable"
WORKER_CLOCK = "ca.worker.wall"

_MANIFEST = P2._MANIFEST + ("evidence_sources", "capabilities")
_JOB = P2._JOB + ("actor_policy", "requested_capabilities", "time_window")
_RESULT = P2._RESULT + ("events", "principals", "refusals")
_SOURCE = ("operation", "source", "id_scheme", "clock_domain_id", "timestamp_kinds", "actor_schemes", "projection")
_EVENT = ("event_key", "operation", "provider_event", "scope", "api", "time", "actor", "provenance", "native")
_CHANGE = ("type", "operation", "event_key", "change", "effect", "basis", "segment", "sequence", "state_version",
           "native")
_ACTOR = ("availability", "attribution", "kind", "principal", "issuer", "via_service")


class Refusal(ProtocolError):
    """A 0.3 refusal: a registered protocol error code plus a fixed host reason token (never input content)."""

    def __init__(self, code, reason, detail=""):
        if reason not in REASONS:
            raise AssertionError(f"unregistered 0.3 refusal reason {reason!r}")
        self.reason = reason
        super().__init__(code, f"{reason}: {detail}" if detail else reason)


def _refuse(code, reason, detail=""):
    return Refusal(code, reason, detail)


def _int(value, lo, hi):
    return not isinstance(value, bool) and isinstance(value, int) and lo <= value <= hi


def _strs(*values):
    """True when every value is a string: checked before any value is used as a set or mapping key, so an
    unhashable or non-string field is a refusal, never an exception."""
    return all(isinstance(v, str) for v in values)


def _exact(value, fields, code, reason, what):
    if not isinstance(value, dict) or set(value) != set(fields):
        raise _refuse(code, reason, f"{what} must have exactly: " + ", ".join(sorted(fields)))


def _label(version):
    return version.rsplit("/", 1)[1]


def _envelope(doc, kind, fields, invalid, version=PROTOCOL_VERSION):
    if not isinstance(doc, dict):
        raise _refuse(invalid, "shape_invalid", f"{kind} must be an object")
    if doc.get("contract_version") != version:
        raise ProtocolError(E.PROTOCOL_VERSION_MISMATCH, f"expected {version}")
    if doc.get("kind") != kind:
        raise _refuse(invalid, "shape_invalid", f"kind must be {kind}")
    if set(doc) != set(fields):
        raise _refuse(invalid, "shape_invalid", f"{kind} must have exactly: {', '.join(fields)}")


def _base(doc, extras, version):
    base = dict(doc, contract_version=version)
    for extra in extras:
        base.pop(extra)
    return base


# --------------------------------------------------------------------------------------------- identities

def _identity_digest(algorithm, record):
    return algorithm + ":" + canonical.digest(dict(record, algorithm=algorithm)).rsplit(":", 1)[1]


def _subject(ident):
    return {"car": ident.car, "generation": ident.generation}


def provider_event_id(binding, source, id_scheme, provider_id):
    """PEI: tenant and provider scope come from the trusted binding only, never from the event."""
    return _identity_digest(PEI_ALGORITHM, {"tenant_id": binding.tenant_id, "partition": binding.partition,
                                            "provider_scope": list(binding.scope), "source": source,
                                            "id_scheme": id_scheme, "id": provider_id})


def observation_id(job, operation, kind, subject, content, ordinal):
    """Observation identity: one acquisition's observation; stable on replay, distinct across jobs."""
    return _identity_digest(OBSERVATION_ALGORITHM, {"tenant_id": job.tenant_id, "binding_id": job.binding_id,
                                                    "job_id": job.job_id, "operation": operation, "kind": kind,
                                                    "subject": subject, "content": content, "ordinal": ordinal})


def resource_change_id(tenant_id, anchor, ident, change, effect):
    """RCI: uniqueness is on this identity, never on the provider event identity alone."""
    return _identity_digest(RCI_ALGORITHM, {"tenant_id": tenant_id, "anchor": anchor, "resource": _subject(ident),
                                            "change": change, "effect": effect})


# --------------------------------------------------------------------------------------------- manifest

@dataclass(frozen=True)
class EvidenceSource:
    operation: str
    source: str
    id_scheme: str
    clock_domain_id: str
    timestamp_kinds: tuple
    actor_schemes: tuple
    projection: str


@dataclass(frozen=True)
class Manifest:
    document: dict
    digest: str
    base: P2.Manifest           # the 0.2 view of the shared fields, used to reuse every 0.2 rule
    evidence_sources: dict      # operation -> EvidenceSource
    capabilities: dict          # type -> {capability: tuple(operations)}

    def __getattr__(self, name):
        return getattr(self.base, name)


def decode_manifest(doc, registry):
    """Validate a 0.3 manifest: every 0.2 rule on the shared fields, then the 0.3 additions."""
    return _decode_manifest(doc, registry, PROTOCOL_VERSION)


def _decode_manifest(doc, registry, version):
    """Shared by exact protocol versions with the 0.3 manifest shape (0.3, and 0.4, which changes only the
    relationship target form); ``version`` is the one exact ``contract_version`` accepted."""
    bad = E.MANIFEST_INVALID
    _envelope(doc, "adapter-manifest", _MANIFEST, bad, version)
    m2 = P2.decode_manifest(_base(doc, ("evidence_sources", "capabilities"), P2.PROTOCOL_VERSION), registry)
    sources = doc["evidence_sources"]
    if not isinstance(sources, list) or len(sources) > P1.MAX_ITEMS:
        raise _refuse(bad, "evidence_source_invalid", "evidence_sources must be an array")
    by_op = {}
    for item in sources:
        _exact(item, _SOURCE, bad, "evidence_source_invalid", "evidence source")
        for name in ("operation", "source", "id_scheme", "clock_domain_id"):
            pattern = KIND if name == "clock_domain_id" else NAME
            if not isinstance(item[name], str) or not pattern.fullmatch(item[name]):
                raise _refuse(bad, "evidence_source_invalid", f"evidence source {name} is malformed")
        if not isinstance(item["projection"], str) or not PROJECTION.fullmatch(item["projection"]):
            raise _refuse(bad, "evidence_source_invalid", "evidence source projection is malformed")
        kinds = P1._strings(item["timestamp_kinds"], "timestamp_kinds", bad, KIND, minimum=0, maximum=4)
        schemes = P1._strings(item["actor_schemes"], "actor_schemes", bad, NAME, minimum=0, maximum=8)
        if schemes:
            raise _refuse(bad, "actor_schemes_unsupported", "restricted-1 accepts no actor schemes")
        if item["operation"] in by_op:
            raise _refuse(bad, "evidence_source_invalid", "duplicate evidence source")
        by_op[item["operation"]] = EvidenceSource(item["operation"], item["source"], item["id_scheme"],
                                                  item["clock_domain_id"], kinds, schemes, item["projection"])
    if set(by_op) != set(m2.event_sources):
        raise _refuse(bad, "evidence_source_invalid", "evidence_sources must describe exactly the event sources")
    caps = doc["capabilities"]
    if not isinstance(caps, dict) or set(caps) != set(m2.resource_types):
        raise _refuse(bad, "capability_invalid", "capabilities must name exactly the declared resource types")
    capabilities = {}
    for type_key in sorted(caps):
        declared = caps[type_key]
        if not isinstance(declared, dict) or not set(declared) <= set(CAPABILITIES) or "inventory" not in declared:
            raise _refuse(bad, "capability_invalid", "a type declares known capabilities including inventory")
        entry_ops = set(registry.entry(type_key).operations)
        out = {}
        for cap in sorted(declared):
            ops = P1._strings(declared[cap], "capability operations", bad, minimum=0, maximum=8)
            if not set(ops) <= set(m2.operations) & entry_ops:
                raise _refuse(bad, "capability_invalid", "capability operations must be declared for the type")
            events = set(ops) & set(m2.event_sources)
            if (cap == "changes") != bool(events) and ops:
                raise _refuse(bad, "capability_invalid", "only the changes capability uses event sources")
            out[cap] = tuple(sorted(ops))
        if not out["inventory"]:
            raise _refuse(bad, "capability_invalid", "inventory needs at least one listing operation")
        capabilities[type_key] = out
    try:
        digest = canonical.digest(doc)
    except ContractError:
        raise _refuse(bad, "shape_invalid", "manifest is not canonical-profile JSON") from None
    return Manifest(doc, digest, m2, by_op, capabilities)


# --------------------------------------------------------------------------------------------- job

@dataclass(frozen=True)
class Job:
    document: dict
    base: P2.Job
    actor_policy: str
    requested_capabilities: tuple   # sorted ((type, capability), ...)
    time_window: object             # None, or (start SourceTimestamp, end SourceTimestamp)

    def __getattr__(self, name):
        return getattr(self.base, name)


def _window(value, job_has_events):
    bad = E.JOB_INVALID
    if value is None:
        if job_has_events:
            raise _refuse(bad, "time_window_invalid", "a job with event sources needs a time window")
        return None
    if not job_has_events:
        raise _refuse(bad, "time_window_invalid", "a time window needs an event source")
    _exact(value, ("start_raw", "end_raw"), bad, "time_window_invalid", "time_window")
    try:
        start, end = (T.source_timestamp(value[k], timestamp_kind="ca.job.time-window",
                                         clock_domain_id="ca.job.time-window") for k in ("start_raw", "end_raw"))
    except ContractError:
        raise _refuse(bad, "time_window_invalid", "time window text is not retainable") from None
    if start.parse_status != T.PARSED or end.parse_status != T.PARSED or start.local_lower_ms >= end.local_lower_ms:
        raise _refuse(bad, "time_window_invalid", "time window must be two parsed instants, start before end")
    return start, end


def _authorize(manifest, registry, binding, job2, policy, requested, window):
    deny = E.JOB_NOT_AUTHORIZED
    if policy not in ACTOR_POLICIES:
        raise _refuse(E.JOB_INVALID, "actor_policy_unsupported", "actor_policy must be project or withhold")
    if policy != "withhold":
        raise _refuse(deny, "actor_policy_unsupported", "restricted-1 accepts only the withhold actor policy")
    if not isinstance(requested, list) or not 1 <= len(requested) <= 4 * P1.MAX_ITEMS:
        raise _refuse(E.JOB_INVALID, "capability_invalid", "requested_capabilities must be a non-empty array")
    pairs = []
    for item in requested:
        _exact(item, ("type", "capability"), E.JOB_INVALID, "capability_invalid", "requested capability")
        if not _strs(item["type"], item["capability"]):
            raise _refuse(E.JOB_INVALID, "capability_invalid", "requested capability fields are strings")
        if item["type"] not in job2.resource_types:
            raise _refuse(deny, "capability_invalid", "a capability is requested for a type outside the job")
        if item["capability"] not in manifest.capabilities[item["type"]]:
            raise _refuse(deny, "capability_invalid", "a capability is not declared by the manifest")
        pairs.append((item["type"], item["capability"]))
    if len(set(pairs)) != len(pairs):
        raise _refuse(E.JOB_INVALID, "capability_invalid", "duplicate requested capability")
    if not {(t, "inventory") for t in job2.resource_types} <= set(pairs):
        raise _refuse(deny, "capability_invalid", "every requested type needs the inventory capability")
    if any(c == "changes" for _, c in pairs) and job2.mode != "watch":
        raise _refuse(deny, "capability_invalid", "the changes capability needs a watch job")
    return tuple(sorted(pairs)), _window(window, bool(job2.event_sources))


def authorize_job(manifest, registry, binding, job_id, resource_types, operations, requested_capabilities,
                  sub_scopes=(), limits=None, *, acquisition_scope="cluster", mode="scan", watch_window_ms=0,
                  grant=None, actor_policy="withhold", time_window=None, expected_manifest_digest=None):
    """Build a 0.3 job only inside the manifest, registry, binding, grant and restricted-1 acceptance."""
    return _authorize_job(PROTOCOL_VERSION, manifest, registry, binding, job_id, resource_types, operations,
                          requested_capabilities, sub_scopes, limits, acquisition_scope=acquisition_scope, mode=mode,
                          watch_window_ms=watch_window_ms, grant=grant, actor_policy=actor_policy,
                          time_window=time_window, expected_manifest_digest=expected_manifest_digest)


def _manifest_of(manifest, version):
    if not isinstance(manifest, Manifest) or manifest.document.get("contract_version") != version:
        raise _refuse(E.JOB_NOT_AUTHORIZED, "shape_invalid", f"a {_label(version)} manifest is required")


def _authorize_job(version, manifest, registry, binding, job_id, resource_types, operations, requested_capabilities,
                   sub_scopes=(), limits=None, *, acquisition_scope="cluster", mode="scan", watch_window_ms=0,
                   grant=None, actor_policy="withhold", time_window=None, expected_manifest_digest=None):
    _manifest_of(manifest, version)
    if expected_manifest_digest is not None and manifest.digest != expected_manifest_digest:
        raise ProtocolError(E.MANIFEST_DIGEST_MISMATCH, "manifest digest differs from the approved digest")
    j2 = P2.authorize_job(manifest.base, registry, binding, job_id, resource_types, operations, sub_scopes, limits,
                          acquisition_scope=acquisition_scope, mode=mode, watch_window_ms=watch_window_ms,
                          grant=grant)
    doc = dict(j2.document, contract_version=version, manifest_digest=manifest.digest,
               actor_policy=actor_policy,
               requested_capabilities=[{"type": t, "capability": c} for t, c in
                                       sorted((r["type"], r["capability"]) for r in requested_capabilities)],
               time_window=time_window)
    return _decode_job(version, doc, manifest, registry, binding, grant=grant)


def decode_job(doc, manifest, registry, binding, grant=None):
    """Re-validate an untrusted 0.3 job: every 0.2 authorization invariant, then the 0.3 additions."""
    return _decode_job(PROTOCOL_VERSION, doc, manifest, registry, binding, grant=grant)


def _decode_job(version, doc, manifest, registry, binding, grant=None):
    _envelope(doc, "job", _JOB, E.JOB_INVALID, version)
    _manifest_of(manifest, version)
    if doc["manifest_digest"] != manifest.digest:
        raise ProtocolError(E.MANIFEST_DIGEST_MISMATCH, "job names another manifest")
    base = _base(doc, ("actor_policy", "requested_capabilities", "time_window"), P2.PROTOCOL_VERSION)
    base["manifest_digest"] = manifest.base.digest
    j2 = P2.decode_job(base, manifest.base, registry, binding, grant=grant)
    pairs, window = _authorize(manifest, registry, binding, j2, doc["actor_policy"], doc["requested_capabilities"],
                               doc["time_window"])
    return Job(doc, j2, doc["actor_policy"], pairs, window)


# --------------------------------------------------------------------------------------------- profile

class ProviderProfileV3:
    """Trusted, provider-specific rules for 0.3 results (interface; reviewed configuration, never adapter input).

    ``conforms``, ``derive``, ``admits_resource`` and ``admits_change`` keep their 0.2 meaning. The 0.3 methods
    default to refusing, so a profile admits only what it explicitly lists:

    ``admits_event(source, operation, service, name, outcome)``  may this event come from this operation?
    ``event_conforms(source, native)``                           event ``native`` allowlist
    ``event_id_pattern(id_scheme)``                              compiled pattern of a present provider ID
    ``records_actors(source)``                                   does the source record an actor at all?
    ``change_semantics(source, service, name, outcome)``         reviewed ``{(type, change, effect)}`` table
    ``state_supports(type, change, effect, resource_native)``    does an observed state support the claim?
    ``admits_coverage(type, capability, outcome, basis, mode)``  may narrow, never widen, the P-2 rules
    ``health_observed(type, native)``                            does this projection carry a health reading?
    ``relationships_observed(type, native)``                     is this projection free of evidence that its
                                                                 relationship discovery was incomplete?
                                                                 Structural only: it proves nothing about the
                                                                 source. Defaults to True, the increment-1 rule.
    ``occurrence_required(source)``, ``occurrence_kinds(source)``, ``recording_kinds(source)``  time inputs
    ``clock_domains(source)``                                    ``{id: ClockDomain}``; empty means unknown (D-3)
    ``time_invariants(source)``                                  ``("recorded_not_before_occurred", ...)``
    ``bound_scope()``                                            the trusted binding scope this profile was bound
                                                                 to; ``None`` (unbound) is refused (P3-GPT-009)
    ``bound_partition()``                                        the partition of that trusted binding, which
                                                                 ``bound_scope`` does not carry; ``None``
                                                                 (unbound or not declared) is refused
    ``trusted_configuration()``                                  the one ``(adapter_id, adapter_version, manifest
                                                                 digest, registry digest)`` this profile was
                                                                 reviewed for, a tuple of four strings; ``None``
                                                                 (default) and any other shape are refused
    """

    provider = None
    protocols = (PROTOCOL_VERSION,)  # the exact protocol versions whose results this profile may validate

    def conforms(self, type_key, native):
        raise NotImplementedError

    def derive(self, objects):
        raise NotImplementedError

    def admits_resource(self, type_key, operation, native):
        return False

    def admits_change(self, type_key, operation, native):
        return False

    def admits_event(self, source, operation, service, name, outcome):
        return False

    def event_conforms(self, source, native):
        return native == {}

    def event_id_pattern(self, id_scheme):
        return None

    def records_actors(self, source):
        return False

    def change_semantics(self, source, service, name, outcome):
        return frozenset()

    def state_supports(self, type_key, change, effect, resource_native):
        return False

    def admits_coverage(self, type_key, capability, outcome, basis, mode):
        return True

    def health_observed(self, type_key, native):
        return False

    def relationships_observed(self, type_key, native):
        return True  # no structural indicator of incompleteness: complete relationships keep the edge rule only

    def occurrence_required(self, source):
        return True

    def occurrence_kinds(self, source):
        return ()

    def recording_kinds(self, source):
        return ()

    def clock_domains(self, source):
        return {}

    def time_invariants(self, source):
        return ()

    def bound_scope(self):
        return None

    def bound_partition(self):
        return None

    def trusted_configuration(self):
        return None


# --------------------------------------------------------------------------------------------- result

@dataclass(frozen=True)
class AcceptedObservation:
    observation_id: str
    identity: I.ResourceIdentity
    type_key: str
    operation: str
    attributes: dict
    native: dict


@dataclass(frozen=True)
class AcceptedEvent:
    identity: str                 # PEI, or the observation identity when the provider ID is unavailable
    provider_event_id: object     # PEI or None
    observation_id: str
    source: str
    projection: str
    projection_digest: str
    core_digest: str
    record: dict                  # the projected event without event_key, provenance and observation bracket
    occurred: object              # SourceTimestamp or None (host-derived)
    recorded: object
    apparent_clock_discrepancy: bool  # true when any delivery is flagged (P3-GPT-007); never a contradiction
    deliveries: tuple             # sorted (page, position, observed lower, observed upper, flagged): delivery
                                  # metadata, one entry per delivery, each with its own discrepancy flag


@dataclass(frozen=True)
class AcceptedChange:
    rci: str
    anchor: str
    identity: I.ResourceIdentity
    type_key: str
    operation: str
    change: str
    effect: str
    basis: str
    native: dict
    citations: int                # deliveries of this claim collapsed into it


@dataclass(frozen=True)
class AcceptedResult:
    """A 0.3 result accepted under ``restricted-1``. Coverage is structurally checked, not provider-verified."""
    job_id: str
    status: str
    resources: tuple
    events: tuple
    quarantined_events: tuple
    changes: tuple
    quarantined_changes: tuple
    relationships: tuple
    coverage: tuple               # sorted ((type, sub_scope, capability, outcome, basis), ...)
    gaps: tuple
    diagnostics: dict
    refusals: dict                # adapter-reported counters
    host_counters: dict
    acceptance_profile: str = ACCEPTANCE_PROFILE
    coverage_assertion: str = COVERAGE_ASSERTION
    coverage_verified: bool = False


def _counters(value, names, reason, what):
    if not isinstance(value, dict) or set(value) != set(names):
        raise _refuse(E.RESULT_INVALID, reason, f"{what} must hold exactly the protocol counters")
    if not all(_int(v, 0, MAX_COUNTER) for v in value.values()):
        raise _refuse(E.RESULT_INVALID, "shape_invalid", f"{what} values must be non-negative integers")
    return dict(sorted(value.items()))


def _timestamp(value, source, kinds, what):
    if value is None:
        return None
    _exact(value, ("raw", "timestamp_kind"), E.RESULT_INVALID, "event_time_invalid", what)
    if not _strs(value["timestamp_kind"]) or value["timestamp_kind"] not in kinds:
        raise _refuse(E.RESULT_INVALID, "event_time_invalid", f"{what} timestamp kind is not declared")
    try:
        ts = T.source_timestamp(value["raw"], timestamp_kind=value["timestamp_kind"],
                                clock_domain_id=source.clock_domain_id)
    except ContractError:
        raise _refuse(E.RESULT_INVALID, "event_time_invalid", f"{what} text cannot be retained") from None
    if ts.parse_status == T.INVALID:
        raise _refuse(E.RESULT_INVALID, "event_time_invalid", f"{what} is not a valid instant")
    return ts  # parsed, or a retained leap second (no instant, unordered against everything)


def _actor(value, job, records):
    bad = E.RESULT_INVALID
    _exact(value, _ACTOR, bad, "actor_invalid", "actor")
    if value["availability"] not in AVAILABILITY or value["kind"] not in ACTOR_KINDS or \
            value["attribution"] not in ATTRIBUTIONS + (None,) or not isinstance(value["via_service"], bool):
        raise _refuse(bad, "actor_invalid", "actor values are not protocol values")
    if value["availability"] == "present":
        raise _refuse(bad, "actor_present_unsupported", "restricted-1 accepts no present actor")
    if value["attribution"] == "inferred":
        raise _refuse(bad, "actor_invalid", "adapters never infer attribution")
    if value["principal"] is not None or value["issuer"] is not None or value["via_service"] or \
            value["kind"] != "unknown":
        raise _refuse(bad, "actor_invalid", "a non-present actor carries no principal, issuer, service or kind")
    expected = ("withheld", "unknown") if records else ("unavailable",)
    if value["availability"] not in expected:
        raise _refuse(bad, "actor_invalid", "actor availability does not match the source and actor policy")
    if (value["attribution"] is None) != (value["availability"] == "unavailable"):
        raise _refuse(bad, "actor_invalid", "attribution is provider_recorded unless the source records no actor")
    if job.actor_policy != "withhold":  # unreachable under restricted-1 jobs; kept as a second line
        raise _refuse(bad, "actor_policy_unsupported", "restricted-1 accepts only the withhold actor policy")
    return dict(value)


def _event(item, job, manifest, binding, profile):
    bad = E.RESULT_INVALID
    _exact(item, _EVENT, bad, "event_invalid", "event")
    if not isinstance(item["event_key"], str) or not EVENT_KEY.fullmatch(item["event_key"]):
        raise _refuse(bad, "event_invalid", "event_key is malformed")
    op = item["operation"]
    if not _strs(op) or op not in job.event_sources or op not in manifest.evidence_sources:
        raise _refuse(E.RESULT_OUT_OF_SCOPE, "event_invalid", "event came from an operation the job did not allow")
    source = manifest.evidence_sources[op]
    if not isinstance(item["scope"], list) or item["scope"] != list(binding.scope):
        raise _refuse(E.RESULT_OUT_OF_SCOPE, "event_scope_mismatch", "event scope differs from the trusted binding")
    pe = item["provider_event"]
    _exact(pe, ("id_scheme", "id", "status"), bad, "event_identity_invalid", "provider_event")
    if pe["id_scheme"] != source.id_scheme or pe["status"] not in ID_STATUSES or \
            (pe["status"] == "unavailable") != (source.id_scheme == UNAVAILABLE_SCHEME):
        raise _refuse(bad, "event_identity_invalid", "provider event identity does not match the source scheme")
    if pe["status"] == "present":
        pattern = profile.event_id_pattern(pe["id_scheme"])
        if pattern is None or not isinstance(pe["id"], str) or not pattern.fullmatch(pe["id"]):
            raise _refuse(bad, "event_identity_invalid", "provider event id does not match its scheme")
    elif pe["id"] is not None:
        raise _refuse(bad, "event_identity_invalid", "an unavailable provider event id is null")
    api = item["api"]
    _exact(api, ("service", "name", "outcome"), bad, "event_invalid", "api")
    if api["outcome"] not in API_OUTCOMES or not isinstance(api["service"], str) or \
            not isinstance(api["name"], str) or \
            not profile.admits_event(source.source, op, api["service"], api["name"], api["outcome"]):
        raise _refuse(bad, "event_invalid", "event is not admitted for its operation by the provider profile")
    tm = item["time"]
    _exact(tm, ("occurred", "recorded", "observed"), bad, "event_time_invalid", "time")
    if tm["occurred"] is None and profile.occurrence_required(source.source):
        raise _refuse(bad, "event_time_invalid", "the source states an occurrence time")
    occurred = _timestamp(tm["occurred"], source, set(source.timestamp_kinds) &
                          set(profile.occurrence_kinds(source.source)), "time.occurred")
    recorded = _timestamp(tm["recorded"], source, set(source.timestamp_kinds) &
                          set(profile.recording_kinds(source.source)), "time.recorded")
    obs = tm["observed"]
    _exact(obs, ("lower_ms", "upper_ms"), bad, "event_time_invalid", "time.observed")
    if not _int(obs["lower_ms"], 0, MAX_EPOCH_MS) or not _int(obs["upper_ms"], 0, MAX_EPOCH_MS) or \
            obs["lower_ms"] > obs["upper_ms"]:
        raise _refuse(bad, "event_time_invalid", "observation bracket must be bounded integers, lower <= upper")
    _invariants(occurred, recorded, source, profile)
    if job.time_window is not None and occurred is not None and occurred.parse_status == T.PARSED:
        start, end = job.time_window
        if occurred.local_upper_ms < start.local_lower_ms or occurred.local_lower_ms > end.local_upper_ms:
            raise _refuse(E.RESULT_OUT_OF_SCOPE, "event_outside_window", "occurrence is outside the job window")
    discrepancy = (occurred is not None and occurred.parse_status == T.PARSED
                   and occurred.local_lower_ms - obs["upper_ms"] > APPARENT_DISCREPANCY_MS)
    actor = _actor(item["actor"], job, profile.records_actors(source.source))
    prov = item["provenance"]
    _exact(prov, ("page", "position"), bad, "event_invalid", "provenance")
    if not _int(prov["page"], 1, MAX_PAGE) or not _int(prov["position"], 0, MAX_PAGE):
        raise _refuse(bad, "event_invalid", "provenance must be bounded integers")
    if not isinstance(item["native"], dict) or not profile.event_conforms(source.source, item["native"]):
        raise ProtocolError(E.RESULT_FIELD_NOT_ALLOWED, "event native holds a field outside the allowlist")
    record = {"operation": op, "source": source.source, "projection": source.projection,
              "provider_event": dict(pe), "scope": list(item["scope"]), "api": dict(api),
              "time": {"occurred": tm["occurred"], "recorded": tm["recorded"]}, "actor": actor,
              "native": item["native"]}
    try:
        projection = _identity_digest(PROJECTION_ALGORITHM, {"event": record})
        core = _identity_digest(CORE_ALGORITHM, {"source": source.source, "id_scheme": pe["id_scheme"],
                                                 "id": pe["id"], "scope": list(item["scope"]), "api": dict(api),
                                                 "occurred": tm["occurred"], "recorded": tm["recorded"]})
    except ContractError:
        raise _refuse(bad, "event_invalid", "event is not canonical-profile content") from None
    pei = provider_event_id(binding, source.source, pe["id_scheme"], pe["id"]) if pe["status"] == "present" else None
    delivery = (prov["page"], prov["position"], obs["lower_ms"], obs["upper_ms"], discrepancy)
    return dict(key=item["event_key"], pei=pei, source=source, record=record, projection=projection, core=core,
                occurred=occurred, recorded=recorded, discrepancy=discrepancy, delivery=delivery)


def _invariants(occurred, recorded, source, profile):
    """A proven contradiction needs a trusted invariant inside one declared-continuous domain (P3-GPT-003)."""
    if "recorded_not_before_occurred" not in profile.time_invariants(source.source):
        return
    if occurred is None or recorded is None:
        return
    domains = profile.clock_domains(source.source)
    if T.compare(recorded, occurred, domains).order == T.BEFORE:
        raise _refuse(E.RESULT_INVALID, "time_contradiction", "recording precedes occurrence in one domain")


def _events(items, job, manifest, binding, profile):
    """Validate events; collapse identical deliveries; quarantine conflicting ones. Order-independent."""
    parsed = [_event(item, job, manifest, binding, profile) for item in items]
    keys = [p["key"] for p in parsed]
    if len(set(keys)) != len(keys):
        raise _refuse(E.RESULT_INVALID, "event_invalid", "duplicate event_key")
    return parsed


def _group_events(parsed, job, change_sig):
    by_pei, anonymous = {}, []
    for p in parsed:
        if p["pei"] is None:
            anonymous.append(p)
        else:
            by_pei.setdefault(p["pei"], []).append(p)
    accepted, quarantined, key_map, collapsed = [], [], {}, 0
    for pei in sorted(by_pei):
        group = by_pei[pei]
        variants = sorted({p["projection"] for p in group})
        if len(variants) == 1:
            first = group[0]
            obs_id = observation_id(job, first["record"]["operation"], "event", pei, first["projection"], 0)
            event = _accepted_event(pei, pei, obs_id, group)
            accepted.append(event)
            collapsed += len(group) - 1
            for p in group:
                key_map[p["key"]] = (event, False)
        else:
            for proj in variants:
                same = [p for p in group if p["projection"] == proj]
                obs_id = observation_id(job, same[0]["record"]["operation"], "event", pei, proj, 0)
                event = _accepted_event(pei, pei, obs_id, same)
                quarantined.append(event)
                for p in same:
                    key_map[p["key"]] = (event, True)
    # P3-GPT-008: ordinals follow projection, cited claims and finally the delivery record, so which delivery an
    # observation identity names never depends on array order. Items equal in all three are interchangeable.
    ranked = sorted(anonymous, key=lambda p: (p["projection"], change_sig(p["key"]), p["delivery"]))
    ordinals = {}
    for p in ranked:
        n = ordinals.get(p["projection"], 0)
        ordinals[p["projection"]] = n + 1
        obs_id = observation_id(job, p["record"]["operation"], "event", None, p["projection"], n)
        event = _accepted_event(obs_id, None, obs_id, [p])
        accepted.append(event)
        key_map[p["key"]] = (event, False)
    accepted.sort(key=lambda e: e.identity)
    quarantined.sort(key=lambda e: (e.identity, e.projection_digest))
    return accepted, quarantined, key_map, collapsed


def _accepted_event(identity, pei, obs_id, group):
    first = group[0]
    return AcceptedEvent(identity, pei, obs_id, first["source"].source, first["source"].projection,
                         first["projection"], first["core"], first["record"], first["occurred"], first["recorded"],
                         any(p["discrepancy"] for p in group), tuple(sorted(p["delivery"] for p in group)))


def _resources(items, job, registry, binding, profile):
    bad = E.RESULT_INVALID
    out, by_key, by_uid = [], {}, {}
    for item in items:
        if not isinstance(item, dict) or set(item) != {"type", "operation", "native"} or \
                not _strs(item["type"], item["operation"]):
            raise _refuse(bad, "shape_invalid", "resource must have exactly: native, operation, type")
        entry, ident, sub, attributes, native = P2._accept_native(item, job, registry, binding, profile,
                                                                  set(job.operations), "resource")
        if not profile.admits_resource(item["type"], item["operation"], item["native"]):
            raise ProtocolError(E.RESULT_FIELD_NOT_ALLOWED, "resource projection is not an inventory projection")
        if ident.key() in by_key:
            raise _refuse(bad, "shape_invalid", "duplicate resource identity in one result")
        content = canonical.digest(native)
        obs_id = observation_id(job, item["operation"], "resource", _subject(ident), content, 0)
        obs = AcceptedObservation(obs_id, ident, item["type"], item["operation"], attributes, native)
        by_key[ident.key()] = (obs, sub, item["native"])
        by_uid[(item["type"], I.parse_car(ident.car)[4])] = (ident, sub, item["native"])
        out.append(obs)
    return sorted(out, key=lambda o: o.observation_id), by_key, by_uid


def _change_items(items, job, registry, binding, profile, parsed_keys):
    """Shape and scope checks of each change; returns parsed claims (no identities yet)."""
    bad = E.CHANGE_REJECTED
    claims, streams = [], {}
    requested = {(t, c) for t, c in job.requested_capabilities}
    for item in items:
        _exact(item, _CHANGE, bad, "shape_invalid", "change")
        if not _strs(item["type"], item["operation"]):
            raise _refuse(bad, "shape_invalid", "change type and operation are strings")
        if item["change"] not in CHANGES or item["effect"] not in EFFECTS or item["basis"] not in CHANGE_BASES:
            raise _refuse(bad, "shape_invalid", "change, effect and basis must be protocol values")
        if item["basis"] == "inferred" or item["effect"] == "inferred":
            raise _refuse(bad, "inferred_unsupported", "restricted-1 refuses inferred changes")
        if not _int(item["segment"], 0, P2.MAX_SEGMENTS) or not _int(item["sequence"], 1, 10**9):
            raise _refuse(bad, "shape_invalid", "segment and sequence must be bounded integers")
        if item["state_version"] is not None:
            raise _refuse(bad, "shape_invalid", "no state_version scheme is admitted by restricted-1")
        if (item["type"], "changes") not in requested:
            raise _refuse(E.RESULT_OUT_OF_SCOPE, "coverage_unit_unrequested", "changes were not requested")
        key = item["event_key"]
        if key is None:
            ops = set(job.operations) - set(job.event_sources)
            if item["effect"] != "observed_state":
                raise _refuse(bad, "state_not_supported", "a change without an event is a state observation")
        else:
            if not isinstance(key, str) or key not in parsed_keys:
                raise _refuse(bad, "event_unknown", "change cites no event of this result")
            ops = {parsed_keys[key]}
        try:
            entry, ident, sub, _attrs, native = P2._accept_native(item, job, registry, binding, profile, ops,
                                                                  "change")
        except ProtocolError as exc:
            if exc.code == E.RESULT_INVALID:
                raise _refuse(bad, "shape_invalid", exc.detail) from None
            raise
        if not profile.admits_change(item["type"], item["operation"], item["native"]):
            raise _refuse(bad, "shape_invalid", "change projection is not admitted for its operation")
        streams.setdefault((item["type"], sub), []).append((item["sequence"], item["segment"]))
        claims.append(dict(item=item, ident=ident, native=native))
    for seqs in streams.values():  # order-independent form of the 0.2 per-stream acquisition-order rule
        seqs.sort()
        if len({s for s, _ in seqs}) != len(seqs) or any(a[1] > b[1] for a, b in zip(seqs, seqs[1:])):
            raise _refuse(bad, "shape_invalid", "per stream, sequences are unique and segments follow them")
    return claims


def _changes(claims, job, profile, key_map, by_key):
    bad = E.CHANGE_REJECTED
    seen_citation = set()
    accepted, quarantined = {}, {}
    for c in claims:
        item, ident = c["item"], c["ident"]
        triple = (item["type"], item["change"], item["effect"])
        if item["event_key"] is not None:
            event, conflicted = key_map[item["event_key"]]
            api = event.record["api"]
            if api["outcome"] in ("failed", "in_progress") or triple not in \
                    profile.change_semantics(event.source, api["service"], api["name"], api["outcome"]):
                raise _refuse(bad, "change_semantics_unsupported", "the cited event does not support this change")
            anchor = event.identity
        else:
            conflicted = False
            observed = by_key.get(ident.key())
            if observed is None or observed[0].operation != item["operation"] or \
                    not profile.state_supports(item["type"], item["change"], item["effect"], observed[2]):
                raise _refuse(bad, "state_not_supported", "no observed state in this result supports the claim")
            anchor = observed[0].observation_id
        citation = (item["event_key"], ident.key(), item["change"], item["effect"])
        if citation in seen_citation:
            raise _refuse(bad, "duplicate_change", "the same claim cites the same evidence twice")
        seen_citation.add(citation)
        rci = resource_change_id(job.tenant_id, anchor, ident, item["change"], item["effect"])
        # A quarantined claim stays apart per conflicting variant; an authoritative one collapses on its RCI.
        target, slot = (quarantined, (rci, event.projection_digest)) if conflicted else (accepted, (rci, ""))
        prev = target.get(slot)
        target[slot] = AcceptedChange(rci, anchor, ident, item["type"], item["operation"], item["change"],
                                      item["effect"], item["basis"], c["native"], (prev.citations if prev else 0) + 1)
    return tuple(accepted[k] for k in sorted(accepted)), tuple(quarantined[k] for k in sorted(quarantined))


def _units(job, registry):
    out = set()
    for t, cap in job.requested_capabilities:
        subs = (None,) if registry.entry(t).sub_scope_path is None else job.sub_scopes
        out.update((t, s, cap) for s in subs)
    return out


def _covers(gap, unit):
    g_type, g_sub, g_cap, _reason = gap
    t, s, cap = unit
    if g_type is not None and g_type != t:
        return False
    if g_cap is not None and g_cap != cap:
        return False
    return g_sub == s if g_type is not None else g_sub in (None, s)


def _coverage(doc, job, manifest, registry, profile, resources_by_key, edges, derived):
    bad = E.RESULT_INVALID
    requested = {(t, c) for t, c in job.requested_capabilities}
    gaps = []
    for item in doc["gaps"]:
        _exact(item, ("type", "sub_scope", "capability", "reason"), bad, "shape_invalid", "gap")
        if item["reason"] not in GAP_REASONS:
            raise _refuse(bad, "shape_invalid", "gap reason is not a protocol gap reason")
        if item["capability"] is not None and (not _strs(item["capability"]) or
                                               item["capability"] not in CAPABILITIES):
            raise _refuse(bad, "capability_invalid", "gap capability is not a protocol capability")
        if item["type"] is None:
            if item["sub_scope"] is not None and item["sub_scope"] not in job.sub_scopes:
                raise ProtocolError(E.RESULT_OUT_OF_SCOPE, "gap sub-scope is outside the job")
            if item["capability"] is not None and not any(c == item["capability"] for _, c in requested):
                raise _refuse(bad, "coverage_unit_unrequested", "gap names a capability the job did not request")
            sub = item["sub_scope"]
        else:
            if item["type"] not in job.resource_types:
                raise ProtocolError(E.RESULT_OUT_OF_SCOPE, "gap reported for a type the job did not request")
            if item["capability"] is not None and (item["type"], item["capability"]) not in requested:
                raise _refuse(bad, "coverage_unit_unrequested", "gap names a capability the job did not request")
            sub = P2._scope_value(item["sub_scope"], job, registry.entry(item["type"]), "gap")
        if item["reason"] == "continuity_gap" and (item["capability"] != "changes" or job.mode != "watch"):
            raise _refuse(bad, "coverage_gap_contradiction", "a continuity gap applies to changes of a watch job")
        gaps.append((item["type"], sub, item["capability"], item["reason"]))
    if len(set(gaps)) != len(gaps):
        raise _refuse(bad, "shape_invalid", "duplicate gap")

    units = _units(job, registry)
    claims = {}
    for item in doc["coverage"]:
        _exact(item, ("type", "sub_scope", "capability", "outcome", "basis"), bad, "shape_invalid", "coverage")
        if not _strs(item["type"], item["capability"], item["outcome"], item["basis"]):
            raise _refuse(bad, "shape_invalid", "coverage fields are strings")
        if item["type"] not in job.resource_types:
            raise ProtocolError(E.RESULT_OUT_OF_SCOPE, "coverage claimed for a type the job did not request")
        sub = P2._scope_value(item["sub_scope"], job, registry.entry(item["type"]), "coverage")
        unit = (item["type"], sub, item["capability"])
        if unit not in units:
            raise _refuse(bad, "coverage_unit_unrequested", "coverage for a unit the job did not request")
        if unit in claims:
            raise _refuse(bad, "coverage_unit_duplicate", "a coverage unit is reported twice")
        if item["outcome"] not in OUTCOMES or item["basis"] not in OUTCOME_BASES.get(item["outcome"], ()):
            raise _refuse(bad, "coverage_outcome_invalid", "outcome and basis are not a protocol pair")
        claims[unit] = (item["outcome"], item["basis"])

    status = doc["status"]
    if status == "failed":
        if claims:
            raise _refuse(bad, "status_inconsistent", "a failed result carries no coverage")
        return (), tuple(sorted(gaps, key=_gap_key))
    missing = units - set(claims)
    if missing:
        raise _refuse(bad, "coverage_unit_missing", "a requested coverage unit has no outcome")
    for unit in sorted(claims, key=_unit_key):
        _check_unit(unit, claims, gaps, job, manifest, profile, resources_by_key, edges, derived)
    return (tuple(sorted(((t, s, c) + claims[(t, s, c)] for t, s, c in claims), key=_unit_key)),
            tuple(sorted(gaps, key=_gap_key)))


def _unit_key(unit):
    return tuple("" if v is None else v for v in unit)


def _gap_key(gap):
    return tuple("" if v is None else v for v in gap)


def _check_unit(unit, claims, gaps, job, manifest, profile, resources_by_key, edges, derived):
    bad = E.RESULT_INVALID
    t, s, cap = unit
    outcome, basis = claims[unit]
    covered = any(_covers(g, unit) for g in gaps)
    declared_ops = manifest.capabilities[t][cap]
    if not profile.admits_coverage(t, cap, outcome, basis, job.mode):
        raise _refuse(bad, "coverage_outcome_invalid", "the provider profile does not admit this outcome")
    if outcome == "unsupported":
        if declared_ops:
            raise _refuse(bad, "coverage_outcome_invalid", "unsupported needs a capability declared without operations")
        return
    if not declared_ops:
        raise _refuse(bad, "coverage_outcome_invalid", "a capability without operations is only unsupported")
    if basis == "query_window" and cap != "changes":
        raise _refuse(bad, "coverage_outcome_invalid", "query_window applies to changes only")
    if basis == "event_continuity" and cap != "changes":
        raise _refuse(bad, "coverage_outcome_invalid", "event_continuity applies to changes only")
    if outcome in ("partial", "unknown") and not covered and basis != "query_window":
        raise _refuse(bad, "coverage_gap_contradiction", "a non-complete outcome needs a covering gap")
    if outcome != "complete":
        return
    if covered:
        raise _refuse(bad, "coverage_gap_contradiction", "complete is claimed for a unit a gap covers")
    if not set(declared_ops) <= set(job.operations):
        raise _refuse(bad, "coverage_outcome_invalid", "complete needs every required operation in the job")
    inventory = claims.get((t, s, "inventory"), (None, None))[0]
    unit_resources = [r for r, sub, raw in resources_by_key.values() if r.type_key == t and sub == s]
    if cap == "health":
        if inventory != "complete" or not all(profile.health_observed(t, raw) for r, sub, raw in
                                              resources_by_key.values() if r.type_key == t and sub == s):
            raise _refuse(bad, "coverage_outcome_invalid", "complete health needs a reading for every resource")
    elif cap == "relationships":
        uids = {(r.type_key, I.parse_car(r.identity.car)[4]) for r in unit_resources}
        expected = {canonical.digest(e) for e in derived if (e["source"]["type"], e["source"]["uid"]) in uids}
        if inventory != "complete" or not expected <= edges:
            raise _refuse(bad, "coverage_outcome_invalid", "complete relationships need every derived edge")
        if not all(profile.relationships_observed(t, raw) for r, sub, raw in resources_by_key.values()
                   if r.type_key == t and sub == s):
            raise _refuse(bad, "coverage_outcome_invalid",
                          "complete relationships are contradicted by incomplete relationship evidence")
    elif cap == "changes" and basis != "event_continuity":
        raise _refuse(bad, "coverage_outcome_invalid", "complete changes need admitted event continuity")


def _edge_shapes(items):
    """Shape pre-check before the reused 0.2 edge rules, which use these fields as set and mapping keys."""
    bad = E.RELATIONSHIP_REJECTED
    for item in items:
        _exact(item, ("name", "source", "target", "basis", "evidence"), bad, "shape_invalid", "relationship")
        _exact(item["source"], ("type", "uid"), bad, "shape_invalid", "relationship source")
        _exact(item["target"], ("type", "uid", "name", "namespace"), bad, "shape_invalid", "relationship target")
        src, tgt = item["source"], item["target"]
        if not _strs(item["name"], item["basis"], item["evidence"], src["type"], src["uid"], tgt["type"]) or \
                not all(v is None or isinstance(v, str) for v in (tgt["uid"], tgt["name"], tgt["namespace"])):
            raise _refuse(bad, "shape_invalid", "relationship fields are strings")


def _trusted_boundary(job, manifest, binding, profile):
    """P3-GPT-009: the binding, job, manifest and profile must describe one trusted scope. Identifiers alone are
    not enough: a binding with the same tenant and binding IDs but another account, region or partition would
    otherwise form identities and provider event identities under the substituted scope. The profile's partition
    is compared on its own, because ``bound_scope`` has none: a profile bound to another partition with the same
    account and region would admit that partition's native identifiers under this binding's identities."""
    if not isinstance(binding, I.Binding) or \
            (binding.partition, list(binding.scope)) != (job.document["partition"], job.document["scope"]):
        raise _refuse(E.RESULT_JOB_MISMATCH, "binding_inconsistent", "binding scope differs from the job")
    if binding.provider != manifest.provider or binding.partition not in manifest.partitions:
        raise _refuse(E.RESULT_JOB_MISMATCH, "binding_inconsistent", "binding is outside the manifest")
    if profile.bound_scope() != binding.scope:
        raise _refuse(E.RESULT_INVALID, "binding_inconsistent", "profile is not bound to the trusted binding")
    if profile.bound_partition() != binding.partition:
        raise _refuse(E.RESULT_INVALID, "binding_inconsistent", "profile is not bound to the binding's partition")


def _exact_configuration(job, registry, profile):
    """Several adapter versions share 0.3, each with its own manifest, registry and trusted profile. The job (whose
    manifest was already compared with the one in use) and the registry in use must be exactly those the profile was
    reviewed for, whatever the result holds: an empty, failed or EC2-only result names no type that could tell the
    versions apart. The declaration must be four plain strings, so that nothing in it can match by comparison alone."""
    d, expected = job.document, profile.trusted_configuration()
    if type(expected) is not tuple or len(expected) != 4 or any(type(v) is not str for v in expected):
        raise _refuse(E.RESULT_INVALID, "binding_inconsistent", "profile declares no exact trusted configuration")
    stated = (d["adapter_id"], d["adapter_version"], d["manifest_digest"], d["registry_digest"])
    if stated != expected or getattr(registry, "digest", None) != d["registry_digest"]:
        raise _refuse(E.RESULT_INVALID, "binding_inconsistent",
                      "profile, adapter version, manifest and registry are not one trusted configuration")


def validate_result(doc, job, manifest, registry, binding, profile):
    """Accept a 0.3 result only inside its job, manifest, registry, binding and the trusted 0.3 profile."""
    return _validate_result(PROTOCOL_VERSION, doc, job, manifest, registry, binding, profile,
                            boundary=lambda _binding, trusted: _exact_configuration(job, registry, trusted))


def _validate_result(version, doc, job, manifest, registry, binding, profile, relationships=None, *, boundary):
    """Shared result rules for exact versions with the 0.3 result shape. ``relationships`` (None: the 0.3 rule,
    legacy targets through the 0.2 edge rules) is the version's edge rule:
    ``relationships(items, job, manifest, registry, binding, profile, by_uid) -> edges``. ``boundary`` is the
    version's own trusted-configuration check, ``boundary(binding, profile)``, run right after ``_trusted_boundary``
    and before any evidence is read. It has no default: a version cannot leave it out by omission."""
    bad = E.RESULT_INVALID
    _envelope(doc, "result", _RESULT, bad, version)
    if not isinstance(job, Job) or not isinstance(manifest, Manifest) or \
            manifest.digest != job.document["manifest_digest"] or \
            job.document.get("contract_version") != version or manifest.document.get("contract_version") != version:
        raise ProtocolError(E.RESULT_JOB_MISMATCH, f"a {_label(version)} job and its manifest are required")
    if not isinstance(profile, ProviderProfileV3) or profile.provider != binding.provider or \
            version not in profile.protocols:
        raise _refuse(bad, "shape_invalid", "a trusted 0.3 provider profile for the binding's provider is required")
    for name in ("job_id", "tenant_id", "binding_id", "adapter_id", "adapter_version", "manifest_digest"):
        if doc[name] != job.document[name]:
            raise ProtocolError(E.RESULT_JOB_MISMATCH, f"{name} differs from the originating job")
    if (binding.tenant_id, binding.binding_id) != (job.tenant_id, job.binding_id):
        raise ProtocolError(E.RESULT_JOB_MISMATCH, "binding differs from the originating job")
    _trusted_boundary(job, manifest, binding, profile)
    boundary(binding, profile)
    if doc["status"] not in STATUSES:
        raise _refuse(bad, "shape_invalid", "status must be complete, partial or failed")
    for name in ("resources", "coverage", "gaps", "changes", "relationships", "events", "principals"):
        if not isinstance(doc[name], list):
            raise _refuse(bad, "shape_invalid", f"{name} must be an array")
    for name in ("resources", "changes", "events"):
        if len(doc[name]) > job.limits["max_resources"]:
            raise _refuse(E.RESULT_LIMIT_EXCEEDED, "limit_exceeded", f"more {name} than the job allows")
    if len(doc["relationships"]) > 8 * job.limits["max_resources"]:
        raise _refuse(E.RESULT_LIMIT_EXCEEDED, "limit_exceeded", "more relationships than the job allows")
    if len(doc["principals"]) > MAX_PRINCIPALS:
        raise _refuse(E.RESULT_LIMIT_EXCEEDED, "limit_exceeded", "more principals than the protocol allows")
    if doc["principals"]:
        raise _refuse(bad, "principal_channel_not_empty", "restricted-1 requires an empty principal channel")
    diagnostics = _counters(doc["diagnostics"], DIAGNOSTICS, "shape_invalid", "diagnostics")
    refusals = _counters(doc["refusals"], REFUSAL_CODES, "refusal_code_unknown", "refusals")

    resources, by_key, by_uid = _resources(doc["resources"], job, registry, binding, profile)
    if doc["events"] and not any(c == "changes" for _, c in job.requested_capabilities):
        raise _refuse(E.RESULT_OUT_OF_SCOPE, "coverage_unit_unrequested", "events need the changes capability")
    parsed = _events(doc["events"], job, manifest, binding, profile)
    claims = _change_items(doc["changes"], job, registry, binding, profile,
                           {p["key"]: p["record"]["operation"] for p in parsed})

    def change_sig(key):
        cited = sorted([c["ident"].car, c["ident"].generation or "", c["item"]["change"], c["item"]["effect"]]
                       for c in claims if c["item"]["event_key"] == key)
        return canonical.digest({"cited": cited})

    events, quarantined_events, key_map, collapsed = _group_events(parsed, job, change_sig)
    changes, quarantined_changes = _changes(claims, job, profile, key_map, by_key)

    if doc["relationships"] and not any(c == "relationships" for _, c in job.requested_capabilities):
        raise _refuse(E.RESULT_OUT_OF_SCOPE, "coverage_unit_unrequested", "edges need the relationships capability")
    if relationships is None:
        _edge_shapes(doc["relationships"])
        edges = P2._edges(doc["relationships"], job, registry, binding, profile, by_uid)
    else:
        edges = relationships(doc["relationships"], job, manifest, registry, binding, profile, by_uid)
    edge_keys = {canonical.digest(item) for item in doc["relationships"]}
    derived = profile.derive([(t, native) for (t, _uid), (_i, _s, native) in sorted(by_uid.items())]) \
        if by_uid else []
    coverage, gaps = _coverage(doc, job, manifest, registry, profile, by_key, edge_keys, derived)

    status = doc["status"]
    if status == "complete":
        if gaps or any(c[3] != "complete" for c in coverage):
            raise _refuse(bad, "status_inconsistent", "a complete result has every unit complete and no gaps")
    elif status == "partial":
        if all(c[3] == "complete" for c in coverage):
            raise _refuse(bad, "status_inconsistent", "a partial result has at least one non-complete unit")
    elif resources or doc["events"] or doc["changes"] or doc["relationships"] or not gaps:
        raise _refuse(bad, "status_inconsistent", "a failed result carries no evidence and at least one gap")
    # apparent_clock_discrepancies counts affected events (each authoritative event or quarantined variant once);
    # apparent_clock_discrepancy_deliveries counts flagged deliveries. Neither is a refusal or a contradiction.
    host = {"apparent_clock_discrepancies": sum(1 for e in events + quarantined_events
                                                if e.apparent_clock_discrepancy),
            "apparent_clock_discrepancy_deliveries": sum(1 for e in events + quarantined_events
                                                         for d in e.deliveries if d[4]),
            "changes_collapsed": sum(c.citations - 1 for c in changes + quarantined_changes),
            "events_collapsed": collapsed, "quarantined_changes": len(quarantined_changes),
            "quarantined_events": len(quarantined_events)}
    edges_sorted = tuple(sorted(edges, key=lambda e: canonical.digest(
        [e.name, e.source.car, e.target_type, e.target.car if e.target else "", e.target_name or "", e.basis,
         e.evidence])))
    return AcceptedResult(job.job_id, status, tuple(resources), tuple(events), tuple(quarantined_events), changes,
                          quarantined_changes, edges_sorted, coverage, gaps, diagnostics, refusals, host)


def decode_result(data, job, manifest, registry, binding, profile):
    """Parse 0.3 result bytes within the job's output limit (canonical profile: no floats, no lone
    surrogates, bounded depth and size) and validate them."""
    return validate_result(_parse_result(data, job), job, manifest, registry, binding, profile)


def _parse_result(data, job):
    limits = canonical.Limits(max_bytes=min(job.limits["max_output_bytes"], canonical.CEILING_BYTES))
    try:
        doc = canonical.loads(data, limits)
    except ContractError as exc:
        code = E.RESULT_LIMIT_EXCEEDED if exc.code == CE.DOCUMENT_TOO_LARGE else E.RESULT_INVALID
        raise _refuse(code, "limit_exceeded" if code == E.RESULT_LIMIT_EXCEEDED else "shape_invalid",
                      "result is not canonical-profile JSON within the job limit: " + exc.code) from None
    return doc


def failed_result(job, reason):
    """A platform-side failed 0.3 result for a job whose adapter produced no acceptable output."""
    return _failed_result(PROTOCOL_VERSION, job, reason)


def _failed_result(version, job, reason):
    if reason not in GAP_REASONS:
        raise _refuse(E.RESULT_INVALID, "shape_invalid", "gap reason is not a protocol gap reason")
    d = job.document
    return {"contract_version": version, "kind": "result", "job_id": d["job_id"],
            "tenant_id": d["tenant_id"], "binding_id": d["binding_id"], "adapter_id": d["adapter_id"],
            "adapter_version": d["adapter_version"], "manifest_digest": d["manifest_digest"], "status": "failed",
            "resources": [], "coverage": [],
            "gaps": [{"type": None, "sub_scope": None, "capability": None, "reason": reason}],
            "changes": [], "relationships": [], "diagnostics": {k: 0 for k in DIAGNOSTICS}, "events": [],
            "principals": [], "refusals": {k: 0 for k in REFUSAL_CODES}}


# --------------------------------------------------------------------------------------------- dispatch

_PROTOCOLS = (P1.PROTOCOL_VERSION, P2.PROTOCOL_VERSION, PROTOCOL_VERSION)


def select_protocol(document):
    """Isolated, testable version-dispatch boundary (not wired into the worker or runtime).

    Returns the module that owns ``document``'s exact ``contract_version``. Unknown versions are refused;
    nothing is coerced or upgraded.
    """
    version = document.get("contract_version") if isinstance(document, dict) else None
    if not isinstance(version, str) or version not in _PROTOCOLS:
        raise ProtocolError(E.PROTOCOL_VERSION_MISMATCH, "unsupported protocol version")
    from . import protocol_v3 as P3
    return {P1.PROTOCOL_VERSION: P1, P2.PROTOCOL_VERSION: P2, PROTOCOL_VERSION: P3}[version]
