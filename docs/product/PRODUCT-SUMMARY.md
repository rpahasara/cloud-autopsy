# Cloud Autopsy product summary

**Status: PROPOSED.** A one-page summary of the product documentation package. Every statement here is single-sourced in the document it links to; if they differ, the linked document wins. Baseline: `main` at `72dac11`.

## What Cloud Autopsy is meant to become

A provider-agnostic enterprise infrastructure intelligence platform for AU4 Labs' customers. It continuously discovers and monitors infrastructure across clouds, clusters and data centres; explains what changed, what depends on what and why something failed, with cited and replayable evidence; covers security, cost and compliance; produces professional reports; and, under explicit human or policy authority, carries out changes. The full scope is preserved in [PRODUCT-VISION](PRODUCT-VISION.md#full-scope) and is not reduced to any release. The owner accepted this direction in principle; individual decisions remain Proposed.

## What exists today

A deterministic, evidence-first incident investigation engine for **one Kubernetes namespace** on disposable kind clusters (Kubernetes v1.37.0), with synthetic data only. It has versioned evidence contracts, a read-only collector, a PostgreSQL store with verify-on-read, two causal mechanisms, and a loopback-only read API and dashboard. There is no AI, no cloud provider, no reporting export, no tenancy and no write path. Independent evaluation is blocked. Details: [CURRENT-STATE](CURRENT-STATE.md); Kubernetes coverage by version: [PROVIDER-COVERAGE §2](PROVIDER-COVERAGE.md).

## How it gets there

| Stage | Release | In one line |
|---|---|---|
| Engineering foundation | CA-REL-0 | Reconcile records, name authorities, build the platform skeleton without changing verified behaviour |
| Internal engineering MVP | CA-REL-1 | Kubernetes, AWS and Azure: continuous inventory, health and freshness, change alerts, incidents, change-centric RCA, deterministic recommendations, health dashboard, signed RCA reports including PDF |
| Private alpha | CA-REL-2 | 2 to 5 design partners, single-tenant, non-production |
| Paid pilot | CA-REL-3 | Paid, time-limited pilots with SSO and roles, single-tenant |
| Minimum commercial release | CA-REL-4 | Sellable, secure, single-tenant (self-hosted or AU4 Labs dedicated); no GCP, AI, FinOps or shared SaaS required |
| Optional capabilities | CA-REL-5 | GCP, observability, posture, FinOps, AI assistance, multi-tenant SaaS, scheduled reports, export-only remediation plans |
| Enterprise track | CA-REL-6 | SAML, SCIM, residency, customer keys, HA, silo, compliance, more providers |
| Advanced intelligence track | CA-REL-7 | Prediction, anomaly detection, cross-cloud causal chains, AI-generated recommendations |
| Governed remediation track | CA-REL-8 | Human-approved execution, then policy pre-authorized low-risk actions |

34 milestones and 160 features: [MASTER-ROADMAP](MASTER-ROADMAP.md), [FEATURE-CATALOG](FEATURE-CATALOG.md), [TRACEABILITY](TRACEABILITY.md).

## Rules that do not change

- **Evidence first.** No cause, health state, recommendation or report statement without cited evidence; gaps and abstentions are always shown.
- **AI is never authoritative.** Only deterministic rules over cited evidence decide; AI output is an untrusted proposal until validated, and no AI component ever holds cloud credentials or write authority.
- **Read and write are separate planes.** Nothing writes to customer infrastructure before CA-REL-8, and then only through the separate remediation plane, with approvals bound to the exact plan. Emergency stop and rollback have stated limits.
- **Honest claims.** Coverage only per provider, category, level and version; no accuracy claim without independent evaluation; no compliance or security attestation without an issued audit.
- **Evolve, don't rewrite.** Existing contracts, profiles and migrations stay byte-identical.

## What blocks progress

1. **Authorities.** CA-DEC-008 roles are not named, so no requirement, security or risk decision can be approved (CA-MS-01).
2. **Independent evaluation.** 007c/D1, 007c/D9 and S2 are unmet and D12 is locked. This blocks CA-MS-02 and CA-MS-33, and therefore the minimum commercial release ([CA-PRISK-021](RISK-REGISTER.md)). CA-MS-02 is a parallel track: it does not stop foundation or MVP work ([MASTER-ROADMAP §4](MASTER-ROADMAP.md#ca-ms-02-parallel)), and no gate is waived.
3. **Licence.** CA-P2-001/D2 is undecided; needed before any external user.
4. **Sandbox accounts.** No cloud account exists; each needs its own GO ([CA-OD-006](OWNER-DECISIONS.md)). Budgets and alerts alone cannot cap spending, so each activation also needs quotas, resource restrictions, cleanup and cost monitoring.
5. **Requirement gaps.** FIN-007, FIN-008 and COM-003 have no complete requirement yet. Each must be resolved before its implementing milestone (CA-MS-16, CA-MS-18) receives a GO ([TRACEABILITY §4](TRACEABILITY.md#requirement-gaps)).

## What the owner is asked to decide

The checklist is [OWNER-DECISIONS](OWNER-DECISIONS.md): seven proposed owner decisions (provider order, licensing direction, no training on customer data, per-tenant AI route approval, single-tenant initial deployments, AU4 Labs sandbox accounts, PR #14 preserved), plus the 21 CA-PAD decisions, CA-DEC-008, the roadmap itself, and the first GOs (CA-MS-00 and CA-MS-01, [MASTER-ROADMAP §4](MASTER-ROADMAP.md#recommended-first-milestones)).
