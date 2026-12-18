# Protocol 0.3: WP4-A implementation record (AWS synthetic adapter emits 0.3)

**Status: IMPLEMENTED FOR REVIEW, SYNTHETIC ONLY, IN-PROCESS ONLY, NOT ACTIVATED.** Implemented under the owner's "CA-MS-06 — WP4-A Restricted AWS Protocol 0.3 Migration" GO (2026-12-18) on the verified baseline `main` `0d2e0b6` (PR #68 integrated), and corrected for WP4A-GPT-001 and WP4A-GPT-002 under the "CA-MS-06 — WP4-A Final Integration Readiness" GO ([section 15](#readiness)). It implements the [WP4-A proposal](wp4a-proposal.md) within the [reconciled design](reconciliation.md) and the [first increment](increment-1.md). [CA-DEC-010](../adr/CA-DEC-010.md) stays Proposed. Nothing here is security, privacy, cryptography, provider-specialist or production approval.

## <a id="files"></a>1. What changed

| File | Change |
|---|---|
| `src/cloud_autopsy/worker/adapters/aws_adapter/adapter_v3.py` | New: the restricted 0.3 encoding and the explicit version selection (`acquire_selected`) |
| `src/cloud_autopsy/worker/adapters/aws_adapter/adapter.py` | The AWS-GPT-001 to 004 consistency checks of `_event` moved, unchanged and in the same order, into `consistent_record`, so the 0.3 path reuses them. 0.2 output is byte-identical ([section 9](#v02)) |
| `src/cloud_autopsy/worker/adapters/aws_adapter/__init__.py` | Docstring only |
| `tests/app/test_wp4a_aws_protocol_v3.py` | New: 60 tests, including the 0.2 byte-identity baseline and the adapter-side vector checks |
| `tests/app/test_protocol_v3.py` | Vector classification data only: V03 and V05 leave the host-side-only table |
| `docs/architecture/protocol-0.3/` | This record; status notes in the proposal, the increment record and the README |

Unchanged: the runtime entry point `aws_ec2_adapter.py`, the runtime's approved entry-point table, the fixtures and their generator, the 0.2 and 0.3 manifests and registry (and their pinned digests), the AWS 0.2 and 0.3 profiles, protocol 0.1, 0.2 and 0.3, the worker, the scheduler, the agents, migrations and dependencies.

## <a id="reuse"></a>2. Reused acquisition primitives

| Primitive | Reused for |
|---|---|
| `adapter.Caller` (read allowlist, retry budget, `Retry-After`, deadline, pagination, token checks, restart on expiry, strict bodies) | Every 0.3 request. A subclass only records each delivered page's observation bracket and whether a listing completed |
| `adapter._list_network`, `adapter._list_instances`, `specs` projections and identifier patterns | Inventory, unchanged |
| `adapter._health` | Status checks, recorded on a separate health stream so that gaps name the `health` capability |
| `adapter.consistent_record` | Every AWS-GPT-001 to 004 check of a `LookupEvents` entry: outer and embedded identity, name, source, time consistency at stated precision, read-only flag, event type, error fields, recipient account and region |
| `relationships.derive` | Edges, unchanged |
| `transport.strict_loads` | Nested `CloudTrailEvent` records, unchanged (duplicate keys, non-finite numbers, lone surrogates) |

The isolated adapter imports only the standard library and its own package (tested). Host validation runs only in the test harness: `protocol_v3.decode_result` with `aws_profile_v3.PROFILE.for_binding(binding)`.

## <a id="selection"></a>3. Protocol-version selection

- `adapter_v3.acquire_selected(job, ...)`: exact `contract_version` selection. A 0.2 job runs `adapter.acquire` unchanged; a 0.3 job runs `adapter_v3.acquire`; anything else (0.1, unknown, missing, non-string, non-object) is refused with `ValueError` before any request. There is no upgrade, downgrade or fallback: `adapter.acquire` refuses a 0.3 job and `adapter_v3.acquire` refuses a 0.2 job.
- A 0.3 job must use the `withhold` actor policy; any other policy is refused.
- There is no new runtime entry point. The runtime still starts `aws_ec2_adapter.py`, which runs the 0.2 path only: given a 0.3 job it exits non-zero without output (tested). Worker, scheduler and agent dispatch are unchanged.
- **Manifest evolution:** none. The reviewed 0.3 manifest (`aws-ec2-adapter-manifest-0.3.json`, digest `cd25e24c…`) already describes this output, and both manifests keep adapter version `0.1.0`. Before any runtime activation, the 0.3-capable adapter should get its own adapter version with a newly reviewed and pinned manifest pair, so that a runtime can never confuse the two encodings. That needs its own authorization.

## <a id="events"></a>4. Events, lifecycle and temporal evidence

- **Admitted events:** the five EC2 operations, `AwsApiCall`, not read-only. Read-only calls, other event types and other names are not projected and not counted (as in 0.2).
- **Projection:** provider event ID (`aws.cloudtrail.event_id`, status `present`); the validated receiving scope `[account, region]`; `api` `{ec2.amazonaws.com, name, accepted | failed}`; occurrence as the raw outer `EventTime` text with kind `aws.cloudtrail.event_time`, at source precision; `recorded` null; the observation bracket of the page's request on the worker clock (Unix epoch milliseconds, synthetic); provenance `{page, position}`; a non-present actor; empty `native`. Nothing else of the CloudTrail entry leaves the adapter.
- **Lifecycle (reviewed table):** `RunInstances` added/requested, `StartInstances`, `StopInstances` and `ModifyInstanceAttribute` modified/requested, `TerminateInstances` deleted/requested. An accepted termination is never a completed deletion. A failed call is an event with outcome `failed` and no change; it does not prove that nothing happened. A listed instance in state `terminated` supports deleted/`observed_state` (no event; anchored on the resource observation). Nothing is inferred from a missing instance or a gap. Protocol 0.2 keeps `TerminateInstances` as `modified`.
- **Time window:** events are kept only when their stated interval meets the job's provider-time window `time_window`. The adapter's local acquisition window is not used for 0.3. The adapter still waits `watch_window_ms` before the lookup as a delivery-delay allowance. Events outside the window are withheld and counted as `event_time_invalid`. Raw text is never normalized; the host derives every interval. Equal instants stay unordered; `sequence` and event-ID order are presentation only. No real-provider clock continuity is declared.

## <a id="scope"></a>5. Multi-resource events and scope (V03)

- One provider event produces one event record and one change per affected in-scope instance, with host-derived PEI and RCI identities. Repeated references collapse.
- The event's `recipientAccountId` and region must equal the job's (else `event_scope_mismatch`, event withheld).
- The receiving scope is not taken as proof of every resource's scope (WP4A-GPT-001, [section 15](#readiness)).
  - **Scoped references:** an instance ARN in the outer `Resources` or in the embedded record's optional `resources`, together with that entry's owner `accountId` when present. A scoped reference is in scope only when partition, region and account all equal the job's. Otherwise it is withheld and counted (`event_resource_out_of_scope`), and the event stays valid.
  - **Plain instance IDs** carry no account or region. One is attributed to the receiving scope only under the stated synthetic assumption `PLAIN_ID_ASSUMPTION`, and only when no scoped reference in the same event places that instance elsewhere.
  - **Contested instances:** an instance named both in and out of scope gets no change. The event gets an `invalid_response` gap on `changes`, and the event itself is kept.
  - An accepted event without instance references (absent or empty `Resources`, or other types only) is a valid event with zero changes ([specification section 3](specification.md#events)).
  - A malformed reference, or a malformed `resources` element, withholds the event (`event_record_inconsistent`), as in 0.2. No account, region or partition is manufactured.

## <a id="dedup"></a>6. Duplicate and conflicting evidence (V05)

- Copies of one event ID are compared on their projected content: name, raw time text, outcome, actor availability, in-scope and out-of-scope references.
- Identical copies are all reported (WP4A-GPT-002, [section 15](#readiness)): one event record per delivery, each with its own `provenance` and real observation bracket. The trusted host groups them by provider event identity and aggregates their deliveries and discrepancy flags (P3-GPT-007).
  - Changes cite the earliest delivery only, so a repeated delivery never repeats a change.
  - **Counts:** `diagnostics.duplicates` is the adapter's observation of repeated identical deliveries (reported, not dropped). The host's `events_collapsed` is its consolidation of them. Both are within one result only ([specification section 10](specification.md#dedup), [reconciliation section 6](reconciliation.md#gpt-004)).
- Any difference withholds every copy, whatever the order, and `event_conflicting_duplicate` counts every copy. A later copy that matches an earlier one never makes the event authoritative again.
- Differently written equal instants (`10.5Z` and `10.500Z`) are different content in 0.3 ([limitation L4](#limitations)).
- V59 and V60 properties are checked on actual acquisition output: across all 720 orders of six deliveries (a duplicate, a conflicting pair, a failed call and an event flagged as an apparent clock discrepancy) and six two-page layouts, event identities, projection and core digests, flags, RCIs, refusals, host counters and conflict disposition are identical. Only delivery metadata differs. Every admitted CloudTrail event has a provider ID, so the unidentified-event part of V60 does not arise for AWS (entries without a valid ID are withheld).

## <a id="privacy"></a>7. Actor and privacy boundary (`restricted-1`)

- Actor policy `withhold`; principal channel and actor schemes empty. Every event's actor is `withheld` (the record states an identity) or `unknown` (it does not), with `kind` `unknown`, principal and issuer null, `via_service` false, attribution `provider_recorded`. No principal digest is generated; no session name is kept. WP3 is not used.
- Canaries planted in `userIdentity` (principal ID, role and session names, ARNs, access-key ID, session issuer), the outer user name and access key, source IP, user agent, request parameters, response elements, additional event data, the error message, resource tags and instance tags and profile ARNs never appear in the result bytes, the accepted result, diagnostics, refusals, adapter output streams or host refusal messages. The assertions are field-aware and use non-numeric canaries, so they cannot fail on an incidental numeric substring (issue #67). The collector telemetry test is not modified.

## <a id="coverage"></a>8. Per-capability coverage and bounds

| Capability | Outcome rule |
|---|---|
| `inventory` | `complete`/`full_scan` after a consistent listing; `partial`/`full_scan` with gaps (refused items, conflicts, limits); `unknown`/`none` when the listing failed |
| `relationships` | Follows the listing it derives from (completeness at the observation bracket only); also `partial` when edges exceed eight per resource limit |
| `health` | `unknown` when the status read failed or the listing failed (inventory may stay complete); `complete` only when every reported instance has a reading; otherwise `partial` with an `invalid_response` gap on `health` ([L2](#limitations)). A missing reading stays `unknown`, never healthy |
| `changes` | At most `partial`/`query_window`, always with `continuity_gap`; `unknown`/`none` when the lookup failed or its evidence was dropped for size. Never `event_continuity`, never `complete` |

Every requested unit has exactly one outcome; every gap names its capability; a whole-listing failure reaches every capability derived from it; `unsupported` is never reported (the manifest declares no operation-less capability). Pagination, permission denial, malformed records, throttling, retry exhaustion and missing evidence are tested independently per capability. Full C2 or C3 satisfaction is not claimed.

**Bounds.**
- Resource caps are as in 0.2. Event records are capped at `min(1000, max_resources)` and changes at `max_resources`. Whole provider events are kept in order with their earliest delivery. Repeated deliveries then fill the remaining event slots, earliest first. Any reduction adds `limit_reached`. No change cites a removed event, and no multi-instance event loses part of its changes. Relationships are capped at eight per resource limit.
- Over `max_output_bytes`, every event and change is dropped (`changes` `unknown` with `limit_reached`). If the result is still too large, it is a failed `limit_reached` result.
- Page limits, retry budgets, the runtime deadline, malformed JSON, duplicate keys, invalid Unicode, non-finite numbers, invalid and unhashable identifiers, repeated pagination tokens and partial responses all produce typed gaps or refusals. The 0.3 contract is not widened.

## <a id="v02"></a>9. Protocol 0.2 byte identity

Digests of every 0.2 output were captured on `main` `0d2e0b6` **before** any change: 17 fixture scenarios × 7 job configurations, covering scan and watch, health on and off, an instance-only watch job, and resource, output and runtime limits. The test compares the changed implementation against these checked-in digests; it never regenerates them. Child-process runs of the unchanged entry script, 17 scenarios × 2 configurations, are identical too. The 0.2 AWS suite passes unchanged.

## <a id="matrix"></a>10. Conformance-vector matrix after WP4-A

| Vectors | Status |
|---|---|
| V03, V05 | **Fully implemented**: host side (`test_protocol_v3.py`) and adapter side (`test_wp4a_aws_protocol_v3.py`) both executable; V03 now includes contested and embedded scope evidence (WP4A-GPT-001) |
| V59, V60 | Implemented on the host; WP4-A adds the acquisition-output properties ([section 6](#dedup)), now with every identical delivery reaching the host (WP4A-GPT-002); the unidentified-event part of V60 does not arise for AWS |
| V18 | Unchanged: provider event identities only; principal-reference verification stays WP3 |
| V15 | Deferred to WP3 |
| V06, V40 | Deferred to persistence (CA-MS-08) |
| V09, V28 | Deferred to provider migration |
| All other vectors | Unchanged from the [increment record](increment-1.md#matrix) |

For the 40 design vectors: 35 implemented, of which V18 is partial (event identities only); 1 deferred to WP3, 2 to persistence and 2 to provider migration.

## <a id="limitations"></a>11. Remaining limitations

| ID | Limitation |
|---|---|
| L1 | A plain instance ID carries no account or region. Under `PLAIN_ID_ASSUMPTION` (synthetic fixtures only) it is attributed to the event's validated receiving scope, unless a scoped reference contradicts it. This is not real-provider scope verification: before live acquisition, a provider specialist must confirm or replace the rule |
| L2 | The closed gap vocabulary has no reason for "status evidence missing for a listed instance"; it is reported as `invalid_response` on `health`. A narrower reason needs a contract change |
| L3 | The adapter reads job windows only in the form `YYYY-MM-DDTHH:MM:SS[.f]Z`; other forms the host accepts (offsets) refuse the job in the adapter (conservative, never misread) |
| L4 | Differently written equal instants of one event are a conflict in 0.3 (0.2 treated them as duplicates) |
| L5 | Resolved by WP4A-GPT-002: every identical delivery reaches the host. Remaining: under the event limit, repeated deliveries are dropped before whole events, with `limit_reached` |
| L6 | The synthetic transport does not model `LookupEvents` request parameters; the window is enforced on the response. Real CloudTrail delivery delays are modelled only by fixtures. **Mandatory receiving gate:** before any live CloudTrail acquisition, the authorized provider-time window must be enforced on the provider request (`StartTime`/`EndTime`, both documented as inclusive) and on the returned evidence |
| L7 | In-process only: no runtime, worker, scheduler or agent activation; no persistence; no live transport, SDK, credential or real AWS access |
| L8 | No actor content (WP3 not authorized); no C2 or C3 attribution or temporal completeness |
| L9 | `MAX_EVENTS` (1000) and the relationship cap are provisional |

Follow-ups tracked separately and not changed here: F-TELEMETRY-TIMESTAMP (issue #67), F-P2-TYPE-REFUSAL, F-DB-IMPORT, F-UNICODE, the local load-related regression observations and the outstanding G13 obligations.

## <a id="reviews"></a>12. Specialist reviews still required

Architecture approver (CA-DEC-008), security (trust boundary of the in-process encoding, scope attribution L1), privacy (withholding and canaries; before WP3), cryptography (before WP3), provider specialists (CloudTrail `Resources` forms, delivery delay and V3 sandbox evidence), CA-MS-08 (persistence of events and deliveries) and CA-MS-09 (use of effects and intervals). None has been performed.

## <a id="integration"></a>13. Recommended controlled integration procedure

1. Confirm `main` is still the verified baseline and the PR head and tree are the reviewed ones, with the branch zero commits behind.
2. Confirm fresh PR CI and a full manual dispatch on that exact head: ten jobs, zero skipped steps.
3. Re-run the preservation checks: the 0.2 baseline, the 147 collector outputs, the six replay digests, the migrations and the pinned manifests.
4. Run `gh pr ready <n>`, then `gh pr merge <n> --merge --match-head-commit <head>`.
5. Verify the merge parents, tree equality and push CI. Do not revert automatically.

## <a id="stage2"></a>14. Recommended AWS Stage 2 receiving requirements

- A separate GO naming the new resource types, their read operations and the reviewed projections, registry entries and manifest (new pinned digests; no rewrite of existing pins).
- The same `restricted-1` limits until WP3 is authorized; no new actor fields.
- Per-type P-2 capabilities declared in the manifest, with explicit `unsupported` where no operation exists.
- Lifecycle tables per type reviewed against provider documentation before any `transition_started` or `transitioned` effect.
- 0.2 byte identity and the WP4-A digests preserved, with new baselines captured before any change.
- No botocore, live signing, STS, brokered egress, sandbox or real-account access without its own authorization.

## <a id="readiness"></a>15. Final integration readiness corrections

Performed under the "CA-MS-06 — WP4-A Final Integration Readiness" GO on the reviewed head `6694120`. Each finding was reproduced on that head before correction. The reproductions, and the new tests run against the reviewed adapter, are kept with the checkpoint evidence. The protocol 0.3 contract, the host validator, the manifests and protocol 0.2 are unchanged.

### WP4A-GPT-001: ambiguous resource scope

- **Provider documentation (CloudTrail API reference and record contents, read 2026-12-18):**
  - A `LookupEvents` resource has only an optional `ResourceName` and `ResourceType`. The instance example is a plain instance ID, and no account or region is stated.
  - The embedded record's `resources` element is optional and can carry ARNs and the owner account ID.
  - `recipientAccountId` is the account that received the event, and it can differ in cross-account access.
  - `awsRegion` is the region of the request.
  - No page states that a listed resource belongs to the recipient account or the request region.
- **Reproduced on `6694120`:**
  - A plain ID, or an in-scope ARN, together with an out-of-scope ARN for the same instance still produced an in-scope change. The contradiction was counted but ignored.
  - An accepted event without instance references was refused instead of being kept with zero changes.
- **Correction:** the scope rule in [section 5](#scope). Plain IDs stay supported only under the explicit synthetic assumption, never against contradicting scoped evidence. The fixed counters are reused (`event_resource_out_of_scope`, `event_record_inconsistent`), and contested references add an `invalid_response` gap on `changes`.
- **Fixtures:** the embedded `resources` fixtures are built inside the WP4-A tests only. The shared fixtures and the 0.2 baseline are untouched.

### WP4A-GPT-002: duplicate observation preservation

- **Reproduced on `6694120`:** three identical deliveries on three pages had different observation brackets, and two of them exceeded the 300-second apparent-clock-discrepancy threshold.
  - Only the earliest delivery reached the host: one delivery record, `apparent_clock_discrepancy_deliveries` 1, `events_collapsed` 0.
  - The full evidence was three delivery records with two of them flagged.
  - Event identities, digests, RCIs and the event-level flag were unaffected, because the earliest delivery is always the one most likely to be flagged.
- **Correction:** every identical delivery is reported ([section 6](#dedup)) and the trusted host does the authoritative grouping. The host now reports three deliveries, two flagged, `events_collapsed` 2. Changes are not repeated: two RCIs, each with one citation. Conflicting copies stay withheld in any order.
- **Limits:** repeated deliveries are reduced before whole events, with `limit_reached` ([section 8](#coverage)). No new wire field was needed: the existing contract represents every delivery truthfully.

### Limitation dispositions (owner, 2026-12-18)

| Item | Disposition |
|---|---|
| L2, L3, L4, L7, L8, L9 | Accepted within the restricted synthetic scope |
| L1 | Narrowed by WP4A-GPT-001; a receiving gate before live acquisition |
| L5 | Resolved by WP4A-GPT-002 |
| L6 | Mandatory receiving requirement before any live CloudTrail acquisition |

### Local test-environment observations (not product findings)

Two local product-kit runs failed for checkout reasons. Both logs are kept, together with the later successful run:
- An earlier session's candidate worktree at `7796c08` was missing 609 tracked files.
- Ignored build output (`out/`, `prototype/out/`) in the main checkout failed the strict clean-tree check.

The kit passed (204 tests, 0 skipped) from a clean worktree of the PR head with a fresh candidate worktree. No product-kit test, historical worktree or ignored output was modified or removed.

The AWS Stage 2 implementation proposal is in [aws-stage2-proposal.md](aws-stage2-proposal.md).
