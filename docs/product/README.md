# Cloud Autopsy product documentation

**Status: PROPOSED (revision 2).** This package is a proposal for product owner review. It approves nothing, accepts no existing decision, and changes no Phase 1 or Phase 2 record. Baseline: `main` at `72dac1142b732a1caf4b5d3033f03aff742fe162` (2026-12-08).

**Product:** Cloud Autopsy. **Organization:** AU4 Labs.

The product owner has accepted the universal multi-cloud direction **in principle**. Every individual decision, requirement and milestone in this package remains Proposed until separately accepted.

## <a id="start-here"></a>Start here

This page is the single starting point for the product documentation.

| If you want to… | Read |
|---|---|
| Understand the product in five minutes | [PRODUCT-SUMMARY](PRODUCT-SUMMARY.md) |
| Know what exists today, and what does not | [CURRENT-STATE](CURRENT-STATE.md) |
| Know where the product is going in full | [PRODUCT-VISION](PRODUCT-VISION.md) |
| Know what gets built, in which order | [MASTER-ROADMAP](MASTER-ROADMAP.md), then [FEATURE-CATALOG](FEATURE-CATALOG.md) |
| Check why a feature exists and how it is accepted | [TRACEABILITY](TRACEABILITY.md) and [PRODUCT-REQUIREMENTS](PRODUCT-REQUIREMENTS.md) |
| See what the product owner must decide | [OWNER-DECISIONS](OWNER-DECISIONS.md) |
| Work on a milestone | The milestone in [MASTER-ROADMAP §6](MASTER-ROADMAP.md), the architecture documents it cites, and its GO |

**For developers starting work on the code:**
1. Read the repository [README](../../README.md) for what is implemented, how to run the tests (`make test`, `make contracts-test`, `make supply-chain`) and the Phase 2 records index.
2. Read [CURRENT-STATE](CURRENT-STATE.md) to see which statuses are Internally verified and which are only designed.
3. Read [PLATFORM-ARCHITECTURE §2.1](PLATFORM-ARCHITECTURE.md) for how existing modules map to platform modules.
4. Do not start implementation without a GO for a specific milestone. Every milestone needs one, and this package authorizes none.
5. Keep the invariants: existing contract profiles 1 to 5, rule profiles 1 to 4 and migrations 0001 to 0010 stay byte-identical; D12 stays locked; synthetic data only until a GO says otherwise.
6. Keep this package current: a milestone is complete only when its documents are updated, and every implementation PR names its milestone, features, requirements, evidence and limitations ([Keeping this package current](#documentation-lifecycle)).

## What this package is

It is the permanent, product-level blueprint for Cloud Autopsy. It covers the long-term vision of a provider-agnostic cloud infrastructure intelligence and operations platform, and the route from today's single-cluster Kubernetes investigation engine to that platform.

It has three layers:
- **Where we are:** a verified inventory of what exists, with an explicit status for each capability.
- **Where we are going:** the vision, target architecture and product requirements.
- **How we get there:** milestones, features, releases, decisions, risks and validation.

## Documents

| Document | Purpose | Single source of truth for |
|---|---|---|
| [PRODUCT-SUMMARY.md](PRODUCT-SUMMARY.md) | One-page summary of the package | Nothing (summary only; links to the sources) |
| [PRODUCT-VISION.md](PRODUCT-VISION.md) | Vision, full long-term scope, principles, users, scope boundaries | Product principles and full scope |
| [CURRENT-STATE.md](CURRENT-STATE.md) | Verified inventory of the baseline | Status of existing capabilities and obligations |
| [MASTER-ROADMAP.md](MASTER-ROADMAP.md) | Releases and milestones | Milestone IDs, release scopes, sequencing |
| [FEATURE-CATALOG.md](FEATURE-CATALOG.md) | Every planned capability | Feature IDs, status and milestone assignment |
| [PRODUCT-REQUIREMENTS.md](PRODUCT-REQUIREMENTS.md) | Product requirements, engineering-enabler requirements, governance obligations | `CA-PRQ` and `CA-OBL` IDs and their trace to the SRS and existing records |
| [TRACEABILITY.md](TRACEABILITY.md) | Forward and reverse traceability; acceptance criteria; verification; dependencies; gaps | Feature traces, acceptance criteria, verification methods, feature dependencies |
| [OWNER-DECISIONS.md](OWNER-DECISIONS.md) | Checklist of decisions for the product owner | `CA-OD` proposed owner decisions |
| [PLATFORM-ARCHITECTURE.md](PLATFORM-ARCHITECTURE.md) | Logical and deployment architecture | Components, planes, data flows, deployment modes |
| [UNIVERSAL-RESOURCE-MODEL.md](UNIVERSAL-RESOURCE-MODEL.md) | Provider-neutral resource, relationship and history model | Resource identity and schema evolution |
| [PROVIDER-INTEGRATION-ARCHITECTURE.md](PROVIDER-INTEGRATION-ARCHITECTURE.md) | Adapter SDK, acquisition, credentials | Adapter contract |
| [PROVIDER-COVERAGE.md](PROVIDER-COVERAGE.md) | Provider and resource coverage matrix; Kubernetes coverage by version | Coverage levels C1 to C7 and coverage status |
| [INTELLIGENCE-ARCHITECTURE.md](INTELLIGENCE-ARCHITECTURE.md) | Deterministic investigation, AI, prediction, recommendations | AI authority rules |
| [SECURITY-ARCHITECTURE.md](SECURITY-ARCHITECTURE.md) | Trust boundaries, identity, data protection; posture management | Product trust boundaries `PTB-*` |
| [FINOPS-ARCHITECTURE.md](FINOPS-ARCHITECTURE.md) | Cost attribution, optimization, waste | FinOps data model |
| [REMEDIATION-ARCHITECTURE.md](REMEDIATION-ARCHITECTURE.md) | Separated write authority, approval, execution | Remediation authority rules |
| [REPORTING-ARCHITECTURE.md](REPORTING-ARCHITECTURE.md) | Reporting subsystem | Report integrity and formats |
| [ENTERPRISE-ARCHITECTURE.md](ENTERPRISE-ARCHITECTURE.md) | Tenancy, identity, deployment, operations, commercial plumbing | Tenancy model |
| [VALIDATION-STRATEGY.md](VALIDATION-STRATEGY.md) | How claims are earned | Claim policy; validation layers V1 to V7 |
| [COMMERCIAL-ROADMAP.md](COMMERCIAL-ROADMAP.md) | Packaging, pricing hypotheses, go-to-market sequence | Commercial gates |
| [RISK-REGISTER.md](RISK-REGISTER.md) | Product and platform risks; open questions | `CA-PRISK` and `CA-OQ` IDs |
| [DECISION-REGISTER.md](DECISION-REGISTER.md) | Proposed architecture decisions with alternatives | `CA-PAD` decision IDs |

### Why the suggested structure was kept, and how overlap is controlled

All twenty suggested documents are kept. Each one has a different primary reviewer: product, architecture, security, FinOps, evaluation or commercial. Merging them would make independent review harder. Revision 2 adds three: PRODUCT-SUMMARY (a summary), TRACEABILITY (generated traceability report) and OWNER-DECISIONS (decision checklist).

Overlap is controlled by **single-sourcing** instead:
- Statuses live only in CURRENT-STATE (for what exists) and FEATURE-CATALOG (for what is planned). Coverage statuses live only in PROVIDER-COVERAGE.
- Feature traces, acceptance criteria and dependencies live only in TRACEABILITY.
- Architecture decisions live only in DECISION-REGISTER; owner-level decisions only in OWNER-DECISIONS.
- Risks and open questions live only in RISK-REGISTER.
- Milestones and release scopes live only in MASTER-ROADMAP.

Architecture documents cite these IDs rather than restating them. The one deliberate combination is in SECURITY-ARCHITECTURE: the security of the platform itself and security posture management as a product capability are in the same file. They share the same controls vocabulary and review owner. Each has its own section.

## Identifier scheme

New identifiers use prefixes that do not collide with existing ones. The governance inventory found several reused short IDs (D1–D11 in CA-P2-001 versus D1–D14 in the CA-P2-007c protocol; F1–F16 data flows versus F1–F12 kit findings; B1 the family versus B1–B16 the R2 tests). This package therefore always qualifies short IDs, for example "007c/D9" (trusted database provisioning) versus "CA-P2-001/D9" (build provenance).

| Prefix | Meaning | Defined in |
|---|---|---|
| `CA-REL-0` … `CA-REL-8` | Release scopes (revision 2 renumbered CA-REL-3 onwards; see [MASTER-ROADMAP §9](MASTER-ROADMAP.md#revision-2-changes)) | MASTER-ROADMAP |
| `CA-MS-00` … `CA-MS-33` | Milestones | MASTER-ROADMAP |
| `CA-FEAT-<AREA>-NNN` | Features | FEATURE-CATALOG |
| `CA-PRQ-<AREA>-NNN` | Product requirements | PRODUCT-REQUIREMENTS |
| `CA-PRQ-ENB-NNN` | Engineering-enabler requirements | PRODUCT-REQUIREMENTS |
| `CA-OBL-NNN` | Governance obligations restated from existing records | PRODUCT-REQUIREMENTS |
| `CA-PAD-NNN` | Proposed product architecture decisions | DECISION-REGISTER |
| `CA-OD-NNN` | Proposed owner decisions | OWNER-DECISIONS |
| `C1` … `C7` | Coverage levels (what the product does for a provider and category) | PROVIDER-COVERAGE |
| `V1` … `V7` | Validation layers (how a claim was checked) | VALIDATION-STRATEGY |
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

A status may carry the qualifier **pending integration** when the work exists only on an open pull request branch. It takes the unqualified status once on `main`, and a milestone is complete only after integration and owner acceptance ([Keeping this package current](#documentation-lifecycle)).

## How this package relates to existing documentation

| Existing documentation | Relationship |
|---|---|
| [Product charter](../product-charter.md) (Phase 1, Draft) | **Preserved, not superseded.** Its out-of-scope list (multi-cloud breadth, remediation, multi-tenancy, billing) conflicts with the new vision. [CA-PAD-001](DECISION-REGISTER.md) proposes a charter amendment. Until it is approved, the Phase 1 charter remains the governing scope for the current engine |
| [SRS](../srs.md) 0.4.0 and the [requirement matrix](../requirement-matrix.md) | **Preserved.** The 36 `CA-FR`, `CA-NFR` and `CA-SEC` requirements stay Draft and authoritative for the investigation engine. [PRODUCT-REQUIREMENTS](PRODUCT-REQUIREMENTS.md) adds product-level `CA-PRQ` requirements that trace to them and does not renumber them |
| [ADRs CA-DEC-001 to 008](../architecture/adr/README.md) | **All remain Proposed.** No ADR is accepted, superseded or edited by this package. Where a new decision would amend one, the `CA-PAD` record names the ADR and states that the amendment takes effect only through that ADR's own approval process |
| [Phase 1C architecture](../architecture/phase1c/README.md) | Preserved as the detailed design of the single-cluster investigation core. Its trust boundaries TB0–TB5 are mapped to the product boundaries `PTB-*` in [SECURITY-ARCHITECTURE](SECURITY-ARCHITECTURE.md) |
| [Threat model](../security/threat-model.md) and [risk register](../security/risk-register.md) | Preserved. Their `CA-THREAT` and `CA-RISK` IDs remain authoritative. Product-level risks are added as `CA-PRISK` and cross-referenced |
| [Phase 1D reviews](../reviews/phase1d/completion-checklist.md) and the [Phase 2 backlog](../reviews/phase1d/phase2-backlog.md) | Preserved. Gates D, I and E remain unpassed. CA-P2-008 to 012 stay as recorded and are referenced by the roadmap |
| [Phase 2 records](../phase2/integration.md), including the [CA-P2-007c protocol](../phase2/ca-p2-007/ca-p2-007c-protocol.md) | Preserved and authoritative for their scope. D12 stays locked; T1–T7 and S1–S2 unchanged; K1–K4, D1, 007c/D9 and S2 stay outstanding. The roadmap carries them as milestone [CA-MS-02](MASTER-ROADMAP.md), and as obligations CA-OBL-001 to 006. Candidate `7796c08` and its manifest are preserved |
| [Evidence lifecycle](../evidence-lifecycle.md) | Preserved as the Proposed engine retention contract; the enterprise retention model extends it |

The stale records found during the review (status headers, missing integration records, stale open issues) are listed in [CURRENT-STATE](CURRENT-STATE.md) and are **not** corrected in this package. Correcting them is milestone CA-MS-00, kept as a separate tracked milestone, so that this documentation-only change does not rewrite historical records. Retrospective integration PRs are not created without the owner's authorization.

## <a id="documentation-lifecycle"></a>Keeping this package current

This package is a living source of truth, not a one-time plan. Once integrated, it is kept current by every milestone and every implementation PR.

**A milestone is not complete until the same change, or a documentation PR merged with it, updates:**

| Document | Required update |
|---|---|
| [MASTER-ROADMAP](MASTER-ROADMAP.md) | The milestone's current status, any change to its scope, dependencies or acceptance criteria, and the dependency analysis if the graph changed |
| [FEATURE-CATALOG](FEATURE-CATALOG.md) | The status of each feature the milestone delivers, citing the commit or record that justifies it |
| [CURRENT-STATE](CURRENT-STATE.md) | What now exists, at which verification level, and what does not |
| [TRACEABILITY](TRACEABILITY.md) | Forward and reverse traces for any requirement, feature or acceptance criterion added or changed; requirement gaps resolved or added |
| [PROVIDER-COVERAGE](PROVIDER-COVERAGE.md) | When applicable: every coverage cell whose level, status or version condition changed |
| [DECISION-REGISTER](DECISION-REGISTER.md) and [RISK-REGISTER](RISK-REGISTER.md) | When applicable: decisions taken or amended, risks raised, re-rated or closed, open questions answered |

**Every implementation PR identifies, in its description:**

1. the milestone it belongs to (`CA-MS-NN`);
2. the feature IDs it implements or changes (`CA-FEAT-…`);
3. the applicable requirements and obligations (`CA-PRQ-…`, `CA-OBL-…`, engine `CA-FR`, `CA-NFR`, `CA-SEC`);
4. the verification evidence: tests, CI jobs, validation layers V1 to V7 reached, and links to records;
5. the remaining limitations: what is not verified, not covered, or deferred, and which requirement gaps remain.

A PR that cannot name these is either documentation-only, or not yet ready for review. These rules apply from the first implementation milestone after this package is integrated; they do not change any existing record (CA-PAD-021).

## <a id="traceability-results"></a>Consistency and traceability results

These checks were run on revision 2 of the package, and re-run after the closeout corrections, against the baseline `72dac11`. They are read-only checks of documents; only the first is part of CI.

| Check | Result |
|---|---|
| Repository documentation validator (`tools/validate_docs.py`, run by `offline-checks`): links, explicit anchors, table widths, end-of-file formatting across all Markdown | Pass |
| 23 documents present, each with a Proposed status | Pass |
| 160 features: each defined once; each assigned to at least one milestone; the milestone-to-feature assignment the same in the roadmap and the catalog in both directions; release in the catalog equal to the release of the feature's first milestone | Pass |
| 34 milestones: each records all 11 required fields | Pass |
| Milestone dependency graph: no cycles; no milestone in CA-REL-0 to 4 depends on a later release or a capability track | Pass |
| Unweighted longest dependency chains to CA-REL-4 ([MASTER-ROADMAP §5.1](MASTER-ROADMAP.md#dependency-analysis)) | 14 milestones; 4 equal-length chains, unchanged by the closeout. No milestone in CA-REL-0 to 3 depends on CA-MS-02; CA-MS-33 and CA-MS-19 (CA-REL-4) do |
| Feature dependencies: every dependency is delivered in the feature's milestone or in an upstream milestone | Pass (23 missing milestone dependencies were found during revision and fixed) |
| Forward traceability: every feature has at least one applicable requirement or obligation, or an explicit gap; every feature has an acceptance criterion and a verification method | Pass: 159 of 160 trace to an applicable requirement; 3 carry explicit gaps ([TRACEABILITY §4](TRACEABILITY.md#requirement-gaps)) |
| Reverse traceability: every product requirement, enabler requirement and governance obligation has an implementing feature, and the reverse table matches the forward traces | Pass |
| Every referenced `CA-PAD` (21), `CA-OD` (7), `CA-PRISK` (23), `CA-OQ` (13), `CA-MS` (34), `CA-REL` (9), `CA-FEAT` (160), `CA-PRQ` (111) and `CA-OBL` (14) ID is defined | Pass |
| Every referenced engine requirement exists in the SRS; every `CA-DEC` and `CA-RISK` reference is within the existing ranges; all 36 SRS requirements are referenced | Pass |
| No ambiguous revision-1 level labels remain; they are retired (coverage levels are now C1 to C7, validation layers V1 to V7) | Pass |
| 17 Mermaid diagrams rendered with Mermaid 11 in a browser and inspected | All parse and render. Seven unreadable or overly wide layouts were redrawn top-down or split, and the trust-boundary diagram was redrawn to show every permitted crossing |
| Wording review for approval or acceptance claims | Every match is a negation, a conditional, a description of a future process, or an administrator approving a destination |

**Known limitations of these checks:**
- The consistency checks verify identifiers, structure and dependencies, not whether each requirement or acceptance criterion is right. That needs the product owner's and the named reviewers' review.
- Diagrams were rendered with Mermaid 11 in the built-in browser. GitHub's renderer may lay them out slightly differently.
- Statuses in [CURRENT-STATE](CURRENT-STATE.md) rest on three read-only reviews plus spot checks of the code, not on a line-by-line audit. The Kubernetes version conditions in [PROVIDER-COVERAGE §2](PROVIDER-COVERAGE.md) were checked against the code and `deploy/kind/`.
- Feature acceptance criteria are summary criteria. Each milestone's GO refines them into test-level criteria.

## <a id="revision-history"></a>Revision history

| Revision | PR head | Change |
|---|---|---|
| 1 | `1dcaa93` | Initial package (20 documents) |
| 2 | `b2766a1` | Refinement GO: full vision preserved; release scopes reconciled (CA-REL-0 to 8); monitoring, incidents and deterministic recommendations brought into the MVP; complete traceability; reporting integrity and retention; layered tenant isolation; owner-decision checklist; coverage and validation levels separated; Kubernetes coverage by version; diagrams rendered and fixed; summary and start page |
| 2 (closeout) | `d1f79e4` | Closeout GO, consistency corrections only: CA-MS-02 stated as a parallel track that blocks CA-MS-33 and CA-REL-4 but not foundation or MVP work; critical-path wording replaced by an unweighted longest-dependency-chain analysis; CA-PRQ-ENT-002 rewritten as the minimum access control before first external access, with OIDC (CA-PRQ-ENT-012) and SAML/SCIM (CA-PRQ-ENT-013) split out; metering, invoicing and billing-provider integration separated; FIN-007, FIN-008 and COM-003 kept as gaps that block their milestones' GOs; sandbox spending controls beyond budgets (CA-PRISK-023); owner-decision recommendations CA-OD-001 to 007 prepared for explicit acceptance; documentation lifecycle rules |
| Integration | `6adfd94` | PR #54 integrated into `main` on 2026-12-09 by a normal merge commit (parents `72dac11` and `d1f79e4`) under the owner's controlled-integration GO, as the proposed product planning baseline. Tags `ca/pr-54-d1f79e4` and `ca/main-before-integration-72dac11`; backup bundle `cloud-autopsy-before-pr54-integration-20261209-141941.bundle` (SHA-256 `7ca9c635fb623751c9ef1cf48c8e4c9ab70913ed7531fc0e74f5bb441b1abf22`); PR run 48262184559 (8/8) and push run 48264742470 (both required jobs passed; six PR-only jobs skipped on push). Integration accepted no CA-OD, CA-PAD or CA-DEC decision and authorized no milestone |
| CA-MS-00 | `aa974a3` | Record reconciliation, integrated by PR #55 on 2026-12-09 (normal merge commit, parents `6adfd94` and `3f9216e`; tags `ca/pr-55-3f9216e` and `ca/main-before-integration-6adfd94`; backup bundle `cloud-autopsy-before-pr55-integration-20261209-150502.bundle`, SHA-256 `09084380cdfa263d22dda792b93e3402baf9253f98a914ee228810387843e3ca`; push run 48272337423). Accepted as completed by the product owner in the CA-MS-01 GO of 2026-12-09 ([CA-MS-00 record](../platform/ca-ms-00/README.md#completion)) |
| CA-MS-01 (preparation) | `1e61ee1` | Governance decision package prepared for owner disposition ([CA-MS-01 record](../platform/ca-ms-01/README.md)); CA-MS-00 completion recorded in MASTER-ROADMAP, FEATURE-CATALOG, CURRENT-STATE, TRACEABILITY and RISK-REGISTER |
| CA-MS-01 Stage 1 | `e98b59e` | Integrated by PR #56 on 2026-12-09 (merge commit `e98b59e`, parents `aa974a3` and `42f1805`; push run 48300795316) and Stage 1 accepted; Stage 2 specialist reviews outstanding. Owner dispositions of 2026-12-09 recorded ([record](../platform/ca-ms-01/dispositions.md)): CA-OD-001 to 008 approved; CA-PAD-001 to 021 dispositioned; D1 to D11 and CA-DEC-008 (partial) dispositioned; charter Amendment 1 appended; tiered dependency policy framework approved; D2 deferred; staged exception F-1 amends the CA-MS-03 prerequisite; repository actions approved but not executed. Updated: OWNER-DECISIONS, DECISION-REGISTER, MASTER-ROADMAP, FEATURE-CATALOG, CURRENT-STATE, TRACEABILITY, RISK-REGISTER, this index. CA-MS-01 not complete |
| CA-MS-03 | `b71e41c` | Universal platform core foundation, integrated by PR #57 on 2026-12-10 (normal merge commit, parents `e98b59e` and `328d9d1`; tags `ca/pr-57-328d9d1` and `ca/main-before-integration-e98b59e`; backup bundle `cloud-autopsy-before-pr57-integration-20261210-123744.bundle`, SHA-256 `f099ca06f61477bbffa398dd08dac567e77e2d27ba6d24cecf2fd98668dbeb07`; full manual run 48490422045 on the approved head, 8/8; push run 48493077246) and accepted as completed within the F-1 internal engineering scope; migration 0011 frozen; deferrals and S-03-01 to S-03-12 preserved. History: built under its own GO ([implementation record](../platform/ca-ms-03/implementation-record.md)): eight features implemented, partially implemented or internally verified, pending integration; CA-MS-01 Stage 1 wording reconciled to its integration. Pre-integration verification (2026-12-09): findings A to F reproduced, corrected and covered by regression tests ([record §9](../platform/ca-ms-03/implementation-record.md#verification)). Final scope (2026-12-09): process roles, real-process crash recovery, API and collector signals; owner scope dispositions recorded ([record §12](../platform/ca-ms-03/implementation-record.md#completion-matrix)); ready for integration review. Updated: MASTER-ROADMAP, FEATURE-CATALOG, CURRENT-STATE, TRACEABILITY, PROVIDER-COVERAGE, DECISION-REGISTER, RISK-REGISTER, this index. CA-MS-03 completed within F-1 (2026-12-10) |
| CA-MS-04 | `0f877e6` | **Integrated by PR #59 on 2026-12-13** (normal merge commit, parents `b1c6d64` and `321d124`; tags `ca/pr-59-321d124` and `ca/main-before-integration-b1c6d64`; backup bundle `cloud-autopsy-before-pr59-integration-20261213-202512.bundle`; push run 49124447462, 233 PostgreSQL tests; six PR-only jobs skipped on push) **and Tier 1 internal engineering completed** under the six owner dispositions; formal security acceptance outstanding; Tier 2 and Tier 3 not authorized ([record §20](../platform/ca-ms-04/implementation-record.md#integration)). History: engineering under the CA-MS-04 GO on PR #59 ([implementation record](../platform/ca-ms-04/implementation-record.md)); F-2 effective 2026-12-10. **2026-12-13: six exit dispositions approved with conditions ([record](../platform/ca-ms-04/owner-dispositions.md)); Tier 1 scope accepted in principle, subject to final controlled integration and post-integration verification; not completed; formal security acceptance outstanding; Tier 2 and Tier 3 not authorized.** Preparation (historical): governance amendment F-2 approved with amendments on 2026-12-10, not yet effective (effective after controlled integration and owner acceptance); AI-assisted review CA-AIR-001 recorded with all 25 original DeepSeek findings, with their original severities, and one additional finding reconciled (source stored and checksum-verified); proposed threat model, security architecture, work packages P0 to P12 and tool requests ([CA-MS-04 record](../platform/ca-ms-04/README.md)). Documentation only; CA-MS-04 not started. Updated: MASTER-ROADMAP, FEATURE-CATALOG, CURRENT-STATE, TRACEABILITY, RISK-REGISTER, DECISION-REGISTER, OWNER-DECISIONS, PROVIDER-COVERAGE, CA-MS-01 records, this index |
| CA-MS-05 | `72193a6` | **Integrated by PR #60 on 2026-12-15** (normal merge commit, parents `0f877e6` and `00223ca`; [integration record](../platform/ca-ms-05/README.md#integration)); G13 follow-up on a separate draft PR, G13 open ([G13 record](../platform/ca-ms-05/g13-shared-acquisition.md)). Pre-merge record: Kubernetes adapter generalization under the CA-MS-05 GO of 2026-12-14 (F-2 Tier 1, synthetic only), **pending integration; Tier 1 engineering accepted in principle (closeout GO 2026-12-14), subject to controlled integration**: ING-005 and ING-019 Internally verified within their approved scopes, ING-004 and ING-006 partially implemented (G13 assigned to a dedicated follow-up GO), with fixture, mock, PostgreSQL and (after the owner-approved G2 job) disposable kind v1.37.0 verification; review findings CA5-GPT-001 to 005 dispositioned; receiving gates G1 to G13 for what Tier 1 cannot complete ([CA-MS-05 record](../platform/ca-ms-05/README.md)). PSEC-001 and PSEC-005 classified Partially implemented by the owner. CA-MS-04 completion recorded; stale pending-integration wording reconciled by dated updates; FEATURE-CATALOG status counts recalculated from the rows. Updated: MASTER-ROADMAP, FEATURE-CATALOG, CURRENT-STATE, TRACEABILITY, PROVIDER-COVERAGE, PROVIDER-INTEGRATION-ARCHITECTURE, RISK-REGISTER, CA-MS-04 records, this index |
| CA-MS-06 (Stage 1) | `b9292b3` | **AWS Stage 1 integrated by PR #63 on 2026-12-17** (normal merge commit, parents `6d4b6fa` and `1aba498`; [integration record](../platform/ca-ms-06/integration-record.md)); Tier 1 internal synthetic engineering only; CA-MS-06 not complete |

## Review and approval

- Every decision in this package is Proposed until the product owner approves it explicitly and by ID, and every milestone is Planned or Proposed until then.
- Merging this documentation does not approve it, as for every earlier documentation package in this repository.
- Approval of a `CA-PAD` decision does not by itself authorize implementation. Each milestone needs its own GO.
- Security-relevant decisions also need the security reviewer that CA-DEC-008 requires, once that role is appointed.
