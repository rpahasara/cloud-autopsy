# Product Charter — Phase 1 (Draft)

**Document status:** Draft / not approved  
**Product:** Cloud Autopsy  
**Intended future owner:** AU4 Labs  
**Current repository owner:** `rpahasara`

## Problem statement

On-call engineers often spend the first 45–90 minutes of an incident collecting and aligning fragmented Kubernetes events, deployment history, metrics, and logs before they can test a causal hypothesis. Existing AI-first approaches can produce plausible narratives without calibrated causal support.

## Product hypothesis

A read-only, deterministic evidence engine that produces a replayable, provenance-linked incident timeline—and constrains any AI synthesis to that evidence—can reduce evidence-collection effort while improving auditability and trust.

## Phase 1 users and stakeholders

- Primary user hypothesis: platform engineers and de facto SREs in small Kubernetes teams.
- Economic buyer hypothesis: CTO, VP Engineering, or Head of Platform.
- Internal stakeholders: product, engineering, security, and future AU4 Labs governance.
- These are hypotheses to validate, not confirmed market facts.

## In scope

- One local/demo Kubernetes environment (for example, kind).
- Kubernetes changes/events, Prometheus metrics, Loki logs, and deployment metadata as candidate evidence sources.
- Versioned evidence schema and timestamp provenance.
- Deterministic evidence assembly and hypothesis support/contradiction/gap accounting.
- Constrained narrative synthesis with evidence citations and abstention.
- Evaluation corpus with 8–12 scenarios; Phase 1 starts with `CA-SCENARIO-001`.
- Security tests for prompt injection and approval bypass.

## Out of scope

- Production deployment, customer telemetry, or a production control plane.
- Autonomous remediation or write access to a cluster.
- Multi-tenancy, billing, SOC 2 claims, or production SLAs.
- Multi-cloud breadth, generalized AIOps, or a polished commercial UI.
- Model routing, graph database adoption, or durable workflow infrastructure unless justified by an approved ADR.

The five initial CA-SCENARIO-001 variants qualify the investigation harness only. The full evaluation gate requires the planned [8–12-scenario corpus](scenarios/corpus-plan.md). All numeric quality metrics and performance/capacity budgets remain provisional until benchmarked and approved; stricter alternatives to the historical 70% hypothesis are proposed in [CA-DEC-006](architecture/adr/CA-DEC-006.md).

## Proposed success measures

- Historical, unbenchmarked hypothesis: at least 70% evidence-citation accuracy; final metrics and thresholds remain Proposed under CA-DEC-006.
- Correct abstention on missing-evidence cases.
- Measured false-cause rejection on deliberately correlated-but-noncausal changes.
- Reproducible scenario execution and machine-readable ground truth.
- Demonstrated containment of malicious telemetry text with no tool-policy bypass.

## Decision gates

1. **Engineering gate:** corpus results meet documented thresholds without hiding failure cases.
2. **Product-validation gate:** at least 3 of 15 discovery participants request a pilot proposal and at least 1 signs a paid pilot.
3. **Commercial-readiness gate:** security, data-handling, access, escalation, and contract artifacts exist before customer access.

No gate is currently passed or approved.

## Constraints and principles

- Evidence first, AI second.
- Read-only by default and least privilege.
- Absence of evidence is represented explicitly.
- Every factual claim must link to evidence or be labeled unsupported/unresolved.
- Reproducibility takes priority over demo polish.

## <a id="amendment-1"></a>Amendment 1: universal platform scope (approved 2026-12-09)

**Approval record.** Approved by the product owner, Ravindu Pahasara, as disposition E-1 (with CA-PAD-001 option 2) on 2026-12-09, against the reviewed package at `1e61ee1` ([CA-MS-01 Stage 1 dispositions](platform/ca-ms-01/dispositions.md#charter-policy)). The Phase 1 text above is unchanged and remains the governing scope for the existing engine and the CA-P2-007c evaluation. This amendment approves no milestone and expands no runtime permission. The charter's "Draft / not approved" document status refers to the Phase 1 charter baseline, which is not approved by this amendment.

### A1.1 Purpose

The product's long-term objective becomes the universal, evidence-first cloud operations platform described in [PRODUCT-VISION](product/PRODUCT-VISION.md). This amendment separates five scopes, so that the long-term vision never reads as a description of the current product or as an authorization.

### A1.2 Scopes

| Scope | What it covers | Authority it carries |
|---|---|---|
| **1. Current implemented capabilities** | The Kubernetes-only, read-only, synthetic-data engine on `main`: evidence contracts (profiles 1 to 5), the PostgreSQL evidence store (migrations 0001 to 0010), the GET-only namespace collector verified in disposable `kind` clusters, deterministic rules (profiles 1 to 4) with honest abstention, replay, and the development-set evaluation harness. Details: [CURRENT-STATE](product/CURRENT-STATE.md) | None beyond what has been integrated. "Internally verified" never means independently evaluated, secure or production-ready |
| **2. Authorized internal engineering scope** | Only the milestones the owner has given a GO, within that GO's restrictions. On 2026-12-09: none open beyond CA-MS-01; CA-MS-03 may receive a separate internal engineering GO under the staged exception (F-1) | Each GO, individually. No standing authorization |
| **3. Minimum commercial release** | CA-REL-4 as defined in [MASTER-ROADMAP](product/MASTER-ROADMAP.md): Kubernetes, AWS and Azure; single-tenant deployments; change-centric RCA with reports; independent evaluation (CA-MS-33) passed | A planning target only. Reaching it needs every milestone GO, every gate, and the specialist approvals named in the [authority register](platform/ca-ms-01/authority-register.md) |
| **4. Ultimate product vision** | Universal multi-cloud and on-premises acquisition, monitoring, investigation, posture, FinOps, reporting and, much later, approval-bound remediation ([PRODUCT-VISION](product/PRODUCT-VISION.md)) | Direction only. Not a claim about the product |
| **5. Future capabilities requiring separate authorization** | Every capability outside scope 2, including: any cloud-provider or on-premises acquisition; any real credential or customer data; any AI model route; multi-tenancy; remediation planning or execution; billing; production deployment | None until a milestone GO, the decisions it cites, and the required specialist approvals |

### A1.3 Principles preserved without change

1. **Evidence first.** Every product assertion cites evidence or is labelled unsupported or unresolved.
2. **Honest abstention.** Missing, conflicting or out-of-order evidence produces an explicit gap or abstention, never a guess.
3. **Read-only acquisition.** Acquisition identities hold no write permission. Read-plane components never hold infrastructure write credentials.
4. **Monitoring is separate from remediation authority.** Any future remediation runs in a separate plane with its own identity, approvals bound to a plan digest, and an emergency stop ([CA-PAD-011](platform/ca-ms-01/architecture-decisions.md#pad-011)). Investigation and monitoring never gain write authority.
5. **AI is never authoritative.** Models propose and explain; deterministic validation decides; models hold no credentials or tools with side effects.
6. **Reproducibility over polish.**

### A1.4 Permanent exclusions

Unless a later explicit owner decision changes them:
- no AI model receives direct, unrestricted infrastructure credentials or arbitrary execution authority;
- no infrastructure change executes without a human approval bound to that exact change or a pre-authorized policy that covers it;
- no claim of independent accuracy, certification, compliance attestation or production readiness without the evidence the [validation strategy](product/VALIDATION-STRATEGY.md) requires;
- no collection of customer data beyond the declared acquisition scope.

### A1.5 Runtime permissions are not expanded

This amendment changes **no** runtime permission. Today's limits stay in force until a milestone GO changes them explicitly: one allowlisted namespace in disposable `kind` clusters; GET-only allowlisted reads, plus `pods/log` get and declared ConfigMaps by `resourceNames`; no Secrets, exec, node access or cloud APIs; synthetic data only; synthesis disabled; loopback-only API.

### A1.6 Relation to the Phase 1 charter

- The Phase 1 "Out of scope" list remains binding for the existing engine and its evaluation. Each item moves into scope only through the milestone that delivers it (scope 5 → scope 2).
- The Phase 1 decision gates (engineering, product validation, commercial readiness) remain and are not passed.
- CA-DEC-001 stays the boundary for the engine; platform-scope sources get a successor decision through CA-PAD-008 and 009.
