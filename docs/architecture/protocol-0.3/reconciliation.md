# Protocol 0.3: owner dispositions and design reconciliation

**Status: PROPOSED DESIGN, RECONCILED.** Recorded under the owner's "Adapter Protocol 0.3 — Owner Dispositions and Restricted First Implementation GO" (2026-12-17), reviewing PR #65 head `a81e533` (tree `c7a44d2`). The dispositions are owner engineering decisions. They are not formal CA-DEC-010 acceptance and not security, privacy or architecture specialist approval. [CA-DEC-010](../adr/CA-DEC-010.md) stays Proposed. Where this document and the [specification](specification.md) differ, this document governs.

## <a id="dispositions"></a>1. Owner dispositions D-1 to D-14

| ID | Disposition | Effect on the design |
|---|---|---|
| D-1 | Approved | `change` keeps added, modified, deleted and is always qualified by a mandatory `effect`. A change kind is never interpreted without its effect |
| D-2 | Approved | Azure event identity is `eventDataId` within the trusted subscription scope; `operationId` and `correlationId` are grouping attributes only |
| D-3 | Approved with conditions | A provider clock domain may be declared continuous only through trusted, reviewed source configuration with documented assumptions. Unknown continuity is the default. Adapters cannot establish or override continuity. In the first increment, declared continuity is exercised only with synthetic trusted profiles and fixtures; no real-provider continuity assumption is approved. Cross-domain comparisons stay unordered unless the existing timestamp contract establishes comparability |
| D-4 | Approved: drop by default | No raw role session names and no session-name references |
| D-5 | Approved | References are not linkable across key versions; any linkage needs a separate privacy review and authorization |
| D-6 | Approved in principle | A dedicated actor-reference retention class; no duration and no production policy are set |
| D-7 | Deferred | No principal lookup, reverse identification or principal search |
| D-8 | Approved | P-2 is part of the single exact-version 0.3 contract; there is one 0.3 wire format; 0.2 coverage semantics are unchanged |
| D-9 | Approved for the synthetic scope | Projected evidence only; no original response bytes and no original-response custody claim |
| D-10 | Approved as a provisional synthetic diagnostic | 300 s threshold for an *apparent clock discrepancy* only ([§4](#gpt-003)); never chronology, never a rewrite, never a contradiction |
| D-11 | Approved | Re-creation under a reused Azure resource ID is ambiguous unless verified distinguishing evidence exists (the existing identity contract's `generation` is set only from such evidence) |
| D-12 | Approved | A successful Azure operation stays `requested` unless operation-specific provider evidence and later V3 validation establish completed-transition semantics |
| D-13 | Approved | First increment: WP1, bounded WP2 trusted validation, P-2 coverage validation, non-present actor states only ([§9](#increment)) |
| D-14 | Approved | Kubernetes adapters stay on 0.2; no Kubernetes migration |

## <a id="wire"></a>2. One wire format, restricted acceptance

0.3 has one wire format: every field of the [specification](specification.md), as amended here, including the principal channel, `actor_schemes`, `principal` and `issuer`. The first increment implements that whole format and **restricts the accepted values** (empty channel, non-present actors, no inferred changes). Later work packages widen what the host accepts without changing the format. The accepted result records the host acceptance profile (`restricted-1`), so stored evidence states which rules admitted it.

## <a id="gpt-001"></a>3. P3-GPT-001: event scope assertions

Each event carries `scope`: an array of strings, the provider receiving scope as projected by the adapter.

| Source | `scope` | Provider field it projects |
|---|---|---|
| AWS CloudTrail | `[account, region]` | `recipientAccountId`; the region queried |
| Azure Activity Log | `[subscription]` | `subscriptionId` |
| GCP Audit Logs (future) | `[project, log_scope]` | The project of `logName`; the audit log type |
| Kubernetes (stays on 0.2) | `[cluster_id]` | None in the watch event; the binding's cluster |

Validation:

1. `scope` must equal the trusted binding's `scope` exactly (same length, same strings); otherwise the result is refused (`result_out_of_scope`, reason `event_scope_mismatch`). The adapter should have withheld such an event and counted `refusals.event_scope_mismatch`.
2. The partition and tenant are never taken from the event. The tenant comes only from the binding; an event has no tenant field.
3. The check validates a **projected assertion**. It does not authenticate the original provider record: an adapter could copy the binding's scope into a forged event. Authenticating provider records is out of scope for 0.3 (threat P3-T02).
4. **Out-of-scope affected resources.** A change whose resource identity falls outside the binding is refused with the result (`result_out_of_scope`), as in 0.2. The adapter withholds such references and counts `refusals.event_resource_out_of_scope`; the event itself stays valid.
5. **Cross-account actors** are not scope assertions. An actor from another account is provider evidence about the caller, carried only as a keyed reference after WP3; in the first increment no actor identity is carried at all.

## <a id="gpt-002"></a>4. P3-GPT-002: observation identity and identity anchors

Algorithm labels (new, versioned; none reinterprets an existing label). Each identity is `<label>:<64 hex>`, the SHA-256 of the canonical-profile bytes of the listed object, which always includes `algorithm`.

| Identity | Label | Canonical inputs |
|---|---|---|
| Provider event identity (PEI) | `ca-provider-event-id-sha256/0.1` | `tenant_id`, `partition`, `provider_scope` (the binding scope), `source`, `id_scheme`, `id` |
| Observation identity | `ca-observation-id-sha256/0.1` | `tenant_id`, `binding_id`, `job_id`, `operation`, `kind`, `subject`, `content`, `ordinal` |
| Resource-change identity (RCI) | `ca-resource-change-id-sha256/0.1` | `tenant_id`, `anchor`, `resource` (the identity key: `car:` string and generation), `change`, `effect` |
| Event projection digest | `ca-event-projection-sha256/0.1` | Every projected event field except `event_key`, `provenance` and `time.observed`, plus the evidence source's `projection` version |
| Event provider-core digest | `ca-event-provider-core-sha256/0.1` | `source`, `id_scheme`, `id`, `scope`, `api`, the source inputs of `time.occurred` and `time.recorded` |

Observation `kind`, `subject` and `content`:

| Kind | Subject | Content |
|---|---|---|
| `resource` (inventory or state observation) | The resource identity key | Canonical digest of the accepted, sanitized native object |
| `event` | The PEI, or null when the provider identity is unavailable | The event projection digest |

Anchors for the RCI:

| Change | Anchor |
|---|---|
| Cites an event with a PEI | The PEI |
| Cites an event without a provider identity | That event's observation identity |
| Observed state without an event (`event_key` null) | The observation identity of the cited resource observation in the same result |
| Inferred | `ca-observation-id-sha256/0.1` with kind `inferred`, subject the resource identity key, content the `segment`. Defined now; **refused** in the first increment ([§7](#gpt-006)) |

Properties:

- **Repeated delivery of the same acquisition** (same `job_id`, same content) yields the same observation identities: ingestion is idempotent. Page and position are delivery metadata and are excluded.
- **Distinct acquisitions with identical observations** (different `job_id`) yield different observation identities and are never merged. Sameness across jobs is visible only through PEIs and content digests.
- **Identical events without a provider identity** in one result get `ordinal` 0, 1, 2… in the order of their projection digests. Their multiplicity is kept and the assignment does not depend on delivery order, because identical inputs are interchangeable.
- **Replay stability.** Every input is a stored value (binding, job, content); no clock, sequence or position is used.

## <a id="gpt-003"></a>5. P3-GPT-003: clock comparability

Two UTC-formatted texts are **not** comparable merely because both are UTC text. Comparability comes only from `ca-time-interval/0.2-provisional` and the trusted clock-domain declarations.

| Category | Definition | Host behaviour |
|---|---|---|
| Ordered | `compare` returns before or after: same domain, declared continuous (synthetic trusted profiles only, D-3), non-overlapping intervals; or cross-domain with declared bounded offsets (fixtures only) | Order reported with its basis |
| Unordered | `compare` returns unordered: overlap, unknown continuity, unknown clock, unparsed text | Unordered; never broken by sequence, ID or position |
| Unknown comparability | The two timestamps are in different domains and the contract establishes no offset | Treated as unordered; no discrepancy can be *proven* |
| Proven temporal contradiction | (a) timestamp text that is not a valid instant (invalid date, malformed); (b) a violation of a trusted, profile-declared invariant between two timestamps in **one** declared-continuous domain, for example recording strictly before occurrence | Result refused (`result_invalid`, reason `event_time_invalid` or `time_contradiction`); the adapter should have withheld the event |
| Apparent clock discrepancy | Occurrence (provider domain) read as UTC exceeds the adapter observation bracket (worker domain) by more than 300 s (D-10). The domains are not proven comparable | Accepted; per-event flag and host counter `apparent_clock_discrepancies`; never a refusal, reorder or rewrite |
| Delayed observation | Observation later than occurrence | Expected; no flag; no delay size is claimed, because the domains are not proven comparable |
| Outside the job window | The occurrence interval lies entirely outside the job's `time_window` (both in the provider domain; this checks the adapter applied the requested filter) | Result refused (`result_out_of_scope`, reason `event_outside_window`) |

A leap second or other retained-but-unparsed text is accepted as unordered; the window check is not applied to it.

## <a id="gpt-004"></a>6. P3-GPT-004: privacy projection and event conflicts

The same provider event may be acquired with actors withheld or projected, under different key versions, or under different approved projection versions. These differences are not contradictory provider evidence. The design separates four things:

| Concern | Identified by | Conflict? |
|---|---|---|
| Provider identity | PEI | — |
| Provider facts | Provider-core digest | A different core for one PEI is a **substantive conflict** |
| Projection (fields kept, projection version, actor policy, key version) | Projection digest, projection version, job actor policy | A different projection with an equal core is a **projection variant**, not a conflict |
| Privacy-policy outcome (actor withheld or projected) | Actor availability under the job's policy | Never a conflict by itself |

Rules:

- **Within one result (first increment).** The projection version and actor policy are fixed for the whole result, so two copies of one PEI that differ in any projected field, including the actor block, are a conflict: all copies are quarantined and none is authoritative; changes anchored on that PEI are quarantined with it. Identical copies collapse to one, with a duplicate count. The disposition depends only on the set of variants.
- **Across results (CA-MS-08, not implemented).** Same PEI and same core: projection variants, kept side by side. Same PEI and different core: a substantive conflict. Native fields are compared only where both projection versions allow them. No durable cross-result conflict handling exists before CA-MS-08.
- **WP3 requirements (not authorized now).** Principal references never enter the provider-core digest. Two different key versions never constitute a conflict. Withheld versus present never constitutes a conflict. Two different references under one key version and scheme for one PEI are a substantive conflict. Key versions are recorded beside the reference.

## <a id="gpt-005"></a>7. P3-GPT-005: coverage completeness

The units are `(type, sub_scope, capability)` for every type and sub-scope in the job and every capability in `requested_capabilities` ([P-2](p2-coverage.md)). Host behaviour:

| Situation | Behaviour |
|---|---|
| A requested unit has no outcome (complete or partial result) | Refused. A missing outcome is never read as complete |
| A unit reported twice | Refused |
| A unit for an unrequested type, sub-scope or capability | Refused |
| `unsupported` | Allowed only where the manifest declares the capability for the type with no operations; otherwise refused |
| `complete` with a gap covering the unit (capability-specific or whole-stream) | Refused |
| Whole-stream gap (`capability: null`) | Every unit of the stream must be non-complete |
| Independent outcomes | Accepted: for example inventory `complete` and health `partial` with a health gap |
| `partial` or `unknown` | Needs a covering gap, except `changes` `partial` by `query_window`, which is partial by nature |
| A required operation was not requested by the job | `complete` refused (the job cannot have performed it) |
| Event query without continuity proof | `changes` at most `partial` (`query_window`); `complete` needs `event_continuity` admitted by the profile (never for AWS `LookupEvents`) |
| Relationships | `complete` needs inventory `complete` for the type and every profile-derived edge present; states completeness at the observation bracket only, never validity over an interval |
| Result `failed` | No evidence, no coverage, at least one gap (as 0.2) |
| Result `complete` | Every requested unit `complete`, no gaps |
| Result `partial` | Every requested unit reported, at least one not `complete` |

**Host-verifiable** (structural): the presence and uniqueness of units, requested and declared capabilities, gap-and-outcome consistency, that required operations were in the job, health observations for every listed resource, derived-edge completeness, profile admission of bases. **Adapter assertions** (need provider verification, V3): that every page of a list succeeded, that no event was lost in a window, that a health read covered the true set of resources rather than the listed set.

## <a id="gpt-006"></a>8. P3-GPT-006: state and lifecycle validation

The trusted profile validates the evidence behind each claim, not only names:

| Claim | Required evidence (AWS synthetic profile) |
|---|---|
| Change citing an event | The `(source, api.service, api.name, api.outcome)` maps to the claimed `(type, change, effect)` in the reviewed table; the change's operation equals the event's operation |
| `deleted`, `observed_state` without an event | A resource of the same identity in the same result, from `DescribeInstances`, whose `State.Name` is `terminated`. A `running` (or any other) state refuses the result |
| Other observed-state changes | Not supported by the AWS profile (a single listing cannot show that something was added or modified); refused |
| A successful `TerminateInstances` | Supports `deleted`, `requested` only; `transitioned` refused |
| A failed operation | An event with outcome `failed` and no change. It is evidence that the provider reported failure, not proof that no side effect occurred |
| Inferred change | Needs evidence that two complete inventories were compared. The first increment cannot validate that evidence from one result, so **every inferred change is refused**. This unsupported scope is recorded for a later increment; an adapter-declared `continuity_gap` alone never admits one |

## <a id="increment"></a>9. First implementation increment (D-13)

In scope: exact-version 0.3 manifest, job and result decoding; events and changes; PEI, observation identity and RCI; temporal source inputs and host-derived intervals; fixed refusal counters; bounded limits; within-result deduplication and conflict quarantine; the trusted 0.3 profile interface and an AWS synthetic profile; lifecycle validation; P-2 coverage validation; an isolated version-dispatch boundary for tests.

Restricted: job `actor_policy` must be `withhold`; actors only `unavailable`, `withheld` or `unknown`, with `principal`, `issuer` null and `via_service` false; `actor_schemes` and `principals` empty; inferred changes refused; declared clock continuity only in synthetic trusted profiles.

Not in scope: principal canonicalization, keyed references, key services, KMS, retention, lookup; AWS adapter migration (WP4); Kubernetes; persistence; runtime activation; any change to 0.1, 0.2 or existing vectors.

## <a id="vectors"></a>10. Conformance vector changes

Vectors V05, V14, V16, V21, V25 and V27 in [conformance-vectors.md](conformance-vectors.md) are amended and V41 to V58 added for the six findings. Outcomes distinguish **adapter withholding** (counted in `refusals`) from **host refusal of the result** (the host never repairs or partially accepts; anything invalid that reaches it refuses the whole result). Within-result conflict quarantine is a classification, not a refusal.

## <a id="reviews"></a>11. Outstanding specialist reviews

Unchanged from the [package README](README.md#reviews): architecture approver, security, privacy, cryptography, provider specialists (V3), CA-MS-08 data architecture, CA-MS-09 engine. WP3 additionally needs the privacy and cryptography reviews before any principal handling.
