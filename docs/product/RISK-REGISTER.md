# Product risk register and open questions

**Status: PROPOSED.** All risks are **Open**, and ratings are preliminary. As in the [security risk register](../security/risk-register.md), no risk is accepted or downgraded by this document, and only the Risk Acceptance Authority named under CA-DEC-008 (not yet appointed) may accept one.

Existing risks CA-RISK-001 to 011 remain authoritative and Open. The product risks below are new, and cross-reference them where they extend them.

Ratings use L (likelihood) and I (impact): H (high), M (medium), L (low).

## 1. Product and platform risks

| ID | Risk | L | I | Related | Mitigation (planned) | Owner role | Milestones |
|---|---|---|---|---|---|---|---|
| CA-PRISK-001 | Customer infrastructure data is exposed through acquisition, storage, reports or support access | M | H | CA-RISK-005, CA-THREAT-I-001 | Minimization at source; sensitive-field registry; encryption; RBAC; break-glass audit; canary scans | Security reviewer | MS-04, MS-12, MS-18 |
| CA-PRISK-002 | Adapter read scopes are broader than necessary, or customers grant broad managed policies | M | H | CA-RISK-005 | Exhaustive operation allowlists; published least-privilege templates; permission tests; scope warnings in UI | Collector owner | MS-05, MS-06, MS-07 |
| CA-PRISK-003 | Cross-tenant data leakage | L | H | CA-THREAT-I-001 | RLS for every role; tenant from session only; isolation test suite; external penetration test | Architecture lead | MS-03, MS-18 |
| CA-PRISK-004 | Supply-chain compromise through provider SDKs, renderer binaries, model artifacts or agents | M | H | CA-SEC-011 | Tiered dependency policy; hash locks; advisory scanning; signed builds; process isolation | Security reviewer | MS-01, MS-04 |
| CA-PRISK-005 | Graph and history storage in PostgreSQL does not scale to large tenants | M | M | CA-DEC-007 | Bounded queries; partitioning; measured triggers for a graph store (CA-PAD-005) | Architecture lead | MS-08 |
| CA-PRISK-006 | Resource identity errors merge distinct resources or split one resource, corrupting history and causal joins | M | H | CA-THREAT-S-001 | Immutable native IDs; generation attribute; cited identity links only; ambiguity recorded | Architecture lead | MS-03, MS-08 |
| CA-PRISK-007 | Governance depends on one person: authorities not appointed, independent evaluation blocked, security acceptance pending | H | H | CA-RISK-010; CA-READY items | Appoint CA-DEC-008 authorities; external security reviewer; independent evaluator roles | Product owner | MS-01, MS-02 |
| CA-PRISK-008 | The product, documentation or sales material overclaims accuracy, coverage, security or compliance | M | H | CA-RISK-010 | Claim policy; coverage matrix as the single source; reviews before release | Product owner | All |
| CA-PRISK-009 | Platform refactoring regresses verified behaviour or replayability | M | M | CA-NFR-001 | Byte-identity checks for existing profiles; full existing CI; archived bundle replay | Architecture lead | MS-03, MS-05 |
| CA-PRISK-010 | Status records drift from the code, as found in this review | H | M | — | Single-sourced statuses; status changes cite commits; record reconciliation milestone | Product owner | MS-00 |
| CA-PRISK-011 | Licensing: product licence undecided; dependency, benchmark and workload-image licences unreviewed | M | H | CA-P2-001/D2, D7 | Decide licence; licence reviews before use; benchmark content licensing | Licensing reviewer | MS-01 |
| CA-PRISK-012 | Provider API changes, throttling or metered-API costs break or degrade acquisition | H | M | CA-RISK-011 | Versioned adapters; typed gaps; budgets; contract tests on recorded responses | Collector owner | MS-06, MS-07, MS-14, MS-23 |
| CA-PRISK-013 | Operational and commercial immaturity at launch: support, SLOs, DR, billing | M | H | — | Production-readiness gate; DR drills; staged releases | Product owner | MS-12, MS-19 |
| CA-PRISK-014 | Cost attribution or savings figures are wrong, damaging trust | M | M | — | Reconciliation tests; estimated versus realized labels; unallocated shown | FinOps owner | MS-16, MS-19 |
| CA-PRISK-015 | AI risks: prompt injection, hallucinated claims, data egress, model supply chain, model drift | H | H | CA-RISK-001, CA-RISK-002, CA-THREAT-E-001 | Authority rule; validators; gateway; egress default deny; adversarial corpora; versioned prompts and models | AI boundary owner | MS-17, MS-24, MS-25 |
| CA-PRISK-016 | Remediation causes harm: wrong action, approval bypass, runaway automation, stuck credentials | M | H | CA-THREAT-E-001 | Separate plane; digest-bound approvals; preconditions; short-lived credentials; emergency stop; red team | Security reviewer | MS-26, MS-27 |
| CA-PRISK-017 | Scope expansion dilutes the evidence-first wedge into a generic AI operations product | H | M | CA-RISK-008 | Principles in PRODUCT-VISION; staged releases; MVP wedge (CA-PAD-019) | Product owner | All |
| CA-PRISK-018 | Incumbents ship similar capabilities faster | M | H | CA-RISK-009 | Differentiate on evidence integrity and separated authority; design-partner learning | Product owner | MS-13 |
| CA-PRISK-019 | Team capacity is far below the vision's scope | H | H | — | Staged releases; MVP limited; extend existing components; no premature infrastructure | Product owner | All |

## 2. Open questions for the product owner

| ID | Question | Why it matters | Needed by |
|---|---|---|---|
| CA-OQ-001 | What is the product's licence and distribution model (CA-P2-001/D2)? | Determines dependency licensing, deployment modes and commercial terms | CA-MS-01, before CA-REL-2 |
| CA-OQ-002 | Which second cloud joins AWS in the MVP: Azure (recommended) or GCP? | Adapter work order; design-partner fit | CA-MS-07 |
| CA-OQ-003 | Which pricing unit and billing provider? | Metering design; cost-to-serve | CA-MS-19 |
| CA-OQ-004 | Which initial residency regions (one US and one EU proposed)? | SaaS hosting design | CA-MS-18 |
| CA-OQ-005 | How many design partners, with what profile, and what success criteria? | Alpha scope and validation denominators | CA-MS-12 |
| CA-OQ-006 | May tenant data be used to train or tune models, and under what terms? | Prediction and AI roadmap; privacy | CA-MS-24 |
| CA-OQ-007 | Should alpha offer AU4-operated dedicated instances, or self-hosted only? | Operations load; data custody | CA-MS-12 |
| CA-OQ-008 | Can CIS Benchmark and framework content be licensed for inclusion? | Posture and compliance packs | CA-MS-19, CA-MS-22 |
| CA-OQ-009 | Who owns and funds the AU4 Labs sandbox cloud accounts, and under which GO are they created? | L3 validation for every cloud adapter | CA-MS-06 |
| CA-OQ-010 | Should the CA-P2-009 comparator adapters (K8sGPT, HolmesGPT) remain in scope? | Evaluation design | CA-MS-02 |
| CA-OQ-011 | PR #14's head is already an ancestor of `main` (through PR #52). Should PR #14 stay open, or be closed by an explicit owner decision? It must not be modified either way | Record clarity | CA-MS-00 |
| CA-OQ-012 | Should the CA-PAD decisions be promoted into ADR files individually as approved, or as a batch? | Governance workflow | CA-MS-01 |
| CA-OQ-013 | Is a hybrid Python core plus a compiled edge agent acceptable if agent resource budgets require it? | Language policy (CA-PAD-003) | CA-MS-05 |
