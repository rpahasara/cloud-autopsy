# Current state at the baseline

**Status: PROPOSED inventory**, verified against the repository at `main` `72dac1142b732a1caf4b5d3033f03aff742fe162` on 2026-12-08.

**Update (2026-12-17, CA-MS-06 AWS Stage 1 integrated).** `main` is `b9292b3`: the CA-MS-06 AWS Stage 1 synthetic slice was integrated on 2026-12-17 by PR #63 (normal merge commit `b9292b3`, parents `6d4b6fa` and `1aba498`, tree `fe2004e…` equal to the approved head) under the owner's controlled-integration GO, Tier 1 internal synthetic engineering only ([integration record](../platform/ca-ms-06/integration-record.md)). CA-FEAT-ING-002, CA-FEAT-ING-007 and CA-FEAT-ING-008 are Partially implemented within synthetic scopes; CA-FEAT-EVL-008 and CA-FEAT-PSEC-002 stay Proposed. No AWS account, sandbox, SDK, network transport or live credential was used, and no AWS coverage cell is sandbox-verified. CA-MS-06 is not complete. G13 stays open and ING-004 stays Partially implemented.

**Update (2026-12-17, G13 follow-up integrated).** `main` is `464624d`: the G13 follow-up was integrated on 2026-12-17 by PR #61 (normal merge commit `464624d`, parents `72193a6` and `53b815c`, tree identical to the approved head; push CI run 49974501708 succeeded) under the owner's controlled-integration GO, Tier 1 synthetic only ([G13 record §15](../platform/ca-ms-05/g13-shared-acquisition.md#g13-integration)). Feature classifications are unchanged. G13 stays open (G13-F7, the Option C replay implementation and the R-A to R-F review are outstanding); ING-004 stays Partially implemented; CA-DEC-009 stays Proposed. The 2026-12-15 update below describes the state before this merge.

**Update (2026-12-15, CA-MS-05 integrated; G13 follow-up on a draft PR).** `main` is `72193a6`: CA-MS-05 was integrated on 2026-12-15 by PR #60 (normal merge commit `72193a6`, parents `0f877e6` and `00223ca`, tree identical to the approved head; push CI run 49466761589 succeeded) under the owner's controlled-integration GO, Tier 1 synthetic only ([integration record](../platform/ca-ms-05/README.md#integration)). Feature classifications are unchanged: ING-004 and ING-006 Partially implemented, ING-005 and ING-019 Internally verified within their approved scopes. Formal security acceptance is outstanding; Tier 2 and Tier 3 are not authorized. The dedicated G13 follow-up (a separate draft PR, not integrated) gives the collector and the adapter one shared implementation of the parity-equal acquisition rules; recordings through the adapter remain blocked, so G13 stays open ([G13 record](../platform/ca-ms-05/g13-shared-acquisition.md)). The 2026-12-14 update below describes the state before this merge.

**Update (2026-12-14, CA-MS-04 integrated; CA-MS-05 on a draft PR).** `main` is `0f877e6`: CA-MS-04 was integrated on 2026-12-13 by PR #59 (normal merge commit `0f877e6`, parents `b1c6d64` and `321d124`; tags `ca/pr-59-321d124` and `ca/main-before-integration-b1c6d64`; push run 49124447462: offline-checks, db-integration with 233 PostgreSQL tests and advisory-evidence passed; the six PR-only jobs were skipped on push and are not counted as passed), and its Tier 1 internal engineering is completed under the six owner dispositions of 2026-12-13; formal security acceptance, Tier 2 and Tier 3 remain outstanding ([CA-MS-04 record §20](../platform/ca-ms-04/implementation-record.md#integration)). CA-MS-05 work (Kubernetes adapter, agent, scheduler) exists only on draft PR #60 and changes no row below until it is integrated ([CA-MS-05 record](../platform/ca-ms-05/README.md)). The focused-corrections GO of 2026-12-14 added the owner-approved, non-required `k8s-adapter-kind` CI job on that PR (disposable kind v1.37.0 only) and classified CA-FEAT-PSEC-001 and CA-FEAT-PSEC-005 as Partially implemented (FEATURE-CATALOG status summary).

**Update (2026-12-10, CA-MS-03 integrated).** `main` is now `b71e41c` (PR #57, push run 48493077246). The platform core foundation in [§2.8](#platform-core) is on `main` and was accepted as completed within the F-1 internal engineering scope; its limitations and deferrals are unchanged. CA-MS-04 preparation only (no implementation): [CA-MS-04 record](../platform/ca-ms-04/README.md).

**Update (2026-12-09, CA-MS-00 completed).** `main` is now `aa974a3`. PRs #54 and #55 changed documentation only, so the capability inventory below is unchanged. The ten stale records in §5 were reconciled by dated addenda in PR #55 ([CA-MS-00 record](../platform/ca-ms-00/README.md)); the product owner accepted CA-MS-00 as completed on 2026-12-09.

**Method.** Three read-only reviews were run, one each over governance documents, source code and CI, and Phase 2 records. Their key claims were then spot-checked against the code:
- the synthesis mode;
- the mechanism catalog;
- the D12 lock;
- loopback binding;
- source kinds;
- the disabled Reports view;
- the absence of cloud SDKs;
- PR and issue state;
- repository visibility;
- CI results.

A capability is never classed as implemented on the strength of documentation alone. Status terms are defined in the [README](README.md).

## 1. Summary

Cloud Autopsy today is:
- a **deterministic, evidence-first incident investigation engine for one Kubernetes namespace**;
- developed and verified **only on synthetic data** in disposable kind clusters;
- about 13,100 lines of standard-library Python in `src/`, with about 1,250 tests;
- PostgreSQL 18.6, through a hash-locked pg8000 driver;
- a read-only collector, contract-versioned evidence, an append-only store with verify-on-read results, two causal mechanisms, and a loopback-only read API and dashboard;
- **no AI, no cloud-provider integration, no reporting export, no multi-tenancy, and no write path to infrastructure**.

Every piece was built under the product owner's synthetic-only pre-gate development authorization ([CA-P2-003b-1](../phase2/ca-p2-003/ca-p2-003b-1.md)). No item has the specialist review its backlog row requires. No gate is passed. No CA-DEC decision is accepted.

| Area | Overall status |
|---|---|
| Versioned evidence contracts | Internally verified |
| Kubernetes read-only collection (one namespace) | Internally verified |
| Evidence store and replay (PostgreSQL) | Internally verified |
| Deterministic causal engine (2 mechanisms) | Internally verified |
| Local read-only API and dashboard | Internally verified |
| Evaluation infrastructure (development set, product kit) | Internally verified (development set); independent mode Blocked |
| Supply-chain controls | Partially implemented |
| AI-assisted reasoning | Not started in product (synthesis hard-disabled) |
| Cloud providers (AWS, Azure, GCP, OCI, private, on-prem) | AWS: Partially implemented (synthetic EC2 slice only, CA-MS-06, PR #63; not sandbox-verified). Azure, GCP, OCI, private, on-prem: Not started |
| Inventory, dependency graph, history across resources | Not started (Kubernetes evidence only) |
| Security posture, compliance, FinOps | Not started |
| Reporting and export | Not started (JSON API only) |
| Remediation | Not started (prohibited by the charter) |
| Platform core foundation (CA-MS-03: identity, registry, adapter protocol and runtime, tenant schema, queue, observability) | Implemented or internally verified, integrated on `main` (PR #57, `b71e41c`); not independently reviewed ([§2.8](#platform-core)) |
| Multi-tenancy, SSO, RBAC, billing | Not started (CA-MS-03 adds a tenant-keyed platform schema foundation only) |

## 2. Capability inventory

### 2.1 Contracts and evidence identity

| Capability | Status | Evidence |
|---|---|---|
| Canonical JSON profile `ca-jcs-profile/0.1-provisional` (RFC 8785 subset, integers only) | Internally verified | [`contracts/canonical.py`](../../src/cloud_autopsy/contracts/canonical.py), `tests/contracts/`, independent JS vector check |
| Exact-match versioning | Internally verified | [`contracts/versioning.py`](../../src/cloud_autopsy/contracts/versioning.py) |
| Timestamp provenance and clock intervals `ca-time-interval/0.2-provisional` | Internally verified | [`contracts/timeinterval.py`](../../src/cloud_autopsy/contracts/timeinterval.py) |
| Evidence identity: SHA-256 over source, cluster, namespace, kind, source UID and version | Internally verified | [`contracts/evidence.py`](../../src/cloud_autopsy/contracts/evidence.py) |
| Observation kinds 0.1 to 0.5 | Internally verified | `evidence.py`, kind CI jobs |
| Acquisition batch 0.1 to 0.3 (watch and log-sequence continuity) | Internally verified | [`contracts/acquisition.py`](../../src/cloud_autopsy/contracts/acquisition.py) |
| Run plan `ca-run-plan/0.2-provisional`; `SYNTHESIS_MODES = ("disabled",)` | Internally verified | [`contracts/plan.py`](../../src/cloud_autopsy/contracts/plan.py) |
| Frozen-input manifest and gap policy | Internally verified | [`contracts/frozen_input.py`](../../src/cloud_autopsy/contracts/frozen_input.py) |
| Contract profiles 1 to 5 | Internally verified | [`contracts/__init__.py`](../../src/cloud_autopsy/contracts/__init__.py) |
| Source kinds `prometheus` and `loki` | Partially implemented: registered in the contract, used only in synthetic data; **no collector** | [`contracts/sources.py`](../../src/cloud_autopsy/contracts/sources.py) |
| Provider-neutral resource identity across accounts, regions, tenants | Not started | Evidence identity is Kubernetes-shaped (cluster, namespace) |

### 2.2 Acquisition

| Capability | Status | Evidence |
|---|---|---|
| Read-only, GET-only, HTTPS-only Kubernetes client with request allowlist, loopback server only, no kubeconfig, proxies or redirects | Internally verified | [`collector/client.py`](../../src/cloud_autopsy/collector/client.py) (only `GET` requests); `collector-kind` job |
| Namespaced list of pods, deployments, replicasets, events; paginated consistent list | Internally verified | `collector/collect.py`, `collector-kind` |
| List and watch with bookmarks, resume, relist and consistent-read probes | Internally verified | `collector/watch.py`, `collector-watch-kind` |
| Pod-log streams reduced to typed templates (no message text) | Internally verified | `collector/podlogs.py`, `collector/logline.py`, `collector-logs-kind` |
| Declared projection ConfigMaps (D8, D13), field-selected by name | Internally verified | `collector/configmaps.py`, `collector-configmap-kind` |
| Field-allowlist projection (labels, annotations, env values, Event messages dropped) | Internally verified | `collector/project.py` |
| Declared bounds (pages, events, bytes, reconnects, pod count, log bytes) | Internally verified | `collector/` constants, `tools/collect_k8s.py` |
| Namespace-scoped RBAC, no ClusterRole; real-token 403 checks for writes and Secrets; audit-log check | Internally verified | `deploy/kind/rbac*.yaml`, `tests/kind/kind_checks.py`, `tests/kind/configmap_checks.py` |
| Collection from a real (non-kind) cluster | Not started | Loopback-only server check; synthetic-only authorization |
| Kubernetes server versions exercised | v1.37.0 only (`kindest/node`, pinned by digest in `deploy/kind/`); what each recording version 0.1 to 0.8 captures is in [PROVIDER-COVERAGE §2](PROVIDER-COVERAGE.md) | `deploy/kind/cluster.yaml`, kind CI jobs |
| Kubernetes nodes, services, ingresses, HPA, PVC, CRDs, cluster-scoped objects | Not started | Not in `LIST_PATHS` |
| Metrics (Prometheus) and logs platforms (Loki) | Not started | Deferred in the milestone plan §4.8 |
| AWS, Azure, GCP, Oracle Cloud, private cloud, on-premises | AWS: EC2 instance inventory, health, relationships and observed CloudTrail changes against synthetic fixtures only (2026-12-17, PR #63). Others: Not started | No provider SDK and no network transport in `src/`; the AWS adapter reads recorded responses only ([CA-MS-06 integration record](../platform/ca-ms-06/integration-record.md)) |
| In-cluster agent, event-driven discovery, scheduler | Not started | — |

### 2.3 Evidence store

| Capability | Status | Evidence |
|---|---|---|
| PostgreSQL 18.6, schema `ca`, migrations 0001 to 0010, forward-only, checksummed | Internally verified | [`db/migrations/`](../../src/cloud_autopsy/db/migrations/0001_core.sql), `db-integration` (required) |
| Append-only tables, forbid-mutation triggers, run state machine | Internally verified | migration 0001 |
| Ten least-privilege roles; SCRAM-only | Internally verified | `db/bootstrap.py` |
| Idempotent ingest; two-phase seal; write-once results; verify-on-read | Internally verified | `db/ingest.py`, `db/seal.py`, `db/results.py` |
| TLS to the database | Not started | Loopback only ([CA-P2-003b-1](../phase2/ca-p2-003/ca-p2-003b-1.md)) |
| Retention, purge, tombstones (CA-DEC-005) | Not started | Roles `ca_evaluator` and `ca_lifecycle` exist with no grants |
| Audit log of user actions | Not started | — |
| Data classification beyond `synthetic` | Not started | `data_classification` CHECK allows only `synthetic` |

### 2.4 Investigation engine

| Capability | Status | Evidence |
|---|---|---|
| Deterministic, pure engine; result digest over canonical bytes; byte-identical replay | Internally verified | [`engine/`](../../src/cloud_autopsy/engine/__init__.py), T5-style replay in CI and development evaluations |
| Mechanism catalog 0.1 and 0.2: `config_limit_reduction`, `rollout_limit_reduction` | Internally verified | `engine/mechanisms.py` `MECHANISMS` |
| Hypothesis ledger: prerequisite results, statuses, gaps, contradictions; abstention with typed reasons | Internally verified | `engine/mechanisms.py`, `engine/result.py` |
| Rule profiles 1 to 4 (observed-first ordering, window scope, consumption consistency) | Internally verified | `engine/__init__.py`; D14 |
| Development-set evaluation of `rollout_limit_reduction` | Internally verified on the development set only | [CA-P2-007a](../phase2/ca-p2-007/ca-p2-007a.md), [007b](../phase2/ca-p2-007/ca-p2-007b.md), archive tag `ca/eval-evidence-archive-ca-p2-007-199d5e1` |
| Independent evaluation | Blocked | D12 lock: [`tools/product_kit/pk_custody.py`](../../tools/product_kit/pk_custody.py) |
| Mechanisms beyond one config key and one symptom (`pool.maxConnections` → `POOL_EXHAUSTED`) | Not started | `SYMPTOM_BY_CONFIG_KEY` |
| Real applications without the declared log envelope | Not supported: they always abstain | [milestone plan §15](../phase2/milestone-incident/plan.md) |
| Cross-namespace, cross-cluster or cross-provider reasoning | Not started | Joins are within one registry-bound (cluster, namespace) |
| Incident detection, correlation, anomaly detection, prediction | Not started | — |

### 2.5 AI

| Capability | Status | Evidence |
|---|---|---|
| Model invocation of any kind | Not started | `git grep` for model clients finds none; results carry `synthesis: unavailable, synthesis_disabled` |
| Constrained synthesis and citation checking (CA-P2-008, issue #7) | Planned | [Phase 2 backlog](../reviews/phase1d/phase2-backlog.md) |
| Prototype stub validator | Implemented, prototype only (frozen, not product) | `prototype/ca_spike/synthesis.py` |

### 2.6 API, UI and reporting

| Capability | Status | Evidence |
|---|---|---|
| Loopback-only HTTP API (`127.0.0.1`), GET only, per-run bearer grants with hashed tokens, concurrency gates | Internally verified | `api/transport.py`, `api/grants.py`, `tests/api/` |
| Dashboard: Home, Investigations, Timeline, Hypotheses, Evidence, Gaps, topology map; strict CSP and Trusted Types | Internally verified | `api/ui/`, `tests/browser/` |
| Reports view | Not started: disabled in the UI ("not available in this version") | `api/ui/index.html` |
| PDF, CSV, Markdown, spreadsheet export | Not started | No export code in `src/` |
| User accounts, SSO, organizations, RBAC beyond run grants | Not started | — |
| Dashboard row for log evidence (006e) | Planned | [milestone plan](../phase2/milestone-incident/plan.md); no code |

### 2.7 Engineering, security and evaluation infrastructure

| Capability | Status | Evidence |
|---|---|---|
| CI: 8 jobs in `spike-ci.yml`; required checks `offline-checks` and `db-integration` under ruleset 27133931 | Internally verified | Push run 48088704560 on the baseline: both required jobs passed; six kind and smoke jobs skipped on push, as designed; PR run 48084094962: all eight passed |
| SHA-pinned actions, `contents: read`, image digests, hash-locked driver, SBOM (CycloneDX 1.6), standard-library import allowlist, secret-pattern scan | Internally verified | [`supply-chain/`](../../supply-chain/sbom.cdx.json), `tools/supply_chain/supply_chain.py check` |
| License reviews, advisory scanning (CA-P2-001/D6), build provenance (CA-P2-001/D9) | Not started | [dependency policy](../phase2/ca-p2-001/dependency-policy.md) |
| Product evaluation kit 0.4-product with SSH-signature custody | Internally verified; never used for an evaluation | [kit record](../phase2/ca-p2-007/ca-p2-007c-kit.md) |
| Independent-mode lock D12 (refuses independent seal, execution, truth release and scoring) | Implemented and in force | `pk_custody.py` `UNRESOLVED_INDEPENDENT_PREREQUISITES` = 007c/D9 and S2 |
| Vulnerability disclosure channel | Not started: no private reporting channel; GitHub private vulnerability reporting, secret scanning and push protection are disabled (verified 2026-12-09) | [SECURITY.md](../../SECURITY.md), [CA-MS-00 security review](../platform/ca-ms-00/README.md#security-review) |

### <a id="platform-core"></a>2.8 Platform core foundation (CA-MS-03, integrated)

This work was integrated into `main` by PR #57 (merge commit `b71e41c`, 2026-12-10) and accepted within the F-1 scope. It is synthetic-data engineering under the staged exception F-1. Nothing here is independently reviewed, and nothing activates a provider, a credential or an AI integration. Detail, limitations and test evidence: [implementation record](../platform/ca-ms-03/implementation-record.md).

| Capability | Status | Evidence |
|---|---|---|
| Module tiers and import boundaries (`contracts`, `engine`, `core` pure; `worker`, `db`, `api`, `collector`, `synthetic`, `app`) | Implemented | `tools/supply_chain/supply_chain.py` `layers` check and `LayerTests` |
| Separately runnable process roles `api`, `worker`, `relay` (own database roles, bounded polling, controlled shutdown) | Internally verified; no deployment manifests or orchestration | `app/roles.py`, [process-roles.md](../platform/ca-ms-03/process-roles.md), `tests/integration/test_platform_processes_db.py` |
| Resource identity `ca-resource-identity/0.1` (`car:` identifiers) | Implemented | `core/identity.py`; 50 synthetic vectors checked in Python and by an independent checker |
| Resource type registry `ca-resource-registry/0.1` | Implemented; 11 synthetic entries with **declared** capabilities only, no provider implemented | `core/registry.py`, `core/vectors/` |
| Adapter protocol `ca-adapter-protocol/0.1` | Implemented; synthetic adapters only | `core/protocol.py`, `tests/contracts/test_adapter_protocol.py` |
| Adapter runtime (separate process, bounded I/O and total runtime, controlled environment) | Partially implemented: **not a sandbox**; POSIX only; OS identity and network controls deferred to CA-MS-04 | `worker/runtime.py`, `tests/app/test_adapter_runtime.py` |
| Tenant-aware platform schema `ca_platform` (migration 0011, forced row-level security, four roles) | Internally verified | `db-integration` CI job against PostgreSQL 18.6 |
| PostgreSQL job queue and transactional outbox (at-least-once) | Internally verified, including recovery from killed worker and relay processes | `tests/integration/test_platform_queue_db.py`, `test_platform_processes_db.py` |
| Platform observability (logs, metrics, trace context, redaction) for the worker, relay, API and collector | Internally verified for in-process signals; external exporters deferred to CA-MS-14 | `core/observability.py`, `tests/app/test_observability.py`, `tests/api/test_api_observability.py`, `tests/collector/test_collector_telemetry.py` |

Pre-integration verification on 2026-12-09 confirmed and corrected defects in job authorization, failed and partial acquisition handling, lease expiry, idempotent requests, runtime bounds and payload integrity ([record §9](../platform/ca-ms-03/implementation-record.md#verification)). Row-level security keys on a tenant the application selects and does not protect against a compromised application role; tenant isolation is not independently verified ([record §10](../platform/ca-ms-03/implementation-record.md#invariants)).

The historical `ca` schema, migrations 0001 to 0010, the investigation engine and all archived evidence are unchanged; no historical row is assigned to a tenant.

## 3. Governance state

| Item | State | Reference |
|---|---|---|
| Product charter, SRS 0.4.0, requirement matrix | Draft, not approved; all 36 requirements Draft. Charter Amendment 1 (universal platform scope) approved and appended 2026-12-09, integrated (PR #56, `e98b59e`); it expands no runtime permission | [charter](../product-charter.md), [SRS](../srs.md) |
| CA-DEC-001 to 008 | All Proposed; none accepted (CA-DEC-008 has a partial owner-role disposition, 2026-12-09) | [ADR register](../architecture/adr/README.md) |
| CA-DEC-006 (evaluation and security gates) | Proposed (D2 and D7 are scoped dispositions for 007c only) | [protocol](../phase2/ca-p2-007/ca-p2-007c-protocol.md) |
| CA-DEC-008 approval authorities | Owner roles confirmed 2026-12-09 (partial disposition; integrated, PR #56, `e98b59e`); every independent role unappointed; ADR stays Proposed | [traceability](../traceability.md), [authority register](../platform/ca-ms-01/authority-register.md) |
| Gates D, I, E | Not passed | [completion checklist](../reviews/phase1d/completion-checklist.md) |
| CA-READY-001 to 008 | Open | [outstanding risks](../reviews/phase1d/outstanding-risks.md) |
| CA-RISK-001 to 011 | Open, none accepted | [risk register](../security/risk-register.md) |
| CA-P2-001 decisions D1 to D11, including D2 (the product's own license and distribution model) | Dispositioned 2026-12-09, integrated (PR #56, `e98b59e`): D1 superseded, D4 accepted, D7 partial, D9 deferred, D11 obsolete, D2 deferred; D3, D5, D6, D8, D10 awaiting specialists | [decisions required](../phase2/ca-p2-001/decisions-required.md), [historical matrix](../platform/ca-ms-01/historical-decisions.md) |
| 007c protocol D1 to D14 | D1 appointments pending; D8, D10 to D14 approved and in scope; D12 lock in force | [protocol](../phase2/ca-p2-007/ca-p2-007c-protocol.md) |
| T1 to T7, S1 to S2 | Frozen; unchanged | protocol |

## 4. Outstanding obligations carried into the roadmap

These obligations are preserved unchanged. The roadmap carries them as milestone CA-MS-02 (independent evaluation track) and CA-MS-01 (governance closeout).

| Obligation | Status | Blocks |
|---|---|---|
| 007c/D1: appoint the four independent evaluation roles and the executor | Blocked: none appointed | All sealing, authoring and adjudication |
| 007c/D9: trusted PostgreSQL provisioning that never exposes bootstrap or migration credentials to a candidate | Blocked: not implemented | D12 unlock |
| S2: security specialist acceptance (including collector path and kit F6, F7) | Blocked: no specialist appointed | D12 unlock; K4; any release |
| D12: independent-mode lock | In force | Independent evaluation |
| K1 to K4: requalification of a new R2 candidate (manifest, `checkout-api-incident/0.2` catalog entry, ConfigMap S1 allowlist, verifier pass with S2 acceptance) | Not started | T7 for any candidate including R2 |
| Candidate `7796c08` | Frozen and preserved, with [manifest](../../tools/product_kit/candidate-7796c08.json); T7 capped at 4 of 6 because it cannot resolve R2 | — |
| Kit F11 (interpreter provenance) | Open | Independent evaluation |
| Offline image provisioning; author information package; more workload-catalog entries for X1 and A1 | Not started | Independent evaluation |
| CA-DEC-008 authorities; Gate D, I and E dispositions | Open | Any approval-dependent milestone |
| CA-P2-001/D2 product license and distribution model | Open | Any commercial release |
| Workload image license clearance (004g) | Pending | Distribution of the evaluation workload |
| PR #14 (held-out authoring kit) | Open draft at `890a03d`; its head is already an ancestor of `main` through PR #52 | Must not be modified |

## 5. Stale or inconsistent records found

These were reported here and intentionally **not** corrected in the documentation package, so that it did not rewrite historical records. Correcting them is milestone CA-MS-00.

**Reconciliation (2026-12-09, CA-MS-00, completed; PR #55, `aa974a3`):** all ten items are resolved by dated addenda, status notes, retrospective integration records, a corrected SECURITY.md and README, and one comment per issue. No historical conclusion was rewritten. The item-by-item evidence and resolution are in the [CA-MS-00 reconciliation matrix](../platform/ca-ms-00/README.md#matrix). The list below is kept as found.

1. **R2 status headers.** The R2 implementation plan, R2 proposal and D8 record still say "implemented in a draft PR… nothing is merged" or "not implemented". PR #53 was merged on 2026-12-08 (`72dac11`) under the "Final R2 integration and milestone closeout" GO. The protocol's D14 section lists "integrating PR #53" as not authorized *by D14*. That remains accurate: integration was authorized by the later GO, which is not recorded in the repository.
2. **Integration records stop at PR #48.** [integration.md](../phase2/integration.md) has no record for PRs #50 to #53. #52 (`c134522`) and #53 (`72dac11`) were normal merge commits.
3. **PR #14 references.** integration.md says PR #14 is "not part of any integration" and that its tag is unreachable from `main`. Its head `890a03d` became an ancestor of `main` through PR #52's branch. PR #14 itself is still open and unchanged.
4. **Repository visibility.** [SECURITY.md](../../SECURITY.md) and the Phase 1 setup audit call the repository private. GitHub reports it as **public** at the baseline. The 007c protocol also treats it as public.
5. **Backlog status** (dated 2026-11-11) still lists CA-P2-007 as "Not started" and omits 002e, 004g, 005c and 007a to c.
6. **Phase 2 record headers.** The 002e, 004g and 005c records and the 007c protocol §1 ("no kit has been built") describe earlier states.
7. **README** still describes Events and ConfigMaps as unsupported and rule profiles up to 2 only.
8. **Phase 1C collection design versus implementation.** Phase 1C routes logs through Loki and forbids `pods/log`. Phase 2 implemented `pods/log` get (004g) and ConfigMap get, list and watch (D8). The ADRs were never revised.
9. **Open issues #1 to #6 and #8** describe work that has since been provisionally implemented. #7 (synthesis) and #10 (security and gate review) are accurately open. #9 is partially done.
10. **Two held-out plans.** The corpus plan's CA-SCENARIO-008 to 010 (`docs/evaluation/heldout`, prototype-targeted) coexist with the 007c protocol's twelve families. The kit record says the former must not be used for 007c.

## 6. What the current state means for the platform

**Strengths to keep and extend:**
- versioned contracts with exact-match compatibility;
- content-addressed evidence identity;
- timestamp uncertainty that is never resolved by guessing;
- append-only storage with verify-on-read;
- a deterministic engine that abstains with typed reasons;
- least-privilege database roles;
- disciplined, digest-pinned supply chain;
- evidence-bound governance.

These are rare, and they are the platform's differentiation.

**Structural gaps for the vision:**
- identity is Kubernetes-shaped;
- there is no general resource model or relationship graph;
- acquisition is a CLI run, not a continuously running service;
- the store is single-tenant and synthetic-only;
- the API is loopback-only with static grants;
- there is no AI boundary implementation, no reporting and no provider adapters;
- the stdlib-only rule will meet provider SDKs and PDF rendering (see [CA-PAD-003](DECISION-REGISTER.md) and [CA-PAD-012](DECISION-REGISTER.md)).
