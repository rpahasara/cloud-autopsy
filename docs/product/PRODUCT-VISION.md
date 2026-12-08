# Product vision

**Status: PROPOSED.** This records the product owner's vision from the "Cloud Autopsy Universal Platform Architecture and Master Product Roadmap" GO of 2026-12-08. Adopting it as the product direction is [CA-PAD-001](DECISION-REGISTER.md), which is Proposed. Until it is approved, the Phase 1 [product charter](../product-charter.md) remains the governing scope for the existing engine.

## Vision statement

Cloud Autopsy will be an enterprise-grade, provider-agnostic platform for cloud infrastructure intelligence and operations. It will:
- continuously discover and understand infrastructure across AWS, Azure, Google Cloud, Oracle Cloud, Kubernetes, private cloud and on-premises environments;
- explain what changed, what depends on what, and why something failed, with every conclusion backed by cited, replayable evidence;
- recommend, and under explicit human or policy authority carry out, changes that improve reliability, security, compliance and cost.

The long-term coverage objective is every relevant category of cloud resource. **Coverage is claimed only per capability, per provider and per resource category, once that capability is implemented and verified.** The [coverage matrix](PROVIDER-COVERAGE.md) is the only place where coverage is stated.

## Problem

Engineering organizations run infrastructure across several clouds, clusters and data centres, each with its own APIs, identifiers, change logs, monitoring and cost data. When something breaks, gets more expensive or drifts out of compliance, people have to collect and line up fragmented evidence by hand before they can test a cause. Tools that generate a plausible AI narrative make this faster, but often without evidence, calibration or an audit trail. Tools that can change infrastructure often hold broad standing credentials that are hard to govern.

## Differentiation

The [differentiation review](../reviews/phase1d/differentiation.md) frames the wedge as evidence integrity rather than breadth. The platform keeps that wedge as it grows:
1. **Evidence first.** Every finding, root cause, recommendation and report statement cites evidence with provenance and timestamp uncertainty, and can be replayed.
2. **Deterministic authority.** Causal status is decided by versioned, deterministic rules. AI proposes, explains and ranks; it never confirms ([CA-PAD-010](DECISION-REGISTER.md)).
3. **Abstention is a feature.** When evidence is missing, conflicting or out of order, the product says so instead of guessing.
4. **Separated authority.** Monitoring and investigation are read-only. Write authority sits in a separately deployed, separately credentialed remediation plane, where each action is bound to an exact approved plan ([CA-PAD-011](DECISION-REGISTER.md)).
5. **Provider-neutral without losing native meaning.** A universal resource model keeps each provider's native semantics next to normalized ones ([UNIVERSAL-RESOURCE-MODEL](UNIVERSAL-RESOURCE-MODEL.md)).

## Users and buyers

These are hypotheses to validate. They are not market facts.

| Persona | Primary jobs | First release that serves them |
|---|---|---|
| Platform engineer or SRE (the charter's primary user) | Investigate incidents; understand changes and dependencies | CA-REL-1 |
| Cloud operations or infrastructure team | Inventory, change history, health across accounts | CA-REL-1 |
| Engineering manager or incident commander | RCA reports, executive summaries | CA-REL-1 (RCA report), CA-REL-4 (scheduled) |
| Security engineer | Misconfiguration and posture findings with evidence | CA-REL-3 |
| FinOps practitioner | Cost attribution, waste, savings | CA-REL-3 |
| Compliance or GRC lead | Control evidence, assessments | CA-REL-5 |
| CTO, VP Engineering, Head of Platform (buyer hypothesis) | Risk, reliability and cost posture | CA-REL-4 |
| Enterprise administrator | Tenancy, SSO, roles, residency | CA-REL-4 (basic), CA-REL-5 (full) |

## Capability pillars

| Pillar | Long-term capability | Detailed in |
|---|---|---|
| Integrate | Provider adapters, agentless and agent-based acquisition, event-driven and scheduled discovery | [PROVIDER-INTEGRATION-ARCHITECTURE](PROVIDER-INTEGRATION-ARCHITECTURE.md) |
| Understand | Unified inventory, dependency graph, change detection, historical state reconstruction | [UNIVERSAL-RESOURCE-MODEL](UNIVERSAL-RESOURCE-MODEL.md) |
| Investigate | Evidence-backed RCA within and across providers and services | [INTELLIGENCE-ARCHITECTURE](INTELLIGENCE-ARCHITECTURE.md) |
| Anticipate | Anomaly detection, predictive failure, capacity risk | [INTELLIGENCE-ARCHITECTURE](INTELLIGENCE-ARCHITECTURE.md) |
| Secure and govern | Posture, misconfiguration, compliance, policy | [SECURITY-ARCHITECTURE](SECURITY-ARCHITECTURE.md) |
| Optimize | Cost attribution, waste, savings, performance and reliability recommendations | [FINOPS-ARCHITECTURE](FINOPS-ARCHITECTURE.md) |
| Report | RCA, executive, health, security, cost, change-impact and risk reports in PDF and machine-readable formats | [REPORTING-ARCHITECTURE](REPORTING-ARCHITECTURE.md) |
| Act | Typed remediation plans; human-approved execution; policy-governed autonomy for pre-authorized actions | [REMEDIATION-ARCHITECTURE](REMEDIATION-ARCHITECTURE.md) |
| Operate as an enterprise product | Tenancy, SSO, RBAC, deployment options, residency, billing | [ENTERPRISE-ARCHITECTURE](ENTERPRISE-ARCHITECTURE.md) |

## Product principles

These principles bind every later design. Changing one needs an explicit product owner decision recorded in the [decision register](DECISION-REGISTER.md).

1. **No claim beyond evidence.** The product never states a cause, risk, saving or compliance result that its cited evidence does not support. Marketing and documentation follow the same rule (see the [claim policy](VALIDATION-STRATEGY.md)).
2. **AI is never authoritative.** A model output becomes a product assertion only after deterministic validation against evidence. A model never holds infrastructure credentials or execution authority.
3. **Read and write are separate planes.** Different deployments, identities, credentials, database roles and approvals.
4. **Least privilege by default.** Read scopes are declared, minimal and reviewable. Write scopes are short-lived and bound to one approved plan.
5. **Customer data stays under customer control.** Minimization, redaction, residency, retention and deletion are designed in. Nothing leaves an approved boundary by default (extends CA-DEC-004 and CA-DEC-005).
6. **Versioned, replayable everything.** Contracts, rules, catalogs, models, prompts, policies and report templates are versioned. Results are bound to the versions that produced them.
7. **Evolve, don't rewrite.** The existing contracts, evidence identity, deterministic engine, PostgreSQL store and verify-on-read discipline are the platform core. New technology is adopted only when a measured need justifies it ([DECISION-REGISTER](DECISION-REGISTER.md)).
8. **Useful early.** The first commercial release solves a bounded problem well. It does not wait for the ultimate vision ([MASTER-ROADMAP](MASTER-ROADMAP.md)).
9. **Honest coverage.** Every provider, resource category and capability has a visible status. "Universal" describes the objective, never the current product.

## Scope boundaries

**Long-term in scope:** everything in the capability pillars above.

**Permanently out of scope**, unless a later explicit product owner decision changes this:
- giving any AI model direct, unrestricted infrastructure credentials or arbitrary execution authority;
- executing any infrastructure change without either a human approval bound to that exact change or a pre-authorized policy that covers it;
- claiming independent accuracy, certification, compliance attestation or production readiness without the evidence the [validation strategy](VALIDATION-STRATEGY.md) requires;
- secretly collecting customer data beyond the declared acquisition scope.

**Out of scope for now:** anything not in a release scope in the [master roadmap](MASTER-ROADMAP.md).

## Relationship to the current product

Today Cloud Autopsy is a deterministic, evidence-first incident investigation engine for one Kubernetes namespace on disposable kind clusters, using synthetic data only, with two causal mechanisms, a loopback read-only API and dashboard, and no AI ([CURRENT-STATE](CURRENT-STATE.md)). That engine is the seed of the platform's intelligence plane and evidence core, not a prototype to discard.
