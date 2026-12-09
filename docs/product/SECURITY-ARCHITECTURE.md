# Security architecture

**Status: PROPOSED.** This document has two parts:
- **Part A** is the security of the platform itself.
- **Part B** is security posture, misconfiguration and compliance as product capabilities.

The existing [threat model](../security/threat-model.md) (CA-THREAT-S/T/R/I/D/E-001) and [risk register](../security/risk-register.md) (CA-RISK-001 to 011) stay authoritative for the investigation engine. The [Phase 1C security design](../architecture/phase1c/security.md) (TB0 to TB5, F1 to F16) stays the detailed design of the single-cluster core. **No security control here is claimed as implemented unless [CURRENT-STATE](CURRENT-STATE.md) says so.** No security specialist has reviewed this document; S2 acceptance is still pending.

# Part A: platform security

## A1. Security objectives

1. Customer infrastructure is never modified except by the remediation plane under an approval bound to the exact change. Until CA-REL-8 there is no write path at all: the existing read-only implementation boundary (CA-FR-014, CA-SEC-001, CA-SEC-002) holds for every component.
2. No component that handles untrusted input (adapters, parsers, AI, renderers) holds credentials beyond its own narrow need. **AI components hold no cloud or cluster credentials of any kind, and never hold write authority** (CA-PRQ-PRN-003).
3. Tenant data is isolated in layers (§A2.1): logically, cryptographically and in access control, across every place tenant data exists.
4. Every security-relevant action is attributable and recorded in an append-only audit log.
5. Secrets and credentials are never collected, stored in the core database, sent to a model, or included in a report. Read-only access is not assumed to be harmless: provider responses to permitted read operations can still contain sensitive values (§A4.1).
6. Supply-chain integrity extends the existing digest pinning, SBOM and allowlists to every shipped artifact.

## A2. Product trust boundaries

```mermaid
flowchart TB
  subgraph PTB0["PTB-0 Users, administrators, approvers"]
    U["Browser or API client"]
  end
  subgraph PTB1["PTB-1 Experience edge"]
    APIX["TLS, rate limits, API and UI"]
  end
  subgraph PTB2["PTB-2 Control plane"]
    CP["Identity, scheduler, policy, audit, integrations"]
  end
  subgraph PTB3["PTB-3 Acquisition sandboxes"]
    CB["Credential broker"]
    AD["Adapter, one per sandbox"]
  end
  subgraph PTB4["PTB-4 Customer environments, untrusted"]
    PROV["Provider APIs, clusters, hosts"]
    EDGE["Edge collector or agent"]
  end
  subgraph PTB5["PTB-5 Evidence and data plane"]
    DB[("PostgreSQL: tenant keys, RLS, append-only")]
    OBJ[("Object store: per-tenant keys")]
  end
  subgraph PTB6["PTB-6 Trusted analysis"]
    ENG["Engine, evaluators, validators, report builder"]
  end
  subgraph PTB7["PTB-7 Untrusted sandboxes, no credentials"]
    GW["Model gateway and routes"]
    RND["Renderers, no network"]
  end
  subgraph PTB8["PTB-8 Remediation plane, CA-REL-8 only"]
    EXE["Approval check and executor"]
  end
  subgraph PTB9["PTB-9 External services, default deny"]
    EXT["Approved model providers and approved notification destinations"]
  end
  U -->|authenticated| APIX
  APIX -->|authorized, tenant from session| CP
  CP -->|job with declared scope| CB
  CB -.->|short-lived read credential| AD
  AD -->|allowlisted reads| PROV
  EDGE -->|outbound mTLS| APIX
  AD -->|validated batches via ingest| DB
  DB ---|digests verified on read| OBJ
  DB -->|verify on read| ENG
  ENG -->|minimized view| GW
  GW -.->|approved routes and tenant opt-in only| EXT
  ENG -->|signed document| RND
  RND -->|files for the signed manifest| OBJ
  CP -.->|signed, administrator-approved| EXT
  CP -->|approved plan| EXE
  EXE -.->|plan-scoped write| PROV
```

The diagram shows every permitted crossing; anything not drawn is denied. There is no edge from PTB-7 (AI and renderers) to PTB-3, PTB-4 or PTB-8, and no edge from PTB-7 to PTB-9 except through the model gateway's approved routes. Renderers have no network at all. Dotted edges carry credentials or leave the platform, and need an explicit grant each time.

| Boundary | Crossing rule | Maps to Phase 1C |
|---|---|---|
| PTB-0 → PTB-1 | Authenticated (OIDC or SAML; API tokens hashed at rest, as today); MFA for administrators and approvers | TB0 |
| PTB-1 → PTB-2 | Authorization by role and scope on every request; tenant bound from the session, never from the request body | TB0, TB3 |
| PTB-2 → PTB-3 | Jobs carry tenant, binding and declared scope; the broker issues credentials only for that scope | TB2 |
| PTB-3 → PTB-4 | Allowlisted read operations only; outbound to provider endpoints only; responses treated as hostile | TB1 |
| PTB-4 → PTB-1 (edge) | Edge and agent outbound only, mTLS, enrolled identity, signed binaries | TB1, TB2 |
| PTB-3 → PTB-5 | Validated batches only, through ingest; registry-bound identity; insert-only roles | TB2 → TB3 |
| PTB-5 → PTB-6 | Read views only; verify-on-read; results write-once | TB3 |
| PTB-6 → PTB-7 | Minimized, redacted, typed inputs; outputs validated before use | TB3 → TB4 |
| PTB-7 → PTB-9 | Default deny; only routes with a CA-DEC-004 approval and the tenant's explicit opt-in (CA-OD-004) | TB4 → TB5 |
| PTB-6 → PTB-7 (renderers) | Signed canonical document only; renderer has no network and no credentials | No Phase 1C equivalent: export was JSON or inert text |
| PTB-7 → PTB-5 (renderers) | Rendered files only; their hashes go into an export manifest signed outside the sandbox | No Phase 1C equivalent |
| PTB-2 → PTB-9 (notifications) | Alert notifications, webhooks and integrations only to destinations a tenant administrator approved; signed; no evidence content beyond the notification policy | No Phase 1C equivalent |
| PTB-2 → PTB-8 | Only approved plans with a valid approval bound to the plan digest; separate deployment and identity | No Phase 1C equivalent: remediation was out of scope |
| PTB-8 → PTB-4 | CA-REL-8 only. Plan-scoped, short-lived write credentials; precondition checks; emergency stop with stated limits | No Phase 1C equivalent |

### <a id="tenant-isolation"></a>A2.1 Tenant isolation is layered

Row-level security in PostgreSQL is **one** isolation layer, not the tenant boundary. Tenant data also lives in queues, caches, object storage, rendered reports, logs, metrics, traces, AI gateway logs and outbound integrations, and each needs its own control. The tenant boundary is the sum of these layers:

| Layer | Where tenant data exists | Control | Verified by |
|---|---|---|---|
| Session | Authenticated request | Tenant bound from the authenticated session, never from request parameters | API authorization tests |
| API | Every route | Role and scope check on every request | Authorization matrix |
| Database | All data-plane tables | Tenant key on every row; RLS policies for every runtime role; no runtime role bypasses RLS | RLS tests per role |
| Queues and jobs | PostgreSQL queue, any future broker | Tenant key on every job; workers set the tenant context from the job, verified against the binding | Cross-tenant job injection tests |
| Caches | In-process and any shared cache | Keys namespaced by tenant; no cross-tenant cache entries; cache flushed on tenant deletion | Cache key tests |
| Object storage | Raw payloads, reports, exports | Per-tenant prefixes and per-tenant envelope keys; signed URLs scoped to one object and short-lived | Access tests with another tenant's URL |
| Reports | Documents, files, manifests | Tenant ID in the signed document; read-time authorization for downloads | Report access tests |
| Logs, metrics, traces | Platform observability | No customer content in logs; tenant ID as a label only; operator access audited | Log scanners |
| AI gateway | Prompts, responses, logs (CA-REL-5 onwards) | Per-tenant route allowlists and opt-in; per-tenant log partitions; no cross-tenant context | Gateway tests |
| Integrations | Webhooks, tickets, notifications | Destinations configured per tenant by its administrator; signatures per tenant secret | Integration tests |
| Encryption | All of the above at rest | Per-tenant data keys; customer-managed keys for enterprise | Key revocation test |
| Deployment | Dedicated or silo | One tenant per deployment for single-tenant and silo modes | Deployment tests |

In single-tenant self-hosted and AU4 Labs dedicated deployments (CA-REL-2 to CA-REL-4), the deployment itself is the primary boundary. The layered controls are still built from CA-MS-03, so that multi-tenant SaaS (CA-MS-18) does not need a retrofit. Multi-tenant availability requires the full isolation suite (CA-FEAT-PSEC-003) and an external penetration test.

## A3. Identity and access

- **Human identity.** OIDC; SAML and SCIM for enterprise; MFA required for administrator and approver roles (CA-PAD-015).
- **Authorization.** Role plus scope, enforced in the API and again by row-level security in the database. Separation of duties: plan authors cannot approve their own plans; tenant administrators cannot read audit logs they are not entitled to; AU4 Labs operators get no customer data access by default (break-glass with customer-visible audit).
- **Service identity.** Each process role has its own database role (extending the ten existing least-privilege roles) and its own workload identity. No shared superuser at runtime, as today.
- **Provider credentials.** Only via the credential broker (CA-PAD-009). Read and write identities are distinct principals in the customer's cloud. Customers can see and revoke them.
- **AI identity.** The model gateway and model routes have no provider identity, no database role beyond reading the minimized view they are given, and no tool that changes anything. A model's output can never become an approval, a credential request or an execution.

### A3.1 Three separate controls on adapters

Adapter safety rests on three controls that are designed, implemented and tested separately, because each catches failures the others miss:

| Control | Question it answers | Enforced by | Failure it catches |
|---|---|---|---|
| **Authorization** | What may this identity do in the customer's environment? | The customer's IAM or RBAC, using the published least-privilege template | An over-broad role; an operation the adapter should never be able to call |
| **Operation allowlist** | Which operations does the adapter call? | The adapter manifest, checked by the platform and in the adapter sandbox's egress policy | A code change that calls an operation the role happens to allow, including secret-returning reads |
| **Data minimization** | Which fields of a permitted response are kept? | Field allowlists and the sensitive-field registry, applied inside the adapter sandbox before data leaves it | Sensitive values returned by an allowed read, such as environment variables, user data, connection strings or tags containing personal data |

A test suite proves each one independently: permission tests with real identities (authorization), manifest and egress tests (allowlist), and canary-value tests on recorded responses (minimization).

## A4. Data protection

| Control | Design |
|---|---|
| Minimization at source | Adapter field allowlists and sensitive-field registry; free text dropped unless needed (extends `collector/project.py`, which already projects ConfigMaps to declared numeric keys) |
| Encryption in transit | TLS 1.2+ everywhere, including the database connection (today loopback only, no TLS) |
| Encryption at rest | Database and object-store encryption; per-tenant envelope keys for payloads and reports; customer-managed keys for enterprise |
| Secrets | Never collected; canary scans on every output path (extends T6 and CA-TEST-SEC-005) |
| Retention and deletion | Retention classes per data type; tenant deletion with verification; tombstones (extends CA-DEC-005) |
| Residency | Region-pinned tenants; no cross-region replication without opt-in |
| AI egress | Default deny; CA-DEC-004 approvals; per-tenant opt-in |

### A4.1 Sensitive data in read-only responses

Read-only is not the same as harmless. Responses to operations that only read can contain sensitive data, for example:
- instance or container environment variables and user-data scripts that embed passwords or tokens;
- function configuration with connection strings;
- resource tags and descriptions with names, email addresses or ticket text;
- audit-log entries with user principals, source IPs and request parameters;
- Kubernetes objects with inline credentials in annotations or arguments.

So every adapter: excludes operations whose purpose is to return secret values (for example secret-value reads, key-listing actions); minimizes fields inside its sandbox before data reaches the core; runs canary-secret tests on recorded responses for every permitted operation; and treats metadata as potentially personal data for retention and residency. A permitted read operation is not evidence that its response is safe to store.

## A5. Integrity and audit

- **Evidence integrity.** Content digests, append-only tables, forbid-mutation triggers, sealed manifests and verify-on-read, all extended to every tenant. These detect tampering; digests are not signatures (CA-DEC-002).
- **Signed results** for reports and remediation plans: a platform signing key held in a KMS signs report documents, export manifests and plan digests, so exported artifacts can be verified outside the platform ([REPORTING-ARCHITECTURE](REPORTING-ARCHITECTURE.md) §4).
- **Audit log.** Append-only, tenant-scoped, covering:
  - authentication and authorization decisions;
  - configuration changes;
  - credential issuance;
  - investigations;
  - report exports;
  - AI route use;
  - plan approvals and executions.

  It is hash-chained, and anchored periodically, as the product kit's attempt log already is.

## A6. Secure development and supply chain

Extending the existing controls (SHA-pinned actions, image digests, hash-locked dependencies, SBOM, import allowlist, secret-pattern scans):
- per-tier dependency allowlists (CA-PAD-003);
- licence review before use, completing CA-P2-001/D7;
- advisory scanning, completing CA-P2-001/D6;
- build provenance and artifact signing (CA-P2-001/D9; for example SLSA provenance via GitHub artifact attestations or Sigstore);
- signed container images and agent binaries;
- code review with two people for security-sensitive paths once a second engineer exists (CA-DEC-008);
- threat model updates at every milestone that crosses a new boundary;
- external penetration tests before CA-REL-2 (single-tenant) and before multi-tenant availability (CA-MS-18, CA-REL-5);
- a vulnerability disclosure policy and security contact before any external user (today SECURITY.md has none).

## A7. Security gates by release

| Release | Gate (all must hold; none may be claimed before evidence exists) |
|---|---|
| CA-REL-1 | Threat model for adapters, broker, graph, alert intake and renderer; authorization, allowlist and minimization tests for every adapter in AU4 Labs sandbox accounts; network-denied render test; no Critical or High open findings |
| CA-REL-2 | External penetration test (single-tenant); data handling agreement template; disclosure policy; incident response runbook; report retention, revocation and deletion working |
| CA-REL-3 | OIDC, RBAC and MFA authorization tests; pilot data handling terms |
| CA-REL-4 | SOC 2 Type I readiness (an audit, not a claim, before it is completed); DR test; key rotation; security review of all exports |
| CA-REL-5 multi-tenant SaaS (CA-MS-18) | Isolation suite covering every layer in §A2.1, in CI; external penetration test for multi-tenancy |
| CA-REL-5 AI (CA-MS-17) | AI gateway red-team tests; CA-DEC-004 approval and tenant opt-in for any external route |
| CA-REL-8 | Dedicated remediation threat model; independent security review; red-team exercise of the approval and execution path; emergency-stop and rollback drills that test the limits stated in [REMEDIATION-ARCHITECTURE](REMEDIATION-ARCHITECTURE.md) §4.1 |

These gates sit beside the S1 and S2 security release blockers of the 007c protocol, which stay unchanged for that evaluation.

## A8. Mapping of existing threats

| Existing threat | Platform-scale extension |
|---|---|
| CA-THREAT-S-001 forged source or evidence identity | Registry-bound identity per adapter binding; enrolled edge identities; per-tenant identity scoping |
| CA-THREAT-T-001 altered fixture, truth, rule or scorer | Versioned catalogs, policies and templates; signed reports and plans |
| CA-THREAT-R-001 unreconstructable history | Platform audit log; result pins to every version |
| CA-THREAT-I-001 credential or secret leak | Credential broker; never collecting secrets; canary scans; AI egress default deny |
| CA-THREAT-D-001 unbounded telemetry or model latency | Adapter bounds; per-tenant budgets; gateway budgets |
| CA-THREAT-E-001 injection or forged approval | Typed AI outputs; approval bound to plan digest; separation of duties |

New platform threats are in the [risk register](RISK-REGISTER.md) (CA-PRISK-001 to 008, and CA-PRISK-022 for sensitive data in read-only responses).

# Part B: posture, misconfiguration and compliance capabilities

## B1. Model

- **Controls catalog** (`ca-controls/<version>`): each control has:
  - an ID;
  - a description;
  - the resource types and native fields it reads;
  - a deterministic rule (CA-PAD-016);
  - a severity and rationale;
  - framework mappings (CIS Benchmarks, NIST SP 800-53, ISO/IEC 27001 Annex A, SOC 2 criteria, PCI DSS, HIPAA safeguards; mappings are informational and versioned);
  - a remediation action type, if any.
- **Evaluation.** A finding is a rule result over resource snapshots at a time, citing the evidence and the control version. Rules that cannot read a required field return "not evaluated" with the reason. They never return "pass".
- **Exceptions.** Accepted risks and suppressions are records with an owner, reason, scope and expiry, and are audited.
- **Assessments.** A compliance assessment is a frozen, sealed evaluation of a control set over a scope and time, reproducible from evidence. It is evidence *for* an auditor, never a certification.

## B2. Capabilities by release

| Capability | Release | Notes |
|---|---|---|
| Baseline misconfiguration rules (public exposure, encryption off, overly broad network rules, logging disabled, IAM wildcards) for MVP categories | CA-REL-5 (CA-MS-15) | Deterministic, with citations |
| Ingestion of provider security findings (AWS Security Hub, Microsoft Defender for Cloud, Google Security Command Center) as evidence | CA-REL-5 (CA-MS-15) | Findings are evidence about a resource, not product findings |
| Benchmark packs (CIS for AWS, Azure, GCP, Kubernetes) | CA-REL-5 (CA-MS-15) | Licence review of benchmark content required ([CA-OQ-008](RISK-REGISTER.md)) |
| Compliance framework mappings and assessments; evidence export for auditors | CA-REL-6 (CA-MS-22) | No attestation claims |
| Organization-level governance: policies across accounts, tag governance, guardrail drift | CA-REL-6 (CA-MS-22) | — |
| Attack-path analysis over the graph (exposure plus permissions plus vulnerable resource) | CA-REL-7 (CA-MS-25) | Graph traversal bounded; inferred edges never used |

## B3. Claim policy for security and compliance

The product reports **findings and evidence**. It never states that a customer "is compliant" or "is secure", and never states that a framework is fully covered, unless every control in that framework's mapping is implemented and verified ([VALIDATION-STRATEGY](VALIDATION-STRATEGY.md)).
