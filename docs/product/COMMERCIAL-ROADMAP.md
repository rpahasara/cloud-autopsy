# Commercial roadmap

**Status: PROPOSED.** Commercial positioning, packaging and pricing below are **hypotheses to validate**, consistent with the [charter](../product-charter.md)'s treatment of users and buyers. No market claim is made. Commercial activity needs:
- the product owner's decisions on CA-P2-001/D2 (licence and distribution) and on the open questions in the [risk register](RISK-REGISTER.md);
- the charter's product-validation gate: at least 3 of 15 discovery participants request a pilot proposal and at least 1 signs a paid pilot. The gate is not passed.

## 1. Positioning hypothesis

**Problem:** time lost collecting and aligning evidence across clouds and clusters during incidents, changes, cost spikes and audits, and low trust in narrative-only AI tools.

**Wedge:** evidence-backed, replayable answers to "what changed, what depends on it, and did it cause this?", across Kubernetes and cloud providers, with honest abstention.

**Expansion:** the same evidence and resource graph powers posture, FinOps, reporting and, later, governed remediation.

**Competitive context.** The space includes:
- observability platforms with AI assistants;
- cloud security posture products;
- FinOps tools;
- AIOps and incident tools.

The differentiation hypothesis is evidence integrity and separated authority, not breadth (CA-RISK-009 "incumbents erase differentiation" remains open). Breadth is earned per verified capability ([PROVIDER-COVERAGE](PROVIDER-COVERAGE.md)).

## 2. Go-to-market sequence

The stages match the release scopes in [MASTER-ROADMAP §2.1](MASTER-ROADMAP.md). The minimum commercially sellable product (CA-REL-4) runs single-tenant, self-hosted or AU4 Labs dedicated, on Kubernetes, AWS and Azure. It does not need GCP, AI, FinOps or shared multi-tenant SaaS.

| Stage | Release | Customers | Commercial form | Deployment | Entry criteria |
|---|---|---|---|---|---|
| Discovery | Ongoing, from CA-REL-0 | 15 discovery participants (charter gate) | Interviews; no product access | None | Interview guide; no customer data |
| Internal engineering MVP | CA-REL-1 | None (AU4 Labs only) | None; demos on AU4 Labs sandbox environments | AU4 Labs single node | CA-REL-1 gate |
| Private alpha (design partners) | CA-REL-2 | 2 to 5 ([CA-OQ-005](RISK-REGISTER.md)) | Free or nominal-fee partnership agreement; non-production environments | Single-tenant: self-hosted or AU4 Labs dedicated | CA-REL-2 gate; data handling agreement; decided licence (CA-P2-001/D2) |
| Paid pilot | CA-REL-3 | Pilot customers from discovery and alpha | Time-limited paid pilot with success criteria agreed before start | Single-tenant: self-hosted or AU4 Labs dedicated | Charter product-validation gate passed (3 of 15 request a pilot proposal; 1 signs a paid pilot); pilot agreement; OIDC and RBAC |
| Minimum commercial release | CA-REL-4 | Paying customers, sales-assisted | Subscription licence | Single-tenant: self-hosted or AU4 Labs dedicated | Production-readiness gate; charter commercial-readiness gate (security, data handling, access, escalation and contract artifacts); V5 evaluation (CA-MS-33, currently blocked) |
| Optional capabilities | CA-REL-5 | Paying customers, by add-on | Add-ons | As CA-REL-4; multi-tenant SaaS when its gate passes | Each capability's own gate |
| Enterprise | CA-REL-6 | Large and regulated organizations | Annual contracts | HA self-hosted or silo | Enterprise capabilities; security questionnaire readiness |

## 3. Packaging hypothesis

| Package | Includes | Release | Required for CA-REL-4 |
|---|---|---|---|
| **Investigate and Monitor** (core) | Inventory, change history, dependency graph, health monitoring, freshness, change alerts, incident lifecycle, change-centric RCA, deterministic recommendations, health dashboard, signed on-demand RCA, health and change-impact reports (HTML, PDF, Markdown, JSON) | CA-REL-1 built; sold from CA-REL-4 | Yes |
| **Multi-cloud+** (add-on) | GCP and observability adapters | CA-REL-5 | No |
| **Secure** (add-on) | Posture, misconfiguration findings, benchmarks, security reports; later compliance assessments | CA-REL-5 (posture), CA-REL-6 (compliance) | No |
| **Optimize** (add-on) | Cost attribution, waste, rightsizing, savings reports | CA-REL-5 | No |
| **Assist** (add-on) | AI-assisted narratives and proposals; local models by default; external routes only with CA-DEC-004 approval and tenant opt-in ([CA-OD-004](OWNER-DECISIONS.md)) | CA-REL-5 onwards | No |
| **Report+** (add-on) | Scheduled reports, branding, external delivery, CSV and XLSX, integrations | CA-REL-5 | No |
| **Plan** (add-on) | Typed remediation plans, export only | CA-REL-5 | No |
| **Cloud** (deployment option) | Multi-tenant hybrid SaaS | CA-REL-5 | No |
| **Enterprise** (tier) | SAML, SCIM, custom roles, residency, customer-managed keys, HA self-hosted, silo, premium support | CA-REL-6 | No |
| **Act** (add-on) | Governed remediation execution and autonomy | CA-REL-8 | No |

**Pricing unit hypothesis.** Managed resources, provider accounts or clusters under management, tiered ([CA-OQ-003](RISK-REGISTER.md)). Cost-to-serve must be measured in CA-REL-2 and CA-REL-3 before pricing is fixed: provider API calls, storage per resource-month, and (later) AI tokens.

**Licensing direction.** Proposed owner decision [CA-OD-002](OWNER-DECISIONS.md): a proprietary commercial core, subject to licence and legal review. No licence file or repository setting is changed by this package.

## 4. Commercial readiness checklist (before CA-REL-4)

Nothing on this list is relaxed by making GCP, AI, FinOps or SaaS optional:
- Product licence decided (CA-P2-001/D2), terms of service, DPA, sub-processor list, privacy notice.
- Security overview, vulnerability disclosure policy, penetration test summary, SOC 2 Type I readiness. A report is claimed only once issued.
- Support model: severity definitions, response targets, escalation, status page for dedicated deployments.
- Licence enforcement and commercial metering verified against meter records. Invoices are issued manually or with an external accounting system and are reproducible from meter records; automated billing-provider integration is not required ([ENTERPRISE-ARCHITECTURE §8](ENTERPRISE-ARCHITECTURE.md)).
- Report retention, revocation and deletion working; tenant deletion with a signed record.
- Published evaluation summary with denominators and failure cases (V5, CA-MS-33), and a coverage matrix stating levels, statuses and version conditions.
- Claim-policy review of the website, documentation and sales material ([VALIDATION-STRATEGY](VALIDATION-STRATEGY.md)).

## 5. Partnerships and marketplaces (later)

- Cloud marketplace listings (AWS Marketplace, Azure Marketplace; Google Cloud Marketplace once GCP ships) after CA-REL-4.
- Integration partnerships (ticketing, paging, chat) through the integration architecture.
- No partnership may require weakening the authority rules, for example giving a partner's AI direct credentials.
