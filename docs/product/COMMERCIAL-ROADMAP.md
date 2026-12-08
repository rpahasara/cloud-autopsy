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

| Stage | Release | Customers | Commercial form | Entry criteria |
|---|---|---|---|---|
| Discovery | Ongoing, from CA-REL-0 | 15 discovery participants (charter gate) | Interviews; no product access | Interview guide; no customer data |
| Design partners | CA-REL-2 | 2 to 5 ([CA-OQ-005](RISK-REGISTER.md)) | Free or nominal-fee partnership agreement; non-production environments | CA-REL-2 gate; data handling agreement; product-validation gate progress |
| Paid pilots | CA-REL-3 | 3 to 10 | Time-limited paid pilot with success criteria | Charter product-validation gate passed; multi-tenant isolation verified or single-tenant deployment |
| General availability | CA-REL-4 | Self-serve and sales-assisted | Subscription | Production-readiness gate; commercial-readiness gate (charter: security, data handling, access, escalation and contract artifacts) |
| Enterprise | CA-REL-5 | Large and regulated organizations | Annual contracts; self-hosted or silo | Enterprise capabilities; security questionnaire readiness |

## 3. Packaging hypothesis

| Package | Includes | Release |
|---|---|---|
| **Investigate** (core) | Inventory, change history, dependency graph, RCA, RCA reports | CA-REL-4 |
| **Secure** (add-on) | Posture, misconfiguration findings, security reports; later compliance assessments | CA-REL-4 (posture), CA-REL-5 (compliance) |
| **Optimize** (add-on) | Cost attribution, waste, savings reports | CA-REL-4 |
| **Enterprise** (tier) | SAML, SCIM, custom roles, residency, customer-managed keys, self-hosted HA, silo, premium support | CA-REL-5 |
| **Assist** (add-on) | AI-assisted proposals and narratives, local models by default, approved external routes by opt-in | CA-REL-3 onwards |
| **Act** (add-on) | Governed remediation execution and autonomy | CA-REL-7 |

**Pricing unit hypothesis.** Managed resources, provider accounts or clusters under management, tiered ([CA-OQ-003](RISK-REGISTER.md)). Cost-to-serve must be measured in CA-REL-2 and CA-REL-3 before pricing is fixed: provider API calls, storage per resource-month, and AI tokens.

## 4. Commercial readiness checklist (before CA-REL-4)

- Product licence, terms of service, DPA, sub-processor list, privacy notice.
- Security overview, vulnerability disclosure policy, penetration test summary, SOC 2 Type I readiness. A report is claimed only once issued.
- Support model: severity definitions, response targets, escalation, status page.
- Billing and metering verified against meter records.
- Published evaluation summary with denominators and failure cases (L5), and a coverage matrix.
- Claim-policy review of the website, documentation and sales material ([VALIDATION-STRATEGY](VALIDATION-STRATEGY.md)).

## 5. Partnerships and marketplaces (later)

- Cloud marketplace listings (AWS Marketplace, Azure Marketplace, Google Cloud Marketplace) after CA-REL-4.
- Integration partnerships (ticketing, paging, chat) through the integration architecture.
- No partnership may require weakening the authority rules, for example giving a partner's AI direct credentials.
