# CA-DEC-009: Historical recording compatibility through replay (Option C)

- **Status:** Proposed. Architectural direction approved by the owner in the CA-MS-05 G13 Final Corrections, Test Reliability and Architecture Decision GO (2026-12-15). Formal acceptance under CA-DEC-008 is not recorded.
- **Date:** 2026-12-15
- **Decision owner:** Product owner (architecture direction); named approvers per CA-DEC-008 (Proposed) pending assignment
- **Approval status:** No approval recorded beyond the owner's direction approval below. This is not a security acceptance, not an implementation acceptance and not a G13 closure.
- **Required approval:** Product / requirements authority for the criterion revision; architecture approver; security reviewer for the replay inputs and outputs before the replay capability is integrated.
- **Related requirements:** ING-004 (CA-PRQ-ACQ-001, CA-PRQ-PRN-007); gate G13; downstream ING-005, ING-006, URM-003 (they depend on ING-004)
- **Records:** [criterion revision](../../platform/ca-ms-05/g13-criterion-revision.md) · [options record](../../platform/ca-ms-05/g13-recording-options.md) · [replay plan](../../platform/ca-ms-05/g13-replay-plan.md) · [G13 record](../../platform/ca-ms-05/g13-shared-acquisition.md)

## Context

ING-004 requires "Existing kind jobs and recordings 0.1 to 0.8 unchanged and green through the adapter", and gate G13 requires "ING-004 recordings 0.1 to 0.8 produced through the adapter, and one shared acquisition implementation".

The G13 work showed that live production of those recordings by the default Kubernetes adapter is blocked by eight constraints (B-PROJ, B-EVENTS, B-LOG, B-CM, B-PROBE, B-RV, B-POLICY, B-LIVE). Each can only be removed by widening the adapter's request allowlist, adding permissions, changing the protocol, reversing the opaque-resourceVersion design or abandoning its fail-closed policy. Recordings 0.1 and 0.2 have no live producer at all.

## Decision drivers

- Provider-neutral acquisition and evidence contracts.
- Narrow, provider-specific adapter security boundaries.
- Historical recording compatibility treated as its own obligation.
- Preservation of the historical collector and its recording capabilities.
- Explicit coverage, provenance, uncertainty and unsupported capabilities.
- No fabricated or overstated equivalence.

## Options considered

### Option A: recording profile inside the default adapter

Rejected. It would put pod-log, ConfigMap and Events capability, a second projection and a second resourceVersion semantics into the default adapter, and a runtime profile is a weaker boundary than separate code.

### Option B: separate specialized recording adapter

Retained only as a possible future capability, to be separately authorized if product requirements justify it. It is not implemented.

### Option C: historical replay compatibility, without mandatory live legacy-format reproduction

Selected.

## Rationale

Option C is the only option that adds no permission, request segment, data class, protocol change or isolation change. It is the only one that can say anything about 0.1 and 0.2, which are synthetic formats by nature. It also leaves the historical recordings and the collector untouched.

It replaces an obligation that cannot be met truthfully ("produced through the adapter") with measurable obligations:
- historical artifacts preserved and re-verifiable;
- deterministic adapter replay where content legitimately exercises the adapter;
- an explicit, machine-checked matrix of equivalence and non-equivalence;
- the collector preserved;
- duplicated acquisition logic either removed or justified.

## Alternatives

A and B, as above. Keeping the original criterion unchanged would leave ING-004 permanently unmet: by design for 0.1 and 0.2, and for 0.3 to 0.8 unless the security boundaries are widened.

## Proposed decision

1. Recording compatibility through the adapter is verified by **replay**, as defined in the [criterion revision](../../platform/ca-ms-05/g13-criterion-revision.md) (replacement criteria R-A to R-F), not by live reproduction of legacy formats.
2. The default Kubernetes adapter's acquisition permissions, request allowlist, forbidden segments, RBAC, isolation and protocol are **not** widened to reproduce historical recording schemas.
3. The historical collector stays the producer of its supported recording capabilities. Retiring it needs a separate architecture and compatibility decision.
4. The original ING-004 and G13 criteria are kept verbatim in the historical records.

## Security implications

- Rejecting A keeps log, ConfigMap and Events access out of the default adapter.
- B is not implemented, so it introduces no new permission.
- C's replay runs offline on synthetic and checked-in artifacts and adds no runtime capability.
- The replay harness must never present reconstructed inputs as original API responses, or projected historical objects as live acquisition (criterion R-C).
- All CA-MS-04 obligations and CA-MS-05 receiving gates (G1, G3 to G13, the G11 and G12 durable-operation obligations) are unchanged.
- This decision does not authorize real Kubernetes integration, and no High or Critical risk is accepted.

## Operational consequences

The replay capability will be a test-time harness. Its implementation is a separate, separately authorized step ([replay plan](../../platform/ca-ms-05/g13-replay-plan.md)). Until that implementation and its evidence are accepted, ING-004 stays **Partially implemented** and G13 stays **open**.

## Review triggers

Any of the following triggers a review:
- a product requirement for live legacy-format recordings, which would re-open Option B;
- a proposal to retire the collector;
- a change to the adapter's permissions or protocol;
- a new recording version;
- replay evidence that contradicts a matrix classification;
- a security review finding on the replay inputs or outputs.

## Reversibility and migration

Fully reversible. No code, artifact, permission or protocol changes because of this decision. Reverting restores the original criterion, which stays recorded verbatim.

## Validation evidence

- G13 record [§7](../../platform/ca-ms-05/g13-shared-acquisition.md#g13-recordings) (blockers) and §12 and §13 (corrections).
- The [options record](../../platform/ca-ms-05/g13-recording-options.md).
- The machine-checked [compatibility matrix](../../platform/ca-ms-05/g13-compatibility-matrix.json), validated by `tests/app/test_g13_compatibility_matrix.py`.

## Approval record

| Date | Approver | Scope |
|---|---|---|
| 2026-12-15 | Owner (G13 Final Corrections, Test Reliability and Architecture Decision GO) | Option C adopted as the approved architectural direction for the next acceptance-criterion revision; Option A rejected; Option B retained only as a possible future separately authorized capability, not implemented. Authorizes recording this decision and the revised criteria, not their implementation or acceptance |

No formal acceptance under CA-DEC-008, no security acceptance and no implementation acceptance is recorded.
