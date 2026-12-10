# CA-MS-03 Universal Platform Core Foundation: baseline and implementation plan

| Field | Value |
|---|---|
| Milestone | CA-MS-03 (internal engineering under the staged exception F-1, [CA-MS-01 dispositions](../ca-ms-01/dispositions.md#f-1)) |
| Features | CA-FEAT-FND-007, FND-008, FND-009, FND-011, ING-001, ING-003, URM-001, URM-002 |
| Approved baseline | `e98b59ef0316a6fd6674ebaf864a932b60a74f91` (PR #56 integration) |
| Branch | `feat/ca-ms-03-platform-core` |
| Status | **Completed within the F-1 internal engineering scope** (integrated by PR #57, merge commit `b71e41c`, 2026-12-10; [record](implementation-record.md#integration)). Originally: in progress (draft PR), not integrated, not accepted |
| Data | Synthetic only. No real provider, account, credential, customer or production data. |
| Evidence record | [implementation-record.md](implementation-record.md) |

This document is the P0 output of the CA-MS-03 GO: baseline inventory, pinned hashes, the
feature-to-requirement-to-component-to-test map, the security-sensitive change inventory and the
work-package plan. Results are recorded in the [implementation record](implementation-record.md).

## 1. Baseline inventory (at `e98b59e`)

<a id="baseline"></a>

### 1.1 Modules and first-party import graph

Measured with an AST scan of `src/cloud_autopsy` (relative and absolute imports):

| Package | Imports (first-party) | Role |
|---|---|---|
| `contracts` | none | Versioned contracts. Standard library only, no I/O. |
| `engine` | `contracts` | Causal engine. Pure. |
| `db` | `contracts`, `engine` | The only package allowed to import `pg8000` (supply-chain `allowed_paths`). |
| `api` | `contracts`, `db` | Local read-only API. |
| `collector` | `app`, `contracts` | Read-only Kubernetes collector. |
| `synthetic` | `app`, `contracts`, `engine` | Synthetic scenario generators. |
| `app` | `api`, `collector`, `contracts`, `db`, `engine`, `synthetic` | Composition root and entry points. |

Standard-library imports in `contracts` and `engine` are limited to `dataclasses`, `decimal`,
`hashlib`, `json`, `re` and `types` (no process, network or file modules).

Existing enforcement: `tools/supply_chain/supply_chain.py check` (third-party allowlist and
`allowed_paths`), `tests/contracts/test_isolation.py` (stdlib-or-own-package imports, no file I/O
outside `db`, `app`, `api`, `collector`, ASCII-only source).

### 1.2 Entry points

`tools/create_investigation.py`, `tools/collect_k8s.py`, `tools/investigation_demo.py`,
`tools/api_demo.py`, the `app` package CLIs (`create_cli`, recording tools) and the CI jobs in
`.github/workflows/spike-ci.yml` (unchanged by CA-MS-03 under F-1).

### 1.3 Database

Ten roles from `db/bootstrap.py`: `ca_owner` (NOLOGIN owner), `ca_migrator`, `ca_planner`,
`ca_ingest`, `ca_sealer`, `ca_reader`, `ca_evaluator`, `ca_lifecycle`, `ca_engine`,
`ca_result_writer`. All are `NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS NOINHERIT`.
Schema `ca` (evidence, runs, results) plus the migration ledger `ca_meta.schema_migration`.
Migrations are forward-only and checksummed; 0001-0010 exist.

### 1.4 Test and replay baseline (local, Python 3.13.5, `python -I`)

| Suite | Result |
|---|---|
| `tests/contracts` | 234 tests OK |
| `tests/engine` | 154 tests OK |
| `tests/api` | 55 tests OK |
| `tests/app` | 66 tests OK (3 skipped) |
| `tests/eval` | 19 tests OK |
| `tests/collector` | 195 tests OK |
| `tests/integration` | requires the disposable PostgreSQL; runs in CI `db-integration` with `CA_PG_REQUIRE=1` |

Offline replay of `examples/bundles/*` (`tools/create_investigation.py --offline`):

| Bundle | Outcome | Result digest (hex part) |
|---|---|---|
| clock-unknown | abstained | `f9934a8b3a8ce443c3bb4207127e505550f753f09f582f58b772910c98be46e7` |
| config-cause | resolved (`config_limit_reduction`) | `c95ad8038fada020162fa4add60429e500eabe1ced7687bf9b50e8b0868f58a5` |
| configmap-conflict | abstained | `c9277c489fdd345455671ce8be5ddd49ffc332eddc0fe7ae3afbba22bea6d9b4` |
| configmap-unavailable | abstained | `080a1cd3f47a11d1ce853e641a2d37cdd712c9ac554faf0eb2d456ebc158ecac` |
| no-symptom | abstained | `58e15e48f5dfc9067742bffb3bd5cdd29d30f7fd886898d175b223af1004c980` |
| symptom-before-change | abstained | `98229e03cb56d1cbcaa3862cf0b234075c9a207b3883bd11d8d8919d980e1ae4` |

## 2. Pinned hashes

<a id="hashes"></a>

| Item | Hash |
|---|---|
| Contract profiles 1-5 (`ca-jcs-profile-sha256` of `CONTRACT_PROFILES`) | `45f39245ed270d68e121ea020c245bb05b300f46237c9bf4b3240a04de6f82d3` |
| Additional contract versions | `509a1c871d9d7b28a3221ecadd69e72705cb961bb9606e1894193a81213592d8` |
| Rule profiles 1-4 (`RULE_PROFILES`) | `22b031c68bf76fc6331e865e55b493aeb68ca183d8d6ff1ced2ffe45015f1452` |
| Contract vectors tree (`git ls-tree` of `contracts/vectors`) | `d31705242c79e91b4ee407f8970e6ae89ec181c0108b101f8bba18695d68d5a8` |
| Archived evidence and candidate manifest (`git ls-tree` of `docs/phase2/ca-p2-007/evidence` and `tools/product_kit/candidate-7796c08.json`) | `e7fcdd8f0e5d7d7f2cc493fb6afc1050d8d61f0ec42863485f938ea7b5e50c57` |
| Candidate manifest blob | `b5a6abfb33614f522fba64b1511991ee9aeb003e` |
| Example bundles tree | `5db681098f489f647810139f6db1eb6d437e66d11f31b030df610384dbcb11c1` |

Migrations (SHA-256 of file bytes):

| File | SHA-256 |
|---|---|
| `0001_core.sql` | `00561d887386c907899f941caef564b3c67d310e50f09fc5ba6ab6283829aeaf` |
| `0002_ingest_requires_collecting.sql` | `e60c164187e1f6133f8d3b8d85ee0a58af3cb102d4c6e07f44e63b570533f82b` |
| `0003_engine_read_views.sql` | `30313c30dfa6f1e96974c5607bbf715c9277abe2c02b77cde582122b7ab255c0` |
| `0004_investigation_results.sql` | `ec67de3a864ae856c676ff4c3c394ed29141ef720901f5b0921c490449a85296` |
| `0005_run_status_view.sql` | `2ad2b919d42c4c1d08c69914cabad01ca9ca7b7035193266b0e67dcc61f25df6` |
| `0006_kind_registry_versions.sql` | `4b3032557699df73675bd6a535a2adfbac25e1c41623e688666baec1bcd5767d` |
| `0007_evidence_binding_records.sql` | `a27b2015be84dc9c38454e5e5a025f9b939476d0b6ae274c4860dfe47e34a825` |
| `0008_watch_contract_versions.sql` | `183debd391cb0f1a180ab81415b911bdbcd5513e9161cd1926878d8049bfb2de` |
| `0009_pod_log_kinds.sql` | `9965bab58a74b30943513449e68c4859b415fec734ab04e2b893995cf60f55ca` |
| `0010_configmap_change_brackets.sql` | `29dff369248895a4044b22c02957dda4cb5c2bc58b46298208fd1fbc4d09fa38` |

These values are asserted by `tests/app/test_platform_compatibility.py` so a change fails CI.

## 3. Feature map

<a id="feature-map"></a>

| Feature | Requirements | Components | Acceptance tests |
|---|---|---|---|
| FND-007 platform module architecture | CA-PRQ-ENB-001, ENB-006 | layer rules in `tools/supply_chain/supply_chain.py` (`layers` section); packages `core`, `worker` | `tools/supply_chain/test_supply_chain.py` (layer tests), `tests/contracts/test_isolation.py`, all existing suites and replays |
| URM-001 universal resource identity | CA-PRQ-URM-001 | `core/identity.py` (`ca-resource-identity/0.1`), `core/vectors/ca-resource-identity-0.1.json` | `tests/contracts/test_resource_identity.py`, independent checker `tests/contracts/independent/resource_identity_check.py` |
| URM-002 resource type registry | CA-PRQ-URM-002 | `core/registry.py` (`ca-resource-registry/0.1`), synthetic registry `core/vectors/ca-resource-registry-0.1-synthetic.json` | `tests/contracts/test_resource_registry.py` |
| ING-001 adapter protocol | CA-PRQ-ACQ-001, ENB-002 | `core/protocol.py` (`ca-adapter-protocol/0.1`) | `tests/contracts/test_adapter_protocol.py` |
| ING-003 adapter runtime foundation | CA-PRQ-ENB-003, PRN-007 | `worker/runtime.py`, `worker/adapters/synthetic.py` | `tests/app/test_adapter_runtime.py` |
| FND-009 tenant-aware PostgreSQL | CA-PRQ-ENT-001, ENB-004 | migration `0011_platform_tenancy.sql`, roles in `db/bootstrap.py`, `db/tenancy.py` | `tests/integration/test_platform_tenancy_db.py` |
| FND-008 job queue and outbox | CA-PRQ-ENB-005 | migration `0011`, `db/queue.py` | `tests/integration/test_platform_queue_db.py` |
| FND-011 observability | CA-PRQ-ENB-006 | `core/observability.py`, instrumentation in `worker/runtime.py` and `db/queue.py` | `tests/app/test_observability.py`, leakage scans in runtime and queue tests |

Requirement IDs follow [TRACEABILITY](../../product/TRACEABILITY.md); where a feature row lists
several requirements, the full list is kept there and in the implementation record.

## 4. Design within the approved architecture

<a id="design"></a>

- **Packages.** `core` holds pure contracts and instrumentation (standard library plus
  `contracts`, no process, network or file I/O). `worker` holds the adapter process runtime
  (the only new package that starts processes). Tenant and queue persistence live in `db`, the
  existing database layer, and do not import the driver directly. No microservice, framework,
  broker or third-party dependency is introduced.
- **Versions.** `ca-resource-identity/0.1`, `ca-resource-registry/0.1`, `ca-adapter-protocol/0.1`,
  exact-match compatibility through `contracts.versioning`. All are provisional and unreviewed.
  Contract profiles 1-5 are untouched; the new contracts are additive and are not part of any
  evidence contract profile.
- **Identity.** `car:<provider>:<partition>:<scope-path>:<type>:<native-id>` with strict
  percent-encoding, NFC-only Unicode, registry-declared case rules and a separate `generation`
  for name-based types. Tenant is carried beside the identifier, never inside it. Scope comes from
  the trusted binding.
- **Database.** Migration `0011` creates schema `ca_platform` with tenant-qualified keys, composite
  foreign keys, forced row-level security keyed on a transaction-local tenant setting, and four new
  least-privilege login roles. No existing table, view, function or grant is changed, and no
  historical row is assigned to a tenant.
- **Queue.** PostgreSQL-only, `FOR UPDATE SKIP LOCKED` claims, lease tokens, bounded attempts,
  idempotency keys, a transactional outbox written in the completing transaction. At-least-once.
- **Runtime.** Fixed entry-point table in code, `subprocess` with no shell, minimal environment,
  per-run temporary working directory, bounded stdin/stdout/stderr, timeout with process-tree
  termination. It is process separation, **not** a verified sandbox.

Ordinary engineering choices were made within the approved architecture. No design choice
conflicted with an accepted disposition or F-1, so no stop was required.

## <a id="security-items"></a>5. Security-sensitive changes for CA-MS-04 specialist review

<a id="security-inventory"></a>

| ID | Change | Why it is sensitive |
|---|---|---|
| S-03-01 | Migration `0011`: row-level security, tenant setting `ca.tenant_id`, `current_tenant()` | Tenant isolation depends on policy correctness and on the application role not switching the setting mid-transaction |
| S-03-02 | Four new database roles and their grants | Privilege model change |
| S-03-03 | `worker/runtime.py` child processes | Process execution, environment and working-directory control, termination |
| S-03-04 | `core/protocol.py` result validation | Boundary between untrusted adapter output and trusted platform state |
| S-03-05 | `core/identity.py` encoding and parsing | Identity confusion would merge resources or tenants |
| S-03-06 | `core/observability.py` redaction | Leakage of secrets or tenant data into logs |
| S-03-07 | `db/queue.py` lease, retry and outbox logic | Duplicate side effects, lost work, cross-tenant job handling |
| S-03-08 | Registry sensitive-field handling (`drop`, `digest`) | Unsalted digests of low-entropy values can be reversed by guessing |
| S-03-09 | `app/roles.py` process roles: password-file reading, database identity check on every connection of every role (the API included: own user, no superuser, no RLS bypass, API read-only), signal handling, bounded reconnection, local file consumer (single-writer lock, fsync before acknowledgement, quarantine of an incomplete final record, fail-closed on a corrupt committed record) | Credential handling and role separation of long-running processes; an operator-chosen consumer path |
| S-03-10 | `api/transport.py` request instrumentation | Log and metric content derived from untrusted requests (fixed templates and categories only) |
| S-03-11 | `app/collector_telemetry.py` and `tools/collect_k8s.py --telemetry` | Telemetry derived from Kubernetes API traffic must carry no path, token, object name or payload |
| S-03-12 | Adapter isolation from worker credentials (`runtime.child_environment`, `close_fds`) | The adapter must receive no database credential or descriptor; verified by tests, not by a sandbox |

## 6. Work packages and commits

<a id="plan"></a>

| WP | Content | Commit |
|---|---|---|
| P0 | This document and the compatibility pins | `docs(ca-ms-03): baseline and implementation plan` |
| P1 | Layer rules, `core` and `worker` packages | `feat(ca-ms-03): platform module boundaries (FND-007)` |
| P2-P3 | Identity, registry, vectors, independent checker | `feat(ca-ms-03): resource identity and type registry (URM-001, URM-002)` |
| P4-P5 | Adapter protocol, runtime, synthetic adapter | `feat(ca-ms-03): adapter protocol and runtime foundation (ING-001, ING-003)` |
| P6-P7 | Migration 0011, roles, tenancy, queue and outbox | `feat(ca-ms-03): tenant-aware database, job queue and outbox (FND-009, FND-008)` |
| P8 | Observability | `feat(ca-ms-03): observability foundation (FND-011)` |
| CI fix | pg8000 reserved placeholder; order-independent tenancy tests; discovery expectation | `fix(ca-ms-03): pg8000 reserved placeholder and order-independent tenancy tests` |
| Verification | Regression probes for pre-integration findings A-F, run against the unchanged implementation | `test(ca-ms-03): regression probes for pre-integration findings A-F` |
| Corrections | Findings A-F corrected ([record §9](implementation-record.md#verification)) | `fix(ca-ms-03): pre-integration corrections for findings A-F` |
| P9 to P11 | Process roles, real-process crash recovery, API and collector signals ([record §12 to §14](implementation-record.md#completion-matrix)) | `feat(ca-ms-03): separately runnable process roles, crash recovery tests, API and collector signals` |
| Docs | Lifecycle documents and CA-MS-01 reconciliation | `docs(ca-ms-03): implementation record and lifecycle updates` |
