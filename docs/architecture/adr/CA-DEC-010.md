# CA-DEC-010: Adapter protocol 0.3 — actor attribution and temporal change evidence

- **Status:** Proposed. Architectural direction approved for design by the owner in the CA-MS-06 Stage 1 Review Corrections and Architecture Direction GO (2026-12-17). Not implemented. Formal acceptance under CA-DEC-008 is not recorded.
- **Date:** 2026-12-17
- **Decision owner:** Product owner (architecture direction); named approvers per CA-DEC-008 (Proposed) pending assignment
- **Approval status:** Direction approved for design only. No architectural, security or implementation acceptance.
- **Required approval:** Architecture approver; security and privacy reviewer (principal identifiers are personal data); product / requirements authority for ING-008, ING-010 and ING-012; a separate implementation GO.
- **Related requirements:** ING-008 (AWS), ING-010 (Azure), ING-012 (GCP), INV-002, URM-003 to URM-005 (CA-MS-08); CA-PRQ-ACQ-008, CA-FR-003; CA-DEC-003 (timestamp provenance), CA-DEC-005 (evidence lifecycle)
- **Records:** [CA-MS-06 record §8, P-1 and P-2](../../platform/ca-ms-06/README.md#limitations) · [Stage 1 corrections](../../platform/ca-ms-06/stage1-review-corrections.md)

## Context

`ca-adapter-protocol/0.2` change records are `{type, operation, change, basis, segment, sequence, native}`. They carry no actor and no time: `sequence` is an acquisition order. ING-008 requires "changes with intervals and actors; delivery delay recorded as a gap". The CA-MS-06 synthetic slice therefore drops CloudTrail `userIdentity` (counted in `fields_dropped`), uses the event time only for ordering, and always reports `continuity_gap`.

The Stage 1 review found two related problems that 0.2 cannot express truthfully:

- **AWS-GPT-002:** an accepted API call is not a completed resource-state transition. For example, an accepted `TerminateInstances` call only starts `shutting-down`. 0.2 has only `added`, `modified` and `deleted`.
- **AWS-GPT-003:** coverage is one basis per stream and is adapter-asserted. Provider-specific host restrictions are now enforced through optional `ProviderProfile` hooks, but the protocol still has no per-capability coverage (this is P-2).

## Decision drivers

- Provider-neutral contracts (AWS, Azure, Kubernetes, future GCP) with provider-specific mapping in adapters and trusted profiles.
- No fabricated precision, continuity, attribution or causality.
- Privacy: principals are personal data; secrets (access keys, session tokens, source IPs tied to people) never enter evidence.
- Host-side verification over adapter assertion wherever the host can check.
- Deterministic replay, and 0.1 and 0.2 kept unchanged and supported.
- Persistence must fit CA-MS-08 (URM-003 to URM-005) without a second migration.

## Options considered

### Option A: extend 0.2 in place

Rejected. 0.2 results are validated with exact field sets, so adding fields would break the accepted contract and the historical vectors.

### Option B: provider-specific change extensions in `native`

Rejected. Actors would then pass through the field allowlist as provider data, with no common semantics, no host-side checks and no privacy control.

### Option C: additive provider-neutral 0.3 change and evidence model, with 0.2 kept

Selected for design. It is described below.

## Proposed decision (design only)

`ca-adapter-protocol/0.3` is a new version beside 0.2. A manifest declares exactly one version, and the host keeps validating 0.1 and 0.2 results unchanged within their existing scopes. The 0.3 change record keeps every 0.2 field and adds the following.

**1. `event`: provider event identity and deduplication**
- Shape: `{source, id, id_scheme}`, for example `aws.cloudtrail` with a UUID, `azure.activity_log` with a correlation and operation ID, or `k8s.watch` with an opaque resourceVersion that has no order.
- `(source, id)` is the deduplication key within a binding.
- An identical repeat is counted. A conflicting repeat is withheld with `invalid_response`, as the AWS adapter already does.

**2. `time`: temporal evidence with stated precision**
- Shape: `{occurred: {not_before, not_after, precision, clock}, recorded, observed}`.
  - `occurred` is an interval derived only from what the provider states. A whole-second CloudTrail `eventTime` gives `[t, t+1s)` with precision `s`. No digits are added.
  - `clock` names the clock that stated the time: `provider_recorded`, or `adapter_observed` for watch delivery without a provider time.
  - `recorded` is the provider's ingestion or recording time when one is given; otherwise it is null.
  - `observed` is the adapter's observation time, stated in the adapter clock and bounded by the job window.
- The host adds ingestion time on persistence. Adapters never supply it.
- Validation: intervals well-formed (`not_before <= not_after`), precision consistent with the bounds, and `observed` inside the job window. An event time after `observed` beyond the declared skew tolerance becomes an `ordering_anomaly`, never a rewritten time (CA-DEC-003).

**3. `actor`: attribution**
- Shape: `{kind, principal_ref, attribution, availability}`.
- `kind`: `human`, `service`, `role_session`, `provider`, `anonymous` or `unknown`.
- `attribution`: `provider_recorded` (the provider's own audit record names the actor) or `inferred` (derived by rule; never allowed from an adapter in 0.3, and reserved for later analysis layers with their own evidence).
- `availability`: `present`, `unavailable` (the source has no actor, such as a Kubernetes watch) or `withheld` (the actor exists but policy or projection removed it). Unknown and unavailable actors are explicit, never omitted.
- `principal_ref` is privacy-preserving:
  - It is a keyed digest, HMAC with a per-tenant key held by the platform and never by the adapter, of the provider's canonical principal identifier: the role ARN without the session name, the Azure object ID, or the Kubernetes username.
  - The adapter sends the canonical identifier only through a dedicated, allowlisted `principal` channel. The host replaces it with the digest before persistence, so the raw value is neither stored nor returned.
  - Access key IDs, session tokens, source IPs and user agents are never projected.

**4. `effect`: API operation versus completed state transition**
- The 0.2 `change` stays as the coarse kind. `effect` states what the evidence supports:
  - `requested`: an API call was accepted; the transition is not known to be complete. Accepted `TerminateInstances` is `requested` with a `deleted` target.
  - `transitioned`: the provider reports the new state.
  - `observed_state`: a listing shows the state.
- Only `transitioned` or `observed_state` may close a lifecycle in later persistence. Failed calls are never changes.

**5. Provenance**
- Shape: `{operation, page, position}`. The host checks that the operation is the job's event-source operation, and checks it through the provider profile.

**6. Delayed, missing and contradictory events**
- Delivery delay stays a `continuity_gap`.
- A provider that proves continuity (a watch with bookmarks, a trail with digest validation) may claim `event_continuity` only if its trusted profile admits it. Otherwise the host refuses it, as the 0.2 AWS profile already does.
- Contradictory outer and inner records are refused with `invalid_response`, plus a fixed refusal-code diagnostic counter (`refusals`) added to the diagnostics set.

**7. Ordering**
- `sequence` stays an acquisition order and is explicitly non-causal.
- Events at equal recorded instants are unordered relative to each other. No causal edge may be derived from order or from attribution.

### Provider mapping (design check)

| Field | AWS CloudTrail | Azure Activity Log | Kubernetes watch | GCP Audit Logs |
|---|---|---|---|---|
| `event.id` | `eventID` | `operationId` plus `correlationId` | none (resourceVersion is opaque and unordered) | `insertId` |
| `occurred` | `eventTime`, whole seconds | `eventTimestamp`, sub-second precision | adapter-observed only | `timestamp` |
| `actor` | `userIdentity`, provider_recorded | `caller` / `claims`, provider_recorded | unavailable (watch has no actor) | `authenticationInfo`, provider_recorded |
| `effect` | requested (API call) | requested, or transitioned for `Succeeded` with a status | observed_state | requested |

### P-2: per-capability coverage (assessed alongside, not combined)

Today coverage and gaps are per stream (type and sub-scope), so a failed health read removes inventory coverage. The proposal for later:

- 0.3 adds an optional `capability` to coverage and gap items: `inventory`, `health`, `changes` or `relationships`, with today's whole-stream meaning when it is absent.
- The host would check that a capability claim fits the operations used and is admitted by the profile.

**Recommendation:** design P-2 in the same 0.3 contract version, because both touch coverage semantics and validation, but keep it a **separately approvable section**. It must not block P-1, and it changes no 0.2 coverage semantics. Until then the conservative 0.2 behaviour stays.

## Security and privacy consequences

- Principal identifiers become persisted evidence (as digests). This needs a privacy review of the digest key's lifecycle, its rotation and the erasure effects under CA-DEC-005, and a review of whether a reversible principal display is ever allowed. **Not decided here.**
- The `principal` channel is a new path for personal data across the adapter boundary. It must be bounded, allowlisted per provider and covered by the sensitive-data tests.
- Prompt-injection and untrusted-text risk: actor and event strings are provider data. They are never instructions and are rendered as data only.

## Operational consequences

- Adapters gain a 0.3 manifest. Kubernetes adapters may stay on 0.2, or move with `actor.availability = unavailable`.
- Replay of 0.2 recordings is unchanged. 0.3 replay vectors need stated-precision intervals and digested principals, so they stay deterministic for a fixed test key.
- **CA-MS-08:** the change table needs columns for event key, occurred interval, precision, recorded and observed times, ingestion time, actor kind, attribution, availability, principal digest and effect, plus a uniqueness constraint on `(tenant, binding, event.source, event.id)`.

## Review triggers

- Privacy-review outcome on principal digests.
- Azure or GCP adapter design (CA-MS-07, CA-MS-09) showing a field that does not map.
- A provider offering verifiable continuity.
- CA-MS-08 schema design.

## Reversibility and migration

- 0.3 is additive and opt-in per manifest. Rolling back means keeping adapters on 0.2.
- No 0.1 or 0.2 vector, digest or recording changes.

## Validation evidence

- None yet. The CA-MS-06 synthetic slice gives the AWS input cases (consistency, precision, failed calls, read-only calls, lifecycle overstatement).
- A design review and a contract-vector set would be needed before any implementation GO.

## Design specification (2026-12-17)

A proposed design specification for 0.3 is in the [protocol 0.3 design package](../protocol-0.3/README.md), prepared under the CA-MS-06 Documentation Integration and Protocol 0.3 Architecture Design GO. It refines this record; where they differ, the package is the proposal for review ([changes to this proposal](../protocol-0.3/README.md#corrections)). In particular, the uniqueness constraint on `(tenant, binding, event.source, event.id)` under Operational consequences and the Azure `event.id` in the provider table above are superseded by that package. This status stays Proposed.

## Approval record

Architectural direction approved for design by the owner on 2026-12-17 (CA-MS-06 Stage 1 Review Corrections and Architecture Direction GO). No formal CA-DEC-008 acceptance, no security acceptance, no implementation authorization. The owner retained this record as Proposed at the PR #63 integration (CA-MS-06 AWS Stage 1 Controlled Integration GO, 2026-12-17) and authorized design work only (CA-MS-06 Documentation Integration and Protocol 0.3 Architecture Design GO, 2026-12-17). Owner dispositions D-1 to D-14 and a restricted first implementation increment were recorded on 2026-12-17 ([reconciliation](../protocol-0.3/reconciliation.md)); they are not formal acceptance of this record, which stays Proposed.
