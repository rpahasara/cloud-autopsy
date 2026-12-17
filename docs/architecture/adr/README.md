# Architecture Decision Record Register

CA-DEC identifiers are the canonical decision IDs used by the SRS. The previous ADR-001 through ADR-006 entries were topic placeholders, never accepted records; their evidence-store, time, connector, rule, model and replay topics are now covered by CA-DEC-001/002/003/004/005. No old approval is implied.

> **Note (2026-12-09).** The ADRs below are unchanged and all remain Proposed. Phase 2 implemented some collection paths that differ from the CA-DEC-001 source list and the Phase 1C design (pod logs through the Kubernetes API, declared ConfigMaps by list and watch). The differences are documented, not adopted, in the [Phase 1C collection addendum](../phase1c/collection.md#as-implemented-2026-12-09).

| Decision | Topic | Status |
|---|---|---|
| [CA-DEC-001](CA-DEC-001.md) | System boundary and allowed sources | Proposed |
| [CA-DEC-002](CA-DEC-002.md) | Evidence store and provenance | Proposed |
| [CA-DEC-003](CA-DEC-003.md) | Timestamp provenance and skew | Proposed |
| [CA-DEC-004](CA-DEC-004.md) | Model boundary, provider and data egress | Proposed |
| [CA-DEC-005](CA-DEC-005.md) | Evidence lifecycle and replay after expiry | Proposed |
| [CA-DEC-006](CA-DEC-006.md) | Evaluation and security gates | Proposed |
| [CA-DEC-007](CA-DEC-007.md) | Performance and capacity budgets | Proposed |
| [CA-DEC-008](CA-DEC-008.md) | Accountability and approval authorities | Proposed |
| [CA-DEC-009](CA-DEC-009.md) | Historical recording compatibility through replay (G13 Option C) | Proposed; architectural direction approved by the owner 2026-12-15 (not a formal CA-DEC-008 acceptance) |
| [CA-DEC-010](CA-DEC-010.md) | Adapter protocol 0.3: actor attribution and temporal change evidence (with P-2 per-capability coverage assessed) | Proposed; architectural direction approved for design by the owner 2026-12-17 (not implemented; not a formal CA-DEC-008 acceptance) |

Use [the template](ADR-000-template.md) for future proposals. Every record requires rationale, alternatives, security implications, decision owner, approval status and review triggers. Merge and issue closure never accept a decision.

## Phase 1C refinements

Each CA-DEC-001 through CA-DEC-008 now links its [detailed architecture refinement](../phase1c/README.md), preserving Proposed status, existing rationale/alternatives, owner and review triggers. No authority or provider access is approved.

## Phase 1D approval preparation

Each of the eight Proposed ADRs separates a scoped product-owner approval request from provisional assumptions and names specialist reviewer roles. [Approval matrix and record requirements](../../reviews/phase1d/approvals.md). Accepted decisions: none.
