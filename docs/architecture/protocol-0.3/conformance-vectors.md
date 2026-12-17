# Protocol 0.3: proposed conformance vectors (illustrative)

**Status: DESIGN DOCUMENTATION.** These vectors state expected outcomes derived from the [specification](specification.md) as amended by the [reconciliation](reconciliation.md), not from any implementation. They are fragments: fields not shown are valid. Times are milliseconds after `2026-01-01T09:00:00Z`; identifiers are synthetic. Vectors marked *(amended)* changed in the reconciliation; V41 to V58 were added for findings P3-GPT-001 to 006. Which vectors are executable in the first increment, and which are deferred, is recorded with the implementation.

Outcome notation:
- **accept**;
- **accept, flag**: accepted with the stated flag or counter;
- **adapter withholds**: the adapter must not emit the event or change and counts the stated refusal code; if such input reaches the host anyway, the host **refuses the result**;
- **refuse result (code, reason)**: the host rejects the whole result. The host never repairs or partially accepts a result;
- **quarantine**: accepted result in which the stated events and their changes are classified as conflicted and none is authoritative.

## <a id="multi"></a>1. One event, several resources

**V01, positive.** One `RunInstances` event `e1` (PEI present) and three changes `{type: aws.ec2.instance, event_key: e1, change: added, effect: requested}` for `i-1`, `i-2`, `i-3`. **Accept.** One PEI, three RCIs.

**V02, negative.** As V01 with two identical changes for `i-1` citing `e1`. **Refuse result** (`change_rejected`, `duplicate_change`).

**V03, ambiguous.** The provider record names one instance in the binding and one in another account. **Adapter withholds** the foreign reference (`event_resource_out_of_scope`) and emits one change. If a change for the foreign instance reaches the host: **refuse result** (`result_out_of_scope`).

## <a id="dup"></a>2. Duplicate and conflicting events

**V04, positive.** The same event delivered on pages 1 and 2 with identical content. **Accept, flag:** kept once; host duplicate count 1.

**V05, negative** *(amended)*. Two events with the same provider ID whose `api.name` differs. **Adapter withholds** both (`event_conflicting_duplicate`, 2). If both reach the host: **quarantine** both, with the changes citing them.

**V06, cross-result** *(deferred to persistence)*. V05's variants in two results in either order: PEI conflicted in both orders.

## <a id="missing-id"></a>3. Missing event identities

**V07, positive.** An event with `provider_event.status: unavailable` from a source whose trusted scheme is `unavailable`. **Accept.** No PEI; observation-anchored RCI.

**V08, negative.** An AWS CloudTrail event with `status: unavailable`. **Refuse result** (`result_invalid`, `event_identity_invalid`).

**V09, ambiguous** *(deferred to Kubernetes, which stays on 0.2)*. Repeated state version of one object.

## <a id="actors"></a>4. Missing, withheld and forged actors

**V10, positive.** `actor: {availability: unavailable, attribution: null, kind: unknown, principal: null, issuer: null, via_service: false}` from a source without actors. **Accept.**

**V11, positive.** Job `actor_policy: withhold`; a source that records actors; events `availability: withheld`. **Accept.**

**V12, negative.** `actor_policy: withhold` with a non-empty `principals` array. **Refuse result** (`result_invalid`, `principal_channel_not_empty`).

**V13, negative.** `actor.attribution: inferred`. **Refuse result** (`result_invalid`, `actor_invalid`).

**V14, negative** *(amended)*. Any principal-channel entry in the first increment. **Refuse result** (`result_invalid`, `principal_channel_not_empty`). After WP3, a malformed value refuses the result; a value is never echoed.

**V15** *(deferred to WP3)*. Assumed-role canonicalization and keyed reference.

**V16, negative** *(amended)*. `availability: present` (with or without a principal). First increment: **refuse result** (`result_invalid`, `actor_present_unsupported`).

## <a id="tenant"></a>5. Cross-tenant references

**V17, negative.** Event `scope` differs from the binding scope. **Refuse result** (`result_out_of_scope`, `event_scope_mismatch`).

**V18, positive.** One provider event ID under two tenants: two different PEIs. (Principal references across tenants: deferred to WP3.)

## <a id="time"></a>6. Temporal uncertainty

**V19, positive.** `10Z` and `10.500Z` in one domain: intervals `[10000, 10999]` and `[10500, 10500]`, **unordered**, not a conflict.

**V20, positive.** `10.100Z` and `10.300Z`. With a synthetic trusted profile declaring the domain continuous: **before**. With unknown continuity (the default): **unordered** (`continuity_unknown`).

**V21, ambiguous** *(amended)*. Occurrence `09:20:00Z`, observation bracket ending `09:10:00Z` in the worker clock. **Accept, flag:** apparent clock discrepancy (counter 1); comparability unknown; times unchanged; not a contradiction.

**V22, negative.** Occurrence `2026-02-30T00:00:00Z`: **refuse result** (`result_invalid`, `event_time_invalid`). A leap second `23:59:60Z` instead: **accept**, raw text kept, no instant, unordered.

**V23, negative.** A derived interval sent inside `time.occurred`. **Refuse result** (`result_invalid`).

## <a id="effects"></a>7. Requested versus completed transitions

**V24, positive.** `TerminateInstances`, change `{deleted, requested}`. **Accept.**

**V25, negative** *(amended)*. Same event, change `{deleted, transitioned}`. **Refuse result** (`change_rejected`, `change_semantics_unsupported`).

**V26, positive.** `DescribeInstances` resource with `State.Name: terminated` and change `{deleted, observed_state, event_key: null}`. **Accept.**

**V27, negative** *(amended)*. Event with outcome `failed` and a change citing it. **Refuse result** (`change_rejected`, `change_semantics_unsupported`). The failed event alone is accepted.

**V28** *(deferred to the Azure adapter)*. Azure `Started` only.

## <a id="coverage"></a>8. Coverage (P-2)

**V29, positive.** Inventory `complete` (`full_scan`) and health `partial` with a `throttled` gap on health. **Accept**; status `partial`.

**V30, negative.** `changes` `complete` by `query_window`. **Refuse result**.

**V31, negative.** AWS `changes` `complete` by `event_continuity`. **Refuse result** (not admitted by the profile).

**V32, negative.** Health `complete` while one listed instance has no health observation. **Refuse result**.

**V33, positive.** Health `unsupported` where the manifest declares health with no operations. **Accept.**

## <a id="malformed"></a>9. Invalid Unicode and malformed evidence

**V34, negative.** A lone surrogate in any string. **Refuse result**.

**V35, negative.** A number `1e400` or `1.5`. **Refuse result** (canonical profile).

**V36, negative.** More events than the job allows. **Refuse result** (`result_limit_exceeded`).

**V37, negative.** An unknown refusal code. **Refuse result**.

## <a id="compat"></a>10. Backward compatibility

**V38, positive.** Existing 0.2 results validated by the 0.2 validator: unchanged outcomes; existing vectors unchanged.

**V39, negative.** A 0.2 result to the 0.3 validator, or a 0.3 result to the 0.2 validator. **Refuse** (`protocol_version_mismatch`).

**V40** *(deferred to persistence)*. Persisted 0.2 change replayed after 0.3 adoption.

## <a id="gpt"></a>11. Reconciliation vectors (P3-GPT-001 to 006)

**V41, P3-GPT-001, negative.** Event `scope` with the right account and another region. **Refuse result** (`result_out_of_scope`, `event_scope_mismatch`).

**V42, P3-GPT-001, negative.** An event carrying a `tenant_id` field. **Refuse result** (`result_invalid`): unknown field; tenants come only from the binding.

**V43, P3-GPT-002, positive.** Validating the same result twice yields identical observation identities and RCIs.

**V44, P3-GPT-002, positive.** The same result content under two job IDs yields different observation identities and the same PEIs.

**V45, P3-GPT-002, positive.** Two identical events without provider identity in one result: two observation identities (ordinals 0 and 1), unchanged when their order is swapped.

**V46, P3-GPT-002, positive.** A state change without an event is anchored on the cited resource observation; the RCI changes when the resource's projected content changes.

**V47, P3-GPT-003, positive.** Occurrence 299 s after the observation bracket: no flag. 301 s: flag.

**V48, P3-GPT-003, negative.** A synthetic profile declaring "recording follows occurrence" in a continuous domain, with recording strictly before occurrence. **Refuse result** (`result_invalid`, `time_contradiction`). With unknown continuity, the same input is **accepted** (unordered, not provable).

**V49, P3-GPT-003, negative.** Occurrence entirely after the job's `time_window`. **Refuse result** (`result_out_of_scope`, `event_outside_window`).

**V50, P3-GPT-004, negative.** Two copies of one PEI identical except `actor.availability` (`withheld` versus `unknown`). **Quarantine** both (within a result, policy is fixed).

**V51, P3-GPT-004, positive.** Three or more conflicting copies of one PEI in any delivery order: the same quarantine disposition and the same accepted set.

**V52, P3-GPT-005, negative.** A requested unit missing from `coverage`. **Refuse result** (`result_invalid`, `coverage_unit_missing`).

**V53, P3-GPT-005, negative.** Inventory `complete` with a whole-stream gap. **Refuse result**.

**V54, P3-GPT-005, negative.** Coverage for a capability the job did not request. **Refuse result**.

**V55, P3-GPT-005, negative.** Health `partial` with no covering gap. **Refuse result**.

**V56, P3-GPT-006, negative.** `{deleted, observed_state}` citing an instance whose projected state is `running`. **Refuse result** (`change_rejected`, `state_not_supported`).

**V57, P3-GPT-006, negative.** Any `inferred` change, even with a `continuity_gap` and full inventory. **Refuse result** (`change_rejected`, `inferred_unsupported`).

**V58, P3-GPT-006, negative.** `{added, observed_state}` without an event. **Refuse result** (`change_rejected`, `state_not_supported`).
