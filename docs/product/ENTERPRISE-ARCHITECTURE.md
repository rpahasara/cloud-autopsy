# Enterprise architecture

**Status: PROPOSED** (decisions [CA-PAD-013](DECISION-REGISTER.md), [CA-PAD-014](DECISION-REGISTER.md), [CA-PAD-015](DECISION-REGISTER.md), [CA-PAD-020](DECISION-REGISTER.md)).

Today the product is single-tenant, has a loopback-only API with static per-run grants, has no user accounts, and has a database that accepts only data classified `synthetic` ([CURRENT-STATE](CURRENT-STATE.md)). Multi-tenancy, billing and production deployment are out of scope in the Phase 1 charter until CA-PAD-001 is approved.

## 1. Tenancy model

```mermaid
flowchart TB
  ORG[Organization: the customer, billing entity] --> T1[Tenant: isolation unit, region-pinned]
  ORG --> T2[Tenant]
  T1 --> ENV1[Environments: production, staging, development]
  ENV1 --> B1[Provider account bindings: AWS accounts, Azure subscriptions, GCP projects, clusters]
  T1 --> USERS[Users and groups via SSO]
```

- **Organization:** the commercial customer. It owns the contract, billing, SSO configuration and the set of tenants.
- **Tenant:** the isolation unit. Every row in the data plane carries `tenant_id`. It is region-pinned for residency, and has its own encryption keys.
- **Environment:** a grouping for policy, alert routing and reporting.
- **Binding:** a registered provider account. It defines the scope paths in `car:` identities and the credentials the broker may mint.

**Isolation (CA-PAD-013):**
- the pooled model, with row-level security for every runtime role;
- the tenant bound from the authenticated session;
- per-tenant envelope encryption;
- per-tenant fair scheduling and quotas;
- an automated cross-tenant access test suite in CI.

Silo deployments use the same code with one tenant.

## 2. Authentication, SSO, RBAC and administration

| Capability | Release | Design |
|---|---|---|
| Local administrator bootstrap with MFA | CA-REL-2 | Self-hosted and dedicated installs only |
| OIDC SSO (Microsoft Entra ID, Okta, Google Workspace, any OIDC provider) | CA-REL-3 | Tenant-scoped issuer configuration |
| Built-in roles: Viewer, Investigator, Analyst (posture, FinOps), Report Manager, Integration Admin, Tenant Admin, Approver (CA-REL-7) | CA-REL-3 | Role plus scope; separation of duties |
| API tokens and service accounts | CA-REL-3 | Hashed at rest (as today's grants), scoped, expiring, rotatable |
| SAML 2.0, SCIM 2.0 provisioning, group-to-role mapping | CA-REL-5 | Enterprise |
| Custom roles and attribute-based scopes | CA-REL-5 | Policy engine re-evaluation (CA-PAD-016) |
| Organization administration: tenants, bindings, data policies, AI routes opt-in, retention, audit export | CA-REL-4 basic, CA-REL-5 full | — |
| Support access (break-glass) | CA-REL-4 | Time-bound, customer-approved, fully audited |

## 3. Deployment options

| Option | Description | Release | Who operates | Data location |
|---|---|---|---|---|
| Single-node self-hosted | One VM, all read-plane roles, PostgreSQL | CA-REL-1 (internal), CA-REL-2 (design partners) | Customer, with AU4 Labs support | Customer |
| Dedicated managed | Same as single-node, operated by AU4 Labs in its own account per customer | CA-REL-2 | AU4 Labs | AU4 Labs region of the customer's choice |
| Hybrid SaaS | Multi-tenant control and data plane; customer-side edge collectors optional | CA-REL-3 (beta), CA-REL-4 (GA) | AU4 Labs | AU4 Labs region; collectors in customer |
| Enterprise self-hosted (HA) | Container images, Helm chart, HA PostgreSQL, offline install, customer KMS | CA-REL-5 | Customer | Customer |
| Silo SaaS | Dedicated database or deployment per tenant | CA-REL-5 | AU4 Labs | Chosen region |

All options run the same versioned artifacts. Feature availability differs only by configuration and licence.

## 4. API and integration architecture

- **Public API.** Versioned REST (`/v1`, extending today's `ca-api/0.1` route discipline), with an OpenAPI description, cursor pagination, idempotency keys on writes, per-token rate limits and an explicit deprecation policy. The read plane API exposes no infrastructure write operations.
- **Webhooks out.** Signed (HMAC), with retries and backoff, for incidents, findings, reports and plan state changes.
- **Inbound integrations.** Alert intake (Alertmanager, PagerDuty, Opsgenie, cloud alarms), CI/CD and GitOps deploy events, ticketing state.
- **Outbound integrations.** Slack, Microsoft Teams, email, Jira, ServiceNow, PagerDuty, SIEM export (audit log). Each requires tenant administrator configuration, and is recorded as an external destination (PTB-9).
- **Infrastructure as code.** A Terraform provider and a CLI for configuring bindings and policies (CA-REL-5).

## 5. Scalability, availability and disaster recovery

| Aspect | CA-REL-2 (single-tenant) | CA-REL-4 (SaaS GA) | CA-REL-5 (enterprise) |
|---|---|---|---|
| Availability target | Best effort, documented | 99.5% monthly for the API and UI (Proposed) | 99.9% for HA deployments (Proposed) |
| Database | Single PostgreSQL with daily backups | Managed PostgreSQL, multi-zone, point-in-time recovery | HA cluster, customer-operated or silo |
| RPO / RTO | 24 h / 24 h | 15 min / 4 h (Proposed) | Per contract |
| DR testing | Restore test before alpha | Quarterly restore and failover tests | Customer runbooks plus annual test |
| Scale reference | Budget set in CA-MS-03 | Budget set in CA-MS-19 | Per sizing guide |

These targets are proposals. Each is set from measurements in its milestone, as CA-DEC-007 already requires for engine budgets. None is a commitment until approved and contractually stated.

## 6. Data retention, deletion, privacy and residency

- **Retention classes** extend [CA-DEC-005](../architecture/adr/CA-DEC-005.md) (Proposed: 30 days payloads, 180 days minimized metadata, 7-day deletion deadline):
  - raw payloads;
  - minimized observations;
  - derived resource history;
  - results and findings;
  - reports;
  - audit logs;
  - AI interaction logs.

  Each has a default, tenant-configurable bounds and a legal-hold flag.
- **Deletion.** Tenant offboarding deletes all tenant data within a stated deadline, including backups by expiry, and issues a deletion certificate (a signed record of what was deleted and when). Replay of a deleted run reports "unavailable", never "corrupt" (CA-TEST-SEC-007).
- **Privacy.** A data inventory per field class; minimization at source; DPA template; sub-processor list; data subject requests for user account data. Infrastructure metadata can contain personal data (names in tags, user principals in audit events), so it is treated as potentially personal.
- **Residency.** Tenants are pinned to a region (initially one US and one EU region, [CA-OQ-004](RISK-REGISTER.md)). No cross-region processing, including AI routes, without opt-in.

## 7. Observability and operational SLOs for the platform

- Structured logs with no sensitive values; the access log never records tokens or identifiers, as today.
- Metrics: adapter success, throttling and latency per provider; queue depth; ingest rate; engine latency; report render time; API latency and error rate.
- Traces via OpenTelemetry within the platform.
- Proposed SLOs for CA-REL-4:
  - API availability;
  - p95 API latency;
  - inventory freshness (95% of in-scope resources observed within the scan interval);
  - investigation completion time (p95 within the CA-DEC-007-style budget for the window size).

## 8. Licensing, billing and commercial release architecture

- **Licence enforcement.** A signed licence file for self-hosted (entitlements: features, resource quotas, expiry; offline-verifiable), and a tenant entitlement record for SaaS. Enforcement fails safe: an expired licence keeps read access to existing data and reports, and stops new acquisition.
- **Metering.** Counts of billable units (for example managed resources, accounts or clusters) from inventory, with an auditable meter record per period.
- **Billing.** Integration with a billing provider for SaaS ([CA-OQ-003](RISK-REGISTER.md)). Invoices are reproducible from meter records.
- **Release engineering.** Semantic versioning of the product, plus the existing exact contract versions. Release channels: internal, alpha, beta, stable. Signed artifacts, SBOM per release, and release notes listing coverage changes from [PROVIDER-COVERAGE](PROVIDER-COVERAGE.md).
- **Prerequisite.** CA-P2-001/D2 (the product's licence and distribution model) must be decided before any external distribution.

## 9. Secure development lifecycle

See [SECURITY-ARCHITECTURE](SECURITY-ARCHITECTURE.md) §A6. Branch protection stays as configured in ruleset 27133931 until the product owner changes it. This package does not change CI or protection settings.
