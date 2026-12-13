# Decision register: proposed product architecture decisions

**Status: dispositioned by the product owner on 2026-12-09 (CA-MS-01 Stage 1, reviewed package `1e61ee1`), integrated 2026-12-09 (PR #56, merge commit `e98b59e`, push run 48300795316); see the [CA-MS-01 Stage 1 dispositions](../platform/ca-ms-01/dispositions.md) and the Disposition column below.** Each specialist condition stays attached: a decision marked "security acceptance pending" or depending on a specialist cannot be relied on as a security control until that specialist records acceptance. The dispositions do not accept, supersede or edit CA-DEC-001 to 008, which remain Proposed (CA-DEC-008 has a partial owner-role disposition). Approving a decision does not authorize implementation; each milestone needs its own GO. Original status text: every decision below was PROPOSED; approval had to be explicit, by ID, and recorded by the product owner.

The product owner has accepted the universal multi-cloud direction **in principle** (PR #54 review, revision 2). That is not approval of CA-PAD-001 or any other decision below. Revision 2 updates the release references in CA-PAD-011, 014, 015, 019 and 020 to the revised release scopes; the owner-level choices it raised are in [OWNER-DECISIONS](OWNER-DECISIONS.md).

**CA-MS-01 review and dispositions (2026-12-09, integrated via PR #56).** The [CA-MS-01 architecture decision review](../platform/ca-ms-01/architecture-decisions.md) gives authorities, blocked milestones and residual risks; the owner's dispositions followed it. **ADR promotion:** the rule below (promotion into an ADR file when approved) has not yet been applied; until a separate documentation change does so ([CA-OQ-012](RISK-REGISTER.md)), the CA-PAD ID and the disposition record are authoritative.

**CA-MS-03 implementation (2026-12-09; integrated 2026-12-10, PR #57, `b71e41c`).** PR #57 implements parts of CA-PAD-002, 004, 005, 006, 008, 013 and 017 as dispositioned. It takes no new decision and changes no decision's status: CA-DEC-006 stays Proposed, CA-DEC-008 keeps its partial disposition, and ADR promotion ([CA-OQ-012](RISK-REGISTER.md)) is not performed. Implementation-level choices (identifier encoding, registry and protocol versions, schema `ca_platform`, at-least-once semantics) are recorded in the [CA-MS-03 implementation record](../platform/ca-ms-03/implementation-record.md#design-choices) for specialist review, not as decisions.

**CA-MS-04 (2026-12-10).** Governance amendment F-2 is **effective** (PR #58, `b1c6d64`, push run 48548901705, owner acceptance 2026-12-10); CA-MS-04 engineering started under its GO, with X-EVAL and TR-01 to TR-07 dispositions recorded in the [implementation record](../platform/ca-ms-04/implementation-record.md#f2). Historical wording of the preparation entry follows. Governance amendment F-2 **approved with amendments by the owner (2026-12-10); not yet effective** (effective only after controlled integration and owner acceptance) ([F-2](../platform/ca-ms-04/governance-amendment-f2.md)). It changes no CA-PAD or CA-DEC status. The AI-assisted review record CA-AIR-001 (25 original DeepSeek findings and one additional finding) and a proposed tenant-authority decision path are recorded for specialist review, not as decisions.

When a decision is approved, it is promoted into an ADR file using [the template](../architecture/adr/ADR-000-template.md), with the next free CA-DEC number. Its `CA-PAD` ID is kept as an alias.

## Decision method

Each decision records:
- the context;
- the alternatives considered;
- trade-offs in cost, operational complexity and security;
- whether an existing component can be extended rather than rewritten;
- the recommendation;
- review triggers.

Popular technologies (microservices, Kubernetes hosting, graph databases, vector databases, message brokers, workflow engines, AI providers) are adopted only against a measured need. Most decisions below therefore choose the **evolutionary** option and record the measurable trigger that would reopen them.

## Index

| ID | Decision | Recommendation | Existing ADR affected | Disposition (2026-12-09) |
|---|---|---|---|---|
| [CA-PAD-001](#pad-001) | Adopt the universal platform vision; amend the Phase 1 charter | Adopt as long-term direction; keep the Phase 1 charter for the existing engine until amended | Charter; CA-DEC-001 | Approved: option 2 |
| [CA-PAD-002](#pad-002) | Overall architecture style | Modular monolith with process separation along trust boundaries | — | Approved: option C, internal engineering |
| [CA-PAD-003](#pad-003) | Language and dependency policy | Python core stays standard-library first; vetted dependencies allowed per isolated component | CA-P2-001/D4 | Approved: option 3 framework only; no dependency admitted |
| [CA-PAD-004](#pad-004) | Universal resource model | Extend evidence contracts with a versioned resource identity and type registry | CA-DEC-002 | Approved: option 3, internal synthetic scope |
| [CA-PAD-005](#pad-005) | System of record, graph and history storage | PostgreSQL for records, relationships and temporal history; no graph database yet | CA-DEC-002 | Approved: option A; object storage deferred |
| [CA-PAD-006](#pad-006) | Work distribution and event transport | PostgreSQL-backed job queue and outbox; no broker yet | — | Approved: option 1 |
| [CA-PAD-007](#pad-007) | Long-running workflow orchestration | Typed state machines in PostgreSQL; no workflow engine yet | — | Deferred to CA-MS-26 |
| [CA-PAD-008](#pad-008) | Provider adapter model | Out-of-process adapters behind a versioned adapter protocol | CA-DEC-001 | Approved: option 2 protocol design; sandbox security acceptance outstanding |
| [CA-PAD-009](#pad-009) | Credentials and identity for acquisition | Workload identity federation and short-lived credentials; no long-lived keys | CA-DEC-001 | Design direction approved; security acceptance pending |
| [CA-PAD-010](#pad-010) | AI authority and model boundary | AI proposes; deterministic validation decides; model gateway | CA-DEC-004 | Design direction approved; security acceptance pending; no provider, route or egress |
| [CA-PAD-011](#pad-011) | Remediation authority | Separate remediation plane; approvals bound to a plan digest | Charter out-of-scope list | Approved: export-only direction; execution and autonomy deferred |
| [CA-PAD-012](#pad-012) | Report rendering | Canonical report document; HTML as primary render; PDF from HTML in an isolated renderer | — | Approved: canonical report document; renderer deferred |
| [CA-PAD-013](#pad-013) | Multi-tenancy model | Pooled tenancy with tenant key on every row and row-level security; silo option for enterprise | CA-DEC-002, CA-DEC-005 | Approved: tenant-key foundation only; isolation model deferred |
| [CA-PAD-014](#pad-014) | Deployment sequence | Single-tenant (self-hosted or AU4 Labs dedicated) through the first commercial release; hybrid multi-tenant SaaS as a separately gated option | CA-P2-001/D2 | Approved: option 3 |
| [CA-PAD-015](#pad-015) | Human identity and authorization | OIDC first, SAML for enterprise; role plus scope authorization extending run grants | — | Deferred to CA-MS-11 |
| [CA-PAD-016](#pad-016) | Policy evaluation | Typed, versioned in-house rule format; evaluate an external policy engine at a measured trigger | — | Approved: deterministic rule format; authorization engine deferred |
| [CA-PAD-017](#pad-017) | Metrics, logs and traces | Query customers' existing observability as evidence sources; do not become a time-series store | CA-DEC-001 | Approved: integration direction; adapter specifics deferred |
| [CA-PAD-018](#pad-018) | Search, retrieval and vectors | PostgreSQL full-text search; no vector database; re-evaluate with AI retrieval needs | — | Approved |
| [CA-PAD-019](#pad-019) | Initial multi-cloud MVP scope | Kubernetes, AWS and Azure, bounded resource set, change-centric RCA | — | Approved: option 2 |
| [CA-PAD-020](#pad-020) | Hosting of the SaaS control plane | Plain VMs or managed containers first; Kubernetes hosting only when operations need it | — | Deferred to CA-MS-12 |
| [CA-PAD-021](#pad-021) | Documentation and identifier governance | `docs/product` is the product blueprint; phase records stay authoritative for their scope | — | Approved as written |

---

## <a id="pad-001"></a>CA-PAD-001: Adopt the universal platform vision and amend the charter

**Disposition (2026-12-09, owner):** Approved: option 2. [Record](../platform/ca-ms-01/dispositions.md#architecture).

**Context.** The Phase 1 [charter](../product-charter.md) and SRS §2.3 put these out of scope: multi-cloud breadth, remediation, multi-tenancy, billing, and production deployment. CA-DEC-001 excludes cloud-provider APIs. The 2026-12-08 GO sets a long-term vision that includes all of these.

**Alternatives.**
1. **Rewrite the charter now.** This is clear, but it would silently change the scope under which the current engine, its evaluations and its approvals were defined.
2. **Adopt the vision as a separate product-level document and amend the charter by an explicit, recorded decision.** The Phase 1 charter stays the governing scope for the existing engine and its evaluation until the amendment is approved.
3. **Keep the Phase 1 charter and treat the vision as aspirational.** Planning would then have no governing scope.

**Trade-offs.** Option 2 keeps the audit trail and does not disturb the 007c protocol. The cost is a short period with two scope documents, which this register makes explicit.

**Recommendation.** Option 2. On approval:
- the charter gains an amendment section pointing to [PRODUCT-VISION](PRODUCT-VISION.md);
- CA-DEC-001 gets a successor proposal for platform-scope sources (via CA-PAD-008 and CA-PAD-009);
- the [permanent exclusions](PRODUCT-VISION.md) are written into the amendment.

**Security implications.** Expanding scope grows the attack surface by orders of magnitude, so the [security architecture](SECURITY-ARCHITECTURE.md) is a precondition for any external data access.

**Review triggers.** Any change to the permanent exclusions.

## <a id="pad-002"></a>CA-PAD-002: Overall architecture style

**Disposition (2026-12-09, owner):** Approved: option C, internal engineering. [Record](../platform/ca-ms-01/dispositions.md#architecture).

**Context.** Today the product is a library plus CLIs and a loopback server, built as one Python package. The platform needs:
- continuous acquisition from many providers;
- isolation between untrusted inputs, AI and write authority;
- several deployment modes, eventually including multi-tenant SaaS.

**Alternatives.**

| Option | Cost | Operational complexity | Security |
|---|---|---|---|
| A. Microservices from the start (one service per domain) | High: many deployables, contracts, pipelines | High: service discovery, distributed tracing, broker, many on-call surfaces | Good isolation, but a large network attack surface |
| B. Single process monolith | Low | Low | Poor: untrusted parsers, AI and write authority would share memory and credentials |
| C. **Modular monolith with process separation along trust boundaries**: one codebase, domain modules with explicit interfaces, deployed as a few process roles | Medium | Medium: a handful of process roles sharing one database | Isolation where it matters (acquisition, intelligence, rendering, remediation execution), with few network surfaces |

**Recommendation: C.** One repository and one versioned package. The process roles are:
1. control plane (API, UI, scheduler, policy);
2. acquisition workers (one sandbox per adapter);
3. engine workers;
4. intelligence gateway;
5. report renderer;
6. remediation executor, deployed separately with its own identity;
7. customer-side edge collector.

Modules communicate through versioned contracts and PostgreSQL. A module is extracted into a separately scaled service only when a [measured trigger](PLATFORM-ARCHITECTURE.md) is met.

**Extend vs rewrite.** Contracts, engine, db and collector become modules without being rewritten. The CLI flows become worker entry points.

**Review triggers.**
- One process role needs independent scaling beyond what one database can coordinate.
- Separate teams own modules.
- The SaaS SLO cannot be met.

## <a id="pad-003"></a>CA-PAD-003: Language and dependency policy

**Disposition (2026-12-09, owner):** Approved: option 3 framework only; no dependency admitted. [Record](../platform/ca-ms-01/dispositions.md#architecture).

**Context.** The product is standard-library-only Python. The one exception is pg8000, confined to `db/`. CA-P2-001/D4 (contracts standard-library only) is Proposed. Provider APIs are large, and their signing schemes (AWS SigV4, Azure AD tokens, GCP OAuth) and pagination are non-trivial. PDF rendering and a production web server are also hard with the standard library alone.

**Alternatives.**
1. **Strict standard-library everywhere,** with hand-written provider clients. This gives maximum supply-chain control, but very high effort and the risk of subtle signing and pagination bugs.
2. **Unrestricted dependencies.** Fast, but a large supply-chain surface. It also conflicts with the existing policy.
3. **Tiered policy:**
   - *Core tier* (contracts, engine, evidence store, result verification) stays standard library plus the approved database driver.
   - *Edge tiers* (adapters, renderer, web serving, identity) may use vetted dependencies. These are hash-locked, licence-reviewed and confined to the isolated process role that needs them, with the import allowlist enforced per tier.

**Recommendation: 3.**
- Official provider SDKs (for example AWS SDK for Python, Azure SDK, Google Cloud client libraries) are candidates for adapter processes only. Each must pass the CA-P2-001 dependency policy and licence review before use.
- The language stays Python. A second language is introduced only for a component with a measured performance need, such as an edge agent with a memory budget.

**Security implications.** Supply-chain risk is contained by process isolation and per-tier allowlists. Every new dependency needs an SBOM entry and advisory scanning (CA-P2-001/D6, still open).

**Review triggers.** A per-tier dependency count over a set budget; any copyleft licence; an SDK advisory.

## <a id="pad-004"></a>CA-PAD-004: Universal resource model

**Disposition (2026-12-09, owner):** Approved: option 3, internal synthetic scope. [Record](../platform/ca-ms-01/dispositions.md#architecture).

**Context.** Evidence identity is `{source_id, cluster_id, namespace, observation_kind, source_uid, source_version}`, which is Kubernetes-shaped. The platform needs stable identity across providers, accounts, subscriptions, projects, regions and tenants, plus relationships and history.

**Alternatives.**
1. **Replace the evidence model with a new resource model.** This loses the verified evidence, replay and engine contracts.
2. **Adopt an external schema wholesale.** Candidates are the OpenTelemetry resource semantic conventions, the CloudQuery or Steampipe table schemas, and the CNCF CloudEvents envelope. These are useful references, but each covers only part of the need (telemetry identity, tabular inventory and event envelopes respectively). None carries evidence provenance or timestamp uncertainty.
3. **Extend:**
   - add a versioned *resource identity* contract (`CA-URM` identity, a provider-qualified canonical ID) and a *resource type registry*;
   - keep observations and evidence identity as the atomic, provenance-bearing facts;
   - derive resource state, relationships and history from observations.
   - External conventions are mapped where they fit (OpenTelemetry attribute names for telemetry correlation; CloudEvents for inbound event envelopes).

**Recommendation: 3**, as specified in [UNIVERSAL-RESOURCE-MODEL](UNIVERSAL-RESOURCE-MODEL.md). Kubernetes evidence becomes the first provider binding of the general model. Existing evidence IDs and contract profiles 1 to 5 stay valid and byte-identical.

**Review triggers.** A resource category whose identity cannot be expressed; cross-provider identity collisions in testing.

## <a id="pad-005"></a>CA-PAD-005: System of record, graph and history storage

**Disposition (2026-12-09, owner):** Approved: option A; object storage deferred. [Record](../platform/ca-ms-01/dispositions.md#architecture).

**Context.** CA-DEC-002 (Proposed) chooses PostgreSQL with JSONB and append-only discipline, and "no graph database or object store in MVP". The platform needs a dependency graph, temporal history (what the state was at time T), large raw payloads and reports.

**Alternatives.**

| Option | Strengths | Costs and risks |
|---|---|---|
| A. PostgreSQL only: relationship (edge) tables with validity intervals, recursive CTEs, range types, partitioning | One system to secure, back up and operate; transactional consistency with evidence; existing roles, triggers and verify-on-read | Deep or unbounded traversals get slow at very large scale; needs careful indexing and bounded queries |
| B. Dedicated graph database (Neo4j, Neptune, etc.) beside PostgreSQL | Expressive traversal | Second store to secure; dual-write consistency; licensing (some are copyleft or commercial); egress of evidence into another trust zone |
| C. PostgreSQL plus object storage for large immutable blobs (raw payloads, rendered reports) | Keeps rows small; cheap retention tiers | A second integrity surface, addressed by content addressing and digests in PostgreSQL |

**Recommendation: A for records, relationships and history. Add C when payload sizes or report artifacts require it** (expected with reporting in CA-REL-1 for PDF artifacts):
- objects are content-addressed;
- every digest is recorded in PostgreSQL and verified on read.

**Review triggers.**
- p95 graph-query latency above the budget set in CA-MS-08 at a measured inventory size, for example more than 5 million resources per tenant or traversal depth over 6, after indexing.
- A graph store is then evaluated against measured workloads. No graph database is introduced by assumption.

**Security implications.** One trust zone for evidence. Object storage needs its own encryption, retention and access policy, aligned with CA-DEC-005.

## <a id="pad-006"></a>CA-PAD-006: Work distribution and event transport

**Disposition (2026-12-09, owner):** Approved: option 1. [Record](../platform/ca-ms-01/dispositions.md#architecture).

**Context.** Continuous discovery, event ingestion, engine runs and report jobs need a durable queue. A broker (Kafka, NATS, RabbitMQ, SQS) is the popular default.

**Alternatives.**
1. **PostgreSQL job tables** (`FOR UPDATE SKIP LOCKED`), a transactional outbox, and `LISTEN/NOTIFY` for wake-ups. Jobs are enqueued transactionally with data, there is no extra system, and it is adequate to thousands of jobs per second on modest hardware.
2. **Managed broker per cloud** (SQS, Service Bus, Pub/Sub). Simple in SaaS, but differs per deployment mode and is awkward for self-hosted.
3. **Kafka or NATS.** High throughput and replay, but a large operational burden and its own security model.

**Recommendation: 1**, behind a small queue interface, so a broker can replace it without touching domain modules. Inbound provider events (EventBridge, Event Grid, Pub/Sub, Kubernetes watch) land in the outbox through adapters.

**Review triggers.** Sustained queue throughput or latency beyond the CA-MS-03 budget; event fan-out to more than one consumer group per event type; database CPU attributable to queue operations above a set share.

## <a id="pad-007"></a>CA-PAD-007: Long-running workflow orchestration

**Disposition (2026-12-09, owner):** Deferred to CA-MS-26. [Record](../platform/ca-ms-01/dispositions.md#architecture).

**Context.** Remediation execution, scheduled reports and multi-step discovery need durable, resumable workflows. Temporal or Step Functions are common choices.

**Alternatives.**
1. **Typed state machines persisted in PostgreSQL,** with transitions enforced in the database, as the existing run state machine already does in migration 0001.
2. **Temporal** (self-hosted or cloud). Very capable, but adds a cluster to operate, a new consistency model, and a code-execution model that complicates the audit of remediation.
3. **Provider-native workflows.** These differ per cloud and do not suit self-hosting.

**Recommendation: 1.** Remediation in particular benefits from an explicit, enumerable state machine whose every transition is an audited database event ([REMEDIATION-ARCHITECTURE](REMEDIATION-ARCHITECTURE.md)).

**Review triggers.** More than about 20 distinct workflow types, or a need for complex compensation graphs the state-machine library cannot express clearly.

## <a id="pad-008"></a>CA-PAD-008: Provider adapter model

**Disposition (2026-12-09, owner):** Approved: option 2 protocol design; sandbox security acceptance outstanding. [Record](../platform/ca-ms-01/dispositions.md#architecture).

**Context.** Acquisition is one in-process Kubernetes collector. The platform needs many providers, each with its own APIs, rate limits, permissions and failure modes, plus third-party extensibility later.

**Alternatives.**
1. **In-process plugins.** Simple, but one faulty or compromised adapter has the whole process's memory and credentials.
2. **Out-of-process adapters** speaking a versioned adapter protocol over a local channel. Adapters emit the existing acquisition-batch contract (extended), declare capabilities, scopes and limits in a manifest, and run with only their own credentials.
3. **Integrate a third-party inventory engine** (CloudQuery, Steampipe, Cartography) as the adapter layer. This gives broad coverage fast, but provenance, timestamp semantics, licences (some components are not permissively licensed) and read-scope control are outside our contracts.

**Recommendation: 2**, as specified in [PROVIDER-INTEGRATION-ARCHITECTURE](PROVIDER-INTEGRATION-ARCHITECTURE.md). Third-party engines may be studied as a *reference* for resource coverage, subject to licence review, but are not embedded by default.

**Extend vs rewrite.** The Kubernetes collector is refactored into the first adapter. Its bounds, allowlists and continuity proofs become adapter-protocol features.

**Security implications.** Each adapter has a sandbox (separate OS user or container, no inbound network, outbound allowlist to provider endpoints only) and a credential scoped to its declared reads.

## <a id="pad-009"></a>CA-PAD-009: Credentials and identity for acquisition

**Disposition (2026-12-09, owner):** Design direction approved; security acceptance pending. [Record](../platform/ca-ms-01/dispositions.md#architecture).

**Alternatives.**
1. **Customers paste long-lived keys.** Simple, but high risk and hard to rotate.
2. **Workload identity federation and short-lived tokens:**
   - AWS: cross-account IAM role with an external ID, via STS, from a federated platform identity;
   - Azure: an app registration with federated credentials, or a managed identity for self-hosted;
   - GCP: Workload Identity Federation with service-account impersonation;
   - Kubernetes: a namespaced ServiceAccount with bound, expiring tokens;
   - on-premises: an agent with mTLS enrolment.
3. **A customer-run collector holds all credentials** and the platform holds none. Strong for regulated customers, but deployment friction.

**Recommendation: 2 by default, with 3 available** (hybrid mode, CA-PAD-014). The rules:
- no long-lived secrets are stored in the core database;
- a credential broker issues per-job, per-adapter, short-lived credentials;
- read and write identities are distinct principals, and remediation identities are never available to acquisition.

**Security implications.** Defines PTB-3 and PTB-8 in [SECURITY-ARCHITECTURE](SECURITY-ARCHITECTURE.md). Least-privilege policy templates are published per adapter and verified by automated permission tests, as the existing kind 403 tests do.

## <a id="pad-010"></a>CA-PAD-010: AI authority and model boundary

**Disposition (2026-12-09, owner):** Design direction approved; security acceptance pending; no provider, route or egress. [Record](../platform/ca-ms-01/dispositions.md#architecture).

**Context.** CA-DEC-004 (Proposed):
- synthesis disabled or local;
- external providers need a separate data-egress and security approval;
- "Product or architecture approval alone cannot enable external access".

SEC-002 forbids exposing tools to model output. The vision requires advanced AI-assisted reasoning.

**Alternatives.**
1. **AI as the investigator,** with tools and autonomy. This contradicts the evidence-first principle and the charter, and has a high prompt-injection risk.
2. **AI as an untrusted proposer and explainer:**
   - models generate hypotheses, queries, summaries and rankings;
   - every model output is a typed proposal that deterministic validators check against cited evidence before it can appear as a product assertion;
   - models have no credentials and no side-effecting tools;
   - all model traffic passes through one gateway that enforces routing, egress policy, redaction, budgets and logging.
3. **No AI.** Safest, but forgoes the vision.

**Recommendation: 2**, as specified in [INTELLIGENCE-ARCHITECTURE](INTELLIGENCE-ARCHITECTURE.md). This decision **does not select any AI provider** and does not enable external egress. Each provider or route still needs the separate approval CA-DEC-004 requires. Local models need their own licence and artifact approval (CA-P2-008).

**Review triggers.** Any proposal to let a model output change causal status, approve anything, or call a tool with side effects. Such a proposal requires a new decision.

## <a id="pad-011"></a>CA-PAD-011: Remediation authority

**Disposition (2026-12-09, owner):** Approved: export-only direction; execution and autonomy deferred. [Record](../platform/ca-ms-01/dispositions.md#architecture).

**Context.** The charter and SRS exclude remediation and Kubernetes write permissions. The vision includes human-approved and policy-preauthorized remediation.

**Alternatives.**
1. **Give the investigation platform write permissions.** Simple, but it merges read and write trust and violates least privilege.
2. **A separate remediation plane:**
   - its own deployment, database role, credentials and audit log;
   - typed plans with a content digest;
   - approvals bound to that digest, the target, the preconditions and an expiry;
   - short-lived, plan-scoped execution credentials;
   - an emergency stop.
3. **Export-only.** Generate change plans (IaC diffs, CLI commands, tickets) that humans execute. No product write path at all.

**Recommendation: 3 first (from CA-REL-5, CA-MS-31), then 2 (CA-REL-8).** Option 2's design is specified now in [REMEDIATION-ARCHITECTURE](REMEDIATION-ARCHITECTURE.md), so that the read plane is built without anything a write plane would later have to undo. Policy-preauthorized autonomy is limited to an explicit allowlist of low-risk, reversible action types, and comes after human-approved execution has a verified record.

**Security implications.** Highest-risk component. It needs a dedicated threat model, independent security review and red-team testing before any execution against customer infrastructure.

## <a id="pad-012"></a>CA-PAD-012: Report rendering

**Disposition (2026-12-09, owner):** Approved: canonical report document; renderer deferred. [Record](../platform/ca-ms-01/dispositions.md#architecture).

**Alternatives.**
1. **PDF library in-process** (ReportLab, a BSD-licensed option, or WeasyPrint, also BSD-licensed). Mature, but adds a dependency to the core and needs a separate layout model.
2. **Headless Chromium printing of a canonical HTML render.** One layout for screen and print, and Chromium is already used in browser tests. It is a heavy binary, and needs sandboxing and digest pinning.
3. **Typst or LaTeX.** Excellent typography, but a separate template language, and LaTeX is a large toolchain.

**Recommendation.**
- Every report is first built as a **canonical report document** (versioned JSON, with every statement linked to evidence IDs) from verified results.
- Renderers are pure functions of that document and a versioned template: HTML, Markdown, JSON, CSV and XLSX.
- **PDF is produced from the HTML render by a digest-pinned headless Chromium in an isolated renderer process** with no network access (option 2).
- Option 1 is the fallback if the Chromium footprint is unacceptable for self-hosted deployments (to be measured in CA-MS-10).

**Security implications.** Report templates are inert, with no remote assets and no script in exported HTML. The renderer has no database credentials; it receives a document and returns bytes plus a digest.

## <a id="pad-013"></a>CA-PAD-013: Multi-tenancy model

**Disposition (2026-12-09, owner):** Approved: tenant-key foundation only; isolation model deferred. [Record](../platform/ca-ms-01/dispositions.md#architecture).

**Alternatives.**

| Model | Isolation | Cost per tenant | Operations |
|---|---|---|---|
| Silo: database (or deployment) per tenant | Strongest | Highest | Many databases to upgrade and back up |
| Bridge: schema per tenant | Medium | Medium | Migration fan-out; catalog bloat at scale |
| Pool: shared tables with `tenant_id` on every row, PostgreSQL row-level security, per-tenant data encryption keys | Logical, enforced in the database | Lowest | One schema; RLS policies must be tested exhaustively |

**Recommendation.**
- **Pool by default,** with RLS enforced for every runtime role. Existing least-privilege roles are kept, and `tenant_id` becomes part of evidence identity binding (the registry binding already scopes cluster and namespace).
- Per-tenant envelope encryption for payloads and reports.
- **Silo** offered as an enterprise tier and for regulated or residency-bound tenants.
- The same code runs in both, because silo is "pool with one tenant".

**Security implications.** Cross-tenant leakage is a critical risk ([CA-PRISK-003](RISK-REGISTER.md)). It requires automated isolation tests in CI on every change touching data access, and an external penetration test before multi-tenant availability.

## <a id="pad-014"></a>CA-PAD-014: Deployment sequence

**Disposition (2026-12-09, owner):** Approved: option 3. [Record](../platform/ca-ms-01/dispositions.md#architecture).

**Context.** CA-P2-001/D2 (license and distribution: on-premises or hosted) is open. The current system is single-node and single-tenant.

**Alternatives.**
1. **Multi-tenant SaaS first.** Fastest adoption, but requires tenancy, compliance posture and egress of customer metadata before product value is proven.
2. **Self-hosted only.** Data never leaves the customer, but each install is a support burden and feedback is slower.
3. **Staged:**
   - single-tenant deployments (self-hosted, or a dedicated AU4 Labs-operated instance) for the private alpha, paid pilots and the minimum commercial release (CA-REL-2 to CA-REL-4);
   - a **hybrid** multi-tenant SaaS control plane with customer-side collectors as an optional capability once its isolation gate passes (CA-MS-18, CA-REL-5);
   - HA self-hosted enterprise distribution and silo SaaS in the enterprise track (CA-REL-6).

**Recommendation: 3.** It matches the current architecture, defers multi-tenancy risk until value is shown, does not make shared SaaS a blocker for the first commercial release, and keeps one codebase (see CA-PAD-013). The tenant-aware schema is still built from CA-MS-03, so multi-tenancy is not a retrofit.

**Dependency.** CA-P2-001/D2 must be decided before CA-REL-2 ([CA-OQ-001](RISK-REGISTER.md)).

## <a id="pad-015"></a>CA-PAD-015: Human identity and authorization

**Disposition (2026-12-09, owner):** Deferred to CA-MS-11. [Record](../platform/ca-ms-01/dispositions.md#architecture).

**Recommendation.**
- OIDC sign-in from CA-REL-3 (CA-MS-32, single-tenant); SAML 2.0 and SCIM provisioning in the enterprise track (CA-REL-6).
- Authorization is role-based with resource scopes (organization, tenant, environment, provider account, report, investigation).
- Today's per-run explicit grants are extended as the most specific scope.
- Approvals for remediation are a separate permission that cannot be granted by a role that can author the plan being approved (separation of duties).
- Local accounts: for bootstrap; for interactive users in the private alpha (CA-REL-2), before OIDC exists, as individual named accounts with mandatory MFA ([CA-PRQ-ENT-002](PRODUCT-REQUIREMENTS.md)); from CA-REL-3, break-glass administration only, with MFA.

**Alternatives.** An external authorization service (for example an OpenFGA or Cedar-based service) is deferred to the CA-PAD-016 trigger.

## <a id="pad-016"></a>CA-PAD-016: Policy evaluation

**Disposition (2026-12-09, owner):** Approved: deterministic rule format; authorization engine deferred. [Record](../platform/ca-ms-01/dispositions.md#architecture).

**Context.** Compliance, governance, remediation pre-authorization and access control all need policy evaluation.

**Alternatives.**
1. **In-house typed rule format.** Versioned JSON or declarative rules evaluated deterministically by the engine. Consistent with the existing catalog approach, but the language has to be maintained.
2. **OPA/Rego.** Widely used, but a general-purpose language that is harder to analyse for termination and side effects, and a separate runtime.
3. **Cedar.** Analysable, designed for authorization, but less established for compliance rules.

**Recommendation.** 1 for compliance and posture rules, which are data checks with evidence citations. Re-evaluate 3 for authorization and remediation pre-authorization in CA-MS-21, when attribute-based policies exceed what role plus scope can express. Every policy is versioned, and every result cites the policy version and the evidence.

## <a id="pad-017"></a>CA-PAD-017: Metrics, logs and traces

**Disposition (2026-12-09, owner):** Approved: integration direction; adapter specifics deferred. [Record](../platform/ca-ms-01/dispositions.md#architecture).

**Alternatives.**
1. **Ingest and store all telemetry.** This makes the product an observability backend: very high cost and outside the wedge.
2. **Query customers' existing systems** (Prometheus, CloudWatch, Azure Monitor, Google Cloud Monitoring, Loki, Elasticsearch, OpenTelemetry backends) through adapters with allowlisted, bounded queries. Results are stored only as derived, minimized evidence observations with provenance.

**Recommendation: 2.** This extends the Phase 1 design (allowlisted Prometheus and Loki queries), which was never implemented. Anomaly detection runs over derived series kept for bounded windows ([INTELLIGENCE-ARCHITECTURE](INTELLIGENCE-ARCHITECTURE.md)).

## <a id="pad-018"></a>CA-PAD-018: Search, retrieval and vectors

**Disposition (2026-12-09, owner):** Approved. [Record](../platform/ca-ms-01/dispositions.md#architecture).

**Recommendation.**
- PostgreSQL full-text and trigram search for inventory and evidence.
- No vector database.
- If AI retrieval later needs embeddings, evaluate the `pgvector` extension inside the same database before any separate vector store, subject to licence and dependency review.
- Embeddings are derived data and never evidence.

**Review triggers.** Measured retrieval quality or latency failing the CA-MS-17 budget.

## <a id="pad-019"></a>CA-PAD-019: Initial multi-cloud MVP scope

**Disposition (2026-12-09, owner):** Approved: option 2. [Record](../platform/ca-ms-01/dispositions.md#architecture).

**Context.** The MVP must be useful and must not require the whole vision.

**Alternatives.**
1. **Kubernetes plus AWS only.** Smallest scope, but it is single-cloud, not multi-cloud.
2. **Kubernetes plus AWS plus Azure:**
   - a bounded resource set: compute, networking, load balancing, managed Kubernetes, managed databases, serverless functions, identity metadata, storage metadata;
   - change history;
   - a dependency graph;
   - change-centric RCA;
   - an RCA report.
3. **Kubernetes plus all three hyperscalers.** Broad, but too much adapter work before validation.

**Recommendation: 2**, with GCP as an optional capability (CA-REL-5). The provider order (AWS first, Azure second, GCP third) is proposed owner decision [CA-OD-001](OWNER-DECISIONS.md), which answers [CA-OQ-002](RISK-REGISTER.md) if approved. The MVP's investigative wedge is **change-induced incidents**: "what changed, where, and did it cause this?". That is the natural extension of the existing mechanisms and the most evidence-tractable class of cloud incident.

## <a id="pad-020"></a>CA-PAD-020: Hosting of the SaaS control plane

**Disposition (2026-12-09, owner):** Deferred to CA-MS-12. [Record](../platform/ca-ms-01/dispositions.md#architecture).

**Alternatives.**
1. Kubernetes from day one.
2. Plain VMs or a managed container service, with infrastructure as code.
3. Fully serverless.

**Recommendation: 2 for AU4 Labs dedicated deployments (CA-REL-2 to CA-REL-4) and for hybrid SaaS when it is built (CA-REL-5).** The process roles in CA-PAD-002 are few, and a managed PostgreSQL service plus a small number of container services is simpler to secure and operate. Kubernetes hosting is reconsidered when the number of process roles, tenants in silo mode, or regional deployments makes orchestration pay for itself. The self-hosted distribution ships container images plus a Helm chart and a single-VM installer, because customers will run it on Kubernetes regardless (CA-MS-21).

## <a id="pad-021"></a>CA-PAD-021: Documentation and identifier governance

**Disposition (2026-12-09, owner):** Approved as written. [Record](../platform/ca-ms-01/dispositions.md#architecture).

**Recommendation.**
- `docs/product/` holds the product-level blueprint. Phase and work-item records under `docs/phase2/` and earlier stay authoritative for their own scope and are never rewritten to match it.
- New identifiers use the prefixes in the [README](README.md).
- Each milestone's records live under a new `docs/platform/<milestone>/` directory when that milestone is authorized.
- Every status change in [FEATURE-CATALOG](FEATURE-CATALOG.md) and [CURRENT-STATE](CURRENT-STATE.md) cites the commit or record that justifies it.
- `docs/product` stays a living source of truth: no milestone is complete until MASTER-ROADMAP, FEATURE-CATALOG, CURRENT-STATE and TRACEABILITY are updated, and PROVIDER-COVERAGE, DECISION-REGISTER and RISK-REGISTER where applicable; every implementation PR names its milestone, feature IDs, applicable requirements, verification evidence and remaining limitations ([README](README.md#documentation-lifecycle)).
