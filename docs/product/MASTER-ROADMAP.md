# Master roadmap

**Status: PROPOSED (revision 2).** Every milestone below is Planned or Proposed. None is authorized. **Each milestone needs its own explicit GO before any implementation**, as every Phase 2 item did. No durations or dates are promised before technical sizing, consistent with the [Phase 2 backlog](../reviews/phase1d/phase2-backlog.md). Release targets name a release scope, not a date.

The product owner has accepted the universal multi-cloud direction **in principle**. That acceptance does not approve any individual decision, requirement or milestone in this document; each remains Proposed until separately accepted.

Feature IDs are defined in [FEATURE-CATALOG](FEATURE-CATALOG.md), traces and acceptance criteria in [TRACEABILITY](TRACEABILITY.md), decisions in [DECISION-REGISTER](DECISION-REGISTER.md) and [OWNER-DECISIONS](OWNER-DECISIONS.md), risks in [RISK-REGISTER](RISK-REGISTER.md).

## 1. Vision and release scope are different things

The [product vision](PRODUCT-VISION.md) is the full long-term scope and is not reduced by any release. Each release below is a **step** towards it. CA-REL-4, the minimum commercial release, deliberately contains a small part of the vision; capabilities outside it are scheduled in tracks, not dropped.

## 2. Release scopes

```mermaid
flowchart TB
  R0["REL-0 Engineering foundation"] --> R1["REL-1 Internal engineering MVP"]
  R1 --> R2["REL-2 Private alpha"]
  R2 --> R3["REL-3 Paid pilot"]
  R3 --> R4["REL-4 Minimum commercial release"]
  R4 --> R5["REL-5 Optional<br/>commercial capabilities"]
  R4 --> R6["REL-6 Enterprise<br/>track"]
  R4 --> R7["REL-7 Advanced<br/>intelligence track"]
  R4 --> R8["REL-8 Governed remediation<br/>and autonomy track"]
  R5 -.->|AI, observability| R7
  R5 -.->|export-only plans| R8
```

CA-REL-0 to CA-REL-4 are **sequential**: each needs the previous release's gate. CA-REL-5 to CA-REL-8 are **capability tracks**: each milestone has its own gate, and tracks run in parallel once their dependencies are met. Some CA-REL-5 capabilities may be offered to pilot customers before CA-REL-4 as options, but none is a prerequisite of CA-REL-4.

| Release | Kind | Purpose | Milestones | Exit gate (all required) |
|---|---|---|---|---|
| **CA-REL-0** Engineering foundation | Sequential | Reconcile records, close governance decisions, and lay platform foundations without changing verified behaviour | MS-00, MS-01, MS-02, MS-03, MS-04 | Records reconciled; CA-PAD and owner decisions dispositioned; CA-DEC-008 authorities named or explicitly deferred; platform skeleton (modules, tenant-aware schema, queue, adapter protocol) merged; all existing CI green; CA-MS-04 AC-1 met (advisory scanning in CI that fails on an unreviewed Critical finding), by owner disposition of 2026-12-13 ([D1](../platform/ca-ms-04/owner-dispositions.md#d1)); contract profiles 1 to 5, rule profiles 1 to 4 and migrations 0001 to 0010 byte-identical; CA-MS-02 progressed as far as its prerequisites allow, with blocked items reported, not waived (its completion is required by CA-MS-33 and CA-REL-4, not by this gate) |
| **CA-REL-1** Internal engineering MVP | Sequential | First end-to-end product on Kubernetes, AWS and Azure in AU4 Labs sandbox environments: continuous inventory and health monitoring, change alerts, incident lifecycle, change-centric RCA, deterministic recommendations, health dashboard, on-demand RCA reports including PDF | MS-05, MS-06, MS-07, MS-08, MS-28, MS-09, MS-29, MS-10, MS-11 | Every REL-1 feature verified at the validation layers V1 to V4 in sandbox environments; coverage cells C1 to C4 for the MVP categories verified; security gate for REL-1 (threat model, permission tests, no open Critical or High findings) |
| **CA-REL-2** Private alpha | Sequential | Two to five design partners on non-production environments, single-tenant (self-hosted or AU4 Labs dedicated), free or nominal fee | MS-12, MS-13 | Single-tenant install, upgrade, backup and restore tested; data handling agreement signed; external penetration test with no open Critical or High findings; disclosure policy published; CA-PRQ-ENT-002 minimum access control verified before first external access; report retention, revocation and deletion working; V5 independent evaluation started or an explicit owner decision to proceed on development-set evidence and to say so to partners |
| **CA-REL-3** Paid pilot | Sequential | Time-limited paid pilots in single-tenant or dedicated deployments with agreed success criteria; SSO and RBAC | MS-32, MS-30 | Charter product-validation gate passed (at least 3 of 15 discovery participants request a pilot proposal and at least 1 signs a paid pilot); pilot agreements with data handling terms; OIDC SSO, RBAC and MFA verified (CA-PRQ-ENT-012); support process in place; alpha findings resolved or accepted by the owner |
| **CA-REL-4** Minimum commercial release (Commercial V1) | Sequential | The minimum commercially sellable product: Kubernetes, AWS and Azure, single-tenant self-hosted or AU4 Labs dedicated deployment, secure operation | MS-33, MS-19 | Production-readiness gate: SLOs set from measurement and met; DR tested; SOC 2 Type I readiness assessed (no report claimed until issued); licence enforcement and metering; support; charter commercial-readiness gate (security, data handling, access, escalation, contract artifacts); independent evaluation (V5) of the V1 mechanism catalog with a published summary; claim-policy review. GCP, AI, FinOps and multi-tenant SaaS are not required |
| **CA-REL-5** Optional commercial capabilities | Track | Independently gated add-ons that can ship after REL-4, or earlier as pilot options, without blocking it: GCP, observability adapters, security posture, FinOps, AI assistance, multi-tenant hybrid SaaS, scheduled reports, branding, external delivery, integrations, export-only remediation plans | MS-14, MS-15, MS-16, MS-17, MS-18, MS-20, MS-31 | Each capability has its own gate, stated in its milestone; for multi-tenant SaaS: isolation verified across every layer and externally tested; for AI: CA-DEC-004 approval for any external route and adversarial corpora passing |
| **CA-REL-6** Enterprise capability track | Track | Large and regulated organizations: SAML and SCIM, custom roles, residency regions, customer-managed keys, HA self-hosted distribution, silo SaaS, compliance assessments, Oracle Cloud, private cloud, on-premises | MS-21, MS-22, MS-23 | Enterprise deployment guide verified in several topologies; residency enforcement tests; compliance assessments reproducible; per-provider coverage cells verified |
| **CA-REL-7** Advanced intelligence track | Track | Anomaly detection, prediction, cross-cloud causal reasoning v2, AI-generated recommendations, calibrated confidence, attack-path analysis | MS-24, MS-25 | Backtested and calibrated models; cross-provider mechanisms evaluated at V5; AI-generated recommendations validated and labelled |
| **CA-REL-8** Governed remediation and autonomy track | Track | Human-approved execution of typed plans through the separate remediation plane, then policy pre-authorized low-risk actions | MS-26, MS-27 | Remediation security gate: dedicated threat model, independent security review, red team of approval and execution, rollback and emergency-stop drills; charter amendment approved |

### 2.1 The six product stages

| Stage | Release | Who uses it | Commercial form | Deployment |
|---|---|---|---|---|
| 1. Internal engineering MVP | CA-REL-1 | AU4 Labs only, on AU4 Labs sandbox environments with synthetic workloads | None | Single-node, AU4 Labs |
| 2. Private alpha | CA-REL-2 | 2 to 5 design partners, non-production environments | Free or nominal fee | Single-tenant: customer self-hosted or AU4 Labs dedicated |
| 3. Paid pilot | CA-REL-3 | Pilot customers that passed discovery | Time-limited paid pilot with success criteria | Single-tenant: self-hosted or AU4 Labs dedicated |
| 4. Minimum commercially sellable product | CA-REL-4 | Paying customers | Subscription licence | Single-tenant: self-hosted or AU4 Labs dedicated |
| 5. Optional commercial capabilities | CA-REL-5 | Paying customers, by add-on | Add-ons | As CA-REL-4, plus multi-tenant hybrid SaaS when its gate passes |
| 6. Enterprise and advanced tracks | CA-REL-6 to 8 | Enterprise, regulated and opt-in customers | Tiers and add-ons | All modes |

### 2.2 What is not required for the minimum commercial release

GCP, AI assistance, FinOps, security posture, multi-tenant SaaS, automated billing-provider integration, scheduled reports, branding, external delivery, integrations and remediation of any kind are **not** CA-REL-4 prerequisites. Commercial metering **is** a prerequisite; invoicing is done manually or with an external accounting system from the meter records ([ENTERPRISE-ARCHITECTURE §8](ENTERPRISE-ARCHITECTURE.md)). Each is an independently gated capability (CA-REL-5 onwards).

Security, legal and validation obligations are **not** relaxed: CA-REL-4 still requires the penetration test, the data handling and contract artifacts of the charter's commercial-readiness gate, a decided licence, and an independent (V5) evaluation of the shipped mechanism catalog. The last of these is currently blocked (§5).

## 3. Recommended MVP scope (CA-REL-1)

**Providers:** Kubernetes (real clusters, core workload, network and scaling types), AWS first and Azure second ([CA-OD-001](OWNER-DECISIONS.md)).

**Categories:** compute, containers and managed Kubernetes, serverless, networking, load balancers, storage metadata, managed databases, identity metadata ([PROVIDER-COVERAGE](PROVIDER-COVERAGE.md)).

**Capabilities.** The MVP is a continuously running product, not only an on-demand RCA tool:

| Capability | Features | Milestone |
|---|---|---|
| Continuous inventory with coverage and gaps | ING-004 to ING-010, ING-019, URM-003, URM-007 | CA-MS-05 to 08 |
| Change history with actors from provider audit logs | ING-008, ING-010, URM-003 | CA-MS-06 to 08 |
| Dependency graph and as-of history | URM-004 to URM-006, URM-008 | CA-MS-08 |
| Continuous resource health monitoring | MON-001 | CA-MS-28 |
| Availability and stale-data indicators | MON-002 | CA-MS-28 |
| Significant infrastructure-change alerts | MON-003, MON-004 | CA-MS-28 |
| Basic incident lifecycle | INV-004, INV-010 | CA-MS-09, CA-MS-29 |
| Change-centric RCA across Kubernetes, AWS and Azure | INV-001 to INV-003, INV-005, INV-006, INV-008 | CA-MS-09 |
| Deterministic, evidence-backed corrective and preventive recommendations | REC-001, REC-002, REC-004 | CA-MS-29 |
| Infrastructure health dashboard | MON-005 | CA-MS-11 |
| On-demand RCA reports in HTML, PDF, Markdown and JSON, signed, with an export manifest | RPT-001 to RPT-003, RPT-005, RPT-012, RPT-013 | CA-MS-10 |
| Change-impact and health reports | RPT-007 | CA-MS-28 |
| Authenticated read-only API and UI; single-node installer | ENT-001, ENT-002, ENT-011 | CA-MS-11 |

**Safety:** read-only everywhere; no AI; no remediation; no egress except to provider APIs and administrator-approved alert destinations.

### 3.1 Recommendations, prediction and autonomy are different capabilities

| Kind | What it is | Release | Authority |
|---|---|---|---|
| Deterministic recommendation | A versioned rule maps a confirmed mechanism or verified state to a corrective or preventive action, citing evidence (CA-FEAT-REC-001, 002, 004) | CA-REL-1 | Advice only; never executes |
| AI-generated recommendation | A model proposes a recommendation; deterministic validators check citations and facts; labelled AI-generated (CA-FEAT-REC-005) | CA-REL-7 | Advice only; never executes |
| Predictive signal | Anomaly, risk or forecast with horizon and interval (CA-FEAT-PRD-001 to 005) | CA-REL-7 | Signal only; never a cause |
| Export-only plan | Typed actions exported as an IaC pull request, runbook or ticket (CA-FEAT-REM-001 to 003) | CA-REL-5 | Humans execute outside the product |
| Human-approved execution | The remediation plane executes an approved typed plan (CA-FEAT-REM-004 to 007) | CA-REL-8 | Approval bound to the plan digest |
| Policy pre-authorized autonomy | Eligible low-risk reversible actions under tenant policy (CA-FEAT-REM-008) | CA-REL-8 | Policy, with kill switch |

## <a id="recommended-first-milestones"></a>4. Recommended first implementation milestones

If the owner approves the roadmap, the recommended order of the first GOs is:

1. **CA-MS-00 Record reconciliation.** Documentation only; removes stale records before new work cites them. Needs owner authorization for anything outside `docs/product`.
2. **CA-MS-01 Governance and authority closeout.** Unblocks everything else: named authorities, CA-PAD and CA-OD dispositions, the charter amendment and the licence decision. Without a named security reviewer, no security gate can pass.
3. **CA-MS-03 Platform core foundation**, then **CA-MS-04 Security and supply-chain foundation**, which builds on its schema (its CI scanning and disclosure-policy parts can start alongside CA-MS-03). Both are internal and synthetic-only, and preserve every existing behaviour byte for byte.
4. **CA-MS-05 Kubernetes adapter generalization.** The lowest-risk first adapter: it extends verified code and needs no cloud account.
5. **CA-MS-06 AWS adapter**, only after a separate GO activates AU4 Labs sandbox accounts with practical spending controls: budgets and alerts, plus quotas, resource restrictions, automated cleanup and cost monitoring ([CA-OD-006](OWNER-DECISIONS.md)). Budgets and alerts alone cannot guarantee a hard spending limit.

<a id="ca-ms-02-parallel"></a>**CA-MS-02 is a parallel, independent-evaluation track.** It does not sit on the sequence above and does not prevent internal engineering foundation work (CA-MS-03, CA-MS-04) or MVP development (CA-REL-1) while its prerequisites remain blocked. No milestone in CA-REL-0 to CA-REL-3 depends on it, and the CA-REL-0 gate requires only that it is progressed as far as its prerequisites allow, with blocked items reported, not waived ([VALIDATION-STRATEGY](VALIDATION-STRATEGY.md)). Its relationship to the commercial release is mandatory and unchanged: CA-MS-33 depends on CA-MS-02, and CA-REL-4 cannot pass until CA-MS-33 is complete. No evaluation or security gate is waived by running it in parallel. It should be pursued as soon as CA-MS-01 names the independent roles.

## <a id="dependency-analysis"></a>5. Milestone dependencies and longest dependency chains

Edges show direct dependencies after transitive reduction (an edge implied by a longer path is omitted). Blocked milestones are dashed. The graph is drawn in two parts so that each stays readable: the sequential path to CA-REL-4, and the capability tracks.

**Part 1: path to the minimum commercial release (CA-REL-0 to CA-REL-4)**

```mermaid
flowchart TB
  subgraph REL0["CA-REL-0 Engineering foundation"]
    MS00["MS-00 Record reconciliation"]
    MS01["MS-01 Governance and authority closeout"]
    MS02["MS-02 Independent evaluation track for the Kubernetes engine (blocked)"]
    MS03["MS-03 Platform core foundation"]
    MS04["MS-04 Security and supply-chain foundation"]
  end
  subgraph REL1["CA-REL-1 Internal engineering MVP"]
    MS05["MS-05 Kubernetes adapter generalization"]
    MS06["MS-06 AWS adapter"]
    MS07["MS-07 Azure adapter"]
    MS08["MS-08 Unified inventory, dependency graph and history"]
    MS28["MS-28 Continuous health monitoring and change alerts"]
    MS09["MS-09 Investigation engine generalization"]
    MS29["MS-29 Incident lifecycle and deterministic recommendations"]
    MS10["MS-10 Reporting v1 (on-demand)"]
    MS11["MS-11 Product API, UI and health dashboard v1"]
  end
  subgraph REL2["CA-REL-2 Private alpha"]
    MS12["MS-12 Design-partner deployment"]
    MS13["MS-13 Alpha validation and calibration"]
  end
  subgraph REL3["CA-REL-3 Paid pilot"]
    MS32["MS-32 Single-tenant identity and access"]
    MS30["MS-30 Paid pilot programme"]
  end
  subgraph REL4["CA-REL-4 Minimum commercial release (Commercial V1)"]
    MS33["MS-33 Independent evaluation of the commercial mechanism catalog (blocked)"]
    MS19["MS-19 Commercial hardening (single-tenant and dedicated)"]
  end
  MS00 --> MS01
  MS01 --> MS02
  MS01 --> MS03
  MS03 --> MS04
  MS04 --> MS05
  MS04 --> MS06
  MS06 --> MS07
  MS05 --> MS08
  MS08 --> MS28
  MS07 --> MS28
  MS08 --> MS09
  MS07 --> MS09
  MS09 --> MS29
  MS28 --> MS29
  MS29 --> MS10
  MS10 --> MS11
  MS11 --> MS12
  MS12 --> MS13
  MS11 --> MS32
  MS13 --> MS30
  MS32 --> MS30
  MS02 --> MS33
  MS09 --> MS33
  MS30 --> MS19
  MS33 --> MS19
  style MS02 stroke-dasharray: 5 5
  style MS33 stroke-dasharray: 5 5
```

**Part 2: capability tracks (CA-REL-5 to CA-REL-8). Rounded nodes are milestones from Part 1 or another track**

```mermaid
flowchart LR
  MS05(["MS-05"])
  MS06(["MS-06"])
  MS08(["MS-08"])
  MS29(["MS-29"])
  MS10(["MS-10"])
  MS32(["MS-32"])
  MS19(["MS-19"])
  subgraph REL5["CA-REL-5 Optional commercial capabilities"]
    MS14["MS-14 GCP and observability adapters"]
    MS15["MS-15 Security posture"]
    MS16["MS-16 FinOps"]
    MS17["MS-17 AI-assisted investigation"]
    MS18["MS-18 Multi-tenant hybrid SaaS"]
    MS20["MS-20 Scheduled reports, branding, external delivery and integrations"]
    MS31["MS-31 Typed remediation plans, export only"]
  end
  subgraph REL6["CA-REL-6 Enterprise capability track"]
    MS21["MS-21 Enterprise identity, tenancy and deployment"]
    MS22["MS-22 Compliance and governance"]
    MS23["MS-23 Additional providers"]
  end
  subgraph REL7["CA-REL-7 Advanced intelligence track"]
    MS24["MS-24 Anomaly detection and prediction"]
    MS25["MS-25 Cross-cloud causal reasoning v2 and AI recommendations"]
  end
  subgraph REL8["CA-REL-8 Governed remediation and autonomy track"]
    MS26["MS-26 Human-approved remediation execution"]
    MS27["MS-27 Policy pre-authorized low-risk autonomy"]
  end
  MS06 --> MS14
  MS08 --> MS14
  MS10 --> MS15
  MS10 --> MS16
  MS10 --> MS17
  MS19 --> MS18
  MS32 --> MS20
  MS29 --> MS31
  MS18 --> MS21
  MS15 --> MS22
  MS05 --> MS23
  MS06 --> MS23
  MS14 --> MS24
  MS16 --> MS24
  MS15 --> MS25
  MS17 --> MS25
  MS19 --> MS25
  MS24 --> MS25
  MS31 --> MS26
  MS19 --> MS26
  MS26 --> MS27
```

### 5.1 Unweighted longest dependency chains to the minimum commercial release

This is an **unweighted** analysis: every milestone counts as one step. Milestone durations and resource constraints have not been estimated, so this is not a critical-path analysis and does not predict a schedule. A critical path will be computed once each milestone on these chains has been sized and resourced.

The longest dependency chain to CA-REL-4, counted in milestones:

CA-MS-00 → CA-MS-01 → CA-MS-03 → CA-MS-04 → CA-MS-05 → CA-MS-08 → CA-MS-09 → CA-MS-29 → CA-MS-10 → CA-MS-11 → CA-MS-12 → CA-MS-13 → CA-MS-30 → CA-MS-19

It has 14 milestones. There are 4 equally long chains (14 milestones each). Together they pass through CA-MS-00, CA-MS-01, CA-MS-03, CA-MS-04, CA-MS-05, CA-MS-06, CA-MS-07, CA-MS-08, CA-MS-28, CA-MS-09, CA-MS-29, CA-MS-10, CA-MS-11, CA-MS-12, CA-MS-13, CA-MS-30, CA-MS-19. These are the milestones to size first: once durations are known, the critical path will be one of these chains or a chain made longer by its durations, such as the blocked chain through CA-MS-02 and CA-MS-33 (§5.2). Shortening any chain needs parallel work off it, not removal of gates.

### 5.2 Blocked dependencies

Blocked milestones upstream of CA-REL-4: CA-MS-02, CA-MS-33. **CA-REL-4 cannot pass while the independent evaluation prerequisites remain unmet** (007c/D1 appointments, 007c/D9 trusted provisioning, S2 specialist acceptance, the D12 lock). This is the most important schedule risk in the roadmap ([CA-PRISK-021](RISK-REGISTER.md)). It is not removed by this roadmap; the owner may only change it by an explicit decision about CA-REL-4's validation requirement, which this package does not propose. The blockage does not stop CA-REL-0 to CA-REL-3 engineering work, because CA-MS-02 runs as a parallel track ([§4](#ca-ms-02-parallel)); it stops only CA-MS-33 and therefore CA-REL-4.

CA-REL-2 has a recorded alternative: an explicit owner decision to proceed with design partners on development-set evidence and to say so to them ([VALIDATION-STRATEGY](VALIDATION-STRATEGY.md)).

### 5.3 Cross-track dependencies

Allowed, but they constrain scheduling between tracks:

| Milestone | Track | Depends on | Track |
|---|---|---|---|
| CA-MS-21 | CA-REL-6 | CA-MS-18 | CA-REL-5 |
| CA-MS-22 | CA-REL-6 | CA-MS-15 | CA-REL-5 |
| CA-MS-24 | CA-REL-7 | CA-MS-14 | CA-REL-5 |
| CA-MS-24 | CA-REL-7 | CA-MS-16 | CA-REL-5 |
| CA-MS-25 | CA-REL-7 | CA-MS-15 | CA-REL-5 |
| CA-MS-25 | CA-REL-7 | CA-MS-17 | CA-REL-5 |
| CA-MS-26 | CA-REL-8 | CA-MS-31 | CA-REL-5 |

### 5.4 Checks

- No cycles in the milestone graph.
- No milestone in CA-REL-0 to 4 depends on a later release or on a capability track.
- Every feature's dependencies are delivered in its own milestone or an upstream milestone.
- Every milestone has at least one feature.

## 6. Milestones

Each milestone records eleven fields: objective, features, dependencies, prerequisites, architecture decisions, security implications, acceptance criteria, verification, current status, release target and outstanding risks. Validation layers V1 to V7 are defined in [VALIDATION-STRATEGY](VALIDATION-STRATEGY.md).

**Completion rule for every milestone.** In addition to its own acceptance criteria, a milestone is complete only when this roadmap, [FEATURE-CATALOG](FEATURE-CATALOG.md), [CURRENT-STATE](CURRENT-STATE.md) and [TRACEABILITY](TRACEABILITY.md) are updated, and [PROVIDER-COVERAGE](PROVIDER-COVERAGE.md), [DECISION-REGISTER](DECISION-REGISTER.md) and [RISK-REGISTER](RISK-REGISTER.md) where applicable. Every implementation PR names its milestone, feature IDs, applicable requirements, verification evidence and remaining limitations ([README](README.md#documentation-lifecycle)).

### CA-REL-0 Engineering foundation

#### <a id="ca-ms-00"></a>CA-MS-00 Record reconciliation

| Field | Content |
|---|---|
| Objective | Bring status records in line with `main` without rewriting history: an addendum, not an edit, where a record is historical |
| Features | CA-FEAT-FND-001 |
| Dependencies | None |
| Prerequisites | Owner GO for a documentation-only change outside `docs/product`; owner authorization for any retrospective integration record |
| Architecture decisions | CA-PAD-021 |
| Security implications | Correct the repository visibility statement in SECURITY.md (GitHub reports the repository as public); confirm no sensitive content in public history |
| Acceptance criteria | Each stale item in CURRENT-STATE §5 resolved by an addendum or a status update; integration records for PRs #50 to #53 only if the owner authorizes them; issues #1 to #10 triaged with a comment each, closed only by owner decision; PR #14 unchanged |
| Verification | Documentation validators; owner review |
| Current status | Completed: integrated by PR #55 (merge commit `aa974a3`, 2026-12-09; push CI run 48272337423, both required jobs passed) and accepted as completed by the product owner in the CA-MS-01 GO of 2026-12-09. Evidence in the [CA-MS-00 record](../platform/ca-ms-00/README.md#completion) |
| Release target | CA-REL-0 |
| Outstanding risks | CA-PRISK-010 |

#### <a id="ca-ms-01"></a>CA-MS-01 Governance and authority closeout

| Field | Content |
|---|---|
| Objective | Make decisions possible: name authorities, disposition the CA-PAD decisions and the owner-decision checklist, amend the charter, decide licence and distribution |
| Features | CA-FEAT-FND-002, CA-FEAT-FND-003, CA-FEAT-FND-004, CA-FEAT-FND-005 |
| Dependencies | CA-MS-00 |
| Prerequisites | Owner availability; at least one independent security reviewer and one licensing reviewer (CA-DEC-008) |
| Architecture decisions | CA-PAD-001, 003, 014, 021; owner decisions CA-OD-001 to 007; CA-DEC-008 disposition; CA-P2-001/D1 to D11 dispositions |
| Security implications | Without named reviewers, S2 and every security gate stay blocked |
| Acceptance criteria | Recorded decision (approved, amended or rejected) for each CA-PAD and CA-OD; charter amendment recorded or explicitly deferred; CA-P2-001/D2 decided; tiered dependency policy approved |
| Verification | Decision records with dates and authorities |
| Current status | **Stage 1 dispositioned; Stage 2 specialist reviews outstanding; milestone not complete** (owner dispositions 2026-12-09, integrated and Stage 1 accepted: PR #56, merge commit `e98b59e`, push run 48300795316; [record](../platform/ca-ms-01/dispositions.md)). Remaining blockers: security reviewer, licensing reviewer or counsel, independent architecture reviewer and other specialists ([Stage 2](../platform/ca-ms-01/dispositions.md#stage-2)) |
| Release target | CA-REL-0 |
| Outstanding risks | CA-PRISK-007, CA-PRISK-011 |

#### <a id="ca-ms-02"></a>CA-MS-02 Independent evaluation track for the Kubernetes engine

| Field | Content |
|---|---|
| Objective | Carry, unchanged, the existing CA-P2-007c obligations to an independent evaluation of the engine. A parallel track: it does not block CA-MS-03, CA-MS-04 or CA-REL-1 to CA-REL-3 work, and it is mandatory for CA-MS-33 and CA-REL-4 ([§4](#ca-ms-02-parallel)) |
| Features | CA-FEAT-EVL-001, CA-FEAT-EVL-002, CA-FEAT-EVL-003, CA-FEAT-EVL-004, CA-FEAT-EVL-005, CA-FEAT-EVL-006 |
| Dependencies | CA-MS-01 |
| Prerequisites | 007c/D1 appointments; 007c/D9 trusted PostgreSQL provisioning; S2 specialist acceptance; reviewed D12 unlock PR; real custody material (D10); offline image provisioning; author information package; workload-catalog variety for X1 and A1; F11 resolution; K1 to K4 for any R2 candidate; a separate GO |
| Architecture decisions | None new: the CA-P2-007c protocol governs |
| Security implications | S1 and S2 as defined in the protocol |
| Acceptance criteria | As defined by the protocol (T1 to T7, S1, S2), unchanged |
| Verification | The product kit under its own custody rules |
| Current status | Blocked (007c/D1, 007c/D9, S2; D12 lock in force) |
| Release target | CA-REL-0 |
| Outstanding risks | CA-PRISK-007, CA-RISK-006, CA-RISK-007 |

#### <a id="ca-ms-03"></a>CA-MS-03 Platform core foundation

| Field | Content |
|---|---|
| Objective | Restructure into platform modules and process roles while preserving every existing behaviour byte for byte |
| Features | CA-FEAT-FND-007, CA-FEAT-FND-008, CA-FEAT-FND-009, CA-FEAT-FND-011, CA-FEAT-ING-001, CA-FEAT-ING-003, CA-FEAT-URM-001, CA-FEAT-URM-002 |
| Dependencies | CA-MS-01 (Stage 1 integrated and accepted, under the staged exception F-1 recorded 2026-12-09; [record](../platform/ca-ms-01/dispositions.md#f-1)) |
| Prerequisites | Its own separate internal engineering GO; CA-MS-01 Stage 1 integrated and accepted; CA-PAD-002 to 006, 008 and 013 (tenant key) dispositioned (done 2026-12-09, integrated via PR #56, `e98b59e`). Under F-1 the scope is limited to internal synthetic-data engineering: module structure and import boundaries, resource identity and type registry, adapter protocol, PostgreSQL queue and outbox, tenant-aware schema foundations, additive migrations, platform observability foundations. Conditions: no new third-party dependency, real credential, cloud or AI integration, customer or production data, or CI or branch-protection change; no claim that new security boundaries are independently verified; security-sensitive changes recorded for later specialist review |
| Architecture decisions | CA-PAD-002, 004, 005, 006, 008, 013 |
| Security implications | Tenant key introduced before any customer data exists; new database roles least-privilege; row-level security as one layer only |
| Acceptance criteria | Contract profiles 1 to 5, rule profiles 1 to 4 and migrations 0001 to 0010 byte-identical; all existing tests and kind jobs green; new migrations additive; queue, adapter protocol 0.1, resource identity and type registry 0.1 with vectors |
| Verification | Existing CI plus new unit and integration tests; replay of all archived example bundles identical |
| Current status | **Completed within the F-1 internal engineering scope** (owner acceptance 2026-12-10): integrated by PR #57 (merge commit `b71e41c`, push run 48493077246; full manual run 48490422045 on the approved head; 168 PostgreSQL tests); migration 0011 frozen; S-03-01 to S-03-12 open for specialist review; no deferred capability claimed. History: eleven work packages implemented on PR #57, including separately runnable process roles, real-process crash recovery and API and collector instrumentation; pre-integration defects corrected ([record §9](../platform/ca-ms-03/implementation-record.md#verification)); owner dispositions recorded: exporters to CA-MS-14, adapter isolation and escape verification to CA-MS-04, historical evidence-schema tenancy to CA-MS-18, provider capability verification to the provider adapter milestones; POSIX the provisional adapter-runtime platform ([record §12](../platform/ca-ms-03/implementation-record.md#completion-matrix)). ([implementation record](../platform/ca-ms-03/implementation-record.md#integration)) |
| Release target | CA-REL-0 |
| Outstanding risks | CA-PRISK-009, CA-PRISK-024, CA-PRISK-025 |

#### <a id="ca-ms-04"></a>CA-MS-04 Security and supply-chain foundation

| Field | Content |
|---|---|
| Objective | Raise SSDLC controls to platform level before external code and data arrive |
| Features | CA-FEAT-FND-005, CA-FEAT-FND-006, CA-FEAT-FND-010, CA-FEAT-FND-012, CA-FEAT-FND-013, CA-FEAT-PSEC-001, CA-FEAT-PSEC-005 |
| Dependencies | CA-MS-01, CA-MS-03 |
| Prerequisites | Security reviewer named (mandatory; unchanged by the F-1 staged exception), plus every other applicable specialist approval. **Amendment F-2, approved with amendments 2026-12-10, effective since its controlled integration (PR #58) and owner acceptance on 2026-12-10**: CA-MS-04 and later milestones may receive separate synthetic-only internal engineering GOs without a human specialist appointment; the security reviewer is then required for security acceptance and for any real-infrastructure or external-release authorization ([F-2](../platform/ca-ms-04/governance-amendment-f2.md)) |
| Architecture decisions | CA-PAD-003, 009 |
| Security implications | Advisory scanning and provenance (CA-P2-001/D6 and D9); database TLS; retention, purge and audit log foundations; platform threat model |
| Acceptance criteria | Advisory scanning in CI; signed build artifacts; database TLS; purge and tombstones for the existing store (CA-DEC-005 as dispositioned); audit log module; threat model with PTB boundaries reviewed. *These original criteria are unchanged. Owner dispositions of 2026-12-13 carry AC-1 to a scanner-admission and CI-enforcement GO before CA-REL-0 acceptance, AC-2 to the first release-artifact gate (CA-FEAT-COM-004), and the AC-6 review to formal security acceptance ([dispositions](../platform/ca-ms-04/owner-dispositions.md))* |
| Verification | CI checks; CA-TEST-SEC-005, 007 and 008 extended |
| Current status | **Completed within the F-2 Tier 1 internal engineering scope** (integrated on 2026-12-13 by PR #59 (normal merge commit `0f877e6`, parents `b1c6d64` and `321d124`; tags `ca/pr-59-321d124` and `ca/main-before-integration-b1c6d64`; push run 49124447462: offline-checks, db-integration with 233 PostgreSQL tests and advisory-evidence passed; the six PR-only jobs were skipped on push and are not counted as passed)). The four statuses are separate ([owner dispositions §1](../platform/ca-ms-04/owner-dispositions.md#statuses)):<br>1. Internal engineering completion: completed (Tier 1), under owner dispositions D1 to D6 of 2026-12-13.<br>2. Formal security acceptance: outstanding.<br>3. Real infrastructure authorization: not authorized; D-01 is a mandatory blocker.<br>4. External deployment authorization: not authorized.<br>History: Tier 1 scope accepted in principle on 2026-12-13, subject to integration; P0 to P12 on PR #59 with six owner-dispositioned exceptions ([exit matrix §9](../platform/ca-ms-04/exit-matrix.md#final)). Verification is internal, on CI only ([implementation record §20](../platform/ca-ms-04/implementation-record.md#integration)) |
| Release target | CA-REL-0 |
| Outstanding risks | CA-PRISK-004; carried from CA-MS-03: CA-PRISK-024, CA-PRISK-025 and S-03-01 to S-03-12 |

### CA-REL-1 Internal engineering MVP

#### <a id="ca-ms-05"></a>CA-MS-05 Kubernetes adapter generalization

| Field | Content |
|---|---|
| Objective | Turn the existing collector into the first adapter and extend it to real clusters and core types |
| Features | CA-FEAT-ING-004, CA-FEAT-ING-005, CA-FEAT-ING-006, CA-FEAT-ING-019 |
| Dependencies | CA-MS-03, CA-MS-04 |
| Prerequisites | GO; disposable clusters only until a separate GO |
| Architecture decisions | CA-PAD-008, 009 |
| Security implications | Removing the loopback-only server check is a boundary change: threat review and new negative tests; still no Secrets and no writes |
| Acceptance criteria | Existing kind jobs unchanged and green; nodes, services, ingress, HPA, PVC, StatefulSets, DaemonSets and Jobs at C1 to C3; in-cluster agent outbound-only; real-token 403 tests for writes and Secrets |
| Verification | kind jobs; recorded fixtures; disposable real-distribution clusters |
| Current status | **Update 2026-12-17: G13 follow-up integrated on `main` by PR #61 (merge `464624d`, [G13 record §15](../platform/ca-ms-05/g13-shared-acquisition.md#g13-integration)); classifications unchanged; G13 open.** **Update 2026-12-15: integrated on `main` by PR #60 (merge `72193a6`, [integration record](../platform/ca-ms-05/README.md#integration)); classifications unchanged; G13 follow-up on a separate draft PR, G13 open ([G13 record](../platform/ca-ms-05/g13-shared-acquisition.md)).** Pre-merge record: **Implemented on draft PR #60, pending integration; Tier 1 engineering accepted in principle by the owner, subject to the final retry check (done) and controlled integration** (2026-12-14, F-2 Tier 1, synthetic only). Feature status: ING-004 Partially implemented (G13, a dedicated CA-MS-05 follow-up GO, mandatory before real Kubernetes adapter integration); ING-005 and ING-019 Internally verified within their approved scopes; ING-006 Partially implemented (loopback-only foundation). Detail: k8s-core adapter on additive `ca-adapter-protocol/0.2` with eleven types at C1 to C3, fixture verified and, through the adapter path, disposable-cluster verified on kind v1.37.0 with real-token 403 tests (owner-approved `k8s-adapter-kind` job, G2 closed); outbound-only agent in loopback mode; scheduling, throttling, retry budgets and fairness on the PostgreSQL queue; review findings CA5-GPT-001 to 005 dispositioned. Outstanding behind receiving gates G1 and G3 to G13: real clusters, other versions, the in-cluster mode, enrolment, signing, a durable agent gateway, distributed limits and recordings through the adapter ([record](../platform/ca-ms-05/README.md#gates)). Formal security acceptance outstanding; Tier 2 and Tier 3 not authorized. History: Proposed (basis: collector internally verified for one namespace) |
| Release target | CA-REL-1 |
| Outstanding risks | CA-PRISK-002 |

#### <a id="ca-ms-06"></a>CA-MS-06 AWS adapter

| Field | Content |
|---|---|
| Objective | Read-only AWS inventory, health signals and change history for MVP categories; the credential broker |
| Features | CA-FEAT-EVL-008, CA-FEAT-ING-002, CA-FEAT-ING-007, CA-FEAT-ING-008, CA-FEAT-PSEC-002 |
| Dependencies | CA-MS-03, CA-MS-04 |
| Prerequisites | GO; AU4 Labs sandbox AWS accounts created under a separate GO (CA-OD-006); SDK dependency approved (CA-PAD-003) |
| Architecture decisions | CA-PAD-003, 008, 009 |
| Security implications | Cross-account role with external ID; least-privilege template; operation allowlist excludes secret-returning reads; broker-issued credentials only |
| Acceptance criteria | MVP categories at C1 to C3 verified in sandbox accounts; CloudTrail actors; throttling and permission gaps typed; permission tests prove denial of writes and secret reads |
| Verification | Recorded responses; sandbox tests; permission tests |
| Current status | **Update 2026-12-17: AWS Stage 1 Tier 1 synthetic slice integrated on `main` by PR #63 (merge `b9292b3`, [integration record](../platform/ca-ms-06/integration-record.md)); ING-002, ING-007, ING-008 Partially implemented (synthetic scopes); EVL-008, PSEC-002 Proposed. Not complete: sandbox accounts, SDK admission, outbound transport, actors and intervals (protocol 0.3, CA-DEC-010 Proposed) and the Stage 2 and 3 categories are outstanding.** Previously Proposed |
| Release target | CA-REL-1 |
| Outstanding risks | CA-PRISK-001, CA-PRISK-002, CA-PRISK-012, CA-PRISK-023 |

#### <a id="ca-ms-07"></a>CA-MS-07 Azure adapter

| Field | Content |
|---|---|
| Objective | Read-only Azure inventory, health signals and change history for MVP categories |
| Features | CA-FEAT-ING-009, CA-FEAT-ING-010 |
| Dependencies | CA-MS-03, CA-MS-04, CA-MS-06 |
| Prerequisites | GO; sandbox subscriptions under a separate GO (CA-OD-006); CA-OD-001 confirmed |
| Architecture decisions | CA-PAD-008, 009 |
| Security implications | Federated credentials; custom read role; no Key Vault secret reads; list-keys style POST actions excluded |
| Acceptance criteria | As CA-MS-06, for Azure (Resource Graph, Resource Health and Activity Log) |
| Verification | As CA-MS-06 |
| Current status | Proposed |
| Release target | CA-REL-1 |
| Outstanding risks | CA-PRISK-001, CA-PRISK-002, CA-PRISK-012, CA-PRISK-023 |

#### <a id="ca-ms-08"></a>CA-MS-08 Unified inventory, dependency graph and history

| Field | Content |
|---|---|
| Objective | The resource model: snapshots, change records, relationship edges, as-of queries, search |
| Features | CA-FEAT-URM-003, CA-FEAT-URM-004, CA-FEAT-URM-005, CA-FEAT-URM-006, CA-FEAT-URM-007 |
| Dependencies | CA-MS-03, CA-MS-05 |
| Prerequisites | GO |
| Architecture decisions | CA-PAD-004, 005, 018 |
| Security implications | Tenant scoping on every new table; graph queries bounded |
| Acceptance criteria | Historical reconstruction correct on fixtures, including deletion, re-creation and coverage gaps; graph latency budget set and met at the reference size; identity links cited, inferred links never used causally |
| Verification | Fixture and property tests; benchmark at reference scale |
| Current status | Proposed |
| Release target | CA-REL-1 |
| Outstanding risks | CA-PRISK-005, CA-PRISK-006 |

#### <a id="ca-ms-28"></a>CA-MS-28 Continuous health monitoring and change alerts

| Field | Content |
|---|---|
| Objective | Make the MVP continuously useful: resource health, availability and stale-data indicators, significant-change alerts and notifications |
| Features | CA-FEAT-MON-001, CA-FEAT-MON-002, CA-FEAT-MON-003, CA-FEAT-MON-004 |
| Dependencies | CA-MS-08, CA-MS-06, CA-MS-07 |
| Prerequisites | GO; health signal catalog reviewed |
| Architecture decisions | CA-PAD-006, 016 |
| Security implications | Alert webhooks are an outbound surface: signed, administrator-approved destinations only |
| Acceptance criteria | Health states derived deterministically from cited provider status evidence; freshness shown per resource and scope; unknown never shown as healthy; change-alert rules versioned, deduplicated and replayable |
| Verification | Fixture tests; sandbox failure injection (stopped instance, failing target, deleted resource, throttled scan) |
| Current status | Proposed |
| Release target | CA-REL-1 |
| Outstanding risks | CA-PRISK-008, CA-PRISK-020 |

#### <a id="ca-ms-09"></a>CA-MS-09 Investigation engine generalization

| Field | Content |
|---|---|
| Objective | Change-induced incident RCA across Kubernetes, AWS and Azure |
| Features | CA-FEAT-EVL-007, CA-FEAT-INV-001, CA-FEAT-INV-002, CA-FEAT-INV-003, CA-FEAT-INV-004, CA-FEAT-INV-005, CA-FEAT-INV-006, CA-FEAT-INV-008 |
| Dependencies | CA-MS-08, CA-MS-06, CA-MS-07 |
| Prerequisites | GO; mechanism specifications reviewed |
| Architecture decisions | CA-PAD-010 (no AI in the MVP), CA-PAD-016 |
| Security implications | Alert intake is a new inbound surface: authenticated and size-bounded |
| Acceptance criteria | New catalog and rule profiles, older profiles byte-identical; each new mechanism with positive, negative, gap and timing scenario families passing at V4; zero false causes in the development set; deterministic replay |
| Verification | V1 to V4 (VALIDATION-STRATEGY) |
| Current status | Proposed (basis: engine internally verified for 2 mechanisms) |
| Release target | CA-REL-1 |
| Outstanding risks | CA-PRISK-008, CA-RISK-001, CA-RISK-004 |

#### <a id="ca-ms-29"></a>CA-MS-29 Incident lifecycle and deterministic recommendations

| Field | Content |
|---|---|
| Objective | Basic incident lifecycle and rule-based, evidence-backed corrective and preventive recommendations |
| Features | CA-FEAT-INV-010, CA-FEAT-REC-001, CA-FEAT-REC-002, CA-FEAT-REC-004 |
| Dependencies | CA-MS-09, CA-MS-28 |
| Prerequisites | GO; recommendation rule catalog reviewed |
| Architecture decisions | CA-PAD-016 |
| Security implications | Recommendations never execute; no write credentials anywhere |
| Acceptance criteria | Incident states audited; every recommendation from a versioned rule with cited evidence, blast radius and coverage gaps; recommendations labelled deterministic, distinct from AI, predictive and autonomous outputs |
| Verification | Fixture tests per rule; sandbox incident scenarios |
| Current status | Proposed |
| Release target | CA-REL-1 |
| Outstanding risks | CA-PRISK-008 |

#### <a id="ca-ms-10"></a>CA-MS-10 Reporting v1 (on-demand)

| Field | Content |
|---|---|
| Objective | On-demand incident RCA reports in HTML, PDF, Markdown and JSON, and change-impact and health reports, from the signed canonical report document, with a signed export manifest |
| Features | CA-FEAT-RPT-001, CA-FEAT-RPT-002, CA-FEAT-RPT-003, CA-FEAT-RPT-005, CA-FEAT-RPT-007, CA-FEAT-RPT-012, CA-FEAT-RPT-013, CA-FEAT-PSEC-007 |
| Dependencies | CA-MS-09, CA-MS-28, CA-MS-29 |
| Prerequisites | GO; renderer dependency approved (CA-PAD-012) |
| Architecture decisions | CA-PAD-012 |
| Security implications | Renderer sandbox with no network and no credentials; inert HTML; signing keys in a KMS |
| Acceptance criteria | Byte-identical re-render for text formats; every statement cited; abstentions and gaps mandatory; manifest and signatures verify offline; PDF rendered with network disabled; footprint measured for self-hosting |
| Verification | Golden-file tests; injection fixtures; offline verification test; network-denied render test |
| Current status | Proposed |
| Release target | CA-REL-1 |
| Outstanding risks | CA-PRISK-008 |

#### <a id="ca-ms-11"></a>CA-MS-11 Product API, UI and health dashboard v1

| Field | Content |
|---|---|
| Objective | Authenticated, read-only API and UI beyond loopback for inventory, graph, health, alerts, incidents, investigations and reports; single-node installer |
| Features | CA-FEAT-URM-008, CA-FEAT-MON-005, CA-FEAT-ENT-001, CA-FEAT-ENT-002, CA-FEAT-ENT-011 |
| Dependencies | CA-MS-08, CA-MS-10, CA-MS-28, CA-MS-29 |
| Prerequisites | GO |
| Architecture decisions | CA-PAD-015 (tokens now, OIDC in CA-REL-3) |
| Security implications | Leaving loopback is a boundary change: TLS, rate limits, token scopes; existing CSP and Trusted Types kept |
| Acceptance criteria | Existing API routes preserved; hardening tests extended; UI accessibility checks; installer verified on a clean VM |
| Verification | API and browser test suites |
| Current status | Proposed (basis: loopback API and dashboard internally verified) |
| Release target | CA-REL-1 |
| Outstanding risks | CA-PRISK-003 |

### CA-REL-2 Private alpha

#### <a id="ca-ms-12"></a>CA-MS-12 Design-partner deployment

| Field | Content |
|---|---|
| Objective | Single-tenant deployments (self-hosted or AU4 Labs dedicated) for design partners on non-production environments |
| Features | CA-FEAT-RPT-006, CA-FEAT-RPT-014, CA-FEAT-RPT-015, CA-FEAT-ENT-011, CA-FEAT-ENT-015, CA-FEAT-ENT-018, CA-FEAT-ENT-019, CA-FEAT-COM-006, CA-FEAT-PSEC-004 |
| Dependencies | CA-MS-05, CA-MS-06, CA-MS-07, CA-MS-08, CA-MS-09, CA-MS-10, CA-MS-11, CA-MS-28, CA-MS-29 |
| Prerequisites | GO; CA-P2-001/D2 decided; data handling agreement; legal review; security reviewer |
| Architecture decisions | CA-PAD-014 |
| Security implications | First external access and first customer data: CA-PRQ-ENT-002 minimum access control (individual accounts, MFA for every interactive account, deny-by-default roles); retention, revocation and deletion live; incident response runbook; disclosure policy published |
| Acceptance criteria | Install, upgrade, backup and restore tested; every CA-PRQ-ENT-002 minimum access control verified before any external user is given access; external penetration test, covering authentication and authorization, with no open Critical or High findings; partner agreements signed |
| Verification | Runbook drills; penetration test report |
| Current status | Proposed |
| Release target | CA-REL-2 |
| Outstanding risks | CA-PRISK-001, CA-PRISK-013 |

#### <a id="ca-ms-13"></a>CA-MS-13 Alpha validation and calibration

| Field | Content |
|---|---|
| Objective | Learn whether conclusions, health states and recommendations match partners' own reviews; measure abstention usefulness |
| Features | CA-FEAT-EVL-009, CA-FEAT-INV-008 |
| Dependencies | CA-MS-12 |
| Prerequisites | Partner consent for shadow-mode comparison |
| Architecture decisions | — |
| Security implications | Customer data used only as agreed |
| Acceptance criteria | Shadow-mode results with denominators; wrong conclusions tracked as defects; decision record for pilot scope |
| Verification | V6 (VALIDATION-STRATEGY) |
| Current status | Proposed |
| Release target | CA-REL-2 |
| Outstanding risks | CA-PRISK-008, CA-RISK-008 |

### CA-REL-3 Paid pilot

#### <a id="ca-ms-32"></a>CA-MS-32 Single-tenant identity and access

| Field | Content |
|---|---|
| Objective | OIDC SSO, built-in roles with scopes, and MFA enforced by identity-provider policy or by the product (CA-PRQ-ENT-012), for single-tenant and dedicated deployments; local accounts reduced to break-glass |
| Features | CA-FEAT-ENT-003, CA-FEAT-ENT-004 |
| Dependencies | CA-MS-11 |
| Prerequisites | GO |
| Architecture decisions | CA-PAD-015 |
| Security implications | Separation of duties; session-bound scopes; MFA |
| Acceptance criteria | OIDC with at least two identity providers; role and scope enforcement tests on every route; no privilege escalation in negative tests |
| Verification | Authorization test matrix |
| Current status | Proposed |
| Release target | CA-REL-3 |
| Outstanding risks | CA-PRISK-003 |

#### <a id="ca-ms-30"></a>CA-MS-30 Paid pilot programme

| Field | Content |
|---|---|
| Objective | Time-limited paid pilots with agreed success criteria in single-tenant or dedicated deployments |
| Features | CA-FEAT-COM-007 |
| Dependencies | CA-MS-13, CA-MS-32 |
| Prerequisites | Charter product-validation gate; pilot agreement template with data handling terms; CA-OD-002 licensing direction confirmed by legal review |
| Architecture decisions | CA-PAD-014, 019 |
| Security implications | Pilot data handling, retention and deletion per agreement |
| Acceptance criteria | Signed pilot agreements; success criteria recorded before start; pilot outcomes recorded with denominators |
| Verification | Pilot records; owner review |
| Current status | Proposed |
| Release target | CA-REL-3 |
| Outstanding risks | CA-PRISK-013, CA-PRISK-018 |

### CA-REL-4 Minimum commercial release (Commercial V1)

#### <a id="ca-ms-33"></a>CA-MS-33 Independent evaluation of the commercial mechanism catalog

| Field | Content |
|---|---|
| Objective | Independent evaluation (V5) of the mechanism catalog shipped in CA-REL-4, under an approved protocol |
| Features | CA-FEAT-EVL-011 |
| Dependencies | CA-MS-02, CA-MS-09 |
| Prerequisites | Independent roles, custody and provisioning as established in CA-MS-02; protocol for the new catalog approved; separate GO |
| Architecture decisions | None new; protocol to be approved |
| Security implications | Protocol security blockers apply |
| Acceptance criteria | Approved protocol met; published summary with denominators and failure cases |
| Verification | V5 |
| Current status | Blocked (same prerequisites as CA-MS-02) |
| Release target | CA-REL-4 |
| Outstanding risks | CA-PRISK-007 |

#### <a id="ca-ms-19"></a>CA-MS-19 Commercial hardening (single-tenant and dedicated)

| Field | Content |
|---|---|
| Objective | Meet the production-readiness and commercial-readiness gates for single-tenant self-hosted and AU4 Labs dedicated deployments |
| Features | CA-FEAT-EVL-010, CA-FEAT-ENT-015, CA-FEAT-COM-001, CA-FEAT-COM-002, CA-FEAT-COM-004, CA-FEAT-COM-005, CA-FEAT-PSEC-006 |
| Dependencies | CA-MS-30, CA-MS-33 |
| Prerequisites | GO |
| Architecture decisions | CA-PAD-014, 020 |
| Security implications | SOC 2 Type I readiness; DR; key rotation; support access with audit |
| Acceptance criteria | SLOs measured against targets; DR test passed; licence enforcement fails safe; meter records reproducible; claim-policy review of all product text; CA-MS-33 complete |
| Verification | Readiness review; DR drill; evaluation record |
| Current status | Proposed |
| Release target | CA-REL-4 |
| Outstanding risks | CA-PRISK-008, CA-PRISK-013 |

### CA-REL-5 Optional commercial capabilities

#### <a id="ca-ms-14"></a>CA-MS-14 GCP and observability adapters

| Field | Content |
|---|---|
| Objective | Read-only GCP inventory and change history; observability query adapters (metrics and logs as evidence) |
| Features | CA-FEAT-ING-011, CA-FEAT-ING-012, CA-FEAT-ING-013 |
| Dependencies | CA-MS-06, CA-MS-08 |
| Prerequisites | GO; sandbox projects under a separate GO |
| Architecture decisions | CA-PAD-008, 009, 017 |
| Security implications | Workload Identity Federation; custom role; no Secret Manager access; bounded allowlisted queries |
| Acceptance criteria | As CA-MS-06, for GCP; query adapters bounded with typed gaps |
| Verification | As CA-MS-06 |
| Current status | Proposed |
| Release target | CA-REL-5 |
| Outstanding risks | CA-PRISK-012, CA-PRISK-023 |

#### <a id="ca-ms-15"></a>CA-MS-15 Security posture

| Field | Content |
|---|---|
| Objective | Deterministic misconfiguration findings with evidence; provider findings ingestion; benchmark packs |
| Features | CA-FEAT-RPT-008, CA-FEAT-SPM-001, CA-FEAT-SPM-002, CA-FEAT-SPM-003, CA-FEAT-SPM-004, CA-FEAT-SPM-005 |
| Dependencies | CA-MS-08, CA-MS-10 |
| Prerequisites | GO; controls catalog reviewed; benchmark licensing (CA-OQ-008) |
| Architecture decisions | CA-PAD-016 |
| Security implications | Findings map weaknesses: strict RBAC on findings and reports |
| Acceptance criteria | Each rule with pass, fail and not-evaluated fixtures; never pass on unreadable fields |
| Verification | Fixtures; sandbox misconfiguration scenarios |
| Current status | Proposed |
| Release target | CA-REL-5 |
| Outstanding risks | CA-PRISK-008 |

#### <a id="ca-ms-16"></a>CA-MS-16 FinOps

| Field | Content |
|---|---|
| Objective | Cost ingestion, attribution, waste detection, rightsizing, commitments, cost anomalies, change attribution, Kubernetes allocation, showback, chargeback and budgets |
| Features | CA-FEAT-ING-014, CA-FEAT-RPT-008, CA-FEAT-FIN-001, CA-FEAT-FIN-002, CA-FEAT-FIN-003, CA-FEAT-FIN-004, CA-FEAT-FIN-005, CA-FEAT-FIN-006, CA-FEAT-FIN-007, CA-FEAT-FIN-008 |
| Dependencies | CA-MS-08, CA-MS-10 |
| Prerequisites | GO; access to sandbox billing exports; requirement gaps FIN-007 (allocation method and tolerance) and FIN-008 (budgets, budget alerts, chargeback) resolved by approved requirements ([TRACEABILITY §4](TRACEABILITY.md#requirement-gaps)) |
| Architecture decisions | CA-PAD-005 |
| Security implications | Financial data classification; RBAC for cost views |
| Acceptance criteria | Normalized totals reconcile with provider exports within a stated tolerance; unallocated cost shown with reasons; estimates labelled |
| Verification | Fixture exports; sandbox billing |
| Current status | Proposed |
| Release target | CA-REL-5 |
| Outstanding risks | CA-PRISK-014 |

#### <a id="ca-ms-17"></a>CA-MS-17 AI-assisted investigation

| Field | Content |
|---|---|
| Objective | Model gateway, validators, local synthesis, hypothesis proposals, validated narratives |
| Features | CA-FEAT-AI-001, CA-FEAT-AI-002, CA-FEAT-AI-003, CA-FEAT-AI-004, CA-FEAT-AI-005, CA-FEAT-AI-008 |
| Dependencies | CA-MS-09, CA-MS-10 |
| Prerequisites | GO; CA-P2-008 approvals (local model licence and artifact); any external route needs its own CA-DEC-004 approval and tenant opt-in (CA-OD-004) |
| Architecture decisions | CA-PAD-010, 018 |
| Security implications | Prompt injection; egress; model supply chain; AI holds no credentials |
| Acceptance criteria | Adversarial corpora pass (zero injection success, zero displayed unsupported claims); AI never changes a status in tests designed to induce it |
| Verification | VALIDATION-STRATEGY §5 |
| Current status | Proposed (synthesis Planned as CA-P2-008; hard-disabled today) |
| Release target | CA-REL-5 |
| Outstanding risks | CA-PRISK-015, CA-RISK-001, CA-RISK-002 |

#### <a id="ca-ms-18"></a>CA-MS-18 Multi-tenant hybrid SaaS

| Field | Content |
|---|---|
| Objective | Pooled multi-tenancy with isolation across every layer, organization administration, edge collector, billing integration |
| Features | CA-FEAT-ING-015, CA-FEAT-ENT-005, CA-FEAT-ENT-006, CA-FEAT-COM-003, CA-FEAT-PSEC-003 |
| Dependencies | CA-MS-03, CA-MS-32, CA-MS-19 |
| Prerequisites | GO; hosting decision (CA-PAD-020); residency regions (CA-OQ-004); requirement gap COM-003 resolved by approved billing-provider and invoicing requirements after CA-OQ-003 is answered ([TRACEABILITY §4](TRACEABILITY.md#requirement-gaps)) |
| Architecture decisions | CA-PAD-013, 014, 020 |
| Security implications | Cross-tenant leakage is critical; isolation must cover database, queues, caches, object storage, reports, logs and integrations |
| Acceptance criteria | Isolation test suite covering every layer in CI; external multi-tenant penetration test with no open Critical or High findings |
| Verification | Isolation tests; penetration test |
| Current status | Proposed |
| Release target | CA-REL-5 |
| Outstanding risks | CA-PRISK-003 |

#### <a id="ca-ms-20"></a>CA-MS-20 Scheduled reports, branding, external delivery and integrations

| Field | Content |
|---|---|
| Objective | Scheduled reports, distribution, branding, outbound integrations |
| Features | CA-FEAT-RPT-004, CA-FEAT-RPT-010, CA-FEAT-RPT-011, CA-FEAT-ENT-013, CA-FEAT-ENT-014 |
| Dependencies | CA-MS-10, CA-MS-32 |
| Prerequisites | GO |
| Architecture decisions | CA-PAD-012 |
| Security implications | External destinations are PTB-9 crossings: administrator-approved |
| Acceptance criteria | Scheduled delivery with access control at read time; integrations signed and retried; branding cannot remove mandatory blocks |
| Verification | Integration tests with sandbox endpoints |
| Current status | Proposed |
| Release target | CA-REL-5 |
| Outstanding risks | CA-PRISK-013 |

#### <a id="ca-ms-31"></a>CA-MS-31 Typed remediation plans, export only

| Field | Content |
|---|---|
| Objective | Action catalog, typed plans, previews and blast radius, exported as IaC pull requests, runbooks or tickets; no product write path |
| Features | CA-FEAT-REM-001, CA-FEAT-REM-002, CA-FEAT-REM-003 |
| Dependencies | CA-MS-29, CA-MS-08 |
| Prerequisites | GO |
| Architecture decisions | CA-PAD-011 |
| Security implications | No write credentials anywhere; exported plans signed |
| Acceptance criteria | Plans contain only catalog actions with resolved parameters, preconditions and rollback notes; export targets verified |
| Verification | Fixture tests; sandbox dry runs |
| Current status | Proposed |
| Release target | CA-REL-5 |
| Outstanding risks | CA-PRISK-016 |

### CA-REL-6 Enterprise capability track

#### <a id="ca-ms-21"></a>CA-MS-21 Enterprise identity, tenancy and deployment

| Field | Content |
|---|---|
| Objective | SAML, SCIM, custom roles, residency, customer-managed keys, HA self-hosted, silo, Terraform provider |
| Features | CA-FEAT-ENT-007, CA-FEAT-ENT-008, CA-FEAT-ENT-009, CA-FEAT-ENT-010, CA-FEAT-ENT-012, CA-FEAT-ENT-016, CA-FEAT-ENT-017 |
| Dependencies | CA-MS-18, CA-MS-19, CA-MS-32 |
| Prerequisites | GO |
| Architecture decisions | CA-PAD-013, 015, 016, 020 |
| Security implications | Customer-managed keys; offline installs; air-gapped updates |
| Acceptance criteria | Enterprise deployment guide verified; residency enforcement tests |
| Verification | Deployment tests in several topologies |
| Current status | Proposed |
| Release target | CA-REL-6 |
| Outstanding risks | CA-PRISK-013 |

#### <a id="ca-ms-22"></a>CA-MS-22 Compliance and governance

| Field | Content |
|---|---|
| Objective | Framework mappings, sealed assessments, organization-level governance |
| Features | CA-FEAT-RPT-009, CA-FEAT-GOV-001, CA-FEAT-GOV-002, CA-FEAT-GOV-003, CA-FEAT-GOV-004 |
| Dependencies | CA-MS-15 |
| Prerequisites | GO; framework content licences (CA-OQ-008) |
| Architecture decisions | CA-PAD-016 |
| Security implications | Assessment integrity (sealed, signed) |
| Acceptance criteria | Assessments reproducible from evidence; not-evaluated controls visible; no compliance claims |
| Verification | Fixture assessments; auditor review of export format |
| Current status | Proposed |
| Release target | CA-REL-6 |
| Outstanding risks | CA-PRISK-008 |

#### <a id="ca-ms-23"></a>CA-MS-23 Additional providers

| Field | Content |
|---|---|
| Objective | Oracle Cloud, private cloud (vSphere, OpenStack), on-premises agents, third-party adapter SDK |
| Features | CA-FEAT-ING-016, CA-FEAT-ING-017, CA-FEAT-ING-018, CA-FEAT-ING-020 |
| Dependencies | CA-MS-05, CA-MS-06 |
| Prerequisites | GO per provider; demand evidence |
| Architecture decisions | CA-PAD-008 |
| Security implications | Host agents: signed, outbound-only, minimal privilege |
| Acceptance criteria | Coverage cells verified per VALIDATION-STRATEGY §6 |
| Verification | As CA-MS-06 |
| Current status | Proposed |
| Release target | CA-REL-6 |
| Outstanding risks | CA-PRISK-012 |

### CA-REL-7 Advanced intelligence track

#### <a id="ca-ms-24"></a>CA-MS-24 Anomaly detection and prediction

| Field | Content |
|---|---|
| Objective | Anomaly signals, change-risk scoring, forecasting, drift detection |
| Features | CA-FEAT-RPT-009, CA-FEAT-PRD-001, CA-FEAT-PRD-002, CA-FEAT-PRD-003, CA-FEAT-PRD-004, CA-FEAT-PRD-005, CA-FEAT-FIN-009 |
| Dependencies | CA-MS-08, CA-MS-14, CA-MS-16 |
| Prerequisites | GO; tenant data-use terms (CA-OD-003) |
| Architecture decisions | CA-PAD-017 |
| Security implications | Training data governance; no customer data for training by default |
| Acceptance criteria | Backtests and calibration per model; predictions labelled; never used as causes |
| Verification | Backtests on held-out history |
| Current status | Proposed |
| Release target | CA-REL-7 |
| Outstanding risks | CA-PRISK-015 |

#### <a id="ca-ms-25"></a>CA-MS-25 Cross-cloud causal reasoning v2 and AI recommendations

| Field | Content |
|---|---|
| Objective | Cross-provider causal chains; AI-generated recommendation proposals; reliability, performance and availability recommendations; attack paths; calibrated confidence |
| Features | CA-FEAT-INV-007, CA-FEAT-INV-009, CA-FEAT-REC-003, CA-FEAT-REC-005, CA-FEAT-AI-006, CA-FEAT-AI-007, CA-FEAT-SPM-006 |
| Dependencies | CA-MS-09, CA-MS-15, CA-MS-17, CA-MS-19, CA-MS-24, CA-MS-29 |
| Prerequisites | GO; V5 evaluation capacity |
| Architecture decisions | CA-PAD-010 |
| Security implications | External AI routes only with approvals and tenant opt-in |
| Acceptance criteria | Cross-provider mechanisms evaluated at V5; AI-generated recommendations validated and labelled; calibration shown only where measured |
| Verification | V5 |
| Current status | Proposed |
| Release target | CA-REL-7 |
| Outstanding risks | CA-PRISK-008, CA-PRISK-015 |

### CA-REL-8 Governed remediation and autonomy track

#### <a id="ca-ms-26"></a>CA-MS-26 Human-approved remediation execution

| Field | Content |
|---|---|
| Objective | Execute approved typed plans through the separate remediation plane |
| Features | CA-FEAT-REM-004, CA-FEAT-REM-005, CA-FEAT-REM-006, CA-FEAT-REM-007 |
| Dependencies | CA-MS-31, CA-MS-32, CA-MS-19 |
| Prerequisites | GO; charter amendment approved (CA-PAD-001); remediation security gate |
| Architecture decisions | CA-PAD-011, 007 |
| Security implications | Highest-risk component; emergency stop limits further execution but cannot reverse accepted provider operations |
| Acceptance criteria | Red team of approval and execution with no bypass; rollback and emergency-stop drills; failure-injection tests for every action type |
| Verification | Independent security review |
| Current status | Proposed |
| Release target | CA-REL-8 |
| Outstanding risks | CA-PRISK-016 |

#### <a id="ca-ms-27"></a>CA-MS-27 Policy pre-authorized low-risk autonomy

| Field | Content |
|---|---|
| Objective | Tenant opt-in autonomous execution of low-risk, reversible action types under policy |
| Features | CA-FEAT-REM-008 |
| Dependencies | CA-MS-26 |
| Prerequisites | GO; owner decision on the eligible action list; verified operating record of CA-MS-26 |
| Architecture decisions | CA-PAD-011, 016 |
| Security implications | Policy misuse; runaway automation: rate limits and kill switch required |
| Acceptance criteria | Same pipeline as human-approved; policy version recorded per execution; no irreversible, IAM or security-control actions eligible |
| Verification | Simulation, then limited rollout with monitoring |
| Current status | Proposed |
| Release target | CA-REL-8 |
| Outstanding risks | CA-PRISK-016 |

## 7. Mapping of existing Phase 2 backlog items

| Phase 2 item | Recorded status | Platform milestone |
|---|---|---|
| CA-P2-001 (dependencies, SSDLC) | Partial | CA-MS-01, CA-MS-04 |
| CA-P2-002 to 006 | Implemented (provisional) or partial | Basis for CA-MS-03, 05, 08, 09, 11; gaps (export, purge, audit) in CA-MS-04, 10 |
| CA-P2-007 and 007c | 007a/b done (development set); 007c blocked | CA-MS-02; CA-MS-33 reuses its discipline |
| CA-P2-008 (local synthesis) | Not started | CA-MS-17 |
| CA-P2-009 (comparators) | Not started | CA-MS-02 or CA-MS-13, by owner decision |
| CA-P2-010 (corpus) | Not started | CA-MS-02, CA-MS-09 (EVL-007) |
| CA-P2-011 (benchmark and gate review) | Not started | CA-MS-02 |
| CA-P2-012 (next-scope decision) | Not started | Superseded in purpose by this roadmap's approval, which the owner records explicitly; the item itself is not closed by this package |
| 006e (log evidence dashboard row) | Planned | CA-MS-11 |

## 8. Explicitly not authorized by this roadmap

- Any implementation, issue creation in bulk, provider implementation, or cloud or AI activation.
- K1 to K4, independent evaluation, or any change to D12, T1 to T7, S1 to S2, CA-DEC-006, the product kit, candidate `7796c08` and its manifest, or PR #14.
- Retrospective integration PRs, which need separate owner authorization (CA-MS-00).
- Any change to repository visibility or licence files.

## <a id="revision-2-changes"></a>9. Revision 2 changes

Revision 1 was PR #54 at `1dcaa93`. Milestone and feature IDs from revision 1 are kept; release IDs from CA-REL-3 onwards are renamed as below. New milestones: CA-MS-28 to CA-MS-33.

| Revision 1 | Revision 2 | Change |
|---|---|---|
| CA-REL-0 Engineering foundation | CA-REL-0 Engineering foundation | Unchanged |
| CA-REL-1 Initial multi-cloud MVP | CA-REL-1 Internal engineering MVP | Adds continuous health monitoring, change alerts, incident lifecycle, deterministic recommendations and the health dashboard |
| CA-REL-2 Private alpha | CA-REL-2 Private alpha | Adds report redaction versions, retention, revocation and deletion |
| CA-REL-3 Private beta | CA-REL-3 Paid pilot | Now single-tenant paid pilots with SSO and RBAC. GCP, posture, FinOps, AI and multi-tenant SaaS moved to CA-REL-5 |
| CA-REL-4 Commercial V1 | CA-REL-4 Minimum commercial release | Single-tenant or dedicated; Kubernetes, AWS, Azure; adds the independent evaluation milestone CA-MS-33. FinOps, posture benchmarks and export-only remediation moved to CA-REL-5 |
| (none) | CA-REL-5 Optional commercial capabilities | New track |
| CA-REL-5 Enterprise capabilities | CA-REL-6 Enterprise capability track | Renumbered |
| CA-REL-6 Advanced intelligence | CA-REL-7 Advanced intelligence track | Renumbered; adds AI-generated recommendations |
| CA-REL-7 Governed remediation and autonomy | CA-REL-8 Governed remediation and autonomy track | Renumbered |

| Milestone | Revision 1 release | Revision 2 release | Reason |
|---|---|---|---|
| CA-MS-14 GCP and observability adapters | CA-REL-3 | CA-REL-5 | GCP is not a blocker for the first commercial release (CA-OD-001) |
| CA-MS-15 Security posture | CA-REL-3 | CA-REL-5 | Optional capability |
| CA-MS-16 FinOps | CA-REL-3 | CA-REL-5 | Optional capability; absorbs FIN-004 to 006 from revision 1's CA-MS-19 |
| CA-MS-17 AI-assisted investigation | CA-REL-3 | CA-REL-5 | Optional capability |
| CA-MS-18 Multi-tenant hybrid SaaS | CA-REL-3 | CA-REL-5 | Not required for the first commercial release; OIDC and RBAC moved to new CA-MS-32 |
| CA-MS-19 Commercial hardening | CA-REL-4 | CA-REL-4 | Now single-tenant and dedicated; remediation features moved to new CA-MS-31; FinOps and posture features moved to CA-MS-15 and 16 |
| CA-MS-20 Scheduled reports and integrations | CA-REL-4 | CA-REL-5 | Optional capability; recommendations moved to new CA-MS-29 (CA-REL-1) |
| CA-MS-21 to 23 | CA-REL-5 | CA-REL-6 | Renumbered track |
| CA-MS-24, 25 | CA-REL-6 | CA-REL-7 | Renumbered track |
| CA-MS-26, 27 | CA-REL-7 | CA-REL-8 | Renumbered track |

| New milestone | Release | Why |
|---|---|---|
| CA-MS-28 Continuous health monitoring and change alerts | CA-REL-1 | The MVP must be continuously useful, not only on-demand RCA |
| CA-MS-29 Incident lifecycle and deterministic recommendations | CA-REL-1 | Brings basic incidents and evidence-backed recommendations into the MVP |
| CA-MS-30 Paid pilot programme | CA-REL-3 | Makes the paid pilot an explicit stage |
| CA-MS-31 Typed remediation plans, export only | CA-REL-5 | Separates export-only plans from commercial hardening |
| CA-MS-32 Single-tenant identity and access | CA-REL-3 | OIDC and RBAC are needed for pilots and V1 without multi-tenancy |
| CA-MS-33 Independent evaluation of the commercial mechanism catalog | CA-REL-4 | Makes the V5 obligation for CA-REL-4 an explicit, tracked milestone |
