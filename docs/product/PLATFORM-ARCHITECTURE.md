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

The platform has seven planes plus the untrusted AI sandbox. Each plane is a set of modules in one codebase, deployed as one or more process roles. The diagram shows planes and the permitted flows between them; the modules in each plane are listed in §2.1.

```mermaid
flowchart TB
  EXP["Experience plane<br/>Web UI; public API; notifications and integrations"]
  CTRL["Control plane<br/>identity, tenancy and RBAC; scheduler and job queue;<br/>policy; catalogs; audit log"]
  ACQ["Acquisition plane<br/>credential broker; adapters for Kubernetes, AWS, Azure,<br/>GCP and others; customer-side edge collector"]
  DATA["Evidence and resource plane<br/>ingest and validation; append-only evidence store;<br/>resource model; content-addressed object store"]
  INT["Intelligence plane, deterministic<br/>engine; detection, health and correlation; posture and<br/>FinOps evaluators; recommendations; validators"]
  AI["AI sandbox, untrusted<br/>model gateway and model routes"]
  OUT["Output plane<br/>report builder; isolated renderers"]
  REM["Remediation plane, separate deployment<br/>plan builder; approval; executor; verification"]
  EXP -->|authenticated requests| CTRL
  CTRL -->|scheduled jobs| ACQ
  ACQ -->|validated batches| DATA
  DATA -->|verify on read| INT
  INT -->|minimized view| AI
  AI -.->|proposals, validated before use| INT
  INT -->|verified results| OUT
  OUT -->|signed reports| EXP
  INT -->|typed plan request| REM
  CTRL -->|approvals bound to plan digest| REM
  REM -->|verification evidence| DATA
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
  participant S as Scheduler
  participant B as Broker
  participant A as Adapter
  participant P as Provider
  participant I as Ingest
  participant E as Evidence
  participant R as Resources
  S->>B: job with declared scope
  B-->>A: short-lived read credential
  A->>P: allowlisted, bounded reads
  P-->>A: responses
  A->>I: acquisition batch with gaps
  I->>E: validate, bind identity, append
  E->>R: derive state and changes
  R-->>S: change events via outbox
```

Rules:
- Adapters never write to the database directly.
- A batch that cannot prove coverage is recorded as **partial** with typed gap reasons, as today. A missing observation is never treated as "no change".

### 3.2 Investigation

```mermaid
sequenceDiagram
  participant D as Detector or user
  participant C as Control
  participant E as Evidence
  participant G as Engine
  participant M as Model gateway
  participant V as Validators
  D->>C: open investigation
  C->>E: plan and seal input
  E-->>G: frozen, verified input
  G->>G: deterministic outcome
  G->>M: optional, minimized view
  M-->>V: typed proposals
  V->>G: validated proposals only
  G->>E: write-once result
```

Rules:
- Model output can **add candidate hypotheses** for deterministic evaluation, and **add explanation text** whose every statement is validated against citations.
- Model output can never set a hypothesis to supported, suppress a gap or contradiction, or change the outcome ([INTELLIGENCE-ARCHITECTURE](INTELLIGENCE-ARCHITECTURE.md)).

### 3.3 Report and remediation

```mermaid
flowchart TB
  RES["Verified results, findings, recommendations"] --> DOC["Signed canonical report document"]
  DOC --> RND["Isolated renderers, no network:<br/>HTML, PDF, Markdown, JSON"]
  RND --> MAN["Signed export manifest"]
  RES --> PLAN["Typed remediation plan, digest"]
  PLAN --> PREV["Dry run and blast-radius preview"]
  PREV --> APPROVE["Human approval bound to plan digest,<br/>or policy pre-authorization"]
  APPROVE --> EXEC["Executor: plan-scoped credential"]
  EXEC --> VERIFY["Recovery verification by fresh read"]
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
  subgraph M1["Mode 1: single-tenant, CA-REL-1 to 4"]
    N1["One VM or dedicated account:<br/>all read-plane roles"] --- PG1[("PostgreSQL")]
  end
  subgraph M2["Mode 2: hybrid multi-tenant SaaS, optional, CA-REL-5"]
    C2["AU4 Labs region: control, ingest,<br/>engine, intel, render"] --- PG2[("Managed PostgreSQL,<br/>pooled tenants")]
    E2["Edge collector in<br/>customer environment"] --> C2
  end
  subgraph M3["Mode 3: enterprise HA or silo, CA-REL-6"]
    C3["All roles, HA"] --- PG3[("Dedicated PostgreSQL, HA")]
  end
  subgraph R["Remediation plane, CA-REL-8, any mode"]
    X["remediate role,<br/>separate deployment"] --- AL[("Separate audit store")]
  end
  M1 ~~~ M2
  M2 ~~~ M3
  M3 ~~~ R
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
