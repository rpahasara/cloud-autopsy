# Cloud Autopsy

> **Status (2026-12-09):** synthetic-only development foundation for a single Kubernetes namespace. Nothing here is production-ready, independently evaluated or approved: no requirement, architecture decision (CA-DEC-001…008), risk, security control or gate (D, I or E) is signed off. The product direction beyond this foundation is a **proposed** plan in [`docs/product`](docs/product/README.md), not an implementation.

Cloud Autopsy is an AU4 Labs commercial product concept for deterministic, evidence-first incident reconstruction. It is initially evaluated against Kubernetes incidents.

The product direction is read-only by default. Cloud Autopsy first assembles and time-aligns evidence that is linked to its provenance. Constrained AI may then be used only to explain which hypotheses the evidence supports, contradicts or leaves unresolved. No AI component is implemented.

This repository is currently owned by the personal GitHub account `rpahasara` and is intended to transfer to the AU4 Labs organization later. It contains planning and SSDLC artifacts, plus the synthetic-only implementation described below.

## For developers: start here

- **Product plan:** [docs/product/README.md](docs/product/README.md) is the starting point, and [MASTER-ROADMAP.md](docs/product/MASTER-ROADMAP.md) sets the milestone order. Every implementation PR names its milestone, feature IDs, requirements, verification evidence and limitations ([documentation lifecycle](docs/product/README.md#documentation-lifecycle)).
- **What exists today, capability by capability:** [CURRENT-STATE.md](docs/product/CURRENT-STATE.md).
- **Tests:** `make test`, `make contracts-test`, `make supply-chain`; the database-backed tests use the hash-locked interpreter in [db/README.md](db/README.md).
- No implementation starts without a GO for a specific milestone.

## What is implemented (synthetic only, pre-gate)

The implementation was built under the product owner's [pre-gate development authorization](docs/phase2/ca-p2-003/ca-p2-003b-1.md), which is synthetic-only. It is not a gate approval.

### Internally verified

Implemented on `main` and exercised end to end by developer-authored CI (real PostgreSQL, disposable `kind` clusters) or by the archived development-set evaluations. "Internally verified" never means independently evaluated, accurate in general, secure or production-ready.

| Area | Where | Record |
|---|---|---|
| Versioned evidence contracts: canonical JSON, time intervals, evidence identity, run plan, acquisition batches, frozen input | `src/cloud_autopsy/contracts/` | [CA-P2-002a–e](docs/phase2/ca-p2-002/ca-p2-002a.md), [D13](docs/phase2/ca-p2-007/ca-p2-007c-protocol.md#d13) |
| PostgreSQL evidence store: append-only schema, ten least-privilege roles, idempotent ingest, two-phase seal, run lifecycle and recovery, verify-on-read results (disposable, loopback-only container) | `src/cloud_autopsy/db/` | [CA-P2-003](docs/phase2/ca-p2-003/README.md), [004b](docs/phase2/ca-p2-004/ca-p2-004b.md), [006a](docs/phase2/ca-p2-006/ca-p2-006a.md) |
| Read-only Kubernetes collector for one namespace in a disposable `kind` cluster: allowlisted GET lists, list and watch with consistent-read probes, pod-log templates (no message text), declared projection ConfigMaps by name; namespace-scoped RBAC with negative write and Secret tests | `src/cloud_autopsy/collector/`, `tools/collect_k8s.py`, `deploy/kind/` | [004e](docs/phase2/ca-p2-004/ca-p2-004e.md), [004f](docs/phase2/ca-p2-004/ca-p2-004f.md), [004g](docs/phase2/ca-p2-004/ca-p2-004g.md), [D8](docs/phase2/ca-p2-007/ca-p2-007c-d8-draft.md) |
| Offline conversion of recorded Kubernetes responses, including Events and ConfigMap evidence | `src/cloud_autopsy/app/`, `tools/convert_k8s_recording.py` | [004c](docs/phase2/ca-p2-004/ca-p2-004c.md), [004d](docs/phase2/ca-p2-004/ca-p2-004d.md), [D13](docs/phase2/ca-p2-007/ca-p2-007c-protocol.md#d13) |
| Deterministic investigation engine with two causal mechanisms (`config_limit_reduction`, `rollout_limit_reduction`), hypothesis ledger and typed abstention; byte-identical replay | `src/cloud_autopsy/engine/` | [005a](docs/phase2/ca-p2-005/ca-p2-005a.md)–[005c](docs/phase2/ca-p2-005/ca-p2-005c.md), [D14](docs/phase2/ca-p2-007/ca-p2-007c-protocol.md#d14) |
| Loopback-only read API with per-run grants; local dashboard and Home with strict CSP and Trusted Types | `src/cloud_autopsy/api/` | [006b](docs/phase2/ca-p2-006/ca-p2-006b.md)–[006d](docs/phase2/ca-p2-006/ca-p2-006d.md) |
| Creating investigations from synthetic evidence bundles | `src/cloud_autopsy/app/`, `tools/create_investigation.py` | [004a](docs/phase2/ca-p2-004/ca-p2-004a.md) |
| Development-set evaluations of `rollout_limit_reduction` (developer-authored, not independent) | `tools/eval/`, archive tag `ca/eval-evidence-archive-ca-p2-007-199d5e1` | [007a](docs/phase2/ca-p2-007/ca-p2-007a.md), [007b](docs/phase2/ca-p2-007/ca-p2-007b.md) |
| Product evaluation kit 0.4-product with authenticated custody, and the D12 independent-mode lock (in force) | `tools/product_kit/` | [kit record](docs/phase2/ca-p2-007/ca-p2-007c-kit.md) |

### Implemented, partially

| Area | What exists | What does not |
|---|---|---|
| Supply-chain controls | SHA-pinned actions, image digests, hash-locked driver, CycloneDX SBOM, standard-library import allowlist, secret-pattern scan ([CA-P2-001](docs/phase2/ca-p2-001/README.md)) | License reviews, advisory scanning, build provenance |
| Prometheus and Loki source kinds | Registered in the contracts; used only in synthetic data | No collector |

### Provisional versions

Every contract, profile and catalog is `-provisional` and exact-match versioned: canonical JSON `ca-jcs-profile/0.1`; observation kinds 0.1–0.5; contract profiles 1–5; acquisition batches 0.1–0.3; Kubernetes recordings 0.3–0.8; rule profiles 1–4; mechanism catalogs 0.1 and 0.2; migrations 0001–0010; evaluation kit 0.4-product. None is a stable public interface.

### Unsupported

- collection from any real, shared or existing cluster (collection runs only against disposable `kind` clusters in CI), and Kubernetes resource types beyond pods, deployments, replicasets, events and declared projection ConfigMaps;
- real applications that do not emit the declared log envelope: they always abstain;
- any cloud provider (AWS, Azure, GCP or other), metrics or log platforms;
- AI synthesis (hard-disabled), reporting export (the Reports view is disabled), retention, purge and audit logging;
- user accounts, SSO, RBAC beyond per-run grants, TLS, multi-tenancy, and any network exposure beyond loopback;
- any write path to infrastructure.

### Planned product architecture (proposed, not implemented)

The [product documentation](docs/product/README.md) describes the universal platform direction and the [master roadmap](docs/product/MASTER-ROADMAP.md): releases CA-REL-0 to CA-REL-8, milestones, features and requirements. It is a **proposed** baseline. Its decisions (CA-OD, CA-PAD) are not accepted, and no milestone beyond the one named in its own GO is authorized.

### Independent validation and commercial readiness

- **No independent evaluation has taken place.** The CA-P2-007c independent evaluation is blocked (evaluator roles not appointed, trusted provisioning and S2 specialist acceptance outstanding, D12 lock in force). The CA-P2-007 results are developer-authored development-set evidence only.
- **No security acceptance, gate approval or commercial readiness.** The product's license and distribution model (CA-P2-001/D2) is undecided; there is no disclosure channel ([SECURITY.md](SECURITY.md)), no production deployment and no customer-data authorization.
- The legacy held-out authoring kit (`docs/evaluation/heldout/`, `tools/heldout/`, from PR #14) is prototype tooling and is **not authorized** for CA-P2-007c ([notice](docs/evaluation/heldout/README.md)).

Backlog status: [Phase 2 backlog](docs/reviews/phase1d/phase2-backlog.md#status-2026-12-09).

**Try it locally:**
- **Synthetic preview** (no database; results labelled "not verified"): `python -I tools/dashboard_preview.py`
- **Create from bundles:** `python -I tools/create_investigation.py --offline examples/bundles/*`. Add `--serve` with the hash-locked interpreter to create database-verified runs and open them in the dashboard ([CA-P2-004a](docs/phase2/ca-p2-004/ca-p2-004a.md)).
- **Database-verified demos** (Docker, disposable database): `tools/investigation_demo.py` and `tools/api_demo.py`, run with the hash-locked interpreter described in [db/README.md](db/README.md).

## Phase 1 objective

Demonstrate, with a reproducible evaluation corpus, that a deterministic evidence engine can:
- reconstruct incident timelines;
- detect false-cause traps;
- expose telemetry gaps;
- support calibrated abstention.

Phase 1 targets a portfolio prototype and evidence for a later product-validation decision. It is not a production release.

All quality metrics and performance or capacity budgets are provisional until benchmarked and explicitly approved. The historical 70% target is a hypothesis; stricter review proposals are in CA-DEC-006. Five CA-SCENARIO-001 variants qualify the initial harness; the full gate needs 8–12 scenarios.

## Proposed Phase 1 gates

- Historical, unbenchmarked hypothesis: at least 70% evidence-citation accuracy. The final metric and threshold disposition remains Proposed under CA-DEC-006.
- Correct abstention on designated missing-telemetry scenarios.
- No unsupported destructive action path; collection remains read-only.
- Prompt-injection and approval-bypass scenarios are explicitly tested.
- Gate results are measured and reviewed. This document does not claim they have been achieved.

## Planning index

- [Draft product charter](docs/product-charter.md)
- [Proposed Phase 1 SRS baseline (`0.4.0-draft`)](docs/srs.md)
- [Traceability and Phase 1 backlog](docs/traceability.md)
- [CA-SCENARIO-001](docs/scenarios/CA-SCENARIO-001.md)
- [Independent-review remediation](docs/reviews/phase1-remediation.md)
- [Requirement ownership and reverse mappings](docs/requirement-matrix.md)
- [Full evaluation corpus plan](docs/scenarios/corpus-plan.md)
- [Evidence lifecycle and replay](docs/evidence-lifecycle.md)
- [Phase 1 setup audit](docs/reviews/phase1-setup-audit.md)
- [Architecture context](docs/architecture/context.md)
- [ADR register and template](docs/architecture/adr/README.md)
- [STRIDE threat model](docs/security/threat-model.md)
- [Risk register](docs/security/risk-register.md)
- [Security practices](SECURITY.md)

## Governance

All artifacts are drafts until a named authorized reviewer records approval. Issue closure, pull-request merge, integration into `main` or repository transfer does not constitute product, security, legal or architecture sign-off.

The [integration record](docs/phase2/integration.md) describes how the draft PR chain is consolidated into `main`. It is a solo product-owner decision, not a specialist approval or a gate.

## Phase 1C architecture proposal

[System architecture and security design](docs/architecture/phase1c/README.md) adds:
- reviewable diagrams and data models;
- collector and RBAC design;
- the deterministic engine and the AI boundary;
- API contracts and threat coverage;
- a proposed sign-off checklist.

It is a draft design, not an approved baseline. The implemented Phase 2 collection paths differ from it (pod logs through the Kubernetes API rather than Loki; declared ConfigMaps by list and watch as well as get); the differences are recorded in a [dated addendum](docs/architecture/phase1c/collection.md#as-implemented-2026-12-09) without amending or accepting any ADR.

## Phase 1D final design review

[Approval and implementation-readiness package](docs/reviews/phase1d/README.md) provides blockers, eight scoped ADR requests, independent reviewers, source-backed technology research, differentiation, benchmark plans, formal completion gates and a proposed Phase 2 backlog. Readiness for Gate D, I or E remains blocked pending approval. Synthetic-only implementation proceeded under the pre-gate authorization above.

## Phase 2 (pre-gate, synthetic only)

Records, in order:
- [CA-P2-001 dependency, licensing and SSDLC foundation](docs/phase2/ca-p2-001/README.md)
- CA-P2-002a–d contracts:
  - [002a](docs/phase2/ca-p2-002/ca-p2-002a.md)
  - [002b](docs/phase2/ca-p2-002/ca-p2-002b.md)
  - [002c](docs/phase2/ca-p2-002/ca-p2-002c.md)
  - [002d](docs/phase2/ca-p2-002/ca-p2-002d.md)
- [CA-P2-003 PostgreSQL design](docs/phase2/ca-p2-003/README.md) and [003b-1 implementation](docs/phase2/ca-p2-003/ca-p2-003b-1.md)
- CA-P2-004 investigation creation and collection: [004a](docs/phase2/ca-p2-004/ca-p2-004a.md), [004b](docs/phase2/ca-p2-004/ca-p2-004b.md), [004c](docs/phase2/ca-p2-004/ca-p2-004c.md), [004d](docs/phase2/ca-p2-004/ca-p2-004d.md), [004e](docs/phase2/ca-p2-004/ca-p2-004e.md), [004f](docs/phase2/ca-p2-004/ca-p2-004f.md), [004g](docs/phase2/ca-p2-004/ca-p2-004g.md)
- CA-P2-005 engine: [005a end-to-end investigation](docs/phase2/ca-p2-005/ca-p2-005a.md), [005b](docs/phase2/ca-p2-005/ca-p2-005b.md), [005c](docs/phase2/ca-p2-005/ca-p2-005c.md)
- [CA-P2-002e observation kinds 0.4](docs/phase2/ca-p2-002/ca-p2-002e.md) and the [incident milestone plan](docs/phase2/milestone-incident/plan.md)
- CA-P2-006a–d:
  - [006a results](docs/phase2/ca-p2-006/ca-p2-006a.md)
  - [006b API](docs/phase2/ca-p2-006/ca-p2-006b.md)
  - [006c dashboard](docs/phase2/ca-p2-006/ca-p2-006c.md)
  - [006d Home](docs/phase2/ca-p2-006/ca-p2-006d.md)
- CA-P2-007 evaluation: [007a](docs/phase2/ca-p2-007/ca-p2-007a.md), [007b](docs/phase2/ca-p2-007/ca-p2-007b.md), [closeout](docs/phase2/ca-p2-007/ca-p2-007-closeout.md), [007c protocol](docs/phase2/ca-p2-007/ca-p2-007c-protocol.md) (D1–D14), [kit 0.4-product](docs/phase2/ca-p2-007/ca-p2-007c-kit.md), [R2 implementation plan](docs/phase2/ca-p2-007/ca-p2-007c-r2-implementation-plan.md)
- [Integration records](docs/phase2/integration.md), including the [retrospective records for PRs #50–#53](docs/phase2/integration.md#retrospective-50-53)
- [CA-MS-00 record reconciliation](docs/platform/ca-ms-00/README.md) (2026-12-09)

Nothing in these records is approved. Gate D, Gate I, Gate E and all CA-DEC decisions remain open.
