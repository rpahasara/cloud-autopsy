# Product requirements

**Status: PROPOSED. Every requirement below is Draft**, using the same rule as the [SRS](../srs.md): only the named requirement authority may mark a requirement Approved, and that authority (CA-ROLE-006) is still unassigned.

These are **product-level** requirements for the platform. They do not replace or renumber the 36 engine requirements CA-FR-001 to 014, CA-NFR-001 to 010 and CA-SEC-001 to 012, which remain authoritative for the investigation engine. The "Trace" column names the existing engine requirements and decisions each product requirement extends; "—" means new platform scope with no Phase 1 counterpart, which the charter amendment (CA-PAD-001) would introduce.

This document defines three kinds of traceable obligation:
- **Product requirements** (`CA-PRQ-<AREA>-NNN`): what the product must do or guarantee.
- **Engineering-enabler requirements** (`CA-PRQ-ENB-NNN`): what the platform itself must provide so that product requirements can be met. They are requirements on the platform, not product features.
- **Governance obligations** (`CA-OBL-NNN`): obligations that already exist in recorded decisions, protocols and the charter. They are restated here only so that features can trace to them; the cited record remains authoritative.

**Priority:** Must, Should or Could. **Release** is the earliest release of any feature that implements the requirement ([TRACEABILITY](TRACEABILITY.md)). **Verification:** Test, Inspection, Analysis or Demonstration, as in the SRS. Validation layers V1 to V7 are defined in [VALIDATION-STRATEGY](VALIDATION-STRATEGY.md).

Each requirement "shall" hold; the word is omitted from the tables for brevity.

## Principles (apply to every release) (PRN)

| ID | Requirement | Priority | Release | Trace | Verification |
|---|---|---|---|---|---|
| CA-PRQ-PRN-001 | Every product assertion (cause, health state, finding, recommendation, report statement) cites evidence IDs that exist in the tenant's evidence store and are bound to the producing run or evaluation | Must | All | CA-FR-004, CA-FR-008, CA-NFR-002 | Test |
| CA-PRQ-PRN-002 | No AI model output sets or changes the status of a hypothesis, finding, health state, approval or outcome | Must | All | CA-FR-007, CA-SEC-002, CA-SEC-004, CA-SEC-012, CA-DEC-004 | Test |
| CA-PRQ-PRN-003 | Read-plane components hold no infrastructure write credentials; no AI component holds any cloud or cluster credential | Must | All | CA-FR-014, CA-SEC-001 | Test, Inspection |
| CA-PRQ-PRN-004 | Missing, conflicting or out-of-order evidence produces an explicit gap, unknown or abstention, never a silent omission, a healthy state or a positive conclusion | Must | All | CA-FR-005, CA-FR-009 | Test |
| CA-PRQ-PRN-005 | Every result pins the contract, rule, catalog, policy, template, renderer, model and prompt versions that produced it, and replay with the same pins reproduces it | Must | All | CA-FR-010, CA-NFR-001 | Test |
| CA-PRQ-PRN-006 | Product text states capabilities and coverage only as recorded in the coverage matrix and feature catalog | Must | All | CA-SEC-012 | Inspection |
| CA-PRQ-PRN-007 | Contract profiles 1 to 5, rule profiles 1 to 4 and migrations 0001 to 0010 remain byte-identical and replayable | Must | All | CA-NFR-001, CA-NFR-010 | Test |

## Acquisition (ACQ)

| ID | Requirement | Priority | Release | Trace | Verification |
|---|---|---|---|---|---|
| CA-PRQ-ACQ-001 | Each adapter declares an exhaustive allowlist of provider operations; the platform rejects observations outside the adapter's declared types and scope | Must | CA-REL-0 | CA-FR-001, CA-SEC-009 | Test |
| CA-PRQ-ACQ-002 | Acquisition credentials are short-lived, scoped to the job and issued only by the credential broker; no long-lived customer secret is stored in the core database | Must | CA-REL-1 | CA-SEC-005 | Test, Inspection |
| CA-PRQ-ACQ-003 | Adapters never call operations whose purpose is to return secret values, and minimize sensitive fields returned by permitted read operations before they leave the adapter sandbox | Must | CA-REL-1 | CA-SEC-001, CA-SEC-005, CA-NFR-004 | Test |
| CA-PRQ-ACQ-004 | Throttling, permission denial and API failure produce typed gaps for exactly the affected scope; resources in that scope become stale, never deleted | Must | CA-REL-1 | CA-FR-005, CA-NFR-009 | Test |
| CA-PRQ-ACQ-005 | Every adapter publishes a least-privilege permission template; automated tests prove its identity is denied writes and secret reads | Must | CA-REL-1 | CA-SEC-001 | Test |
| CA-PRQ-ACQ-006 | Agents and edge collectors connect outbound only, with enrolled mTLS identities and signed binaries | Must | CA-REL-1 | CA-SEC-001, CA-SEC-011 | Test, Inspection |
| CA-PRQ-ACQ-007 | Discovery supports scheduled full scans and event-driven updates with per-tenant fair scheduling and metered-API budgets | Should | CA-REL-1 | CA-NFR-009 | Test |
| CA-PRQ-ACQ-008 | Kubernetes, AWS and Azure MVP categories are discoverable at coverage levels C1 to C3 | Must | CA-REL-1 | — | Demonstration, Test |
| CA-PRQ-ACQ-009 | Additional providers (GCP, Oracle Cloud, private cloud, on-premises) are discoverable at C1 to C3 when their milestone ships | Should | CA-REL-5 | — | Demonstration, Test |
| CA-PRQ-ACQ-010 | Metrics, logs and traces are queried from customers' existing observability systems through bounded, allowlisted queries and stored only as derived, minimized evidence | Should | CA-REL-5 | CA-FR-001, CA-NFR-004, CA-DEC-001 | Test |
| CA-PRQ-ACQ-011 | Cost data is ingested from provider billing exports as provenance-bearing observations; late corrections arrive as new observations | Must | CA-REL-5 | CA-FR-002 | Test |

## Resource model (URM)

| ID | Requirement | Priority | Release | Trace | Verification |
|---|---|---|---|---|---|
| CA-PRQ-URM-001 | Every resource has a canonical identifier, stable across scans and unique within a tenant, assigned from the registry binding and never from payload claims | Must | CA-REL-0 | CA-FR-002 | Test |
| CA-PRQ-URM-002 | Re-creation under the same name is distinguished from continuity where provider evidence allows, and recorded as ambiguous where it does not | Must | CA-REL-1 | CA-FR-002 | Test |
| CA-PRQ-URM-003 | Inventory and relationships can be reconstructed as of any past time within retention, with uncertain boundaries reported | Must | CA-REL-1 | CA-FR-003 | Test |
| CA-PRQ-URM-004 | Relationships record their basis (declared, observed, inferred); inferred relationships never support a causal conclusion | Must | CA-REL-1 | CA-FR-004 | Test |
| CA-PRQ-URM-005 | Provider-native properties are preserved after minimization, with their native schema version | Must | CA-REL-0 | CA-NFR-004 | Inspection, Test |
| CA-PRQ-URM-006 | Graph queries are bounded and mark truncated results | Must | CA-REL-1 | CA-NFR-009 | Test |
| CA-PRQ-URM-007 | Inventory, relationships and history are searchable and navigable in the UI within the tenant's authorized scope | Should | CA-REL-1 | CA-FR-012 | Demonstration |

## Monitoring and alerting (MON)

| ID | Requirement | Priority | Release | Trace | Verification |
|---|---|---|---|---|---|
| CA-PRQ-MON-001 | Resource health states are derived deterministically from cited provider status evidence by versioned rules, with the states healthy, degraded, unhealthy and unknown | Must | CA-REL-1 | CA-FR-004, CA-FR-005 | Test |
| CA-PRQ-MON-002 | Every resource and scope shows when it was last observed and whether its coverage is complete, partial, stale or unknown; stale or unknown data is never displayed as healthy | Must | CA-REL-1 | CA-FR-005, CA-NFR-003 | Test |
| CA-PRQ-MON-003 | Significant-change alerts are produced by versioned, deterministic rules over change records, are deduplicated, and cite the change evidence | Must | CA-REL-1 | CA-FR-001, CA-FR-004 | Test |
| CA-PRQ-MON-004 | The health dashboard presents health, freshness, coverage, open alerts and open incidents by scope, using only verified data | Must | CA-REL-1 | CA-FR-012 | Demonstration, Test |

## Investigation and incidents (INV)

| ID | Requirement | Priority | Release | Trace | Verification |
|---|---|---|---|---|---|
| CA-PRQ-INV-001 | The engine supports change-induced incident mechanisms across Kubernetes, AWS and Azure, each with declared prerequisites and evidence kinds | Must | CA-REL-1 | CA-FR-004, CA-FR-006 | Test |
| CA-PRQ-INV-002 | Joins across scopes use only cited relationship edges with a declared or observed basis | Must | CA-REL-1 | CA-FR-004 | Test |
| CA-PRQ-INV-003 | Alerts from supported alerting systems open or attach to incidents with a proposed scope and window | Should | CA-REL-1 | CA-FR-001 | Test |
| CA-PRQ-INV-004 | Each abstention states what additional evidence would resolve it, where determinable | Should | CA-REL-1 | CA-FR-009 | Test |
| CA-PRQ-INV-005 | A confidence score is displayed only when calibrated on an evaluated corpus, and never on an abstention | Must | CA-REL-4 | CA-FR-009, CA-NFR-007 | Analysis |
| CA-PRQ-INV-006 | Incidents have an audited lifecycle (open, acknowledged, investigating, mitigated, resolved, closed) with linked alerts, investigations, reports and recommendations | Must | CA-REL-1 | CA-SEC-008 | Test |
| CA-PRQ-INV-007 | Causal chains may span providers only when every hop is a cited edge with ordering proof; an unknown hop leaves the chain unresolved | Should | CA-REL-7 | CA-FR-004, CA-FR-009 | Test |

## Recommendations (REC)

| ID | Requirement | Priority | Release | Trace | Verification |
|---|---|---|---|---|---|
| CA-PRQ-REC-001 | Each recommendation is a typed record produced by a versioned rule, citing the evidence that motivates it, with an expected effect and its basis | Must | CA-REL-1 | CA-FR-004, CA-NFR-002 | Test |
| CA-PRQ-REC-002 | Each recommendation shows blast radius from the dependency graph, reversibility of the proposed change, and coverage gaps in the affected scope | Must | CA-REL-1 | CA-FR-005 | Test |
| CA-PRQ-REC-003 | Deterministic, AI-generated, predictive and autonomous outputs are labelled distinctly; no recommendation executes anything | Must | CA-REL-1 | CA-SEC-012, CA-FR-014 | Inspection, Test |

## AI (AI)

| ID | Requirement | Priority | Release | Trace | Verification |
|---|---|---|---|---|---|
| CA-PRQ-AI-001 | All model traffic passes through the model gateway, which enforces route allowlists, redaction, budgets and logging | Must | CA-REL-5 | CA-SEC-006, CA-SEC-010 | Test |
| CA-PRQ-AI-002 | Models have no database, provider or network access beyond their approved route, and no side-effecting tools | Must | CA-REL-5 | CA-SEC-002 | Test |
| CA-PRQ-AI-003 | Every displayed AI-assisted sentence passes citation and fact validation against the run's evidence; failing text is dropped and counted | Must | CA-REL-5 | CA-FR-008, CA-SEC-004 | Test |
| CA-PRQ-AI-004 | No external model route is enabled without a CA-DEC-004 data-egress approval and an explicit, tenant-specific opt-in | Must | CA-REL-7 | CA-SEC-006, CA-DEC-004 | Inspection, Test |
| CA-PRQ-AI-005 | Adversarial corpora show zero injection success and zero displayed unsupported claims before any model or prompt release | Must | CA-REL-5 | CA-SEC-003 | Test |
| CA-PRQ-AI-006 | Customer data is not used to train or tune models unless the tenant has explicitly agreed in writing | Must | CA-REL-7 | CA-SEC-006, CA-DEC-004 | Inspection |
| CA-PRQ-AI-007 | Natural-language questions are translated to typed, read-only queries that are shown to the user before execution and scoped by RBAC | Should | CA-REL-7 | CA-SEC-002 | Test |

## Prediction (PRD)

| ID | Requirement | Priority | Release | Trace | Verification |
|---|---|---|---|---|---|
| CA-PRQ-PRD-001 | Anomaly scores, risk scores and forecasts are labelled as signals or predictions with horizon, interval and model version, and are never used as causes | Must | CA-REL-5 | CA-FR-004, CA-SEC-012 | Test |
| CA-PRQ-PRD-002 | Every predictive model release has a backtest and calibration record on held-out history | Must | CA-REL-7 | CA-NFR-007 | Analysis |

## Security posture (SPM)

| ID | Requirement | Priority | Release | Trace | Verification |
|---|---|---|---|---|---|
| CA-PRQ-SPM-001 | Posture rules are deterministic and versioned, cite evidence, and return not-evaluated when required fields are unavailable | Must | CA-REL-5 | CA-NFR-002 | Test |
| CA-PRQ-SPM-002 | Exceptions have an owner, reason, scope and expiry, and are audited | Must | CA-REL-5 | CA-SEC-008 | Test |
| CA-PRQ-SPM-003 | Provider security findings are ingested as evidence about resources, not adopted as product findings without a product rule | Should | CA-REL-5 | CA-FR-002 | Test |
| CA-PRQ-SPM-004 | Attack-path analysis uses only declared or observed edges and bounded traversal | Should | CA-REL-7 | CA-FR-004 | Test |

## Compliance and governance (GOV)

| ID | Requirement | Priority | Release | Trace | Verification |
|---|---|---|---|---|---|
| CA-PRQ-GOV-001 | Compliance assessments are sealed, reproducible and exportable for auditors, and make no attestation claim | Must | CA-REL-6 | CA-SEC-012 | Test, Inspection |
| CA-PRQ-GOV-002 | Organization-level policies and tag governance are evaluated across accounts with versioned rules and visible drift | Should | CA-REL-6 | CA-NFR-002 | Test |

## FinOps (FIN)

| ID | Requirement | Priority | Release | Trace | Verification |
|---|---|---|---|---|---|
| CA-PRQ-FIN-001 | Normalized cost totals reconcile with provider billing exports for the same period and scope within a stated tolerance | Must | CA-REL-5 | — | Test |
| CA-PRQ-FIN-002 | Estimated and realized savings are distinguished, each with its basis | Must | CA-REL-5 | CA-SEC-012 | Inspection |
| CA-PRQ-FIN-003 | Unattributable cost is shown as unallocated with reasons | Must | CA-REL-5 | CA-FR-005 | Test |
| CA-PRQ-FIN-004 | Cost changes are attributed to infrastructure changes with the same prerequisite, ordering and abstention discipline as incident RCA | Should | CA-REL-5 | CA-FR-004, CA-FR-009 | Test |

## Reporting (RPT)

| ID | Requirement | Priority | Release | Trace | Verification |
|---|---|---|---|---|---|
| CA-PRQ-RPT-001 | Reports are built only from verified results through a canonical, versioned report document | Must | CA-REL-1 | CA-FR-012, CA-FR-010 | Test |
| CA-PRQ-RPT-002 | Abstentions, gaps and not-evaluated results appear in every report that covers them; templates cannot remove them | Must | CA-REL-1 | CA-FR-009 | Test |
| CA-PRQ-RPT-003 | Exports are inert: no script or remote assets in HTML; formula injection neutralized in CSV and XLSX | Must | CA-REL-1 | CA-SEC-003, CA-SEC-009 | Test |
| CA-PRQ-RPT-004 | The canonical document is signed; each exported artifact's hash is listed in a signed export manifest that binds template, renderer and input versions, and both verify offline | Must | CA-REL-1 | CA-SEC-007 | Test |
| CA-PRQ-RPT-005 | Incident RCA reports can be generated on demand in HTML, PDF, Markdown and JSON | Must | CA-REL-1 | CA-FR-012 | Demonstration |
| CA-PRQ-RPT-006 | Scheduled reports enforce access control at read time and deliver only to administrator-approved destinations | Must | CA-REL-5 | CA-SEC-005 | Test |
| CA-PRQ-RPT-007 | PDF and all other renders are produced in a sandbox with no network access and no credentials | Must | CA-REL-1 | CA-SEC-006, CA-SEC-009 | Test |
| CA-PRQ-RPT-008 | Audience-specific redacted versions are separate canonical documents derived by a versioned redaction policy, each signed, recording what policy removed which classes of content | Must | CA-REL-2 | CA-NFR-004, CA-SEC-005 | Test |
| CA-PRQ-RPT-009 | Reports have retention classes; access can be revoked for platform-held copies; deletion removes stored artifacts within the stated deadline; exported copies outside the platform are stated as beyond revocation | Must | CA-REL-0 | CA-SEC-007, CA-DEC-005 | Test, Inspection |
| CA-PRQ-RPT-010 | Branding and templates may change layout and text only, never statement content or mandatory blocks | Should | CA-REL-5 | CA-FR-012 | Test |

## Remediation (REM)

| ID | Requirement | Priority | Release | Trace | Verification |
|---|---|---|---|---|---|
| CA-PRQ-REM-001 | Remediation plans consist only of typed actions from the action catalog, with resolved parameters, preconditions, rollback notes and blast radius | Must | CA-REL-5 | CA-FR-014 | Test |
| CA-PRQ-REM-002 | An approval binds to the plan digest, targets, preconditions and expiry; any plan change invalidates it | Must | CA-REL-8 | CA-SEC-012 | Test |
| CA-PRQ-REM-003 | Plan authors cannot approve their own plans; high-risk plans require two approvers | Must | CA-REL-8 | CA-SEC-012 | Test |
| CA-PRQ-REM-004 | Execution credentials are minted per execution, scoped to the plan's targets and actions, and expire with the execution window | Must | CA-REL-8 | CA-SEC-001, CA-SEC-005 | Test |
| CA-PRQ-REM-005 | Preconditions are re-verified by fresh read-only acquisition before each step; a mismatch halts execution | Must | CA-REL-8 | CA-FR-014 | Test |
| CA-PRQ-REM-006 | An emergency stop prevents further steps from starting and revokes issued write credentials where the provider allows; the product states that operations already accepted by a provider may complete and cannot be guaranteed reversible | Must | CA-REL-8 | CA-SEC-010 | Test, Demonstration |
| CA-PRQ-REM-007 | Policy pre-authorization is limited to reversible, low-risk action types and excludes IAM, security-control and data-deletion actions | Must | CA-REL-8 | CA-SEC-012 | Inspection, Test |
| CA-PRQ-REM-008 | Rollback is offered only where the action type and the provider support it and the resource's current state still matches the plan's post-state; otherwise the plan is marked irreversible or needs manual recovery | Must | CA-REL-8 | CA-FR-014 | Test |

## Enterprise and operations (ENT)

| ID | Requirement | Priority | Release | Trace | Verification |
|---|---|---|---|---|---|
| CA-PRQ-ENT-001 | Tenant isolation is enforced in layers: session-bound tenant, API authorization, database row-level security, per-tenant keys, and tenant scoping of queues, caches, object storage, reports, logs and integrations | Must | CA-REL-0 | CA-SEC-007 | Test |
| CA-PRQ-ENT-002 | Minimum access control before first external access (any user outside AU4 Labs engineering, from CA-MS-12): (a) no route serves data without authentication; (b) every person has an individual named account, with no shared accounts; (c) MFA is mandatory for every interactive local account; (d) the bootstrap credential is single-use and expires; (e) API tokens are individually issued, scoped, expiring, revocable and stored hashed; (f) authorization is deny-by-default, with at least separate read-only and administrator roles enforced on every route (CA-PRQ-ENT-009); (g) sessions have idle and absolute timeouts and end when an account is disabled; (h) external access uses TLS only; (i) sign-in, authorization failures and administrative actions are recorded in the audit log (CA-PRQ-ENT-003); (j) the CA-PRQ-PSEC-002 penetration test covers authentication and authorization | Must | CA-REL-2 | CA-SEC-008 | Test |
| CA-PRQ-ENT-003 | Security-relevant actions are recorded in an append-only, tenant-scoped, hash-chained audit log | Must | CA-REL-0 | CA-SEC-008 | Test |
| CA-PRQ-ENT-004 | Tenant data is pinned to its region, including AI routes, unless the tenant opts in otherwise | Must | CA-REL-6 | CA-SEC-006 | Test |
| CA-PRQ-ENT-005 | Tenant deletion removes all tenant data within a stated deadline and produces a signed deletion record | Must | CA-REL-0 | CA-SEC-007, CA-DEC-005 | Test |
| CA-PRQ-ENT-006 | The same versioned artifacts run in single-node, dedicated, hybrid SaaS and enterprise self-hosted modes | Should | CA-REL-1 | CA-NFR-005 | Demonstration |
| CA-PRQ-ENT-007 | Availability, latency, freshness and recovery objectives are set from measurement and verified before CA-REL-4 | Must | CA-REL-2 | CA-NFR-008, CA-DEC-007 | Analysis, Test |
| CA-PRQ-ENT-008 | Every shipped artifact has an SBOM, build provenance and a signature | Must | CA-REL-0 | CA-SEC-011 | Inspection |
| CA-PRQ-ENT-009 | Authorization uses roles with resource scopes and separation of duties, enforced on every API route | Must | CA-REL-1 | CA-SEC-008, CA-SEC-012 | Test |
| CA-PRQ-ENT-010 | Outbound integrations and webhooks are signed, retried with backoff, and configured only by tenant administrators | Should | CA-REL-1 | CA-SEC-005 | Test |
| CA-PRQ-ENT-011 | Enterprise tenants can use customer-managed keys and dedicated (silo) deployments | Should | CA-REL-6 | CA-SEC-007 | Test |
| CA-PRQ-ENT-012 | From the paid pilot, interactive users authenticate through OIDC SSO with the customer's identity provider; MFA is enforced by the identity provider's policy or by the product; built-in roles with resource scopes apply; local accounts are limited to break-glass administration with MFA; approvers (CA-REL-8) always use MFA | Must | CA-REL-3 | CA-SEC-008 | Test |
| CA-PRQ-ENT-013 | Enterprise users can authenticate through SAML 2.0, with SCIM 2.0 provisioning and deprovisioning and group-to-role mapping | Must | CA-REL-6 | CA-SEC-008 | Test |

## Commercial (COM)

| ID | Requirement | Priority | Release | Trace | Verification |
|---|---|---|---|---|---|
| CA-PRQ-COM-001 | Licence enforcement fails safe: an expired licence keeps read access to existing data and reports and stops new acquisition | Must | CA-REL-4 | — | Test |
| CA-PRQ-COM-002 | Billable units are metered with an auditable record per period from which invoices are reproducible | Must | CA-REL-4 | — | Test |
| CA-PRQ-COM-003 | Pilots and commercial agreements define data handling, retention, deletion and success criteria before customer data is collected | Must | CA-REL-2 | CA-DEC-005 | Inspection |
| CA-PRQ-COM-004 | Releases are published through channels with signed artifacts, SBOMs and release notes that list coverage changes | Must | CA-REL-4 | CA-SEC-011 | Inspection |
| CA-PRQ-COM-005 | Support access to customer data is time-bound, customer-approved and fully audited | Must | CA-REL-4 | CA-SEC-008 | Test |

## Platform security (PSEC)

| ID | Requirement | Priority | Release | Trace | Verification |
|---|---|---|---|---|---|
| CA-PRQ-PSEC-001 | The threat model is updated and reviewed at every milestone that crosses a new trust boundary | Must | CA-REL-0 | CA-SEC-012 | Inspection |
| CA-PRQ-PSEC-002 | An external penetration test with no open Critical or High findings precedes first customer access and first multi-tenant availability | Must | CA-REL-2 | CA-SEC-012 | Inspection |
| CA-PRQ-PSEC-003 | A vulnerability disclosure policy and security contact exist before any external user | Must | CA-REL-0 | CA-SEC-012 | Inspection |
| CA-PRQ-PSEC-004 | Signing keys for results, reports, manifests and plans are held in a KMS with rotation and revocation | Must | CA-REL-1 | CA-SEC-007 | Test, Inspection |
| CA-PRQ-PSEC-005 | SOC 2 Type I readiness is assessed before CA-REL-4; no report is claimed before it is issued | Should | CA-REL-4 | CA-SEC-012 | Inspection |

## Engineering-enabler requirements (ENB)

| ID | Requirement | Priority | Release | Trace | Verification |
|---|---|---|---|---|---|
| CA-PRQ-ENB-001 | The codebase is organized into platform modules with import boundaries enforced per process role | Must | CA-REL-0 | CA-NFR-005, CA-SEC-011 | Test |
| CA-PRQ-ENB-002 | A durable job queue supports transactional enqueue with data, at-least-once delivery and idempotent handlers | Must | CA-REL-0 | CA-NFR-003 | Test |
| CA-PRQ-ENB-003 | The platform emits logs, metrics and traces about itself without sensitive values | Must | CA-REL-0 | CA-SEC-005, CA-NFR-006 | Test |
| CA-PRQ-ENB-004 | The adapter protocol and manifest are versioned with exact-match compatibility | Must | CA-REL-0 | CA-NFR-010 | Test |
| CA-PRQ-ENB-005 | Each adapter runs in a sandbox with its own OS identity, no inbound network and an outbound allowlist to its provider endpoints | Must | CA-REL-0 | CA-SEC-001, CA-SEC-009 | Test |
| CA-PRQ-ENB-006 | Every data-plane table carries a tenant key from the first platform migration | Must | CA-REL-0 | CA-SEC-007 | Inspection, Test |
| CA-PRQ-ENB-007 | Provider sandbox accounts used for verification are AU4 Labs-controlled, contain only synthetic workloads, and are activated only under a separate GO. Because provider budgets and alerts notify rather than stop spending, each account has layered spending controls: budgets and alerts; the provider quotas it supports, set low; organization or account policies restricting regions, services and resource sizes; least-privilege identities; mandatory tagging with scheduled automated cleanup of expired or untagged resources; daily cost monitoring with a named owner; and a documented manual shutdown procedure | Must | CA-REL-1 | CA-DEC-001 | Inspection |
| CA-PRQ-ENB-008 | A single-node installer and upgrade path install a verified release on a clean host, with backup and restore | Must | CA-REL-1 | CA-NFR-005 | Test |
| CA-PRQ-ENB-009 | Configuration as code (Terraform provider and CLI) uses only the public API | Should | CA-REL-6 | CA-NFR-005 | Test |
| CA-PRQ-ENB-010 | Third-party adapters use the same manifest, sandbox and review rules as first-party adapters and are labelled with their publisher | Should | CA-REL-6 | CA-SEC-011 | Inspection, Test |
| CA-PRQ-ENB-011 | Database connections use TLS, and data classification supports values beyond `synthetic` | Must | CA-REL-0 | CA-SEC-005, CA-SEC-007 | Test |
| CA-PRQ-ENB-012 | Production deployments have backup, point-in-time recovery where available, and tested restore | Must | CA-REL-2 | CA-NFR-003 | Test |

## <a id="governance-obligations"></a>Governance obligations (OBL)

| ID | Obligation | Authoritative record | Release |
|---|---|---|---|
| CA-OBL-001 | Appoint the independent evaluation roles before any authoring, holding, adjudication or sealing | 007c protocol D1, §3 | CA-REL-0 |
| CA-OBL-002 | Provide trusted PostgreSQL provisioning that never exposes bootstrap or migration credentials to a candidate | 007c protocol D9, §11.2 | CA-REL-0 |
| CA-OBL-003 | Obtain security specialist acceptance (including the collector path and kit findings F6 and F7) | 007c protocol S2 | CA-REL-0 |
| CA-OBL-004 | Keep the independent-mode lock until a reviewed PR cites D9 and S2 evidence and the owner records a decision | 007c protocol D12, §11.5 | CA-REL-0 |
| CA-OBL-005 | Requalify any R2 candidate through K1 to K4 before it is evaluated | CA-P2-007c R2 implementation plan §2 | CA-REL-0 |
| CA-OBL-006 | Make no accuracy claim without an independent evaluation under an approved protocol; T1 to T7 and S1 to S2 unchanged for CA-P2-007c | 007c protocol; CA-DEC-006 (Proposed) | CA-REL-0 |
| CA-OBL-007 | Name the approval authorities | CA-DEC-008 (Proposed) | CA-REL-0 |
| CA-OBL-008 | Decide the open CA-P2-001 decisions D1 to D11, including D2 (licence and distribution), D6 (advisory services), D7 (reviewers) and D9 (build provenance) | CA-P2-001 decisions-required | CA-REL-0 |
| CA-OBL-009 | Keep records accurate without rewriting history | CURRENT-STATE §5; integration records | CA-REL-0 |
| CA-OBL-010 | Amend the Phase 1 charter before building scope it excludes (multi-cloud, remediation, multi-tenancy, billing, production) | Product charter; SRS §2.3; CA-PAD-001 | CA-REL-0 |
| CA-OBL-011 | Disposition evidence lifecycle and retention | CA-DEC-005 (Proposed); evidence-lifecycle.md | CA-REL-0 |
| CA-OBL-012 | Pass the charter's product-validation gate (3 of 15 participants request a pilot proposal; 1 signs a paid pilot) | Product charter, decision gates | CA-REL-3 |
| CA-OBL-013 | Pass the charter's commercial-readiness gate (security, data handling, access, escalation and contract artifacts before customer access) | Product charter, decision gates | CA-REL-2 |
| CA-OBL-014 | Obtain a separate data-egress and security approval for every external model provider or route | CA-DEC-004 (Proposed) | CA-REL-7 |

## Open requirement parameters

Some requirements name a value that has not been set. They are complete as obligations, but cannot be verified until the value is decided in the named milestone:

| Requirement | Undecided value | Decided in |
|---|---|---|
| CA-PRQ-FIN-001 | Reconciliation tolerance | CA-MS-16 |
| CA-PRQ-RPT-009 | Retention periods per report class and the deletion deadline (CA-DEC-005 proposes 7 days for evidence) | CA-MS-12 |
| CA-PRQ-ENT-005 | Tenant deletion deadline | CA-MS-19 |
| CA-PRQ-ENT-007 | SLO values for availability, latency, freshness and recovery | CA-MS-19 |
| CA-PRQ-MON-001 | Health signal catalog per provider and category | CA-MS-28 |
| CA-PRQ-MON-003 | Which changes are "significant" (initial rule catalog) | CA-MS-28 |
| CA-PRQ-URM-006 | Graph query bounds and reference scale | CA-MS-08 |
| CA-PRQ-ACQ-007 | Scan intervals and metered-API budgets | CA-MS-05 |

Missing requirements, as opposed to undecided values, are listed in [TRACEABILITY §4](TRACEABILITY.md#requirement-gaps).
