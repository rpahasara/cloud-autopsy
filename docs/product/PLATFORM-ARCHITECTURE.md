# Platform architecture

**Status: PROPOSED.** This is the target architecture. Nothing here is implemented unless [CURRENT-STATE](CURRENT-STATE.md) says so. The decisions it relies on are Proposed in the [decision register](DECISION-REGISTER.md).

## 1. Architectural drivers

| Driver | Consequence |
|---|---|
| Evidence first, deterministic authority | The evidence core and deterministic engine are the centre; AI, reports and remediation consume verified results |
| Many providers, untrusted inputs | Adapters run out of process, sandboxed, each with its own credentials (CA-PAD-008, CA-PAD-009) |
| Read and write separation | The remediation plane is a separate deployment with separate identities (CA-PAD-011) |
| Several deployment modes | One codebase; process roles that run on one VM or scale out; tenant-aware data model (CA-PAD-002, CA-PAD-013, CA-PAD-014) |
| Small team, evolutionary path | PostgreSQL as the system of record, queue and workflow store until measured triggers (CA-PAD-005, 006, 007) |
| Auditable, replayable results | Versioned contracts and append-only records with verify-on-read, extended from the existing store |

## 2. Logical architecture

The platform has six planes. Each plane is a set of modules in one codebase, deployed as one or more process roles.

```mermaid
flowchart TB
  subgraph EXP[Experience plane]
    UI[Web UI]
    API[Public API and webhooks]
    NOTIF[Notifications and integrations]
  end
  subgraph CTRL[Control plane]
    IAM[Identity, tenancy, RBAC]
    SCHED[Scheduler and job queue]
    POL[Policy service]
    CAT[Catalogs: resource types, mechanisms, controls, report templates]
    AUD[Audit log]
  end
  subgraph ACQ[Acquisition plane]
    BRK[Credential broker]
    ADK[Kubernetes adapter]
    ADA[AWS adapter]
    ADZ[Azure adapter]
    ADG[GCP adapter]
    ADO[Other adapters: OCI, private cloud, on-prem, observability, cost]
    EDGE[Edge collector, customer side]
  end
  subgraph DATA[Evidence and resource plane]
    ING[Ingest and validation]
    EVS[Evidence store: append-only, verify-on-read]
    URM[Resource model: inventory, relationships, history]
    OBJ[Content-addressed object store]
  end
  subgraph INT[Intelligence plane]
    ENG[Deterministic investigation engine]
    DET[Detection and correlation]
    ANO[Anomaly and prediction]
    PST[Posture, compliance, FinOps evaluators]
    REC[Recommendation engine]
    GW[Model gateway, untrusted AI sandbox]
    VAL[Deterministic validators]
  end
  subgraph OUT[Output plane]
    RPT[Report builder]
    RND[Isolated renderers: HTML, PDF, MD, JSON, CSV, XLSX]
  end
  subgraph REM[Remediation plane, separate deployment]
    PLAN[Plan builder and preview]
    APR[Approval service]
    EXE[Executor with short-lived write credentials]
    VER[Recovery verification]
  end
  ADK & ADA & ADZ & ADG & ADO & EDGE --> ING
  BRK -.short-lived read credentials.-> ADK & ADA & ADZ & ADG & ADO
  ING --> EVS --> URM
  EVS --> OBJ
  SCHED --> ADK & ADA & ADZ & ADG & ADO
  URM & EVS --> ENG & DET & ANO & PST
  ENG & DET & ANO & PST --> REC
  GW -->|proposals only| VAL --> ENG
  ENG & REC & PST --> RPT --> RND
  REC -->|typed plan request| PLAN --> APR --> EXE --> VER --> ING
  UI & API --> IAM
  UI & API --> RPT & URM & ENG
  POL --> PST & APR
  IAM & EXE & APR --> AUD
```

### 2.1 Module responsibilities and lineage

| Module | Responsibility | Grows from (existing code) | Status |
|---|---|---|---|
| Contracts | Canonical JSON, versioning, evidence, time, acquisition, plans, resource identity | `src/cloud_autopsy/contracts` | Extend |
| Ingest and validation | Validate batches, bind identity, idempotent insert | `db/ingest.py`, `app/bundle.py` | Extend for continuous ingest and tenants |
| Evidence store | Append-only observations, frozen inputs, seals, verify-on-read results | `db/` migrations 0001 to 0010 | Extend with tenant keys, RLS, retention |
| Resource model | Current state, relationships, temporal history derived from observations | — | New ([UNIVERSAL-RESOURCE-MODEL](UNIVERSAL-RESOURCE-MODEL.md)) |
| Adapters | Provider acquisition behind the adapter protocol | `collector/` (Kubernetes) | Refactor Kubernetes; add new adapters |
| Credential broker | Issue short-lived, scoped credentials per job | — | New |
| Scheduler and queue | Scheduled and event-driven jobs; outbox | — | New (PostgreSQL-backed) |
| Deterministic engine | Mechanism catalogs, ordering, ledger, abstention | `engine/` | Extend catalogs and scope |
| Detection and correlation | Turn signals and changes into incidents; group related evidence | — | New |
| Anomaly and prediction | Baselines, anomaly scores, failure-risk forecasts as *signals*, never causes | — | New |
| Posture, compliance and FinOps evaluators | Versioned rules over resource state and cost data | — | New |
| Recommendation engine | Ranked, explainable recommendations with risk and evidence | — | New |
| Model gateway and validators | Untrusted AI proposals, deterministic validation | Prototype stub validator only | New |
| Report builder and renderers | Canonical report documents; isolated rendering | — | New |
| Remediation plane | Plans, previews, approvals, execution, verification | — | New, separate deployment |
| Identity, tenancy, RBAC | Users, organizations, tenants, roles, scopes | `api/grants.py` (per-run bearer grants) | Extend |
| API and UI | Public API, web UI | `api/`, `api/ui/` (loopback, read-only) | Extend; keep read-only for the read plane |
| Audit log | Append-only record of security-relevant actions | — | New |

## 3. Core data flows

### 3.1 Discovery and change detection

```mermaid
sequenceDiagram
  participant S as Scheduler or provider event
  participant B as Credential broker
  participant A as Adapter sandbox
  participant P as Provider API
  participant I as Ingest
  participant E as Evidence store
  participant R as Resource model
  S->>B: job (tenant, account, adapter, declared scope)
  B-->>A: short-lived read credential for that scope
  A->>P: bounded, allowlisted reads (paged, rate-limited)
  P-->>A: responses
  A->>I: acquisition batch (observations, coverage, gaps, versions)
  I->>E: validate, bind identity, append
  E->>R: derive state, relationships, change records
  R-->>S: change events (outbox) trigger detectors
```

Rules:
- Adapters never write to the database directly.
- A batch that cannot prove coverage is recorded as **partial** with typed gap reasons, as today. A missing observation is never treated as "no change".

### 3.2 Investigation

```mermaid
sequenceDiagram
  participant D as Detector or user
  participant C as Control plane
  participant E as Evidence store
  participant G as Engine
  participant M as Model gateway
  participant V as Validators
  D->>C: open investigation (scope, window, symptoms)
  C->>E: plan acquisition and freeze input (seal)
  E-->>G: frozen, verified input
  G->>G: deterministic hypotheses, ordering, gaps, outcome
  G->>M: optional: request proposals (minimized, redacted evidence view)
  M-->>V: typed proposals (hypotheses, explanations, queries)
  V->>G: only validated proposals, as candidate hypotheses or cited text
  G->>E: write-once result (digest, versions, citations)
```

Rules:
- Model output can **add candidate hypotheses** for deterministic evaluation, and **add explanation text** whose every statement is validated against citations.
- Model output can never set a hypothesis to supported, suppress a gap or contradiction, or change the outcome ([INTELLIGENCE-ARCHITECTURE](INTELLIGENCE-ARCHITECTURE.md)).

### 3.3 Report and remediation

```mermaid
flowchart LR
  RES[Verified results, findings, recommendations] --> DOC[Canonical report document, digest]
  DOC --> HTML & MD & JSON & CSV & XLSX
  HTML --> PDF[PDF via isolated renderer]
  RES --> PLAN[Typed remediation plan, digest]
  PLAN --> PREV[Dry run and blast-radius preview]
  PREV --> APPROVE[Human approval bound to plan digest, or policy pre-authorization]
  APPROVE --> EXEC[Executor, plan-scoped credential, idempotent steps]
  EXEC --> VERIFY[Recovery verification by fresh read-only acquisition]
  VERIFY --> RES
```

## 4. Deployment architecture

### 4.1 Process roles

| Role | Runs | Network | Credentials |
|---|---|---|---|
| `control` | API, UI, scheduler, policy, identity | Inbound HTTPS (behind a proxy); database | Database role `ca_control`; no provider credentials |
| `acquire-<adapter>` | One adapter per sandbox | Outbound to that provider's endpoints only; local channel to ingest | Short-lived read credential from the broker |
| `ingest` | Validation and append | Database | Insert-only roles (as `ca_ingest` today) |
| `engine` | Deterministic engine, evaluators | Database read views; result writer | `ca_engine`, `ca_result_writer` (as today) |
| `intel` | Model gateway and validators | Outbound only to approved model routes, or none | Model route credentials only; no database write, no provider credentials |
| `render` | Report renderers | None | None: receives a document, returns bytes |
| `remediate` | Plan executor | Outbound to the target provider only | Plan-scoped write credential per execution |
| `edge` | Customer-side collector | Outbound to the platform only | Customer-held credentials (hybrid mode) |

### 4.2 Deployment modes

```mermaid
flowchart TB
  subgraph M1[Mode 1: single-node, self-hosted or dedicated, CA-REL-1 and CA-REL-2]
    N1[One VM: all read-plane roles] --- PG1[(PostgreSQL)]
  end
  subgraph M2[Mode 2: hybrid SaaS, CA-REL-3 onwards]
    subgraph AU4[AU4 Labs cloud region]
      C2[control, ingest, engine, intel, render] --- PG2[(Managed PostgreSQL, pooled tenants)]
      C2 --- O2[(Object storage)]
    end
    subgraph CUST[Customer environment]
      E2[Edge collector] --> C2
    end
    C2 -->|federated short-lived read credentials| PROV[Customer cloud APIs]
  end
  subgraph M3[Mode 3: enterprise self-hosted or silo, CA-REL-5]
    C3[All roles, HA] --- PG3[(Dedicated PostgreSQL, HA)]
  end
  subgraph R[Remediation plane, CA-REL-7, any mode]
    X[remediate role, separate deployment] --- AL[(Separate audit store)]
  end
```

### 4.3 Scaling path and measured triggers

| Stage | Shape | Move to the next stage when |
|---|---|---|
| S1 | One VM, one PostgreSQL | Ingest or engine CPU above 60% sustained, or tenants above the single-node budget set in CA-MS-03 |
| S2 | Roles on separate hosts; PostgreSQL primary plus replica; read replicas for UI queries | Database write throughput or storage above the CA-MS-19 budget |
| S3 | Partitioned evidence tables by tenant and time; acquisition workers autoscaled | Specific module latency SLO missed after S2 tuning |
| S4 | Extract the module that missed its SLO into its own service; consider a broker (CA-PAD-006) or a graph store (CA-PAD-005) only for that measured need | — |

## 5. Cross-cutting concerns

| Concern | Approach | Details |
|---|---|---|
| Backpressure and rate limits | Per-provider token buckets in adapters; adaptive concurrency; bounded queues; partial-batch semantics | [PROVIDER-INTEGRATION-ARCHITECTURE](PROVIDER-INTEGRATION-ARCHITECTURE.md) |
| Partial failure | Every acquisition and analysis result states coverage and gaps; nothing silently drops | Existing acquisition-batch outcomes |
| Versioning | Every contract, catalog, rule profile, policy, prompt and template versioned with exact-match pins | Existing `versioning.py` |
| Observability of the platform | Structured logs without sensitive values; metrics for queue depth, adapter errors, engine latency; OpenTelemetry export | [ENTERPRISE-ARCHITECTURE](ENTERPRISE-ARCHITECTURE.md) |
| Security | Trust boundaries PTB-0 to PTB-9 | [SECURITY-ARCHITECTURE](SECURITY-ARCHITECTURE.md) |
| Data lifecycle | Retention classes extending CA-DEC-005; tenant deletion; residency | [ENTERPRISE-ARCHITECTURE](ENTERPRISE-ARCHITECTURE.md) |

## 6. What stays exactly as it is

- **Contract profiles 1 to 5, rule profiles 1 to 4, catalogs 0.1 and 0.2, and migrations 0001 to 0010** stay byte-identical and replayable. New capabilities add new versions.
- Candidate `7796c08`, its manifest, the archived evidence and all tags are preserved.
- The 007c evaluation protocol and the D12 lock are unaffected by platform work. Platform milestones never modify the product kit or the frozen candidate.
