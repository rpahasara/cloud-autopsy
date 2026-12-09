# CA-MS-03 implementation record

**Status: IN PROGRESS; NOT INTEGRATED; NOT ACCEPTED; MILESTONE NOT COMPLETE.** The work exists only on branch `feat/ca-ms-03-platform-core` (draft PR #57), under the separate internal engineering GO of 2026-12-09 and the staged exception F-1 ([CA-MS-01 dispositions](../ca-ms-01/dispositions.md#f-1)). Synthetic data only. No statement here is an independent verification, a security acceptance or a claim of production or commercial readiness.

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
- **Process roles (P9, final scope GO of 2026-12-09):** `app/roles.py` runs `api`, `worker` and `relay` as separate OS processes (`python -I tools/platform_role.py <role>`), each with one responsibility and one least-privilege database role (`ca_engine`, `ca_worker`, `ca_relay`); privileged database roles are refused at connection. Bounded idle polling, bounded and capped reconnection, controlled shutdown on SIGTERM/SIGINT (the step in progress finishes, nothing new is claimed), typed exit codes. Startup, shutdown and local synthetic procedures: [process-roles.md](process-roles.md). The existing API entry point and its loopback-only restriction are unchanged.
- Evidence: `tests/app/test_process_roles.py` (14 offline tests: configuration refusals, bounded retries, no claim after shutdown, second-signal interrupt, idempotent consumer, adapter receives no database credentials or descriptors) and `tests/integration/test_platform_processes_db.py` `ShutdownTests` (real processes: SIGTERM mid-job and while idle, unreachable database, relay database role, API role on loopback).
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

### <a id="fnd-008"></a>CA-FEAT-FND-008 PostgreSQL job queue and outbox: Internally verified (partial: real-process crash injection, [§12](#completion-matrix))

- `db/queue.py`: idempotent enqueue (same key and payload returns the existing job; a different payload is refused); typed job payloads; `FOR UPDATE SKIP LOCKED` claims with a random lease token; lease expiry recovery; refusal of stale acknowledgements; bounded retries with exponential backoff; exhausted expired leases failed; a transactional outbox written only together with job completion (enforced by trigger); an atomic relay that marks each event published once.
- Job state machine enforced by trigger (`queued → leased → succeeded | queued | failed`; terminal states final; immutable identity columns).
- **Semantics: at-least-once.** A job may execute more than once (for example after a lease expires); handlers must be idempotent. Identity recording is idempotent (`ON CONFLICT DO NOTHING`), and outbox events are unique per job and type. **Exactly-once is not claimed.**
- No broker and no workflow engine.
- Evidence (CI, PostgreSQL 18.6): `tests/integration/test_platform_queue_db.py`, 15 `QueueTests` (6 threads over 40 jobs claim each job exactly once, stale worker refused, interruption and restart recovery, duplicate execution with an idempotent handler, bounded retries, backoff, rollback leaves no partial effects, outbox only with completion, relay failure publishes nothing, cross-tenant claims and acknowledgements refused, state machine and column privileges) and 4 `WorkerEndToEndTests` (queue, protocol, runtime and identities together, including out-of-scope adapter output failing the job and recording nothing).

### <a id="fnd-011"></a>CA-FEAT-FND-011 Platform observability: Partial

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
| Existing local suites | contracts 298 (234 + 64 new), engine 154, api 55, app 101 (66 + 35 new; 4 skipped on Windows), eval 19, collector 195; all OK (after the [§9](#verification) corrections) |
| Database integration (CI) | 154 tests OK, none skipped (140 before the [§9](#verification) regression tests) |

## <a id="design-choices"></a>5. Implementation-level design choices (for specialist review, not decisions)

- Identifier encoding: percent-encoding over the unreserved set, NFC, explicit generation; versioned `ca-resource-identity/0.1`.
- Registry `ca-resource-registry/0.1` and protocol `ca-adapter-protocol/0.1` as exact versions with canonical digests.
- New platform objects in a separate schema `ca_platform`, so the historical `ca` schema and its privilege tests are untouched.
- Tenant context as a transaction-local setting validated in SQL; forced RLS; composite tenant keys.
- At-least-once queue with leases and a transactional outbox inside PostgreSQL (CA-PAD-006), no broker.

## 6. Security-sensitive changes

Items S-03-01 to S-03-08 in [README §5](README.md) are implemented as described there and are recorded for the CA-MS-04 specialist review. None is independently reviewed. Related risks: CA-PRISK-009, CA-PRISK-024, CA-PRISK-025.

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

## <a id="completion-matrix"></a>12. Feature completion matrix and deferred acceptance criteria

All statuses are pending integration. **CA-MS-03 is not complete.**

| Feature | Status | Acceptance criteria met | Deferred criterion | Receiving milestone (proposed) | Verification required there |
|---|---|---|---|---|---|
| FND-007 | Implemented, partial | Module tiers and import boundaries enforced (`layers`) | Deployable process roles (API, worker, relay as separate processes with their own database roles) | **CA-MS-03 completion work**, unless the owner moves it | Each role starts as its own process with only its role's credentials; existing CI, kind jobs and replays unchanged |
| FND-008 | Internally verified | Transactional enqueue; at-least-once delivery; idempotent handlers under connection-loss and restart; lease linearization | Crash injection by killing a real worker process (the tests simulate a crash by closing the connection) | CA-MS-03 completion work | Kill a worker process mid-job in CI; the job is reclaimed and its effects are single |
| FND-009 | Internally verified for `ca_platform` | Tenant key on every new table; forced RLS for every runtime role; 0001–0010 byte-identical | Tenant keys for the historical `ca` schema (not an FND-009 criterion); independent isolation review | CA-MS-18 (tenancy of evidence); CA-MS-04 (review of S-03-01, S-03-02) | Isolation tests across all data-plane tables; specialist review record |
| FND-011 | Partial | Signals for the worker and adapter runtime; log scanner finds no planted secrets | Signals for the API and collector roles; exporters | API and collector signals: CA-MS-03 completion work. Exporters: CA-MS-14 (CA-PAD-017 adapter specifics) | Every role emits signals; the scanner runs over every role's logs; exporter tests |
| ING-001 | Implemented | Exact-version manifests; out-of-scope output rejected; decoded-job authorization | None for synthetic adapters | — | — |
| ING-003 | Partial; **not a sandbox**; POSIX only | Fixed entry points, separate process, bounded I/O and total runtime, controlled environment and working directory, cleanup, typed failures | Own OS identity, no inbound network, outbound allowlist, escape tests | CA-MS-04 | The adapter runs as its own OS user with network policy; escape tests fail |
| URM-001 | Implemented | Vectors pass in Python and in the independent checker | None (synthetic vectors only) | — | — |
| URM-002 | Implemented | Exact-version registry; unknown types rejected; capabilities declared, not verified | Verified capabilities per provider | The provider adapter milestones (CA-MS-05 onwards) | Capability evidence per adapter |

**<a id="owner-disposition"></a>For separate owner review (not decided here).** Each deferred criterion above that names CA-MS-03 completion work keeps CA-MS-03 open:
- FND-007 process roles;
- FND-008 real-process crash injection;
- FND-011 API and collector signals.

The owner may instead record a disposition that moves any of them to a named later milestone and keeps its downstream gate. No criterion is waived in this record.
