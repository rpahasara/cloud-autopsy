# Master roadmap

**Status: PROPOSED.** Every milestone below is Planned or Proposed. None is authorized. **Each milestone needs its own explicit GO before any implementation**, as every Phase 2 item did. No durations or dates are promised before technical sizing, consistent with the [Phase 2 backlog](../reviews/phase1d/phase2-backlog.md). Release targets name a release scope, not a date.

Feature IDs are defined in [FEATURE-CATALOG](FEATURE-CATALOG.md), decisions in [DECISION-REGISTER](DECISION-REGISTER.md), risks in [RISK-REGISTER](RISK-REGISTER.md).

## 1. Release scopes

```mermaid
flowchart LR
  R0[CA-REL-0 Engineering foundation] --> R1[CA-REL-1 Initial multi-cloud MVP]
  R1 --> R2[CA-REL-2 Private alpha]
  R2 --> R3[CA-REL-3 Private beta]
  R3 --> R4[CA-REL-4 Commercial V1]
  R4 --> R5[CA-REL-5 Enterprise capabilities]
  R4 --> R6[CA-REL-6 Advanced intelligence]
  R4 --> R7[CA-REL-7 Governed remediation and autonomy]
  R6 -.prediction feeds autonomy risk checks.-> R7
```

CA-REL-5, 6 and 7 are **capability tracks after V1**. They can proceed in parallel, subject to their own gates. The first useful commercial release is CA-REL-4, which deliberately excludes most of the ultimate vision.

| Release | Purpose | Scope summary | Users | Exit gate (all required) |
|---|---|---|---|---|
| **CA-REL-0** Engineering foundation | Reconcile records, close governance decisions, lay platform foundations without changing verified behaviour | MS-00 to MS-04 | Internal | Records reconciled; CA-PAD decisions dispositioned; CA-DEC-008 authorities named or explicitly deferred; platform skeleton with tenant-aware schema, queue, adapter protocol; all existing CI green and all existing profiles byte-identical |
| **CA-REL-1** Initial multi-cloud MVP | First end-to-end product on Kubernetes, AWS and Azure (CA-PAD-019) in AU4 sandbox environments | MS-05 to MS-11 | Internal; demos | Discovery, change history, graph and change-centric RCA verified at L1 to L4 in sandbox accounts; RCA report in HTML, PDF, Markdown and JSON; security gate CA-REL-1 |
| **CA-REL-2** Private alpha | Design partners on non-production environments, single-tenant | MS-12, MS-13 | 2 to 5 design partners ([CA-OQ-005](RISK-REGISTER.md)) | Single-tenant install and upgrade; data handling agreement; external penetration test; validation L5 or explicit owner decision (see [VALIDATION-STRATEGY](VALIDATION-STRATEGY.md)) |
| **CA-REL-3** Private beta | Broader partners, hybrid SaaS, third cloud, first posture, FinOps and AI | MS-14 to MS-18 | Selected customers | Multi-tenant isolation verified and externally tested; OIDC; GCP verified; posture and FinOps baseline verified; any AI route approved under CA-DEC-004 |
| **CA-REL-4** Commercial V1 | Generally available paid product | MS-19, MS-20 | Paying customers | Production-readiness gate: SLOs measured, DR tested, SOC 2 Type I readiness, licence and billing, support, published evaluation summary (L5), claim policy enforced |
| **CA-REL-5** Enterprise capabilities | Large organizations and regulated customers | MS-21 to MS-23 | Enterprise | SAML and SCIM, residency, customer keys, HA self-hosted, compliance assessments, OCI and private-cloud coverage |
| **CA-REL-6** Advanced intelligence | Prediction, anomaly detection, cross-cloud causal reasoning v2 | MS-24, MS-25 | All tiers | Backtested and calibrated models; cross-provider mechanisms evaluated at L5 |
| **CA-REL-7** Governed remediation and autonomy | Human-approved execution, then policy pre-authorized low-risk actions | MS-26, MS-27 | Opt-in tenants | Remediation security gate (dedicated threat model, independent review, red team, drills) |

## 2. Recommended MVP scope (CA-REL-1)

**In scope:**
- **Providers:** Kubernetes (real clusters, core workload, network and scaling types), AWS and Azure. The second cloud is subject to [CA-OQ-002](RISK-REGISTER.md).
- **Categories:** compute, containers and managed Kubernetes, serverless, networking, load balancers, storage metadata, managed databases, and identity metadata ([PROVIDER-COVERAGE](PROVIDER-COVERAGE.md)).
- **Capabilities:**
  - continuous inventory with coverage and gaps;
  - change history with actors from provider audit logs;
  - dependency graph;
  - change-induced incident RCA, with mechanism catalog expansion and alert intake;
  - incident RCA report (HTML, PDF, Markdown, JSON);
  - inventory, graph and investigation UI;
  - public read-only API with token auth.
- **Deployment:** single-node, single-tenant.
- **Safety:** read-only everywhere; no AI; no remediation; no external egress except to provider APIs.

**Deliberately out of the MVP:**
- GCP and other providers;
- posture, FinOps and AI;
- multi-tenancy and SSO;
- scheduled reports;
- remediation of any kind.

**Why this MVP:**
- It extends the verified engine to the incident class it is built for: changes that cause symptoms.
- It adds the multi-cloud inventory and history that make the engine useful beyond Kubernetes.
- It avoids the highest-risk capabilities (multi-tenant SaaS, AI egress, write authority) until value is shown.

## 3. Milestones

Each milestone records:
- objective;
- features;
- dependencies;
- prerequisites;
- architecture decisions;
- security implications;
- acceptance criteria;
- verification;
- current status;
- release target;
- outstanding risks.

### CA-REL-0 Engineering foundation

#### <a id="ca-ms-00"></a>CA-MS-00 Record reconciliation

| Field | Content |
|---|---|
| Objective | Bring status records in line with `main` without rewriting history: add an addendum, not an edit, where a record is historical |
| Features | CA-FEAT-FND-001 |
| Dependencies | None |
| Prerequisites | GO for a documentation-only change |
| Architecture decisions | CA-PAD-021 |
| Security implications | Correct the repository visibility statement (public, not private) in SECURITY.md; confirm no sensitive content in the public history |
| Acceptance criteria | Every stale item in [CURRENT-STATE §5](CURRENT-STATE.md) resolved by an addendum or a status update; integration records for PRs #50 to #53; open issues #1 to #10 triaged with a comment each, closed only by owner decision |
| Verification | Documentation validators; owner review |
| Current status | Proposed |
| Release target | CA-REL-0 |
| Outstanding risks | CA-PRISK-010 (record drift) |

#### <a id="ca-ms-01"></a>CA-MS-01 Governance and authority closeout

| Field | Content |
|---|---|
| Objective | Make decisions possible: name authorities, disposition the CA-PAD decisions, amend the charter, decide licence and distribution |
| Features | CA-FEAT-FND-002, FND-003, FND-004, FND-005 |
| Dependencies | CA-MS-00 |
| Prerequisites | Product owner availability; at least one independent security reviewer and one licensing reviewer (CA-DEC-008) |
| Architecture decisions | CA-PAD-001, 003, 014, 021; CA-DEC-008 disposition; CA-P2-001/D1 to D11 dispositions |
| Security implications | Without named reviewers, S2 and every security gate stay blocked |
| Acceptance criteria | Recorded decision for each CA-PAD (approved, amended or rejected); charter amendment recorded or explicitly deferred; CA-P2-001/D2 decided; per-tier dependency policy approved |
| Verification | Decision records with dates and authorities |
| Current status | Proposed |
| Release target | CA-REL-0 |
| Outstanding risks | CA-PRISK-007 (single-person governance), CA-PRISK-011 (licensing) |

#### <a id="ca-ms-02"></a>CA-MS-02 Independent evaluation track for the Kubernetes engine

| Field | Content |
|---|---|
| Objective | Carry, unchanged, the existing CA-P2-007c obligations to an independent evaluation of the engine |
| Features | CA-FEAT-EVL-001 to EVL-006 |
| Dependencies | CA-MS-01 (authorities) |
| Prerequisites | 007c/D1 appointments; 007c/D9 trusted PostgreSQL provisioning; S2 specialist acceptance; reviewed D12 unlock PR; real custody material (D10); offline image provisioning; author information package; workload-catalog variety for X1 and A1; F11 resolution; K1 to K4 for any R2 candidate; a separate GO |
| Architecture decisions | None new; the 007c protocol governs |
| Security implications | S1 and S2 as defined in the protocol |
| Acceptance criteria | As defined by the protocol (T1 to T7, S1, S2) |
| Verification | The product kit, under its own custody rules |
| Current status | **Blocked** (D1, D9, S2; D12 lock in force) |
| Release target | Progress in CA-REL-0; its result informs CA-REL-2 |
| Outstanding risks | CA-PRISK-007; CA-RISK-006 and 007 |

Platform work never modifies the product kit, the protocol, candidate `7796c08` or its manifest. The MVP does not wait for this track, but CA-REL-2 cannot claim independent evaluation until it completes.

#### <a id="ca-ms-03"></a>CA-MS-03 Platform core foundation

| Field | Content |
|---|---|
| Objective | Restructure into platform modules and process roles while preserving every existing behaviour byte for byte |
| Features | CA-FEAT-FND-007, FND-008, FND-009, FND-011, ING-001, ING-003, URM-001, URM-002 |
| Dependencies | CA-MS-01 (CA-PAD-002 to 006 dispositioned) |
| Prerequisites | GO; agreed module boundaries |
| Architecture decisions | CA-PAD-002, 004, 005, 006, 008, 013 |
| Security implications | Tenant key and RLS introduced before any multi-tenant data exists; new database roles least-privilege |
| Acceptance criteria | Contract profiles 1 to 5, rule profiles 1 to 4 and migrations 0001 to 0010 byte-identical; all existing tests and kind jobs green; new migrations additive; queue and adapter protocol 0.1 with tests; resource identity and type registry 0.1 with vectors |
| Verification | Existing CI plus new unit and integration tests; replay of all archived example bundles identical |
| Current status | Proposed |
| Release target | CA-REL-0 |
| Outstanding risks | CA-PRISK-009 (refactor regressions) |

#### <a id="ca-ms-04"></a>CA-MS-04 Security and supply-chain foundation

| Field | Content |
|---|---|
| Objective | Raise SSDLC controls to platform level before external code and data arrive |
| Features | CA-FEAT-FND-005, FND-006, FND-010, FND-012, FND-013, PSEC-001, PSEC-005 |
| Dependencies | CA-MS-01 |
| Prerequisites | Security reviewer named |
| Architecture decisions | CA-PAD-003, 009 |
| Security implications | Advisory scanning and provenance (CA-P2-001/D6 and D9); database TLS; retention, purge and audit log foundations; platform threat model |
| Acceptance criteria | Advisory scanning in CI; signed build artifacts; database TLS; purge and tombstone implemented for the existing store (CA-DEC-005 as approved); audit log module; threat model with PTB boundaries reviewed |
| Verification | CI checks; CA-TEST-SEC-005, 007, 008 extended |
| Current status | Proposed |
| Release target | CA-REL-0 |
| Outstanding risks | CA-PRISK-004 (supply chain) |

### CA-REL-1 Initial multi-cloud MVP

#### <a id="ca-ms-05"></a>CA-MS-05 Kubernetes adapter generalization

| Field | Content |
|---|---|
| Objective | Turn the existing collector into the first adapter, and extend it to real clusters and core types |
| Features | CA-FEAT-ING-004, ING-005, ING-006, ING-019 |
| Dependencies | CA-MS-03 |
| Prerequisites | GO; decision on real-cluster testing environments (disposable clusters only until a separate GO) |
| Architecture decisions | CA-PAD-008, 009 |
| Security implications | Removing the loopback-only server check is a deliberate boundary change: it needs threat review and new negative tests; still no Secrets, no writes |
| Acceptance criteria | Existing kind jobs unchanged and green; new types (nodes, services, ingress, HPA, PVC, StatefulSets, DaemonSets, Jobs) at L1 to L3; in-cluster agent outbound-only; real-token 403 tests for writes and Secrets |
| Verification | kind jobs; recorded fixtures; disposable real-distribution clusters |
| Current status | Proposed (basis: collector Internally verified for one namespace) |
| Release target | CA-REL-1 |
| Outstanding risks | CA-PRISK-002 (over-broad read scopes) |

#### <a id="ca-ms-06"></a>CA-MS-06 AWS adapter

| Field | Content |
|---|---|
| Objective | Read-only AWS inventory and change history for MVP categories |
| Features | CA-FEAT-ING-002, ING-007, ING-008, EVL-008, PSEC-002 |
| Dependencies | CA-MS-03, CA-MS-04 |
| Prerequisites | GO; AU4 Labs sandbox AWS accounts created under a separate GO; SDK dependency approved (CA-PAD-003) |
| Architecture decisions | CA-PAD-003, 008, 009 |
| Security implications | Cross-account role with external ID; least-privilege policy template; no secret-value APIs; broker-issued credentials only |
| Acceptance criteria | MVP categories at L1 to L3 verified in sandbox accounts; CloudTrail-based actors; throttling and permission gaps typed; permission tests prove denial of writes and secret reads |
| Verification | Recorded responses; sandbox tests; permission tests |
| Current status | Proposed |
| Release target | CA-REL-1 |
| Outstanding risks | CA-PRISK-001, 002, 012 |

#### <a id="ca-ms-07"></a>CA-MS-07 Azure adapter

| Field | Content |
|---|---|
| Objective | Read-only Azure inventory and change history for MVP categories |
| Features | CA-FEAT-ING-009, ING-010 |
| Dependencies | CA-MS-03, CA-MS-04, CA-MS-06 (broker) |
| Prerequisites | GO; sandbox subscriptions under a separate GO; CA-OQ-002 answered |
| Architecture decisions | CA-PAD-008, 009 |
| Security implications | Federated credentials; custom read role; no Key Vault secret reads |
| Acceptance criteria | As CA-MS-06, for Azure (Resource Graph and Activity Log) |
| Verification | As CA-MS-06 |
| Current status | Proposed |
| Release target | CA-REL-1 |
| Outstanding risks | CA-PRISK-001, 002, 012 |

#### <a id="ca-ms-08"></a>CA-MS-08 Unified inventory, dependency graph and history

| Field | Content |
|---|---|
| Objective | The resource model: snapshots, change records, edges, as-of queries, search |
| Features | CA-FEAT-URM-003 to URM-008 |
| Dependencies | CA-MS-03; at least one adapter (CA-MS-05) |
| Prerequisites | GO |
| Architecture decisions | CA-PAD-004, 005, 018 |
| Security implications | RLS on every new table; graph queries bounded |
| Acceptance criteria | Historical reconstruction correct on fixtures, including deletion, re-creation and coverage gaps; graph query latency budget set and met at the reference size; identity links cited, inferred links never used causally |
| Verification | Property-based and fixture tests; benchmark at reference scale |
| Current status | Proposed |
| Release target | CA-REL-1 |
| Outstanding risks | CA-PRISK-005 (graph scale), CA-PRISK-006 (identity errors) |

#### <a id="ca-ms-09"></a>CA-MS-09 Investigation engine generalization

| Field | Content |
|---|---|
| Objective | Change-induced incident RCA across Kubernetes, AWS and Azure |
| Features | CA-FEAT-INV-001 to INV-006, INV-008, EVL-007 |
| Dependencies | CA-MS-08 |
| Prerequisites | GO; mechanism specifications reviewed |
| Architecture decisions | CA-PAD-010 (no AI in MVP), CA-PAD-016 |
| Security implications | Alert webhooks are a new inbound surface: authenticated and size-bounded |
| Acceptance criteria | New catalog and rule profiles; older profiles byte-identical; each new mechanism with positive, negative, gap and timing scenario families passing at L4; zero false causes in the development set; deterministic replay |
| Verification | L1 to L4 per [VALIDATION-STRATEGY](VALIDATION-STRATEGY.md) |
| Current status | Proposed (basis: engine Internally verified for 2 mechanisms) |
| Release target | CA-REL-1 |
| Outstanding risks | CA-PRISK-008 (overclaiming), CA-RISK-001, 004 |

#### <a id="ca-ms-10"></a>CA-MS-10 Reporting v1

| Field | Content |
|---|---|
| Objective | The incident RCA report in HTML, PDF, Markdown and JSON, from the canonical report document |
| Features | CA-FEAT-RPT-001, RPT-002, RPT-003, RPT-005, RPT-012, PSEC-007 |
| Dependencies | CA-MS-09 |
| Prerequisites | GO; renderer dependency approved (CA-PAD-012) |
| Architecture decisions | CA-PAD-012 |
| Security implications | Renderer sandbox with no network or credentials; inert HTML; signing key management |
| Acceptance criteria | Byte-identical re-render for text formats; every statement cited; abstentions and gaps shown; signature verifiable offline; PDF footprint measured for self-hosting |
| Verification | Golden-file tests; injection fixtures; browser checks |
| Current status | Proposed |
| Release target | CA-REL-1 |
| Outstanding risks | CA-PRISK-008 |

#### <a id="ca-ms-11"></a>CA-MS-11 Product API and UI v1

| Field | Content |
|---|---|
| Objective | Non-loopback, authenticated, read-only API and UI for inventory, graph, investigations and reports |
| Features | CA-FEAT-ENT-001, ENT-002, ENT-011, URM-008 |
| Dependencies | CA-MS-08, CA-MS-10 |
| Prerequisites | GO |
| Architecture decisions | CA-PAD-015 (token auth now, OIDC later) |
| Security implications | Leaving loopback is a boundary change: TLS, rate limits, token scopes, CSP kept |
| Acceptance criteria | Existing API routes preserved; hardening tests extended; UI accessibility checks; single-node installer |
| Verification | API and browser test suites; penetration-test preparation |
| Current status | Proposed (basis: loopback API and dashboard Internally verified) |
| Release target | CA-REL-1 |
| Outstanding risks | CA-PRISK-003 |

### CA-REL-2 Private alpha

#### <a id="ca-ms-12"></a>CA-MS-12 Design-partner deployment

| Field | Content |
|---|---|
| Objective | Run single-tenant deployments for design partners on non-production environments |
| Features | CA-FEAT-ENT-011, ENT-015, PSEC-004, COM-006, RPT-006 |
| Dependencies | CA-REL-1 |
| Prerequisites | GO; CA-P2-001/D2 decided; data handling agreement; legal review; first security reviewer |
| Architecture decisions | CA-PAD-014 |
| Security implications | First customer data: residency, retention and deletion live; incident response runbook; disclosure policy published |
| Acceptance criteria | Install, upgrade, backup and restore tested; external penetration test with no open Critical or High findings; partner agreements signed |
| Verification | Runbook drills; pen-test report |
| Current status | Proposed |
| Release target | CA-REL-2 |
| Outstanding risks | CA-PRISK-001, 013 |

#### <a id="ca-ms-13"></a>CA-MS-13 Alpha validation and calibration

| Field | Content |
|---|---|
| Objective | Learn whether conclusions match partners' own post-incident reviews; measure abstention usefulness |
| Features | CA-FEAT-EVL-009, INV-008 |
| Dependencies | CA-MS-12 |
| Prerequisites | Partner consent for shadow-mode comparison |
| Architecture decisions | — |
| Security implications | Customer data used only as agreed |
| Acceptance criteria | Shadow-mode results recorded per incident with denominators; wrong conclusions tracked as defects; decision record for beta scope |
| Verification | L6 per [VALIDATION-STRATEGY](VALIDATION-STRATEGY.md) |
| Current status | Proposed |
| Release target | CA-REL-2 |
| Outstanding risks | CA-PRISK-008, CA-RISK-008 |

### CA-REL-3 Private beta

#### <a id="ca-ms-14"></a>CA-MS-14 GCP adapter

| Field | Content |
|---|---|
| Objective | Read-only GCP inventory and change history; observability query adapters (metrics and logs as evidence) |
| Features | CA-FEAT-ING-011, ING-012, ING-013 |
| Dependencies | CA-MS-06 |
| Prerequisites | GO; sandbox projects under a separate GO |
| Architecture decisions | CA-PAD-008, 009 |
| Security implications | Workload Identity Federation; custom role; no Secret Manager access |
| Acceptance criteria | As CA-MS-06, for GCP |
| Verification | As CA-MS-06 |
| Current status | Proposed |
| Release target | CA-REL-3 |
| Outstanding risks | CA-PRISK-012 |

#### <a id="ca-ms-15"></a>CA-MS-15 Security posture baseline

| Field | Content |
|---|---|
| Objective | Deterministic misconfiguration findings with evidence |
| Features | CA-FEAT-SPM-001, SPM-002, SPM-005, RPT-008 |
| Dependencies | CA-MS-08 |
| Prerequisites | GO; controls catalog reviewed |
| Architecture decisions | CA-PAD-016 |
| Security implications | Findings are sensitive (they map weaknesses): strict RBAC on findings and reports |
| Acceptance criteria | Each rule with pass, fail and not-evaluated fixtures; zero "pass" on unreadable fields |
| Verification | Fixtures; sandbox misconfiguration scenarios |
| Current status | Proposed |
| Release target | CA-REL-3 |
| Outstanding risks | CA-PRISK-008 |

#### <a id="ca-ms-16"></a>CA-MS-16 FinOps baseline

| Field | Content |
|---|---|
| Objective | Cost ingestion, attribution and basic waste detection |
| Features | CA-FEAT-ING-014, FIN-001, FIN-002, FIN-003 |
| Dependencies | CA-MS-08 |
| Prerequisites | GO; access to sandbox billing exports |
| Architecture decisions | CA-PAD-005 |
| Security implications | Financial data classification; RBAC for cost views |
| Acceptance criteria | Reconciliation of normalized totals with provider invoices on fixtures; unallocated cost shown with reasons |
| Verification | Fixture exports; sandbox billing |
| Current status | Proposed |
| Release target | CA-REL-3 |
| Outstanding risks | CA-PRISK-014 |

#### <a id="ca-ms-17"></a>CA-MS-17 AI-assisted investigation v1

| Field | Content |
|---|---|
| Objective | Model gateway, validators, local synthesis, hypothesis proposals |
| Features | CA-FEAT-AI-001, AI-002, AI-003, AI-004, AI-005, AI-008 |
| Dependencies | CA-MS-09, CA-MS-10 |
| Prerequisites | GO; CA-P2-008 approvals (local model licence and artifact); any external route needs its own CA-DEC-004 approval |
| Architecture decisions | CA-PAD-010, 018 |
| Security implications | Prompt injection; egress; model supply chain |
| Acceptance criteria | Adversarial corpora pass (zero injection success, zero displayed unsupported claims); AI never changes a status in tests designed to induce it |
| Verification | AI validation per [VALIDATION-STRATEGY](VALIDATION-STRATEGY.md) §5 |
| Current status | Proposed (synthesis Planned as CA-P2-008; hard-disabled today) |
| Release target | CA-REL-3 |
| Outstanding risks | CA-PRISK-015, CA-RISK-001, 002 |

#### <a id="ca-ms-18"></a>CA-MS-18 Multi-tenant hybrid SaaS foundation

| Field | Content |
|---|---|
| Objective | Pooled multi-tenancy with RLS, OIDC SSO, RBAC, edge collector |
| Features | CA-FEAT-ENT-003, ENT-004, ENT-005, ENT-006, ING-015, PSEC-003 |
| Dependencies | CA-MS-03, CA-MS-11 |
| Prerequisites | GO; hosting decision (CA-PAD-020) |
| Architecture decisions | CA-PAD-013, 014, 015, 020 |
| Security implications | Cross-tenant leakage is critical |
| Acceptance criteria | Isolation test suite in CI covering every data access path; external multi-tenant penetration test with no open Critical or High findings |
| Verification | Isolation tests; pen test |
| Current status | Proposed |
| Release target | CA-REL-3 |
| Outstanding risks | CA-PRISK-003 |

### CA-REL-4 Commercial V1

#### <a id="ca-ms-19"></a>CA-MS-19 Commercial hardening

| Field | Content |
|---|---|
| Objective | Meet the production-readiness gate |
| Features | CA-FEAT-ENT-015, COM-001 to COM-005, PSEC-006, REM-001, REM-002, REM-003, FIN-004, FIN-005, FIN-006, SPM-003, SPM-004, EVL-010 |
| Dependencies | CA-REL-3 |
| Prerequisites | GO; billing provider chosen (CA-OQ-003) |
| Architecture decisions | CA-PAD-011 (export-only remediation), CA-PAD-020 |
| Security implications | SOC 2 Type I readiness; DR; key rotation |
| Acceptance criteria | SLOs measured against targets; DR test passed; L5 evaluation summary published; claim policy review of all product text |
| Verification | Audit readiness review; DR drill; evaluation record |
| Current status | Proposed |
| Release target | CA-REL-4 |
| Outstanding risks | CA-PRISK-008, 013 |

#### <a id="ca-ms-20"></a>CA-MS-20 Reporting and integrations v2

| Field | Content |
|---|---|
| Objective | Scheduled reports, distribution, branding; outbound integrations |
| Features | CA-FEAT-RPT-004, RPT-007, RPT-010, RPT-011, ENT-013, ENT-014, REC-001, REC-002 |
| Dependencies | CA-MS-10 |
| Prerequisites | GO |
| Architecture decisions | CA-PAD-012 |
| Security implications | External destinations are PTB-9 crossings: admin-approved |
| Acceptance criteria | Scheduled delivery with access control at read time; integrations signed and retried |
| Verification | Integration tests with sandbox endpoints |
| Current status | Proposed |
| Release target | CA-REL-4 |
| Outstanding risks | CA-PRISK-013 |

### CA-REL-5 Enterprise capabilities

#### <a id="ca-ms-21"></a>CA-MS-21 Enterprise identity, tenancy and deployment

| Field | Content |
|---|---|
| Objective | SAML, SCIM, custom roles, residency, customer keys, HA self-hosted, silo |
| Features | CA-FEAT-ENT-007 to ENT-010, ENT-012, ENT-016, FIN-007, FIN-008 |
| Dependencies | CA-REL-4 |
| Prerequisites | GO |
| Architecture decisions | CA-PAD-013, 015, 016, 020 |
| Security implications | Customer-managed keys; offline installs; air-gapped updates |
| Acceptance criteria | Enterprise deployment guide verified; residency enforcement tests |
| Verification | Deployment tests in multiple topologies |
| Current status | Proposed |
| Release target | CA-REL-5 |
| Outstanding risks | CA-PRISK-013 |

#### <a id="ca-ms-22"></a>CA-MS-22 Compliance and governance

| Field | Content |
|---|---|
| Objective | Framework mappings, assessments, organization-level governance |
| Features | CA-FEAT-GOV-001 to GOV-004, RPT-009 |
| Dependencies | CA-MS-15 |
| Prerequisites | GO; benchmark content licences (CA-OQ-008) |
| Architecture decisions | CA-PAD-016 |
| Security implications | Assessment integrity (sealed, signed) |
| Acceptance criteria | Assessments reproducible from evidence; not-evaluated controls visible; no compliance claims |
| Verification | Fixture assessments; auditor review of export format |
| Current status | Proposed |
| Release target | CA-REL-5 |
| Outstanding risks | CA-PRISK-008 |

#### <a id="ca-ms-23"></a>CA-MS-23 Additional providers

| Field | Content |
|---|---|
| Objective | Oracle Cloud, private cloud (vSphere, OpenStack), on-premises agents; third-party adapter SDK |
| Features | CA-FEAT-ING-016, ING-017, ING-018, ING-020 |
| Dependencies | CA-MS-03 adapter protocol |
| Prerequisites | GO per provider; demand evidence |
| Architecture decisions | CA-PAD-008 |
| Security implications | Host agents on customer infrastructure: signed, outbound-only, minimal privilege |
| Acceptance criteria | Coverage cells verified per [VALIDATION-STRATEGY](VALIDATION-STRATEGY.md) §6 |
| Verification | As CA-MS-06 |
| Current status | Proposed |
| Release target | CA-REL-5 |
| Outstanding risks | CA-PRISK-012 |

### CA-REL-6 Advanced intelligence

#### <a id="ca-ms-24"></a>CA-MS-24 Anomaly detection and prediction

| Field | Content |
|---|---|
| Objective | Anomaly signals, change-risk scoring, forecasting, drift detection |
| Features | CA-FEAT-PRD-001 to PRD-005, FIN-009, RPT-009 |
| Dependencies | CA-MS-08, observability adapters (ING-013) |
| Prerequisites | GO; tenant data-use permissions (CA-OQ-006) |
| Architecture decisions | CA-PAD-017 |
| Security implications | Model training data governance |
| Acceptance criteria | Backtests and calibration per model; predictions labelled; never used as causes |
| Verification | Backtests on held-out history |
| Current status | Proposed |
| Release target | CA-REL-6 |
| Outstanding risks | CA-PRISK-015 |

#### <a id="ca-ms-25"></a>CA-MS-25 Cross-cloud causal reasoning v2 and recommendations

| Field | Content |
|---|---|
| Objective | Cross-provider causal chains; reliability, performance and availability recommendations; attack-path analysis; calibrated confidence |
| Features | CA-FEAT-INV-007, INV-009, REC-003, SPM-006, AI-006, AI-007 |
| Dependencies | CA-MS-09, CA-MS-17 |
| Prerequisites | GO; L5 evaluation capacity |
| Architecture decisions | CA-PAD-010 |
| Security implications | External AI routes only with approvals |
| Acceptance criteria | Cross-provider mechanisms evaluated at L5; calibration shown only where measured |
| Verification | L5 |
| Current status | Proposed |
| Release target | CA-REL-6 |
| Outstanding risks | CA-PRISK-008 |

### CA-REL-7 Governed remediation and autonomy

#### <a id="ca-ms-26"></a>CA-MS-26 Human-approved remediation execution

| Field | Content |
|---|---|
| Objective | Execute approved typed plans through the separate remediation plane |
| Features | CA-FEAT-REM-004 to REM-007 |
| Dependencies | CA-MS-19 (plans), CA-MS-18 (identity) |
| Prerequisites | GO; charter amendment approved (CA-PAD-001); remediation security gate |
| Architecture decisions | CA-PAD-011, 007 |
| Security implications | Highest-risk component |
| Acceptance criteria | Red-team of the approval and execution path with no bypass; rollback and emergency-stop drills; every action type with failure-injection tests |
| Verification | Independent security review |
| Current status | Proposed |
| Release target | CA-REL-7 |
| Outstanding risks | CA-PRISK-016 |

#### <a id="ca-ms-27"></a>CA-MS-27 Policy pre-authorized low-risk autonomy

| Field | Content |
|---|---|
| Objective | Tenant-opt-in autonomous execution of low-risk, reversible action types under policy |
| Features | CA-FEAT-REM-008 |
| Dependencies | CA-MS-26 with a verified operating record |
| Prerequisites | GO; owner decision on the eligible action list |
| Architecture decisions | CA-PAD-011, 016 |
| Security implications | Policy misuse; runaway automation, so rate limits and kill switch are required |
| Acceptance criteria | Same pipeline as human-approved; policy version recorded per execution; no irreversible, IAM or security-control actions eligible |
| Verification | Simulation, then limited rollout with monitoring |
| Current status | Proposed |
| Release target | CA-REL-7 |
| Outstanding risks | CA-PRISK-016 |

## 4. Mapping of existing Phase 2 backlog items

| Phase 2 item | Recorded status | Platform milestone |
|---|---|---|
| CA-P2-001 (dependencies, SSDLC) | Partial | CA-MS-01, CA-MS-04 |
| CA-P2-002 to 006 | Implemented (provisional) or partial | Basis for CA-MS-03, 05, 08, 09, 11; gaps (export, purge, audit) in CA-MS-04, 10 |
| CA-P2-007 and 007c | 007a/b done (development set); 007c blocked | CA-MS-02 |
| CA-P2-008 (local synthesis) | Not started | CA-MS-17 |
| CA-P2-009 (comparators) | Not started | CA-MS-02 or CA-MS-13, by owner decision |
| CA-P2-010 (corpus) | Not started | CA-MS-02, CA-MS-09 (EVL-007) |
| CA-P2-011 (benchmark and gate review) | Not started | CA-MS-02 |
| CA-P2-012 (next-scope decision) | Not started | Superseded in purpose by this roadmap's approval, which the owner records explicitly; the item itself is not closed by this package |
| 006e (log evidence dashboard row) | Planned | CA-MS-11 |

## 5. Explicitly not authorized by this roadmap

- Any implementation, issue creation in bulk, or cloud or AI activation.
- K1 to K4, independent evaluation, or any change to D12, T1 to T7, S1 to S2, CA-DEC-006, the product kit, candidate `7796c08` or PR #14.
