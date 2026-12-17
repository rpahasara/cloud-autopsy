# Feature catalog

**Status: PROPOSED.** This is the single source for feature IDs, feature status and milestone assignment. Statuses use the [README](README.md) vocabulary; they were assigned at baseline `72dac11` and are updated by each milestone with dated, cited evidence.
- "Proposed" means the feature is introduced by this package.
- "Planned" means it already appears in a recorded plan or backlog.
- "Blocked" names its blocker.

The "Basis" column cites existing code or records a feature extends; "—" means new.

Requirement traces, acceptance criteria, verification methods and feature dependencies are in [TRACEABILITY](TRACEABILITY.md). Requirements are in [PRODUCT-REQUIREMENTS](PRODUCT-REQUIREMENTS.md). Milestones and releases are in [MASTER-ROADMAP](MASTER-ROADMAP.md).

**Revision 2.** Feature IDs from revision 1 are unchanged. Revision 2 adds the MON area, CA-FEAT-EVL-011, INV-010, REC-004, REC-005, RPT-013 to RPT-015, ENT-017 to ENT-019 and COM-007, and reassigns some features to new milestones and releases ([MASTER-ROADMAP §9](MASTER-ROADMAP.md#revision-2-changes)).

## FND: foundation and governance

| ID | Feature | Milestone | Release | Status | Basis |
|---|---|---|---|---|---|
| CA-FEAT-FND-001 | Record reconciliation: status addenda, issue triage, SECURITY.md visibility correction; integration records for PRs #50 to #53 only if the owner authorizes them | CA-MS-00 | CA-REL-0 | Implemented (completed with CA-MS-00, PR #55, `aa974a3`) | [CURRENT-STATE §5](CURRENT-STATE.md); [CA-MS-00 record](../platform/ca-ms-00/README.md#completion) |
| CA-FEAT-FND-002 | Governance closeout: CA-DEC-008 authorities, CA-PAD and CA-OD dispositions, charter amendment | CA-MS-01 | CA-REL-0 | Partially implemented: Stage 1 owner dispositions recorded 2026-12-09 and integrated (PR #56, `e98b59e`); Stage 2 outstanding; Stage 2 specialist dispositions outstanding | CA-DEC-008 (Proposed); [CA-MS-01 record](../platform/ca-ms-01/README.md) |
| CA-FEAT-FND-003 | Product licence and distribution decision | CA-MS-01 | CA-REL-0 | Blocked: D2 deferred until qualified licensing and legal review (owner disposition E-2, 2026-12-09, integrated via PR #56); CA-OD-002 direction approved | CA-P2-001/D2 (open); [licensing package](../platform/ca-ms-01/licensing-distribution.md) |
| CA-FEAT-FND-004 | Tiered dependency policy with per-tier import allowlists | CA-MS-01 | CA-REL-0 | Partially implemented: tiered policy framework approved (E-3, 2026-12-09) and integrated (PR #56); per-tier enforcement planned in CA-MS-03 and CA-MS-04; no dependency admitted | `tools/supply_chain/supply_chain.py` import allowlist; [tiered policy](../platform/ca-ms-01/dependency-policy.md) |
| CA-FEAT-FND-005 | Licence reviews and advisory scanning | CA-MS-01, CA-MS-04 | CA-REL-0 | Partially implemented, integrated (PR #59, `0f877e6`, 2026-12-13): advisory-evidence states that never report missing, failed or stale evidence as clean; non-required synthetic-fixture classification job; scanners dispositioned for E-1 (2026-12-11); after the owner's restricted licence exception (B-12), pip-audit and OSV-Scanner were evaluated on synthetic fixtures (AT-23) and Gitleaks on a synthetic history (AT-24), evaluation only, nothing admitted; AC-1 (scanning in CI) not met and needs an owner disposition (CA-MS-04 exit matrix); licence reviews still blocked (licensing reviewer unappointed; D6). Owner disposition 2026-12-13: AC-1/AT-23 deferred to a scanner-admission and CI-enforcement GO, to be resolved before CA-REL-0 acceptance; AT-23 not met as specified ([D1](../platform/ca-ms-04/owner-dispositions.md#d1)). | CA-P2-001/D6, D7 |
| CA-FEAT-FND-006 | Build provenance and artifact signing | CA-MS-04 | CA-REL-0 | Partially implemented, integrated (PR #59, `0f877e6`, 2026-12-13): reproducible synthetic source artifact with unsigned provenance and source-SBOM digest; signature policy shown with ephemeral OpenSSL keys (evaluation only); Cosign 3.1.6 evaluated offline on a synthetic artifact under the restricted licence exception (AT-25 Cosign part), and image and source SBOMs produced with Syft 1.57.2 (TR-05), evaluation only; no release signed; AC-2 needs an owner disposition (CA-MS-04 exit matrix). Owner disposition 2026-12-13: production signing deferred to the first release-artifact gate (CA-FEAT-COM-004, D9); no unsigned artifact may be represented as signed ([D2](../platform/ca-ms-04/owner-dispositions.md#d2)). | CA-P2-001/D9 |
| CA-FEAT-FND-007 | Platform module structure and process roles | CA-MS-03 | CA-REL-0 | Internally verified, integrated (PR #57, `b71e41c`): module boundaries enforced by `supply_chain.py` `layers`; separately runnable `api`, `worker` and `relay` process roles with their own database roles, bounded polling and controlled shutdown; no deployment manifests or orchestration ([record](../platform/ca-ms-03/implementation-record.md#fnd-007)) | `src/cloud_autopsy` packages |
| CA-FEAT-FND-008 | PostgreSQL job queue and outbox | CA-MS-03 | CA-REL-0 | Internally verified, integrated (PR #57, `b71e41c`): PostgreSQL queue and outbox, at-least-once, lease linearization at the row trigger, real-PostgreSQL CI tests including crash recovery with SIGKILLed worker and relay processes; exactly-once not claimed ([record](../platform/ca-ms-03/implementation-record.md#fnd-008)) | — |
| CA-FEAT-FND-009 | Tenant-aware schema foundation with row-level security as one isolation layer | CA-MS-03 | CA-REL-0 | Internally verified, integrated (PR #57, `b71e41c`): migration 0011 schema `ca_platform` with forced row-level security and four roles; existing `ca` schema not tenant-keyed ([record](../platform/ca-ms-03/implementation-record.md#fnd-009)) | Migrations 0001 to 0010, ten roles |
| CA-FEAT-FND-010 | Database TLS and data classification beyond `synthetic` | CA-MS-04 | CA-REL-0 | Partially implemented, integrated (PR #59, `0f877e6`, 2026-12-13): verified TLS in secure mode, no plaintext fallback (AT-08, AT-08b); classification beyond `synthetic` not started. Owner disposition 2026-12-13: classification deferred to the first milestone requesting non-synthetic data, and established before acquisition ([D6](../platform/ca-ms-04/owner-dispositions.md#d6)). | `data_classification` table |
| CA-FEAT-FND-011 | Platform observability (logs, metrics, traces of the platform) | CA-MS-03 | CA-REL-0 | Partially implemented, integrated (PR #57, `b71e41c`): in-process logs, metrics and trace context with redaction for the worker, adapter runtime, relay, API and collector, with bounded label cardinality; external exporters deferred to CA-MS-14 by owner disposition ([record](../platform/ca-ms-03/implementation-record.md#fnd-011)) | API access log discipline |
| CA-FEAT-FND-012 | Retention, purge and tombstones | CA-MS-04 | CA-REL-0 | Implemented for the existing store (migration `0014`), integrated (PR #59, `0f877e6`, 2026-12-13); provisional retention values (CA-DEC-005 Proposed); not specialist-accepted. Tier 1 scope accepted in principle 2026-12-13; D-03 and CA-DEC-005 retained. | CA-DEC-005, CA-P2-006 gap; roles `ca_lifecycle` exist without grants |
| CA-FEAT-FND-013 | Platform audit log | CA-MS-04 | CA-REL-0 | Implemented (migration `0013`), integrated (PR #59, `0f877e6`, 2026-12-13); no external trusted checkpoint; not specialist-accepted. Tier 1 scope accepted in principle 2026-12-13; D-02 retained. | CA-SEC-008; kit attempt log pattern |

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
| CA-FEAT-EVL-008 | Sandbox cloud-account test harness (validation layer V3) | CA-MS-06 | CA-REL-1 | Proposed (owner disposition 2026-12-17: stays Proposed; [CA-MS-06](../platform/ca-ms-06/stage1-review-corrections.md#classifications)) | kind CI jobs |
| CA-FEAT-EVL-009 | Design-partner shadow-mode programme (validation layer V6) | CA-MS-13 | CA-REL-2 | Proposed | — |
| CA-FEAT-EVL-010 | Calibration and operational quality monitoring (validation layer V7) | CA-MS-19 | CA-REL-4 | Proposed | — |
| CA-FEAT-EVL-011 | Independent evaluation of the commercial mechanism catalog | CA-MS-33 | CA-REL-4 | Blocked (same prerequisites as EVL-006) | CA-P2-007c protocol discipline |

## ING: integration and ingestion

| ID | Feature | Milestone | Release | Status | Basis |
|---|---|---|---|---|---|
| CA-FEAT-ING-001 | Adapter protocol 0.1 and manifest | CA-MS-03 | CA-REL-0 | Implemented, integrated (PR #57, `b71e41c`): `ca-adapter-protocol/0.1` with synthetic adapters only ([record](../platform/ca-ms-03/implementation-record.md#ing-001)) | Acquisition-batch contract |
| CA-FEAT-ING-002 | Credential broker (short-lived, scoped) | CA-MS-06 | CA-REL-1 | Partially implemented (synthetic credential-broker contract and reference behaviour only; no live credential issuance; integrated in PR #63, `b9292b3`) ([CA-MS-06](../platform/ca-ms-06/stage1-review-corrections.md#classifications); [integration record](../platform/ca-ms-06/integration-record.md)) | — |
| CA-FEAT-ING-003 | Adapter sandbox runtime | CA-MS-03 | CA-REL-0 | Partially implemented, integrated (PR #57, `b71e41c`): separate-process runtime with bounded total runtime, POSIX only (Windows unsupported; development opt-in only); OS identity, network isolation, filesystem confinement and escape verification deferred to CA-MS-04 by owner disposition; not a security sandbox ([record](../platform/ca-ms-03/implementation-record.md#ing-003)). CA-MS-04 (integrated (PR #59, `0f877e6`, 2026-12-13)): first-party isolation prototype approved by the owner (2026-12-13) for restricted synthetic internal engineering only; D-01 a mandatory blocker for every Tier 2 and Tier 3 authorization; E-3 not approved ([D5](../platform/ca-ms-04/owner-dispositions.md#d5)). | Kit's separate-OS-user execution pattern |
| CA-FEAT-ING-004 | Kubernetes collector refactored as the first adapter | CA-MS-05 | CA-REL-1 | Partially implemented, integrated on `main` 2026-12-15 by PR #60, merge `72193a6` (before that pending integration on draft PR #60; reclassified 2026-12-14 from Implemented because one acceptance criterion is not met): k8s-core adapter on additive `ca-adapter-protocol/0.2`, registry and manifest pinned by digest, platform-side validation before persistence, integrated with job processing; unit, adversarial, runtime, PostgreSQL and disposable kind tests of the adapter path. Not met: recordings 0.1 to 0.8 "through the adapter" (they stay with the unchanged, Internally verified collector); deferred-scope proposal approved by the owner 2026-12-14 and assigned to a dedicated CA-MS-05 follow-up GO as G13, mandatory before real Kubernetes adapter integration ([record](../platform/ca-ms-05/README.md#gpt-005)). G13 follow-up (2026-12-15, separate draft PR, not integrated): the parity-equal acquisition rules now have one shared implementation used by the collector and the adapter; recordings through the adapter are blocked within that bounded refactoring, so the criterion stays unmet and the status unchanged ([G13 record](../platform/ca-ms-05/g13-shared-acquisition.md#g13-decisions)); corrections GO (same draft PR): G13-GPT-001, G13-F3 and PD-7 corrected, G13-F5 recorded, recording options design-only ([§12](../platform/ca-ms-05/g13-shared-acquisition.md#g13-corrections)); criterion and status unchanged; final corrections GO (same draft PR): G13-F5 and G13-GPT-002 corrected, G13-F6 recorded, Option C adopted as direction in [CA-DEC-009](../architecture/adr/CA-DEC-009.md) with replacement criteria R-A to R-F recorded ([revision](../platform/ca-ms-05/g13-criterion-revision.md)), not implemented; status unchanged (Partially implemented); integration-readiness GO (same draft PR): G13-F6 corrected, G13-F7 recorded, replay deferred to a follow-up PR ([§14](../platform/ca-ms-05/g13-shared-acquisition.md#g13-integration-readiness)); status unchanged; G13 follow-up integrated on `main` 2026-12-17 by PR #61, merge `464624d` ([§15](../platform/ca-ms-05/g13-shared-acquisition.md#g13-integration)); G13 open, G13-F7 open; status unchanged | `src/cloud_autopsy/collector` |
| CA-FEAT-ING-005 | Kubernetes real clusters and core types | CA-MS-05 | CA-REL-1 | Internally verified within the approved fixture and disposable-cluster scope, integrated on `main` 2026-12-15 by PR #60, merge `72193a6` (before that pending integration; owner classification 2026-12-14; draft PR #60): eight types added to Pods, Deployments and ReplicaSets at C1 to C3, fixture verified and, through the adapter path, disposable-cluster verified on kind v1.37.0 with real-token 403 tests (owner-approved `k8s-adapter-kind` job, G2 closed 2026-12-14); real clusters and other versions outstanding (G1, G3) | `LIST_PATHS` |
| CA-FEAT-ING-006 | In-cluster agent, outbound-only | CA-MS-05 | CA-REL-1 | Partially implemented, integrated on `main` 2026-12-15 by PR #60, merge `72193a6` (before that pending integration on draft PR #60): outbound-only agent bound to its tenant and binding, with assignment checks before acquisition, typed platform refusals, mTLS, bounded transfer and backoff in loopback mode, verified with mocks and ephemeral certificates; in-memory gateway model; loopback-only agent foundation; in-cluster mode and enrolment designed and refused (G4, G5, G11) | — |
| CA-FEAT-ING-007 | AWS adapter, MVP categories | CA-MS-06 | CA-REL-1 | Partially implemented (synthetic EC2 adapter scope only; no sandbox verification; integrated in PR #63, `b9292b3`) ([CA-MS-06](../platform/ca-ms-06/stage1-review-corrections.md#classifications); [integration record](../platform/ca-ms-06/integration-record.md)) | — |
| CA-FEAT-ING-008 | AWS change events and actors (CloudTrail, EventBridge) | CA-MS-06 | CA-REL-1 | Partially implemented (synthetic CloudTrail changes without actor and interval representation; integrated in PR #63, `b9292b3`) ([CA-MS-06](../platform/ca-ms-06/stage1-review-corrections.md#classifications); [integration record](../platform/ca-ms-06/integration-record.md)) | — |
| CA-FEAT-ING-009 | Azure adapter, MVP categories | CA-MS-07 | CA-REL-1 | Proposed | — |
| CA-FEAT-ING-010 | Azure change events and actors (Activity Log, Event Grid) | CA-MS-07 | CA-REL-1 | Proposed | — |
| CA-FEAT-ING-011 | GCP adapter | CA-MS-14 | CA-REL-5 | Proposed | — |
| CA-FEAT-ING-012 | GCP change events and actors (Cloud Audit Logs) | CA-MS-14 | CA-REL-5 | Proposed | — |
| CA-FEAT-ING-013 | Observability query adapters (Prometheus, Loki, CloudWatch, Azure Monitor, Cloud Monitoring) | CA-MS-14 | CA-REL-5 | Proposed | `prometheus` and `loki` source kinds registered, no collector |
| CA-FEAT-ING-014 | Cost export adapters | CA-MS-16 | CA-REL-5 | Proposed | — |
| CA-FEAT-ING-015 | Customer-side edge collector | CA-MS-18 | CA-REL-5 | Proposed | — |
| CA-FEAT-ING-016 | Oracle Cloud adapter | CA-MS-23 | CA-REL-6 | Proposed | — |
| CA-FEAT-ING-017 | Private cloud adapters (vSphere, OpenStack) | CA-MS-23 | CA-REL-6 | Proposed | — |
| CA-FEAT-ING-018 | On-premises host agent | CA-MS-23 | CA-REL-6 | Proposed | — |
| CA-FEAT-ING-019 | Scheduler, throttling, backpressure, fair scheduling | CA-MS-05 | CA-REL-1 | Internally verified within the approved single-process scheduling and PostgreSQL scope, integrated on `main` 2026-12-15 by PR #60, merge `72193a6` (before that pending integration; owner classification 2026-12-14; draft PR #60): scheduler on the PostgreSQL queue with two-phase emission, Retry-After, retry budgets enforced in the worker and queue path with a retry-admission deadline, backpressure for scheduled and targeted work, fairness and duplicate suppression; unit and PostgreSQL tests; limits are in-process; production-scale load and distributed limits outstanding (G6, G12) | Collector bounds |
| CA-FEAT-ING-020 | Third-party adapter SDK | CA-MS-23 | CA-REL-6 | Proposed | — |

## URM: universal resource model

| ID | Feature | Milestone | Release | Status | Basis |
|---|---|---|---|---|---|
| CA-FEAT-URM-001 | Resource identity contract (`car:` identifiers) | CA-MS-03 | CA-REL-0 | Implemented, integrated (PR #57, `b71e41c`): `ca-resource-identity/0.1` with synthetic vectors and an independent checker ([record](../platform/ca-ms-03/implementation-record.md#urm-001)) | Evidence identity |
| CA-FEAT-URM-002 | Resource type registry | CA-MS-03 | CA-REL-0 | Implemented, integrated (PR #57, `b71e41c`): `ca-resource-registry/0.1`, 11 synthetic type entries, declared capabilities only ([record](../platform/ca-ms-03/implementation-record.md#urm-002)) | Observation kind registry |
| CA-FEAT-URM-003 | Snapshots and change records | CA-MS-08 | CA-REL-1 | Proposed | Watch and ConfigMap change derivation |
| CA-FEAT-URM-004 | Relationship edges and dependency graph | CA-MS-08 | CA-REL-1 | Proposed | Owner references in pod evidence |
| CA-FEAT-URM-005 | Historical state reconstruction (as-of queries) | CA-MS-08 | CA-REL-1 | Proposed | Time intervals |
| CA-FEAT-URM-006 | Cross-provider identity links | CA-MS-08 | CA-REL-1 | Proposed | — |
| CA-FEAT-URM-007 | Inventory search | CA-MS-08 | CA-REL-1 | Proposed | — |
| CA-FEAT-URM-008 | Inventory and graph UI | CA-MS-11 | CA-REL-1 | Proposed | Dashboard topology map |

## MON: monitoring and alerting

| ID | Feature | Milestone | Release | Status | Basis |
|---|---|---|---|---|---|
| CA-FEAT-MON-001 | Health signal catalog and deterministic health states | CA-MS-28 | CA-REL-1 | Proposed | Typed outcomes and completeness classification in the collector |
| CA-FEAT-MON-002 | Availability, freshness and stale-data indicators | CA-MS-28 | CA-REL-1 | Proposed | Coverage claims and gaps in evidence contracts |
| CA-FEAT-MON-003 | Significant-change alert rules | CA-MS-28 | CA-REL-1 | Proposed | Change derivation |
| CA-FEAT-MON-004 | Alert notifications (in-app and signed webhook) | CA-MS-28 | CA-REL-1 | Proposed | — |
| CA-FEAT-MON-005 | Infrastructure health dashboard | CA-MS-11 | CA-REL-1 | Proposed | Dashboard (Internally verified) |

## INV: investigation and incidents

| ID | Feature | Milestone | Release | Status | Basis |
|---|---|---|---|---|---|
| CA-FEAT-INV-001 | Kubernetes change-induced mechanism catalog expansion | CA-MS-09 | CA-REL-1 | Proposed | Catalogs 0.1, 0.2 (2 mechanisms, Internally verified) |
| CA-FEAT-INV-002 | AWS and Azure change mechanisms | CA-MS-09 | CA-REL-1 | Proposed | — |
| CA-FEAT-INV-003 | Symptom registry | CA-MS-09 | CA-REL-1 | Proposed | `SYMPTOM_BY_CONFIG_KEY` |
| CA-FEAT-INV-004 | Alert intake and incident detection | CA-MS-09 | CA-REL-1 | Proposed | — |
| CA-FEAT-INV-005 | Deterministic correlation | CA-MS-09 | CA-REL-1 | Proposed | — |
| CA-FEAT-INV-006 | Cross-scope joins through cited edges | CA-MS-09 | CA-REL-1 | Proposed | Registry-bound joins |
| CA-FEAT-INV-007 | Cross-provider causal chains | CA-MS-25 | CA-REL-7 | Proposed | — |
| CA-FEAT-INV-008 | Abstention guidance (what evidence would resolve it) | CA-MS-09, CA-MS-13 | CA-REL-1 | Proposed | Typed abstention reasons |
| CA-FEAT-INV-009 | Calibrated confidence display | CA-MS-25 | CA-REL-7 | Proposed | — |
| CA-FEAT-INV-010 | Incident lifecycle | CA-MS-29 | CA-REL-1 | Proposed | — |

## REC: recommendations

| ID | Feature | Milestone | Release | Status | Basis |
|---|---|---|---|---|---|
| CA-FEAT-REC-001 | Recommendation record and engine | CA-MS-29 | CA-REL-1 | Proposed | Mechanism catalog pattern |
| CA-FEAT-REC-002 | Explainable risk and blast radius | CA-MS-29 | CA-REL-1 | Proposed | — |
| CA-FEAT-REC-003 | Reliability, performance and availability recommendations (advanced) | CA-MS-25 | CA-REL-7 | Proposed | — |
| CA-FEAT-REC-004 | Deterministic corrective and preventive recommendation rules for MVP mechanisms | CA-MS-29 | CA-REL-1 | Proposed | Mechanism catalogs 0.1, 0.2 |
| CA-FEAT-REC-005 | AI-generated recommendation proposals, validated and labelled | CA-MS-25 | CA-REL-7 | Proposed | — |

## RPT: reporting

| ID | Feature | Milestone | Release | Status | Basis |
|---|---|---|---|---|---|
| CA-FEAT-RPT-001 | Canonical report document and builder | CA-MS-10 | CA-REL-1 | Proposed | CA-FR-012; verified results |
| CA-FEAT-RPT-002 | HTML, Markdown and JSON renderers | CA-MS-10 | CA-REL-1 | Proposed | — |
| CA-FEAT-RPT-003 | PDF renderer, isolated, without network | CA-MS-10 | CA-REL-1 | Proposed | Headless Chromium used in browser tests |
| CA-FEAT-RPT-004 | CSV and XLSX export | CA-MS-20 | CA-REL-5 | Proposed | — |
| CA-FEAT-RPT-005 | Incident RCA report (on demand) | CA-MS-10 | CA-REL-1 | Proposed | Disabled Reports view |
| CA-FEAT-RPT-006 | Executive summary | CA-MS-12 | CA-REL-2 | Proposed | — |
| CA-FEAT-RPT-007 | Change-impact and infrastructure health reports | CA-MS-10 | CA-REL-1 | Proposed | — |
| CA-FEAT-RPT-008 | Security and FinOps reports | CA-MS-15, CA-MS-16 | CA-REL-5 | Proposed | — |
| CA-FEAT-RPT-009 | Compliance and predictive-risk reports | CA-MS-22, CA-MS-24 | CA-REL-6 | Proposed | — |
| CA-FEAT-RPT-010 | Scheduling and distribution | CA-MS-20 | CA-REL-5 | Proposed | — |
| CA-FEAT-RPT-011 | Branding and templates | CA-MS-20 | CA-REL-5 | Proposed | — |
| CA-FEAT-RPT-012 | Canonical document signing and offline verification | CA-MS-10 | CA-REL-1 | Proposed | Result digests |
| CA-FEAT-RPT-013 | Signed export manifest: per-artifact hashes, template and renderer version binding | CA-MS-10 | CA-REL-1 | Proposed | Result digests |
| CA-FEAT-RPT-014 | Audience-specific redacted report versions | CA-MS-12 | CA-REL-2 | Proposed | — |
| CA-FEAT-RPT-015 | Report retention, access revocation and deletion | CA-MS-12 | CA-REL-2 | Proposed | CA-DEC-005 (Proposed) |

## AI: AI-assisted reasoning

| ID | Feature | Milestone | Release | Status | Basis |
|---|---|---|---|---|---|
| CA-FEAT-AI-001 | Model gateway | CA-MS-17 | CA-REL-5 | Proposed | — |
| CA-FEAT-AI-002 | Deterministic validators (citations, fact templates) | CA-MS-17 | CA-REL-5 | Planned | CA-P2-008; issue #7; prototype stub validator |
| CA-FEAT-AI-003 | Local model synthesis | CA-MS-17 | CA-REL-5 | Planned | CA-P2-008; synthesis hard-disabled today |
| CA-FEAT-AI-004 | Hypothesis proposal | CA-MS-17 | CA-REL-5 | Proposed | — |
| CA-FEAT-AI-005 | Validated narrative in reports | CA-MS-17 | CA-REL-5 | Proposed | — |
| CA-FEAT-AI-006 | Natural-language query to typed read-only queries | CA-MS-25 | CA-REL-7 | Proposed | — |
| CA-FEAT-AI-007 | External model routes, each under a CA-DEC-004 approval and tenant opt-in | CA-MS-25 | CA-REL-7 | Proposed | CA-DEC-004 |
| CA-FEAT-AI-008 | Adversarial AI test corpora | CA-MS-17 | CA-REL-5 | Planned | CA-TEST-SEC-002 to 004 specifications |

## PRD: anomaly detection and prediction

| ID | Feature | Milestone | Release | Status | Basis |
|---|---|---|---|---|---|
| CA-FEAT-PRD-001 | Metric anomaly detection | CA-MS-24 | CA-REL-7 | Proposed | — |
| CA-FEAT-PRD-002 | Change-risk scoring | CA-MS-24 | CA-REL-7 | Proposed | — |
| CA-FEAT-PRD-003 | Capacity, quota and expiry forecasting | CA-MS-24 | CA-REL-7 | Proposed | — |
| CA-FEAT-PRD-004 | Learned failure prediction | CA-MS-24 | CA-REL-7 | Proposed | — |
| CA-FEAT-PRD-005 | Drift detection against declared desired state | CA-MS-24 | CA-REL-7 | Proposed | — |

## SPM: security posture

| ID | Feature | Milestone | Release | Status | Basis |
|---|---|---|---|---|---|
| CA-FEAT-SPM-001 | Controls catalog and evaluator | CA-MS-15 | CA-REL-5 | Proposed | Mechanism catalog pattern |
| CA-FEAT-SPM-002 | Baseline misconfiguration rules | CA-MS-15 | CA-REL-5 | Proposed | — |
| CA-FEAT-SPM-003 | Provider security findings ingestion | CA-MS-15 | CA-REL-5 | Proposed | — |
| CA-FEAT-SPM-004 | Benchmark packs (CIS) | CA-MS-15 | CA-REL-5 | Proposed | — |
| CA-FEAT-SPM-005 | Exceptions and suppressions | CA-MS-15 | CA-REL-5 | Proposed | — |
| CA-FEAT-SPM-006 | Attack-path analysis | CA-MS-25 | CA-REL-7 | Proposed | — |

## GOV: compliance and governance

| ID | Feature | Milestone | Release | Status | Basis |
|---|---|---|---|---|---|
| CA-FEAT-GOV-001 | Compliance framework mappings | CA-MS-22 | CA-REL-6 | Proposed | — |
| CA-FEAT-GOV-002 | Sealed assessments and auditor evidence export | CA-MS-22 | CA-REL-6 | Proposed | Frozen-input seal |
| CA-FEAT-GOV-003 | Organization-level policies and guardrail drift | CA-MS-22 | CA-REL-6 | Proposed | — |
| CA-FEAT-GOV-004 | Tag governance | CA-MS-22 | CA-REL-6 | Proposed | — |

## FIN: FinOps

| ID | Feature | Milestone | Release | Status | Basis |
|---|---|---|---|---|---|
| CA-FEAT-FIN-001 | Cost ingestion and FOCUS normalization | CA-MS-16 | CA-REL-5 | Proposed | — |
| CA-FEAT-FIN-002 | Attribution rules | CA-MS-16 | CA-REL-5 | Proposed | — |
| CA-FEAT-FIN-003 | Basic waste detectors | CA-MS-16 | CA-REL-5 | Proposed | — |
| CA-FEAT-FIN-004 | Rightsizing and commitment analysis | CA-MS-16 | CA-REL-5 | Proposed | — |
| CA-FEAT-FIN-005 | Cost anomalies | CA-MS-16 | CA-REL-5 | Proposed | — |
| CA-FEAT-FIN-006 | Cost change attribution | CA-MS-16 | CA-REL-5 | Proposed | Engine ordering rules |
| CA-FEAT-FIN-007 | Kubernetes cost allocation | CA-MS-16 | CA-REL-5 | Proposed | — |
| CA-FEAT-FIN-008 | Showback, chargeback and budgets | CA-MS-16 | CA-REL-5 | Proposed | — |
| CA-FEAT-FIN-009 | Cost forecasting | CA-MS-24 | CA-REL-7 | Proposed | — |

## REM: remediation

| ID | Feature | Milestone | Release | Status | Basis |
|---|---|---|---|---|---|
| CA-FEAT-REM-001 | Action catalog | CA-MS-31 | CA-REL-5 | Proposed | — |
| CA-FEAT-REM-002 | Typed plans, previews and blast radius | CA-MS-31 | CA-REL-5 | Proposed | — |
| CA-FEAT-REM-003 | Export-only remediation (IaC pull requests, runbooks, tickets) | CA-MS-31 | CA-REL-5 | Proposed | — |
| CA-FEAT-REM-004 | Approval service bound to plan digest | CA-MS-26 | CA-REL-8 | Proposed | — |
| CA-FEAT-REM-005 | Executor with short-lived plan-scoped write credentials | CA-MS-26 | CA-REL-8 | Proposed | — |
| CA-FEAT-REM-006 | Recovery verification and conditional rollback | CA-MS-26 | CA-REL-8 | Proposed | — |
| CA-FEAT-REM-007 | Emergency stop and revocation | CA-MS-26 | CA-REL-8 | Proposed | — |
| CA-FEAT-REM-008 | Policy pre-authorized low-risk autonomy | CA-MS-27 | CA-REL-8 | Proposed | — |

## ENT: enterprise platform

| ID | Feature | Milestone | Release | Status | Basis |
|---|---|---|---|---|---|
| CA-FEAT-ENT-001 | Product API v1, authenticated, non-loopback, read-only | CA-MS-11 | CA-REL-1 | Proposed | Loopback API (Internally verified) |
| CA-FEAT-ENT-002 | Web UI v1 | CA-MS-11 | CA-REL-1 | Proposed | Dashboard (Internally verified) |
| CA-FEAT-ENT-003 | OIDC SSO | CA-MS-32 | CA-REL-3 | Proposed | — |
| CA-FEAT-ENT-004 | RBAC roles and scopes | CA-MS-32 | CA-REL-3 | Proposed | Per-run grants |
| CA-FEAT-ENT-005 | Multi-tenancy with isolation across every layer | CA-MS-18 | CA-REL-5 | Proposed | FND-009 |
| CA-FEAT-ENT-006 | Organization administration | CA-MS-18 | CA-REL-5 | Proposed | — |
| CA-FEAT-ENT-007 | SAML and SCIM | CA-MS-21 | CA-REL-6 | Proposed | — |
| CA-FEAT-ENT-008 | Custom roles and attribute-based scopes | CA-MS-21 | CA-REL-6 | Proposed | — |
| CA-FEAT-ENT-009 | Data residency regions | CA-MS-21 | CA-REL-6 | Proposed | — |
| CA-FEAT-ENT-010 | Customer-managed keys | CA-MS-21 | CA-REL-6 | Proposed | — |
| CA-FEAT-ENT-011 | Single-node self-hosted installer | CA-MS-11, CA-MS-12 | CA-REL-1 | Proposed | `db/test/compose.yaml` pattern |
| CA-FEAT-ENT-012 | Enterprise HA self-hosted distribution | CA-MS-21 | CA-REL-6 | Proposed | — |
| CA-FEAT-ENT-013 | Outbound integrations (chat, ticketing, paging, SIEM) | CA-MS-20 | CA-REL-5 | Proposed | — |
| CA-FEAT-ENT-014 | Signed webhooks | CA-MS-20 | CA-REL-5 | Proposed | — |
| CA-FEAT-ENT-015 | HA, backup and disaster recovery | CA-MS-12, CA-MS-19 | CA-REL-2 | Proposed | — |
| CA-FEAT-ENT-016 | Terraform provider and CLI | CA-MS-21 | CA-REL-6 | Proposed | — |
| CA-FEAT-ENT-017 | Silo SaaS option (dedicated database or deployment per tenant) | CA-MS-21 | CA-REL-6 | Proposed | — |
| CA-FEAT-ENT-018 | AU4 Labs dedicated single-tenant managed deployment | CA-MS-12 | CA-REL-2 | Proposed | — |
| CA-FEAT-ENT-019 | Minimum access control for first external access: individual local accounts with mandatory MFA, single-use administrator bootstrap (CA-PRQ-ENT-002) | CA-MS-12 | CA-REL-2 | Proposed | — |

## COM: commercial

| ID | Feature | Milestone | Release | Status | Basis |
|---|---|---|---|---|---|
| CA-FEAT-COM-001 | Licence enforcement | CA-MS-19 | CA-REL-4 | Proposed | — |
| CA-FEAT-COM-002 | Commercial metering (mandatory for CA-REL-4) | CA-MS-19 | CA-REL-4 | Proposed | — |
| CA-FEAT-COM-003 | Automated billing-provider integration (optional; requirement gap) | CA-MS-18 | CA-REL-5 | Proposed | — |
| CA-FEAT-COM-004 | Release channels and signed releases | CA-MS-19 | CA-REL-4 | Proposed. Receives the CA-MS-04 AC-2 production-signing criterion (owner disposition 2026-12-13, [D2](../platform/ca-ms-04/owner-dispositions.md#d2)). | FND-006 |
| CA-FEAT-COM-005 | Support tooling and break-glass access | CA-MS-19 | CA-REL-4 | Proposed | — |
| CA-FEAT-COM-006 | Trust documentation (DPA, sub-processors, security overview, disclosure policy) | CA-MS-12 | CA-REL-2 | Proposed | SECURITY.md draft |
| CA-FEAT-COM-007 | Paid pilot programme (agreements, success criteria, outcome records) | CA-MS-30 | CA-REL-3 | Proposed | Charter product-validation gate |

## PSEC: platform security

| ID | Feature | Milestone | Release | Status | Basis |
|---|---|---|---|---|---|
| CA-FEAT-PSEC-001 | Platform threat model with PTB boundaries | CA-MS-04 | CA-REL-0 | Partially implemented (owner classification 2026-12-14): active for internal synthetic engineering use (CA-MS-04 P0); not reviewed by a security specialist (acceptance criterion not met). Owner disposition 2026-12-13: independent review carried to formal security acceptance; AI reviews are internal engineering evidence only ([D3](../platform/ca-ms-04/owner-dispositions.md#d3)). | Threat model, Phase 1C security |
| CA-FEAT-PSEC-002 | Adapter permission tests in sandbox accounts | CA-MS-06 | CA-REL-1 | Proposed (owner disposition 2026-12-17: stays Proposed; synthetic representation tests are not IAM tests; [CA-MS-06](../platform/ca-ms-06/stage1-review-corrections.md#classifications)) | kind real-token 403 tests |
| CA-FEAT-PSEC-003 | Tenant isolation test suite | CA-MS-18 | CA-REL-5 | Proposed | — |
| CA-FEAT-PSEC-004 | External penetration tests | CA-MS-12 | CA-REL-2 | Proposed | — |
| CA-FEAT-PSEC-005 | Vulnerability disclosure policy | CA-MS-04 | CA-REL-0 | Partially implemented (owner classification 2026-12-14): draft process prepared (not adopted); no reporting channel (X-1 not executed). Owner disposition 2026-12-13: channel deferred to X-1; required before external testing or deployment ([D4](../platform/ca-ms-04/owner-dispositions.md#d4)). | SECURITY.md (no channel) |
| CA-FEAT-PSEC-006 | SOC 2 Type I readiness | CA-MS-19 | CA-REL-4 | Proposed | — |
| CA-FEAT-PSEC-007 | Signing keys in a KMS | CA-MS-10 | CA-REL-1 | Proposed | — |

## Status summary

| Status | Count |
|---|---|
| Internally verified | 5 |
| Implemented | 6 |
| Partially implemented | 14 |
| Blocked | 7 |
| Planned | 3 |
| Proposed | 124 |
| Not started | 1 |
| **Total** | **160** |

Recalculated on 2026-12-14 from all 160 rows above, at `main` `0f877e6` plus draft PR #60, after the owner classified CA-FEAT-PSEC-001 and CA-FEAT-PSEC-005 as Partially implemented (their limitations are kept in their rows) and CA-FEAT-ING-004 was reclassified from Implemented to Partially implemented (one acceptance criterion not met); the owner accepted those counts (3, 7, 12). Recalculated again on 2026-12-14 from all 160 rows after the owner's closeout classifications: CA-FEAT-ING-005 (from Partially implemented) and CA-FEAT-ING-019 (from Implemented) are Internally verified within their approved scopes, pending integration. Every row uses the status vocabulary. The previous summary (1 Partially implemented, 6 Blocked, 1 Not started, 8 Planned, 144 Proposed) dated from the revision-2 baseline and had not been updated as milestones changed rows. A feature counts under the status its row starts with; "pending integration" rows are not on `main`. The capabilities that features extend are listed in [CURRENT-STATE](CURRENT-STATE.md).

Recalculated on 2026-12-15 from all 160 rows above, at `main` `72193a6` (PR #60 integrated) plus the G13 draft PR: the counts are unchanged (5, 6, 11, 7, 3, 127, 1). The four CA-MS-05 rows (ING-004, ING-005, ING-006, ING-019) are now on `main`; the earlier summary labels "of which 2 pending integration on draft PR #60" described the state before that merge and were removed from the table, not from history ([integration record](../platform/ca-ms-05/README.md#integration)). The G13 follow-up proposes no classification change.

Checked on 2026-12-17 from all 160 rows above, at `main` `464624d` (PR #61, the G13 follow-up, integrated): the counts are unchanged (5, 6, 11, 7, 3, 127, 1) and no classification changed because of the merge ([G13 record §15](../platform/ca-ms-05/g13-shared-acquisition.md#g13-integration)).

Prepared on 2026-12-17 at `main` `6d4b6fa` (PR #62 integrated) plus draft PR #63: the counts above are **unchanged** (5, 6, 11, 7, 3, 127, 1) because the CA-MS-06 classifications approved by the owner are conditional on controlled integration of PR #63. Recalculated from all 160 rows with the three rows marked *pending integration of PR #63* read as Partially implemented, the counts after that integration would be: Internally verified 5, Implemented 6, Partially implemented 14, Blocked 7, Planned 3, Proposed 124, Not started 1, total 160. EVL-008 and PSEC-002 stay Proposed. On integration the three status cells are to be rewritten as Partially implemented and this summary table updated, with no further change ([CA-MS-06 Stage 1 corrections](../platform/ca-ms-06/stage1-review-corrections.md#classifications)).

Recalculated on 2026-12-17 from all 160 rows above, at `main` `b9292b3` (PR #63, CA-MS-06 AWS Stage 1, integrated): CA-FEAT-ING-002, CA-FEAT-ING-007 and CA-FEAT-ING-008 are Partially implemented within their stated synthetic scopes, as the owner approved in the CA-MS-06 AWS Stage 1 Controlled Integration GO. The counts are Internally verified 5, Implemented 6, Partially implemented 14, Blocked 7, Planned 3, Proposed 124, Not started 1, total 160. CA-FEAT-EVL-008 and CA-FEAT-PSEC-002 stay Proposed. No AWS coverage cell is sandbox-verified, and CA-MS-06 is not complete ([integration record](../platform/ca-ms-06/integration-record.md)).

## Features by release

| Release | Features |
|---|---|
| CA-REL-0 Engineering foundation | 25 |
| CA-REL-1 Internal engineering MVP | 45 |
| CA-REL-2 Private alpha | 9 |
| CA-REL-3 Paid pilot | 3 |
| CA-REL-4 Minimum commercial release (Commercial V1) | 7 |
| CA-REL-5 Optional commercial capabilities | 37 |
| CA-REL-6 Enterprise capability track | 16 |
| CA-REL-7 Advanced intelligence track | 13 |
| CA-REL-8 Governed remediation and autonomy track | 5 |
| **Total** | **160** |
