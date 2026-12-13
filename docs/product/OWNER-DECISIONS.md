# Owner-decision checklist

**Status: CA-OD-001 to 008 APPROVED by the product owner on 2026-12-09 (CA-MS-01 Stage 1, reviewed package `1e61ee1`), integrated 2026-12-09 (PR #56, merge commit `e98b59e`, push run 48300795316); see the [CA-MS-01 Stage 1 dispositions](../platform/ca-ms-01/dispositions.md).** The text below was originally written as proposals and is kept as written: Each item is a recommendation prepared for the product owner's explicit acceptance, as requested in the PR #54 refinement and closeout GOs. The recommendation column states what AU4 Labs engineering recommends; it is **not** a record of approval. An item becomes a decision only when the product owner records it by ID (approved, amended or rejected), with the date, as in §1.1. Recording a decision here does not by itself authorize implementation, activate any account or AI provider, or change any repository setting, licence file or file outside `docs/product`.

Nothing in this package automatically accepts any of the 21 CA-PAD decisions or any existing CA-DEC decision. Each stays Proposed (or at its current recorded status) until the owner, and where required the authority named under CA-DEC-008, records a decision on it by ID.

## 1. Owner decisions recommended for acceptance

| ID | Decision recommended for explicit owner acceptance | Recommendation | Owner response |
|---|---|---|---|
| [CA-OD-001](#ca-od-001) | Approve AWS first, Azure second, GCP third | Approve | **Approved**, 2026-12-09 |
| [CA-OD-002](#ca-od-002) | Approve a proprietary commercial core as the preferred direction, subject to licensing and legal review | Approve, conditionally | **Approved (direction only; final licensing subject to qualified review)**, 2026-12-09 |
| [CA-OD-003](#ca-od-003) | Approve that no customer data is used for model training by default | Approve | **Approved**, 2026-12-09 |
| [CA-OD-004](#ca-od-004) | Approve tenant-specific authorization of each external AI route, in addition to platform security approval | Approve | **Approved**, 2026-12-09 |
| [CA-OD-005](#ca-od-005) | Approve self-hosted or dedicated single-tenant initial deployments | Approve | **Approved**, 2026-12-09 |
| [CA-OD-006](#ca-od-006) | Approve AU4 Labs-controlled sandbox accounts as the architectural direction, with separately authorized activation and practical spending controls | Approve | **Approved (direction and spending controls; activation by separate GO)**, 2026-12-09 |
| [CA-OD-007](#ca-od-007) | Approve preservation of PR #14 unchanged | Approve | **Approved**, 2026-12-09 |
| [CA-OD-008](#ca-od-008) | Adopt the master roadmap as the living product plan, with conditions (added in CA-MS-01 preparation) | Approve | **Approved**, 2026-12-09 |

Individual decision records with authority, conditions, blocked milestones and residual risk are in the [CA-MS-01 owner-decision records](../platform/ca-ms-01/owner-decisions.md) (prepared and integrated 2026-12-09, PR #56).

### 1.1 How a decision is recorded

1. The product owner states the decision explicitly, by ID, in writing (for example a PR comment or a GO), as approved, amended (with the amended text) or rejected.
2. A documentation change then records it here: the response box, the date, the owner's words or a link to them, and any amendment. Until then the box stays empty.
3. Documents that cite the decision ([DECISION-REGISTER](DECISION-REGISTER.md), [MASTER-ROADMAP](MASTER-ROADMAP.md), [RISK-REGISTER](RISK-REGISTER.md) open questions) are updated in the same change.
4. An approved decision does not start any milestone. Each milestone and each account or provider activation still needs its own GO.

### <a id="ca-od-001"></a>CA-OD-001 Provider order: AWS first, Azure second, GCP third

- **Proposal.** Build the AWS adapter first (CA-MS-06), Azure second (CA-MS-07), both in the internal engineering MVP. GCP third, as an optional capability (CA-MS-14, CA-REL-5) that does not block the minimum commercial release. Kubernetes stays the first adapter overall, because it extends verified code (CA-MS-05).
- **Why.** AWS has the largest share of likely design partners' estates (a hypothesis to test in discovery); Azure covers enterprises standardized on Microsoft; GCP adds breadth but is not needed to prove the multi-cloud wedge.
- **Affects.** CA-PAD-019, [CA-OQ-002](RISK-REGISTER.md), milestone dependencies (CA-MS-07 depends on CA-MS-06), [PROVIDER-COVERAGE](PROVIDER-COVERAGE.md) targets.
- **Does not authorize.** Any provider implementation, SDK dependency or cloud account.

### <a id="ca-od-002"></a>CA-OD-002 Licensing direction: proprietary commercial core

- **Proposal.** Prefer a proprietary commercial licence for the product core, distributed as a self-hosted licence and as AU4 Labs dedicated deployments. Whether any component (for example the offline report verifier or the adapter SDK) is published under an open licence is a separate later decision.
- **Conditions.** Subject to licence and legal review, and to the CA-P2-001/D2 decision process (CA-MS-01). The licensing reviewer required by CA-DEC-008 must be named first.
- **Affects.** CA-P2-001/D2, [CA-OQ-001](RISK-REGISTER.md), dependency licence policy (CA-PAD-003), CA-FEAT-FND-003, COM-001.
- **Does not authorize.** Any change to repository licence files or repository visibility. The repository is public; the SECURITY.md inconsistency was corrected in CA-MS-00 ([CURRENT-STATE §5](CURRENT-STATE.md)), and visibility stays as it is until the owner decides separately.

### <a id="ca-od-003"></a>CA-OD-003 No customer data for model training by default

- **Proposal.** Customer data (evidence, results, reports, prompts and responses) is never used to train, fine-tune or evaluate models, by AU4 Labs or by any model provider, unless the tenant has agreed in writing to a specific use. This applies to every model route, local or external, and to predictive models.
- **Affects.** CA-PRQ-AI-006, CA-FEAT-PRD-004, [CA-OQ-006](RISK-REGISTER.md), model-provider contract terms under CA-DEC-004.
- **Does not authorize.** Any model, route or provider.

### <a id="ca-od-004"></a>CA-OD-004 Tenant-specific authorization of external AI routes, in addition to platform security approval

- **Proposal.** No external model route is active for a tenant unless both hold: (1) a platform-level CA-DEC-004 data-egress and security approval for that route exists, and (2) that tenant's administrator has explicitly authorized it for that tenant. Neither approval substitutes for the other. Default for every tenant is local models only, or no AI. Approvals are per route and per tenant, recorded and audited, and respect residency.
- **Affects.** CA-PRQ-AI-004, CA-FEAT-AI-007, CA-OBL-014, gateway design ([INTELLIGENCE-ARCHITECTURE](INTELLIGENCE-ARCHITECTURE.md)).
- **Does not authorize.** Any AI provider or route. CA-DEC-004 remains Proposed.

### <a id="ca-od-005"></a>CA-OD-005 Single-tenant initial deployments

- **Proposal.** The private alpha, paid pilots and the minimum commercial release (CA-REL-2 to CA-REL-4) use single-tenant deployments only: self-hosted by the customer, or an AU4 Labs dedicated deployment in a separate cloud account per customer. Shared multi-tenant SaaS is an optional capability (CA-MS-18, CA-REL-5) with its own isolation gate.
- **Affects.** CA-PAD-014, CA-PAD-020, [CA-OQ-007](RISK-REGISTER.md), release gates in [MASTER-ROADMAP](MASTER-ROADMAP.md), [ENTERPRISE-ARCHITECTURE](ENTERPRISE-ARCHITECTURE.md).
- **Does not authorize.** Any deployment, hosting account or customer data collection.

### <a id="ca-od-006"></a>CA-OD-006 AU4 Labs-controlled provider sandbox accounts

- **Proposal.** As the architectural direction, validation layer V3 for each cloud adapter uses provider sandbox accounts owned and controlled by AU4 Labs, with synthetic workloads only, no customer data, no production credentials, and least-privilege identities for the adapter under test. Each account is created and activated only under its own separate GO, which names the account, its owner, its spending ceiling and its controls.
- **Spending controls.** Cloud budgets and budget alerts are notifications based on billing data that can lag; on their own they cannot guarantee a hard spending limit. Each account therefore uses layered, practical controls ([CA-PRQ-ENB-007](PRODUCT-REQUIREMENTS.md)): budgets and alerts; the provider quotas it supports, set low; organization or account policies restricting regions, services and resource sizes; mandatory tagging with scheduled automated cleanup of expired or untagged resources; teardown after each test run; daily cost monitoring by a named owner; and a documented manual shutdown procedure. The residual risk is tracked as [CA-PRISK-023](RISK-REGISTER.md).
- **Affects.** CA-PRQ-ENB-007, CA-FEAT-EVL-008, [CA-OQ-009](RISK-REGISTER.md), CA-PRISK-023, CA-MS-06, CA-MS-07, CA-MS-14.
- **Does not authorize.** Creating, funding or activating any cloud account, or any spending. Today none exists.

### <a id="ca-od-007"></a>CA-OD-007 PR #14 preserved and unchanged

- **Proposal.** PR #14 is not modified, rebased, force-pushed, or closed by any automated or documentation process. Its head (`890a03d`) is already an ancestor of `main` through PR #52. Whether it is eventually closed is a separate explicit owner action, not part of any milestone.
- **Affects.** [CA-OQ-011](RISK-REGISTER.md), CA-MS-00.
- **Does not authorize.** Any action on PR #14.

### <a id="ca-od-008"></a>CA-OD-008 Master roadmap adopted as the living product plan

- **Proposal.** Adopt [MASTER-ROADMAP](MASTER-ROADMAP.md) as the living product plan: release scopes, milestone order and dependency graph as a plan only. Each milestone still needs its own GO; adoption approves no CA-PAD or CA-DEC decision; changes go through documentation PRs under the [documentation lifecycle](README.md#documentation-lifecycle); CA-MS-02 stays a parallel track.
- **Affects.** Every milestone GO after CA-MS-01. Full record: [CA-MS-01 owner decisions](../platform/ca-ms-01/owner-decisions.md#ca-od-008).
- **Does not authorize.** Any milestone, account, provider or implementation.

## 2. Other decisions waiting for the owner

These already exist in the package or earlier records. They are listed so that the review has one checklist.

| Item | Decision needed | Where | Blocks |
|---|---|---|---|
| Universal direction | Approve, amend or reject [CA-PAD-001](DECISION-REGISTER.md#pad-001) formally, and the charter amendment it proposes. **Approved 2026-12-09: CA-PAD-001 option 2; charter Amendment 1 appended** | DECISION-REGISTER | Everything outside the Phase 1 charter |
| CA-PAD-002 to 021 | Approve, amend or reject each, by ID. **Dispositioned 2026-12-09 (approved, split or deferred) ([record](../platform/ca-ms-01/dispositions.md#architecture))** | DECISION-REGISTER | The milestones that cite them |
| CA-DEC-008 | Name the approval authorities (requirement, security, risk acceptance, licensing, independent evaluation). **Partial owner-role disposition 2026-12-09; independent roles unappointed; ADR stays Proposed** | [ADR CA-DEC-008](../architecture/adr/CA-DEC-008.md) | CA-MS-01; every security gate; S2 |
| CA-P2-001/D1 to D11 | Disposition each, including D2 (licence and distribution). **Dispositioned 2026-12-09; D2 deferred; specialist items pending ([record](../platform/ca-ms-01/dispositions.md#historical))** | [CA-P2-001 decisions](../phase2/ca-p2-001/decisions-required.md) | CA-MS-01, CA-MS-04 |
| 007c/D1, 007c/D9, S2 | Appoint roles, provision trusted PostgreSQL, obtain specialist acceptance | [CA-P2-007c protocol](../phase2/ca-p2-007/ca-p2-007c-protocol.md) | CA-MS-02, CA-MS-33, therefore CA-REL-4 |
| Roadmap | Approve, amend or reject the release scopes and milestone order in [MASTER-ROADMAP](MASTER-ROADMAP.md). **Approved 2026-12-09 as CA-OD-008** | MASTER-ROADMAP | Any milestone GO |
| First GOs | Decide whether to issue GOs for CA-MS-00 and CA-MS-01 ([MASTER-ROADMAP §4](MASTER-ROADMAP.md#recommended-first-milestones)). **CA-MS-00 completed; CA-MS-01 Stage 1 dispositioned** | MASTER-ROADMAP | All implementation |
| Retrospective records | Authorize, or not, integration records for PRs #50 to #53. **Authorized and recorded in CA-MS-00** | CA-MS-00 | Record reconciliation |
| F-2 staged assurance amendment | Approve, amend or reject F-2. **Approved with amendments 2026-12-10** (three-tier model; no human specialist appointment before internal synthetic engineering; four separate statuses; dependency use categories). **Effective** since controlled integration (PR #58, `b1c6d64`, push run 48548901705) and owner acceptance on 2026-12-10. X-EVAL approved as a restricted framework; TR-01 to TR-07 dispositioned by the CA-MS-04 GO, with each tool's exact version still needing its own disposition ([record](../platform/ca-ms-04/implementation-record.md#f2)) | [F-2](../platform/ca-ms-04/governance-amendment-f2.md) | Any CA-MS-04 start before F-2 is effective |
| CA-MS-04 exit dispositions | Dispose of the six criteria in [exit matrix §7](../platform/ca-ms-04/exit-matrix.md#dispositions). **Approved with conditions 2026-12-13** ([record](../platform/ca-ms-04/owner-dispositions.md)). Tier 1 scope accepted in principle, subject to final controlled integration; not completed; no High or Critical risk accepted | [Owner dispositions](../platform/ca-ms-04/owner-dispositions.md) | CA-REL-0 acceptance (AC-1); Tier 2 and Tier 3 (D-01, security acceptance); first release artifact (AC-2); external testing (X-1); non-synthetic data (classification) |
| Open questions | Answer [CA-OQ-001 to 013](RISK-REGISTER.md) | RISK-REGISTER | Named milestones |
| Requirement gaps | Approve requirements for FIN-007, FIN-008 (allocation method, budgets and chargeback) and COM-003 (billing provider and invoicing); not to be invented before then | [TRACEABILITY §4](TRACEABILITY.md#requirement-gaps) | The CA-MS-16 and CA-MS-18 GOs; not CA-REL-0 to 4 |

## 3. What stays unchanged whatever is decided here

- D12 stays locked; T1 to T7 and S1 to S2 are unchanged; CA-DEC-006 stays Proposed.
- Candidate `7796c08` and its manifest are preserved; all tags and archived evidence are preserved.
- No K1 to K4 requalification or independent evaluation is performed.
- No CI workflow, branch protection, repository visibility or licence file is changed by this package.
