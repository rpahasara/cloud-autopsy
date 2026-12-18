# Protocol 0.3: first implementation increment (`restricted-1`)

**Status: IMPLEMENTED FOR REVIEW, SYNTHETIC ONLY, NOT ACTIVATED.** Implements the first increment approved by D-13 under the boundaries in [reconciliation §9](reconciliation.md#increment). Updated 2026-12-17 with the implementation-review findings P3-GPT-007 to 009 ([§7](#findings)), the follow-up record ([§8](#followups)) and the proposed WP4-A boundaries ([WP4-A proposal](wp4a-proposal.md)). [CA-DEC-010](../adr/CA-DEC-010.md) stays Proposed. Nothing here is security, privacy, cryptography or provider-specialist approval, and nothing is used by the worker, the runtime or persistence.

## <a id="files"></a>1. What was added

| File | Content |
|---|---|
| `src/cloud_autopsy/core/protocol_v3.py` | Exact-version 0.3 manifest, job and result decoding; events, changes, identities, time inputs, deduplication and quarantine, lifecycle and P-2 validation; the `ProviderProfileV3` interface; an isolated `select_protocol` dispatch boundary |
| `src/cloud_autopsy/app/aws_profile_v3.py` | The trusted AWS EC2 synthetic 0.3 profile; it reuses the 0.2 AWS projection, region and edge rules unchanged |
| `src/cloud_autopsy/core/vectors/aws-ec2-adapter-manifest-0.3.json` | The synthetic AWS 0.3 manifest, pinned by digest; its shared fields equal the approved 0.2 manifest |
| `tests/app/test_protocol_v3.py` | Executable vectors, host-rule tests, determinism and compatibility tests, and the vector matrix |

No existing module, vector, registry, recording, migration or adapter changed.

## <a id="reuse"></a>2. Reused contracts

| Contract | How it is reused |
|---|---|
| `core.protocol_v2` | Every 0.2 manifest, job and authorization rule, applied to the shared fields; native-object acceptance (`_accept_native`); edge validation (`_edges`); sub-scope checks |
| `core.protocol` | List and limit validation, statuses, coverage assertion marker |
| `core.identity`, `core.registry` | Resource identities from the trusted binding only; registry extraction, normalization and sanitization |
| `contracts.canonical` | Canonical-profile parsing with byte limits; every identity and digest |
| `contracts.timeinterval` | `source_timestamp` derives every interval in the host; `compare` and `clock_domain` decide ordering |
| `core.errors` | Existing protocol error codes only. 0.3 reasons are a closed token set inside `protocol_v3` (`Refusal.reason`), so the error registry is unchanged |

## <a id="aws"></a>3. AWS synthetic profile behaviour

| Rule | Behaviour |
|---|---|
| Binding | The profile must be bound (`for_binding`) to the trusted binding's scope; an unbound profile is refused (P3-GPT-009) |
| Events | `aws.cloudtrail_lookup_events` only; service `ec2.amazonaws.com`; `RunInstances`, `StartInstances`, `StopInstances`, `TerminateInstances`, `ModifyInstanceAttribute`; outcome `accepted` or `failed`; empty event `native`; lowercase GUID event ID |
| Lifecycle table | Run: added/requested. Start, Stop, ModifyInstanceAttribute: modified/requested. Terminate: deleted/requested. A failed call supports no change. Nothing is `transitioned` or `transition_started` |
| State evidence | deleted/observed_state needs a `DescribeInstances` observation of the same instance in state `terminated` in the same result. Every other state, and every other observed-state claim, is refused |
| Coverage | Never `event_continuity` and never `sampled`. Health counts only a real status reading; the 0.2 `unknown`/`unknown` placeholder never counts |
| Time | Occurrence kind `aws.cloudtrail.event_time` only; no recording time; no clock domain is declared, so provider-time comparisons are unordered (D-3) |
| Actors | CloudTrail records actors: `withheld` or `unknown` only, with nothing else carried |

## <a id="matrix"></a>4. Vector implementation and deferral matrix

Status values: implemented (an executable test exists and passes); deferred to WP3; deferred to persistence (CA-MS-08); deferred to provider migration; deferred to specialist or sandbox verification. A deferred vector has no test and is never reported as passed.

| Vectors | Status | Notes |
|---|---|---|
| V01, V02, V04, V07, V08, V10 to V14, V16, V17, V19 to V27, V29 to V39 | Implemented | V07 and V10 use a synthetic no-identity source; V33 a synthetic manifest without health operations; V20 and V48 a synthetic continuous-domain profile |
| V03, V05 | Implemented, host-side only | Host refusal and quarantine are executable; adapter withholding needs the AWS adapter migration (WP4). Updated 2026-12-18: the adapter side is executable under WP4-A ([WP4-A record section 10](wp4a-implementation.md#matrix)) |
| V18 | Implemented, event identities only | Provider event identity separation across tenants and scopes is verified. This is not principal-reference verification, which is WP3 |
| V15 | Deferred to WP3 | Principal canonicalization and keyed references |
| V06, V40 | Deferred to persistence | Cross-result conflicts and replay of persisted 0.2 changes (CA-MS-08) |
| V09, V28 | Deferred to provider migration | Kubernetes stays on 0.2 (D-14); Azure semantics belong to CA-MS-07 |
| V41 to V58 | Implemented | Reconciliation vectors for P3-GPT-001 to 006 |
| V59 to V61 | Implemented | Implementation-review vectors for P3-GPT-007 to 009 ([§7](#findings)) |

Totals for the 40 design vectors: 35 implemented, 1 deferred to WP3, 2 to persistence, 2 to provider migration, 0 to specialist or sandbox verification. Of the 35, V03 and V05 are host-side only and V18 covers event identities only. All 18 reconciliation vectors and the 3 implementation-review vectors are implemented. The test module asserts this classification.

## <a id="determinism"></a>5. Determinism

| Notion | Meaning | Invariant under redelivery and reordering |
|---|---|---|
| Wire encoding | The bytes received | No: equivalent JSON may differ in bytes; validation uses the parsed document |
| Delivery order | Array order, `page`, `position` | Never used; permuting `events`, `changes`, `resources`, `coverage` or `gaps` gives an identical accepted result |
| Delivery metadata | `provenance`, `time.observed` | Kept per event as sorted `deliveries`, each with its own discrepancy flag; two deliveries differing only here have equal identities and digests but not equal delivery records |
| Observation identity | One acquisition's observation | Stable on replay; different for another job |
| Evidence identity | PEI and RCI | Stable on replay and across jobs for event-anchored claims |
| Content identity | Projection and provider-core digests | Stable; independent of delivery metadata |
| Acquisition sequence | `sequence`, `segment` | Validated per stream without regard to array order; never chronology |
| Causal order | — | Never derived. Time order only through `ca-time-interval` with declared domains |

Within a result, three or more conflicting copies of one PEI yield the same quarantine disposition in every delivery order. Cross-result conflict handling does not exist before CA-MS-08.

## <a id="boundaries"></a>6. Boundaries of this increment

- **Not implemented (WP3):** principal canonicalization, keyed references, key service, KMS, retention class, lookup, present actors, the `project` actor policy and non-empty actor schemes. All are refused.
- **Not implemented (WP4):** the AWS adapter still emits 0.2; there is no 0.3 adapter output and no adapter withholding.
- **Not activated:** no worker, runtime or persistence path imports `protocol_v3`; a test asserts this.
- **Refused for now:** inferred changes; object state versions; provider continuity outside synthetic profiles.
- **Observed pre-existing 0.2 behaviour (not changed):** recorded as F-P2-TYPE-REFUSAL ([§8](#followups)). 0.3 checks these fields before use.

## <a id="findings"></a>7. Implementation-review findings P3-GPT-007 to 009

Recorded under the "Architecture Integration and Final Implementation Verification" GO (2026-12-17). Expected outcomes follow from the reconciled design: identities and dispositions depend on the multiset of deliveries, never on array order (reconciliation §4 and §6), and identities come only from the trusted binding (reconciliation §3).

| Finding | Reproduction (before correction) | Disposition |
|---|---|---|
| P3-GPT-007: discrepancy flag taken from the first delivery | One PEI, identical projection, two deliveries; one observation bracket 600 s before the occurrence, one after it. Identity, projection and core digests, observation identity and delivery records were equal in both orders, but the event flag and the host counter were `True`/1 in one order and `False`/0 in the other | **Confirmed and corrected.** Each delivery keeps its own flag in `deliveries`. The event-level flag is true when any delivery is flagged. `apparent_clock_discrepancies` counts affected events (each authoritative event or quarantined variant once); the new `apparent_clock_discrepancy_deliveries` counts flagged deliveries. Timestamps are unchanged and a flag is never a contradiction, conflict or refusal |
| P3-GPT-008: anonymous observation ordinals tied on projection and cited claims | Two events without provider identity, identical content and cited claims, different `page`, `position` and observation brackets. The same two observation identities were attached to opposite delivery records depending on array order | **Confirmed and corrected.** The ordinal order adds the delivery record as the final key. Items equal in projection, cited claims and delivery record are interchangeable, so their assignment cannot change the accepted result. Distinct observations stay distinct, no PEI is fabricated, nothing is deduplicated across deliveries, replay is stable and separate acquisitions keep distinct identities. Delivery metadata may change which delivery an ordinal names, never the set of identities |
| P3-GPT-009: trusted binding consistency at the 0.3 boundary | With the tenant and binding identifiers unchanged, a binding with another account, region or partition was accepted, and resource identities, PEI scope and the event scope check used the substituted values. An unbound AWS profile was accepted and skipped the region check. A profile bound to another region was refused only through the field allowlist | **Confirmed at the isolated boundary and hardened (0.3 only).** The validator now requires the binding's partition and scope to equal the job's, the binding to fit the manifest's provider and partitions, and the profile to be bound to the binding's scope (`bound_scope`); otherwise `binding_inconsistent`. Not an operational vulnerability: 0.3 is not reachable from the worker, runtime or agent. The existing 0.2 receiving paths rely on the caller passing the binding the job was authorized with (the 0.2 validator compares tenant and binding identifiers only); that guarantee is unchanged and documented here, not modified |

Vectors: **V59** (P3-GPT-007) checks 2, 3 and 4 identical deliveries in every permutation and conflicting variants with different brackets. **V60** (P3-GPT-008) checks every permutation of three unidentified events, exact duplicates, different handles, positions and brackets, and two acquisitions. **V61** (P3-GPT-009) checks substituted account, region and partition, a profile bound elsewhere, an unbound profile, a job decoded under another binding and a mismatched manifest. Each of the three failed against the uncorrected module and passes after correction.

## <a id="followups"></a>8. Follow-up observations

| ID | Status | Record |
|---|---|---|
| F-P2-TYPE-REFUSAL | New, pre-existing in 0.2, not corrected | See below |
| F-DB-IMPORT | Outstanding, unchanged | [CA-MS-06 integration record](../../platform/ca-ms-06/integration-record.md#followups) |
| F-UNICODE | Outstanding, unchanged | [CA-MS-06 integration record](../../platform/ca-ms-06/integration-record.md#followups) |

**F-P2-TYPE-REFUSAL.** `core/protocol_v2.validate_result` uses some untrusted result fields as set members or mapping keys before checking that they are strings.

- **Affected paths:** `resources[].operation` and `changes[].operation` (membership in the allowed operation set inside `_accept_native`); `relationships[].source.type`, `relationships[].name` and `relationships[].target.type` (lookups inside `_edges`). `coverage[].type`, `gaps[].type` and `changes[].type` are not affected; they are refused with `result_out_of_scope`.
- **Reproduction:** a 0.2 result otherwise valid for a cluster AWS job, with any affected field replaced by a JSON array (for example `"operation": ["aws.ec2_describe_instances"]`), passed to `validate_result` or `decode_result`.
- **Current behaviour:** Python raises `TypeError: unhashable type: 'list'`. Nothing is accepted.
- **Expected behaviour:** a typed refusal (`result_invalid`, `change_rejected` or `relationship_rejected`, matching the path) with fixed text.
- **Operational implications to assess:** `worker.runtime.Runtime.run` catches only `PlatformError`, so the exception would leave `run` without a typed failed result or report. `app.k8s_agent`'s result endpoint catches only `ProtocolError`, so the exception would leave the handler before the lease is released, leaving the lease to expire. Both inputs come from an adapter process or an authenticated agent. The effect on availability, audit and lease handling needs assessment; no acceptance of malformed evidence was observed.
- **Correction needs** a separate authorization to modify protocol 0.2, with regression of the 0.2 vectors and the Kubernetes and AWS adapters. Not changed under this GO.
