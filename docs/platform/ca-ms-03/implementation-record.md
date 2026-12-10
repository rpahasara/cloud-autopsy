# CA-MS-03 implementation record

**Status: INTEGRATED AND ACCEPTED; COMPLETED WITHIN THE F-1 INTERNAL ENGINEERING SCOPE (2026-12-10)**, see [§17](#integration). Sections 1 to 16 are the record as written before integration and are unchanged; where they say "pending integration", the qualifier is lifted by §17. Originally: in progress, not integrated, not accepted. The work was built on branch `feat/ca-ms-03-platform-core` (PR #57), under the separate internal engineering GO of 2026-12-09 and the staged exception F-1 ([CA-MS-01 dispositions](../ca-ms-01/dispositions.md#f-1)). Synthetic data only. No statement here is an independent verification, a security acceptance or a claim of production or commercial readiness.

Plan, baseline inventory and pinned hashes: [README.md](README.md).

## 1. Status vocabulary used here

| Term | Meaning in this record |
|---|---|
| Implemented | Code and developer-authored unit or component tests on the branch |
| Internally verified | Implemented and exercised end to end by developer-authored CI against real PostgreSQL 18.6 (`db-integration`) |
| Partial | Part of the feature's acceptance criteria met; the missing part is named |
| Deferred | Not done in CA-MS-03; the receiving milestone is named |

Every status carries the qualifier **pending integration** until the branch is integrated into `main` and accepted by the owner.

## 2. Feature evidence

### <a id="fnd-007"></a>CA-FEAT-FND-007 Platform module structure and process roles: Implemented

- Tiers: `contracts`, `engine` and `core` are pure (no I/O modules); `worker` may use `contracts` and `core`; `db` may use `contracts`, `core` and `engine`; `api`, `collector` and `synthetic` keep their existing edges; `app` composes all.
- Enforcement: `tools/supply_chain/supply_chain.py` section `layers` (`LAYER_RULES`, `PURE_LAYERS`, `PURE_FORBIDDEN`), run in `offline-checks`; `LayerTests` (7 tests).
- `tests/contracts/test_isolation.py` treats `worker` as an I/O package, because it starts processes.
- **Process roles (P9, final scope GO of 2026-12-09):** `app/roles.py` runs `api`, `worker` and `relay` as separate OS processes (`python -I tools/platform_role.py <role>`), each with one responsibility and one least-privilege database role (`ca_engine`, `ca_worker`, `ca_relay`); every connection of every role, the API included, is checked for the role's own database user, no superuser and no RLS bypass (and, for the API, read-only by default), and a rejected connection is closed ([§16](#integration-gate)). Bounded idle polling, bounded and capped reconnection, controlled shutdown on SIGTERM/SIGINT (the step in progress finishes, nothing new is claimed), typed exit codes. Startup, shutdown and local synthetic procedures: [process-roles.md](process-roles.md). The existing API entry point and its loopback-only restriction are unchanged.
- Evidence: `tests/app/test_process_roles.py` (23 offline tests: configuration refusals, bounded retries, no claim after shutdown, second-signal interrupt, database identity checks for all three roles, consumer single writer and recovery, adapter receives no database credentials or descriptors) and `tests/integration/test_platform_processes_db.py` `ShutdownTests` (real processes: SIGTERM mid-job and while idle, unreachable database, relay database role, API role on loopback, API role refusing unexpected database identities).
- **Not in scope:** deployment manifests, orchestration, supervisors, service mesh, new infrastructure or public endpoints.

### <a id="urm-001"></a>CA-FEAT-URM-001 Resource identity `ca-resource-identity/0.1`: Implemented

- `car:<provider>:<partition>:<scope...>:<type>:<native-id>[/<sub-scope>]`, every component percent-encoded over the unreserved set with upper-case hex; NFC only; control, format, surrogate and separator characters refused; bounded lengths and scope depth.
- Scope comes only from the trusted `Binding` (tenant, binding, provider, partition, scope, allowed sub-scopes), never from adapter output.
- Re-creation is distinguished by a generation value where the type declares one (S3 `CreationDate`, GCS `timeCreated`); case-insensitive providers (Azure) are case-folded by declaration.
- Evidence: `tests/contracts/test_resource_identity.py` (25 tests); 50 vectors in `core/vectors/ca-resource-identity-0.1.json` checked by the Python implementation and by `tests/contracts/independent/resource_identity_check.py`, written separately with `urllib.parse` (`PASS 50 vectors`). Synthetic vectors cover Kubernetes, AWS, Azure and GCP, collisions, re-creation and malformed input.
- Existing evidence identities are untouched: no contract profile, evidence identity or archived digest changed (§4).

### <a id="urm-002"></a>CA-FEAT-URM-002 Resource type registry `ca-resource-registry/0.1`: Implemented

- Exact-version document; malformed entries, unsupported versions and ambiguous registrations (duplicate type, case-folded duplicate, duplicate provider plus native type) are rejected; unknown types are rejected.
- 11 synthetic entries (5 Kubernetes, 2 AWS, 2 Azure, 2 GCP). Capabilities are **declared**, never verified: `capability_status` reports `declared`, and [PROVIDER-COVERAGE](../../product/PROVIDER-COVERAGE.md) is unchanged. No new provider is implemented.
- Sensitive fields are dropped or replaced by `ca-sensitive-sha256/0.1:` digests (review item S-03-08).
- Evidence: `tests/contracts/test_resource_registry.py` (17 tests).

### <a id="ing-001"></a>CA-FEAT-ING-001 Adapter protocol `ca-adapter-protocol/0.1`: Implemented

- Manifests bound to a canonical digest and to exact protocol and registry versions; jobs authorized only for the manifest's declared types, operations and limits, and for sub-scopes the binding allows.
- Results outside the job's tenant, binding, scope, types, operations or limits are rejected as a whole; gaps use a closed reason set.
- Synthetic adapters only (`worker/adapters/synthetic_adapter.py`); no real provider; Kubernetes collector permissions unchanged (CA-MS-05 owns Kubernetes integration).
- Evidence: `tests/contracts/test_adapter_protocol.py` (13 tests).

### <a id="ing-003"></a>CA-FEAT-ING-003 Adapter runtime: Partial; not a sandbox; POSIX only

Implemented (`worker/runtime.py`, standard library only):
- fixed, approved entry points: scripts directly inside `worker/adapters`, never chosen by a job payload;
- a separate process per run (`python -I -S -B`), no shell, no credentials, a minimal environment, a fresh temporary working directory removed afterwards;
- bounded stdout and stderr, a wall-clock timeout, termination of the process group on POSIX, structured failure reports (`timeout`, `output_limit`, `exit_nonzero`, `spawn_failed`, `orphaned_output`, `cleanup_failed`, `rejected`);
- a bounded total runtime, cleanup included: job timeout + `TERMINATION_GRACE_S` (2 s) to kill and reap + 2 s for the output readers; a stream still held by a surviving process is never waited for (the run fails closed with `orphaned_output`); an interruption kills the child ([§9](#verification-e)).

Evidence: `tests/app/test_adapter_runtime.py` (19 tests; one POSIX-only test skips on Windows and runs in CI on Linux).

**Supported platform: POSIX only.** On Windows only the adapter process itself is killed; its grandchildren survive. `AdapterRuntime` therefore refuses to start on Windows unless a caller opts in explicitly (`allow_unsupported_platform=True`, used only by local development tests).

**Not implemented, deferred to CA-MS-04:** own OS identity per adapter, no inbound network, outbound allowlist, filesystem confinement and escape tests. **Process separation is not a sandbox**: a hostile adapter runs with the worker's OS user and network access (CA-PRISK-024).

### <a id="fnd-009"></a>CA-FEAT-FND-009 Tenant-aware schema foundation: Internally verified (scope: schema `ca_platform`)

- Migration `0011_platform_tenancy_queue.sql`, additive; 0001 to 0010 byte-identical (pinned by `tests/app/test_platform_compatibility.py`).
- New schema `ca_platform`: `tenant`, `provider_binding`, `resource_identity`, `job`, `outbox_event`; tenant-qualified primary keys and composite tenant foreign keys, so a row can never reference another tenant's binding or job.
- Row-level security enabled and **forced** on every table, keyed on the transaction-local setting `ca.tenant_id` through `ca_platform.current_tenant()`, which returns NULL unless the setting is a lowercase UUID: missing or malformed context sees and writes nothing.
- Roles (all `NOSUPERUSER NOBYPASSRLS NOINHERIT`): `ca_platform_admin`, `ca_platform_app`, `ca_worker`, `ca_relay`; column-level grants; no DELETE or TRUNCATE; no privilege on schema `ca`, and the historical roles have none on `ca_platform`.
- `db/tenancy.py` runs every statement in one tenant transaction and refuses to commit if the setting changed.
- No historical evidence is assigned to a tenant; no tenant is fabricated.
- Evidence (CI, PostgreSQL 18.6): `tests/integration/test_platform_tenancy_db.py`, isolation, fail-closed context, cross-tenant writes refused (42501), forged associations refused (23503), context not leaking to the next transaction, tenant switch rolled back, digest-verified bindings, role attributes and privileges; plus an **upgrade test** that applies 0001 to 0010, seals and investigates the config-cause bundle, applies 0011, and checks that the `ca` schema snapshot, the ledger and the result digest are unchanged and no tenant exists. Fresh creation is covered by every other integration class.
- **Limitation:** the historical `ca` schema is not tenant-keyed; tenancy of evidence, runs and results is future work (CA-MS-18 for full multi-tenancy). Row-level security is one layer (CA-PRISK-025).

### <a id="fnd-008"></a>CA-FEAT-FND-008 PostgreSQL job queue and outbox: Internally verified

*Reconciled with the final matrix ([§12](#completion-matrix)): real-process crash injection, the criterion this heading once listed as outstanding, is implemented and verified in [§13](#crash-recovery).*

- `db/queue.py`: idempotent enqueue (same key and payload returns the existing job; a different payload is refused); typed job payloads; `FOR UPDATE SKIP LOCKED` claims with a random lease token; lease expiry recovery; refusal of stale acknowledgements; bounded retries with exponential backoff; exhausted expired leases failed; a transactional outbox written only together with job completion (enforced by trigger); an atomic relay that marks each event published once.
- Job state machine enforced by trigger (`queued → leased → succeeded | queued | failed`; terminal states final; immutable identity columns).
- **Semantics: at-least-once.** A job may execute more than once (for example after a lease expires); handlers must be idempotent. Identity recording is idempotent (`ON CONFLICT DO NOTHING`), and outbox events are unique per job and type. **Exactly-once is not claimed.**
- No broker and no workflow engine.
- Evidence (CI, PostgreSQL 18.6): `tests/integration/test_platform_queue_db.py`, 15 `QueueTests` (6 threads over 40 jobs claim each job exactly once, stale worker refused, interruption and restart recovery, duplicate execution with an idempotent handler, bounded retries, backoff, rollback leaves no partial effects, outbox only with completion, relay failure publishes nothing, cross-tenant claims and acknowledgements refused, state machine and column privileges) and 4 `WorkerEndToEndTests` (queue, protocol, runtime and identities together, including out-of-scope adapter output failing the job and recording nothing).

### <a id="fnd-011"></a>CA-FEAT-FND-011 Platform observability: Internally verified for in-process signals (no exporter)

*Reconciled with the final matrix ([§12](#completion-matrix)): API and collector signals are implemented (below). External exporters are disposed to CA-MS-14.*

Implemented (`core/observability.py`, standard library only):
- JSON-line structured logs to a caller-supplied sink; correlation ID, trace ID and span ID from context variables; spans with latency histograms;
- thread-safe counters, gauges and fixed-bucket histograms; job outcome, failure and latency metrics; adapter run, failure and timeout counters and durations; queue depth by state, oldest job age and expired leases;
- redaction: credential-like keys and credential-shaped values replaced, payload-like fields omitted, tenants logged only as an opaque `tenant_ref`, strings truncated (S-03-06);
- failure isolation: no method raises; instrumentation failures are counted (`instrumentation_errors_total`) and never change or abort the observed work.

Evidence: `tests/app/test_observability.py` (11 tests, including a log scanner for planted synthetic secrets, raw tenant IDs and native payload values, and failing-sink and failing-metrics cases) and the observed end-to-end worker test in `test_platform_queue_db.py`.

**API and collector (P11, final scope GO of 2026-12-09):**
- API: the loopback transport reports every answered request to `Observer.api_request`: `api_requests_total` (method, fixed route template, status class), `api_request_duration_ms` (route), `api_errors_total` (route, error category from the fixed `ERROR_CODES` set, else `other`). A per-request ID is the log correlation ID only: never a label and never sent to the client. Responses are byte-identical with and without instrumentation.
- Collector: `app/collector_telemetry.py` wraps the transport (`collector_requests_total` and `collector_request_failures_total` by operation category and status class or fixed failure code, `collector_request_duration_ms`) and derives session signals afterwards from what the collector already returned (`collector_session_duration_ms`, `collector_collections_total` by resource, outcome and error, `collector_batches_total` by outcome, `collector_gaps_total` by outcome and typed reason, restarts, reconnects and relists, `collector_withheld_total` by code). `tools/collect_k8s.py --telemetry NEW_FILE` writes them; without it nothing changes. Recordings, bundles and reports are byte-identical with and without it.
- Cardinality: labels are fixed categories only, and each metric is capped at `MAX_SERIES_PER_METRIC` (200) label sets; excess series are dropped and counted (`metrics_series_dropped_total`).
- Evidence: `tests/api/test_api_observability.py` (5 tests) and `tests/collector/test_collector_telemetry.py` (7 tests), including byte identity, failing sinks, fixed labels only and scans for tokens, run IDs, paths, namespaces, resourceVersions and planted values.

**Deferred (owner disposition, 2026-12-09):** external exporters (Prometheus, OTLP; CA-PAD-017 specifics) to CA-MS-14. Distributed trace propagation across processes is not implemented. Redaction is pattern based and cannot recognise every secret.

## 3. Test-expectation changes (recorded for review)

No assertion was removed and no historical expected output was replaced. These existing tests counted the migration or role set and were updated because migration 0011 and four roles were added. Two further CA-MS-03 test inputs or expectations changed in the pre-integration corrections; they are the last two rows:

| Test | Change |
|---|---|
| `tests/integration/test_postgres.py` applied migrations | 10 → 11 |
| `tests/integration/test_postgres.py::test_runtime_roles_are_not_privileged` | role count 10 → 14, plus an assertion that the four platform roles are present |
| `tests/integration/test_db_offline.py::test_discovery_and_contiguity` | discovery list gains `0011_platform_tenancy_queue.sql` |
| `tests/integration/test_watch_migration_db.py` | its final upgrade step applied "every remaining migration" (0010 alone, until 0011 existed); it now applies an explicit 0001 to 0010 set, so it still tests 0010 alone |
| `tests/contracts/test_adapter_protocol.py::test_partial_and_failed_results_carry_typed_gaps` (CA-MS-03 test) | its partial-result fixture claimed full coverage of `configMap/payments` while reporting a gap there; that contradiction is now rejected (finding A), so the fixture no longer claims coverage of the gapped scope. The assertion is unchanged |
| `tests/integration/test_platform_queue_db.py::test_successful_acquisition_records_identities_and_one_event` (CA-MS-03 test) | the `acquisition.completed` payload now lists its gaps and states `coverage_assertion` and `complete_coverage_asserted` (finding B); the expected payload was updated from `"gaps": 0`, and summary assertions were added |

## 4. Compatibility

| Item | Result |
|---|---|
| Contract profiles 1 to 5, rule profiles 1 to 4, migrations 0001 to 0010 | Byte-identical; pinned by `tests/app/test_platform_compatibility.py` (hashes in [README §2](README.md)) |
| Candidate `7796c08`, its manifest, archived evidence | Unchanged (evidence and candidate tree hashes pinned) |
| Offline replay of the six `examples/bundles` | Identical result digests to the baseline (README §1.4), re-run locally on the branch |
| Existing local suites | contracts 298 (234 + 64 new), engine 154, api 55, app 101 (66 + 35 new; 4 skipped on Windows), eval 19, collector 195; all OK (after the [§9](#verification) corrections). Final scope additions: [§15](#final-verification) |
| Database integration (CI) | 167 tests OK, none skipped (140 before the [§9](#verification) regression tests, 154 after them, 167 with the process-role tests) |

## <a id="design-choices"></a>5. Implementation-level design choices (for specialist review, not decisions)

- Identifier encoding: percent-encoding over the unreserved set, NFC, explicit generation; versioned `ca-resource-identity/0.1`.
- Registry `ca-resource-registry/0.1` and protocol `ca-adapter-protocol/0.1` as exact versions with canonical digests.
- New platform objects in a separate schema `ca_platform`, so the historical `ca` schema and its privilege tests are untouched.
- Tenant context as a transaction-local setting validated in SQL; forced RLS; composite tenant keys.
- At-least-once queue with leases and a transactional outbox inside PostgreSQL (CA-PAD-006), no broker.

## 6. Security-sensitive changes

Items S-03-01 to S-03-12 in [README §5](README.md#security-items) are implemented as described there and are recorded for the CA-MS-04 specialist review (S-03-09 includes the final integration-gate corrections of [§16](#integration-gate)). None is independently reviewed. Related risks: CA-PRISK-009, CA-PRISK-024, CA-PRISK-025.

## 7. Not done, by restriction

No CI workflow, branch-protection, visibility or licensing change; no third-party dependency; no credential, cloud, AI or customer data; PR #14, D12, T1–T7, S1–S2, CA-DEC-006 (Proposed) and CA-DEC-008 (partial) unchanged; K1–K4, X-1 to X-6, ADR promotion and CA-MS-04 not started.

## 8. Verification runs

CI evidence for the final head is listed in the PR description: the pull-request run and a `workflow_dispatch` run of `spike-ci.yml`, which executes the kind and kit jobs whose substantive steps are path-gated on pull requests.

## <a id="verification"></a>9. Pre-integration verification and corrections (2026-12-09)

This section answers the GO "CA-MS-03 focused pre-integration verification and corrections" against reviewed head `c78dfe3`.

**Method.**
1. Each hypothesis was reproduced or disproved on the reviewed implementation.
2. Commit `080deb9` added only the regression tests, plus two synthetic adapter fixture behaviours (`failed`, `exit_with_child`). Pull-request run 48320560408 ran those tests against the **unchanged** implementation:
   - `db-integration`: 154 tests, 16 failures and 10 errors, all in the new tests;
   - `offline-checks`: the contracts suite had 6 failures and 4 errors, all in the new tests.
3. That `offline-checks` job stopped at the contracts step, so the runtime tests (finding E) did not run on Linux there. Their before-fix evidence is a local Windows run of the same tests.
4. The corrections followed in a separate commit, and every regression test passes after them.

### A. Adapter authorization and coverage claims

| Probe on `c78dfe3` | Observed | Verdict |
|---|---|---|
| `decode_job` with a binding of another provider (job document rewritten to match it) | accepted | **Confirmed defect** (`authorize_job` refused it) |
| `decode_job` with a partition the manifest does not serve | accepted | **Confirmed defect** |
| `decode_job` and `authorize_job` with a registry other than the one the manifest was written against | accepted | **Confirmed defect** |
| `decode_job` with types or operations outside the manifest or registry | rejected (`job_not_authorized`) | Disproved; kept as regression tests |
| `decode_job` with a binding that is not a trusted `Binding` | `AttributeError`, not a typed refusal | **Confirmed defect** |
| Partial result claiming `full_scan` coverage of a scope it also reports as a gap (same scope, whole-job gap, or sub-scope gap) | accepted | **Confirmed defect** |
| Accepted result distinguishing asserted from verified coverage | no such field | **Confirmed gap** |

**Corrections** (`core/protocol.py`):
- `_authorize` holds every job-authorization invariant: trusted binding, the manifest's registry, the binding's provider and partition, types, operations, sub-scopes and limits. `authorize_job` and `decode_job` both call it, so a decoded job is refused on its own before any adapter runs.
- `validate_result` rejects any coverage claim for a scope that a gap covers: the same type and sub-scope, a gap for the whole job, or a gap for that sub-scope.
- `AcceptedResult` gains three fields:
  - `coverage_assertion = "adapter_asserted"`;
  - `coverage_verified = False`, always;
  - `complete_coverage_asserted`, true only for `complete`.

**Regression tests:** `tests/contracts/test_adapter_protocol.py` `DecodedJobAuthorizationTests` (6 tests) and `CoverageClaimTests` (3 tests).

### B. Failed and partial acquisition handling

| Probe on `c78dfe3` | Observed (CI run 48320560408) | Verdict |
|---|---|---|
| Valid result with status `failed` | job **succeeded** and an `acquisition.completed` event was published | **Confirmed defect** |
| Valid failed acquisition with retries left | job succeeded, not retried, no typed reason | **Confirmed defect** |
| Valid `partial` result | published as `acquisition.completed`; the event carried only a gap count | **Confirmed defect** |
| Out-of-scope, malformed and wrong-tenant output with attempts left | job requeued (retried) | **Confirmed defect** (a protocol violation is not cured by retrying) |
| Crash and timeout with attempts left | job requeued with the failure code | Correct; kept as regression tests |

**Corrections** (`app/platform_worker.py`, `worker/runtime.py`):
- Every summary records four separate outcomes:
  - `process`: how the adapter process ended;
  - `validation`: `accepted`, `rejected`, `invalid` or `not_run`;
  - `acquisition`: the accepted result's status;
  - `state`: the job's queue state.
- The transitions are explicit and documented in the module:

| Case | Queue transition | Event |
|---|---|---|
| Complete acquisition | succeeded | `acquisition.completed` with `coverage_assertion` and `complete_coverage_asserted: true` |
| Partial acquisition with typed gaps | succeeded | `acquisition.partial` listing every gap, with `complete_coverage_asserted: false` |
| Valid failed acquisition | retried, else failed, with `acquisition_<reason>` (or `acquisition_failed_mixed`) | none |
| Malformed or unauthorized output | failed, not retried, with the rejection code | none |
| Output limit exceeded | failed, not retried | none |
| Timeout, crash, spawn failure, orphaned output, cleanup failure | retried, else failed, with the failure | none |
| Invalid job, unapproved manifest, missing or digest-mismatched binding | failed, not retried, with the error code | none |
| Lease no longer valid at acknowledgement | unchanged (`stale`) | none |

**Regression tests:** `WorkerEndToEndTests`, five new tests, including the required PostgreSQL proof that a valid failed acquisition neither succeeds the job nor publishes a completion event.

### C. Lease expiry

| Probe on `c78dfe3` | Observed (CI run 48320560408) | Verdict |
|---|---|---|
| Completing transaction starts before expiry; its work crosses expiry | completed after expiry | **Confirmed defect** |
| Completion after expiry, no reclaim | `StaleLease` | Disproved; kept as a regression test |
| Failure acknowledgement after expiry, no reclaim | `StaleLease` | Disproved; kept as a regression test |
| Completion waiting on a row lock across expiry | completed after expiry | **Confirmed defect** |
| Failure acknowledgement waiting on a row lock across expiry | acknowledged after expiry | **Confirmed defect** |
| `ca_worker` re-leasing a live lease directly | accepted | **Confirmed defect** |

There were two causes:
- **Wrong clock.** The predicates used `now()`, which is the time the transaction started.
- **No recheck after a lock wait.** When an `UPDATE` waits for a row lock and the locked row was not modified, PostgreSQL does not re-evaluate the `WHERE` clause. Changing the predicate to `clock_timestamp()` alone would therefore not catch the lock-wait case.

**<a id="linearization"></a>Lease linearization point.** An acknowledgement takes effect at the `BEFORE UPDATE` row trigger `ca_platform.check_job_update` (migration 0011). That trigger runs:
- in the acknowledging transaction;
- while it holds the job's row lock, after any lock wait;
- against `clock_timestamp()`.

At that point the trigger:
- refuses any acknowledgement of an expired lease with SQLSTATE `CAL01`, which the queue maps to `StaleLease`. The transaction rolls back, taking every `extra` effect and outbox event with it.
- refuses a takeover of a live lease (`55000`);
- lets an expired lease be failed only by the exhausted-attempts recovery.

Once the check passes, the row lock keeps every other worker out until commit. A lease that expires during the remaining statements (outbox inserts and commit) therefore cannot be reclaimed, and the acknowledgement is ordered before the expiry. The `WHERE` predicates now also use `clock_timestamp()`. At-least-once semantics are unchanged.

**Regression tests:** 7 new `QueueTests`:
- crossing work;
- after-expiry, for complete and for fail;
- row-lock wait, for complete and for fail;
- live-lease takeover;
- stale rollback of identities and events.

### D. Idempotency request binding and bounds

| Probe on `c78dfe3` | Observed (CI run 48320560408) | Verdict |
|---|---|---|
| Same key, identical request | existing job returned | Correct |
| Same key, different payload | refused | Correct |
| Same key, different binding | the existing, unrelated job returned | **Confirmed defect** |
| Same key, different `max_attempts` | the existing job returned | **Confirmed defect** |
| `max_attempts` 0, 21 or `True`; malformed or empty key | database errors, or accepted | **Confirmed defect** (no typed refusal) |
| Relay `limit` 0, 1001 or `True` | accepted | **Confirmed defect** |
| Relay `limit` -1 | database error | **Confirmed defect** |
| Retry delay -1 or `True` | accepted | **Confirmed defect** |
| Retry delay 3601 or 1.5 | not refused before any statement | **Confirmed defect** |
| Claim `limit` and `lease_seconds` out of range | refused | Disproved; kept as regression tests |

**Correction.** The idempotent request is the key `(tenant, job_type, idempotency_key)` together with its immutable parameters `(binding_id, payload_digest, max_attempts)`. A repeat must match all of them. A mismatch is refused, naming the parameter that differs.

Every queue argument is now validated before any statement, and a bad value raises a typed `QueueError`. The bounds are:

| Argument | Allowed values |
|---|---|
| `max_attempts` | 1–20 |
| Idempotency key | the schema's pattern |
| Claim `limit` | 1–100 |
| `lease_seconds` | 1–3600 |
| `worker_id` | the schema's pattern |
| Retry delay | 0–3600, integers only |
| Error code | the schema's pattern |
| Relay `limit` | 1–1000 |

Booleans are refused wherever an integer is expected.

**Regression tests:** 2 new `QueueTests`.

### <a id="verification-e"></a>E. Adapter runtime timeout and cleanup

| Probe on `c78dfe3` (local, Windows, Python 3.13.5) | Observed | Verdict |
|---|---|---|
| Timeout (1.5 s) with a grandchild holding stdout | never returned; the run was killed by an outer 120 s limit | **Confirmed defect** |
| Normal exit with a grandchild holding stdout | did not return within 15 s | **Confirmed defect** |
| Output-limit breach | returned in bounded time | Disproved; kept as a regression test |
| Working directory could not be removed | reported success; the output was accepted | **Confirmed defect** |
| Interruption while the child runs | child left running | **Confirmed defect** |
| A second interruption while waiting for the killed child (found by CI run 48329640136 on Linux, where `Popen.wait` polls with `time.sleep`) | working directory left behind | **Confirmed defect**, found after the first correction |

The unbounded wait has one cause. After a bounded join, the runtime closed a pipe that a reader thread was still blocked reading. Closing a buffered stream takes the lock that the blocked reader holds, so the close waits as long as a surviving grandchild keeps the pipe open. On Linux the process-group kill closes the pipe, which is why it did not show there.

**Corrections** (`worker/runtime.py`):
- **Shared grace periods.** All post-deadline waits share fixed grace periods: kill and reap 2 s, then readers 2 s.
- **Held streams are left alone.** A stream whose reader is still blocked is never closed or waited for. If the child had exited normally, the run fails closed as `orphaned_output`, because the end of the output cannot be confirmed.
- **Cleanup failure is typed.** A run whose working directory could not be removed fails as `cleanup_failed`, and its output is discarded.
- **Interruptions kill the child.** Any exception or interrupt while the child runs kills it and removes its working directory. The removal runs in a `finally` block, so a second interruption during the wait cannot skip it.
- **POSIX only.** POSIX is the only supported platform. `AdapterRuntime` refuses to start on Windows unless the caller opts in explicitly; local development tests do this.

After the fix, the timeout reproduction returns in 4.2 s on Windows. The surviving grandchild is the documented Windows limitation that the platform restriction exists for.

Hostile-code containment is **not** implemented (CA-PRISK-024).

**Regression tests:** `BoundedRuntimeTests` (5 tests) and `test_unsupported_platforms_are_refused_by_default`.

### F. Targeted invariant review

| Probe on `c78dfe3` | Observed | Verdict |
|---|---|---|
| A stored payload altered after enqueue (only possible for a superuser that disables the immutability trigger) | handed to the worker as is; `payload_digest` was stored but never checked | **Confirmed defect** (integrity was claimed but not verified) |

**Correction.** `claim` recomputes the payload digest. A job whose payload does not match is never handed out: it is failed, not retried, with `payload_digest_mismatch`. The regression test is `test_a_payload_that_no_longer_matches_its_digest_is_never_handed_out`.

The rest of the review found no further defects; see §10.

## <a id="invariants"></a>10. Invariants: database-enforced versus application convention

| Invariant | Enforced by | Notes |
|---|---|---|
| Every platform row carries a tenant key; associations stay inside one tenant | Database: tenant-qualified primary keys; composite foreign keys `(tenant_id, binding_id)` and `(tenant_id, job_id)` | Tested: a forged association gets `23503` |
| A binding never moves to another tenant | Database: `binding_id` UNIQUE | `23505` |
| Missing or malformed tenant context sees and writes nothing | Database: forced RLS on `ca_platform.current_tenant()`, which is NULL unless the setting is a lowercase UUID | Tested |
| Rows are read and written only for the selected tenant | Database (RLS), **keyed on a tenant the application selects** | RLS does not protect against a compromised application role, which can select any tenant. **Tenant isolation is not independently verified** |
| One tenant per transaction | Application: `tenancy.tenant_transaction` re-checks the setting before commit | Defence in depth against application mistakes only |
| Binding records are intact | Application: `load_binding` verifies `record_digest` | A mismatch makes the job invalid |
| Job payloads are intact | Database: the payload is immutable (trigger). Application: `claim` verifies `payload_digest` | Corrected (finding F) |
| Job state machine, attempts never decrease, terminal states final | Database: trigger | Tested |
| Lease validity at acknowledgement; no takeover of a live lease | Database: trigger at the linearization point | Corrected (finding C) |
| Only the current lease token acknowledges | Database `WHERE` clause, plus the application passing the token | Tested |
| Outbox events only in the transaction that completes their job; at most one per job and type; published exactly once | Database: triggers and a unique constraint | Delivery to the publisher is at-least-once |
| Least privilege | Database: column-level grants, no DELETE or TRUNCATE, no access to schema `ca` | Tested |
| Untrusted adapter output rejected whole | Application: `protocol.validate_result`; identities derived from the trusted binding | Tested with synthetic faults |
| Job authorization | Application: `protocol._authorize` on fresh and decoded jobs | Corrected (finding A) |
| Idempotent request binding | Application, in `enqueue`, over the database's unique key | Corrected (finding D) |
| Rollback leaves no partial effects | Database transaction | Tested, including stale-acknowledgement rollback |

## <a id="migration-lifecycle"></a>11. Migration 0011 lifecycle

Migration 0011 and the three 0.1 contracts are unintegrated, provisional work. Correction C changed 0011's job trigger. No other statement in 0011 changed, and migrations 0001–0010 are byte-identical to `e98b59e`.

| Item | SHA-256 |
|---|---|
| 0011 at reviewed head `c78dfe3` | `eb9abe0c8823e38ed91cf4b9926256ebd090182c12e119cc33d66feecbc555b4` |
| 0011 after correction | `2aba5f053b7e6e61147650ea510cfe32c4acce3307afe47bc2efb141b64a2f18` |

The migration runner (`db/migrate.py`) checksums every applied migration and refuses one that has changed. Changing 0011 is therefore valid only because no persistent database has applied it: CI creates and drops a disposable database for every test class.

Once 0011 is integrated it is frozen like 0001–0010, and any later correction becomes migration 0012 or higher.

Both creation paths run in CI against the corrected 0011:
- **Fresh creation:** every integration test class applies 0001–0011.
- **Upgrade from 0010:** `UpgradeFromBaselineTests` applies 0001–0010, seals and investigates a synthetic run, then applies 0011. It confirms that the `ca` schema, the ledger and the result digest are unchanged, and that no tenant is created.

## <a id="completion-matrix"></a>12. Final eight-feature acceptance matrix and deferred acceptance criteria

All statuses are pending integration and owner acceptance. "Internally verified" means verified by developer-authored tests in this repository's CI. It is not independent verification and not specialist security acceptance. **CA-MS-03 is not marked complete.**

### <a id="owner-disposition"></a>12.1 Owner scope disposition (final scope GO, 2026-12-09)

**Kept within CA-MS-03 and now implemented:**
- FND-007: separately runnable API, worker and relay process roles (P9).
- FND-008: real worker-process crash injection and recovery (P10).
- FND-011: basic API and collector instrumentation (P11).

**Explicit scope dispositions, approved by the owner:**

| Criterion | Receiving milestone |
|---|---|
| External observability exporters | CA-MS-14 |
| Adapter OS identity, network isolation, filesystem confinement and hostile-code escape verification | CA-MS-04 |
| Historical evidence-schema tenancy migration | CA-MS-18 |
| Provider-specific capability verification | The respective provider adapter milestones |

**Runtime platform.** POSIX is the provisional supported adapter-runtime platform. Windows is unsupported for normal runtime execution. The opt-in (`allow_unsupported_platform`, `--allow-unsupported-platform`) is labelled unsupported, for development and test only, in code, help text and [process-roles.md](process-roles.md#configuration).

### 12.2 Matrix

The "Required specialist acceptance" column refers to the security items S-03-01 to S-03-12, listed in [README §5](README.md#security-items) and reviewed in CA-MS-04.

| Feature | Implemented scope | Acceptance criteria (TRACEABILITY §2) | Executed verification | Internal status | Explicit limitations | Deferred criteria → receiving milestone | Required specialist acceptance |
|---|---|---|---|---|---|---|---|
| FND-007 | Module tiers with import boundaries; separately runnable `api`, `worker`, `relay` roles with their own database roles, checked on every connection (API included), bounded polling, controlled shutdown | Import boundaries enforced per role; existing tests, kind jobs and replays unchanged | `layers` check and `LayerTests`; `test_process_roles.py` (23); `ShutdownTests` (6, real processes, PostgreSQL); full CI and manual dispatch; six replays identical | Internally verified | Process entry points only; no supervisor, deployment manifests or orchestration | None within the CA-MS-03 criteria. Deployment packaging is outside this feature | S-03-09 (process roles), S-03-02 (database roles) |
| FND-008 | PostgreSQL queue and outbox: idempotent requests, leases, lease linearization at the row trigger, payload-digest check, bounded retries, atomic relay; local test consumer with single-writer lock, durable-before-acknowledged writes and incomplete-record recovery | Transactional enqueue; at-least-once delivery; idempotent handlers proven by crash-injection tests | `test_platform_queue_db.py` (24 queue and 9 end-to-end tests); `CrashRecoveryTests` (8 scenarios with SIGKILLed role processes, [§13](#crash-recovery); scenario 5 also refuses a second relay on the same consumer file); consumer recovery tests ([§16](#integration-gate)) | Internally verified | At-least-once only; exactly-once execution and external side effects are not guaranteed. An adapter orphaned by a killed worker ends on its own (no parent-death signal). The file consumer is a synthetic test consumer, single host only | None | S-03-07 (queue, lease, outbox) |
| FND-009 | Schema `ca_platform` with tenant keys, composite tenant foreign keys, forced RLS, four roles; tenant transactions | Every new data-plane table has a tenant key; RLS on every runtime role; 0001–0010 byte-identical | `test_platform_tenancy_db.py`; `test_platform_compatibility.py`; recovery stays inside the tenant (`test_7`) | Internally verified for `ca_platform` | The historical evidence schema (`ca`) is not tenant-aware. RLS keys on a tenant the application selects and does not protect against a compromised application role; isolation not independently verified | Historical evidence-schema (`ca`) tenancy migration → **CA-MS-18** (verification: isolation tests across every data-plane table) | S-03-01, S-03-02 |
| FND-011 | Logs, trace and correlation context, metrics, redaction, failure isolation for the worker, adapter runtime, relay, API and collector; per-metric series cap | Signals emitted for every role; log scanner finds no tokens or secret values | `test_observability.py` (11); `test_api_observability.py` (5); `test_collector_telemetry.py` (7); observed end-to-end worker test; API role process test | Internally verified for in-process signals | No exporter; no cross-process trace propagation; redaction is pattern based | External exporters → **CA-MS-14** (verification: exporter tests with the same label and redaction rules) | S-03-06, S-03-10, S-03-11 |
| ING-001 | `ca-adapter-protocol/0.1`: manifests, jobs, results, typed gaps; shared authorization of fresh and decoded jobs | Exact-version manifests; observations outside declared types or scope rejected | `test_adapter_protocol.py`; runtime and end-to-end tests | Internally verified with synthetic adapters | Coverage is adapter-asserted, never verified | None | S-03-04 |
| ING-003 | Separate-process runtime: approved entry points, controlled environment, no inherited descriptors, bounded I/O and total runtime, cleanup, typed failures; **POSIX only** | Own OS identity, no inbound network, outbound allowlist; escape tests fail | `test_adapter_runtime.py` (19); adapter isolation from worker credentials (`test_process_roles.py`) | **Partial; not a sandbox** | A hostile adapter runs with the worker's OS user and network access (CA-PRISK-024); Windows unsupported | OS identity, network isolation, filesystem confinement and escape verification → **CA-MS-04** (verification: the adapter runs as its own OS user under network policy, and escape tests fail) | S-03-03, S-03-12 |
| URM-001 | `ca-resource-identity/0.1` with synthetic vectors | Identity vectors pass in Python and an independent checker | `test_resource_identity.py`; independent checker (50 vectors) | Internally verified (synthetic vectors) | Synthetic vectors only | None | S-03-05 |
| URM-002 | `ca-resource-registry/0.1`, 11 synthetic type entries, declared capabilities | Exact-version registry; unknown types rejected | `test_resource_registry.py` | Internally verified; capabilities declared, not verified | Capabilities are declarations | Provider-specific capability verification → **the provider adapter milestones** (CA-MS-05 onwards; verification: capability evidence per adapter) | S-03-08 |

### 12.3 Readiness

**What is satisfied.** Every acceptance criterion assigned to CA-MS-03 is satisfied by internal verification, except those the owner explicitly disposed to later milestones (§12.1). Those are recorded above with their receiving milestone and verification requirement.

**Readiness.** CA-MS-03 is therefore presented as **ready for integration review**.

**Not yet complete.** It is not complete until integration and owner acceptance. ING-003 remains partial by disposition, and nothing here is a specialist security acceptance.

**Explicit limitations retained:**
- Adapter execution is not a security sandbox.
- The adapter runtime supports POSIX only.
- The historical evidence schema (`ca`) is not tenant-aware.
- There are no external observability exporters.
- There is no production process supervisor.
- There is no independent specialist acceptance.

Sections 2 to 11 are the historical record of earlier GOs. Where their headings once described P9 to P11 work as outstanding, they now point to this matrix; their verification results are kept as recorded.

## <a id="crash-recovery"></a>13. Process-crash recovery (P10) results

Each scenario uses genuine role processes against disposable PostgreSQL 18.6 in CI:
- `python -I tests/integration/_role_driver.py worker|relay ...`, which is `roles.main` plus synchronization points.
- Each process is killed with SIGKILL at a deterministic synchronization point.
- Before anything is asserted, the killed process's server backend is awaited in `pg_stat_activity`.
- Lease expiry is awaited in the database, never slept for.

| # | Scenario | Kill point | Demonstrated | Result |
|---|---|---|---|---|
| 1 | Worker terminated after claiming a job | `claimed` (lease committed) | Job stays leased (attempt 1) with no effects. After expiry a new worker process reclaims it (attempt 2) and completes it: 5 identities, one event. The old lease token can neither complete nor fail it | Passed |
| 2 | Worker terminated during job execution | `adapter_started` | The orphaned adapter ends on its own (no credentials, input closed). No effects. Reclaimed and completed after expiry. Old token refused | Passed |
| 3 | Worker terminated during the completion transaction before commit | `complete_before_commit` (identities and event already written in the open transaction) | Uncommitted identities and event roll back: none visible, job still leased. Reclaimed, completed once. Old token refused | Passed |
| 4 | Worker terminated after commit, before recording the completion | `complete_after_commit` (server confirmed COMMIT; `complete` had not returned, so no `job_processed` record) | Committed effects intact (succeeded, 5 identities, one event). A new worker finds nothing to redo (work done 0, attempts stay 1). Old token refused | Passed |
| 5 | Relay terminated after delivering an event, before committing its acknowledgement | `relay_before_commit` | Acknowledgement rolled back (unpublished, `publish_attempts` 0). The restarted relay redelivers. The consumer records the duplicate and applies the event once. Then published (attempts 1); a third relay delivers nothing | Passed |
| 6 | Worker restarted after lease expiry | `claimed` | Restarted before expiry with the same worker ID: claims nothing, the live lease is untouched. Restarted after expiry: reclaims (attempt 2) and completes. Old token refused | Passed |
| 7 | Multiple workers recovering concurrently | `claimed` in seven processes (six jobs of tenant A, one of tenant B) | Three recovery processes for tenant A complete each of the six jobs exactly once (attempts 2, one event each, total work done 6). Tenant B's expired job is untouched until a tenant-B worker recovers it. All old tokens refused | Passed |
| — | Attempt limit across repeated crashes | `claimed`, twice (max attempts 2) | After the second expiry the job is failed visibly (`lease_expired_attempts_exhausted`, attempts 2), with no effects. Not lost, not retried beyond the limit | Passed |

**Properties shown across the scenarios:**
- expired jobs are reclaimed;
- attempt limits are enforced;
- uncommitted effects roll back;
- committed effects remain;
- old lease tokens cannot acknowledge recovered jobs;
- the outbox stays consistent (one event per completed job, none for uncompleted ones);
- duplicate delivery is absorbed by the idempotent consumer;
- no job is silently lost;
- recovery stays inside the tenant.

Execution and delivery remain **at-least-once**. Exactly-once execution and external side-effect guarantees are not claimed.

**Shutdown and failure handling** (`ShutdownTests`, real processes):
- SIGTERM while the adapter runs: that job completes, the other two stay queued with 0 attempts, exit 0.
- SIGTERM while idle: exit 0 within the poll interval.
- Unreachable database: exactly 3 bounded attempts, then exit 3, with no password in any log.
- The relay connects as `ca_relay` only.
- The API role serves on 127.0.0.1 and exits 0 on SIGTERM.

The CI runs are listed in [§15](#final-verification).

## <a id="controls-preserved"></a>14. Previous corrections preserved by the process roles

The roles call the same library paths as the pre-integration-corrected worker. No role has a path around them:
- **Authorization (A):** `worker` runs `platform_worker.process_one`, which re-authorizes every decoded job (`protocol._authorize`).
- **Acquisition outcomes (B):** explicit failed and partial outcomes.
- **Lease validity (C):** checked at the database linearization point.
- **Idempotent requests (D):** roles never enqueue. Enqueueing stays with `ca_platform_app` and its full request binding.
- **Payload integrity (F):** `claim` verifies the stored payload digest.
- **Runtime limits (E):** the runtime's bounds and cleanup are unchanged.
- **Event payloads (A, B):** the relay publishes the event payloads as stored, so no coverage assertion is added, and none is presented as verified.

All A–F regression tests are retained and pass.

**Defects.** One defect surfaced during this work, in a test (a synchronization point not released, CI run 48348508226). It was fixed in `4a2a3f1`. No product correctness defect was found.

## <a id="final-verification"></a>15. Final verification (final scope GO)

| Check | Result |
|---|---|
| Local suites (Windows, Python 3.13.5, `python -I`) | contracts 298, app 115 (4 skipped on Windows), api 60: OK. New offline tests: process roles 14, API observability 5, collector telemetry 7. The integration modules skip locally (no PostgreSQL) and run in CI |
| Supply-chain check and tests; documentation, traceability and approval-package validators | Pass |
| Six `examples/bundles` replays | Result digests identical to the baseline (f9934a8b, c95ad803, c9277c48, 080a1cd3, 58e15e48, 98229e03) |
| Contract profiles 1–5, rule profiles 1–4, migrations 0001–0010, candidate `7796c08` and manifest, archived evidence | Byte-identical (`test_platform_compatibility.py`; evidence and candidate tree hash `e7fcdd8f…`) |
| Migration 0011 | Unchanged in this scope (SHA-256 `2aba5f05…`, [§11](#migration-lifecycle)); fresh creation and upgrade from 0010 tested in CI |
| PostgreSQL integration (CI) | 167 tests OK, none skipped, including the 13 process-role tests (run 48351361939, head `4a2a3f1`, code identical to the final head) |
| Pull-request run on the final head | Listed in the PR #57 description (a commit cannot cite its own CI runs) |
| Manual dispatch of `spike-ci.yml` on the final head | Listed in the PR #57 description |

## <a id="integration-gate"></a>16. Final integration gate corrections (2026-12-10)

Reviewed head `3d373e7`. Each finding was first reproduced against that head, then corrected with regression tests. Migration 0011 is unchanged (`2aba5f05…`). No dependency was added.

### A. API role database identity

**Reproduced.** `run_api` built its own unchecked `connect()`. With a fake adapter reporting each identity (superuser, RLS bypass, another role, not read-only by default), the role on `3d373e7` logged `role_started` and exited 0 in all four cases. The worker and relay connector checked only superuser and RLS bypass, not read-only, which is correct for their read-write roles.

**Corrected** (`app/roles.py`):
- `identity_problem` and `IDENTITY_SQL` check the user, superuser, RLS bypass and, for `api` (`READ_ONLY_ROLES`), `default_transaction_read_only = on`.
- `connector` closes a rejected connection and raises `refuse(reason)`.
- `run_api` opens and checks one connection before importing the server or binding its port. A rejected identity exits 2 and serves nothing. An unreachable database exits 3, any other database error exits 4.
- Every later API request connection uses the same check. A refusal is raised as a database error (SQLSTATE 28000), which the existing API maps to 503, so nothing is read through it.
- Unchanged: the legacy `python -m cloud_autopsy.api.server` entry point and its behaviour, and the loopback-only binding.

**Regression tests:**
- `DatabaseIdentityTests` (4 offline tests): refusal before serving for all four identities, with the connection closed; every later connection checked; the expected identity served on 127.0.0.1; worker and relay refusals.
- `test_api_role_refuses_unexpected_database_identities_before_serving` (PostgreSQL). It gives `ca_engine` RLS bypass, then makes it read-write in that database, each time temporarily. The API role exits 2, logs no `role_started` or request, and leaves no `cloud-autopsy-api` backend.

### B. Local relay consumer

**Reproduced** on `3d373e7`:
- **B1.** Two consumers of the same file were both accepted, and both applied event 1.
- **B2.** A torn final record made every restart fail with `JSONDecodeError`. The relay could never restart, and there was no recovery path.
- **B3.** After a failed fsync the batch was correctly not acknowledged. But the same consumer then delivered the event again and recorded it a second time as applied.

**Corrected** (`FileConsumer`):
- An exclusive OS lock (`fcntl.flock` on POSIX, `msvcrt.locking` on Windows) on `<file>.lock` enforces a single writer.
- Only line-terminated records count. An unterminated final record is copied, fsynced, to `<file>.incomplete-<n>`, then cut from the file. Its event was never acknowledged, so it is redelivered.
- A terminated record that is invalid fails closed (`ConsumerError`, relay exit 2), and no file is changed.
- A failed write or fsync raises, so the batch rolls back. The partial bytes are cut, the consumer accepts nothing more, and the relay exits 5 (`EXIT_CONSUMER`).
- `read_consumer` reads committed records only.
- Event IDs and at-least-once semantics are unchanged.

**Regression tests:**
- `ConsumerTests`, 6 offline tests:
  - another consumer is refused, in-process and in a second process;
  - an incomplete final record is quarantined, not applied, and applied on redelivery;
  - a complete but unterminated record is not trusted;
  - a corrupt committed record fails closed with nothing discarded;
  - a failed durable write is never acknowledged and leaves no partial record;
  - redelivery is recorded once as a duplicate.
- Crash scenario 5 (PostgreSQL) now also starts a second relay on the same consumer file while the first is paused after delivery and before acknowledgement. The second relay exits 2. After the first is killed, its replacement acquires the file.

### C. Verification

CI results for the final head are in the PR #57 description, since a commit cannot cite its own runs.

## <a id="integration"></a>17. Integration and owner acceptance (2026-12-10)

| Item | Record |
|---|---|
| Pull request | PR #57, marked ready and merged 2026-12-10 with a normal merge commit pinned to the reviewed head; branch kept |
| Reviewed head | `328d9d13207224abe09ded347773fa93451b5664` |
| Merge commit | `b71e41c4e17cda7411453d38e69e585320d98f51`, parents `e98b59ef0316a6fd6674ebaf864a932b60a74f91` and `328d9d13207224abe09ded347773fa93451b5664`; tree identical to the reviewed head |
| Preservation | Tags `ca/main-before-integration-e98b59e` and `ca/pr-57-328d9d1`; all-refs backup bundle verified, with its SHA-256 kept beside it |
| CI | Pull-request run 48490399739 and full manual run 48490422045 on the reviewed head (8 of 8 each); push run 48493077246 on `main` (`offline-checks` and `db-integration` passed; the six kind and kit jobs are skipped on push by design); 168 PostgreSQL tests |
| Preserved | Contract profiles 1–5, rule profiles 1–4, migrations 0001–0010, the six replay digests, candidate `7796c08` and its manifest, archived evidence, all earlier tags, PR #14, D12, T1–T7, S1–S2, CA-DEC-006 (Proposed) |
| Owner acceptance | CA-MS-03 accepted as completed within its authorized F-1 internal engineering scope. Deferred capabilities are not marked implemented |
| Migration `0011` | Frozen. Later schema corrections are new additive migrations |
| Deferrals | Adapter OS identity, network isolation, filesystem confinement and escape verification → CA-MS-04; external observability exporters → CA-MS-14; historical evidence-schema tenancy → CA-MS-18; provider-specific capability verification → the provider adapter milestones |
| Open | S-03-01 to S-03-12 (reconciled, not accepted, in [CA-AIR-001 §4](../ca-ms-04/reviews/CA-AIR-001-deepseek.md#s-03)); CA-MS-01 Stage 2; CA-MS-02 |
| Not claimed | Production readiness, independently verified tenant isolation, commercial security acceptance |
