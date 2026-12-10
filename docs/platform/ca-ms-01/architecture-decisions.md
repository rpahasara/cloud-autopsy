# CA-MS-01 review of platform architecture decisions CA-PAD-001 to 021 (proposed)

**Status: DISPOSITIONED (2026-12-09); integrated (PR #56, `e98b59e`).** The owner recorded a disposition for all 21 decisions in the CA-MS-01 Stage 1 GO, following these recommendations ([Stage 1 dispositions](dispositions.md#architecture)). Every specialist condition below is preserved. The review text is kept as originally proposed: It re-reads each decision in the [decision register](../../product/DECISION-REGISTER.md) against `main` at `aa974a3` and the [product requirements](../../product/PRODUCT-REQUIREMENTS.md), and recommends a disposition. Not every decision is recommended for approval now: some are split, and some deferred to the milestone that first needs them.

**Disposition vocabulary.**
- **Approve:** accept the recommended option as the governing decision.
- **Approve, security acceptance pending:** the owner approves the design direction; the decision cannot be relied on as a security control, and the milestones it gates stay blocked, until the security reviewer (unappointed) records acceptance.
- **Split:** approve the named part now; defer the rest.
- **Defer:** no disposition now; decide at the named milestone's GO. Nothing earlier depends on it.

**Authorities.** "Owner" means the product owner acting as product, requirements and architecture authority, as proposed in the [authority register](authority-register.md). "Security reviewer", "licensing reviewer" and "independent architecture reviewer" are **unappointed**; a decision that needs one stays conditional.

## <a id="summary"></a>1. Summary, in priority order

Priority 1 decisions are cited by CA-MS-01, CA-MS-03 or CA-MS-04 ([MASTER-ROADMAP](../../product/MASTER-ROADMAP.md)). Priority 2 are needed by CA-REL-1. Priority 3 are needed later.

| ID | Subject | Pri. | Recommended disposition | Option | Owner alone sufficient? | First blocked milestone |
|---|---|---|---|---|---|---|
| [001](#pad-001) | Universal vision; charter amendment | 1 | Approve | 2 | Yes | CA-MS-01 |
| [002](#pad-002) | Architecture style | 1 | Approve | C | Yes, for internal engineering | CA-MS-03 |
| [003](#pad-003) | Language and dependency policy | 1 | Approve in principle | 3 | Framework yes; each licence or new dependency no | CA-MS-03 |
| [004](#pad-004) | Universal resource model | 1 | Approve | 3 | Yes, for internal synthetic scope | CA-MS-03 |
| [005](#pad-005) | Records, graph and history storage | 1 | Split: approve A, defer C | A | Yes | CA-MS-03 |
| [006](#pad-006) | Work distribution | 1 | Approve | 1 | Yes | CA-MS-03 |
| [008](#pad-008) | Provider adapter model | 1 | Approve | 2 | Protocol design yes; sandbox as a security control no | CA-MS-03 |
| [009](#pad-009) | Acquisition credentials | 1 | Approve, security acceptance pending | 2, with 3 available | **No** | CA-MS-04 |
| [013](#pad-013) | Multi-tenancy | 1 | Split: approve tenant key now; defer isolation model | Part of pool | Tenant key yes; isolation model no | CA-MS-03 |
| [014](#pad-014) | Deployment sequence | 1 | Approve | 3 | Yes; distribution terms need D2 | CA-MS-01 |
| [021](#pad-021) | Documentation governance | 1 | Approve | As written | Yes | CA-MS-01 |
| [010](#pad-010) | AI authority boundary | 2 | Approve, security acceptance pending | 2 | Direction yes; any route no | CA-MS-09 (no AI), CA-MS-17 |
| [012](#pad-012) | Report rendering | 2 | Split: approve canonical document; defer renderer | Canonical document | Yes | CA-MS-10 |
| [015](#pad-015) | Human identity and authorization | 2 | Defer to CA-MS-11 GO | — | No (security reviewer) | CA-MS-11 |
| [016](#pad-016) | Policy evaluation | 2 | Split: approve option 1 for rules; defer authorization engine | 1 | Yes | CA-MS-28 |
| [018](#pad-018) | Search and vectors | 2 | Approve | As written | Yes | CA-MS-08 |
| [019](#pad-019) | MVP multi-cloud scope | 2 | Approve | 2 | Yes | CA-MS-05 to 07 |
| [007](#pad-007) | Workflow orchestration | 3 | Defer to CA-MS-26 | — | — | CA-MS-26 |
| [011](#pad-011) | Remediation authority | 3 | Split: approve export-only first; defer execution plane | 3 | Export-only yes; execution no | CA-MS-31 |
| [017](#pad-017) | Metrics, logs and traces | 3 | Split: approve direction; defer adapter specifics to CA-MS-14 | 2 | Yes | CA-MS-14 |
| [020](#pad-020) | Control-plane hosting | 3 | Defer to CA-MS-12 GO | — | No (security baseline) | CA-MS-12 |

Tally: 10 approve (CA-PAD-003 in principle), 2 approve with security acceptance pending, 6 split (counting CA-PAD-017's direction-only approval), 3 deferred. **Recorded 2026-12-09:** the owner adopted each recommendation as stated, with CA-PAD-010 adding the condition to preserve provider-agnostic routing for local inference and separately approved external APIs, with no provider, route or egress authorized.

## 2. Decisions

### <a id="pad-001"></a>CA-PAD-001 Universal vision and charter amendment

- **Disposition:** Approve option 2: adopt the vision as a product document and amend the charter by an explicit recorded decision ([proposed charter amendment](charter-amendment.md)).
- **Rationale:** keeps the Phase 1 charter governing the existing engine and its evaluation (CA-P2-007c) until the amendment is approved, so the audit trail is intact.
- **Alternatives and trade-offs:** rewriting the charter (clearer, but silently re-scopes past approvals); vision as aspiration only (no governing scope).
- **Security implications:** scope grows by orders of magnitude; the amendment keeps every runtime permission unchanged until a milestone GO and the security architecture allow it.
- **Requirements:** CA-PRQ-PRN-001 to 006; CA-OBL-007.
- **Authority:** owner. **Owner alone sufficient:** yes, for direction and charter text. **Blocks:** CA-MS-01 acceptance.
- **Conditions and residual risk:** permanent exclusions written into the charter; a period with two scope documents (made explicit by the amendment).

### <a id="pad-002"></a>CA-PAD-002 Overall architecture style

- **Disposition:** Approve option C, a modular monolith with process separation along trust boundaries.
- **Rationale:** today's code is one package (`contracts`, `engine`, `db`, `collector`, `app`); C turns those into modules without rewriting them and isolates the risky roles (acquisition, intelligence, rendering, remediation).
- **Alternatives:** microservices (high cost and network surface); single process (untrusted parsers, AI and write authority share memory).
- **Security implications:** process boundaries become trust boundaries (PTB in [SECURITY-ARCHITECTURE](../../product/SECURITY-ARCHITECTURE.md)); they must be threat-modelled before they are relied on as controls (CA-MS-04).
- **Requirements:** CA-PRQ-ENB-001, CA-PRQ-PRN-003, CA-PRQ-PRN-007.
- **Authority:** owner (architecture leadership). **Owner alone sufficient:** yes for internal engineering; an independent architecture review is recommended before CA-REL-2. **Blocks:** CA-MS-03.
- **Residual risk:** module boundaries erode without enforced import rules (addressed by CA-FEAT-FND-007).

### <a id="pad-003"></a>CA-PAD-003 Language and dependency policy

- **Disposition:** Approve option 3 in principle: Python stays; core tier stays standard library plus the approved database driver; edge tiers may use vetted, hash-locked, licence-reviewed dependencies confined to their process role. The tier detail is the [proposed tiered dependency policy](dependency-policy.md).
- **Rationale:** matches the existing enforcement (`supply_chain.py` import allowlist with `allowed_paths`, hash-locked `requirements-db.txt`) and avoids hand-writing provider signing.
- **Alternatives:** standard library everywhere (very high effort, signing bugs); unrestricted dependencies (large supply-chain surface).
- **Security implications:** supply-chain risk contained by tier allowlists and isolation; requires advisory scanning (D6) and SBOMs.
- **Requirements:** CA-PRQ-ENT-008, CA-PRQ-ENB-001; CA-SEC-011; CA-OBL-008.
- **Authority:** owner for the framework; **licensing reviewer** for every licence; **security reviewer** for advisory services and any `runtime-shipped` component. **Owner alone sufficient:** for the framework only. **Blocks:** CA-MS-03 (prerequisite), CA-MS-04, CA-MS-06.
- **Conditions:** no new dependency is admitted by this approval; current dependencies keep their recorded statuses.

### <a id="pad-004"></a>CA-PAD-004 Universal resource model

- **Disposition:** Approve option 3: extend the evidence contracts with a versioned resource identity and type registry; observations stay the atomic facts.
- **Rationale:** keeps contract profiles 1 to 5 and all archived evidence byte-identical while generalizing beyond Kubernetes.
- **Alternatives:** replace the evidence model (loses verified contracts); adopt an external schema wholesale (none carries provenance and timestamp uncertainty).
- **Security implications:** tenant and provider qualification in identity prevents cross-scope collisions.
- **Requirements:** CA-PRQ-URM-001, 002, 005; CA-PRQ-PRN-007.
- **Authority:** owner. **Owner alone sufficient:** yes for internal synthetic scope; independent architecture review before identities carry external data (CA-REL-2). **Blocks:** CA-MS-03, CA-MS-08.
- **Relation:** extends, does not accept, CA-DEC-002 (Proposed).

### <a id="pad-005"></a>CA-PAD-005 System of record, graph and history

- **Disposition:** Split. Approve option A (PostgreSQL for records, relationships and temporal history; no graph database). Defer option C (object storage) to the first milestone that needs large artifacts (CA-MS-10 or CA-MS-16).
- **Rationale:** one trust zone, existing roles, triggers and verify-on-read; graph scale triggers are measurable.
- **Alternatives:** dedicated graph database (second store, dual-write, licensing).
- **Security implications:** none new for A; C needs its own encryption, retention and access policy.
- **Requirements:** CA-PRQ-URM-003, CA-PRQ-URM-006.
- **Authority:** owner. **Owner alone sufficient:** yes. **Blocks:** CA-MS-03, CA-MS-08.

### <a id="pad-006"></a>CA-PAD-006 Work distribution and event transport

- **Disposition:** Approve option 1: PostgreSQL job tables, transactional outbox, `LISTEN/NOTIFY`, behind a queue interface.
- **Rationale:** no new system; transactional with data; replaceable behind the interface.
- **Alternatives:** managed brokers per cloud (differ per deployment mode); Kafka or NATS (operational burden).
- **Security implications:** queue payloads inherit database access controls.
- **Requirements:** CA-PRQ-ENB-002.
- **Authority:** owner. **Owner alone sufficient:** yes. **Blocks:** CA-MS-03, CA-MS-28.

### <a id="pad-007"></a>CA-PAD-007 Long-running workflow orchestration

- **Disposition:** Defer to the CA-MS-26 GO, the first milestone that cites it. The existing run state machine (migration 0001) continues unchanged.
- **Rationale:** nothing before CA-REL-8 needs durable multi-step workflows; deciding now adds no information.
- **Alternatives (for later):** typed PostgreSQL state machines (recommended in the register); Temporal; provider-native workflows.
- **Security implications:** remediation auditability depends on the choice; decide alongside CA-PAD-011's execution plane.
- **Authority:** owner, with security reviewer at CA-MS-26.

### <a id="pad-008"></a>CA-PAD-008 Provider adapter model

- **Disposition:** Approve option 2: out-of-process adapters behind a versioned adapter protocol; third-party inventory engines only as coverage references.
- **Rationale:** confines each adapter's credentials and failures; the Kubernetes collector's bounds and allowlists become protocol features.
- **Alternatives:** in-process plugins (shared memory and credentials); embedding CloudQuery, Steampipe or Cartography (provenance, licence and scope control outside our contracts).
- **Security implications:** adapter sandbox (separate OS identity, no inbound network, outbound allowlist) is a security control and needs security review before an adapter handles real credentials.
- **Requirements:** CA-PRQ-ACQ-001, 003, 004; CA-PRQ-ENB-004, 005, 010.
- **Authority:** owner for protocol design; security reviewer for sandbox acceptance. **Owner alone sufficient:** for adapter protocol 0.1 in CA-MS-03 (local, Kubernetes, synthetic); not for any external adapter. **Blocks:** CA-MS-03, then CA-MS-05 to 07.

### <a id="pad-009"></a>CA-PAD-009 Credentials and identity for acquisition

- **Disposition:** Approve the design direction (option 2 by default, option 3 available), **security acceptance pending**.
- **Rationale:** no long-lived keys in the core database; per-job short-lived credentials; read and write principals distinct.
- **Alternatives:** customer-pasted long-lived keys (high risk); customer-run collector only (friction).
- **Security implications:** defines trust boundaries PTB-3 and PTB-8; errors here expose customer cloud estates. This is the highest-consequence Priority 1 decision.
- **Requirements:** CA-PRQ-ACQ-002, 005, 006; CA-PRQ-PRN-003; CA-PRQ-PSEC-004.
- **Authority:** owner **and security reviewer (unappointed)**. **Owner alone sufficient:** **no**. **Blocks:** CA-MS-04 acceptance; CA-MS-05, 06, 07, 14.
- **Residual risk:** until the reviewer is appointed, no real credential of any kind may be used by the product (unchanged from today).

### <a id="pad-010"></a>CA-PAD-010 AI authority and model boundary

- **Disposition:** Approve option 2 as the architectural constraint (AI proposes, deterministic validation decides, one gateway), **security acceptance pending**. No provider or route is selected.
- **Rationale:** restricts rather than enables; approving it now prevents designs that would later have to be undone.
- **Alternatives:** AI as investigator (contradicts evidence-first); no AI (forgoes the vision).
- **Security implications:** prompt injection and egress; every route still needs CA-DEC-004 approval plus tenant authorization (CA-OD-004).
- **Requirements:** CA-PRQ-PRN-002, CA-PRQ-AI-001 to 006.
- **Authority:** owner for the constraint; security reviewer for any route. **Blocks:** CA-MS-09 (which uses no AI), CA-MS-17.

### <a id="pad-011"></a>CA-PAD-011 Remediation authority

- **Disposition:** Split. Approve option 3 (export-only plans, no product write path) as the first step (CA-MS-31). Defer option 2 (separate execution plane) to CA-MS-26, which needs a dedicated threat model, independent security review and red-team testing.
- **Rationale:** the read plane can be built without anything a write plane would later undo; execution authority is the highest-risk capability.
- **Security implications:** export-only keeps the product without write credentials (CA-PRQ-PRN-003).
- **Requirements:** CA-PRQ-REM-001 to 008; CA-PRQ-PRN-003.
- **Authority:** owner for export-only; security reviewer, independent review and red team for execution. **Blocks:** CA-MS-31, CA-MS-26, CA-MS-27.

### <a id="pad-012"></a>CA-PAD-012 Report rendering

- **Disposition:** Split. Approve the canonical, versioned report document as the only source of every render. Defer the PDF renderer choice (sandboxed headless Chromium versus a PDF library) to CA-MS-10, where the footprint is measured.
- **Security implications:** inert exports; renderer without credentials or network.
- **Requirements:** CA-PRQ-RPT-001 to 004, 007.
- **Authority:** owner. **Owner alone sufficient:** yes for the canonical document; the renderer needs a licence review of the chosen binary. **Blocks:** CA-MS-10.

### <a id="pad-013"></a>CA-PAD-013 Multi-tenancy model

- **Disposition:** Split. Approve now: every new data-plane table carries a tenant key from the first platform migration (CA-PRQ-ENB-006). Defer the isolation model (pooled with row-level security, per-tenant keys, silo tier) to the CA-MS-18 GO.
- **Rationale:** the key is cheap now and expensive to retrofit; the isolation model matters only when more than one tenant shares a deployment, which CA-OD-005 excludes until CA-REL-5.
- **Security implications:** cross-tenant leakage (CA-PRISK-003) requires automated isolation tests and an external penetration test before shared tenancy.
- **Requirements:** CA-PRQ-ENB-006, CA-PRQ-ENT-001, CA-PRQ-ENT-011.
- **Authority:** owner for the key; security reviewer and external penetration test for the isolation model. **Blocks:** CA-MS-03 (key), CA-MS-18 (model).

### <a id="pad-014"></a>CA-PAD-014 Deployment sequence

- **Disposition:** Approve option 3: single-tenant deployments through CA-REL-4; hybrid SaaS as a gated option (CA-REL-5); enterprise HA and silo in CA-REL-6. Consistent with [CA-OD-005](owner-decisions.md#ca-od-005).
- **Security implications:** defers multi-tenant risk until value is shown.
- **Requirements:** CA-PRQ-ENT-006.
- **Authority:** owner. **Owner alone sufficient:** yes for the sequence; the commercial distribution terms depend on CA-P2-001/D2 (licensing reviewer). **Blocks:** CA-MS-12, 19, 30, 18.

### <a id="pad-015"></a>CA-PAD-015 Human identity and authorization

- **Disposition:** Defer to the CA-MS-11 GO. CA-MS-11 introduces the first API tokens; the identity design should be decided with the security reviewer then. Until then the existing loopback-only, explicit-grant model stays.
- **Requirements:** CA-PRQ-ENT-002, 009, 012, 013.
- **Authority:** owner and security reviewer. **Blocks:** CA-MS-11, CA-MS-32.

### <a id="pad-016"></a>CA-PAD-016 Policy evaluation

- **Disposition:** Split. Approve option 1 (in-house typed, versioned rule format) for health, change, posture and compliance rules, consistent with the existing mechanism catalog. Defer the authorization and remediation pre-authorization engine (Cedar evaluation) to CA-MS-21.
- **Requirements:** CA-PRQ-MON-003, CA-PRQ-SPM-001, CA-PRQ-GOV-001.
- **Authority:** owner. **Owner alone sufficient:** yes for rule format. **Blocks:** CA-MS-28, 09, 29.

### <a id="pad-017"></a>CA-PAD-017 Metrics, logs and traces

- **Disposition:** Approve the direction (query customers' existing observability; never become a telemetry store). Defer the per-backend adapter decisions to CA-MS-14.
- **Note:** this direction is consistent with the never-implemented Phase 1C Prometheus and Loki design ([Phase 1C addendum](../../architecture/phase1c/collection.md#as-implemented-2026-12-09)); it does not amend CA-DEC-001.
- **Requirements:** CA-PRQ-ACQ-010. **Authority:** owner. **Blocks:** CA-MS-14, CA-MS-24.

### <a id="pad-018"></a>CA-PAD-018 Search, retrieval and vectors

- **Disposition:** Approve: PostgreSQL full-text and trigram search; no vector database; `pgvector` evaluated first if embeddings are ever needed, subject to dependency review.
- **Requirements:** CA-PRQ-URM-007. **Authority:** owner. **Blocks:** CA-MS-08.

### <a id="pad-019"></a>CA-PAD-019 Initial multi-cloud MVP scope

- **Disposition:** Approve option 2: Kubernetes, AWS and Azure, a bounded resource set, change-centric RCA; GCP optional (CA-REL-5). Consistent with [CA-OD-001](owner-decisions.md#ca-od-001).
- **Requirements:** CA-PRQ-ACQ-008, CA-PRQ-INV-001. **Authority:** owner. **Blocks:** CA-MS-05 to 07, CA-MS-30.

### <a id="pad-020"></a>CA-PAD-020 Control-plane hosting

- **Disposition:** Defer to the CA-MS-12 GO (first dedicated deployment, CA-REL-2). The hosting choice is low-risk to defer and should be made with the security reviewer's hardening baseline.
- **Requirements:** CA-PRQ-ENT-006, 007, CA-PRQ-ENB-012. **Authority:** owner and security reviewer. **Blocks:** CA-MS-12, 19, 18.

### <a id="pad-021"></a>CA-PAD-021 Documentation and identifier governance

- **Disposition:** Approve as written. It is already practiced (CA-MS-00 records under `docs/platform/ca-ms-00/`, the documentation lifecycle).
- **Requirements:** CA-PRQ-PRN-006; CA-OBL-009. **Authority:** owner. **Blocks:** nothing further; formalizes current practice.
