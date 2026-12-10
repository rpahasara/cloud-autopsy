# CA-AIR-001: DeepSeek AI-assisted security review, record and reconciliation

**Status: RECORDED; RECONCILIATION PROPOSED; NOT A SPECIALIST REVIEW.** This is a record of an **AI-assisted** security review produced with DeepSeek, an AI system. DeepSeek is not a human specialist, not an independent reviewer and not an approval authority ([authority register](../../ca-ms-01/authority-register.md)). Nothing here is security acceptance, and no specialist review is marked completed.

## <a id="record"></a>1. Review record

| Field | Value |
|---|---|
| Record ID | CA-AIR-001 (first AI-assisted review record) |
| Reviewer | DeepSeek (AI system). **AI-assisted; not a human specialist; no reviewer of record** |
| Commissioned by | Ravindu Pahasara, product owner |
| Reviewed baseline | **To be confirmed by the owner.** The findings refer to migration `0011`, `tenant_transaction`, the adapter runtime and the S-03 security items, which match the CA-MS-03 content of PR #57. PR head `328d9d1` and merge commit `b71e41c` have the same tree (`e73fd5c8`), so either commit identifies that content |
| Review date | **To be confirmed by the owner.** Supplied to this repository through the owner's GO of 2026-12-10 |
| Repository access | **Partial**, as stated by the owner. Which files the reviewer saw is not recorded |
| Source text | **Not archived.** The original DeepSeek report was not supplied to the preparer of this record. The finding identifiers and summaries below come from the owner's GO. Before this record is closed, the owner should add the original report, or a SHA-256 of it, under this directory |
| Reconciliation prepared by | Claude (AI system), 2026-12-10, against `b71e41c`, with source inspection and no code changes |
| Reconciliation status | Proposed for owner review. Each disposition below is a proposal |

### <a id="limitations"></a>1.1 Limitations

1. Two AI systems were involved: DeepSeek produced the findings and Claude reconciled them. **Neither is independent of the other, of the product or of the owner.** Agreement between them is not verification.
2. Partial access means a finding may rest on code the reviewer did not see, and areas the reviewer did not see may hold defects that were not reported.
3. The record covers the **18 finding identifiers named in the GO** and the twelve S-03 items. The identifier scheme implies further entries (for example SC-01 and QUEUE-01). Those are **not supplied and not dispositioned** here. Their absence is recorded as blocker [B-AIR-1](../README.md#blockers).
4. Severity values are proposed by this reconciliation, not taken from the source report.
5. Statements marked "by inspection" were verified by reading source at `b71e41c`, not by running new tests. No PostgreSQL instance was available to the preparer. Every such statement has a required verification.

## <a id="classes"></a>2. Classification scheme

| Class | Meaning |
|---|---|
| **DEF** Confirmed implementation defect | The code does not do what its own documentation or requirement says |
| **LIM** Confirmed architectural limitation | The code does what it says, and that design has a real security limit |
| **DOC** Previously documented deferred capability | Already recorded as deferred, with a named milestone |
| **MIT** Already mitigated | A control that addresses the finding exists and is tested |
| **INC** Incorrect finding | The finding, or its proposed remedy, is wrong for this code |
| **HYP** Unverified hypothesis | Plausible, not demonstrated; needs a test to confirm or refute |
| **FUT** Future milestone obligation | Correct, but belongs to a later named milestone |

A finding has one primary class. Secondary aspects are named in the disposition.

## <a id="matrix"></a>3. Finding disposition matrix

References are `path:line` at `b71e41c`. "WP" is the proposed CA-MS-04 work package ([plan](../implementation-plan.md)).

| ID | Finding (as supplied) | Class | Disposition | Source references | Existing verification | Required verification | Proposed severity | WP |
|---|---|---|---|---|---|---|---|---|
| ARCH-01 | Coverage is adapter-asserted, not verified | DOC | Correct and already stated. Coverage is labelled `adapter_asserted` and `coverage_verified` is always false. Verification of coverage against the provider is a provider-milestone obligation. Empty inventories must stay legitimate | `src/cloud_autopsy/core/protocol.py:25`, `:43`, `:264-280`; record FND and ING-001 rows | `tests/contracts/test_adapter_protocol.py`; `tests/app/test_adapter_runtime.py:56`, `:67` | A test that a `complete` result with zero resources and full-scan coverage is accepted and labelled asserted | Medium (over-reading risk) | P0, P12 |
| VAL-01 | Validate that results contain resources for each requested type | INC | Remedy rejected: requiring at least one resource per type would reject legitimate empty inventories. The underlying concern (unverified coverage) is ARCH-01 | `src/cloud_autopsy/core/protocol.py:376-385` | As ARCH-01 | As ARCH-01 | Not applicable | P12 |
| CRED-01 | The adapter could inherit worker credentials | MIT | Environment and descriptor inheritance are already tested, including an inheritable socket. A test with a real connected database socket adds limited value: it would show that the driver's own socket and any TLS wrapper are closed too. Recommended as one integration test, not as a new control | `src/cloud_autopsy/worker/runtime.py:107-115`, `:182-188` (`close_fds=True`, fixed environment) | `tests/app/test_process_roles.py:451`; `tests/app/test_adapter_runtime.py:135` | P5: run the probe adapter while the worker holds a live, TLS-wrapped `pg8000` connection and the password file has been read; assert no descriptor or variable reaches the child | Low | P5 |
| ID-01 | Name-based identities could collide after re-creation | MIT | Implementation: `generation` is mandatory for name-based entries and forbidden for immutable ones. A provider type that is wrongly classified as immutable in a future registry entry would be a registry authoring error, and that is a provider-milestone obligation. The database column cannot know the kind (`generation` defaults to empty), so enforcement is in the application | `src/cloud_autopsy/core/registry.py:133-137`, `:242-247`; `src/cloud_autopsy/core/identity.py:27-28`, `:269-272`; `0011:55` | Identity vectors (50) and registry tests | Per provider milestone: a registry review checklist item "native ID survives re-creation?" with a vector per type | Low (implementation); Medium (future classification) | P0; CA-MS-05 to 07 |
| ID-02 | Unsalted digests of sensitive values are reversible by guessing | LIM | Confirmed and already listed as S-03-08. Two synthetic registry entries use `digest`, one of them ConfigMap `data`. Proposal: switch to `drop` by default. A keyed digest (HMAC with a per-tenant key) only if a documented requirement (for example "detect a configuration change without retaining values") is approved, together with an approved key lifecycle | `src/cloud_autopsy/core/registry.py:30-32`, `:266-284`; `src/cloud_autopsy/core/vectors/ca-resource-registry-0.1-synthetic.json:30` | Registry tests of `sanitize` | P5: registry `0.2` (new version, `0.1` frozen) with `drop` for those paths; a test that no unkeyed digest handling remains, unless an approved requirement exists | Medium | P5 |
| LOG-01 | Redaction is pattern-based and can miss secrets | LIM | Confirmed and documented. Proposal: per-event field and value allowlists (a schema per event name), with unknown fields dropped and counted. Pattern redaction stays as defence in depth | `src/cloud_autopsy/core/observability.py:10-14`, `:47-55`, `:65-100`, `:185` | `tests/app` observability tests; `tests/integration/test_platform_queue_db.py:518` | P6: a test that every emitted event matches its registered schema, and that a field outside the schema is dropped even when it does not look like a secret | Medium | P6 |
| LOG-02 | Stable tenant references allow correlation | LIM | `tenant_ref` is the first 12 hex digits of an unkeyed SHA-256 of the tenant UUID. It is pseudonymous, not anonymous: anyone who knows a tenant UUID can compute it, and it links that tenant's telemetry across time. That is the intended operational property. No key management is proposed without a requirement. It is revisited at CA-MS-14 if telemetry leaves the platform | `src/cloud_autopsy/core/observability.py:60-62`, `:334-341` | Tests that the tenant ID itself is never logged | P6: document the property; CA-MS-14 decides on keyed references before any export | Low | P6; CA-MS-14 |
| SC-02 | Imports and dependency inventory are not enforced | MIT | Already enforced in CI: every import must be standard library, first-party or inventoried within its `allowed_paths`; manifests and the SBOM must match the inventory | `tools/supply_chain/supply_chain.py:1-21`, `:124-330`; `.github/workflows/spike-ci.yml:57-58` | `tools/supply_chain/test_supply_chain.py`; `offline-checks` | None new | Not applicable | P9 |
| CI-01 | CI supply-chain hardening | DOC | The stated controls already hold in both workflows: Actions pinned by full SHA, `permissions: contents: read`, `persist-credentials: false`, hash-locked installs, checksum-verified binaries, digest-pinned images. Remaining real gaps are listed in [§5.11](#c11) and are already-recorded deferrals (D3, D6, D9, R-09) or new observations | `.github/workflows/spike-ci.yml:12-13`, `:24-30`, `:139-140`; `.github/workflows/incident-eval.yml:13-14`, `:27-43` | `supply_chain.py check` (pins, permissions) | P9, P10 as listed | Medium | P9, P10 |
| TLS-01 | Database connections do not use TLS | DOC | Confirmed by inspection: no `ssl_context` is passed, so the connection is plaintext. Recorded as CA-FEAT-FND-010 for CA-MS-04. Today the database is loopback-only and synthetic | `src/cloud_autopsy/db/adapter.py:51-55`; `src/cloud_autopsy/app/roles.py:131` (loopback default) | None for TLS | P2 ([§5.12](#c12)) | Medium (High before any non-loopback use) | P2 |
| QUEUE-02 | The relay's own receipt does not prove delivery | LIM | Confirmed. `published_at` is written by `ca_relay` after `publish()` returns. It records the relay's assertion, and `ca_relay` holds the column privilege, so it can mark an event published without delivering it. Delivery proof needs evidence from the consumer side | `src/cloud_autopsy/db/queue.py:253-267`; `0011:233-234` | `tests/integration/test_platform_queue_db.py:257`; crash scenarios in `test_platform_processes_db.py` | P7 and P12: define the trust boundary ([§5.13](#c13)) | Medium | P7, P12 |
| VAL-02 | Unbounded resource volume | FUT | Per-job limits exist: each job's limits must not exceed the manifest's, and the protocol ceilings cap `max_resources` (10,000), output bytes and runtime. Aggregate per-tenant quotas (queued jobs, stored identities, outbox volume) do not exist. They are a future obligation, with values set from measurement. No arbitrary aggregate limit is adopted. The per-job ceiling of 10,000 is itself unmeasured, and its rationale should be recorded | `src/cloud_autopsy/core/protocol.py:45`; `0011:72`, `:76`, `:100` | Protocol and queue bounds tests (`test_platform_queue_db.py:405`) | P4: rationale or `PROVISIONAL` marking for the ceilings; aggregate quotas at CA-MS-18 or CA-MS-19 | Low (synthetic) | P4 |
| ROLE-01 | A job could have `completed_at` outside a terminal state | INC | Migration `0011` already constrains it: `CHECK ((state IN ('succeeded','failed')) = (completed_at IS NOT NULL))`. No redundant control is proposed | `0011:91`; trigger `0011:113-156` | `test_platform_queue_db.py:243` covers reopening a terminal job | Regression test plan in [§5.1](#c1) | Not applicable | P1 |
| ROLE-02 | Owner and migration roles hold DDL authority | LIM | Ownership includes DDL, so `REVOKE ALTER` from an owner is not effective. Runtime roles own nothing; `ca_owner` is `NOLOGIN`; `ca_migrator` reaches it only by `SET ROLE`. **The real gap:** bootstrap writes every role's password, `ca_migrator` included, into the same secret directory that every process role is given. A compromised runtime process could read the migrator password and take on owner authority | `src/cloud_autopsy/db/bootstrap.py:18-21`, `:63-82`; `src/cloud_autopsy/db/migrate.py:52-61`; `src/cloud_autopsy/app/roles.py:116-131` | `test_platform_tenancy_db.py:92`; the identity check on every connection | P1 ([§5.15](#c15)) | Medium (synthetic); High before real data | P1 |
| RLS-01 | The tenant context is chosen by the application role | LIM | Confirmed and stated in `0011` itself. Revoking `set_config` does not help, because `SET LOCAL ca.tenant_id` needs no function privilege. Database-side alternatives are evaluated in [§5.2](#c2) | `0011:10-18`, `:24-29`; `src/cloud_autopsy/db/tenancy.py:8-10`, `:29-41` | `test_platform_tenancy_db.py:112-183` | P1 decision record; isolation verification at CA-MS-18 (CA-FEAT-PSEC-003) | High before multi-tenant external data; Low while synthetic and single-tenant (CA-OD-005) | P1 |
| RLS-02 | Tenant context could leak across pooled connections | MIT | `tenant_transaction` sets the context transaction-locally, re-checks it before commit, and tests cover reuse of the same connection. Remaining requirements are specific to pooling ([§5.3](#c3)) | `src/cloud_autopsy/db/tenancy.py:29-41` | `test_platform_tenancy_db.py:167`, `:174` | P1: no session-level tenant setting anywhere, asserted statically and at transaction start | Low | P1 |
| PROC-01 | Windows process handling is incomplete | INC | Windows is a development convenience only and is refused by default. The runtime supports POSIX only, and Windows production support is not a requirement | `src/cloud_autopsy/worker/runtime.py:14-17`, `:55`, `:273` | `tests/app/test_adapter_runtime.py:178` | None | Not applicable | P3 |
| CLOUD-01 | No credential brokering or cloud-scope verification | FUT | Correct, and out of CA-MS-04 synthetic scope. It belongs to separately authorized Tier 2 work (CA-PAD-009; CA-MS-05 to 07) | CA-PAD-009 ([decisions](../../ca-ms-01/architecture-decisions.md)) | None | At the provider milestones | Not applicable now | Tier 2 |
| AUDIT-01 | Audit records need long retention (suggested 400 days) | DOC | The platform audit log (CA-FEAT-FND-013) is planned for CA-MS-04. Retention is governed by CA-DEC-005 (Proposed), which proposes 180 days for security audits. 400 days is not adopted. Append-only operation and authorized lifecycle deletion are made compatible by design ([§5.18](#c18)) | `docs/architecture/adr/CA-DEC-005.md`; FEATURE-CATALOG FND-012, FND-013 | None | P7, P8 | Medium | P7, P8 |

### <a id="observations"></a>3.1 Additional observation found during reconciliation

| ID | Observation | Class | Disposition | Source references | Required verification | Proposed severity | WP |
|---|---|---|---|---|---|---|---|
| CA4-OBS-01 | `ca_platform_app` holds table-level `INSERT` on `ca_platform.job`, and the state-machine trigger runs on `UPDATE` only. The role can therefore insert a job that is already `leased`, `succeeded` or `failed`, with any `attempts` up to `max_attempts`. The constraints keep each row internally consistent. A terminal job inserted this way has no outbox event, because only `ca_worker` may insert one, and only in the completing transaction | DEF (by inspection) | Confirm with a database test, then correct in a **new additive migration** (`0011` is frozen): grant `INSERT` only on the columns the enqueue path uses, so state, attempts, lease and completion take their defaults | `0011:66-92`, `:224`; `src/cloud_autopsy/db/queue.py:126-130` | DB test: as `ca_platform_app`, inserting with `state` other than `queued`, nonzero `attempts`, lease fields or `completed_at` is refused | Low (synthetic) | P1 |

## <a id="s-03"></a>4. Twelve-security-item reconciliation (S-03-01 to S-03-12)

Items from the [CA-MS-03 security inventory](../../ca-ms-03/README.md#security-items). Each stays open for specialist review. No item is marked accepted.

| Item | Change | Related findings | Class | Status after reconciliation | Verification today | Required for specialist review | WP |
|---|---|---|---|---|---|---|---|
| S-03-01 | Migration `0011`: RLS, `ca.tenant_id`, `current_tenant()` | RLS-01, RLS-02, ROLE-01 | LIM | Defence in depth against application mistakes, not against a compromised application role | `test_platform_tenancy_db.py` (fail-closed, cross-tenant refusal, context reuse, mid-transaction switch) | Decision on the tenant-authority model ([§5.2](#c2)); pooling requirements | P1 |
| S-03-02 | Four platform roles and grants | ROLE-02, CA4-OBS-01 | DEF (CA4-OBS-01) | One correction proposed (column-level `INSERT`); credential separation for the migrator | `test_platform_tenancy_db.py:92`; `test_platform_queue_db.py:243` | Privilege matrix review; new migration | P1 |
| S-03-03 | `worker/runtime.py` child processes | PROC-01, CRED-01 | LIM | Process separation, not a sandbox (CA-PRISK-024) | `tests/app/test_adapter_runtime.py` | OS identity, namespaces, filesystem confinement, escape tests | P3, P4 |
| S-03-04 | `core/protocol.py` result validation | ARCH-01, VAL-01, VAL-02 | MIT | Scope, type and limit checks tested; coverage asserted, not verified | Protocol contract tests | Fuzzing of the result parser; zero-resource complete result | P12 |
| S-03-05 | `core/identity.py` encoding and parsing | ID-01 | MIT | Generation rule enforced; vectors independently checked | 50 vectors, independent checker | Adversarial encoding cases (case folding, Unicode, separators) | P12 |
| S-03-06 | `core/observability.py` redaction | LOG-01, LOG-02 | LIM | Pattern redaction only | Redaction and leakage tests | Event allowlists | P6 |
| S-03-07 | `db/queue.py` lease, retry, outbox | QUEUE-02, CA4-OBS-01 | LIM | At-least-once; the relay's mark is its own assertion | Queue tests and seven crash scenarios (168 PostgreSQL tests in CI) | Trust-boundary definition; insert-path correction | P1, P7 |
| S-03-08 | Registry `drop` and `digest` handling | ID-02 | LIM | `digest` is unkeyed | Registry tests | Registry `0.2` with `drop`; keyed digest only on an approved requirement | P5 |
| S-03-09 | `app/roles.py` process roles and local consumer | ROLE-02, CRED-01 | LIM | Identity check on every connection; the shared secret directory exposes the migrator credential | `tests/app/test_process_roles.py` (23); DB identity test | Per-role credential delivery; migrator isolation | P1, P5 |
| S-03-10 | `api/transport.py` request instrumentation | LOG-01 | MIT | Fixed templates and categories only | API instrumentation tests | Event allowlist schema | P6 |
| S-03-11 | Collector telemetry | LOG-01 | MIT | No path, token, object name or payload | Collector telemetry tests | Event allowlist schema | P6 |
| S-03-12 | Adapter isolation from worker credentials | CRED-01 | MIT | Environment and descriptors controlled; verified by tests, not by a sandbox | `test_process_roles.py:451` | Real-socket test; sandbox (P3) | P3, P5 |

## <a id="technical"></a>5. Mandatory technical reconciliation

### <a id="c1"></a>5.1 ROLE-01: `completed_at` and terminal states

`0011:91` already enforces `completed_at IS NOT NULL` exactly when the state is `succeeded` or `failed`. The `UPDATE` trigger additionally makes terminal states final (`0011:125-127`). No new control is proposed. Regression test plan (P1, database tests, no migration change):
1. the constraint exists in `pg_constraint` on `ca_platform.job` with that expression;
2. as `ca_worker`, setting `completed_at` on a `leased` job without changing state fails with SQLSTATE 23514;
3. as `ca_worker`, setting `succeeded` without `completed_at` fails with 23514;
4. clearing `completed_at` on a terminal job fails (already covered by `test_platform_queue_db.py:243`);
5. once CA4-OBS-01 is corrected, `ca_platform_app` cannot insert `completed_at` at all.

### <a id="c2"></a>5.2 RLS-01: tenant authority against a compromised application role

**What holds today.** RLS is forced, and composite foreign keys keep every association inside one tenant. Missing context fails closed, and a switch inside a transaction is rolled back. These protect against **application mistakes**.

**What does not hold.** A role that can run SQL can choose any tenant. Revoking `EXECUTE` on `set_config` does not prevent `SET LOCAL ca.tenant_id = '...'`, which needs no function privilege. Custom settings cannot be privilege-restricted in PostgreSQL.

| Alternative | How tenant authority is obtained | Protects against a compromised app role? | Cost and fit |
|---|---|---|---|
| A. Status quo, documented | Application chooses | No | None. Adequate only while synthetic and single-tenant |
| B. Per-tenant database login roles | RLS keyed on `current_user` (a role per tenant, or membership via `pg_has_role`) | Yes, for a process that holds only that tenant's credential. No, for a process that holds many tenants' credentials | Role and credential per tenant; pooling per role; fits the worker-per-tenant model |
| C. Database per tenant, or deployment per tenant | Physical separation | Yes, within the deployment's credential scope | Matches CA-OD-005 (single-tenant initial deployments); operational cost grows with tenants |
| D. Security-definer API with no direct table grants | Functions derive the tenant from a server-side session bound at authentication | Only if the binding is created by a component the application cannot impersonate (for example a separate authentication service with its own role) | Larger change; moves logic into SQL; needs review |
| E. Signed tenant tokens verified in the database | A token signed by an issuer the application does not control | Only if the verification key is unreachable by the application and the database owner | Needs `pgcrypto` or similar (a dependency decision) plus key management |

**Proposal.** Keep A for CA-REL-0 and CA-REL-1. It is honest, because deployments are single-tenant under CA-OD-005 and the data is synthetic. In P1, write a decision record that recommends **C for initial external deployments and B as the multi-tenant path**, to be decided at CA-MS-18 with the security and database specialists and a penetration test. P1 adds a test that **documents the limitation**: as `ca_platform_app`, `SET LOCAL ca.tenant_id` to another tenant reads that tenant's rows. The test asserts the known behaviour, so that any future control that closes the gap updates it deliberately.

### <a id="c3"></a>5.3 RLS-02: pooling-specific requirements

Already true: the context is transaction-local (`set_config(..., true)`), it is re-checked before commit, and reuse of a connection is tested. If an external pooler is introduced:
1. **Transaction or session pooling only.** Statement-mode pooling breaks multi-statement transactions and is not supported.
2. **No session-level tenant setting.** No `SET ca.tenant_id` without `LOCAL`, and no `set_config(..., false)`, anywhere. Enforce with a static check in `supply_chain.py`-style tooling, and have `tenant_transaction` assert that the setting is empty before it sets it.
3. **Reset on release** in session pooling (`DISCARD ALL` as the reset query).
4. **One pool per database role.** No shared pooler user, so the per-connection identity check in `app/roles.py` stays meaningful. With a pooler, that check must run on server connections or be replaced by pooler authentication per role.
5. **No server-side prepared statements that span transactions**, unless the pooler supports them.
6. Tests: run the tenancy suite through the pooler in CI before any pooled deployment.

### <a id="c4"></a>5.4 ARCH-01 and VAL-01: asserted coverage

Coverage stays `adapter_asserted`, and `coverage_verified` stays false until a provider milestone verifies it, for example by comparing counts with an independent provider listing or by capability tests in sandbox accounts (CA-FEAT-PSEC-002). **An empty inventory is a legitimate result:** a `complete` result may carry zero resources with full-scan coverage. No "at least one resource per type" rule is adopted. The product must never present asserted coverage as verified (CA-PRQ-PRN-006).

### <a id="c5"></a>5.5 CRED-01: value of a real connected-socket test

Existing tests plant credentials in the environment and an inheritable listening socket, and show that neither reaches the child. Python sockets are non-inheritable by default (PEP 446), and `close_fds=True` closes the rest. A real connected `pg8000` socket test adds evidence for three cases the current tests do not exercise: the driver's actual socket object, a TLS-wrapped socket after P2, and the password file having been opened and read. The value is confirmatory, so it is proposed as one integration test in P5, not a new control.

### <a id="c6"></a>5.6 ID-01: implementation versus classification

Implementation is correct: a name-based entry must name a generation path, and identities are refused without one. The risk that remains is **classification**: a future provider type entered as `immutable` when its native ID is reused after deletion. That is a registry-authoring obligation for CA-MS-05 to 07: a review checklist item and a vector per type. It is not a CA-MS-03 defect.

### <a id="c7"></a>5.7 ID-02: drop rather than retain unsalted hashes

Proposal: registry `0.2` replaces `digest` with `drop` for every current entry (`0.1` stays frozen as a published vector). A keyed digest (HMAC-SHA-256 with a per-tenant key) is considered only when (a) a product requirement needs equality or change detection on a sensitive value, (b) a key lifecycle is approved (generation, storage, rotation, destruction with the tenant), and (c) the security reviewer accepts it. Until then, no keyed-digest code is written.

### <a id="c8"></a>5.8 LOG-01: event-specific allowlists

Proposal for P6: every log event name has a registered schema that lists permitted fields, the type of each and an allowed value form (enumeration, bounded integer, opaque reference, fixed template). Unregistered events and fields are dropped and counted in `instrumentation_errors_total` or a new counter. Pattern redaction stays as a second layer. Metric labels already follow fixed categories. The schema becomes part of the signal contract tested in CI.

### <a id="c9"></a>5.9 LOG-02: stable tenant references

`tenant_ref` gives operators a stable per-tenant handle without logging the tenant ID. Privacy implication: anyone who holds both the logs and a tenant UUID can attribute that tenant's telemetry. Within a single-tenant deployment the reference carries no extra information. Operationally, stability is what makes per-tenant queue metrics useful. A keyed or rotating reference would need key management with no requirement to justify it, so none is proposed. Revisit at CA-MS-14 before any telemetry export, and at CA-MS-18 for multi-tenant deployments.

### <a id="c10"></a>5.10 SC-02: supply-chain enforcement

Already enforced by `supply_chain.py check` in `offline-checks`: import allowlists by inventory and path, hash-pinned manifests, digest-pinned images, SHA-pinned Actions, workflow permission rules, licence classification, SBOM drift and a working-tree secret-pattern scan. Not present: advisory scanning (D6), history secret scanning (R-09), provenance and signing (D9). Those are P9 and P10.

### <a id="c11"></a>5.11 CI-01: remaining real gaps in both workflows

Both `spike-ci.yml` and `incident-eval.yml` already: pin Actions by full SHA; use `permissions: contents: read`; disable credential persistence on checkout; install Python packages with `--require-hashes`; verify `kind` and `kubectl` by SHA-256; pin images by digest; keep PostgreSQL on loopback with a file-passed bootstrap secret. Remaining gaps:

| Gap | Where | Existing record | Proposed handling |
|---|---|---|---|
| Python patch version floats (`python-version: "3.13"`) | Both workflows | D3 (pending security acceptance) | P9 proposal; needs a CI change approval |
| Runner image label `ubuntu-24.04` is mutable | Both | Not recorded | Record as accepted residual or pin by image version in job logs; P9 |
| No advisory or vulnerability scanning | Both | D6 | P9 tool request ([requests](../dependency-requests.md)) |
| Secret scanning of the working tree only, by regex | `offline-checks` | R-09 | P9 tool request |
| No build provenance or signatures | Both | D9 | P10 |
| `pip` itself comes from `setup-python` unpinned | Both | Not recorded | P9: record, or pin `pip` by hash before use |
| Branch ruleset requires 2 of 8 jobs; the six kind and kit jobs run only on pull requests and dispatch | Ruleset 27133931 | Not recorded as a gap | Owner decision; repository setting change, not executed here |
| `incident-eval.yml` has no concurrency group | `incident-eval.yml` | Not recorded | Low; record |

### <a id="c12"></a>5.12 TLS-01: verified PostgreSQL TLS

**Current behaviour (by inspection).** `db/adapter.py` constructs `pg8000.native.Connection(...)` with no `ssl_context`. In pg8000 1.31.6 (the hash-locked version), `ssl_context=None` means no TLS, so connections are plaintext. All current connections are to `127.0.0.1` in disposable synthetic databases.

**Proposal (P2).** In `db/adapter.py`, the only module that imports the driver:
- build the context with the standard library: `ssl.create_default_context(ssl.Purpose.SERVER_AUTH, cafile=<configured CA bundle>)`, which sets `verify_mode = ssl.CERT_REQUIRED` and `check_hostname = True`; set `minimum_version = ssl.TLSVersion.TLSv1_2` or higher;
- pass it as `ssl_context=` to `pg8000.native.Connection`. pg8000 then sends an SSLRequest and refuses to continue if the server declines, so there is no plaintext fallback. P2 must verify this with a test against a server with TLS disabled;
- connect by the certificate's DNS name or IP SAN, never with `check_hostname = False`;
- configuration: `CA_PG_SSL_ROOT_CERT` (path) is required whenever the host is not loopback. A loopback-only plaintext mode stays available only for disposable synthetic databases and is named as such. There is no insecure option for non-loopback hosts;
- server side: `ssl = on`, and `hostssl` rules with `hostnossl ... reject` in `pg_hba.conf` for non-loopback;
- tests: a test-only CA and server certificate generated per CI run (no committed private key); success with the correct CA and name; failure with a wrong CA, a wrong hostname, an expired certificate, TLS disabled on the server and a forced downgrade.

Specialist dependency: acceptance of the verification policy and the certificate lifecycle (security reviewer). The certificate tooling for CI is a tool request.

### <a id="c13"></a>5.13 QUEUE-02: the delivery trust boundary

The outbox gives: an event exists if and only if its job succeeded in the same transaction, and it is marked published at most once. `published_at` means "**the relay reports that `publish()` returned without error**". It is the relay's assertion, made with a privilege (`UPDATE (published_at, publish_attempts)`) that a compromised relay can use without delivering anything.

Proposed boundary:
1. **Trusted for liveness and ordering:** the relay role. A compromised relay can suppress or falsely mark delivery. It cannot create, alter or redirect events (immutability triggers).
2. **Delivery proof lives on the consumer side:** the consumer records each `event_id` in its own durable, idempotent ledger (the local `FileConsumer` already does this). An independent reconciler, with read access to both and no write access to either, compares "published" with "received" and reports gaps.
3. **External consumers** (later milestones) return a receipt bound to `(tenant_id, event_id, payload digest)`, signed with a key the relay does not hold, before a "delivered" state is shown to any user.
4. Until then, product text says "published by the relay", never "delivered".

### <a id="c14"></a>5.14 VAL-02: per-job limits and aggregate quotas

Per-job: the job's limits must not exceed the manifest's, and the protocol ceilings cap resources (10,000), output bytes and runtime. The runtime enforces output bytes and total runtime, and validation enforces the resource count. Aggregate: none. Proposed: per-tenant quotas on queued jobs, stored identities and outbox backlog, set from measurement at the milestone that introduces multiple tenants or external load (CA-MS-18 or CA-MS-19). The per-job resource ceiling's value is unmeasured: P4 records a rationale or marks it provisional. No arbitrary aggregate value is adopted now.

### <a id="c15"></a>5.15 ROLE-02: owner DDL authority and migration credentials

Object owners hold DDL implicitly. `REVOKE ALTER` does not exist as a grantable privilege for tables, and revoking from an owner does not remove ownership rights, so it is not proposed. The current design is already sound in shape: `ca_owner` is `NOLOGIN`, runtime roles own nothing and are `NOINHERIT NOBYPASSRLS`, and `ca_migrator` can act as owner only through `SET ROLE` (membership `INHERIT FALSE, SET TRUE`). Gaps and proposal (P1):
1. **Separate the migrator credential.** Bootstrap writes `ca_migrator.password` into a different directory from the runtime roles' passwords. Process roles refuse to start if they can read a migrator credential.
2. **Controlled activation.** `ca_migrator` is `NOLOGIN` outside a migration window. An administrative step enables `LOGIN` with `VALID UNTIL` a short deadline, the runner applies migrations, and `LOGIN` is removed again. Every activation is written to the audit log (P7).
3. **Runner checks**, as today: the SHA-256 ledger, additive migrations only, and the identity check that the migrator is not a superuser.
4. **Tests:** no runtime role is a member of `ca_owner`; no runtime role can `SET ROLE ca_owner`; the migrator cannot log in outside a window.

### <a id="c16"></a>5.16 PROC-01: POSIX only

POSIX is the only supported runtime platform (`SUPPORTED_PLATFORMS = ("posix",)`), and Windows is refused by default. The sandbox design (P3, P4) targets Linux specifically. Other POSIX systems run without the sandbox and are refused for anything but development. Windows production support is not a requirement and is not proposed.

### <a id="c17"></a>5.17 CLOUD-01: credential brokering

Credential brokering, short-lived scoped credentials (CA-PRQ-ACQ-002) and cloud-scope verification are Tier 2 work under CA-PAD-009, after the security reviewer accepts it and a separate GO is given. CA-MS-04 prepares only the in-process interface shape, with synthetic credentials.

### <a id="c18"></a>5.18 AUDIT-01: retention, append-only and lifecycle deletion

- **Retention value.** CA-DEC-005 (Proposed) proposes 180 days for security audits and approval records, measured from run completion, with purge within seven days of an authorized deletion request. It is not accepted. 400 days is not adopted. The value is a database and privacy specialist decision under CA-DEC-005, and the design keeps it as configuration per retention class.
- **Append-only for operational roles.** Only `INSERT` for writers, no `UPDATE` or `DELETE` grant, and a per-tenant hash chain (CA-PRQ-ENT-003).
- **Authorized lifecycle deletion.** Only `ca_lifecycle`, through a single purge function, removes whole expired segments in chain order. It first writes a **checkpoint record** (segment range, final hash, count, reason, authorization reference) that becomes the new chain anchor, so verification continues across the purge and reports "purged by policy", never "tampered".
- **Deletion requests** override routine retention (CA-DEC-005) and produce a deletion record (CA-PRQ-ENT-005). The record of the deletion is itself retained under its own class.

## <a id="summary"></a>6. Summary

| Class | Findings |
|---|---|
| DEF | CA4-OBS-01 (found in reconciliation, by inspection) |
| LIM | ID-02, LOG-01, LOG-02, QUEUE-02, ROLE-02, RLS-01 |
| DOC | ARCH-01, CI-01, TLS-01, AUDIT-01 |
| MIT | CRED-01, ID-01, SC-02, RLS-02 |
| INC | VAL-01, ROLE-01, PROC-01 |
| HYP | None. CA4-OBS-01 is the only statement that rests on inspection alone, and it has a required database test |
| FUT | VAL-02, CLOUD-01 |

No finding was rated Critical. RLS-01 and ROLE-02 become **High** before any multi-tenant or real data use, and TLS-01 becomes High before any non-loopback connection. Under the proposed F-2, those stay open blockers for Tier 2 until fixed and verified, or accepted by the independent authority.
