# Protocol 0.3: first implementation increment (`restricted-1`)

**Status: IMPLEMENTED FOR REVIEW, SYNTHETIC ONLY, NOT ACTIVATED.** Implements the first increment approved by D-13 under the boundaries in [reconciliation §9](reconciliation.md#increment). [CA-DEC-010](../adr/CA-DEC-010.md) stays Proposed. Nothing here is security, privacy, cryptography or provider-specialist approval, and nothing is used by the worker, the runtime or persistence.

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
| V03, V05 | Implemented (host side) | Host refusal and quarantine are executable; adapter withholding needs the AWS adapter migration (WP4) |
| V18 | Implemented (event identities) | Principal-reference separation is WP3 |
| V15 | Deferred to WP3 | Principal canonicalization and keyed references |
| V06, V40 | Deferred to persistence | Cross-result conflicts and replay of persisted 0.2 changes (CA-MS-08) |
| V09, V28 | Deferred to provider migration | Kubernetes stays on 0.2 (D-14); Azure semantics belong to CA-MS-07 |
| V41 to V58 | Implemented | Reconciliation vectors for P3-GPT-001 to 006 |

Totals for the 40 design vectors: 35 implemented, 1 deferred to WP3, 2 to persistence, 2 to provider migration, 0 to specialist or sandbox verification. All 18 reconciliation vectors are implemented. The test module asserts this classification.

## <a id="determinism"></a>5. Determinism

| Notion | Meaning | Invariant under redelivery and reordering |
|---|---|---|
| Wire encoding | The bytes received | No: equivalent JSON may differ in bytes; validation uses the parsed document |
| Delivery order | Array order, `page`, `position` | Never used; permuting `events`, `changes`, `resources`, `coverage` or `gaps` gives an identical accepted result |
| Delivery metadata | `provenance`, `time.observed` | Kept per event as sorted `deliveries`; two deliveries differing only here have equal identities and digests but not equal delivery records |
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
- **Observed pre-existing 0.2 behaviour (not changed):** a 0.2 result whose `operation`, relationship `type` or similar field is an array raises `TypeError` instead of a typed refusal. It fails closed. 0.3 checks these fields before use. Any 0.2 change needs its own authorization.
