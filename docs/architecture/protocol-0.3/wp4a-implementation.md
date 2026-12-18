# Protocol 0.3: WP4-A implementation record (AWS synthetic adapter emits 0.3)

**Status: IMPLEMENTED FOR REVIEW, SYNTHETIC ONLY, IN-PROCESS ONLY, NOT ACTIVATED.** Implemented under the owner's "CA-MS-06 — WP4-A Restricted AWS Protocol 0.3 Migration" GO (2026-12-18) on the verified baseline `main` `0d2e0b6` (PR #68 integrated). It implements the [WP4-A proposal](wp4a-proposal.md) within the [reconciled design](reconciliation.md) and the [first increment](increment-1.md). [CA-DEC-010](../adr/CA-DEC-010.md) stays Proposed. Nothing here is security, privacy, cryptography, provider-specialist or production approval.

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
- A plain instance ID is attributed to the event's receiving scope; the ID carries no account or region ([limitation L1](#limitations)). An instance ARN is resolved only when its partition, region and account equal the job's. Otherwise the reference is withheld and counted (`event_resource_out_of_scope`), and the event stays valid, possibly with zero changes. A malformed reference withholds the event (`event_record_inconsistent`), as in 0.2. No provider field is manufactured.

## <a id="dedup"></a>6. Duplicate and conflicting evidence (V05)

- Copies of one event ID are compared on their projected content: name, raw time text, outcome, actor availability, in-scope and out-of-scope references.
- Identical copies collapse to the earliest delivery `(page, position)` and count in `diagnostics.duplicates` ([specification section 10](specification.md#dedup), [reconciliation section 6](reconciliation.md#gpt-004)).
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
- Resource caps are as in 0.2. Events are capped at `min(1000, max_resources)` and changes at `max_resources`. Reduction removes whole events from the newest, so no change cites a removed event and no multi-instance event loses part of its changes. Relationships are capped at eight per resource limit.
- Over `max_output_bytes`, every event and change is dropped (`changes` `unknown` with `limit_reached`). If the result is still too large, it is a failed `limit_reached` result.
- Page limits, retry budgets, the runtime deadline, malformed JSON, duplicate keys, invalid Unicode, non-finite numbers, invalid and unhashable identifiers, repeated pagination tokens and partial responses all produce typed gaps or refusals. The 0.3 contract is not widened.

## <a id="v02"></a>9. Protocol 0.2 byte identity

Digests of every 0.2 output were captured on `main` `0d2e0b6` **before** any change: 17 fixture scenarios × 7 job configurations, covering scan and watch, health on and off, an instance-only watch job, and resource, output and runtime limits. The test compares the changed implementation against these checked-in digests; it never regenerates them. Child-process runs of the unchanged entry script, 17 scenarios × 2 configurations, are identical too. The 0.2 AWS suite passes unchanged.

## <a id="matrix"></a>10. Conformance-vector matrix after WP4-A

| Vectors | Status |
|---|---|
| V03, V05 | **Fully implemented**: host side (`test_protocol_v3.py`) and adapter side (`test_wp4a_aws_protocol_v3.py`) both executable |
| V59, V60 | Implemented on the host; WP4-A adds the acquisition-output properties ([section 6](#dedup)); the unidentified-event part of V60 does not arise for AWS |
| V18 | Unchanged: provider event identities only; principal-reference verification stays WP3 |
| V15 | Deferred to WP3 |
| V06, V40 | Deferred to persistence (CA-MS-08) |
| V09, V28 | Deferred to provider migration |
| All other vectors | Unchanged from the [increment record](increment-1.md#matrix) |

For the 40 design vectors: 35 implemented, of which V18 is partial (event identities only); 1 deferred to WP3, 2 to persistence and 2 to provider migration.

## <a id="limitations"></a>11. Remaining limitations

| ID | Limitation |
|---|---|
| L1 | A plain instance ID in `Resources` carries no account or region; it is attributed to the event's validated receiving scope. Only ARN references can be scope-checked per reference |
| L2 | The closed gap vocabulary has no reason for "status evidence missing for a listed instance"; it is reported as `invalid_response` on `health`. A narrower reason needs a contract change |
| L3 | The adapter reads job windows only in the form `YYYY-MM-DDTHH:MM:SS[.f]Z`; other forms the host accepts (offsets) refuse the job in the adapter (conservative, never misread) |
| L4 | Differently written equal instants of one event are a conflict in 0.3 (0.2 treated them as duplicates) |
| L5 | Identical copies collapse in the adapter, so only the earliest delivery reaches the host; host-side aggregation of several deliveries applies to copies that reach it |
| L6 | The synthetic transport does not model `LookupEvents` request parameters; the window is enforced on the response. Real CloudTrail delivery delays are modelled only by fixtures |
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
