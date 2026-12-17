# Traceability report

**Status: PROPOSED.** This is the single source for feature-to-requirement traces, feature acceptance criteria, verification methods and feature dependencies. It is generated from the same data as [FEATURE-CATALOG](FEATURE-CATALOG.md), [PRODUCT-REQUIREMENTS](PRODUCT-REQUIREMENTS.md) and [MASTER-ROADMAP](MASTER-ROADMAP.md), and checked against them ([README](README.md#traceability-results)).

Feature IDs omit the `CA-FEAT-` prefix in the tables.

## 1. Summary

| Measure | Result |
|---|---|
| Features | 160 |
| Features tracing to at least one applicable requirement or obligation | 159 |
| … to a product requirement (`CA-PRQ`, excluding enablers) | 141 |
| … to an engineering-enabler requirement (`CA-PRQ-ENB`) | 12 |
| … to a governance obligation (`CA-OBL`) | 18 |
| … directly to an SRS requirement | 21 |
| Features with an explicit unresolved gap | 3 (1 with no applicable requirement, 2 partly covered) |
| Product requirements | 99 |
| Engineering-enabler requirements | 12 |
| Governance obligations | 14 |
| Requirements and obligations with no implementing feature | 0 |
| SRS requirements (36) referenced by a product requirement or feature | 36 |

No requirement was written only to raise coverage. Where a feature has no applicable requirement, it is reported as a gap in §4 rather than given one.

## 2. Forward traceability: feature to requirements

Verification layers V1 to V7 are defined in [VALIDATION-STRATEGY](VALIDATION-STRATEGY.md). "As defined by the protocol" means the CA-P2-007c protocol governs, unchanged.

### FND: foundation and governance

| Feature | Requirements and obligations | Acceptance criterion | Verification | Depends on | Release |
|---|---|---|---|---|---|
| FND-001 | CA-OBL-009, CA-PRQ-PRN-006 | Every stale item in CURRENT-STATE §5 has an addendum or a status update; no historical record rewritten | Inspection; documentation validators; evidence: [CA-MS-00 reconciliation matrix](../platform/ca-ms-00/README.md#matrix); completed PR #55, `aa974a3` | — | CA-REL-0 |
| FND-002 | CA-OBL-007, CA-OBL-010 | A dated decision record, with its authority, for each CA-PAD and CA-OD; charter amendment recorded or explicitly deferred | Inspection of decision records; Stage 1 dispositions recorded 2026-12-09 ([record](../platform/ca-ms-01/dispositions.md)); Stage 2 outstanding | FND-001 | CA-REL-0 |
| FND-003 | CA-OBL-008 | CA-P2-001/D2 decided by the owner after legal review; repository licence files changed only by that decision | Inspection | FND-002 | CA-REL-0 |
| FND-004 | CA-OBL-008, CA-SEC-011 | Policy approved; supply-chain check enforces each tier's allowlist; standard-library rule unchanged for the existing core | Test (V1); inspection; framework approved 2026-12-09 ([policy](../platform/ca-ms-01/dependency-policy.md)) | FND-002 | CA-REL-0 |
| FND-005 | CA-OBL-008, CA-SEC-011 | Every new dependency has a recorded licence review; advisory scan runs in CI and fails on unreviewed Critical advisories | Test (V1); inspection | FND-004 | CA-REL-0 |
| FND-006 | CA-PRQ-ENT-008, CA-OBL-008 | Release artifacts carry provenance and a signature that verify with a published key | Test (V1) | FND-004 | CA-REL-0 |
| FND-007 | CA-PRQ-ENB-001, CA-PRQ-PRN-007 | Import boundaries enforced per role; all existing tests, kind jobs and replays unchanged | Test (V1 to V3) | FND-002 | CA-REL-0 |
| FND-008 | CA-PRQ-ENB-002 | Transactional enqueue; at-least-once delivery; idempotent handlers proven by crash-injection tests | Test (V1, V2) | FND-007 | CA-REL-0 |
| FND-009 | CA-PRQ-ENB-006, CA-PRQ-ENT-001 | Every new data-plane table has a tenant key; RLS policies on every runtime role; migrations 0001 to 0010 byte-identical | Test (V1); inspection | FND-007 | CA-REL-0 |
| FND-010 | CA-PRQ-ENB-011 | Connections refuse non-TLS; classification values added by migration without changing existing rows | Test (V1) | FND-007 | CA-REL-0 |
| FND-011 | CA-PRQ-ENB-003 | Signals emitted for every role; log scanner finds no tokens or secret values | Test (V1) | FND-007 | CA-REL-0 |
| FND-012 | CA-OBL-011, CA-PRQ-ENT-005, CA-PRQ-RPT-009 | Purge removes payloads by retention class; replay of a purged run reports "unavailable", never "corrupt" | Test (V1, V2) | FND-009 | CA-REL-0 |
| FND-013 | CA-PRQ-ENT-003 | Append-only, hash-chained, tenant-scoped; tamper test detects any edit | Test (V1) | FND-009 | CA-REL-0 |

### EVL: evaluation and validation

| Feature | Requirements and obligations | Acceptance criterion | Verification | Depends on | Release |
|---|---|---|---|---|---|
| EVL-001 | CA-OBL-001 | As defined by the CA-P2-007c protocol, unchanged | Inspection (protocol records) | FND-002 | CA-REL-0 |
| EVL-002 | CA-OBL-002 | As defined by the CA-P2-007c protocol, unchanged | Inspection; protocol tests | EVL-001 | CA-REL-0 |
| EVL-003 | CA-OBL-003 | As defined by the CA-P2-007c protocol, unchanged | Inspection | EVL-001 | CA-REL-0 |
| EVL-004 | CA-OBL-004 | As defined by the CA-P2-007c protocol, unchanged | Inspection; review | EVL-002, EVL-003 | CA-REL-0 |
| EVL-005 | CA-OBL-005 | As defined by the R2 implementation plan, unchanged | As defined by the plan | EVL-003 | CA-REL-0 |
| EVL-006 | CA-OBL-006, CA-FR-011 | T1 to T7 and S1 to S2 as defined, unchanged | V5 | EVL-004, EVL-005 | CA-REL-0 |
| EVL-007 | CA-FR-011, CA-PRQ-INV-001 | Four families per mechanism; zero false causes on the development set | V4 | INV-001 | CA-REL-1 |
| EVL-008 | CA-PRQ-ENB-007 | Scripted synthetic workloads and failure injection run in AU4 Labs accounts activated under a separate GO; budgets, alerts, quotas, region, service and size restrictions, tagging, automated cleanup and daily cost monitoring are in place and tested before the first workload | Demonstration; inspection of spending controls; cleanup test | FND-002 | CA-REL-1 |
| EVL-009 | CA-FR-011, CA-PRQ-PRN-006 | Shadow results recorded with denominators; wrong conclusions tracked as defects | V6 | ENT-011 | CA-REL-2 |
| EVL-010 | CA-PRQ-INV-005, CA-FR-011 | Abstention rate, user-reported wrong conclusions and calibration tracked per release | V7; analysis | EVL-009 | CA-REL-4 |
| EVL-011 | CA-OBL-006, CA-FR-011 | Approved protocol met; published summary with denominators and failure cases | V5 | EVL-006, EVL-007 | CA-REL-4 |

### ING: integration and ingestion

| Feature | Requirements and obligations | Acceptance criterion | Verification | Depends on | Release |
|---|---|---|---|---|---|
| ING-001 | CA-PRQ-ENB-004, CA-PRQ-ACQ-001 | Exact-version manifests; observations outside declared types or scope rejected | Test (V1, V2) | FND-007 | CA-REL-0 |
| ING-002 | CA-PRQ-ACQ-002, CA-PRQ-PRN-003 | Credentials minted per job and scope, expire with the job; none stored in the core database | Test (V1, V3) | ING-001, ING-003 | CA-REL-1 |
| ING-003 | CA-PRQ-ENB-005 | Own OS identity, no inbound network, outbound allowlist; escape tests fail | Test (V1) | ING-001 | CA-REL-0 |
| ING-004 | CA-PRQ-ACQ-001, CA-PRQ-PRN-007 | Existing kind jobs and recordings 0.1 to 0.8 unchanged and green through the adapter (original, retained). **Revision recorded 2026-12-15 ([CA-DEC-009](../architecture/adr/CA-DEC-009.md), Option C):** replacement criteria R-A to R-F in the [criterion revision](../platform/ca-ms-05/g13-criterion-revision.md); not yet implemented or accepted | Test (V1 to V3) | ING-001, ING-003 | CA-REL-1 |
| ING-005 | CA-PRQ-ACQ-008, CA-PRQ-ACQ-003 | Core types at C1 to C3 on disposable clusters of supported versions; still no Secrets | V2, V3 | ING-004 | CA-REL-1 |
| ING-006 | CA-PRQ-ACQ-006 | Agent opens no listening port; mTLS enrolment; signed binary | Test (V3); inspection | ING-004 | CA-REL-1 |
| ING-007 | CA-PRQ-ACQ-008, CA-PRQ-ACQ-003, CA-PRQ-ACQ-005 | MVP categories at C1 to C3 in sandbox accounts; allowlist excludes secret-returning reads | V2, V3 | ING-001, ING-002, EVL-008 | CA-REL-1 |
| ING-008 | CA-PRQ-ACQ-008, CA-FR-003 | Changes with intervals and actors; delivery delay recorded as a gap | V2, V3 | ING-007 | CA-REL-1 |
| ING-009 | CA-PRQ-ACQ-008, CA-PRQ-ACQ-003, CA-PRQ-ACQ-005 | As ING-007, for Azure | V2, V3 | ING-002, EVL-008 | CA-REL-1 |
| ING-010 | CA-PRQ-ACQ-008, CA-FR-003 | As ING-008, for Azure | V2, V3 | ING-009 | CA-REL-1 |
| ING-011 | CA-PRQ-ACQ-009, CA-PRQ-ACQ-003 | As ING-007, for GCP | V2, V3 | ING-002 | CA-REL-5 |
| ING-012 | CA-PRQ-ACQ-009, CA-FR-003 | As ING-008, for GCP | V2, V3 | ING-011 | CA-REL-5 |
| ING-013 | CA-PRQ-ACQ-010 | Bounded allowlisted queries; derived minimized evidence only; typed gaps | V2, V3 | ING-001 | CA-REL-5 |
| ING-014 | CA-PRQ-ACQ-011 | Billing exports ingested with provenance; late corrections as new observations | V2, V3 | ING-001 | CA-REL-5 |
| ING-015 | CA-PRQ-ACQ-006 | Outbound-only, enrolled, signed; holds customer credentials on the customer side | Test (V3); inspection | ING-006 | CA-REL-5 |
| ING-016 | CA-PRQ-ACQ-009 | As ING-007, for Oracle Cloud | V2, V3 | ING-002 | CA-REL-6 |
| ING-017 | CA-PRQ-ACQ-009 | As ING-007, per platform | V2, V3 | ING-002 | CA-REL-6 |
| ING-018 | CA-PRQ-ACQ-009, CA-PRQ-ACQ-006 | Outbound-only, signed, least privilege on the host | V3; inspection | ING-006 | CA-REL-6 |
| ING-019 | CA-PRQ-ACQ-004, CA-PRQ-ACQ-007, CA-PRQ-PRN-004 | Throttling produces typed gaps for the exact scope; per-tenant fairness under load | Test (V1, V2) | FND-008 | CA-REL-1 |
| ING-020 | CA-PRQ-ENB-010 | Same manifest, sandbox and review rules; publisher labelled | Test (V1); inspection | ING-001, ING-003 | CA-REL-6 |

### URM: universal resource model

| Feature | Requirements and obligations | Acceptance criterion | Verification | Depends on | Release |
|---|---|---|---|---|---|
| URM-001 | CA-PRQ-URM-001 | Identity vectors pass in Python and an independent checker | Test (V1) | FND-007 | CA-REL-0 |
| URM-002 | CA-PRQ-URM-005, CA-NFR-010 | Exact-version registry; unknown types rejected | Test (V1) | URM-001 | CA-REL-0 |
| URM-003 | CA-PRQ-URM-002, CA-FR-002 | Deletion, re-creation and gaps reconstructed correctly on fixtures | Test (V2) | URM-002, ING-004 | CA-REL-1 |
| URM-004 | CA-PRQ-URM-004, CA-PRQ-URM-006 | Edges carry basis and validity; bounded queries mark truncation | Test (V2); benchmark | URM-003 | CA-REL-1 |
| URM-005 | CA-PRQ-URM-003 | As-of results match fixtures, uncertain boundaries reported | Test (V2) | URM-003 | CA-REL-1 |
| URM-006 | CA-PRQ-URM-004, CA-PRQ-INV-002 | Links cite evidence; inferred links never used causally | Test (V2) | URM-004 | CA-REL-1 |
| URM-007 | CA-PRQ-URM-007 | Search limited to the caller's scope; latency budget met at reference size | Test (V2); benchmark | URM-003 | CA-REL-1 |
| URM-008 | CA-PRQ-URM-007 | Navigable inventory, graph and history; accessibility checks pass | Demonstration; browser tests | URM-004, ENT-002 | CA-REL-1 |

### MON: monitoring and alerting

| Feature | Requirements and obligations | Acceptance criterion | Verification | Depends on | Release |
|---|---|---|---|---|---|
| MON-001 | CA-PRQ-MON-001, CA-PRQ-PRN-004 | States healthy, degraded, unhealthy or unknown derived only from cited provider status evidence by versioned rules | Test (V2, V3) | URM-003, ING-007, ING-009 | CA-REL-1 |
| MON-002 | CA-PRQ-MON-002, CA-NFR-003 | Last-observed time and coverage state per resource and scope; stale or unknown never shown as healthy | Test (V2, V3) | ING-019, URM-003 | CA-REL-1 |
| MON-003 | CA-PRQ-MON-003 | Versioned rules over change records; deduplicated; replay reproduces the same alerts | Test (V2) | URM-003 | CA-REL-1 |
| MON-004 | CA-PRQ-ENT-010, CA-PRQ-MON-003 | Signed deliveries to administrator-approved destinations only; retries with backoff | Test (V2) | MON-003 | CA-REL-1 |
| MON-005 | CA-PRQ-MON-004 | Health, freshness, coverage, open alerts and incidents by scope from verified data only | Demonstration; browser tests | MON-001, MON-002, ENT-002 | CA-REL-1 |

### INV: investigation and incidents

| Feature | Requirements and obligations | Acceptance criterion | Verification | Depends on | Release |
|---|---|---|---|---|---|
| INV-001 | CA-PRQ-INV-001, CA-PRQ-PRN-001, CA-FR-006 | New catalog and rule profiles; older profiles byte-identical; four scenario families per mechanism | V1 to V4 | URM-003 | CA-REL-1 |
| INV-002 | CA-PRQ-INV-001 | As INV-001, for AWS and Azure categories | V1 to V4 | ING-008, ING-010, URM-004 | CA-REL-1 |
| INV-003 | CA-PRQ-INV-001, CA-FR-004 | Each symptom kind versioned with its evidence kinds | Test (V1) | URM-002 | CA-REL-1 |
| INV-004 | CA-PRQ-INV-003, CA-SEC-009 | Authenticated, size-bounded intake; proposed scope and window recorded | Test (V2) | INV-003 | CA-REL-1 |
| INV-005 | CA-PRQ-INV-003, CA-FR-004 | Same inputs give the same grouping; correlation never asserts a cause | Test (V2) | INV-004, URM-004 | CA-REL-1 |
| INV-006 | CA-PRQ-INV-002, CA-PRQ-URM-004 | Joins only on declared or observed edges; inferred edges rejected | Test (V2) | URM-004 | CA-REL-1 |
| INV-007 | CA-PRQ-INV-007 | Every hop cited with ordering proof; unknown hop leaves the chain unresolved | V4, V5 | INV-006, URM-006 | CA-REL-7 |
| INV-008 | CA-PRQ-INV-004 | Guidance shown where determinable; never presented as a conclusion | Test (V2); V6 feedback | INV-001 | CA-REL-1 |
| INV-009 | CA-PRQ-INV-005 | Shown only with a calibration record; never on abstentions | Analysis | EVL-010 | CA-REL-7 |
| INV-010 | CA-PRQ-INV-006, CA-PRQ-ENT-003 | Audited states open to closed with linked alerts, investigations, reports and recommendations | Test (V2, V3) | INV-004, FND-013 | CA-REL-1 |

### REC: recommendations

| Feature | Requirements and obligations | Acceptance criterion | Verification | Depends on | Release |
|---|---|---|---|---|---|
| REC-001 | CA-PRQ-REC-001, CA-PRQ-REC-003 | Typed records from versioned rules with cited evidence; replay identical | Test (V1, V2) | INV-001, URM-004 | CA-REL-1 |
| REC-002 | CA-PRQ-REC-002 | Blast radius from cited edges; reversibility and coverage gaps shown | Test (V2) | REC-001, URM-004 | CA-REL-1 |
| REC-003 | CA-PRQ-REC-001, CA-PRQ-REC-003, CA-PRQ-PRD-001 | Labelled by source (deterministic or predictive); evidence cited | V4 | REC-001, PRD-001 | CA-REL-7 |
| REC-004 | CA-PRQ-REC-001, CA-PRQ-REC-002 | At least one corrective and one preventive rule per MVP mechanism, each with fixtures | Test (V2); V4 | REC-001, INV-001, INV-002 | CA-REL-1 |
| REC-005 | CA-PRQ-REC-003, CA-PRQ-PRN-002, CA-PRQ-AI-003 | Proposals pass validators; labelled AI-generated; never executed | Test; AI corpora | AI-002, REC-001 | CA-REL-7 |

### RPT: reporting

| Feature | Requirements and obligations | Acceptance criterion | Verification | Depends on | Release |
|---|---|---|---|---|---|
| RPT-001 | CA-PRQ-RPT-001, CA-PRQ-RPT-002, CA-PRQ-PRN-001, CA-PRQ-PRN-005 | Built only from verified results; every statement cited; mandatory blocks present | Test (V1, V2) | INV-001 | CA-REL-1 |
| RPT-002 | CA-PRQ-RPT-003, CA-PRQ-RPT-005 | Byte-identical re-render; inert HTML | Golden-file tests (V1) | RPT-001 | CA-REL-1 |
| RPT-003 | CA-PRQ-RPT-007, CA-PRQ-RPT-005 | Renders with network disabled; no credentials in the sandbox; injection fixtures inert | Test (V1, V2) | RPT-002 | CA-REL-1 |
| RPT-004 | CA-PRQ-RPT-003 | Formula injection neutralized; columns versioned | Test (V1) | RPT-001 | CA-REL-5 |
| RPT-005 | CA-PRQ-RPT-005 | Generated on demand in HTML, PDF, Markdown and JSON | Demonstration; golden files | RPT-001, RPT-002, RPT-003 | CA-REL-1 |
| RPT-006 | CA-PRQ-RPT-001, CA-PRQ-RPT-002 | Summary statements cite the same evidence; abstentions not omitted | Test (V1) | RPT-001 | CA-REL-2 |
| RPT-007 | CA-PRQ-RPT-001, CA-PRQ-MON-001, CA-PRQ-MON-002 | Built from verified health and change records with freshness shown | Test (V2) | RPT-001, MON-001 | CA-REL-1 |
| RPT-008 | CA-PRQ-RPT-001, CA-PRQ-SPM-001, CA-PRQ-FIN-002 | Not-evaluated and estimated values labelled | Test (V2) | RPT-001, SPM-001, FIN-001 | CA-REL-5 |
| RPT-009 | CA-PRQ-GOV-001, CA-PRQ-PRD-001 | No attestation claims; predictions labelled | Test (V2) | RPT-001, GOV-002, PRD-002 | CA-REL-6 |
| RPT-010 | CA-PRQ-RPT-006 | Access checked at read time; approved destinations only | Test (V2) | RPT-001, ENT-004 | CA-REL-5 |
| RPT-011 | CA-PRQ-RPT-010, CA-PRQ-RPT-002 | Templates cannot change statements or remove mandatory blocks | Test (V1) | RPT-002 | CA-REL-5 |
| RPT-012 | CA-PRQ-RPT-004, CA-PRQ-PSEC-004 | Signature over the canonical bytes verifies offline with the published key | Test (V1) | RPT-001, PSEC-007 | CA-REL-1 |
| RPT-013 | CA-PRQ-RPT-004 | Manifest lists every artifact hash and pins document, template, renderer and redaction versions; offline verifier detects any change | Test (V1) | RPT-012 | CA-REL-1 |
| RPT-014 | CA-PRQ-RPT-008 | Each redacted version is its own signed document recording the redaction policy version and removed classes | Test (V1, V2) | RPT-001, RPT-013 | CA-REL-2 |
| RPT-015 | CA-PRQ-RPT-009, CA-OBL-011 | Retention classes applied; revocation blocks platform-held copies; deletion within the stated deadline with a record | Test (V2) | FND-012, RPT-001 | CA-REL-2 |

### AI: AI-assisted reasoning

| Feature | Requirements and obligations | Acceptance criterion | Verification | Depends on | Release |
|---|---|---|---|---|---|
| AI-001 | CA-PRQ-AI-001, CA-PRQ-AI-002 | All model calls pass through it; route allowlist, redaction, budget and logging enforced | Test | FND-007 | CA-REL-5 |
| AI-002 | CA-PRQ-AI-003, CA-PRQ-PRN-002, CA-FR-008 | Failing text dropped and counted; no status ever changed | Test; AI corpora | RPT-001 | CA-REL-5 |
| AI-003 | CA-FR-007, CA-FR-013, CA-PRQ-AI-002 | Deterministic result unchanged when the model fails or is disabled | Test; AI corpora | AI-001, AI-002 | CA-REL-5 |
| AI-004 | CA-PRQ-PRN-002, CA-PRQ-AI-003 | Proposals enter only as candidates the deterministic engine tests | Test; AI corpora | AI-002 | CA-REL-5 |
| AI-005 | CA-PRQ-AI-003, CA-FR-007 | Only validated sentences rendered; labelled AI-assisted | Test; AI corpora | AI-002, RPT-001 | CA-REL-5 |
| AI-006 | CA-PRQ-AI-007 | Typed query shown before execution; RBAC applied | Test | AI-001 | CA-REL-7 |
| AI-007 | CA-PRQ-AI-004, CA-PRQ-AI-006, CA-OBL-014 | No route active without both records; region pinning applied | Inspection; test | AI-001 | CA-REL-7 |
| AI-008 | CA-PRQ-AI-005 | Zero injection success and zero displayed unsupported claims | Test | — | CA-REL-5 |

### PRD: anomaly detection and prediction

| Feature | Requirements and obligations | Acceptance criterion | Verification | Depends on | Release |
|---|---|---|---|---|---|
| PRD-001 | CA-PRQ-PRD-001, CA-PRQ-PRD-002 | Labelled signals; backtest record per model | Backtest; analysis | ING-013 | CA-REL-7 |
| PRD-002 | CA-PRQ-PRD-001, CA-PRQ-PRD-002 | Calibrated on held-out history; never used as a cause | Backtest; analysis | URM-003 | CA-REL-7 |
| PRD-003 | CA-PRQ-PRD-001, CA-PRQ-PRD-002 | Horizon and interval shown; backtested | Backtest | URM-005 | CA-REL-7 |
| PRD-004 | CA-PRQ-PRD-001, CA-PRQ-PRD-002, CA-PRQ-AI-006 | No customer data used for training without written agreement; backtested | Backtest; inspection | PRD-002 | CA-REL-7 |
| PRD-005 | CA-PRQ-GOV-002 | Drift cites the declared source and the observed state | Test (V2) | URM-005 | CA-REL-7 |

### SPM: security posture

| Feature | Requirements and obligations | Acceptance criterion | Verification | Depends on | Release |
|---|---|---|---|---|---|
| SPM-001 | CA-PRQ-SPM-001 | Pass, fail and not-evaluated fixtures per rule | Test (V2) | URM-003 | CA-REL-5 |
| SPM-002 | CA-PRQ-SPM-001 | Never pass on unreadable fields | Test (V2, V3) | SPM-001 | CA-REL-5 |
| SPM-003 | CA-PRQ-SPM-003 | Findings stored as evidence, not adopted without a product rule | Test (V2) | ING-001 | CA-REL-5 |
| SPM-004 | CA-PRQ-SPM-001 | Benchmark content licence recorded (CA-OQ-008) | Test; inspection | SPM-001 | CA-REL-5 |
| SPM-005 | CA-PRQ-SPM-002 | Owner, reason, scope and expiry; audited | Test | SPM-001, FND-013 | CA-REL-5 |
| SPM-006 | CA-PRQ-SPM-004 | Bounded traversal over declared or observed edges | Test (V2) | URM-004, SPM-002 | CA-REL-7 |

### GOV: compliance and governance

| Feature | Requirements and obligations | Acceptance criterion | Verification | Depends on | Release |
|---|---|---|---|---|---|
| GOV-001 | CA-PRQ-GOV-001 | Mappings versioned; framework licences recorded | Inspection | SPM-001 | CA-REL-6 |
| GOV-002 | CA-PRQ-GOV-001 | Reproducible from evidence; no attestation claim | Test | GOV-001, RPT-013 | CA-REL-6 |
| GOV-003 | CA-PRQ-GOV-002 | Versioned rules; drift visible per account | Test (V2) | SPM-001 | CA-REL-6 |
| GOV-004 | CA-PRQ-GOV-002 | Tag policy violations cite resources | Test (V2) | URM-003 | CA-REL-6 |

### FIN: FinOps

| Feature | Requirements and obligations | Acceptance criterion | Verification | Depends on | Release |
|---|---|---|---|---|---|
| FIN-001 | CA-PRQ-FIN-001, CA-PRQ-ACQ-011 | Reconciles with billing exports within stated tolerance | Test (V2, V3) | ING-014 | CA-REL-5 |
| FIN-002 | CA-PRQ-FIN-003 | Unallocated cost shown with reasons | Test (V2) | FIN-001, URM-003 | CA-REL-5 |
| FIN-003 | CA-PRQ-FIN-002 | Estimated savings labelled with basis | Test (V2) | FIN-001 | CA-REL-5 |
| FIN-004 | CA-PRQ-FIN-002 | Estimates and realized savings distinguished | Test (V2) | FIN-001 | CA-REL-5 |
| FIN-005 | CA-PRQ-PRD-001, CA-PRQ-FIN-001 | Labelled as signals, not causes | Backtest | FIN-001 | CA-REL-5 |
| FIN-006 | CA-PRQ-FIN-004 | Same ordering and abstention discipline as incident RCA | V2, V4 | FIN-001, URM-003 | CA-REL-5 |
| FIN-007 | CA-PRQ-FIN-003, **Gap** | Allocation method stated; unallocated shown | Test (V2) | FIN-002, ING-005 | CA-REL-5 |
| FIN-008 | **Gap** | To be defined with the requirement | To be defined | FIN-002 | CA-REL-5 |
| FIN-009 | CA-PRQ-PRD-001, CA-PRQ-PRD-002 | Backtested; interval shown | Backtest | FIN-001 | CA-REL-7 |

### REM: remediation

| Feature | Requirements and obligations | Acceptance criterion | Verification | Depends on | Release |
|---|---|---|---|---|---|
| REM-001 | CA-PRQ-REM-001 | Each action typed with preconditions, reversibility class and rollback notes | Test (V1); review | URM-002 | CA-REL-5 |
| REM-002 | CA-PRQ-REM-001, CA-PRQ-REC-002 | Plans contain only catalog actions with resolved parameters | Test (V2) | REM-001, REC-002 | CA-REL-5 |
| REM-003 | CA-PRQ-REM-001, CA-PRQ-PRN-003 | No write credentials anywhere; exported plans signed | Test (V2); inspection | REM-002 | CA-REL-5 |
| REM-004 | CA-PRQ-REM-002, CA-PRQ-REM-003 | Any plan change invalidates approval; no self-approval | Test; red team | REM-002, ENT-004 | CA-REL-8 |
| REM-005 | CA-PRQ-REM-004, CA-PRQ-REM-005, CA-PRQ-PRN-003 | Credentials scoped and expiring; preconditions re-verified before each step | Test; red team | REM-004, ING-002 | CA-REL-8 |
| REM-006 | CA-PRQ-REM-008 | Rollback offered only when supported and state matches; otherwise marked irreversible | Failure-injection tests | REM-005 | CA-REL-8 |
| REM-007 | CA-PRQ-REM-006 | No new step starts after stop; issued credentials revoked where possible; in-flight limits stated | Drills | REM-005 | CA-REL-8 |
| REM-008 | CA-PRQ-REM-007 | Only eligible reversible action types; policy version recorded per execution | Simulation; limited rollout | REM-005, REM-007 | CA-REL-8 |

### ENT: enterprise platform

| Feature | Requirements and obligations | Acceptance criterion | Verification | Depends on | Release |
|---|---|---|---|---|---|
| ENT-001 | CA-PRQ-ENT-009, CA-PRQ-ENT-002, CA-SEC-002 | Existing routes preserved; no route serves data without authentication; TLS, individually issued, scoped, expiring, revocable and hashed tokens, and rate limits; deny-by-default authorization; no write operations | API tests | FND-007 | CA-REL-1 |
| ENT-002 | CA-PRQ-URM-007, CA-PRQ-MON-004 | CSP and Trusted Types kept; accessibility checks | Browser tests | ENT-001 | CA-REL-1 |
| ENT-003 | CA-PRQ-ENT-012 | Works with at least two identity providers; MFA enforced by identity-provider policy or by the product; local accounts limited to break-glass | Test | ENT-001 | CA-REL-3 |
| ENT-004 | CA-PRQ-ENT-009, CA-PRQ-ENT-012 | Authorization matrix passes on every route | Test | ENT-003 | CA-REL-3 |
| ENT-005 | CA-PRQ-ENT-001 | Isolation suite covers database, queues, caches, object storage, reports, logs and integrations | Test; penetration test | FND-009, ENT-004 | CA-REL-5 |
| ENT-006 | CA-PRQ-ENT-009, CA-PRQ-ENT-003 | Administrative actions audited and scoped | Test | ENT-005 | CA-REL-5 |
| ENT-007 | CA-PRQ-ENT-013 | Provisioning and deprovisioning tested | Test | ENT-003 | CA-REL-6 |
| ENT-008 | CA-PRQ-ENT-009 | No privilege escalation in negative tests | Test | ENT-004 | CA-REL-6 |
| ENT-009 | CA-PRQ-ENT-004 | No cross-region processing without opt-in | Test | ENT-005 | CA-REL-6 |
| ENT-010 | CA-PRQ-ENT-011 | Revoking the key makes tenant data unreadable | Test | PSEC-007 | CA-REL-6 |
| ENT-011 | CA-PRQ-ENB-008, CA-PRQ-ENT-006 | Clean-host install, upgrade, backup and restore | Test; demonstration | FND-007 | CA-REL-1 |
| ENT-012 | CA-PRQ-ENT-006, CA-PRQ-ENT-007 | Deployment guide verified in several topologies | Test | ENT-011, ENT-015 | CA-REL-6 |
| ENT-013 | CA-PRQ-ENT-010 | Administrator-configured; signed; retried | Test (sandbox endpoints) | ENT-014 | CA-REL-5 |
| ENT-014 | CA-PRQ-ENT-010 | Signature verifiable by receivers; replay protection | Test | MON-004 | CA-REL-5 |
| ENT-015 | CA-PRQ-ENB-012, CA-PRQ-ENT-007 | Restore test before alpha; DR drill before CA-REL-4 | Drills | ENT-011 | CA-REL-2 |
| ENT-016 | CA-PRQ-ENB-009 | Public API only | Test | ENT-001 | CA-REL-6 |
| ENT-017 | CA-PRQ-ENT-011, CA-PRQ-ENT-006 | Same artifacts as pooled; isolation suite passes | Test | ENT-005 | CA-REL-6 |
| ENT-018 | CA-PRQ-ENT-006, CA-PRQ-ENT-001 | One customer per deployment and account; operator access audited | Test; drills | ENT-011, ENT-015 | CA-REL-2 |
| ENT-019 | CA-PRQ-ENT-002 | Every CA-PRQ-ENT-002 control (a) to (j) verified before first external access: individual named accounts; MFA mandatory for every interactive local account; bootstrap credential single-use and expiring; read-only and administrator roles deny-by-default on every route; session timeouts; sign-in and authorization failures audited | Test; penetration test | ENT-011, ENT-001, FND-013 | CA-REL-2 |

### COM: commercial

| Feature | Requirements and obligations | Acceptance criterion | Verification | Depends on | Release |
|---|---|---|---|---|---|
| COM-001 | CA-PRQ-COM-001 | Expired licence keeps read access and stops acquisition | Test | FND-003 | CA-REL-4 |
| COM-002 | CA-PRQ-COM-002 | Meter records reproducible per period | Test | URM-003 | CA-REL-4 |
| COM-003 | CA-PRQ-COM-002, **Gap** | Invoices reproducible from meter records | Test | COM-002 | CA-REL-5 |
| COM-004 | CA-PRQ-COM-004, CA-PRQ-ENT-008 | Signed artifacts, SBOM and coverage-change notes per release | Inspection | FND-006 | CA-REL-4 |
| COM-005 | CA-PRQ-COM-005 | Time-bound, customer-approved, audited | Test | FND-013 | CA-REL-4 |
| COM-006 | CA-PRQ-COM-003, CA-OBL-013 | Reviewed by legal before first customer data | Inspection | FND-003 | CA-REL-2 |
| COM-007 | CA-OBL-012, CA-PRQ-COM-003 | Success criteria recorded before start; outcomes with denominators | Inspection | COM-006 | CA-REL-3 |

### PSEC: platform security

| Feature | Requirements and obligations | Acceptance criterion | Verification | Depends on | Release |
|---|---|---|---|---|---|
| PSEC-001 | CA-PRQ-PSEC-001 | Reviewed by the named security reviewer | Inspection | — | CA-REL-0 |
| PSEC-002 | CA-PRQ-ACQ-005 | Writes and secret reads denied for every adapter identity | Test (V3) | EVL-008 | CA-REL-1 |
| PSEC-003 | CA-PRQ-ENT-001 | Covers every layer listed in CA-PRQ-ENT-001; runs in CI | Test | FND-009 | CA-REL-5 |
| PSEC-004 | CA-PRQ-PSEC-002 | No open Critical or High findings at each gate | Inspection of report | ENT-011 | CA-REL-2 |
| PSEC-005 | CA-PRQ-PSEC-003 | Published channel and response targets | Inspection | — | CA-REL-0 |
| PSEC-006 | CA-PRQ-PSEC-005 | Readiness assessment complete; no report claimed until issued | Inspection | FND-013 | CA-REL-4 |
| PSEC-007 | CA-PRQ-PSEC-004 | Rotation and revocation tested | Test | FND-007 | CA-REL-1 |

## 3. Reverse traceability: requirement to features

| Requirement or obligation | Implementing features | Release |
|---|---|---|
| CA-PRQ-PRN-001 | INV-001, RPT-001 | All |
| CA-PRQ-PRN-002 | REC-005, AI-002, AI-004 | All |
| CA-PRQ-PRN-003 | ING-002, REM-003, REM-005 | All |
| CA-PRQ-PRN-004 | ING-019, MON-001 | All |
| CA-PRQ-PRN-005 | RPT-001 | All |
| CA-PRQ-PRN-006 | FND-001, EVL-009 | All |
| CA-PRQ-PRN-007 | FND-007, ING-004 | All |
| CA-PRQ-ACQ-001 | ING-001, ING-004 | CA-REL-0 |
| CA-PRQ-ACQ-002 | ING-002 | CA-REL-1 |
| CA-PRQ-ACQ-003 | ING-005, ING-007, ING-009, ING-011 | CA-REL-1 |
| CA-PRQ-ACQ-004 | ING-019 | CA-REL-1 |
| CA-PRQ-ACQ-005 | ING-007, ING-009, PSEC-002 | CA-REL-1 |
| CA-PRQ-ACQ-006 | ING-006, ING-015, ING-018 | CA-REL-1 |
| CA-PRQ-ACQ-007 | ING-019 | CA-REL-1 |
| CA-PRQ-ACQ-008 | ING-005, ING-007, ING-008, ING-009, ING-010 | CA-REL-1 |
| CA-PRQ-ACQ-009 | ING-011, ING-012, ING-016, ING-017, ING-018 | CA-REL-5 |
| CA-PRQ-ACQ-010 | ING-013 | CA-REL-5 |
| CA-PRQ-ACQ-011 | ING-014, FIN-001 | CA-REL-5 |
| CA-PRQ-URM-001 | URM-001 | CA-REL-0 |
| CA-PRQ-URM-002 | URM-003 | CA-REL-1 |
| CA-PRQ-URM-003 | URM-005 | CA-REL-1 |
| CA-PRQ-URM-004 | URM-004, URM-006, INV-006 | CA-REL-1 |
| CA-PRQ-URM-005 | URM-002 | CA-REL-0 |
| CA-PRQ-URM-006 | URM-004 | CA-REL-1 |
| CA-PRQ-URM-007 | URM-007, URM-008, ENT-002 | CA-REL-1 |
| CA-PRQ-MON-001 | MON-001, RPT-007 | CA-REL-1 |
| CA-PRQ-MON-002 | MON-002, RPT-007 | CA-REL-1 |
| CA-PRQ-MON-003 | MON-003, MON-004 | CA-REL-1 |
| CA-PRQ-MON-004 | MON-005, ENT-002 | CA-REL-1 |
| CA-PRQ-INV-001 | EVL-007, INV-001, INV-002, INV-003 | CA-REL-1 |
| CA-PRQ-INV-002 | URM-006, INV-006 | CA-REL-1 |
| CA-PRQ-INV-003 | INV-004, INV-005 | CA-REL-1 |
| CA-PRQ-INV-004 | INV-008 | CA-REL-1 |
| CA-PRQ-INV-005 | EVL-010, INV-009 | CA-REL-4 |
| CA-PRQ-INV-006 | INV-010 | CA-REL-1 |
| CA-PRQ-INV-007 | INV-007 | CA-REL-7 |
| CA-PRQ-REC-001 | REC-001, REC-003, REC-004 | CA-REL-1 |
| CA-PRQ-REC-002 | REC-002, REC-004, REM-002 | CA-REL-1 |
| CA-PRQ-REC-003 | REC-001, REC-003, REC-005 | CA-REL-1 |
| CA-PRQ-AI-001 | AI-001 | CA-REL-5 |
| CA-PRQ-AI-002 | AI-001, AI-003 | CA-REL-5 |
| CA-PRQ-AI-003 | REC-005, AI-002, AI-004, AI-005 | CA-REL-5 |
| CA-PRQ-AI-004 | AI-007 | CA-REL-7 |
| CA-PRQ-AI-005 | AI-008 | CA-REL-5 |
| CA-PRQ-AI-006 | AI-007, PRD-004 | CA-REL-7 |
| CA-PRQ-AI-007 | AI-006 | CA-REL-7 |
| CA-PRQ-PRD-001 | REC-003, RPT-009, PRD-001, PRD-002, PRD-003, PRD-004, FIN-005, FIN-009 | CA-REL-5 |
| CA-PRQ-PRD-002 | PRD-001, PRD-002, PRD-003, PRD-004, FIN-009 | CA-REL-7 |
| CA-PRQ-SPM-001 | RPT-008, SPM-001, SPM-002, SPM-004 | CA-REL-5 |
| CA-PRQ-SPM-002 | SPM-005 | CA-REL-5 |
| CA-PRQ-SPM-003 | SPM-003 | CA-REL-5 |
| CA-PRQ-SPM-004 | SPM-006 | CA-REL-7 |
| CA-PRQ-GOV-001 | RPT-009, GOV-001, GOV-002 | CA-REL-6 |
| CA-PRQ-GOV-002 | PRD-005, GOV-003, GOV-004 | CA-REL-6 |
| CA-PRQ-FIN-001 | FIN-001, FIN-005 | CA-REL-5 |
| CA-PRQ-FIN-002 | RPT-008, FIN-003, FIN-004 | CA-REL-5 |
| CA-PRQ-FIN-003 | FIN-002, FIN-007 | CA-REL-5 |
| CA-PRQ-FIN-004 | FIN-006 | CA-REL-5 |
| CA-PRQ-RPT-001 | RPT-001, RPT-006, RPT-007, RPT-008 | CA-REL-1 |
| CA-PRQ-RPT-002 | RPT-001, RPT-006, RPT-011 | CA-REL-1 |
| CA-PRQ-RPT-003 | RPT-002, RPT-004 | CA-REL-1 |
| CA-PRQ-RPT-004 | RPT-012, RPT-013 | CA-REL-1 |
| CA-PRQ-RPT-005 | RPT-002, RPT-003, RPT-005 | CA-REL-1 |
| CA-PRQ-RPT-006 | RPT-010 | CA-REL-5 |
| CA-PRQ-RPT-007 | RPT-003 | CA-REL-1 |
| CA-PRQ-RPT-008 | RPT-014 | CA-REL-2 |
| CA-PRQ-RPT-009 | FND-012, RPT-015 | CA-REL-0 |
| CA-PRQ-RPT-010 | RPT-011 | CA-REL-5 |
| CA-PRQ-REM-001 | REM-001, REM-002, REM-003 | CA-REL-5 |
| CA-PRQ-REM-002 | REM-004 | CA-REL-8 |
| CA-PRQ-REM-003 | REM-004 | CA-REL-8 |
| CA-PRQ-REM-004 | REM-005 | CA-REL-8 |
| CA-PRQ-REM-005 | REM-005 | CA-REL-8 |
| CA-PRQ-REM-006 | REM-007 | CA-REL-8 |
| CA-PRQ-REM-007 | REM-008 | CA-REL-8 |
| CA-PRQ-REM-008 | REM-006 | CA-REL-8 |
| CA-PRQ-ENT-001 | FND-009, ENT-005, ENT-018, PSEC-003 | CA-REL-0 |
| CA-PRQ-ENT-002 | ENT-001, ENT-019 | CA-REL-2 |
| CA-PRQ-ENT-003 | FND-013, INV-010, ENT-006 | CA-REL-0 |
| CA-PRQ-ENT-004 | ENT-009 | CA-REL-6 |
| CA-PRQ-ENT-005 | FND-012 | CA-REL-0 |
| CA-PRQ-ENT-006 | ENT-011, ENT-012, ENT-017, ENT-018 | CA-REL-1 |
| CA-PRQ-ENT-007 | ENT-012, ENT-015 | CA-REL-2 |
| CA-PRQ-ENT-008 | FND-006, COM-004 | CA-REL-0 |
| CA-PRQ-ENT-009 | ENT-001, ENT-004, ENT-006, ENT-008 | CA-REL-1 |
| CA-PRQ-ENT-010 | MON-004, ENT-013, ENT-014 | CA-REL-1 |
| CA-PRQ-ENT-011 | ENT-010, ENT-017 | CA-REL-6 |
| CA-PRQ-ENT-012 | ENT-003, ENT-004 | CA-REL-3 |
| CA-PRQ-ENT-013 | ENT-007 | CA-REL-6 |
| CA-PRQ-COM-001 | COM-001 | CA-REL-4 |
| CA-PRQ-COM-002 | COM-002, COM-003 | CA-REL-4 |
| CA-PRQ-COM-003 | COM-006, COM-007 | CA-REL-2 |
| CA-PRQ-COM-004 | COM-004 | CA-REL-4 |
| CA-PRQ-COM-005 | COM-005 | CA-REL-4 |
| CA-PRQ-PSEC-001 | PSEC-001 | CA-REL-0 |
| CA-PRQ-PSEC-002 | PSEC-004 | CA-REL-2 |
| CA-PRQ-PSEC-003 | PSEC-005 | CA-REL-0 |
| CA-PRQ-PSEC-004 | RPT-012, PSEC-007 | CA-REL-1 |
| CA-PRQ-PSEC-005 | PSEC-006 | CA-REL-4 |
| CA-PRQ-ENB-001 | FND-007 | CA-REL-0 |
| CA-PRQ-ENB-002 | FND-008 | CA-REL-0 |
| CA-PRQ-ENB-003 | FND-011 | CA-REL-0 |
| CA-PRQ-ENB-004 | ING-001 | CA-REL-0 |
| CA-PRQ-ENB-005 | ING-003 | CA-REL-0 |
| CA-PRQ-ENB-006 | FND-009 | CA-REL-0 |
| CA-PRQ-ENB-007 | EVL-008 | CA-REL-1 |
| CA-PRQ-ENB-008 | ENT-011 | CA-REL-1 |
| CA-PRQ-ENB-009 | ENT-016 | CA-REL-6 |
| CA-PRQ-ENB-010 | ING-020 | CA-REL-6 |
| CA-PRQ-ENB-011 | FND-010 | CA-REL-0 |
| CA-PRQ-ENB-012 | ENT-015 | CA-REL-2 |
| CA-OBL-001 | EVL-001 | CA-REL-0 |
| CA-OBL-002 | EVL-002 | CA-REL-0 |
| CA-OBL-003 | EVL-003 | CA-REL-0 |
| CA-OBL-004 | EVL-004 | CA-REL-0 |
| CA-OBL-005 | EVL-005 | CA-REL-0 |
| CA-OBL-006 | EVL-006, EVL-011 | CA-REL-0 |
| CA-OBL-007 | FND-002 | CA-REL-0 |
| CA-OBL-008 | FND-003, FND-004, FND-005, FND-006 | CA-REL-0 |
| CA-OBL-009 | FND-001 | CA-REL-0 |
| CA-OBL-010 | FND-002 | CA-REL-0 |
| CA-OBL-011 | FND-012, RPT-015 | CA-REL-0 |
| CA-OBL-012 | COM-007 | CA-REL-3 |
| CA-OBL-013 | COM-006 | CA-REL-2 |
| CA-OBL-014 | AI-007 | CA-REL-7 |

SRS requirements referenced directly by features (in addition to the traces of product requirements): CA-FR-002, CA-FR-003, CA-FR-004, CA-FR-006, CA-FR-007, CA-FR-008, CA-FR-011, CA-FR-013, CA-NFR-003, CA-NFR-010, CA-SEC-002, CA-SEC-009, CA-SEC-011.

Every one of the 36 SRS requirements is referenced by at least one product requirement or feature. They remain authoritative for the engine through the SRS itself.

## <a id="requirement-gaps"></a>4. Unresolved requirement gaps

### 4.1 Features without a complete requirement

| Feature | Gap | Resolve in |
|---|---|---|
| FIN-007 | no requirement yet defines the allocation method or its accuracy tolerance | Before the CA-MS-16 GO |
| FIN-008 | no requirement yet covers budgets, budget alerts or chargeback rules | Before the CA-MS-16 GO |
| COM-003 | billing provider and invoicing requirements await CA-OQ-003 | Before the CA-MS-18 GO |

These three gaps are deliberate and tracked. They are **not** filled now, because their content depends on decisions not yet made, and inventing requirements would only have to be undone. Each must be resolved by a requirement recorded in [PRODUCT-REQUIREMENTS](PRODUCT-REQUIREMENTS.md), with its forward and reverse traces, **before** its implementing milestone receives a GO; the prerequisites of CA-MS-16 and CA-MS-18 say so. None of the three is in CA-REL-0 to CA-REL-4, so none blocks the minimum commercial release. Commercial metering (COM-002), which CA-REL-4 does need, has a complete requirement (CA-PRQ-COM-002).

### 4.2 Requirements and obligations without an implementing feature

None. Every product requirement, enabler requirement and governance obligation has at least one implementing feature.

### 4.3 Areas where requirements are intentionally thin

These areas have requirements for their principal obligations only. More detailed requirements are written in each milestone's GO, not now, because their content depends on decisions not yet made:

- **Enterprise track (CA-REL-6):** SAML and SCIM attribute mapping, custom-role policy language, residency region list ([CA-OQ-004](RISK-REGISTER.md)).
- **Advanced intelligence (CA-REL-7):** model families, backtest thresholds and calibration targets.
- **Remediation execution (CA-REL-8):** the eligible action list for autonomy, which the owner decides in CA-MS-27.
- **Commercial:** pricing units and billing provider ([CA-OQ-003](RISK-REGISTER.md)).

Undecided values inside existing requirements are listed in [PRODUCT-REQUIREMENTS](PRODUCT-REQUIREMENTS.md).

## 5. Dependency and release consistency

Checked for every feature and milestone:
- every feature dependency is delivered in the same milestone or in a milestone the feature's milestone depends on, directly or transitively;
- the milestone dependency graph has no cycles;
- no milestone in a sequential release (CA-REL-0 to 4) depends on a milestone in a later release or in a capability track.

Result: no violations. Cross-track dependencies, which are allowed but constrain scheduling, are listed in [MASTER-ROADMAP §5](MASTER-ROADMAP.md#dependency-analysis).

## <a id="ca-ms-03-evidence"></a>6. CA-MS-03 verification evidence (integrated)

Evidence for the CA-MS-03 features, integrated by PR #57 (merge commit `b71e41c`, 2026-12-10), against the acceptance criteria in §2. "Met" means met by developer-authored tests in this repository's CI; nothing here is independent verification. Details and limitations: [CA-MS-03 implementation record](../platform/ca-ms-03/implementation-record.md); deferred criteria and their proposed receiving milestones: [record §12](../platform/ca-ms-03/implementation-record.md#completion-matrix).

| Feature | Acceptance criterion (§2) | Evidence | Result |
|---|---|---|---|
| FND-007 | Import boundaries enforced per role; existing tests, kind jobs and replays unchanged | `supply_chain.py` `layers` check, `LayerTests`; `test_process_roles.py`; `ShutdownTests` (real role processes); full CI; replay digests in the record | Met: module boundaries and separately runnable `api`, `worker`, `relay` roles |
| FND-008 | Transactional enqueue; at-least-once delivery; idempotent handlers proven by crash-injection tests | `test_platform_queue_db.py`: idempotent requests, concurrent claims, lease linearization (expiry inside the transaction and during lock waits), restart recovery, rollback, duplicate execution, outbox only with completion | Met against real PostgreSQL, including `CrashRecoveryTests`: worker and relay processes killed at deterministic points ([record §13](../platform/ca-ms-03/implementation-record.md#crash-recovery)); at-least-once; exactly-once not claimed |
| FND-009 | Every new data-plane table has a tenant key; RLS on every runtime role; 0001 to 0010 byte-identical | `test_platform_tenancy_db.py`; `test_platform_compatibility.py`; tenant-bounded recovery (`CrashRecoveryTests`) | Met for schema `ca_platform`; historical `ca` schema tenancy deferred to CA-MS-18 by owner disposition |
| FND-011 | Signals emitted for every role; log scanner finds no tokens or secret values | `test_observability.py` log scanner; `test_api_observability.py`; `test_collector_telemetry.py`; observed worker and API role tests | Met for in-process signals of every role (worker, relay, API, collector); external exporters deferred to CA-MS-14 by owner disposition |
| ING-001 | Exact-version manifests; observations outside declared types or scope rejected | `test_adapter_protocol.py` (including decoded-job authorization and coverage contradictions), `test_adapter_runtime.py` | Met with synthetic adapters |
| ING-003 | Own OS identity, no inbound network, outbound allowlist; escape tests fail | `test_adapter_runtime.py` (process, bounded total runtime, cleanup, interruption, environment) | Partial, POSIX only, not a sandbox: OS identity, network isolation, filesystem confinement and escape verification deferred to CA-MS-04 by owner disposition |
| URM-001 | Identity vectors pass in Python and an independent checker | `test_resource_identity.py`; `independent/resource_identity_check.py` (50 vectors) | Met with synthetic vectors |
| URM-002 | Exact-version registry; unknown types rejected | `test_resource_registry.py` | Met; capabilities declared, not verified (provider-specific verification in the provider adapter milestones) |

## <a id="ca-ms-04-preparation"></a>7. CA-MS-04 preparation (2026-12-10, documentation only)

No CA-MS-04 acceptance criterion is met. The proposed mapping of work packages P0 to P12 to the CA-MS-04 features, requirements, risks, decisions and acceptance criteria is in the [CA-MS-04 plan](../platform/ca-ms-04/implementation-plan.md#packages), and the proposed adversarial tests are in its [test plan](../platform/ca-ms-04/implementation-plan.md#test-plan). PSEC-001 ("reviewed by the named security reviewer") is not met by the AI-assisted review CA-AIR-001. Under F-2 (approved with amendments, not yet effective), CA-MS-04 statuses are kept separate: internal engineering completed, security acceptance outstanding, real infrastructure integration authorized, external deployment authorized.

## <a id="ca-ms-04-evidence"></a>8. CA-MS-04 implementation evidence (integrated by PR #59, `0f877e6`, 2026-12-13)

**Update (2026-12-14).** CA-MS-04 was integrated on 2026-12-13 and its Tier 1 internal engineering is completed under the owner dispositions; the mapping below is unchanged. No criterion is specialist-accepted ([record §20](../platform/ca-ms-04/implementation-record.md#integration)).

The work-package-to-test mapping, the 25-finding and CA4-OBS-01 reconciliation and each acceptance-test result are in the [CA-MS-04 implementation record](../platform/ca-ms-04/implementation-record.md). Internal verification only: no CA-MS-04 acceptance criterion is specialist-accepted or owner-accepted. The owner's dispositions of 2026-12-13 and the receiving gate of each unmet criterion are in the [owner dispositions](../platform/ca-ms-04/owner-dispositions.md#dispositions) and the [final acceptance matrix](../platform/ca-ms-04/exit-matrix.md#final). The Tier 1 scope is accepted in principle, subject to final controlled integration; no criterion is marked met by a disposition.

| Feature | Evidence |
|---|---|
| CA-FEAT-FND-005 | `tools/supply_chain/test_evidence.py` (advisory evidence states); AT-23 blocked → D1: scanner-admission and CI-enforcement GO, before CA-REL-0 acceptance |
| CA-FEAT-FND-006 | `tools/supply_chain/test_evidence.py` (reproducibility, tamper rejection, unsigned); AT-25 partial → D2: first release-artifact gate (CA-FEAT-COM-004) |
| CA-FEAT-FND-010 | AT-08, AT-08b (`tests/integration/test_ca_ms04_tls_db.py`) → D6 (classification): first milestone requesting non-synthetic data |
| CA-FEAT-FND-012 | AT-20, AT-22 (`tests/integration/test_ca_ms04_audit_lifecycle_db.py`) |
| CA-FEAT-FND-013 | AT-18, AT-19, AT-21 (same file) |
| CA-FEAT-PSEC-001 | [Threat model](../platform/ca-ms-04/threat-model.md), active for internal use; not reviewed → D3: formal security acceptance |
| CA-FEAT-PSEC-005 | [Draft process](../platform/ca-ms-04/vulnerability-disclosure-process.md) → D4: X-1 |
| CA-FEAT-ING-003 (deferred scope) | AT-09 to AT-14, AT-31 (`tests/app/test_ca_ms04_p3_p4.py`, `tests/integration/test_ca_ms04_descriptor_db.py`) → D5: D-01 blocks every Tier 2 and Tier 3 authorization |

## <a id="ca-ms-05-evidence"></a>9. CA-MS-05 implementation evidence (draft PR #60, pending integration)

**Update (2026-12-15).** Integrated on `main` by PR #60 (merge `72193a6`, [integration record](../platform/ca-ms-05/README.md#integration)); the heading keeps the pre-merge wording. ING-004's criterion "recordings 0.1 to 0.8 ... through the adapter" remains unmet after the G13 follow-up ([G13 record](../platform/ca-ms-05/g13-shared-acquisition.md)). **Update (2026-12-17).** The G13 follow-up is integrated on `main` by PR #61 (merge `464624d`, [G13 record §15](../platform/ca-ms-05/g13-shared-acquisition.md#g13-integration)); the criterion is still unmet and R-A to R-F are not implemented or accepted.

Internal verification only, synthetic data only. Criteria are those of §2; what Tier 1 cannot complete has a receiving gate in the [CA-MS-05 record](../platform/ca-ms-05/README.md#gates).

| Feature | Evidence | Against the §2 criterion |
|---|---|---|
| CA-FEAT-ING-004 | `tests/app/test_ca_ms05_protocol.py`, `test_ca_ms05_k8s_adapter.py`, `test_ca_ms05_runtime_security.py`, `test_ca_ms05_acquisition_parity.py`; `tests/integration/test_ca_ms05_db.py` (job processing, retry budgets); `tests/kind/ca_ms05_kind.py` (adapter path on kind); existing kind jobs on the PR | Partial (Partially implemented): existing kind jobs and recordings 0.1 to 0.8 unchanged, but produced by the unchanged collector, not through the adapter; deferred-scope proposal ([§16](../platform/ca-ms-05/README.md#gpt-005)) |
| CA-FEAT-ING-005 | `test_ca_ms05_k8s_adapter.py`, `test_ca_ms05_continuity.py`, `test_ca_ms05_relationships.py`; recorded fixtures (`tools/k8s_fixtures.py`); `k8s-adapter-kind` (`tests/kind/ca_ms05_kind.py`: inventory, observed changes, relationships, empty versus missing coverage, Nodes grant, real-token 403s with positive controls) | Internally verified within the approved fixture and disposable-cluster scope (owner, 2026-12-14): core types at C1 to C3 disposable-cluster verified on kind v1.37.0 (G2 satisfied for that scope only); the criterion's "supported versions" beyond v1.37.0 and real clusters outstanding (G1, G3); no Secrets |
| CA-FEAT-ING-006 | `tests/app/test_ca_ms05_agent.py` (no listener, mTLS, rogue CA, canary, assignment checks, typed refusals, gateway ownership and bounds) | Partial: no listening port verified; mTLS enrolment, signed binary and a durable gateway outstanding (G4, G5, G11) |
| CA-FEAT-ING-019 | `tests/app/test_ca_ms05_scheduler.py`, `test_ca_ms05_retry.py`; `tests/integration/test_ca_ms05_db.py` (enqueue correctness, targeted backpressure, retry budgets, Retry-After, fairness, crash, concurrency) | Internally verified within the approved single-process scheduling and PostgreSQL scope (owner, 2026-12-14; final retry-admission check done): V1, V2 on synthetic load, in-process limits; production-scale load, distributed limits and durable accepted requests outstanding (G6, G12) |
| CA-FEAT-URM-003 (contribution) | `test_ca_ms05_continuity.py` (deletion, re-creation with a new UID, gaps never imply deletion) | Contribution only; URM-003 stays with its own milestone |

## <a id="ca-ms-06-evidence"></a>10. CA-MS-06 Tier 1 synthetic evidence (draft PR #63, pending integration)

Prepared 2026-12-17; no criterion below is met in full and none is changed. Evidence is synthetic (V1 contract and unit tests, V2 recorded-response replay, CI PostgreSQL); V3 sandbox evidence does not exist ([CA-MS-06 record](../platform/ca-ms-06/README.md), [Stage 1 corrections](../platform/ca-ms-06/stage1-review-corrections.md)).

| Feature | Criterion (unchanged) | Synthetic evidence | Unmet part | Classification (owner-approved, conditional on integration of PR #63) |
|---|---|---|---|---|
| ING-002 | Credentials minted per job and scope, expire with the job; none stored in the core database | Synthetic broker contract: exact operation-to-action mapping, manifest and scope binding, per-job references, job-authorization expiry, revocation (V1) | No live credential; no STS; V3 | Partially implemented (pending integration) |
| ING-007 | MVP categories at C1 to C3 in sandbox accounts; allowlist excludes secret-returning reads | EC2 instance C1 to C3 and network relationship targets against fixtures (V1, V2, PostgreSQL); read allowlist | Seven categories; sandbox accounts (V3) | Partially implemented (pending integration) |
| ING-008 | Changes with intervals and actors; delivery delay recorded as a gap | Observed CloudTrail changes, consistency-checked; delay recorded as `continuity_gap` (V1, V2) | Actors and intervals not representable in protocol 0.2 (CA-DEC-010, Proposed); V3 | Partially implemented (pending integration) |
| EVL-008 | Sandbox harness with spending controls | Requirements proposal only | All | Proposed |
| PSEC-002 | Writes and secret reads denied for every adapter identity | Synthetic representation tests (not IAM tests) | All (needs sandbox) | Proposed |

Integrated on 2026-12-17 by PR #63 (merge `b9292b3`): the three conditional classifications above now apply on `main`, as the owner confirmed in the CA-MS-06 AWS Stage 1 Controlled Integration GO. The criteria and unmet parts are unchanged ([integration record](../platform/ca-ms-06/integration-record.md)).
