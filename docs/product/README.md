# Cloud Autopsy product documentation

**Status: PROPOSED.** This package is a proposal for product owner review. It approves nothing, accepts no existing decision, and changes no Phase 1 or Phase 2 record. Baseline: `main` at `72dac1142b732a1caf4b5d3033f03aff742fe162` (2026-12-08).

**Product:** Cloud Autopsy. **Organization:** AU4 Labs.

## What this package is

It is the permanent, product-level blueprint for Cloud Autopsy. It covers the long-term vision of a provider-agnostic cloud infrastructure intelligence and operations platform, and the route from today's single-cluster Kubernetes investigation engine to that platform.

It has three layers:
- **Where we are:** a verified inventory of what exists, with an explicit status for each capability.
- **Where we are going:** the vision, target architecture and product requirements.
- **How we get there:** milestones, features, releases, decisions, risks and validation.

## Documents

| Document | Purpose | Single source of truth for |
|---|---|---|
| [PRODUCT-VISION.md](PRODUCT-VISION.md) | Vision, principles, users, scope boundaries | Product principles |
| [CURRENT-STATE.md](CURRENT-STATE.md) | Verified inventory of the baseline | Status of existing capabilities and obligations |
| [MASTER-ROADMAP.md](MASTER-ROADMAP.md) | Releases and milestones | Milestone IDs, release scopes, sequencing |
| [FEATURE-CATALOG.md](FEATURE-CATALOG.md) | Every planned capability | Feature IDs and their status |
| [PRODUCT-REQUIREMENTS.md](PRODUCT-REQUIREMENTS.md) | Product-level requirements | `CA-PRQ` requirement IDs and their trace to the SRS |
| [PLATFORM-ARCHITECTURE.md](PLATFORM-ARCHITECTURE.md) | Logical and deployment architecture | Components, planes, data flows, deployment modes |
| [UNIVERSAL-RESOURCE-MODEL.md](UNIVERSAL-RESOURCE-MODEL.md) | Provider-neutral resource, relationship and history model | Resource identity and schema evolution |
| [PROVIDER-INTEGRATION-ARCHITECTURE.md](PROVIDER-INTEGRATION-ARCHITECTURE.md) | Adapter SDK, acquisition, credentials | Adapter contract |
| [PROVIDER-COVERAGE.md](PROVIDER-COVERAGE.md) | Provider and resource coverage matrix | Coverage status per provider and category |
| [INTELLIGENCE-ARCHITECTURE.md](INTELLIGENCE-ARCHITECTURE.md) | Deterministic investigation, AI, prediction, recommendations | AI authority rules |
| [SECURITY-ARCHITECTURE.md](SECURITY-ARCHITECTURE.md) | Trust boundaries, identity, data protection; posture management | Product trust boundaries `PTB-*` |
| [FINOPS-ARCHITECTURE.md](FINOPS-ARCHITECTURE.md) | Cost attribution, optimization, waste | FinOps data model |
| [REMEDIATION-ARCHITECTURE.md](REMEDIATION-ARCHITECTURE.md) | Separated write authority, approval, execution | Remediation authority rules |
| [REPORTING-ARCHITECTURE.md](REPORTING-ARCHITECTURE.md) | Reporting subsystem | Report integrity and formats |
| [ENTERPRISE-ARCHITECTURE.md](ENTERPRISE-ARCHITECTURE.md) | Tenancy, identity, deployment, operations, commercial plumbing | Tenancy model |
| [VALIDATION-STRATEGY.md](VALIDATION-STRATEGY.md) | How claims are earned | Claim policy |
| [COMMERCIAL-ROADMAP.md](COMMERCIAL-ROADMAP.md) | Packaging, pricing hypotheses, go-to-market sequence | Commercial gates |
| [RISK-REGISTER.md](RISK-REGISTER.md) | Product and platform risks; open questions | `CA-PRISK` and `CA-OQ` IDs |
| [DECISION-REGISTER.md](DECISION-REGISTER.md) | Proposed architecture decisions with alternatives | `CA-PAD` decision IDs |

### Why the suggested structure was kept, and how overlap is controlled

All twenty suggested documents are kept. Each one has a different primary reviewer: product, architecture, security, FinOps, evaluation or commercial. Merging them would make independent review harder.

Overlap is controlled by **single-sourcing** instead:
- Statuses live only in CURRENT-STATE (for what exists) and FEATURE-CATALOG (for what is planned).
- Decisions live only in DECISION-REGISTER.
- Risks and open questions live only in RISK-REGISTER.
- Milestones and release scopes live only in MASTER-ROADMAP.

Architecture documents cite these IDs rather than restating them. The one deliberate combination is in SECURITY-ARCHITECTURE: the security of the platform itself and security posture management as a product capability are in the same file. They share the same controls vocabulary and review owner. Each has its own section.

## Identifier scheme

New identifiers use prefixes that do not collide with existing ones. The governance inventory found several reused short IDs (D1–D11 in CA-P2-001 versus D1–D14 in the CA-P2-007c protocol; F1–F16 data flows versus F1–F12 kit findings; B1 the family versus B1–B16 the R2 tests). This package therefore always qualifies short IDs, for example "007c/D9" (trusted database provisioning) versus "CA-P2-001/D9" (build provenance).

| Prefix | Meaning | Defined in |
|---|---|---|
| `CA-REL-0` … `CA-REL-7` | Release scopes | MASTER-ROADMAP |
| `CA-MS-00` … `CA-MS-27` | Milestones | MASTER-ROADMAP |
| `CA-FEAT-<AREA>-NNN` | Features | FEATURE-CATALOG |
| `CA-PRQ-<AREA>-NNN` | Product requirements | PRODUCT-REQUIREMENTS |
| `CA-PAD-NNN` | Proposed product architecture decisions | DECISION-REGISTER |
| `CA-PRISK-NNN` | Product and platform risks | RISK-REGISTER |
| `CA-OQ-NNN` | Open questions for the product owner | RISK-REGISTER |
| `PTB-0` … `PTB-9` | Product trust boundaries | SECURITY-ARCHITECTURE |
| `CA-URM-*` | Universal resource model contracts | UNIVERSAL-RESOURCE-MODEL |

These identifiers are **not** reused or renumbered: `CA-FR`, `CA-NFR`, `CA-SEC`, `CA-TEST`, `CA-DEC`, `CA-RISK`, `CA-THREAT`, `CA-P2-*`, `CA-READY`, the 007c protocol's D1–D14, T1–T7, S1–S2 and K1–K4, TB0–TB5 and F1–F16.

## Status vocabulary

Every capability in this package carries exactly one of these statuses, assigned from evidence at the baseline commit. Documentation alone never establishes implementation or approval.

| Status | Meaning | Minimum evidence |
|---|---|---|
| **Internally verified** | Implemented, and exercised end to end by developer-authored checks: CI against real PostgreSQL or a disposable kind cluster, or the CA-P2-007a/b development-set evaluations | Code on `main` plus a passing CI job or archived development evidence. Not independent, not certified |
| **Implemented** | Code on `main` with unit or component tests, but no end-to-end verification | Code plus tests on `main` |
| **Partially implemented** | Part of the specified scope exists in code | Code for the named part; the missing part is listed |
| **Blocked** | Work cannot proceed until a named prerequisite is met | The named prerequisite and its record |
| **Planned** | Appears in an existing recorded plan or backlog; no code | The plan reference |
| **Proposed** | Introduced or designed in a document awaiting approval; no code | The proposing document |
| **Not started** | Part of the vision with no plan entry and no code | — |

"Internally verified" never means independently evaluated, accurate in general, secure, or ready for production.

## How this package relates to existing documentation

| Existing documentation | Relationship |
|---|---|
| [Product charter](../product-charter.md) (Phase 1, Draft) | **Preserved, not superseded.** Its out-of-scope list (multi-cloud breadth, remediation, multi-tenancy, billing) conflicts with the new vision. [CA-PAD-001](DECISION-REGISTER.md) proposes a charter amendment. Until it is approved, the Phase 1 charter remains the governing scope for the current engine |
| [SRS](../srs.md) 0.4.0 and the [requirement matrix](../requirement-matrix.md) | **Preserved.** The 36 `CA-FR`, `CA-NFR` and `CA-SEC` requirements stay Draft and authoritative for the investigation engine. [PRODUCT-REQUIREMENTS](PRODUCT-REQUIREMENTS.md) adds product-level `CA-PRQ` requirements that trace to them and does not renumber them |
| [ADRs CA-DEC-001 to 008](../architecture/adr/README.md) | **All remain Proposed.** No ADR is accepted, superseded or edited by this package. Where a new decision would amend one, the `CA-PAD` record names the ADR and states that the amendment takes effect only through that ADR's own approval process |
| [Phase 1C architecture](../architecture/phase1c/README.md) | Preserved as the detailed design of the single-cluster investigation core. Its trust boundaries TB0–TB5 are mapped to the product boundaries `PTB-*` in [SECURITY-ARCHITECTURE](SECURITY-ARCHITECTURE.md) |
| [Threat model](../security/threat-model.md) and [risk register](../security/risk-register.md) | Preserved. Their `CA-THREAT` and `CA-RISK` IDs remain authoritative. Product-level risks are added as `CA-PRISK` and cross-referenced |
| [Phase 1D reviews](../reviews/phase1d/completion-checklist.md) and the [Phase 2 backlog](../reviews/phase1d/phase2-backlog.md) | Preserved. Gates D, I and E remain unpassed. CA-P2-008 to 012 stay as recorded and are referenced by the roadmap |
| [Phase 2 records](../phase2/integration.md), including the [CA-P2-007c protocol](../phase2/ca-p2-007/ca-p2-007c-protocol.md) | Preserved and authoritative for their scope. D12 stays locked; T1–T7 and S1–S2 unchanged; K1–K4, D1, 007c/D9 and S2 stay outstanding. The roadmap carries them as milestone [CA-MS-02](MASTER-ROADMAP.md) |
| [Evidence lifecycle](../evidence-lifecycle.md) | Preserved as the Proposed engine retention contract; the enterprise retention model extends it |

The stale records found during the review (status headers, missing integration records, stale open issues) are listed in [CURRENT-STATE](CURRENT-STATE.md) and are **not** corrected in this package. Correcting them is milestone CA-MS-00, so that this documentation-only change does not rewrite historical records.

## <a id="traceability-results"></a>Consistency and traceability results

These checks were run on the package before submission, at the baseline `72dac11`. They are read-only checks of documents, and not part of CI.

| Check | Result |
|---|---|
| Repository documentation validator (`tools/validate_docs.py`, run by `offline-checks`): links, explicit anchors, table widths, end-of-file formatting across all Markdown | Pass |
| All 20 documents present, each with a Proposed status | Pass |
| 144 features: each defined once, each assigned to at least one milestone, and every milestone-to-feature assignment the same in the roadmap and the catalog (both directions) | Pass |
| 28 milestones: each records all 11 required fields | Pass |
| Every referenced `CA-PAD` (21), `CA-PRISK` (19), `CA-OQ` (13), `CA-MS`, `CA-REL` and `CA-FEAT` ID is defined | Pass |
| Every referenced engine requirement (`CA-FR`, `CA-NFR`, `CA-SEC`) exists in the SRS; every `CA-DEC` and `CA-RISK` reference is within the existing ranges | Pass |
| 59 product requirements: each traces to defined features | Pass |
| Feature status summary matches the catalog rows | Pass |
| Wording review for approval or acceptance claims | Every match is a negation or a conditional ("none is approved", "until approved") |

**Known limitations of these checks:**
- 63 of the 144 features are traced by a product requirement. The remainder are traced only to milestones. Product requirements cover the principal obligations of each area, not every feature. Full requirement coverage is part of each milestone's GO.
- The 15 Mermaid diagrams were not rendered by a tool in this check.
- Statuses in [CURRENT-STATE](CURRENT-STATE.md) rest on three read-only reviews plus spot checks of the code, not on a line-by-line audit.

## Review and approval

- Every decision in this package is Proposed until the product owner approves it explicitly and by ID, and every milestone is Planned or Proposed until then.
- Merging this documentation does not approve it, as for every earlier documentation package in this repository.
- Approval of a `CA-PAD` decision does not by itself authorize implementation. Each milestone needs its own GO.
- Security-relevant decisions also need the security reviewer that CA-DEC-008 requires, once that role is appointed.
