# Owner-decision checklist

**Status: PROPOSED. No decision on this page has been taken.** Each item is a recommendation recorded for the product owner's explicit review, as requested in the PR #54 refinement GO. An item becomes a decision only when the product owner records it by ID (approved, amended or rejected), with the date. Recording a decision here does not by itself authorize implementation, activate any account, or change any repository setting or file outside `docs/product`.

## 1. Proposed owner decisions

| ID | Proposed decision | Owner response |
|---|---|---|
| [CA-OD-001](#ca-od-001) | AWS first, Azure second, GCP third | ☐ Approve ☐ Amend ☐ Reject |
| [CA-OD-002](#ca-od-002) | Proprietary commercial core as the preferred licensing direction, subject to licence and legal review | ☐ Approve ☐ Amend ☐ Reject |
| [CA-OD-003](#ca-od-003) | No customer data used for model training by default | ☐ Approve ☐ Amend ☐ Reject |
| [CA-OD-004](#ca-od-004) | Tenant-specific explicit approval for external AI routes | ☐ Approve ☐ Amend ☐ Reject |
| [CA-OD-005](#ca-od-005) | Self-hosted or dedicated single-tenant initial deployments | ☐ Approve ☐ Amend ☐ Reject |
| [CA-OD-006](#ca-od-006) | Provider sandbox accounts controlled by AU4 Labs with strict budgets, separately authorized | ☐ Approve ☐ Amend ☐ Reject |
| [CA-OD-007](#ca-od-007) | PR #14 remains preserved and unchanged | ☐ Approve ☐ Amend ☐ Reject |

### <a id="ca-od-001"></a>CA-OD-001 Provider order: AWS first, Azure second, GCP third

- **Proposal.** Build the AWS adapter first (CA-MS-06), Azure second (CA-MS-07), both in the internal engineering MVP. GCP third, as an optional capability (CA-MS-14, CA-REL-5) that does not block the minimum commercial release. Kubernetes stays the first adapter overall, because it extends verified code (CA-MS-05).
- **Why.** AWS has the largest share of likely design partners' estates (a hypothesis to test in discovery); Azure covers enterprises standardized on Microsoft; GCP adds breadth but is not needed to prove the multi-cloud wedge.
- **Affects.** CA-PAD-019, [CA-OQ-002](RISK-REGISTER.md), milestone dependencies (CA-MS-07 depends on CA-MS-06), [PROVIDER-COVERAGE](PROVIDER-COVERAGE.md) targets.
- **Does not authorize.** Any provider implementation, SDK dependency or cloud account.

### <a id="ca-od-002"></a>CA-OD-002 Licensing direction: proprietary commercial core

- **Proposal.** Prefer a proprietary commercial licence for the product core, distributed as a self-hosted licence and as AU4 Labs dedicated deployments. Whether any component (for example the offline report verifier or the adapter SDK) is published under an open licence is a separate later decision.
- **Conditions.** Subject to licence and legal review, and to the CA-P2-001/D2 decision process (CA-MS-01). The licensing reviewer required by CA-DEC-008 must be named first.
- **Affects.** CA-P2-001/D2, [CA-OQ-001](RISK-REGISTER.md), dependency licence policy (CA-PAD-003), CA-FEAT-FND-003, COM-001.
- **Does not authorize.** Any change to repository licence files or repository visibility. The repository is currently public and SECURITY.md says private ([CURRENT-STATE §5](CURRENT-STATE.md)); that inconsistency is a CA-MS-00 item, and visibility stays as it is until the owner decides separately.

### <a id="ca-od-003"></a>CA-OD-003 No customer data for model training by default

- **Proposal.** Customer data (evidence, results, reports, prompts and responses) is never used to train, fine-tune or evaluate models, by AU4 Labs or by any model provider, unless the tenant has agreed in writing to a specific use. This applies to every model route, local or external, and to predictive models.
- **Affects.** CA-PRQ-AI-006, CA-FEAT-PRD-004, [CA-OQ-006](RISK-REGISTER.md), model-provider contract terms under CA-DEC-004.
- **Does not authorize.** Any model, route or provider.

### <a id="ca-od-004"></a>CA-OD-004 Tenant-specific explicit approval for external AI routes

- **Proposal.** No external model route is active for a tenant unless both hold: (1) a CA-DEC-004 data-egress and security approval for that route exists, and (2) that tenant's administrator has explicitly enabled it. Default for every tenant is local models only, or no AI. Approvals are per route and per tenant, recorded and audited, and respect residency.
- **Affects.** CA-PRQ-AI-004, CA-FEAT-AI-007, CA-OBL-014, gateway design ([INTELLIGENCE-ARCHITECTURE](INTELLIGENCE-ARCHITECTURE.md)).
- **Does not authorize.** Any AI provider or route. CA-DEC-004 remains Proposed.

### <a id="ca-od-005"></a>CA-OD-005 Single-tenant initial deployments

- **Proposal.** The private alpha, paid pilots and the minimum commercial release (CA-REL-2 to CA-REL-4) use single-tenant deployments only: self-hosted by the customer, or an AU4 Labs dedicated deployment in a separate cloud account per customer. Shared multi-tenant SaaS is an optional capability (CA-MS-18, CA-REL-5) with its own isolation gate.
- **Affects.** CA-PAD-014, CA-PAD-020, [CA-OQ-007](RISK-REGISTER.md), release gates in [MASTER-ROADMAP](MASTER-ROADMAP.md), [ENTERPRISE-ARCHITECTURE](ENTERPRISE-ARCHITECTURE.md).
- **Does not authorize.** Any deployment, hosting account or customer data collection.

### <a id="ca-od-006"></a>CA-OD-006 AU4 Labs-controlled provider sandbox accounts

- **Proposal.** Validation layer V3 for each cloud adapter uses provider sandbox accounts owned and controlled by AU4 Labs, with: hard budget limits and alerts; synthetic workloads only; no customer data; no production credentials; least-privilege identities for the adapter under test; teardown after each test run where practical. Each account is created and activated only under its own separate GO.
- **Affects.** CA-PRQ-ENB-007, CA-FEAT-EVL-008, [CA-OQ-009](RISK-REGISTER.md), CA-MS-06, CA-MS-07, CA-MS-14.
- **Does not authorize.** Creating, funding or activating any cloud account. Today none exists.

### <a id="ca-od-007"></a>CA-OD-007 PR #14 preserved and unchanged

- **Proposal.** PR #14 is not modified, rebased, force-pushed, or closed by any automated or documentation process. Its head (`890a03d`) is already an ancestor of `main` through PR #52. Whether it is eventually closed is a separate explicit owner action, not part of any milestone.
- **Affects.** [CA-OQ-011](RISK-REGISTER.md), CA-MS-00.
- **Does not authorize.** Any action on PR #14.

## 2. Other decisions waiting for the owner

These already exist in the package or earlier records. They are listed so that the review has one checklist.

| Item | Decision needed | Where | Blocks |
|---|---|---|---|
| Universal direction | Approve, amend or reject [CA-PAD-001](DECISION-REGISTER.md#pad-001) formally, and the charter amendment it proposes | DECISION-REGISTER | Everything outside the Phase 1 charter |
| CA-PAD-002 to 021 | Approve, amend or reject each, by ID | DECISION-REGISTER | The milestones that cite them |
| CA-DEC-008 | Name the approval authorities (requirement, security, risk acceptance, licensing, independent evaluation) | [ADR CA-DEC-008](../architecture/adr/CA-DEC-008.md) | CA-MS-01; every security gate; S2 |
| CA-P2-001/D1 to D11 | Disposition each, including D2 (licence and distribution) | [CA-P2-001 decisions](../phase2/ca-p2-001/decisions-required.md) | CA-MS-01, CA-MS-04 |
| 007c/D1, 007c/D9, S2 | Appoint roles, provision trusted PostgreSQL, obtain specialist acceptance | [CA-P2-007c protocol](../phase2/ca-p2-007/ca-p2-007c-protocol.md) | CA-MS-02, CA-MS-33, therefore CA-REL-4 |
| Roadmap | Approve, amend or reject the release scopes and milestone order in [MASTER-ROADMAP](MASTER-ROADMAP.md) | MASTER-ROADMAP | Any milestone GO |
| First GOs | Decide whether to issue GOs for CA-MS-00 and CA-MS-01 ([MASTER-ROADMAP §4](MASTER-ROADMAP.md#recommended-first-milestones)) | MASTER-ROADMAP | All implementation |
| Retrospective records | Authorize, or not, integration records for PRs #50 to #53 | CA-MS-00 | Record reconciliation |
| Open questions | Answer [CA-OQ-001 to 013](RISK-REGISTER.md) | RISK-REGISTER | Named milestones |

## 3. What stays unchanged whatever is decided here

- D12 stays locked; T1 to T7 and S1 to S2 are unchanged; CA-DEC-006 stays Proposed.
- Candidate `7796c08` and its manifest are preserved; all tags and archived evidence are preserved.
- No K1 to K4 requalification or independent evaluation is performed.
- No CI workflow, branch protection, repository visibility or licence file is changed by this package.
