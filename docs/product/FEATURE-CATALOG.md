# Feature catalog

**Status: PROPOSED.** This is the single source for feature IDs and feature status. Statuses use the [README](README.md) vocabulary and are as of baseline `72dac11`.
- "Proposed" means the feature is introduced by this package.
- "Planned" means it already appears in a recorded plan or backlog.
- "Blocked" names its blocker.

The "Basis" column cites existing code or records a feature extends; "—" means new.

Product requirement traces (`CA-PRQ`) are in [PRODUCT-REQUIREMENTS](PRODUCT-REQUIREMENTS.md). Milestones are in [MASTER-ROADMAP](MASTER-ROADMAP.md).

## FND: foundation and governance

| ID | Feature | Milestone | Release | Status | Basis |
|---|---|---|---|---|---|
| CA-FEAT-FND-001 | Record reconciliation: status addenda, integration records for PRs #50 to #53, issue triage, SECURITY.md visibility correction | CA-MS-00 | CA-REL-0 | Proposed | [CURRENT-STATE §5](CURRENT-STATE.md) |
| CA-FEAT-FND-002 | Governance closeout: CA-DEC-008 authorities, CA-PAD dispositions, charter amendment | CA-MS-01 | CA-REL-0 | Proposed | CA-DEC-008 (Proposed) |
| CA-FEAT-FND-003 | Product licence and distribution decision | CA-MS-01 | CA-REL-0 | Planned | CA-P2-001/D2 (open) |
| CA-FEAT-FND-004 | Tiered dependency policy with per-tier import allowlists | CA-MS-01 | CA-REL-0 | Proposed | `tools/supply_chain/supply_chain.py` import allowlist |
| CA-FEAT-FND-005 | Licence reviews and advisory scanning | CA-MS-01, CA-MS-04 | CA-REL-0 | Planned | CA-P2-001/D6, D7 |
| CA-FEAT-FND-006 | Build provenance and artifact signing | CA-MS-04 | CA-REL-0 | Planned | CA-P2-001/D9 |
| CA-FEAT-FND-007 | Platform module structure and process roles | CA-MS-03 | CA-REL-0 | Proposed | `src/cloud_autopsy` packages |
| CA-FEAT-FND-008 | PostgreSQL job queue and outbox | CA-MS-03 | CA-REL-0 | Proposed | — |
| CA-FEAT-FND-009 | Tenant-aware schema foundation with row-level security | CA-MS-03 | CA-REL-0 | Proposed | Migrations 0001 to 0010, ten roles |
| CA-FEAT-FND-010 | Database TLS and data classification beyond `synthetic` | CA-MS-04 | CA-REL-0 | Proposed | `data_classification` table |
| CA-FEAT-FND-011 | Platform observability (logs, metrics, traces of the platform) | CA-MS-03 | CA-REL-0 | Proposed | API access log discipline |
| CA-FEAT-FND-012 | Retention, purge and tombstones | CA-MS-04 | CA-REL-0 | Planned | CA-DEC-005, CA-P2-006 gap; roles `ca_lifecycle` exist without grants |
| CA-FEAT-FND-013 | Platform audit log | CA-MS-04 | CA-REL-0 | Planned | CA-SEC-008; kit attempt log pattern |

## EVL: evaluation and validation

| ID | Feature | Milestone | Release | Status | Basis |
|---|---|---|---|---|---|
| CA-FEAT-EVL-001 | Independent evaluation role appointments | CA-MS-02 | CA-REL-0 | Blocked (007c/D1: none appointed) | Protocol §3 |
| CA-FEAT-EVL-002 | Trusted PostgreSQL provisioning for candidates | CA-MS-02 | CA-REL-0 | Blocked (007c/D9) | D12 prerequisite |
| CA-FEAT-EVL-003 | Security specialist acceptance | CA-MS-02 | CA-REL-0 | Blocked (S2: no specialist) | Protocol, kit F6 and F7 |
| CA-FEAT-EVL-004 | D12 unlock by reviewed PR and owner decision | CA-MS-02 | CA-REL-0 | Blocked (needs EVL-002 and EVL-003) | `pk_custody.py` |
| CA-FEAT-EVL-005 | K1 to K4 requalification of an R2 candidate | CA-MS-02 | CA-REL-0 | Not started (requires S2 for K4) | R2 implementation plan §2 |
| CA-FEAT-EVL-006 | CA-P2-007c independent evaluation execution | CA-MS-02 | CA-REL-0 | Blocked (D12 lock) | Kit 0.4-product (Internally verified, unused) |
| CA-FEAT-EVL-007 | Scenario families per new mechanism (positive, negative, gap, timing) | CA-MS-09 | CA-REL-1 | Proposed | `tools/eval` harness |
| CA-FEAT-EVL-008 | Sandbox cloud-account test harness (L3) | CA-MS-06 | CA-REL-1 | Proposed | kind CI jobs |
| CA-FEAT-EVL-009 | Design-partner shadow-mode programme (L6) | CA-MS-13 | CA-REL-2 | Proposed | — |
| CA-FEAT-EVL-010 | Calibration and operational quality monitoring (L7) | CA-MS-19 | CA-REL-4 | Proposed | — |

## ING: integration and ingestion

| ID | Feature | Milestone | Release | Status | Basis |
|---|---|---|---|---|---|
| CA-FEAT-ING-001 | Adapter protocol 0.1 and manifest | CA-MS-03 | CA-REL-0 | Proposed | Acquisition-batch contract |
| CA-FEAT-ING-002 | Credential broker (short-lived, scoped) | CA-MS-06 | CA-REL-1 | Proposed | — |
| CA-FEAT-ING-003 | Adapter sandbox runtime | CA-MS-03 | CA-REL-0 | Proposed | Kit's separate-OS-user execution pattern |
| CA-FEAT-ING-004 | Kubernetes collector refactored as the first adapter | CA-MS-05 | CA-REL-1 | Partially implemented (collector Internally verified; adapter form not started) | `src/cloud_autopsy/collector` |
| CA-FEAT-ING-005 | Kubernetes real clusters and core types | CA-MS-05 | CA-REL-1 | Proposed | `LIST_PATHS` |
| CA-FEAT-ING-006 | In-cluster agent, outbound-only | CA-MS-05 | CA-REL-1 | Proposed | — |
| CA-FEAT-ING-007 | AWS adapter, MVP categories | CA-MS-06 | CA-REL-1 | Proposed | — |
| CA-FEAT-ING-008 | AWS change events and actors (CloudTrail, EventBridge) | CA-MS-06 | CA-REL-1 | Proposed | — |
| CA-FEAT-ING-009 | Azure adapter, MVP categories | CA-MS-07 | CA-REL-1 | Proposed | — |
| CA-FEAT-ING-010 | Azure change events and actors (Activity Log, Event Grid) | CA-MS-07 | CA-REL-1 | Proposed | — |
| CA-FEAT-ING-011 | GCP adapter | CA-MS-14 | CA-REL-3 | Proposed | — |
| CA-FEAT-ING-012 | GCP change events and actors (Cloud Audit Logs) | CA-MS-14 | CA-REL-3 | Proposed | — |
| CA-FEAT-ING-013 | Observability query adapters (Prometheus, Loki, CloudWatch, Azure Monitor, Cloud Monitoring) | CA-MS-14 | CA-REL-3 | Proposed | `prometheus` and `loki` source kinds registered, no collector |
| CA-FEAT-ING-014 | Cost export adapters | CA-MS-16 | CA-REL-3 | Proposed | — |
| CA-FEAT-ING-015 | Customer-side edge collector | CA-MS-18 | CA-REL-3 | Proposed | — |
| CA-FEAT-ING-016 | Oracle Cloud adapter | CA-MS-23 | CA-REL-5 | Proposed | — |
| CA-FEAT-ING-017 | Private cloud adapters (vSphere, OpenStack) | CA-MS-23 | CA-REL-5 | Proposed | — |
| CA-FEAT-ING-018 | On-premises host agent | CA-MS-23 | CA-REL-5 | Proposed | — |
| CA-FEAT-ING-019 | Scheduler, throttling, backpressure, fair scheduling | CA-MS-05 | CA-REL-1 | Proposed | Collector bounds |
| CA-FEAT-ING-020 | Third-party adapter SDK | CA-MS-23 | CA-REL-5 | Proposed | — |

## URM: universal resource model

| ID | Feature | Milestone | Release | Status | Basis |
|---|---|---|---|---|---|
| CA-FEAT-URM-001 | Resource identity contract (`car:` identifiers) | CA-MS-03 | CA-REL-0 | Proposed | Evidence identity |
| CA-FEAT-URM-002 | Resource type registry | CA-MS-03 | CA-REL-0 | Proposed | Observation kind registry |
| CA-FEAT-URM-003 | Snapshots and change records | CA-MS-08 | CA-REL-1 | Proposed | Watch and ConfigMap change derivation |
| CA-FEAT-URM-004 | Relationship edges and dependency graph | CA-MS-08 | CA-REL-1 | Proposed | Owner references in pod evidence |
| CA-FEAT-URM-005 | Historical state reconstruction (as-of queries) | CA-MS-08 | CA-REL-1 | Proposed | Time intervals |
| CA-FEAT-URM-006 | Cross-provider identity links | CA-MS-08 | CA-REL-1 | Proposed | — |
| CA-FEAT-URM-007 | Inventory search | CA-MS-08 | CA-REL-1 | Proposed | — |
| CA-FEAT-URM-008 | Inventory and graph UI | CA-MS-08, CA-MS-11 | CA-REL-1 | Proposed | Dashboard topology map |

## INV: investigation

| ID | Feature | Milestone | Release | Status | Basis |
|---|---|---|---|---|---|
| CA-FEAT-INV-001 | Kubernetes change-induced mechanism catalog expansion | CA-MS-09 | CA-REL-1 | Proposed | Catalogs 0.1, 0.2 (2 mechanisms, Internally verified) |
| CA-FEAT-INV-002 | AWS and Azure change mechanisms | CA-MS-09 | CA-REL-1 | Proposed | — |
| CA-FEAT-INV-003 | Symptom registry | CA-MS-09 | CA-REL-1 | Proposed | `SYMPTOM_BY_CONFIG_KEY` |
| CA-FEAT-INV-004 | Alert intake and incident detection | CA-MS-09 | CA-REL-1 | Proposed | — |
| CA-FEAT-INV-005 | Deterministic correlation | CA-MS-09 | CA-REL-1 | Proposed | — |
| CA-FEAT-INV-006 | Cross-scope joins through cited edges | CA-MS-09 | CA-REL-1 | Proposed | Registry-bound joins |
| CA-FEAT-INV-007 | Cross-provider causal chains | CA-MS-25 | CA-REL-6 | Proposed | — |
| CA-FEAT-INV-008 | Abstention guidance (what evidence would resolve it) | CA-MS-09, CA-MS-13 | CA-REL-1 | Proposed | Typed abstention reasons |
| CA-FEAT-INV-009 | Calibrated confidence display | CA-MS-25 | CA-REL-6 | Proposed | — |

## AI: AI-assisted reasoning

| ID | Feature | Milestone | Release | Status | Basis |
|---|---|---|---|---|---|
| CA-FEAT-AI-001 | Model gateway | CA-MS-17 | CA-REL-3 | Proposed | — |
| CA-FEAT-AI-002 | Deterministic validators (citations, fact templates) | CA-MS-17 | CA-REL-3 | Planned | CA-P2-008; issue #7; prototype stub validator |
| CA-FEAT-AI-003 | Local model synthesis | CA-MS-17 | CA-REL-3 | Planned | CA-P2-008; synthesis hard-disabled today |
| CA-FEAT-AI-004 | Hypothesis proposal | CA-MS-17 | CA-REL-3 | Proposed | — |
| CA-FEAT-AI-005 | Validated narrative in reports | CA-MS-17 | CA-REL-3 | Proposed | — |
| CA-FEAT-AI-006 | Natural-language query to typed read-only queries | CA-MS-25 | CA-REL-6 | Proposed | — |
| CA-FEAT-AI-007 | External model routes, each under a CA-DEC-004 approval | CA-MS-25 | CA-REL-6 | Proposed | CA-DEC-004 |
| CA-FEAT-AI-008 | Adversarial AI test corpora | CA-MS-17 | CA-REL-3 | Planned | CA-TEST-SEC-002 to 004 specifications |

## PRD: anomaly and prediction

| ID | Feature | Milestone | Release | Status | Basis |
|---|---|---|---|---|---|
| CA-FEAT-PRD-001 | Metric anomaly detection | CA-MS-24 | CA-REL-6 | Proposed | — |
| CA-FEAT-PRD-002 | Change-risk scoring | CA-MS-24 | CA-REL-6 | Proposed | — |
| CA-FEAT-PRD-003 | Capacity, quota and expiry forecasting | CA-MS-24 | CA-REL-6 | Proposed | — |
| CA-FEAT-PRD-004 | Learned failure prediction | CA-MS-24 | CA-REL-6 | Proposed | — |
| CA-FEAT-PRD-005 | Drift detection against declared desired state | CA-MS-24 | CA-REL-6 | Proposed | — |

## SPM: security posture

| ID | Feature | Milestone | Release | Status | Basis |
|---|---|---|---|---|---|
| CA-FEAT-SPM-001 | Controls catalog and evaluator | CA-MS-15 | CA-REL-3 | Proposed | Mechanism catalog pattern |
| CA-FEAT-SPM-002 | Baseline misconfiguration rules | CA-MS-15 | CA-REL-3 | Proposed | — |
| CA-FEAT-SPM-003 | Provider security findings ingestion | CA-MS-19 | CA-REL-4 | Proposed | — |
| CA-FEAT-SPM-004 | Benchmark packs (CIS) | CA-MS-19 | CA-REL-4 | Proposed | — |
| CA-FEAT-SPM-005 | Exceptions and suppressions | CA-MS-15 | CA-REL-3 | Proposed | — |
| CA-FEAT-SPM-006 | Attack-path analysis | CA-MS-25 | CA-REL-6 | Proposed | — |

## GOV: compliance and governance

| ID | Feature | Milestone | Release | Status | Basis |
|---|---|---|---|---|---|
| CA-FEAT-GOV-001 | Compliance framework mappings | CA-MS-22 | CA-REL-5 | Proposed | — |
| CA-FEAT-GOV-002 | Sealed assessments and auditor evidence export | CA-MS-22 | CA-REL-5 | Proposed | Frozen-input seal |
| CA-FEAT-GOV-003 | Organization-level policies and guardrail drift | CA-MS-22 | CA-REL-5 | Proposed | — |
| CA-FEAT-GOV-004 | Tag governance | CA-MS-22 | CA-REL-5 | Proposed | — |

## FIN: FinOps

| ID | Feature | Milestone | Release | Status | Basis |
|---|---|---|---|---|---|
| CA-FEAT-FIN-001 | Cost ingestion and FOCUS normalization | CA-MS-16 | CA-REL-3 | Proposed | — |
| CA-FEAT-FIN-002 | Attribution rules | CA-MS-16 | CA-REL-3 | Proposed | — |
| CA-FEAT-FIN-003 | Basic waste detectors | CA-MS-16 | CA-REL-3 | Proposed | — |
| CA-FEAT-FIN-004 | Rightsizing and commitment analysis | CA-MS-19 | CA-REL-4 | Proposed | — |
| CA-FEAT-FIN-005 | Cost anomalies | CA-MS-19 | CA-REL-4 | Proposed | — |
| CA-FEAT-FIN-006 | Cost change attribution | CA-MS-19 | CA-REL-4 | Proposed | Engine ordering rules |
| CA-FEAT-FIN-007 | Kubernetes cost allocation | CA-MS-21 | CA-REL-5 | Proposed | — |
| CA-FEAT-FIN-008 | Showback, chargeback and budgets | CA-MS-21 | CA-REL-5 | Proposed | — |
| CA-FEAT-FIN-009 | Cost forecasting | CA-MS-24 | CA-REL-6 | Proposed | — |

## REC: recommendations

| ID | Feature | Milestone | Release | Status | Basis |
|---|---|---|---|---|---|
| CA-FEAT-REC-001 | Recommendation record and engine | CA-MS-20 | CA-REL-4 | Proposed | — |
| CA-FEAT-REC-002 | Explainable risk and blast radius | CA-MS-20 | CA-REL-4 | Proposed | — |
| CA-FEAT-REC-003 | Reliability, performance and availability recommendations | CA-MS-25 | CA-REL-6 | Proposed | — |

## RPT: reporting

| ID | Feature | Milestone | Release | Status | Basis |
|---|---|---|---|---|---|
| CA-FEAT-RPT-001 | Canonical report document and builder | CA-MS-10 | CA-REL-1 | Proposed | CA-FR-012; verified results |
| CA-FEAT-RPT-002 | HTML, Markdown and JSON renderers | CA-MS-10 | CA-REL-1 | Proposed | — |
| CA-FEAT-RPT-003 | PDF renderer, isolated | CA-MS-10 | CA-REL-1 | Proposed | Headless Chromium used in browser tests |
| CA-FEAT-RPT-004 | CSV and XLSX export | CA-MS-20 | CA-REL-4 | Proposed | — |
| CA-FEAT-RPT-005 | Incident RCA report | CA-MS-10 | CA-REL-1 | Proposed | Disabled Reports view |
| CA-FEAT-RPT-006 | Executive summary | CA-MS-12 | CA-REL-2 | Proposed | — |
| CA-FEAT-RPT-007 | Change-impact and infrastructure health reports | CA-MS-20 | CA-REL-4 | Proposed | — |
| CA-FEAT-RPT-008 | Security and FinOps reports | CA-MS-15 | CA-REL-3 | Proposed | — |
| CA-FEAT-RPT-009 | Compliance and predictive-risk reports | CA-MS-22, CA-MS-24 | CA-REL-5 | Proposed | — |
| CA-FEAT-RPT-010 | Scheduling and distribution | CA-MS-20 | CA-REL-4 | Proposed | — |
| CA-FEAT-RPT-011 | Branding and templates | CA-MS-20 | CA-REL-4 | Proposed | — |
| CA-FEAT-RPT-012 | Report signing and offline verification | CA-MS-10 | CA-REL-1 | Proposed | Result digests |

## REM: remediation

| ID | Feature | Milestone | Release | Status | Basis |
|---|---|---|---|---|---|
| CA-FEAT-REM-001 | Action catalog | CA-MS-19 | CA-REL-4 | Proposed | — |
| CA-FEAT-REM-002 | Typed plans, previews and blast radius | CA-MS-19 | CA-REL-4 | Proposed | — |
| CA-FEAT-REM-003 | Export-only remediation (IaC pull requests, runbooks, tickets) | CA-MS-19 | CA-REL-4 | Proposed | — |
| CA-FEAT-REM-004 | Approval service bound to plan digest | CA-MS-26 | CA-REL-7 | Proposed | — |
| CA-FEAT-REM-005 | Executor with short-lived plan-scoped write credentials | CA-MS-26 | CA-REL-7 | Proposed | — |
| CA-FEAT-REM-006 | Recovery verification and rollback | CA-MS-26 | CA-REL-7 | Proposed | — |
| CA-FEAT-REM-007 | Emergency stop and revocation | CA-MS-26 | CA-REL-7 | Proposed | — |
| CA-FEAT-REM-008 | Policy pre-authorized low-risk autonomy | CA-MS-27 | CA-REL-7 | Proposed | — |

## ENT: enterprise platform

| ID | Feature | Milestone | Release | Status | Basis |
|---|---|---|---|---|---|
| CA-FEAT-ENT-001 | Public API v1, authenticated, non-loopback, read-only | CA-MS-11 | CA-REL-1 | Proposed | Loopback API (Internally verified) |
| CA-FEAT-ENT-002 | Web UI v1 | CA-MS-11 | CA-REL-1 | Proposed | Dashboard (Internally verified) |
| CA-FEAT-ENT-003 | OIDC SSO | CA-MS-18 | CA-REL-3 | Proposed | — |
| CA-FEAT-ENT-004 | RBAC roles and scopes | CA-MS-18 | CA-REL-3 | Proposed | Per-run grants |
| CA-FEAT-ENT-005 | Multi-tenancy with RLS and per-tenant keys | CA-MS-18 | CA-REL-3 | Proposed | FND-009 |
| CA-FEAT-ENT-006 | Organization administration | CA-MS-18 | CA-REL-3 | Proposed | — |
| CA-FEAT-ENT-007 | SAML and SCIM | CA-MS-21 | CA-REL-5 | Proposed | — |
| CA-FEAT-ENT-008 | Custom roles and attribute-based scopes | CA-MS-21 | CA-REL-5 | Proposed | — |
| CA-FEAT-ENT-009 | Data residency regions | CA-MS-21 | CA-REL-5 | Proposed | — |
| CA-FEAT-ENT-010 | Customer-managed keys | CA-MS-21 | CA-REL-5 | Proposed | — |
| CA-FEAT-ENT-011 | Single-node self-hosted installer | CA-MS-11, CA-MS-12 | CA-REL-1 | Proposed | `db/test/compose.yaml` pattern |
| CA-FEAT-ENT-012 | Enterprise HA self-hosted distribution | CA-MS-21 | CA-REL-5 | Proposed | — |
| CA-FEAT-ENT-013 | Outbound integrations (chat, ticketing, paging, SIEM) | CA-MS-20 | CA-REL-4 | Proposed | — |
| CA-FEAT-ENT-014 | Signed webhooks | CA-MS-20 | CA-REL-4 | Proposed | — |
| CA-FEAT-ENT-015 | HA, backup and disaster recovery | CA-MS-12, CA-MS-19 | CA-REL-2 | Proposed | — |
| CA-FEAT-ENT-016 | Terraform provider and CLI | CA-MS-21 | CA-REL-5 | Proposed | — |

## COM: commercial

| ID | Feature | Milestone | Release | Status | Basis |
|---|---|---|---|---|---|
| CA-FEAT-COM-001 | Licence enforcement | CA-MS-19 | CA-REL-4 | Proposed | — |
| CA-FEAT-COM-002 | Metering | CA-MS-19 | CA-REL-4 | Proposed | — |
| CA-FEAT-COM-003 | Billing integration | CA-MS-19 | CA-REL-4 | Proposed | — |
| CA-FEAT-COM-004 | Release channels and signed releases | CA-MS-19 | CA-REL-4 | Proposed | FND-006 |
| CA-FEAT-COM-005 | Support tooling and break-glass access | CA-MS-19 | CA-REL-4 | Proposed | — |
| CA-FEAT-COM-006 | Trust documentation (DPA, sub-processors, security overview, disclosure policy) | CA-MS-12 | CA-REL-2 | Proposed | SECURITY.md draft |

## PSEC: platform security

| ID | Feature | Milestone | Release | Status | Basis |
|---|---|---|---|---|---|
| CA-FEAT-PSEC-001 | Platform threat model with PTB boundaries | CA-MS-04 | CA-REL-0 | Proposed | Threat model, Phase 1C security |
| CA-FEAT-PSEC-002 | Adapter permission tests in sandbox accounts | CA-MS-06 | CA-REL-1 | Proposed | kind real-token 403 tests |
| CA-FEAT-PSEC-003 | Tenant isolation test suite | CA-MS-18 | CA-REL-3 | Proposed | — |
| CA-FEAT-PSEC-004 | External penetration tests | CA-MS-12 | CA-REL-2 | Proposed | — |
| CA-FEAT-PSEC-005 | Vulnerability disclosure policy | CA-MS-04 | CA-REL-0 | Proposed | SECURITY.md (no channel) |
| CA-FEAT-PSEC-006 | SOC 2 Type I readiness | CA-MS-19 | CA-REL-4 | Proposed | — |
| CA-FEAT-PSEC-007 | Signing keys in a KMS | CA-MS-10 | CA-REL-1 | Proposed | — |

## Status summary

| Status | Count |
|---|---|
| Partially implemented | 1 |
| Blocked | 5 |
| Not started | 1 |
| Planned | 8 |
| Proposed | 129 |
| **Total** | **144** |

No feature in this catalog is Implemented or Internally verified as a whole. The existing Internally verified capabilities are listed in [CURRENT-STATE](CURRENT-STATE.md) and are the **basis** that features extend.
