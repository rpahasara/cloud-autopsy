# Protocol 0.3: proposed conformance vectors (illustrative)

**Status: DESIGN DOCUMENTATION, NOT EXECUTABLE.** These vectors illustrate expected outcomes derived from the [specification](specification.md) and requirements, not from any implementation. They are fragments: fields not shown are valid and unchanged. When an implementation is authorized, they become reviewed vector files and tests under WP1. Times are milliseconds after `2026-01-01T09:00:00Z`; identifiers are synthetic.

Outcome notation: **accept**; **accept, flag** (accepted with a stated flag or counter); **refuse event** (the event and the changes citing it are withheld, with the stated refusal counter; the rest of the result is accepted); **refuse result** (the whole result is rejected with the stated protocol code).

## <a id="multi"></a>1. One event, several resources

**V01, positive.** One `RunInstances` event `e1` (PEI present) and three changes `{type: aws.ec2.instance, event_key: e1, change: added, effect: requested}` for instances `i-1`, `i-2`, `i-3`. **Accept.** One PEI, three RCIs. Persistence: one `provider_event`, three `resource_change`, three `event_resource` rows.

**V02, negative.** As V01, with two changes for `i-1` that are identical. **Refuse result** (`change_rejected`: duplicate RCI in one result).

**V03, ambiguous.** An event whose `resources` names one instance in the binding and one in another account. **Accept** with one change; `refusals.event_resource_out_of_scope = 1`; no identity is created for the foreign instance.

## <a id="dup"></a>2. Duplicate and conflicting events

**V04, positive.** The same CloudTrail event delivered on pages 1 and 2 with identical content. **Accept, flag:** kept once; `diagnostics.duplicates = 1`.

**V05, negative.** Two events with the same `eventID` whose `api.name` differs (`StopInstances` and `TerminateInstances`). **Refuse event** for both: `refusals.event_conflicting_duplicate = 2`.

**V06, cross-result.** V05's variants arrive in two different results in either order. Persistence outcome: PEI conflicted, both variants quarantined, no change from it used for state, **in both orders**.

## <a id="missing-id"></a>3. Missing event identities

**V07, positive.** Kubernetes watch change with `provider_event.status: unavailable`, `state_version: {scheme: k8s.object_resource_version, value: "1042"}`. **Accept.** No PEI; observation-anchored RCI.

**V08, negative.** A CloudTrail event with `status: unavailable` although the manifest declares `id_scheme: aws.cloudtrail.event_id`. **Refuse event** (`event_record_inconsistent`): the source always records an ID.

**V09, ambiguous.** Two Kubernetes observations with the same `uid` and `resourceVersion` in one result. **Accept, flag:** kept once as one state observation; `duplicates = 1`. Not treated as one provider event; no ordering derived from `1042`.

## <a id="actors"></a>4. Missing, withheld and forged actors

**V10, positive.** `actor: {availability: unavailable, attribution: provider_recorded, kind: unknown, principal: null}` on a watch event. **Accept.**

**V11, positive.** Job `actor_policy: withhold`; events carry `availability: withheld`, empty `principals`. **Accept.**

**V12, negative.** Job `actor_policy: withhold` but `principals` holds one entry. **Refuse result** (`result_invalid`).

**V13, negative.** `actor.attribution: inferred`. **Refuse result** (`result_invalid`): adapters may not infer actors.

**V14, negative.** Principal value with a space, a non-ASCII character or 600 bytes. **Refuse event** (`principal_invalid`); the value appears in no message or log.

**V15, positive.** Assumed-role principal `arn:aws:sts::111122223333:assumed-role/ops/alice` (synthetic). Expected stored form: a `ca-principal-ref/0.1:test-0:<hex>` of the canonical role ARN `arn:aws:iam::111122223333:role/ops` under the test key; the session name is not stored (pending D-4). `kind: role_session`; no human asserted.

**V16, negative.** Event `actor.availability: present` with `principal: null`. **Refuse event** (`event_record_inconsistent`).

## <a id="tenant"></a>5. Cross-tenant references

**V17, negative.** CloudTrail event with `recipientAccountId` different from the binding account. **Refuse event** (`event_scope_mismatch`).

**V18, positive.** Same principal canonical value in tenants A and B (synthetic). Expected: two different references. A query joining references across tenants is refused by design.

## <a id="time"></a>6. Temporal uncertainty

**V19, positive.** Two events in one domain, `10Z` and `10.500Z`. Derived intervals `[10000, 10999]` and `[10500, 10500]`; comparison **unordered**; not a conflict.

**V20, positive.** `10.100Z` and `10.300Z` with the provider domain declared continuous (D-3). **Before.** Without D-3: **unordered** (`continuity_unknown`).

**V21, ambiguous.** Occurrence `09:20:00Z` with observation bracket ending at `09:10:00Z` in the worker clock. **Accept, flag:** `time_contradiction`, `ordering_anomalies = 1`; times unchanged.

**V22, negative.** Occurrence `2026-02-30T00:00:00Z`. **Refuse event** (`event_time_invalid`). A leap second `23:59:60Z` instead: **accept** with raw text and no instant (unordered).

**V23, negative.** An adapter sends a derived interval (`lower_ms`) inside `time.occurred`. **Refuse result** (`result_invalid`): only source inputs are accepted.

## <a id="effects"></a>7. Requested versus completed transitions

**V24, positive.** `TerminateInstances` event, change `{change: deleted, effect: requested}`. **Accept.** Resource state is unchanged by it.

**V25, negative.** Same event, change `{change: deleted, effect: transitioned}`. **Refuse event** (`change_semantics_unsupported`).

**V26, positive.** `DescribeInstances` resource with state `terminated`, change `{change: deleted, effect: observed_state, event_key: null}`. **Accept.**

**V27, negative.** Event with `errorCode` (outcome `failed`) and a change citing it. **Refuse event** (`change_semantics_unsupported`): failed calls support no change.

**V28, ambiguous.** Azure `Started` event only. **Accept** as `in_progress`; no change; the operation stays open.

## <a id="coverage"></a>8. Coverage (P-2)

**V29, positive.** EC2 `inventory` `complete` (`full_scan`) and `health` `partial` with a `throttled` gap on `capability: health`. **Accept**; result `status: partial`; inventory coverage retained.

**V30, negative.** `changes` `complete` with basis `query_window`. **Refuse result** (`result_invalid`).

**V31, negative.** AWS `changes` `complete` with `event_continuity`. **Refuse result**: not admitted by the AWS profile.

**V32, negative.** `health` `complete` while one listed instance has no health observation. **Refuse result**.

**V33, positive.** `health` `unsupported` for a Kubernetes type. **Accept.**

## <a id="malformed"></a>9. Invalid Unicode and malformed evidence

**V34, negative.** A lone surrogate in an event's native string. **Refuse result** at decoding (canonical profile).

**V35, negative.** A number `1e400` or `1.5` anywhere. **Refuse result** (canonical profile: integers only).

**V36, negative.** 257 principal entries. **Refuse result** (`result_limit_exceeded`).

**V37, negative.** Unknown refusal code in `refusals`. **Refuse result**.

## <a id="compat"></a>10. Backward compatibility

**V38, positive.** An existing 0.2 result validated by the 0.2 validator. **Accept**, byte-identical outcome to today; the existing 0.2 vectors are unchanged.

**V39, negative.** A 0.2 result presented to the 0.3 validator, or a 0.3 result to the 0.2 validator. **Refuse** (`protocol_version_mismatch`).

**V40, positive.** Persisted 0.2 change replayed after 0.3 adoption: `effect` not stated, no actor, `sequence` not converted to time. **Replay digest unchanged.**
