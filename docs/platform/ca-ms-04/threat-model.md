# CA-MS-04 proposed platform threat model

**Activation (2026-12-10, CA-MS-04 P0): ACTIVE FOR INTERNAL SYNTHETIC ENGINEERING USE ONLY.** Under the CA-MS-04 GO, this model now guides internal engineering at F-2 Tier 1. The status line below is kept as written: the model is still **not reviewed by a security specialist**, and CA-PRQ-PSEC-001's acceptance criterion is still **not met**. The reconciliation of each finding against the implementation (reproduced defect, architectural limitation, mitigated, deferred requirement, incorrect, unverified hypothesis, future obligation), with threat, component, control, evidence and residual risk, is in the [implementation record §5](implementation-record.md#findings). The original DeepSeek report is unchanged (SHA-256 `f0a85514…4573`).

**Status: PROPOSED; AI-ASSISTED; NOT REVIEWED BY A SECURITY SPECIALIST; REVISED 2026-12-10 for the 25-finding reconciliation.** This is the P0 starting point for CA-FEAT-PSEC-001. Its acceptance criterion is "reviewed by the named security reviewer" (CA-PRQ-PSEC-001), and that criterion **is not met**. The model covers the platform as integrated at `b71e41c` plus the CA-MS-04 additions proposed in the [security architecture](security-architecture.md). It refines the product-level trust boundaries PTB-0 to PTB-9 in [SECURITY-ARCHITECTURE](../../product/SECURITY-ARCHITECTURE.md) and does not replace the Phase 1 threat model (`docs/security/threat-model.md`), which stays unchanged.

## <a id="scope"></a>1. Scope and assumptions

| In scope | Out of scope (later milestones) |
|---|---|
| Process roles `api`, `worker`, `relay`; migration runner; bootstrap | Real provider adapters and credential broker (CA-MS-05 to 07) |
| Schema `ca` (historical) and `ca_platform` (migration `0011`) | Identity provider, SSO, RBAC (CA-MS-11) |
| Adapter runtime and the proposed Linux sandbox | AI gateway and model routes (CA-MS-17, CA-DEC-004) |
| Logs, metrics, local consumer | External exporters (CA-MS-14) |
| CI, dependencies, build artifacts | Multi-tenant isolation verification (CA-MS-18) |
| Retention, purge, audit log design | Remediation plane (CA-REL-8) |

Assumptions: Linux hosts; one operator; synthetic data; single-tenant deployments (CA-OD-005); the PostgreSQL server and host OS are trusted; the CI runner is trusted for the duration of a job.

## <a id="assets"></a>2. Assets

| Asset | Why it matters |
|---|---|
| Database role credentials, the migrator credential above all | Each grants a fixed privilege set; the migrator can act as owner |
| Tenant-scoped platform rows | Isolation between tenants |
| Sealed evidence and results (schema `ca`) | Integrity and replay of investigations |
| Job payloads and outbox events | Integrity of work and delivery |
| Audit log (proposed) | Accountability, and evidence of tampering |
| Logs and metrics | May leak secrets or tenant data |
| Build artifacts, SBOM, provenance (proposed) | Supply-chain integrity |
| Signing and TLS keys (proposed) | Root of every verification |

## <a id="boundaries"></a>3. Trust boundaries

| ID | Boundary | Crossing | Maps to |
|---|---|---|---|
| CB-1 | Client to API process | HTTP on loopback; untrusted request content | PTB-0 to PTB-1, PTB-2 |
| CB-2 | Process roles to PostgreSQL | One login role per process; identity checked on every connection; plaintext today (TLS proposed, P2) | PTB-2 to PTB-5 |
| CB-3 | Worker to adapter child | Fixed entry points, fixed environment, bounded I/O; **not a sandbox** until P3 and P4 | PTB-2 to PTB-3 |
| CB-4 | Adapter output to platform state | Protocol validation against the job and the trusted binding | PTB-3 to PTB-5 |
| CB-5 | Relay to consumer | At-least-once; the relay's mark is its own assertion | PTB-2 to external (later) |
| CB-6 | Platform to logs and metrics | Redaction (today), event allowlists (P6) | PTB-2 to operators |
| CB-7 | Migration runner to schema | Owner authority through `SET ROLE` | Administrative |
| CB-8 | Source to CI to artifact | Pinned Actions, hash-locked installs; signing proposed (P10) | Supply chain |
| CB-9 | Lifecycle role to evidence and audit data | Authorized deletion only (P8) | PTB-5 |

## <a id="threats"></a>4. Threats (STRIDE)

IDs are local to this milestone (CA4-T-nn) and do not extend the Phase 1 `CA-THREAT` set.

| ID | Boundary | STRIDE | Threat | Current control | Gap | Proposed control | WP | Related |
|---|---|---|---|---|---|---|---|---|
| CA4-T-01 | CB-2 | I, T | A compromised application role sets another tenant's context | Forced RLS; composite keys; switch-in-transaction rollback | Application chooses the tenant | Decision record, alternatives B and C; limitation test | P1 | RLS-01, S-03-01 |
| CA4-T-02 | CB-2 | I | A session-level tenant setting leaks through a pooled connection | Transaction-local setting; reuse test | No static or start-of-transaction check | Static check; assert empty context at start | P1 | RLS-02 |
| CA4-T-03 | CB-7 | E | A runtime process reads the migrator password and gains owner DDL | Owner `NOLOGIN`; `SET ROLE` only | Shared secret directory | Separate credential; explicit privilege window with session termination at closure | P1 | ROLE-02, S-03-09 |
| CA4-T-04 | CB-2 | T | The app role inserts jobs in a non-initial state | Row constraints | `INSERT` not column-restricted | Column-level `INSERT` (new migration) | P1 | CA4-OBS-01 |
| CA4-T-05 | CB-2 | I, T | Network observer reads or alters database traffic | Loopback only | No explicit verified-TLS configuration (plaintext not yet demonstrated; to be observed) | Verified TLS, no fallback | P2 | TLS-01, FND-010 |
| CA4-T-06 | CB-3 | I, E | A hostile adapter reads files or uses the network as the worker user | Fixed environment; descriptors closed | No OS identity, no namespace, no filesystem confinement | Dedicated UID, user and network namespaces, Landlock or bind-mount confinement | P3, P4 | S-03-03, CA-PRISK-024 |
| CA4-T-07 | CB-3 | D | A hostile adapter exhausts memory, CPU or process slots | Output and runtime bounds; process-group kill | No rlimits or cgroup limits | rlimits; cgroup v2 limits where available | P4 | S-03-03 |
| CA4-T-08 | CB-4 | T, S | An adapter returns resources outside its scope or forges identity | Scope and type validation; identity from the trusted binding | Coverage asserted only | Keep labelled; fuzz the validator | P12 | ARCH-01, S-03-04 |
| CA4-T-09 | CB-5 | R | A compromised relay marks events published without delivering | Immutability triggers | Relay's mark is self-asserted | Consumer ledger plus reconciler; signed receipts later | P7, P12 | QUEUE-02 |
| CA4-T-10 | CB-6 | I | Secrets or tenant data appear in logs | Pattern redaction; omitted payload keys | Free-form fields | Event allowlists | P6 | LOG-01, S-03-06 |
| CA4-T-11 | CB-6 | I | Telemetry links a tenant across time | Opaque `tenant_ref` | Unkeyed, stable | Documented; revisit before export | P6 | LOG-02 |
| CA4-T-12 | Registry | I | Unkeyed digest of a low-entropy sensitive value is reversed | `drop` default | `digest` used in two entries | Registry `0.2` with `drop` | P5 | ID-02, S-03-08 |
| CA4-T-13 | CB-8 | T | A compromised dependency or Action enters the build | SHA pins; hash locks; inventory | No advisory scan; no history secret scan | Advisory and secret scanning | P9 | CI-01, SC-02, D6, R-09 |
| CA4-T-14 | CB-8 | S, T | A tampered artifact is taken for a genuine build | None for artifacts | No provenance or signatures | SBOM, provenance and signatures | P10 | D9, FND-006 |
| CA4-T-15 | Audit | R, T | Security-relevant actions are unrecorded, or records are edited | None at platform level | No audit log | Append-only, hash-chained, tenant-scoped log | P7 | FND-013, AUDIT-01 |
| CA4-T-16 | CB-9 | T, R | Purge removes data outside policy, or erases evidence of tampering | None; `ca_lifecycle` has no grants | No purge | Policy-driven purge, tombstones, audit checkpoints | P8 | FND-012, CA-DEC-005 |
| CA4-T-17 | Process | S | A disclosure reporter has no channel | `SECURITY.md` without a channel | Private reporting not enabled (G-1, not executed) | Disclosure policy text; enabling stays a separate action | P11 | PSEC-005 |
| CA4-T-18 | CB-2 | S, I | A credential file is substituted by a symlink, readable by others, or owned by another user | Identity check after connecting | No file checks | Ownership, mode, link and symlink checks before reading | P5 | CRED-02, S-03-09 |
| CA4-T-19 | CB-2 | T | An error code outside the known set changes retry behaviour or misreports failures | Format check in database and application | No closed vocabulary | Error-code registry with retry classes | P1 | QUEUE-01, S-03-07 |
| CA4-T-20 | CB-7 | E | A migrator session opened during a window outlives it | None | `VALID UNTIL` does not end sessions | Closure terminates sessions and verifies none remain | P1 | ROLE-02 |

## <a id="residual"></a>5. Residual risks after the proposed controls (synthetic scope)

| Risk | Rating while synthetic and single-tenant | Rating before Tier 2 or multi-tenant use |
|---|---|---|
| CA4-T-01 tenant choice by the application | Low | **High**, until alternative B or C is implemented, reviewed and penetration-tested |
| CA4-T-06 sandbox escape through a kernel defect | Medium | **High**, until the security reviewer accepts the sandbox |
| CA4-T-05 without TLS (if P2 is not implemented) | Low (loopback) | **High** |
| CA4-T-09 relay self-assertion | Low | Medium |

High ratings cannot be accepted by the owner alone ([F-2 §2.1](governance-amendment-f2.md#tier-1)).
