# Security architecture

**Status: PROPOSED.** This document has two parts:
- **Part A** is the security of the platform itself.
- **Part B** is security posture, misconfiguration and compliance as product capabilities.

The existing [threat model](../security/threat-model.md) (CA-THREAT-S/T/R/I/D/E-001) and [risk register](../security/risk-register.md) (CA-RISK-001 to 011) stay authoritative for the investigation engine. The [Phase 1C security design](../architecture/phase1c/security.md) (TB0 to TB5, F1 to F16) stays the detailed design of the single-cluster core. **No security control here is claimed as implemented unless [CURRENT-STATE](CURRENT-STATE.md) says so.** No security specialist has reviewed this document; S2 acceptance is still pending.

# Part A: platform security

## A1. Security objectives

1. Customer infrastructure is never modified except by the remediation plane under an approval bound to the exact change.
2. No component that handles untrusted input (adapters, parsers, AI, renderers) holds credentials beyond its own narrow need.
3. Tenant data is isolated logically, cryptographically and in access control.
4. Every security-relevant action is attributable and recorded in an append-only audit log.
5. Secrets and credentials are never collected, stored in the core database, sent to a model, or included in a report.
6. Supply-chain integrity extends the existing digest pinning, SBOM and allowlists to every shipped artifact.

## A2. Product trust boundaries

```mermaid
flowchart TB
  subgraph PTB0[PTB-0 Users, administrators, approvers]
    U[Browser or API client]
  end
  subgraph PTB1[PTB-1 Experience edge]
    WAF[TLS termination, rate limits] --> APIX[API and UI]
  end
  subgraph PTB2[PTB-2 Control plane]
    CP[Identity, scheduler, policy, audit]
  end
  subgraph PTB3[PTB-3 Acquisition sandboxes]
    AD[Adapter per sandbox]
    CB[Credential broker]
  end
  subgraph PTB4[PTB-4 Customer environments, untrusted sources]
    CLOUD[Cloud provider APIs]
    K8S[Clusters, hosts]
    EDGE[Edge collector or agent]
  end
  subgraph PTB5[PTB-5 Evidence and data plane]
    DB[(PostgreSQL, RLS, append-only)]
    OBJ[(Object store, encrypted)]
  end
  subgraph PTB6[PTB-6 Trusted analysis]
    ENG[Engine, evaluators, validators, report builder]
  end
  subgraph PTB7[PTB-7 Untrusted AI and rendering sandboxes]
    GW[Model gateway] --> MR[Model routes]
    RND[Renderers]
  end
  subgraph PTB8[PTB-8 Remediation plane, separate deployment]
    EXE[Approval and executor]
  end
  subgraph PTB9[PTB-9 External services, disabled by default]
    EXT[External model providers, notification and ticketing services]
  end
  U --> WAF
  APIX --> CP
  CP --> AD
  CB -.short-lived read.-> AD
  AD --> CLOUD & K8S
  EDGE --> APIX
  AD --> DB
  DB --> ENG
  ENG -->|minimized view| GW
  MR -.approved routes only.-> EXT
  ENG --> RND
  CP --> EXE
  EXE -.plan-scoped write.-> CLOUD & K8S
```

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
| PTB-7 → PTB-9 | Default deny; only routes with a CA-DEC-004 approval; per-tenant opt-in | TB4 → TB5 |
| PTB-2 → PTB-8 | Only approved plans with a valid approval bound to the plan digest; separate deployment and identity | No Phase 1C equivalent: remediation was out of scope |
| PTB-8 → PTB-4 | Plan-scoped, short-lived write credentials; precondition checks; emergency stop | No Phase 1C equivalent |

## A3. Identity and access

- **Human identity.** OIDC; SAML and SCIM for enterprise; MFA required for administrator and approver roles (CA-PAD-015).
- **Authorization.** Role plus scope, enforced in the API and again by row-level security in the database. Separation of duties: plan authors cannot approve their own plans; tenant administrators cannot read audit logs they are not entitled to; AU4 Labs operators get no customer data access by default (break-glass with customer-visible audit).
- **Service identity.** Each process role has its own database role (extending the ten existing least-privilege roles) and its own workload identity. No shared superuser at runtime, as today.
- **Provider credentials.** Only via the credential broker (CA-PAD-009). Read and write identities are distinct principals in the customer's cloud. Customers can see and revoke them.

## A4. Data protection

| Control | Design |
|---|---|
| Minimization at source | Adapter field allowlists and sensitive-field registry; free text dropped unless needed (extends `collector/project.py`) |
| Encryption in transit | TLS 1.2+ everywhere, including the database connection (today loopback only, no TLS) |
| Encryption at rest | Database and object-store encryption; per-tenant envelope keys for payloads and reports; customer-managed keys for enterprise |
| Secrets | Never collected; canary scans on every output path (extends T6 and CA-TEST-SEC-005) |
| Retention and deletion | Retention classes per data type; tenant deletion with verification; tombstones (extends CA-DEC-005) |
| Residency | Region-pinned tenants; no cross-region replication without opt-in |
| AI egress | Default deny; CA-DEC-004 approvals; per-tenant opt-in |

## A5. Integrity and audit

- **Evidence integrity.** Content digests, append-only tables, forbid-mutation triggers, sealed manifests and verify-on-read, all extended to every tenant. These detect tampering; digests are not signatures (CA-DEC-002).
- **Signed results** for reports and remediation plans: a platform signing key held in a KMS signs report and plan digests, so exported artifacts can be verified outside the platform.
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
- external penetration tests before CA-REL-2 (single-tenant) and before multi-tenant availability (CA-REL-3);
- a vulnerability disclosure policy and security contact before any external user (today SECURITY.md has none).

## A7. Security gates by release

| Release | Gate (all must hold; none may be claimed before evidence exists) |
|---|---|
| CA-REL-1 | Threat model for adapters, broker and graph; permission tests for every adapter in AU4 Labs sandbox accounts; no Critical or High open findings |
| CA-REL-2 | External penetration test (single-tenant); data handling agreement template; disclosure policy; incident response runbook |
| CA-REL-3 | Tenant isolation test suite in CI; external penetration test for multi-tenancy; AI gateway red-team tests if any AI route is enabled |
| CA-REL-4 | SOC 2 Type I readiness (an audit, not a claim, before it is completed); DR test; key rotation; security review of all exports |
| CA-REL-7 | Dedicated remediation threat model; independent security review; red-team exercise of the approval and execution path; emergency stop drills |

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

New platform threats are in the [risk register](RISK-REGISTER.md) (CA-PRISK-001 to 008).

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
| Baseline misconfiguration rules (public exposure, encryption off, overly broad network rules, logging disabled, IAM wildcards) for MVP categories | CA-REL-3 | Deterministic, with citations |
| Ingestion of provider security findings (AWS Security Hub, Microsoft Defender for Cloud, Google Security Command Center) as evidence | CA-REL-4 | Findings are evidence about a resource, not product findings |
| Benchmark packs (CIS for AWS, Azure, GCP, Kubernetes) | CA-REL-4 | Licence review of benchmark content required ([CA-OQ-008](RISK-REGISTER.md)) |
| Compliance framework mappings and assessments; evidence export for auditors | CA-REL-5 | No attestation claims |
| Organization-level governance: policies across accounts, tag governance, guardrail drift | CA-REL-5 | — |
| Attack-path analysis over the graph (exposure plus permissions plus vulnerable resource) | CA-REL-6 | Graph traversal bounded; inferred edges never used |

## B3. Claim policy for security and compliance

The product reports **findings and evidence**. It never states that a customer "is compliant" or "is secure", and never states that a framework is fully covered, unless every control in that framework's mapping is implemented and verified ([VALIDATION-STRATEGY](VALIDATION-STRATEGY.md)).
