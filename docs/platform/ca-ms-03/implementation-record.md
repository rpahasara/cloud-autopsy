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

### <a id="fnd-007"></a>CA-FEAT-FND-007 Platform module structure: Implemented (partial: process roles)

- Tiers: `contracts`, `engine` and `core` are pure (no I/O modules); `worker` may use `contracts` and `core`; `db` may use `contracts`, `core` and `engine`; `api`, `collector` and `synthetic` keep their existing edges; `app` composes all.
- Enforcement: `tools/supply_chain/supply_chain.py` section `layers` (`LAYER_RULES`, `PURE_LAYERS`, `PURE_FORBIDDEN`), run in `offline-checks`; `LayerTests` (7 tests).
- `tests/contracts/test_isolation.py` treats `worker` as an I/O package, because it starts processes.
- **Deferred:** separate deployable process roles (API, worker, relay) as services; only the module boundary and the worker entry point (`app/platform_worker.py`) exist.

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

### <a id="ing-003"></a>CA-FEAT-ING-003 Adapter runtime: Partial

Implemented (`worker/runtime.py`, standard library only):
- fixed, approved entry points: scripts directly inside `worker/adapters`, never chosen by a job payload;
- a separate process per run (`python -I -S -B`), no shell, no credentials, a minimal environment, a fresh temporary working directory removed afterwards;
- bounded stdout and stderr, a wall-clock timeout, termination of the process group on POSIX, structured failure reports (`timeout`, `output_limit`, `exit_nonzero`, `spawn_failed`, `rejected`).

Evidence: `tests/app/test_adapter_runtime.py` (13 tests; one POSIX-only test skips on Windows and runs in CI on Linux).

**Not implemented, deferred to CA-MS-04:** own OS identity per adapter, no inbound network, outbound allowlist, filesystem confinement and escape tests. **Process separation is not a sandbox**: a hostile adapter runs with the worker's OS user and network access (CA-PRISK-024). On Windows, grandchildren of an adapter are not reliably terminated on timeout.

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

**Deferred:** exporters (Prometheus, OTLP; CA-PAD-017 adapter specifics in CA-MS-14), instrumentation of the API and collector roles, distributed trace propagation across processes. Redaction is pattern based and cannot recognise every secret.

## 3. Test-expectation changes (recorded for review)

No assertion was removed and no historical expected output was replaced. These existing tests counted the migration or role set and were updated because migration 0011 and four roles were added:

| Test | Change |
|---|---|
| `tests/integration/test_postgres.py` applied migrations | 10 → 11 |
| `tests/integration/test_postgres.py::test_runtime_roles_are_not_privileged` | role count 10 → 14, plus an assertion that the four platform roles are present |
| `tests/integration/test_db_offline.py::test_discovery_and_contiguity` | discovery list gains `0011_platform_tenancy_queue.sql` |
| `tests/integration/test_watch_migration_db.py` | its final upgrade step applied "every remaining migration" (0010 alone, until 0011 existed); it now applies an explicit 0001 to 0010 set, so it still tests 0010 alone |

## 4. Compatibility

| Item | Result |
|---|---|
| Contract profiles 1 to 5, rule profiles 1 to 4, migrations 0001 to 0010 | Byte-identical; pinned by `tests/app/test_platform_compatibility.py` (hashes in [README §2](README.md)) |
| Candidate `7796c08`, its manifest, archived evidence | Unchanged (evidence and candidate tree hashes pinned) |
| Offline replay of the six `examples/bundles` | Identical result digests to the baseline (README §1.4), re-run locally on the branch |
| Existing local suites | contracts 289 (234 + 55 new), engine 154, api 55, app 95 (66 + 29 new; 4 skipped on Windows), eval 19, collector 195; all OK |
| Database integration (CI) | 140 tests OK, none skipped |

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
