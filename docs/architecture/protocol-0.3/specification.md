# `ca-adapter-protocol/0.3`: proposed specification

**Status: PROPOSED DESIGN, NOT IMPLEMENTED.** This specification elaborates [CA-DEC-010](../adr/CA-DEC-010.md), which stays Proposed. Nothing here changes an executable contract, a vector, a migration or an adapter. Field names, codes and limits are proposals for review; every numeric limit is provisional. Where this text says "MUST", it states what a later implementation would have to do if the design is accepted.

**Amended 2026-12-17** by the [owner dispositions and reconciliation](reconciliation.md) (D-1 to D-14, P3-GPT-001 to 006). Where the two differ, the reconciliation governs.

Sections: [1 Scope](#scope) · [2 Envelope](#envelope) · [3 Events](#events) · [4 Resource-level changes](#changes) · [5 Identity model](#identity) · [6 Temporal evidence](#time) · [7 Actors and the principal channel](#actors) · [8 Lifecycle and host validation](#lifecycle) · [9 Provenance, integrity and replay](#provenance) · [10 Deduplication and conflicts](#dedup) · [11 Diagnostics and refusals](#diagnostics) · [12 Backward compatibility](#compat)

## <a id="scope"></a>1. Scope and principles

0.3 adds what 0.2 cannot express truthfully: provider events as their own records, resource-level changes that reference them, temporal evidence with stated precision, provider-recorded actors as privacy-preserving references, and the difference between a requested operation and a completed state transition. Per-capability coverage (P-2) is specified separately in [p2-coverage.md](p2-coverage.md).

Principles, each carried over from existing accepted rules:

1. **No fabrication.** No precision, interval, actor, continuity, completeness or causal order is added that the provider evidence does not state (CA-DEC-003; CA-PRQ-PRN-004).
2. **Host over adapter.** Whatever the host can check, it checks; adapter assertions are refused when they exceed what the trusted provider profile admits (0.2 `ProviderProfile`, AWS-GPT-003).
3. **Identity from trusted bindings.** Tenant, binding, account, region, cluster and namespace come from the trusted binding, never from adapter output (CA-PRQ-URM-001; `ca-evidence-id-sha256/0.1-provisional`).
4. **Raw personal identifiers never persist.** Principal identifiers cross the adapter boundary only through the principal channel and are replaced by tenant-keyed references before anything is stored (§7).
5. **Order is not causality.** `sequence`, sorting, page position and acquisition order are never chronology or causal evidence (`ca-time-interval/0.2-provisional`).
6. **Exact versions.** 0.1 and 0.2 stay unchanged and accepted only as themselves; 0.3 is adopted explicitly per manifest (§12).

## <a id="envelope"></a>2. Envelope

All three documents keep the 0.2 envelope rules (`contract_version`, `kind`, exact field sets, canonical-profile JSON `ca-jcs-profile/0.1-provisional`, integers only).

**Manifest (`adapter-manifest`).** The 0.2 fields, plus:

| Field | Meaning |
|---|---|
| `evidence_sources` | For each event-source operation: `{operation, source, id_scheme, clock_domain_id, timestamp_kinds, actor_schemes, projection}`. `source` is a registered source name (for example `aws.cloudtrail`); `id_scheme` names the provider event identity scheme (§5.1) or `unavailable`; `actor_schemes` lists the principal schemes the adapter may send (empty for sources without actors); `projection` pins the projection version |
| `capabilities` | P-2 only: per resource type, the capabilities the adapter can acquire and the operations each needs ([p2-coverage.md](p2-coverage.md)) |

**Job (`job`).** The 0.2 fields, plus:

| Field | Meaning |
|---|---|
| `actor_policy` | Set by the platform from tenant policy, never by the adapter: `project` (send provider-recorded principals through the channel) or `withhold` (send none; actors become `withheld`) |
| `requested_capabilities` | P-2 only: the `(type, capability)` pairs the job requests |
| `time_window` | For event-source operations: the provider-time query window `{start_raw, end_raw}` as RFC 3339 text, in the source's clock domain |

**Result (`result`).** The 0.2 fields, with `changes` redefined (§4), plus:

| Field | Meaning |
|---|---|
| `events` | Provider events (§3) |
| `principals` | The principal channel (§7.4) |
| `refusals` | Fixed refusal-code counters (§11) |

`coverage` and `gaps` take the P-2 shape when P-2 is approved; otherwise they keep the 0.2 shape exactly.

## <a id="events"></a>3. Provider events

An event is one provider-recorded occurrence as projected by the adapter. It is evidence on its own, whether or not it resolves to a resource.

```json
{
  "event_key": "e1",
  "operation": "cloudtrail:LookupEvents",
  "provider_event": {"id_scheme": "aws.cloudtrail.event_id", "id": "3f1c…", "status": "present"},
  "scope": ["111122223333", "eu-west-1"],
  "api": {"service": "ec2.amazonaws.com", "name": "TerminateInstances", "outcome": "accepted"},
  "time": {
    "occurred": {"raw": "2026-01-01T09:00:10Z", "timestamp_kind": "aws.cloudtrail.event_time"},
    "recorded": null,
    "observed": {"lower_ms": 1767258011000, "upper_ms": 1767258011420}
  },
  "actor": {"availability": "present", "attribution": "provider_recorded", "kind": "role_session",
            "principal": "p1", "issuer": "p2", "via_service": false},
  "provenance": {"page": 1, "position": 3},
  "native": {}
}
```

| Field | Rules |
|---|---|
| `event_key` | Result-local handle, `[a-z][a-z0-9]{0,15}`, unique in the result. Not an identity; never persisted as one |
| `operation` | One of the job's event-source operations, declared in `evidence_sources` |
| `provider_event` | `{id_scheme, id, status}`. `status` is `present` (then `id` matches the scheme's pattern) or `unavailable` (then `id` is null). The scheme must equal the manifest's scheme for this operation |
| `scope` | The provider receiving scope as projected; must equal the trusted binding scope ([reconciliation §3](reconciliation.md#gpt-001)) |
| `api` | `{service, name, outcome}`. `outcome` is `accepted`, `failed`, `in_progress`, `unknown` or `not_applicable` (sources that record state, not requests, such as a Kubernetes watch). `service` and `name` match bounded ASCII patterns from the trusted profile |
| `time` | §6 |
| `actor` | §7 |
| `provenance` | `{page, position}`: bounded integers locating the event in the acquisition. Delivery metadata: validated, then excluded from identity and content digests (§9) |
| `native` | Allowlisted provider fields only, checked by the trusted profile as in 0.2. Never contains principals, access-key IDs, session tokens, source IPs, user agents, request or response bodies |

An event with no resolvable resource (for example a call whose target is outside the binding, or whose resource field is absent) is still a valid event with zero changes. The adapter counts it in `refusals.event_unresolved` only when it withholds it; otherwise it is reported and persisted without resource links.

## <a id="changes"></a>4. Resource-level changes

A change is one claim about one resource, optionally citing one event. One event may support several changes (one per affected resource). Several events may support changes to the same resource.

```json
{"type": "aws.ec2.instance", "operation": "cloudtrail:LookupEvents", "event_key": "e1",
 "change": "deleted", "effect": "requested", "basis": "observed",
 "segment": 0, "sequence": 7, "state_version": null, "native": {"InstanceId": "i-0abc…"}}
```

| Field | Rules |
|---|---|
| `type`, `operation`, `native`, `segment`, `sequence` | As in 0.2. `sequence` stays an acquisition order: strictly increasing per stream, explicitly non-causal |
| `event_key` | The supporting event, or null. Required when `basis` is `observed` and the operation is an event source with events; null for `inferred` changes and for state observations without a provider event |
| `change` | `added`, `modified` or `deleted`: the direction of the claim. Its meaning is always qualified by `effect`; it is never read alone |
| `effect` | `requested`, `transition_started`, `transitioned`, `observed_state` or `inferred` (§8) |
| `basis` | `observed` or `inferred`, as in 0.2. `effect: inferred` requires `basis: inferred` and the 0.2 inferred-change preconditions |
| `state_version` | Optional object-version token `{scheme, value}` for state observations (for example a Kubernetes object's resourceVersion); never an event identity, never an order across types (§5.4) |

Failed requests produce events with `api.outcome: failed` and **no change**.

## <a id="identity"></a>5. Identity model

Four kinds of identity are kept apart. None is derived from another by truncation or reuse. Exact algorithm labels, canonical inputs, observation identities and the anchor of every change kind are in [reconciliation §4](reconciliation.md#gpt-002).

| Identity | Purpose | Derived from | Used for deduplication |
|---|---|---|---|
| Provider event identity (PEI) | Recognize the same provider event across deliveries, pages, jobs and bindings of one tenant | Trusted scope plus the provider's own identifier (§5.1) | Yes, of events only |
| Acquisition identity | Locate one delivery of an event | `job_id`, `operation`, `page`, `position` | No |
| Resource-change identity (RCI) | Recognize the same resource-level claim | PEI (or the observation identity when no PEI exists), resource `car:` identity, `change`, `effect` | Yes, of changes |
| Persistence identity | Database surrogate keys | Assigned by storage | Never exposed in the protocol |

### 5.1 Provider event identity

`pei = ca-provider-event-id-sha256/0.1:<hex>` over the canonical bytes of `{algorithm, tenant_id, source, id_scheme, provider_scope, id}`:

- `tenant_id` comes from the binding. The same provider identifier in two tenants yields two unrelated identities.
- `provider_scope` comes from the trusted binding and the profile, never from the event: the AWS account and region, the Azure subscription, the GCP project and log name. A provider identifier is unique only within its documented scope, and the scope makes that explicit.
- Per-source schemes are in [provider-mapping.md](provider-mapping.md). Where a provider documents uniqueness only together with another field (GCP `insertId` with `timestamp`), the scheme's `id` is the canonical concatenation of both.
- `status: unavailable` yields **no** PEI. Such events are never merged with each other by content similarity; each delivery remains its own observation.

### 5.2 Resource-change identity

`rci = ca-resource-change-id-sha256/0.1:<hex>` over `{algorithm, anchor, car, change, effect}`, where `anchor` is the PEI, or, without one, the event's evidence observation identity (so no cross-delivery deduplication is claimed).

**Uniqueness is on the RCI, never on the PEI alone.** One CloudTrail `RunInstances` event launching three instances yields one PEI and three RCIs. A constraint on the provider event ID alone would discard two legitimate changes; it is prohibited (design consideration 1).

### 5.3 Scope, cross-account and cross-subscription events

- An event is accepted only if the provider-reported receiving scope (CloudTrail `recipientAccountId` and region, Azure `subscriptionId`, GCP project) equals the binding's scope; otherwise it is refused with `event_scope_mismatch`.
- A resource reference outside the binding (another account's ARN, another subscription's resource ID) never creates a `car:` identity. The reference is counted as `event_resource_out_of_scope`; the event stays valid.
- An actor from another account or tenant is legitimate provider evidence. It is represented only as a tenant-keyed reference (§7), so the platform cannot correlate it with the same principal in another tenant.

### 5.4 Object versions are not event identities

A Kubernetes watch event carries no provider event identifier. The object's `metadata.uid` with its `resourceVersion` identifies an **object state version** (`state_version.scheme = k8s.object_resource_version`). It may deduplicate repeated deliveries of the same observed state of the same object. It is not a globally unique event identifier and not a causal sequence: Kubernetes documents resourceVersions as comparable only within one resource type ([provider-mapping.md](provider-mapping.md)), and the existing comparison rule (`k8s-1.37-decimal`) is used only for watch-continuity proofs, never for chronology (design consideration 2).

### 5.5 Deletion and re-creation

- Where the provider identifier differs per incarnation (Kubernetes `uid`, EC2 instance ID), re-creation under the same name yields a new `car:` identity and the histories stay separate.
- Where the provider identifier is name-based (Azure resource IDs), re-creation under the same name maps to the same `car:` identity. Continuity is then **ambiguous** unless provider evidence distinguishes incarnations (CA-PRQ-URM-002). 0.3 records a deletion followed by an addition as two changes and never merges them into "modified". Distinguishing Azure incarnations is an open item for CA-MS-07 ([decisions](README.md#decisions), D-11).

## <a id="time"></a>6. Temporal evidence

0.3 reuses `ca-time-interval/0.2-provisional` unchanged. Adapters send only **source inputs** (raw text, timestamp kind, clock domain identity, optional declared precision). The host derives every parsed instant and interval itself, exactly as `SourceTimestamp.from_record` does, so an adapter cannot assert a derived interval.

| Time | Who states it | Field | Clock domain |
|---|---|---|---|
| Occurrence | Provider | `time.occurred` (raw text, kind); null when the source states none | The source's registered provider domain (for example `aws.cloudtrail`) |
| Occurrence interval | Host-derived | Not sent | From the raw text's precision: `[t, t + precision)` |
| Provider recording | Provider | `time.recorded` (Azure `submissionTimestamp`, GCP `receiveTimestamp`); null when not given (CloudTrail `LookupEvents`) | The source's recording domain |
| Adapter observation | Adapter | `time.observed {lower_ms, upper_ms}`: the bracket from request sent to response received | `ca.worker.wall` |
| Host ingestion | Host only | Added on persistence; an adapter can never send it | `ca.host.wall` |

### 6.1 Precision and boundaries

- Precision comes from the text: whole seconds give 1 s; `n` fraction digits give 10^-n s. A source may declare a coarser precision; never a finer one. No digits are invented.
- The source is assumed to truncate: the instant lies in `[t, t + precision)`. Intervals are carried as inclusive integer milliseconds `[lower, upper]` meaning `[lower ms, upper + 1 ms)`; sub-millisecond bounds widen outward.
- A leap second (`:60`) or unparseable text is kept as raw text with no instant; such an event is unordered against everything.

### 6.2 Clock domains and skew

- Each provider source registers its clock domains in a reviewed clock-domain registry (an additive extension of the source registry). Provider domains have `status: unknown` (no known offset to the reference clock). Whether they may declare `continuity: declared_continuous` is an owner decision (D-3). Without it, the existing contract fails closed and **every** provider-time comparison is `unordered`.
- With continuity declared, events in the **same** provider domain are ordered only when intervals do not overlap. Events in different domains (CloudTrail versus Azure, provider versus `ca.worker.wall`) stay unordered unless a bounded offset is declared, which the current contract allows only for fixtures.
- **Skew check** *(amended)*. If an occurrence interval's lower bound, read as UTC, exceeds the observation bracket's upper bound by more than 300 s (D-10), the event is accepted and flagged as an **apparent clock discrepancy**. The two domains are not proven comparable, so this is never a contradiction, never chronology and never a rewrite. Proven contradictions, unknown comparability and delayed observation are distinguished in [reconciliation §5](reconciliation.md#gpt-003).
- **Delayed delivery.** A delay between occurrence and observation is normal (CloudTrail documents typical delivery "within an average of about 5 minutes", not guaranteed; Azure "within 3 to 20 minutes"). Delay never changes an event's time. When the job's query window may miss late events, the stream reports `continuity_gap` (0.2) or a P-2 `changes` outcome of `partial` (§P-2).
- **Contradictory timestamps.** Within one projected event, contradictory provider times (CloudTrail outer versus embedded record beyond the documented precision difference) are refused as in the AWS-GPT-002 correction. Across events with one PEI, different times make the PEI conflicted (§10).

### 6.3 Worked examples

Bounds below are milliseconds after `2026-01-01T09:00:00Z` for readability; the contract uses Unix epoch milliseconds.

| Case | Raw text (same domain unless stated) | Derived interval | Outcome |
|---|---|---|---|
| Whole second | `09:00:10Z` | `[10000, 10999]` | Precision 1 s |
| Millisecond | `09:00:10.500Z` | `[10500, 10500]` | Precision 1 ms |
| Tenth of a second | `09:00:10.5Z` | `[10500, 10599]` | Precision 100 ms; not equal to `10.500Z` |
| Microsecond | `09:00:10.500123Z` | `[10500, 10500]` | Precision 1 µs, widened outward to whole ms |
| Equal recorded instant, different precision | `10Z` versus `10.500Z` | `[10000, 10999]` and `[10500, 10500]` | Overlap: **unordered**, not equal, not a conflict |
| Overlapping intervals | `10Z` versus `10.999Z` | `[10000, 10999]` and `[10999, 10999]` | Overlap: unordered |
| Definitely ordered | `10.100Z` versus `10.300Z` | `[10100, 10100]` and `[10300, 10300]` | First precedes second (continuity declared) |
| Ambiguous across sources | CloudTrail `10Z` versus Azure `10.5000000Z` | Different domains, unknown offset | Unordered |
| Clock uncertainty | Fixture domain with offset 0 ± 2000 ms: `10.000Z` versus `11.000Z` | `[8000, 12000]` and `[9000, 13000]` after widening | Unordered |
| Equal instants, two events | Two CloudTrail events, both `10Z` | Identical intervals | Unordered; `sequence` or event ID sorting establishes nothing |

## <a id="actors"></a>7. Actors and the principal channel

### 7.1 Actor record

| Field | Values |
|---|---|
| `availability` | `present`, `unavailable` (the source records no actor, for example a Kubernetes watch), `withheld` (an actor exists but policy or projection removed it; always when `actor_policy` is `withhold`), `unknown` (the source records an actor but its type or identity cannot be determined, for example CloudTrail type `Unknown`) |
| `attribution` | `provider_recorded`, or null when `availability` is `unavailable`. `inferred` is reserved for later analysis layers with their own cited evidence and is refused from adapters |
| `kind` | `user_account`, `account_root`, `federated_user`, `role_session`, `service_principal`, `workload_identity`, `provider_managed_identity`, `provider_service`, `anonymous`, `unknown` |
| `principal` | Key of a principal-channel entry, or null |
| `issuer` | For `role_session` and `federated_user`: the key of the issuing role or user, or null |
| `via_service` | True when the provider records that a service made the call on the actor's behalf (CloudTrail `invokedBy`) |

**No human is asserted.** `user_account` means a named user identity; it may be a person or shared automation. A `role_session` identifies a role and a session, not an individual: many people or workloads may assume the same role. Nothing in 0.3 states that an actor is a human. That judgement, if ever made, belongs to a later reviewed layer.

Absent actor information is always explicit: `availability` is required on every event. `present` requires a non-null `principal`; every other availability requires `principal: null` and `issuer: null`. An inconsistent actor record refuses its event (`event_record_inconsistent`).

### 7.2 Principal references

`principal_ref = ca-principal-ref/0.1:<key_version>:<64 hex>` where the hex is `HMAC-SHA-256(K[tenant, key_version], "ca-principal-ref/0.1" ‖ 0x00 ‖ scheme ‖ 0x00 ‖ canonical_value)`.

- **Tenant-scoped.** One key per tenant. The same principal in two tenants yields unrelated references; cross-tenant correlation is prohibited by construction and by policy (no API, query or report joins references across tenants).
- **Domain separation.** The algorithm label and the scheme are inside the MAC input, so a reference for one scheme never equals one for another scheme, and the key is never reused for any other purpose (a separate key, not a derivation shared with other features).
- **Canonicalization** happens in the host before the MAC, per scheme in the trusted profile. Examples: an AWS assumed-role ARN canonicalizes to the role ARN (the session name is removed; see D-4); case is preserved where the provider treats identifiers as case-sensitive; no Unicode normalization (values are ASCII-only by the channel rules).
- **Key versions and rotation.** `key_version` is part of the reference. Rotation creates a new version for new evidence; stored references are never rewritten. References under different versions are not linkable unless the platform records a within-tenant mapping at rotation, which is itself linkage data (D-5).
- **Stability and correlation limits.** Within one tenant and key version, the same canonical principal always yields the same reference, so references support "same actor" queries within the tenant. They do not reveal the identity and cannot be reversed without the key and a candidate identifier.
- **Personal data.** Keyed digests remain pseudonymous personal data. They follow the evidence retention classes (CA-DEC-005); destroying a tenant key prevents recomputation but does not anonymize references that are already stored, because they still link events to one another (D-6).
- **Unknown actors** have no reference: `principal: null` with `availability` `unknown`, `unavailable` or `withheld`.

### 7.3 Display and lookup

The raw principal is never returned by any API. Displays show the reference (shortened) and kind. Whether a tenant user may look up "which events did principal X perform" by submitting X for digesting within their own tenant is an owner decision (D-7).

### 7.4 The principal channel (a new trust boundary)

`principals` is a separate top-level array: `[{key, scheme, value}]`.

| Rule | Proposal (provisional values) |
|---|---|
| Count | At most 256 entries per result; each referenced by at least one event; unreferenced entries refuse the result |
| Key | `[a-z][a-z0-9]{0,15}`, unique |
| Scheme | One of the manifest's `actor_schemes` for the event's source; each scheme has a trusted pattern in the provider profile |
| Value | ASCII printable only (0x21 to 0x7E), at most 512 bytes, full-match against the scheme pattern (for example an IAM or STS ARN pattern, an Azure object ID GUID, a Kubernetes username pattern). No whitespace, control characters, non-ASCII or lone surrogates |
| Refusal | A value failing any rule refuses the **event** that references it (`principal_invalid`) and is never echoed; a malformed channel (wrong shape, duplicate key, oversize) refuses the result |
| Handling | The host validates, canonicalizes and digests each value in memory, then drops it. The raw value is excluded from the stored result, the result digest's stored form, logs, metrics, traces, diagnostics, error messages (fixed text only), audit records and crash reports; crash dumps are disabled for the adapter and validation processes |
| Policy | When `actor_policy` is `withhold`, the channel must be empty; any entry refuses the result |

The channel exists so that principals never travel inside `native`, where the field allowlist would treat them as ordinary provider data.

## <a id="lifecycle"></a>8. Lifecycle semantics and host validation

### 8.1 Effects

| Evidence | Event `api.outcome` | Change `effect` | Establishes |
|---|---|---|---|
| An API request was received but its outcome is not recorded | `unknown` | none, or `requested` only if the profile admits it | Nothing about state |
| The provider accepted a request | `accepted` | `requested` | The request was accepted. Not that the target state was reached |
| A request failed | `failed` | none | No change |
| The provider records that a transition began (an intermediate state) | `accepted` or `not_applicable` | `transition_started` | The resource entered an intermediate state at the recorded time |
| The provider records the target state reached | `not_applicable` or `accepted` | `transitioned` | The transition completed, per the provider |
| An inventory listing shows the state | none | `observed_state` | The state at the observation bracket |
| A difference between two complete, consistent listings across a gap | none | `inferred` | A change occurred somewhere inside the gap interval |
| A long-running operation started but no final record was seen | `in_progress` | none | Nothing about outcome; the operation stays open |

State evidence, failed operations and the refusal of inferred changes in the first increment are specified in [reconciliation §8](reconciliation.md#gpt-006).

Persistence and the engine MUST read `change` together with `effect`. Only `transitioned`, `observed_state` and `inferred` may update resource state in later persistence; `requested` and `transition_started` never close a lifecycle. An accepted termination request therefore never establishes deletion (design consideration 6).

### 8.2 AWS EC2 operations (proposed mapping for the AWS profile)

| CloudTrail event (successful, `AwsApiCall`, not read-only) | Proposed change and effect | Why |
|---|---|---|
| `RunInstances` | `added`, `requested` | Accepted launch. Whether each instance reached `running` is shown only by later state evidence |
| `StartInstances` | `modified`, `requested` | Start accepted; `pending` to `running` not established |
| `StopInstances` | `modified`, `requested` | Stop accepted; `stopping` to `stopped` not established |
| `TerminateInstances` | `deleted`, `requested` | AWS documents that the call returns the state change (for example `running` to `shutting-down`) and is idempotent; acceptance is not termination |
| `ModifyInstanceAttribute` | `modified`, `requested` | Attribute change accepted |
| Any of the above with `errorCode` | event `failed`, no change | A failed call changes nothing |
| `DescribeInstances` showing state `terminated` | `deleted`, `observed_state` | AWS documents terminated instances remain visible for a short time (about an hour); this observation closes the lifecycle |
| Absent from a complete `DescribeInstances` across a gap | `deleted`, `inferred` | 0.2 inferred-change rule, unchanged |

A future EC2 state-change notification source (EventBridge) could yield `transition_started` or `transitioned`; it is not designed here.

Equivalent reasoning: an Azure Administrative event with status `Started` is `in_progress`; a final `Succeeded` record is `requested` by default and may become `transitioned` only for operation and type pairs the trusted Azure profile lists after V3 sandbox evidence (D-12). A Kubernetes watch `ADDED` or `MODIFIED` is `observed_state` of the stored object; `DELETED` is `deleted`, `observed_state`: removal from API storage, not proof that a workload's processes ended. Kubernetes audit `ResponseComplete` for a `delete` verb is `requested` with outcome from `responseStatus`.

### 8.3 Host validation of semantic change kinds

This closes the limitation recorded at the PR #63 integration: the 0.2 AWS `admits_change` checks the operation and projection, not the change kind.

The 0.3 provider profile interface (a new class beside the 0.2 `ProviderProfile`, which stays unchanged) adds:

| Method | Returns |
|---|---|
| `admits_event(source, operation, api_service, api_name, outcome)` | Whether this event may come from this operation |
| `change_semantics(source, api_name, outcome)` | The closed set of `(type, change, effect)` triples the provider evidence can support, from a reviewed table |
| `admits_state_change(type, operation, change, effect)` | For changes without an event (state observations, inferred) |
| `principal_schemes(source)` and `canonical_principal(scheme, value)` | §7 |
| `clock_domains(source)` | §6 |
| 0.2 methods | `conforms`, `derive`, `admits_resource`, `admits_coverage` keep their meaning |

Host rule: a change citing an event is accepted only if its `(type, change, effect)` is in `change_semantics(...)` of that event's `(source, api.name, api.outcome)`. For example `(aws.ec2.instance, deleted, transitioned)` citing a `TerminateInstances` event is refused with `change_semantics_unsupported`. The table is reviewed configuration, versioned with the profile; the host therefore enforces the supported lifecycle interpretations rather than trusting the adapter's.

## <a id="provenance"></a>9. Provenance, integrity and replay

- **Projected, not original.** Every 0.3 event is a projection by a pinned `projection` version, never the provider's original response. Results never claim to be originals. Retaining original response bytes for custody is not proposed (it conflicts with minimization) and is an owner decision (D-9).
- **Canonical serialization.** `ca-jcs-profile/0.1-provisional` unchanged: integers only, times as raw strings, no floats.
- **Content digest** of an event: canonical digest of `{algorithm, source, id_scheme, provider_event.id, api, time source inputs, actor (with principal references, not raw values), native}`. Excluded: `event_key`, `provenance`, the observation bracket and all host-derived intervals, following the existing evidence rule that delivery metadata and derived times are not content.
- **Result digest.** The host stores the result in its accepted form, with principal values replaced by references; the stored form's canonical digest is the result's custody digest. The raw received bytes are not stored (they contain principals).
- **Identity derivation** (§5) uses only trusted binding values, provider identifiers and canonical content.
- **Deterministic replay.** Replay of stored 0.3 evidence uses stored references and source inputs; it needs no key and derives identical intervals, identities and digests. Conformance vectors use a fixed, published test key (version `test-0`) so expected references are reproducible; no production key is ever used in vectors.
- **Historical evidence.** Profiles 1 to 5, rule profiles 1 to 4, 0.1 and 0.2 vectors, recordings and replay digests are not touched; 0.3 adds new algorithm labels and does not reinterpret old ones (CA-PRQ-PRN-007, CA-DEC-009).

## <a id="dedup"></a>10. Deduplication and conflicts

Rules are defined on identities and content digests only, so the outcome does not depend on delivery order, page order or acquisition order (design consideration 9):

| Situation | Within one result (adapter and host) | Across results (persistence ledger) |
|---|---|---|
| Same PEI, same content digest | Second copy dropped, `diagnostics.duplicates` incremented | Recorded as another observation of the same event |
| Same PEI, different content digest | The adapter withholds all copies (`refusals.event_conflicting_duplicate`); copies that reach the host are quarantined, none authoritative ([reconciliation §6](reconciliation.md#gpt-004)) | The PEI becomes **conflicted**: every variant retained in quarantine, none authoritative; changes anchored on it are marked conflicted and not used for state |
| No PEI | No deduplication | No deduplication; each observation stands alone |
| Same RCI from different deliveries | Kept once | Recorded as another citation of the same change |
| Same object state version (`uid`, `resourceVersion`) | Kept once | Recorded as another observation of the same state |

The final state of the ledger is the same for any delivery order, matching `EvidenceLedger` semantics in `ca-evidence/0.1-provisional`.

## <a id="diagnostics"></a>11. Diagnostics and refusals

`diagnostics` keeps the six 0.2 counters (values only). `refusals` is the adapter-reported fixed map of refusal codes to counts, never values: for example `event_conflicting_duplicate`, `event_scope_mismatch`, `event_resource_out_of_scope`, `event_record_inconsistent`, `event_time_invalid`, `principal_invalid`, `change_semantics_unsupported`, `event_unresolved`. The set is closed per protocol version; unknown codes refuse the result.

## <a id="compat"></a>12. Backward compatibility

- **Exact version.** Each manifest declares exactly one protocol version. The host dispatches on `contract_version` to the matching validator; a 0.3 decoder refuses 0.1 and 0.2 documents and vice versa (`protocol_version_mismatch`, as today). An unsupported version refuses the manifest at registration and fails the job with a typed gap; it is never coerced.
- **0.1 and 0.2 unchanged.** Their modules, vectors and semantics are not edited. The 0.2 `ProviderProfile` and its three restriction methods stay as accepted.
- **Mixed deployments.** Different adapters (or providers) may run different versions in one tenant. Persistence records the protocol version per result. Queries and the engine treat 0.2 changes as `effect` not stated and actor not recorded.
- **Historical results.** 0.2 `sequence` values are never reinterpreted as timestamps. No actor, interval or effect is added to historical results; 0.2-origin rows carry explicit "not recorded under 0.2" markers.
- **Migration.** An adapter moves to 0.3 by publishing a new manifest (new digest) under an approval; the old manifest stays valid for replay. Kubernetes adapters may stay on 0.2 (D-14).
- **Rollback.** Re-approve the 0.2 manifest. 0.3 evidence already stored stays readable and replayable; nothing is downgraded or rewritten.
