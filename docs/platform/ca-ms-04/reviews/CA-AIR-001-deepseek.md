# CA-AIR-001: DeepSeek AI-assisted security review, record and reconciliation

**Status: RECORDED; SOURCE VERIFIED (SHA-256 MATCH); RECONCILIATION PROPOSED; NOT A SPECIALIST REVIEW.** This is a record of an **AI-assisted, partially repository-informed** security review produced with DeepSeek, an AI system. Under F-2 Tier 1, DeepSeek's role is additional adversarial security review ([F-2 §2.1](../governance-amendment-f2.md#tier-1)). DeepSeek is not a human specialist, not an independent reviewer and not an approval authority. Nothing here is security acceptance, and no specialist review is marked completed.

## <a id="record"></a>1. Review record

| Field | Value |
|---|---|
| Record ID | CA-AIR-001 |
| Reviewer | DeepSeek (AI system). **AI-assisted; partially repository-informed; no reviewer of record** |
| Commissioned by | Ravindu Pahasara, product owner |
| Reviewed baseline | `b71e41c4e17cda7411453d38e69e585320d98f51` (confirmed by the owner, 2026-12-10) |
| Report generation date | Unknown (not confirmed by the source or the owner) |
| Report supplied | 2026-12-10 |
| Repository access | Partial. The source states that it could read the core, database, worker, API, collector and supply-chain files at the pinned commit, but not the workflow files, and only part of `core/protocol.py`, `db/tenancy.py` and migration `0011`. Its CI-01 finding is marked unverified for that reason |
| Original source | [`source/CA-AIR-001-deepseek-original.txt`](source/README.md), stored byte-for-byte as supplied. Size 28,028 bytes; SHA-256 `f0a855142b7fdfbd56bcabfce597abaaeb424abfc8c3f4ff5d86c65d0bda4573`. **Verified on 2026-12-10** against the owner-supplied values (`sha256sum -c` OK) |
| Original findings | **25**, inventory confirmed by the owner and checked against the source ([§3](#matrix)). Earlier drafts of this record said "18". The matrix in fact held 19 original findings; this revision adds the six that were missing |
| Additional finding | CA4-OBS-01, found by Claude during reconciliation. **Not an original DeepSeek finding** ([§3.1](#observations)) |
| Reconciliation prepared by | Claude (AI system), 2026-12-10, against `b71e41c`, by source inspection; no code changed |
| Reconciliation status | Proposed for owner review |

### <a id="limitations"></a>1.1 Limitations

1. Two AI systems are involved: DeepSeek produced the findings and Claude reconciled them. **Neither is independent of the other, of the product or of the owner.** Agreement between them is not verification.
2. Partial access means a finding may rest on code the reviewer did not see. Areas it did not see may hold unreported defects.
3. Original severities are copied from the source. Where the reconciled severity differs, the reason is stated in the same row. Where the source rates a risk for external or multi-tenant deployment and the current scope is synthetic, both ratings are given, and the source's rating is kept as the rating for that later gate.
4. Finding summaries in the matrix are short paraphrases of the source; the [source](source/README.md) governs.
5. Statements marked "by inspection" were verified by reading source at `b71e41c`, not by running new tests. No PostgreSQL instance was available to the preparer. Each such statement has a required verification.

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

Each finding has one primary class. Secondary aspects are named in the disposition. Reconciled severities use the synthetic, single-tenant scope; where the rating rises before real data or Tier 2 use, both values are given.

## <a id="matrix"></a>3. Finding disposition matrix (25 original findings)

References are `path:line` at `b71e41c`. "WP" is the proposed CA-MS-04 work package ([plan](../implementation-plan.md)).

| ID | Finding (source, paraphrased) | Class | Disposition | Source references | Existing verification | Required verification | Original severity (DeepSeek) | Reconciled severity and justification | WP |
|---|---|---|---|---|---|---|---|---|---|
| ARCH-01 | Adapter-output trust boundary is assertion-based: a `full_scan` coverage claim is not independently verified | DOC | Correct and already stated: coverage is labelled `adapter_asserted`, and `coverage_verified` is always false. Verification belongs to the provider milestones. Empty inventories stay legitimate | `src/cloud_autopsy/core/protocol.py:25`, `:43`, `:264-280` | `tests/contracts/test_adapter_protocol.py`; `tests/app/test_adapter_runtime.py:56`, `:67` | AT-27: a `complete` result with zero resources and full-scan coverage is accepted and labelled asserted | High (confirmed) | Medium. Lowered: coverage is labelled `adapter_asserted` and never shown as verified; a `full_scan` claim alongside a gap is already rejected (`protocol.py:368-371`); only first-party synthetic adapters run. Rises to High for untrusted adapters, as reported | P0, P12 |
| ARCH-02 | Adapter isolation is process separation, not a security boundary | DOC | Correct. Already recorded as CA-PRISK-024 and as the deferred ING-003 scope, which CA-MS-04 received | `src/cloud_autopsy/worker/runtime.py:1-35`; `docs/platform/ca-ms-03/process-roles.md` | Runtime tests show process control only | AT-09 to AT-13 | Critical (confirmed) | Medium in the current scope; **Critical (as reported) for third-party or real adapters**. Lowered for now only because adapters come from a fixed table of first-party synthetic entry points and F-2 bars real adapters until the sandbox is security-accepted | P3, P4 |
| RLS-01 | The application role can set any tenant context | LIM | Confirmed and stated in `0011` itself. Revoking `set_config` does not help, because `SET LOCAL ca.tenant_id` needs no function privilege. Alternatives in [§5.2](#c2) | `0011:10-18`, `:24-29`; `src/cloud_autopsy/db/tenancy.py:8-10`, `:29-41` | `test_platform_tenancy_db.py:112-183` | AT-01; decision record; isolation verification at CA-MS-18 | Critical (confirmed by design comment) | Low in the current synthetic, single-tenant scope (CA-OD-005); **Critical (as reported) for multi-tenant external deployment**. The reported remedy (revoke `set_config`) is ineffective, see [§5.2](#c2) | P1 |
| RLS-02 | Tenant context could survive connection reuse by a pooler; asks for a reuse test | MIT | Context is transaction-local, re-checked before commit, and reuse of a connection is tested. Pooling requirements in [§5.3](#c3) | `src/cloud_autopsy/db/tenancy.py:29-41` | `test_platform_tenancy_db.py:167`, `:174` | AT-02, AT-03 | Medium (confirmed) | Low. Lowered: the setting is transaction-local and re-checked before commit, and the requested reuse test exists (`test_platform_tenancy_db.py:167`); no pooler exists | P1 |
| ROLE-01 | `ca_worker` can set `completed_at` on a non-terminal job, bypassing the trigger | INC | `0011:91` already constrains it. No redundant control is added | `0011:91`; `0011:113-156` | `test_platform_queue_db.py:243` | AT-05 ([§5.1](#c1)) | Medium (confirmed) | Not applicable. Incorrect: the table constraint at `0011:91` already forbids it, independently of the trigger | P1 |
| ROLE-02 | Table owners can disable RLS; `ca_migrator` can reach owner authority by `SET ROLE` | LIM | Ownership includes DDL, so revoking `ALTER` from an owner is not effective. The real gap: the migrator password sits in the secret directory that every process role is given. **Migration-credential separation is accepted by the owner as a required control** ([§5.15](#c15)) | `src/cloud_autopsy/db/bootstrap.py:18-21`, `:63-82`; `src/cloud_autopsy/db/migrate.py:52-61`; `src/cloud_autopsy/app/roles.py:116-131` | `test_platform_tenancy_db.py:92`; identity check on every connection | AT-06, AT-07, AT-07b | Low (hypothetical) | Medium in the current scope; **High before real data**. Raised: reconciliation found a concrete path the source did not, namely that the migrator password sits in the secret directory every runtime role reads. The reported remedy (revoke `ALTER` from the owner) is ineffective, see [§5.15](#c15) | P1 |
| PROC-01 | Windows grandchild processes are not terminated; `allow_unsupported_platform` is a fail-open switch | INC | Windows is refused by default. POSIX is the only supported runtime platform, and Windows production support is not a requirement, so the Windows process-tree remedy is not adopted. Secondary aspect confirmed: the worker CLI exposes the development escape hatch, so the secure operating mode must refuse it | `src/cloud_autopsy/worker/runtime.py:14-17`, `:55`, `:273` | `tests/app/test_adapter_runtime.py:178` | AT-31 | High (confirmed) | Low. Lowered: POSIX is the only supported platform and Windows production support is not a requirement. The source's second point is confirmed: the worker role exposes `--allow-unsupported-platform` (`app/roles.py:577`, `:303`). Proposed: the secure operating mode refuses it (AT-31) | P3 |
| PROC-02 | No memory, CPU or process-count limits on adapters | DOC | Correct. Only output bytes and total runtime are bounded today, and the runtime's own documentation lists the missing limits. Deferred ING-003 scope | `src/cloud_autopsy/worker/runtime.py:17-35`, `:170-225` | Output-limit and timeout tests | AT-13 | Medium (confirmed) | Medium. Unchanged | P4 |
| NET-01 | Adapters have unrestricted outbound network access, including metadata endpoints | DOC | Correct. The adapter child has the worker's network access. Deferred ING-003 scope (no inbound network, outbound allowlist) | `src/cloud_autopsy/worker/runtime.py:28-35` | None | AT-12 | Critical (confirmed) | Medium in the current scope; **Critical (as reported) for any real cloud adapter**. Lowered for now because no real adapter, credential or metadata endpoint is reachable under F-2 Tier 1 | P4 |
| CRED-01 | Child environment is clean; no test seen that proves the database socket is closed | MIT | Environment and descriptor inheritance are tested, including an inheritable socket. A real connected socket test adds confirmatory value ([§5.5](#c5)) | `src/cloud_autopsy/worker/runtime.py:107-115`, `:182-188` | `tests/app/test_process_roles.py:451`; `tests/app/test_adapter_runtime.py:135` | AT-14 | Medium (unverified) | Low. Lowered: the requested descriptor test exists (`tests/app/test_process_roles.py:451`, Linux descriptor listing); a real connected-socket test is added as confirmation (AT-14) | P5 |
| CRED-02 | Password files are written 0600 but permissions are not verified when read | LIM | Confirmed by inspection. The password file is read by path with no check of ownership, mode, directory access or symlinks. CI checks the bootstrap directory's mode in the workflow, but the process does not check anything itself ([§5.19](#c19)) | `src/cloud_autopsy/app/roles.py:116-131`; `.github/workflows/spike-ci.yml:143-160` | Workflow-level mode check only | AT-29 | Medium (confirmed) | Medium. Unchanged | P5 |
| VAL-01 | Results are bounds-checked but coverage is not semantically checked against returned resources | INC | Remedy rejected: it would reject legitimate empty inventories. The underlying concern is ARCH-01 | `src/cloud_autopsy/core/protocol.py:376-385` | As ARCH-01 | AT-27 | High (confirmed) | Not applicable. The reported remedy (resources at least equal to requested types) would reject legitimate empty inventories; the coverage concern is ARCH-01 | P12 |
| VAL-02 | No per-tenant resource quota beyond the 10,000 per-job ceiling | FUT | Per-job limits exist (`max_resources` ceiling 10,000, output bytes, runtime). Aggregate per-tenant quotas do not exist, and they will be set from measurement. No arbitrary aggregate limit is adopted | `src/cloud_autopsy/core/protocol.py:45`; `0011:72`, `:76`, `:100` | `test_platform_queue_db.py:405` | P4 rationale for the ceilings; quotas at CA-MS-18 or CA-MS-19 | Medium (confirmed) | Low. Lowered: per-job ceilings exist and data is synthetic; the proposed fixed 10,000-per-tenant quota is arbitrary, and quotas will be set from measurement | P4 |
| ID-01 | A registry entry that misclassifies a name-based type as immutable would cause collisions | MIT | `generation` is mandatory for name-based entries. A future provider type misclassified as immutable is a provider-milestone obligation | `src/cloud_autopsy/core/registry.py:133-137`, `:242-247`; `src/cloud_autopsy/core/identity.py:269-272`; `0011:55` | 50 identity vectors; registry tests | Per-provider registry review item and vectors | Medium (confirmed) | Low for the implementation (generation is mandatory); Medium for future classification. Consistent with the source | P0; CA-MS-05 to 07 |
| ID-02 | Unsalted digest of sensitive fields is reversible for low-entropy values | LIM | Confirmed (S-03-08). Two synthetic entries use `digest`, including ConfigMap `data`. Proposed: `drop` in registry `0.2`; a keyed digest only for an approved requirement and key lifecycle | `src/cloud_autopsy/core/registry.py:30-32`, `:266-284`; `src/cloud_autopsy/core/vectors/ca-resource-registry-0.1-synthetic.json:30` | Registry `sanitize` tests | AT-15 | High (confirmed) | Medium in the current scope; **High before real data**. Lowered for now only because every registry entry and value is synthetic | P5 |
| QUEUE-01 | No allowlist of error codes for `last_error` | LIM | Confirmed by inspection: `last_error` is constrained to a format in the database (`0011:81`) and by `ERROR_CODE` in `fail()`, not to a closed vocabulary or to retryability. Proposed: a closed application registry of error codes with their retry class, checked in `fail()`. A database lookup table only if a later reviewed need arises, through a new migration | `0011:81`; `src/cloud_autopsy/db/queue.py:220-237`; `src/cloud_autopsy/app/platform_worker.py:19`, `:75-76` | Bounds tests (`test_platform_queue_db.py:405`) | AT-30 | Low (confirmed) | Low. Unchanged | P1 |
| QUEUE-02 | The relay can mark an event published without delivering it | LIM | Confirmed. `published_at` is the relay's own assertion, made with its own column privilege. Delivery proof needs consumer-side evidence ([§5.13](#c13)) | `src/cloud_autopsy/db/queue.py:253-267`; `0011:233-234` | `test_platform_queue_db.py:257`; crash scenarios | AT-19 | Medium (confirmed) | Low in the current scope; Medium once external consumers exist. The reported remedy (a relay-supplied receipt checked by a trigger) does not prove delivery, see [§5.13](#c13) | P7, P12 |
| LOG-01 | Pattern-based redaction cannot catch every secret | LIM | Confirmed and documented. Proposed: event-specific field and value allowlists; pattern redaction stays as defence in depth | `src/cloud_autopsy/core/observability.py:10-14`, `:47-55`, `:65-100` | Observability tests; `test_platform_queue_db.py:518` | AT-16, AT-17 | High (confirmed by docstring) | Medium in the current scope; **High before real data**. Lowered for now because inputs are synthetic and callers pass fixed categories | P6 |
| LOG-02 | `tenant_ref` is derived from the tenant UUID and is stable | LIM | `tenant_ref` is pseudonymous and stable by design. No key management without a requirement; revisit before export (CA-MS-14) | `src/cloud_autopsy/core/observability.py:60-62`, `:334-341` | Tests that the tenant ID is never logged | Documentation; CA-MS-14 decision | Low (confirmed) | Low. Unchanged. The suggested per-deployment salt is deferred to CA-MS-14, without key management until a requirement exists | P6; CA-MS-14 |
| SC-01 | The supply-chain checker verifies neither commit signatures nor artifact or image signatures | DOC | Correct. Recorded as D9 and CA-FEAT-FND-006 for CA-MS-04. Concerns **signed release artifacts**, not signed Git commits. No rewriting of historical commits is required or proposed ([§5.20](#c20)) | FEATURE-CATALOG FND-006; `docs/platform/ca-ms-01/historical-decisions.md` (D9) | None | AT-25 | Medium (confirmed) | Medium; High before any artifact is distributed. Scope corrected: release artifacts. Commit signing is a separate control that is not required, with no history rewrite. Images are digest-pinned | P10 |
| SC-02 | Third-party imports beyond the inventory are not checked | MIT | Already enforced in CI by `supply_chain.py check` | `tools/supply_chain/supply_chain.py:1-21`, `:124-330`; `.github/workflows/spike-ci.yml:57-58` | `tools/supply_chain/test_supply_chain.py`; `offline-checks` | None new | Low (confirmed) | Not applicable. Already mitigated: `supply_chain.py check` already rejects any import that is not standard library, first-party or inventoried within its `allowed_paths` | P9 |
| CI-01 | Workflow contents were not accessible; pinning, permissions and OIDC unverified | DOC | The stated controls hold in both workflows. Remaining real gaps are in [§5.11](#c11) | `.github/workflows/spike-ci.yml:12-13`, `:24-30`, `:139-140`; `.github/workflows/incident-eval.yml:13-14`, `:27-43` | `supply_chain.py check` | P9, P10 items | Not rated (unverified; impact unknown) | Medium. Rated now that both workflows have been read: the source's provisional corrections (SHA pins, `contents: read`) are already in place; the remaining gaps are listed in [§5.11](#c11) | P9, P10 |
| TLS-01 | No TLS enforcement seen in the reviewed connection paths | DOC | **By inspection: no explicit verified-TLS configuration exists** (no `ssl_context` is passed). Plaintext traffic is **not yet demonstrated**; it must be observed. Recorded as CA-FEAT-FND-010 ([§5.12](#c12)) | `src/cloud_autopsy/db/adapter.py:51-55`; `src/cloud_autopsy/app/roles.py:131` | None | AT-08, AT-08b | High (confirmed by absence) | Medium on loopback; **High before any non-loopback connection**. Plaintext is not yet demonstrated (AT-08b); the secure mode requires verified TLS, loopback included | P2 |
| AUDIT-01 | No audit-log table or retention policy (suggests 400 days) | DOC | The audit log is planned (FND-013). Retention follows CA-DEC-005 (Proposed: 180 days for security audits). 400 days is not adopted. Append-only operation and lifecycle deletion are compatible by design ([§5.18](#c18)) | `docs/architecture/adr/CA-DEC-005.md`; FEATURE-CATALOG FND-012, FND-013 | None | AT-18, AT-21 | High (confirmed by absence) | Medium. Lowered: the audit log is already a planned CA-MS-04 feature (FND-013) and no external data exists. 400 days is not adopted; retention follows CA-DEC-005 | P7, P8 |
| CLOUD-01 | No provider-specific boundary restricts an adapter to its account or subscription | FUT | Correct and out of synthetic scope. Tier 2 work under CA-PAD-009 | CA-PAD-009 ([decisions](../../ca-ms-01/architecture-decisions.md)) | None | At the provider milestones | Medium (confirmed by absence) | Not applicable now (no real credential); **High before any real credential**. Raised for the Tier 2 gate | Tier 2 |

### <a id="observations"></a>3.1 Additional finding (Claude, not DeepSeek)

| ID | Observation | Class | Disposition | Source references | Required verification | Reconciled severity | WP |
|---|---|---|---|---|---|---|---|
| CA4-OBS-01 | `ca_platform_app` holds table-level `INSERT` on `ca_platform.job`, and the state-machine trigger runs on `UPDATE` only. By inspection, the role can insert a job that is already `leased`, `succeeded` or `failed`, with `attempts` up to `max_attempts`. A terminal job inserted this way gets no outbox event | DEF (by inspection) | **Accepted by the owner as a high-priority implementation verification target.** First reproduce the unauthorized initial states against real PostgreSQL (AT-04a). Only then correct the privileges in a **new additive migration** (`0011` is frozen), granting `INSERT` only on the enqueue columns, and show that the reproduction now fails (AT-04b) | `0011:66-92`, `:224`; `src/cloud_autopsy/db/queue.py:126-130` | AT-04a, AT-04b | Low while synthetic (no outbox event, application role trusted); verification is a high priority because the privilege model is the documented boundary | P1 |

## <a id="s-03"></a>4. Twelve-security-item reconciliation (S-03-01 to S-03-12)

All twelve items stay open for specialist review. None is marked accepted.

| Item | Change | Related findings | DeepSeek rating | Class | Status after reconciliation | Verification today | Required for specialist review | WP |
|---|---|---|---|---|---|---|---|---|
| S-03-01 | Migration `0011`: RLS, `ca.tenant_id`, `current_tenant()` | RLS-01, RLS-02, ROLE-01 | Critical | LIM | Defence in depth against application mistakes, not against a compromised application role | `test_platform_tenancy_db.py` | Tenant-authority decision; pooling requirements | P1 |
| S-03-02 | Four platform roles and grants | ROLE-02, CA4-OBS-01 | Medium | DEF (CA4-OBS-01) | Reproduction, then column-level `INSERT`; migrator separation | `test_platform_tenancy_db.py:92`; `test_platform_queue_db.py:243` | Privilege matrix review | P1 |
| S-03-03 | `worker/runtime.py` child processes | ARCH-02, PROC-01, PROC-02, NET-01, CRED-01 | Critical | LIM | Process separation, not a sandbox | `tests/app/test_adapter_runtime.py` | Sandbox selection, limits, escape tests | P3, P4 |
| S-03-04 | `core/protocol.py` result validation | ARCH-01, VAL-01, VAL-02 | High | MIT | Scope, type and limit checks tested; coverage asserted | Protocol contract tests | Parser fuzzing; zero-resource result | P12 |
| S-03-05 | `core/identity.py` encoding and parsing | ID-01 | Medium | MIT | Generation rule enforced | 50 vectors, independent checker | Adversarial encoding cases | P12 |
| S-03-06 | `core/observability.py` redaction | LOG-01, LOG-02 | High | LIM | Pattern redaction only | Redaction and leakage tests | Event allowlists | P6 |
| S-03-07 | `db/queue.py` lease, retry, outbox | QUEUE-01, QUEUE-02, CA4-OBS-01 | Medium | LIM | At-least-once; the relay's mark is self-asserted; error codes format-checked only | 168 PostgreSQL tests in CI | Trust boundary; error-code registry; insert path | P1, P7 |
| S-03-08 | Registry `drop` and `digest` | ID-02 | High | LIM | `digest` is unkeyed | Registry tests | Registry `0.2` with `drop` | P5 |
| S-03-09 | `app/roles.py` process roles and local consumer | ROLE-02, CRED-01, CRED-02 | Medium | LIM | Identity check on every connection; the shared secret directory exposes the migrator; files are not checked | `tests/app/test_process_roles.py` (23); DB identity test | Credential-file checks; migrator isolation | P1, P5 |
| S-03-10 | `api/transport.py` request instrumentation | LOG-01 | Low | MIT | Fixed templates and categories only | API instrumentation tests | Event schema | P6 |
| S-03-11 | Collector telemetry | LOG-01 | Low | MIT | No path, token, object name or payload | Collector telemetry tests | Event schema | P6 |
| S-03-12 | Adapter isolation from worker credentials | CRED-01, ARCH-02 | Medium | MIT | Environment and descriptors controlled; not a sandbox | `test_process_roles.py:451` | Real-socket test; sandbox | P3, P5 |

## <a id="technical"></a>5. Technical reconciliation

### <a id="c1"></a>5.1 ROLE-01: `completed_at` and terminal states

`0011:91` enforces `completed_at IS NOT NULL` exactly when the state is `succeeded` or `failed`, and the update trigger makes terminal states final (`0011:125-127`). Regression test plan (AT-05, database tests, no migration change):
1. the constraint exists in `pg_constraint` on `ca_platform.job` with that expression;
2. as `ca_worker`, setting `completed_at` on a `leased` job without changing state fails with SQLSTATE 23514;
3. as `ca_worker`, setting `succeeded` without `completed_at` fails with 23514;
4. clearing `completed_at` on a terminal job fails (covered by `test_platform_queue_db.py:243`);
5. after the CA4-OBS-01 correction, `ca_platform_app` cannot insert `completed_at` at all.

### <a id="c2"></a>5.2 RLS-01: tenant authority against a compromised application role

**What holds today.** RLS is forced, composite foreign keys keep every association inside one tenant, missing context fails closed, and a switch inside a transaction is rolled back. These protect against **application mistakes**.

**What does not hold.** Any role that can run SQL can choose any tenant. `SET LOCAL ca.tenant_id = '...'` needs no function privilege, and custom settings cannot be privilege-restricted in PostgreSQL.

| Alternative | Where tenant authority comes from | Protects against a compromised app role? | Cost and fit |
|---|---|---|---|
| A. Status quo, documented | The application chooses | No | None. Adequate only while synthetic and single-tenant |
| B. Per-tenant database login roles | RLS keyed on `current_user` or role membership | Yes, for a process holding only that tenant's credential | A role and credential per tenant; a pool per role |
| C. Database or deployment per tenant | Physical separation | Yes, within the deployment's credential scope | Matches CA-OD-005; operational cost grows with tenants |
| D. Security-definer API with no direct table grants | A session bound at authentication | Only if a component the application cannot impersonate creates the binding | Larger change; needs review |
| E. Signed tenant tokens verified in the database | An issuer the application does not control | Only if the key is unreachable by the application and the owner | Needs an extension (a dependency decision) and key management |

**Proposal.** Keep A for CA-REL-0 and CA-REL-1. In P1, write a decision record recommending C for initial external deployments and B as the multi-tenant path, decided at CA-MS-18 with specialists and a penetration test. AT-01 documents the limitation.

### <a id="c3"></a>5.3 RLS-02: pooling-specific requirements

1. Transaction or session pooling only; statement pooling is unsupported.
2. No session-level tenant setting anywhere (a static check), and `tenant_transaction` asserts the setting is empty before setting it.
3. `DISCARD ALL` on release in session pooling.
4. One pool per database role, so the per-connection identity check stays meaningful or moves to pooler authentication per role.
5. No server-side prepared statements spanning transactions unless the pooler supports them.
6. Run the tenancy suite through the pooler in CI before any pooled deployment.

### <a id="c4"></a>5.4 ARCH-01, ARCH-02 and VAL-01

Coverage stays `adapter_asserted` until a provider milestone verifies it. An empty inventory is a legitimate `complete` result, and no "at least one resource per type" rule is adopted. Process separation (ARCH-02) is not claimed as a sandbox anywhere. The sandbox work is P3 and P4.

### <a id="c5"></a>5.5 CRED-01: value of a real connected-socket test

Existing tests plant credentials in the environment and an inheritable listening socket. A real connected `pg8000` socket test adds evidence for the driver's own socket, a TLS-wrapped socket after P2, and a password file that has been opened and read. AT-14 is one integration test, not a new control.

### <a id="c6"></a>5.6 ID-01: implementation versus classification

The implementation is correct. The remaining risk is a future provider type wrongly entered as `immutable`: a registry-authoring obligation for CA-MS-05 to 07 (a checklist item and vectors).

### <a id="c7"></a>5.7 ID-02: drop rather than retain unsalted hashes

Registry `0.2` uses `drop` for every current `digest` entry, and `0.1` stays frozen. A keyed digest only with (a) an approved requirement, (b) an approved key lifecycle and (c) security acceptance.

### <a id="c8"></a>5.8 LOG-01: event-specific allowlists

Each event name has a registered schema of permitted fields, types and value forms. Unregistered events and fields are dropped and counted. Pattern redaction stays as a second layer.

### <a id="c9"></a>5.9 LOG-02: stable tenant references

Pseudonymous and stable by design. Anyone with the logs and a tenant UUID can attribute that tenant's telemetry; within a single-tenant deployment this adds nothing. No keyed reference without a requirement. Revisit at CA-MS-14 and CA-MS-18.

### <a id="c10"></a>5.10 SC-01 and SC-02: supply chain

SC-02 is enforced today by `supply_chain.py check`. SC-01 (provenance and signatures) is P10 ([§5.20](#c20)). Advisory scanning (D6) and history secret scanning (R-09) are P9.

### <a id="c11"></a>5.11 CI-01: remaining real gaps in both workflows

Both workflows already pin Actions by full SHA, use `permissions: contents: read`, disable checkout credential persistence, install Python packages with `--require-hashes`, verify `kind` and `kubectl` by SHA-256, and pin images by digest. Remaining gaps:

| Gap | Where | Existing record | Proposed handling |
|---|---|---|---|
| Python patch version floats (`"3.13"`) | Both | D3 | P9; needs a CI change approval |
| Runner image label `ubuntu-24.04` is mutable | Both | Not recorded | P9: record the image version per job, or accept as residual |
| No advisory scanning | Both | D6 | P9, TR-03 |
| Working-tree regex secret scan only | `offline-checks` | R-09 | P9, TR-04 |
| No release provenance or signatures | Both | D9 | P10, TR-06 |
| `pip` from `setup-python` is unpinned | Both | Not recorded | P9 |
| Ruleset requires 2 of 8 jobs | Ruleset 27133931 | Not recorded | Owner decision; settings change, not executed |
| `incident-eval.yml` has no concurrency group | `incident-eval.yml` | Not recorded | Low; record |

### <a id="c12"></a>5.12 TLS-01: verified PostgreSQL TLS

**What is established.** By inspection, `db/adapter.py` builds `pg8000.native.Connection(...)` without an `ssl_context`, so there is **no explicit verified-TLS configuration**. Whether a given connection is actually plaintext has **not been demonstrated**: that depends on the driver's behaviour and the server's settings, and it must be observed.

**Observation first (P2, before any change).** A database test opens a connection exactly as the process roles do and reads `pg_stat_ssl` for its own backend (`SELECT ssl, version FROM pg_stat_ssl WHERE pid = pg_backend_pid()`). It records the actual result for the current configuration and for a server with `ssl = on`.

**New secure operating mode.**
- Built with the standard library: `ssl.create_default_context(ssl.Purpose.SERVER_AUTH, cafile=<configured CA>)` (`CERT_REQUIRED`, hostname checking), with `minimum_version` of at least TLS 1.2, passed as pg8000's `ssl_context`.
- **Verified TLS is required for every connection in this mode, loopback included.** There is no insecure fallback: a server that declines TLS, a certificate that does not verify or a hostname mismatch is a refusal.
- `check_hostname` is never disabled; connections use the certificate's DNS name or IP SAN.
- Server side: `ssl = on`, `hostssl` rules only, and `hostnossl` rejected, loopback included.
- The existing plaintext loopback behaviour may remain only as an explicitly named **disposable-development mode** for the existing synthetic tests until P2 migrates them. It is never selected implicitly and is refused for any non-loopback host.
- Tests (AT-08, AT-08b): `pg_stat_ssl` shows TLS for every secure-mode connection; wrong CA, wrong hostname, expired certificate, server TLS off and attempted downgrade are all refused.

Specialist dependency: the verification policy and the certificate lifecycle (security reviewer). CI certificate generation is TR-01.

### <a id="c13"></a>5.13 QUEUE-01 and QUEUE-02: queue semantics and delivery trust

**QUEUE-01.** Error codes are format-checked in the database and the application, not semantically. Proposed: a closed application registry mapping each error code to its retry class, checked in `fail()`, so an unknown code or an inconsistent retry flag is refused (AT-30). No change to `0011`.

**QUEUE-02.** `published_at` means "**the relay reports that `publish()` returned without error**". Proposed boundary:
1. The relay is trusted for liveness and ordering. A compromised relay can suppress or falsely mark delivery; it cannot create, alter or redirect events.
2. Delivery proof is on the consumer side: an idempotent consumer ledger keyed by `event_id`, and a read-only reconciler that compares it with the outbox.
3. External consumers (later) return a receipt bound to `(tenant_id, event_id, payload digest)`, signed with a key the relay does not hold.
4. Product text says "published by the relay", never "delivered", until then.

### <a id="c14"></a>5.14 VAL-02: per-job limits and aggregate quotas

Per-job limits exist. Aggregate quotas will be set from measurement at CA-MS-18 or CA-MS-19. The per-job ceilings get a recorded rationale or a provisional marking in P4.

### <a id="c15"></a>5.15 ROLE-02: owner authority and migration credentials

Revoking `ALTER` from an owner is ineffective and is not proposed. **Migration-credential separation is a required control (owner disposition, 2026-12-10).** `VALID UNTIL` alone is not relied on: it limits password authentication only, does not end sessions that are already open, and does not apply to other authentication methods. Design:
1. **Separate credential.** The migrator credential is stored apart from the runtime roles' credentials and is never given to a process role. A process role refuses to start if it can read any migrator credential (AT-06).
2. **Explicit privilege window.** Outside a migration window, `ca_migrator` is `NOLOGIN` **and** its `SET` option on `ca_owner` membership is removed. Opening a window: grant `LOGIN` and the `SET` option, optionally with `VALID UNTIL` as an extra limit. `pg_hba.conf` admits the migrator only from the migration host, with a password-based method.
3. **Explicit closure.** At the end of the window: `ALTER ROLE ca_migrator NOLOGIN`; remove the `SET` option; terminate any remaining `ca_migrator` backends (`pg_terminate_backend` for each row of `pg_stat_activity` with `usename = 'ca_migrator'`); then verify that none remain. A failed closure is an error, never a warning.
4. **Audit.** Window open, migrations applied, closure and the termination count are written to the audit log (P7).
5. **Tests.** AT-07: no migrator login and no `SET ROLE ca_owner` from a runtime role outside a window. AT-07b: a migrator session opened during a window is terminated at closure, and a new login then fails.

### <a id="c16"></a>5.16 PROC-01 and PROC-02: platform and resource limits

POSIX is the only supported platform, and Windows is not a requirement (PROC-01). Resource limits (PROC-02): `rlimit` for address space, CPU seconds, open files, process count and core size, plus cgroup v2 memory, CPU and PID limits where a delegated cgroup is available. The selected sandbox mechanism ([§5.21](#c21)) may provide these directly. Absence of a mechanism is reported, and an adapter is refused if its required limits cannot be applied.

### <a id="c17"></a>5.17 NET-01 and CLOUD-01

NET-01: a network namespace with no interfaces except a downed loopback is the CA-MS-04 synthetic policy (no network at all). An outbound allowlist for real providers is designed in P4 and implemented only under Tier 2. CLOUD-01: credential brokering and cloud-scope verification are Tier 2 work under CA-PAD-009.

### <a id="c18"></a>5.18 AUDIT-01: retention, append-only and lifecycle deletion

- Retention follows CA-DEC-005 (Proposed: 180 days for security audits), kept as configuration per class. 400 days is not adopted. The value is a database and privacy specialist decision.
- Operational roles have `INSERT` only, and records form a per-tenant hash chain.
- Only `ca_lifecycle`, through one purge function, removes whole expired segments, after writing a checkpoint that becomes the new chain anchor, so verification reports `purged_by_policy`, not `tampered`.
- Deletion requests override routine retention and produce a retained deletion record.

### <a id="c19"></a>5.19 CRED-02: credential files on the supported platform (POSIX)

Before reading a credential, a process role verifies, using POSIX mechanisms:
1. **Directory:** `lstat` shows a real directory, not a symlink; it is owned by the process's effective UID (or root); its mode grants nothing to others (`mode & 0o007 == 0`), and group access only if a named group policy allows it.
2. **File open:** `os.open(path, O_RDONLY | O_NOFOLLOW | O_CLOEXEC)`, relative to a directory descriptor (`dir_fd`), so neither a symlink nor a path swap after the check is followed.
3. **File checks on the open descriptor (`fstat`):** a regular file; owned by the effective UID; `mode & 0o077 == 0`; one hard link (`st_nlink == 1`); a bounded size.
4. **Failure:** any check failing is a configuration error (exit 2) that names the check, never the content.
5. **Tests (AT-29):** a symlinked file, a symlinked directory, a group- or world-readable file, a wrong owner (where the test can arrange it), extra hard links and an oversized file are all refused.

This replaces nothing in the CI workflow: the bootstrap secret's mode is set for the container's own reading and stays as it is.

### <a id="c20"></a>5.20 SC-01: signed release artifacts, not signed commits

SC-01 concerns **release artifacts**: built distributions and their SBOM, with provenance that binds them to the source commit and workflow. **Signed Git commits are a separate control.** If ever adopted, they apply only to new commits. **No rewriting of historical commits** is required or proposed, and existing tags, PR #14 and archived evidence stay unchanged. P10 verifies the signature of the artifact it builds (AT-25).

### <a id="c21"></a>5.21 Sandbox mechanism selection

The mechanism is **chosen on security properties, operational complexity and maintenance, not to avoid a dependency**. P3 starts with this comparison, finished with a prototype on the CI runner, and the selection is recorded as a decision for the security reviewer's acceptance:

| Option | Security properties | Operational complexity | Maintenance |
|---|---|---|---|
| First-party launcher (standard library and `ctypes`: namespaces, `no_new_privs`, rlimits, Landlock) | Namespaces and Landlock are sound kernel features. A seccomp filter would be hand-written BPF. Correctness depends entirely on first-party code that has had no outside review | Low to deploy; needs user namespaces or a capability-holding launcher | High: kernel-feature probing and security-critical code maintained in-house |
| bubblewrap | Mature and widely deployed (Flatpak); namespaces, bind mounts and seccomp from a supplied filter | Low; one binary; needs unprivileged user namespaces or the setuid build | Low: maintained upstream; distribution packages |
| nsjail | Namespaces, cgroups, rlimits, seccomp policy language, network isolation in one tool | Medium; configuration language to learn | Medium: maintained upstream; often built from source |
| gVisor (`runsc`) | Strongest isolation of the set: a user-space kernel reduces host kernel exposure | High; a container runtime; a performance cost | Medium: active upstream, frequent releases |
| Container per adapter (existing runtime, dropped capabilities, seccomp default profile, no network) | Well understood; isolation depends on the runtime's configuration | Medium; needs a container runtime on the worker host | Low to medium |

Interim position: **no preference** until the comparison and prototype are recorded. Licence, pinning and admission go through TR-02 and the dependency categories in [F-2 §5.1](../governance-amendment-f2.md#dependency-categories).

## <a id="summary"></a>6. Summary

| Class | Original findings (25) |
|---|---|
| DEF | None among the original findings. CA4-OBS-01, the additional Claude finding, is DEF (by inspection) |
| LIM | RLS-01, ROLE-02, CRED-02, ID-02, QUEUE-01, QUEUE-02, LOG-01, LOG-02 (8) |
| DOC | ARCH-01, ARCH-02, PROC-02, NET-01, SC-01, CI-01, TLS-01, AUDIT-01 (8) |
| MIT | RLS-02, CRED-01, ID-01, SC-02 (4) |
| INC | ROLE-01, PROC-01, VAL-01 (3) |
| HYP | None |
| FUT | VAL-02, CLOUD-01 (2) |

**Severity changes.** DeepSeek rated 3 findings Critical, 7 High, 10 Medium and 4 Low, and left CI-01 unrated. For the current synthetic, single-tenant scope:

| Change | Findings |
|---|---|
| Lowered | ARCH-01, ARCH-02, RLS-01, RLS-02, PROC-01, NET-01, CRED-01, VAL-02, ID-01 (implementation), ID-02, QUEUE-02, LOG-01, TLS-01, AUDIT-01 (14) |
| Not applicable (incorrect finding or remedy, or already mitigated) | ROLE-01, VAL-01, SC-02 (3) |
| Raised | ROLE-02 (1) |
| Unchanged | PROC-02, CRED-02, QUEUE-01, LOG-02, SC-01 (5) |
| Not applicable now; High at the Tier 2 gate | CLOUD-01 (1) |
| Rated for the first time | CI-01 (1) |

Nothing is rated Critical **in the current scope**. DeepSeek's Critical rating is kept for ARCH-02, NET-01 and RLS-01 at the gates they concern: real or third-party adapters, and multi-tenant external deployment. Each change is justified in its row. Before real data, Tier 2 or distribution, these are **High or Critical**: ARCH-02, NET-01, RLS-01 (Critical); ROLE-02, ID-02, LOG-01, TLS-01, SC-01, CLOUD-01 (High). Under F-2 they stay open blockers for those gates until fixed and verified, or accepted by the independent authority.

**B-AIR-1 is resolved (2026-12-10):** the source is stored unchanged and checksum-verified, the baseline and supply date are confirmed, the generation date is recorded as unknown, the inventory of 25 original findings matches the source, and every original severity is recorded with its reconciliation.
