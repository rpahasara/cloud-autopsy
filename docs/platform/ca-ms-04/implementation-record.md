# CA-MS-04 Security and supply-chain foundation: implementation record

**Update (2026-12-13): INTEGRATED AND TIER 1 INTERNAL ENGINEERING COMPLETED ([§20](#integration)).** The status lines below are kept as written on the dates they carry; where they say "draft", "not integrated" or "accepted in principle", §20 supersedes them. Formal security acceptance, Tier 2 and Tier 3 remain outstanding.

**Update (2026-12-13): owner dispositions recorded ([owner dispositions](owner-dispositions.md), [§19](#owner-dispositions)). The CA-MS-04 Tier 1 engineering scope is accepted in principle, subject to final controlled integration and post-integration verification. Not integrated; not completed; no security acceptance.**

**Status (kept as written): IMPLEMENTATION IN PROGRESS ON A DRAFT BRANCH; NOT INTEGRATED; NOT ACCEPTED.** Prepared for final controlled integration review: see the [exit matrix](exit-matrix.md). This is synthetic-only internal engineering at F-2 Tier 1. The four statuses are kept apart and none implies another:

| Status | State |
|---|---|
| Implementation | P0–P12 implemented as described in [§3](#packages). Exceptions: items blocked on tool dispositions, and the deferred controls in [§14](#blockers) |
| Internal verification | Automated tests on the CI runner, listed one by one in [§12](#at). AI-assisted, **not independent** |
| Specialist acceptance | **None.** No security, database/privacy or licensing reviewer is appointed. The S-03-01 to S-03-12 items remain **open** |
| Owner acceptance | **Not given.** CA-MS-04 is **not** internally completed. No merge without separate controlled integration approval |

## <a id="summary"></a>1. Summary

| Field | Value |
|---|---|
| Authorization | Owner's "GO — CA-MS-04 Security and Supply-chain Foundation", 2026-12-10; then "GO — CA-MS-04 tool evaluation, security review and final hardening", 2026-12-11 (reviewed head `31b55ad`; see [§16](#hardening)) |
| Baseline | `main` at `b1c6d6454a2f25ac80ae023fc402d77a25a47980` |
| Branch | `feat/ca-ms-04-security-foundation`, draft [rpahasara/cloud-autopsy#59](https://github.com/rpahasara/cloud-autopsy/pull/59) |
| Head | see [§15](#ci) (the record cannot carry the SHA of the commit that contains it) |
| Prepared with | AI assistance (Claude). Not an authority and not an independent reviewer |

## <a id="f2"></a>2. F-2 activation, X-EVAL and tool dispositions

**F-2 is effective.** It was integrated by PR #58 with merge commit `b1c6d6454a2f25ac80ae023fc402d77a25a47980`. Push CI run 48548901705 succeeded. Owner acceptance was given on 2026-12-10. Earlier records that say "approved, not yet effective" are historical. The current-status lines in the product documents are updated in this change.

**X-EVAL** is approved as a restricted framework under F-2 §5.2. All six committed conditions remain mandatory: disposable synthetic-only environments; no real credentials, repository secrets or write tokens; appropriately licensed tools only; evaluation is not admission, shipping approval, required-CI adoption or specialist acceptance; exact versions, sources, checksums, licences, privileges, dependencies and endpoints are recorded; and a version-specific disposition is required before execution.

| TR | Disposition (GO §3) | State in the first run (historical) | Current state |
|---|---|---|---|
| TR-01 OpenSSL | Runner or approved-image OpenSSL, test certificates only, disposable CAs | **Used.** Runner OpenSSL 3.0.13 (30 Jan 2024) at `/usr/bin/openssl`, recorded by the TLS test at run time. CAs and keys are created in a temporary directory per run and deleted with it. No key enters Git, logs or artifacts. The one embedded PEM is a public CA certificate whose key was discarded | Unchanged |
| TR-02 Sandbox | E-1 evaluation of nsjail 3.6 (GO 2026-12-11) | **First-party prototype implemented and hardened** ([§7](#isolation)). nsjail 3.6 **built at its verified commit, refused execution by the licence gate** (links LGPL-2.1 libnl). Comparison and limitations: [tool evaluation record §3](tool-evaluation-record.md#tr02) | **nsjail executed (E-1)** and compared; preferred evaluated candidate, **not admitted**; D-01 outstanding |
| TR-03 Advisory scanning | E-1 evaluation of pip-audit 2.10.1 and OSV-Scanner 2.7.1 | **Integrity verified; execution refused by the licence gate** (MPL-2.0 and unknown licences). Non-required synthetic-fixture job added; it is not a scan ([record §4](tool-evaluation-record.md#tr03)) | **Executed (E-1)** on synthetic fixtures (AT-23 evaluation evidence) |
| TR-04 History secret scanning | E-1 evaluation of Gitleaks 8.30.1, plus E-2 offline T7 use subject to approvals | **Integrity verified; execution refused** (the binary does not name its main module, so its identity is unconfirmed; its `go.mod` lists MPL-2.0 modules). GitHub secret scanning and push protection **not enabled** | **Executed (E-1)**; identity by byte-identical reproducible build (AT-24 evaluation evidence) |
| TR-05 Image SBOM | E-1 evaluation of Syft 1.57.2 | **Integrity verified; execution refused by the licence gate.** No image SBOM produced | **Executed (E-1)** after the owner's exact-component disposition of `xi2/xz`; image and source SBOMs compared ([tool evaluation §6.7](tool-evaluation-record.md#b12-tr05)) |
| TR-06 Signing | E-1 offline evaluation of Cosign 3.1.6 | **Integrity verified; execution refused by the licence gate.** Signature policy shown instead with ephemeral OpenSSL Ed25519 keys (TR-01 test-only), **not Cosign evidence** ([record §5](tool-evaluation-record.md#signing)). No OIDC, no transparency log, no release | **Cosign executed offline (E-1)**; no release signed |
| TR-07 PgBouncer | Deferred; direct connections | **Deferred.** Pooling requirements are in [§14](#blockers) | Deferred (unchanged) |

No new runtime dependency is admitted and no shipped component is approved.

**Later the same day** the owner disposed of B-12 with a restricted amendment to X-EVAL condition 2 ([F-2 §5.3](governance-amendment-f2.md#b12-amendment)). Under it, nsjail, pip-audit, OSV-Scanner, Gitleaks (identity established by a byte-identical reproducible build) and Cosign were executed for E-1 evaluation only; Syft was refused then (`xi2/xz`, public-domain dedication) and executed after the owner's exact-component disposition ([§18](#final-prep)). The table's "Current state" column supersedes the historical column.

## <a id="packages"></a>3. Work package status

| WP | Scope | Implementation | Internal verification |
|---|---|---|---|
| P0 | Threat model active for internal use; 25 findings and CA4-OBS-01 reconciled | Done ([§5](#findings); [threat model](threat-model.md)) | Inspection; source report SHA-256 unchanged |
| P1 | CA4-OBS-01 fix (`0012`), credential separation, migration window, error codes, tenant contamination, privilege regressions | Done | AT-01 to AT-07b, AT-30 on PostgreSQL 18.6 |
| P2 | Verified TLS (`ssl_context`), no plaintext fallback, development mode labelled | Done | AT-08 (7 cases), AT-08b |
| P3 | Linux adapter isolation, fail closed | First-party evaluation prototype; dedicated OS identity **not** provided | AT-09, AT-10 (partial: setuid), AT-11, AT-14, AT-31 |
| P4 | Network denial; CPU, memory, process and descriptor bounds | Done in the prototype; aggregate disk use bounded per file only | AT-12, AT-13 |
| P5 | Credential loading on opened objects; separate directories; descriptor isolation; registry 0.2 | Done | AT-06, AT-14, AT-15, AT-29 |
| P6 | Event allowlists, redaction kept, bounded cardinality, canaries | Done | AT-16, AT-17 |
| P7 | Versioned hash-chained audit log; separate privileges; verifier; relay vs consumer | Done (`0013`) | AT-18, AT-19, AT-21 |
| P8 | Retention, purge, tombstones, honest replay | Done (`0014`) | AT-20, AT-22, concurrency and re-delivery tests |
| P9 | Inventory owners, import boundaries, advisory evidence states | Done; scanners evaluated (E-1), **none admitted to CI** | Tool tests; AT-23 and AT-24 evaluation-only ([exit matrix](exit-matrix.md#at)) |
| P10 | Reproducible synthetic artifact and provenance; unsigned recorded as unsigned | Done; signing evaluated offline (E-1); no release signed | AT-25 evaluation-only; TR-05 evaluation-only |
| P11 | Disclosure process without a claimed channel | Draft ([process](vulnerability-disclosure-process.md)) | Inspection |
| P12 | AT plan, fuzzing, review packages | Done; AI-assisted reviews received and reconciled (CA-AIR-001, 002, 003) | AT-26, AT-27; AT-28 **performed** (record; not independent) |

## <a id="migrations"></a>4. Additive migrations

Migrations `0001` to `0011` are byte-identical to the baseline (verified with `git diff b1c6d64`). The new migrations are applied in order, and each is additive.

**Provisional corrections (GO 2026-12-11, section G).** `0012` to `0014` are unintegrated. `0013` and `0014` were corrected in place for CA4-GPT-003 and CA4-GPT-004: the record version is now `ca-audit-record/0.2-provisional`, and the event policy, `origin` column, `write_record` and schema checks were added. Any database created from an earlier head of this branch must be **recreated** (drop it and apply `0001`–`0014` from scratch), because the migration ledger records the old file digests. There is no in-place upgrade between provisional versions. Every CI `db-integration` run creates a fresh disposable database. It also replays the upgrade path from a baseline database at `0011` to `0014` (`test_platform_tenancy_db`, `test_watch_migration_db`); both pass on the final head ([§15](#ci)).

| Migration | Change |
|---|---|
| `0012_job_insert_initial_state.sql` | Table-level `INSERT` on `ca_platform.job` revoked from `ca_platform_app`. Column-level `INSERT` granted only for the caller-supplied columns. A `BEFORE INSERT` trigger refuses any non-initial state, attempts, lease, error or completion (42501) |
| `0013_platform_audit.sql` | Schema `ca_audit`: `record` (`ca-audit-record/0.2-provisional`; per-event policy with roles and detail schemas; `origin` of each record; SHA-256 chain) and `checkpoint`. `append` is a SECURITY DEFINER function under a chain lock. No UPDATE or TRUNCATE by anyone. DELETE happens only in `purge_before`, which records its boundary first. Job transitions are audited by an `AFTER UPDATE` trigger |
| `0014_lifecycle_purge_tombstones.sql` | Schema `ca_lifecycle`: data classes, provisional policies, a minimized tombstone, `mark`, `purge` and an engine-readable tombstone state view. The append-only guards of `evidence_version`, `evidence_binding_record` and `acquisition_batch` are replaced by a guard that still forbids everything except the purge transitions made inside `purge`. Re-delivery of purged content is refused |

## <a id="findings"></a>5. Finding reproduction and remediation matrix (P0)

Classes follow the GO: **RD** reproduced defect, **AL** architectural limitation, **MIT** mitigated, **DR** deferred requirement, **INC** incorrect, **UH** unverified hypothesis, **FO** future obligation. The CA-AIR-001 matrix is unchanged; this table records the state after implementation.

| ID | Threat and component | Class now | Control and evidence | Residual risk |
|---|---|---|---|---|
| CA4-OBS-01 | `ca_platform_app` inserts a job in a non-initial state | **RD → fixed** | AT-04a reproduced it at `0001`–`0011` (all six non-initial inserts accepted). `0012` fix; AT-04b shows all refused (42501), with legitimate enqueue intact | Low |
| ARCH-01 | Adapter coverage is asserted | AL | Labelled `adapter_asserted`; AT-27 | Unchanged by design |
| ARCH-02 | Process separation is not a sandbox | MIT (partial) | Isolation launcher ([§7](#isolation)); secure mode requires it | Medium: no dedicated uid; not specialist-verified |
| RLS-01 | App role can select any tenant | AL | Documented limitation; AT-01 shows it; AT-03 catches contamination | High for a compromised app role; **not accepted** (B-06) |
| RLS-02 | Context survives pooled reuse | MIT | Transaction-local; AT-03 refuses a leftover context; PgBouncer deferred (TR-07) | Low (direct connections) |
| ROLE-01 | Worker sets `completed_at` early | INC | Already constrained by `0011`; AT-05 regression | — |
| ROLE-02 | Migrator reaches owner authority | MIT | Controlled window: LOGIN and `SET` membership only inside it; closure terminates sessions and verifies (AT-07, AT-07b); separate credential directory (AT-06) | Medium: owner-level DDL is inherent |
| PROC-01 | Escape hatch is fail-open | MIT | Refused in secure mode and with isolation (AT-31, AT-11) | Low |
| PROC-02 | No CPU, memory or process limits | MIT | rlimits and seccomp process denial (AT-13) | Low–Medium: disk bounded per file only |
| NET-01 | Unrestricted adapter network | MIT | seccomp denies every socket family; Landlock TCP rules (AT-12) | Low on supported hosts |
| CRED-01 | Database socket reaches the adapter | MIT | AT-14 with a live PostgreSQL connection, with and without isolation | Low |
| CRED-02 | Password files unchecked | **Fixed** | `credentials.read_secret` on opened objects (AT-29) | Low |
| VAL-01 | Coverage not checked against resources | INC | Remedy rejected (empty inventories). AT-27 | — |
| VAL-02 | No per-tenant quotas | FO | Per-job limits only | Medium, later milestone |
| ID-01 | Misclassified immutable type | MIT | `generation` mandatory; AT-26 identity fuzzing | Low |
| ID-02 | Unsalted digest reversible | MIT | Registry 0.2 refuses `digest` (AT-15). 0.1 kept for history | Low for 0.2; 0.1 documents still carry digests |
| QUEUE-01 | Error codes not allowlisted | **Fixed** | Closed vocabulary with retryability classes (AT-30) | Low |
| QUEUE-02 | Relay self-asserts publication | MIT | `reconcile_delivery` separates acknowledgement from consumer delivery (AT-19) | Medium: needs consumer ledgers |
| LOG-01 | Pattern redaction incomplete | MIT | Event-specific allowlists plus redaction (AT-16, AT-17); since CA-AIR-003 OBS-02 every reason is a closed vocabulary and no free-text field remains | Low |
| LOG-02 | `tenant_ref` stable | AL | Documented as pseudonymous, not anonymous | Low internally; revisit before export |
| SC-01 | No signature verification | DR | Unsigned provenance recorded as unsigned; a required signature is refused when absent; signature policy shown with ephemeral keys; Cosign blocked (B-12) | Medium |
| SC-02 | Uninventoried imports | MIT | Existing check, plus the ctypes boundary | Low |
| CI-01 | Workflow controls unverified | DR | Required jobs unchanged; a non-required advisory job and a read-only scratch evaluation workflow added under the GO of 2026-12-11, both checked by `supply_chain.py check` (read-only token, full-SHA pins, no secrets) | Low |
| TLS-01 | No verified TLS | **Fixed** | `ssl_context` with CA, chain and hostname verification and a protocol minimum; no fallback (AT-08, AT-08b). Since CA-AIR-003 TLS-02, development mode refuses any database host that is not loopback or a local socket | Low in secure mode; development mode is labelled plaintext and local-only |
| AUDIT-01 | No audit log | MIT | `0013` and verifier (AT-18, AT-21); per-event role and schema policy and single-snapshot verification (CA4-GPT-003, CA4-GPT-004) | Medium: no external trusted checkpoint |
| CLOUD-01 | No provider boundary | FO | Out of synthetic scope (CA-PAD-009) | — |

No finding is classified UH. Every specialist requirement from CA-AIR-001 is kept.

## <a id="db"></a>6. Database privilege and TLS verification

- **Privileges.** These are verified on PostgreSQL 18.6 (pinned digest image):
  - AT-04a, AT-04b and AT-05.
  - AT-30: an unregistered error code, or an inconsistent retry flag, is refused before any statement.
  - AT-03: tenant contamination.
  - AT-07 and AT-07b: closure terminates the remaining sessions and records `{login: false, owner_set: false, backends: 0}`.
  - AT-01: limitation shown, not "fixed".
  - Isolation against a compromised application role is **not claimed**.
- **TLS (P2).** Development behaviour was observed before any change, not assumed: server `ssl=off`, session `ssl=False` (AT-08b). Secure mode was then verified against a disposable TLS server: TLSv1.3, `TLS_AES_256_GCM_SHA384`, verified loopback by IP and by name. Refused:
  - wrong CA;
  - wrong hostname;
  - expired certificate;
  - TLS-off server;
  - forced downgrade below the configured minimum.

  There is no plaintext fallback.

## <a id="isolation"></a>7. Sandbox and resource-control evidence (P3, P4)

The launcher is `worker/isolation.py`. It is an evaluation prototype and **not** specialist-verified containment. It applies these controls in order:

1. Refuses to run as root or with any capability.
2. Sets rlimits (512 MiB address space, CPU seconds, 32 descriptors, 16 MiB per file, no core).
3. Sets `umask 077`, a parent-death signal and non-dumpable.
4. Sets `no_new_privs`.
5. Applies Landlock: read-only interpreter, libraries and adapters directory; read-write only the private working directory; execute only on the interpreter file and the ELF loader (CA4-GPT-002); TCP denied on ABI 4 and later; abstract Unix sockets and signals scoped to the adapter on ABI 6 and later.
6. Applies seccomp: kills foreign-architecture and x32 calls; denies `socket` and `socketpair`, process creation (`clone` without `CLONE_THREAD`, `fork`, `vfork`; `clone3` returns ENOSYS), `ptrace`, `process_vm_*`, `bpf`, `perf_event_open`, `userfaultfd`, `io_uring_setup`, `unshare`, `setns`, `mount` and the key-ring calls.
7. Verifies the result, then `execve`s the adapter.

Any failure exits 121, which becomes the typed `isolation_unavailable` outcome.

**Hardening for CA-AIR-002:**

- seccomp allows `kill`, `tgkill`, `rt_sigqueueinfo` and `rt_tgsigqueueinfo` only towards the adapter's own pid, and denies `tkill`, `pidfd_open`, `pidfd_send_signal` and `pidfd_getfd`.
- The runtime enforces a working-directory budget (default 64 MiB and 1,024 entries), polled every 0.1 s. Exceeding it ends the run with the FINAL code `workdir_limit`.
- Mechanism subsets, used to attribute AT-10 refusals, are refused outside an explicit evaluation policy.

- **Host:** the CI runner (Ubuntu 24.04, x86_64) reported Landlock ABI 8, seccomp, non-root and no capabilities. Where prerequisites are missing, the containment tests are **skipped with the missing list** and never reported as passing. On such hosts the runtime refuses secure-mode execution (AT-11).
- **Positive controls:** each isolated probe is paired with an unisolated control on the same target. The control shows that the listener, the credential file and the worker's `/proc` entry are reachable without isolation.
- **Bounded probes:**
  - one connection attempt per target;
  - allocation capped at 512 MiB against a 256 MiB limit;
  - 64 descriptors against a limit of 32;
  - one fork;
  - a CPU loop ended by `RLIMIT_CPU` (1 s) within 5 s.

  No uncontrolled exhaustion workload runs.
- **Not provided:** a dedicated OS identity per adapter (this needs a privileged launcher or a pre-created account); a filesystem disk quota (the budget is polled); specialist escape testing. A setuid bit on the adapter's own file is not prevented. `no_new_privs` makes it ineffective (AT-10 partial).

## <a id="credentials"></a>8. Credential protection and leakage

- **`credentials.read_secret`.** It opens the directory with `O_NOFOLLOW|O_DIRECTORY` and the file relative to that descriptor with `O_NOFOLLOW`. Checks are made with `fstat` on the opened objects:
  - owner;
  - mode;
  - regular file;
  - one link;
  - size bound;
  - printable content.

  Every refusal names its check (AT-29, on Linux).
- **Credential separation.** The runtime and migration credential directories are separate. A runtime process refuses to start when given a migration credential (AT-06). Directory separation alone is **not** isolation when every role runs as one OS identity (CA4-GPT-006). Secure mode therefore refuses to start when another login role's credential is readable by the process, and it refuses to run as root. With distinct disposable OS users, a role reads only its own credential; this was tested on a disposable runner ([CA-AIR-002](reviews/CA-AIR-002-chatgpt.md)). `bootstrap.per_role_dirs` requires a separate migration directory.
- **Leakage.** Canaries were tested across environment, adapter results, stderr, API headers, native payloads, database errors, queue and audit events (AT-17). Instrumentation does not change results.

## <a id="audit"></a>9. Audit and lifecycle verification (P7, P8)

**Audit (P7).**

- Job transitions are appended in the same transaction as the transition. Migration-window transitions are recorded through a callback.
- Direct writes are refused for every role. The owner cannot UPDATE or TRUNCATE records.
- The verifier recomputes every digest independently in Python:
  - Modification, deletion and reordering are reported at the exact position (AT-18).
  - Tail truncation, rollback and a whole-chain rewrite are **not** detected without a separately trusted checkpoint. They are detected with one. Both behaviours are tested and documented: a chain without an external anchor is **not** described as protection against a privileged rewrite.
- Retention purge verifies from its recorded boundary (AT-21). The verifier reads records and boundary in one `REPEATABLE READ` snapshot. A trusted checkpoint older than the retention boundary is reported `checkpoint_unverifiable`, never `intact` (CA4-GPT-004).
- Each event type has a policy: either it is generated by the database or it is an application assertion. Assertions name the roles that may make them and a schema for their details. Each record carries its `origin` (CA4-GPT-003). The chain shows that records were not altered after writing; **it does not prove that an asserted event is true**.
- The relay's acknowledgement is distinguished from consumer delivery (AT-19).

**Lifecycle (P8).** Policies are provisional; CA-DEC-005 is Proposed.

- A run must be marked before purge. A run within its retention period cannot be marked.
- Purge removes every stored payload copy and verifies the result in the same transaction.
- Replay of a purged run raises `EvidencePurgedByPolicy`. This is decided by the tombstone, whatever the payload's state: it covers a payload kept for another run, and a run with no evidence (CA4-GPT-005). A damaged payload without a tombstone raises `EvidenceCorrupt` (AT-20).
- Payloads shared with an unmarked run are kept.
- The lifecycle role cannot delete or update directly (AT-22).
- A replay snapshot taken before a concurrent purge stays consistent.
- Re-delivery of identical purged evidence is refused (55000) rather than silently linked. A verified restore path is deferred.
- All destructive tests run on disposable synthetic databases. No sealed evidence or archived bundle is rewritten.

## <a id="tools"></a>10. Tool evaluation and approval records

The E-1 evaluation is recorded in the [tool evaluation record](tool-evaluation-record.md). Summary:

| Tool | Version and pin | Integrity | Gate decision | Executed |
|---|---|---|---|---|
| nsjail | 3.6, commit `f7847553`, kafel `76d0f41b` | Commits verified | Refused: licence (links LGPL-2.1 libnl; 3.6 does not build without it) | No |
| pip-audit | 2.10.1, wheel `99ef3f60…` | Verified | Refused: licence (certifi MPL-2.0; 4 unknown) | No |
| OSV-Scanner | 2.7.1, `fb7dab19…` | Verified | Refused: licence | No |
| Gitleaks | 8.30.1, `551f6fc8…` | Verified | Refused: identity (no main module in the binary's build information) | No |
| Syft | 1.57.2, `ad92bd3e…` | Verified | Refused: licence | No |
| Cosign | 3.1.6, `318a99ad…` | Verified | Refused: licence | No |
| OpenSSL | 3.0.13 (runner) | — | Existing test-only use | Yes (TLS tests; signature-policy tests) |
| PgBouncer | — | — | Deferred | No |

No advisory affects a selected version. The licence refusals are blocker **B-12** ([§14](#blockers)).

## <a id="artifacts"></a>11. Artifact integrity and SBOM evidence (P10)

- `tools/supply_chain/evidence.py build` writes a deterministic source artifact and a `ca-build-provenance/0.1` record, and `verify` checks them. The build is uncompressed ustar with sorted entries, mtime 0, uid and gid 0, mode 0644, `__pycache__` excluded, and LF content.
- The record holds:
  - source commit;
  - inventory digest;
  - source SBOM digest (`source_inventory_cyclonedx`, **not** an image SBOM);
  - Python version and implementation;
  - configuration;
  - artifact digest and size;
  - `signature: unsigned`.
- Tests:
  - Reproducibility (byte-identical rebuild).
  - A one-byte artifact change is rejected.
  - A one-byte SBOM change is rejected.
  - A record for another artifact is rejected.
  - A record that claims a signature is rejected, because this tool cannot verify one.
- Nothing is published. No production-provenance claim is made. Commit history is not rewritten, and no signed-commit requirement is introduced.
- The final head's artifact and SBOM digests are in [§15](#ci).

## <a id="at"></a>12. Acceptance-test results

| AT | Result | Where |
|---|---|---|
| AT-01 | Limitation demonstrated (as specified) | `test_ca_ms04_db` |
| AT-02 | Pass | `test_ca_ms04_p1_p2_p5` |
| AT-03 | Pass | `test_ca_ms04_db` |
| AT-04a | Defect reproduced at baseline | `test_ca_ms04_db` |
| AT-04b | Pass after `0012` | `test_ca_ms04_db` |
| AT-05 | Pass | `test_ca_ms04_db` |
| AT-06 | Pass | `test_ca_ms04_p1_p2_p5` |
| AT-07 | Pass | `test_ca_ms04_db` |
| AT-07b | Pass | `test_ca_ms04_db` |
| AT-08 | Pass (7 cases) | `test_ca_ms04_tls_db` |
| AT-08b | Pass (observation recorded) | `test_ca_ms04_db`, `test_ca_ms04_tls_db` |
| AT-09 | Pass on the CI runner (specialist acceptance outstanding) | `test_ca_ms04_p3_p4` |
| AT-10 | Pass on the CI runner, **with attribution**. A target process admits any tracer, so the unisolated control succeeds. `no_new_privs` alone refuses nothing; `no_new_privs` plus seccomp refuses ptrace and signals; `no_new_privs` plus Landlock refuses ptrace and `/proc` reads (and signals at Landlock ABI ≥ 6). The setuid case measures privilege: unisolated `sudo -n id -u` prints `0`, rlimits alone still print `0`, `no_new_privs` prevents the elevation, and full isolation refuses the execution. Each probe is bounded | `test_ca_ms04_p3_p4` |
| AT-11 | Pass | `test_ca_ms04_p3_p4` |
| AT-11b | First-party prototype and **nsjail 3.6 (executed under the B-12 exception)** measured against an unisolated control on 17 bounded probes, including the CA-AIR-003 memory-file and parent-signal probes ([tool evaluation §6.8](tool-evaluation-record.md#b12-tr02)). Earlier run: nsjail built, not executed | [Tool evaluation §3](tool-evaluation-record.md#tr02) |
| AT-12 | Pass on the CI runner | `test_ca_ms04_p3_p4` |
| AT-13 | Pass on the CI runner (memory, descriptors, processes, CPU) | `test_ca_ms04_p3_p4` |
| AT-14 | Pass, with a live PostgreSQL connection, with and without isolation | `test_ca_ms04_descriptor_db`, `test_ca_ms04_p3_p4` |
| AT-15 | Pass | `test_ca_ms04_registry_v2` |
| AT-16 | Pass | `test_ca_ms04_p6` |
| AT-17 | Pass | `test_ca_ms04_p6` |
| AT-18 | Pass | `test_ca_ms04_audit_lifecycle_db` |
| AT-19 | Pass | `test_ca_ms04_audit_lifecycle_db` |
| AT-20 | Pass | `test_ca_ms04_audit_lifecycle_db` |
| AT-21 | Pass | `test_ca_ms04_audit_lifecycle_db` |
| AT-22 | Pass | `test_ca_ms04_audit_lifecycle_db` |
| AT-23 | **Evaluation-only evidence; not met as specified.** pip-audit 2.10.1 and OSV-Scanner 2.7.1 (E-1, B-12 exception) classify the vulnerable fixture `findings`, the clean fixture `no_known_findings_in_scanned_scope`, an unreachable source `scan_unavailable` and a malformed fixture `scan_failed`. The plan expects an **advisory job that fails on the unreviewed Critical**: no scanner is admitted to CI and no severity gate exists ([exit matrix §7](exit-matrix.md#dispositions), item 1). The non-required `advisory-evidence` job remains a fixture-policy test | [`run_tools.py advisory`](../../../tools/tool_eval/run_tools.py), [tool evaluation §6.4](tool-evaluation-record.md#b12-at23) |
| AT-24 | **Evaluation-only evidence.** Gitleaks 8.30.1 (identity by reproducible build; E-1) finds a committed-then-removed fake token in a synthetic repository (rule, commit, file); a clean history is clean; a non-repository is `failed`; the value appears in no output. Acceptance needs the tool approved, which it is not. **No real repository history was scanned** | [`run_tools.py secrets`](../../../tools/tool_eval/run_tools.py), [tool evaluation §6.5](tool-evaluation-record.md#b12-at24) |
| AT-25 | **Evaluation-only evidence.** Altered artifact, SBOM or record, untrusted signer, invalid and missing signature refused, with OpenSSL Ed25519 and with Cosign 3.1.6 offline (network namespace, ephemeral keys, no transparency log, no OIDC). **No release artifact is signed** (D9; [exit matrix §7](exit-matrix.md#dispositions), item 2) | `test_evidence`, `test_signing_eval`, [`run_tools.py sign`](../../../tools/tool_eval/run_tools.py), [tool evaluation §6.6](tool-evaluation-record.md#b12-at25) |
| AT-26 | Pass (seeded, bounded) | `test_ca_ms04_p12` |
| AT-27 | Pass | `test_ca_ms04_p12` |
| AT-28 | **Performed (record).** Every finding is dispositioned with original and reconciled severity: [CA-AIR-001](reviews/CA-AIR-001-deepseek.md) (25), [CA-AIR-002](reviews/CA-AIR-002-chatgpt.md) (6, from the owner's GO; no raw output supplied), [CA-AIR-003](reviews/CA-AIR-003-deepseek.md) (8, and the reassessment of the 25). Both DeepSeek originals are stored byte for byte with checksums. The owner accepted the CA-AIR-003 reconciliation direction for final internal engineering review (2026-12-11). AI-assisted, **not independent**; not security acceptance; architectural limitations remain (D-01 to D-05) | `test_ca_air003_db`, `test_ca_ms04_p3_p4`, `test_ca_ms04_p6`, `test_ca_ms04_p1_p2_p5` |
| AT-29 | Pass on Linux (POSIX-only; skipped on Windows development machines) | `test_ca_ms04_p1_p2_p5` |
| AT-30 | Pass | `test_ca_ms04_db`, `test_ca_ms04_p1_p2_p5` |
| AT-31 | Pass | `test_ca_ms04_p1_p2_p5` |

Every expected denial in these tests is paired with a positive control or a prerequisite check, so a missing prerequisite is never counted as a denial.

## <a id="compat"></a>13. Historical replay and compatibility

- The six `examples/bundles` replays, re-run on this branch, give the baseline digests: `f9934a8b`, `c95ad803`, `c9277c48`, `080a1cd3`, `58e15e48`, `98229e03`.
- These are byte-identical to the baseline `b1c6d64`:
  - migrations `0001`–`0011`;
  - contracts, engine and core vectors;
  - `examples/`;
  - `.github/`;
  - the original DeepSeek report (SHA-256 `f0a855142b7fdfbd56bcabfce597abaaeb424abfc8c3f4ff5d86c65d0bda4573`).
- Registry 0.1 and its vector load unchanged. Contract profiles 1–5 and rule profiles 1–4 are unchanged.
- Other preserved items: candidate `7796c08` and its manifest, PR #14, D12, T1–T7, S1–S2, CA-DEC-006 (Proposed), archived evidence and tags.
- **Historical test expectations updated** (each marked "recorded for review" in the source):

  | Test | Change |
  |---|---|
  | `test_postgres` | Migration count 11 → 14 |
  | `test_db_offline` | Migration list appended |
  | `test_platform_tenancy_db` | Last-applied migrations and upgrade list |
  | `test_resource_registry` | Unknown-version example `0.2` → `0.3`, because `0.2` now exists |

  No assertion was weakened or removed.

## <a id="blockers"></a>14. Remaining blockers and deferred controls

| ID | Item | Needed |
|---|---|---|
| B-03, B-04, B-05, B-06 | Security, database/privacy, licensing reviewers and High/Critical risk authority unappointed | Appointments. S-03-01 to S-03-12 stay open |
| B-07 | **Resolved by the GO of 2026-12-11** for the approved scope: a non-required `advisory-evidence` job and the read-only scratch workflow `ca-ms-04-tool-evaluation`. `id-token: write` was **not** approved and is not used. Ruleset coverage is unchanged | — |
| B-10 | X-1 to X-6 not executed (private reporting, secret scanning, push protection). **Owner 2026-12-13: the published disclosure channel is deferred to X-1; an operational channel is required before external testing or deployment ([D4](owner-dispositions.md#d4))** | Separate authorization |
| B-11 | Version-specific dispositions | **Given** 2026-12-11 (E-1 for six versions) |
| B-12 | Licence gate refused all six E-1 tools (MPL-2.0, LGPL-2.1, CC-BY and unknown licences; Gitleaks identity unconfirmed) | **Disposed by the owner 2026-12-11**: restricted amendment to X-EVAL condition 2 ([F-2 §5.3](governance-amendment-f2.md#b12-amendment)). Unknowns resolved from exact-version evidence; Gitleaks identity established. `xi2/xz` approved by the owner as an exact component for Syft evaluation only; TR-05 performed ([tool evaluation §6.7](tool-evaluation-record.md#b12-tr05)). **Nothing remains under B-12**; admission of any tool is a separate request |
| D-01 | **Owner 2026-12-13: a mandatory blocker for every Tier 2 and Tier 3 authorization; prototype approved for restricted synthetic internal engineering only ([D5](owner-dispositions.md#d5)).** Dedicated OS identity per adapter; namespaces; cgroup limits; aggregate disk quota (the prototype's working-directory budget is polled, not a quota) | Privileged launcher design and specialist review. nsjail was observed to provide identity, namespaces, per-jail cgroups and a real filesystem bound, but it is an **unadmitted** component; the admission request is in [§17](#b12-followup). Outstanding |
| D-02 | External trusted audit checkpoint (outside the database) | Design and key/storage decision |
| D-03 | Verified restore path for purged evidence | CA-DEC-005 disposition |
| D-04 | Connection pooling (TR-07). It must preserve transaction-local tenant context, refuse session state, and keep TLS verification to the server | Future pooling GO |
| D-05 | Consumer-side delivery ledgers for real consumers | Later milestone |

## <a id="ci"></a>15. CI results

### 15.1 After the GO of 2026-12-11

The **code head is `ee00b5b`**: the last commit to change code, tests or workflows. Later commits change documentation only. The final head and its full manual dispatch are given in the PR description, because a record cannot name the commit that contains it.

| Evidence | Run | Result |
|---|---|---|
| Before: reproduction tests only (`dbb45fa`) | 48625077518 | `offline-checks` and `db-integration` **failed** as expected (23 reproduced; [CA-AIR-002 §3](reviews/CA-AIR-002-chatgpt.md#matrix)) |
| After: fixes (`86d6a44`) | 48711440072 | 9 of 9 jobs succeeded |
| PR run on `1171e64` (contains code head `ee00b5b`) | 48713071679 | **9 of 9 jobs succeeded**, including the new non-required `advisory-evidence`. `db-integration`: 224 tests, none skipped |
| Scratch tool evaluation on `ee00b5b` | 48711745569 | `gate`, `sandbox-comparison` and `privileged-identity` succeeded. Every tool's integrity verified; **every tool refused execution** ([tool evaluation record](tool-evaluation-record.md)) |

**Skipped tests on the PR run.** In `offline-checks`, these are the Windows-only cases, one off-POSIX refusal, one database-mode CLI case, and the two CA4-GPT-006 distinct-identity tests. Those two need root; they ran and passed in the scratch `privileged-identity` job. No containment, AT-10, credential, TLS, audit or database security test was skipped.

**Artifact evidence (P10) at `1171e64`:**

- synthetic source artifact `sha256:2c164d6eb352cae3ae7a90fb8af63479dc0293267ec35c471bd5c741c213015e` (1,433,600 bytes);
- source SBOM `sha256:0d8a3546d975ac783f94ac432ce718c59056550ec33643610b8c360740c6157d`;
- inventory `sha256:c51a72b9722daa3fb9d42d02ea8e3f0ef7c06f527b25c24fa0dc3a4753ba4383`;
- signature: **unsigned** (Cosign refused, B-12).

### 15.2 Before the GO of 2026-12-11 (historical)

**Code head `2a21c9b`** (the last commit that changes code or tests). Pull-request run **48579370692**: **8 of 8 jobs succeeded**.

| Job | Result | Notes |
|---|---|---|
| `offline-checks` | Success | Every `tests/*` suite plus tools. Containment tests ran: Landlock ABI 8, seccomp, non-root. AT-26: 3,000 mutations, 2,973 rejected with typed codes, 27 accepted whole |
| `db-integration` | Success | 201 PostgreSQL tests, none skipped. Includes AT-01 to AT-08b, AT-14, AT-18 to AT-22 and the TLS server cases |
| `collector-kind`, `collector-logs-kind`, `collector-watch-kind`, `collector-configmap-kind` | Success | Unchanged collector paths |
| `incident-eval-smoke`, `product-kit-isolated` | Success | — |

**Skipped tests** in that run are platform-specific only:

- the NTFS and Windows junction refusals, which apply only on Windows;
- one off-POSIX credential refusal;
- one database-mode bundle CLI case, which the offline job cannot run.

No containment, credential, TLS or database security test was skipped.

**Observations recorded by the tests** (run 48579370692):

| Test | Observation |
|---|---|
| AT-04a at baseline | All six non-initial inserts accepted |
| AT-07b | Closure terminated 1 session; state `{login: false, owner_set: false, backends: 0}` |
| AT-08b development | Server `ssl=off`, session not encrypted |
| AT-08b secure | TLSv1.3, `TLS_AES_256_GCM_SHA384` |
| TR-01 | OpenSSL 3.0.13 at `/usr/bin/openssl` |
| AT-10 control | ptrace of the worker without isolation was already refused (EPERM, Yama), so the isolated refusal is attributed to seccomp only by construction of the filter, not by this pair |

**Artifact evidence (P10)**:

- Synthetic source artifact `sha256:bfd01334fd89a673313cc2ca07f25cde5fbc1455190506d0c198218e1483e589` (1,402,880 bytes). The CI Linux build and a Windows workstation build are identical.
- Source SBOM `sha256:0d8a3546d975ac783f94ac432ce718c59056550ec33643610b8c360740c6157d`.
- Inventory `sha256:c51a72b9722daa3fb9d42d02ea8e3f0ef7c06f527b25c24fa0dc3a4753ba4383`.
- Signature: **unsigned**.

Earlier runs on this branch are part of the record of defects found and fixed, not hidden:

| Run | Failure | Fix |
|---|---|---|
| 48563317406 | Symlinked-directory check name; TLS server settings overridden by command-line flags; `late_acknowledgement` unregistered | Fixed |
| 48570227135 | The allowlist rejected the fixed `<rejected>` route label | Fixed |
| 48572501063 | Lifecycle guard referenced a field of another table; AT-04b assumed `0012` was last | Fixed |
| 48575135691 | Isolated runs refused, because Landlock blocked the ELF loader | Fixed |
| 48576558939 (`0505b8c`) | — | 8 of 8 succeeded |

The documentation-only commit that adds this section, and the full manual `workflow_dispatch` run on the final head, are listed in the pull request body.

## <a id="hardening"></a>16. Tool evaluation, security review and final hardening (GO 2026-12-11)

| Item | Record |
|---|---|
| Reviewed head | `31b55ad8f39c52dc96af77675db66928a20e842d` |
| ChatGPT AI-assisted review | [CA-AIR-002](reviews/CA-AIR-002-chatgpt.md): six findings plus the AT-10 observations. Each was reproduced or disproved, with failing tests before the fix and passing tests after |
| Tool evaluation | [Tool evaluation record](tool-evaluation-record.md): integrity verified for all six versions; all six refused execution by the licence gate (B-12) at that time. *Superseded: see [§17](#b12-followup) and [§18](#final-prep)* |
| Workflows | `spike-ci.yml` gains the non-required `advisory-evidence` job only; the required jobs are unchanged. New `ca-ms-04-tool-evaluation.yml`: `contents: read`, no secrets, no `id-token`, no publishing, scratch branch or manual dispatch only |
| Migrations | Provisional `0013` and `0014` corrected; disposable-database recreation in [§4](#migrations) |
| DeepSeek | Final pinned package prepared ([review packages §6](reviews/review-packages.md#final)); not sent by Claude. *Later: a DeepSeek report of `31b55ad` was supplied by the owner and is reconciled as CA-AIR-003 ([§17](#b12-followup))* |
| Not done | X-1 to X-6 not executed. No real cloud or AI integration, no customer data, no runtime dependency admitted, CA-MS-05 not started, no merge. **No independent security acceptance is claimed** |

## <a id="b12-followup"></a>17. Restricted licence exception and DeepSeek follow-up (GO 2026-12-11)

| Item | Record |
|---|---|
| Starting head | `62595f6d0446cb2fd8503c838fb5c0eebbd0b7a4` (main `b1c6d6454a2f25ac80ae023fc402d77a25a47980`) |
| B-12 | **Disposed by the owner**: restricted amendment to X-EVAL condition 2, recorded in [F-2 §5.3](governance-amendment-f2.md#b12-amendment) with its ten conditions. The gate distinguishes `evaluation_permitted_under_exception` from `execution_permitted` (admission is neither), applies the exception only in the `e1-evaluation` scope, and keeps refusing unknown licences, unlisted licences, wrong identities, mismatched hashes, version drift and other scopes (tests in [`test_tool_eval.py`](../../../tools/supply_chain/test_tool_eval.py)) |
| Licence and identity reconciliation | [Tool evaluation §6.1](tool-evaluation-record.md#b12-components): every unknown resolved from exact-version evidence, or kept unresolved. pip-audit hash-locked with drift refused ([§6.2](tool-evaluation-record.md#b12-pip)). Gitleaks identity by a byte-identical reproducible build ([§6.3](tool-evaluation-record.md#b12-gitleaks)) |
| Executed (E-1, synthetic only) | nsjail 3.6, pip-audit 2.10.1, OSV-Scanner 2.7.1, Gitleaks 8.30.1, Cosign 3.1.6. **Not executed:** Syft 1.57.2 (public-domain dedication of `xi2/xz` awaits an owner ruling) |
| AT results | AT-23 and AT-24 pass on synthetic fixtures; AT-25 Cosign part passes offline; AT-11b now includes nsjail; TR-05 not performed then (performed later, [§18](#final-prep)); AT-28 records present ([§12](#at)) |
| CA-AIR-003 | [DeepSeek report of `31b55ad`](reviews/CA-AIR-003-deepseek.md), archived byte for byte (21,473 bytes, SHA-256 `83c84060…4c04f04`). Reproduced and corrected: ISO-01 (with ISO-03) and OBS-02. Corrected earlier: ISO-02 (CA4-GPT-002), AUDIT-02 (CA4-GPT-003). Disproved as stated: TLS-02 (a related development-mode default corrected). MIGRATION-01: the window exists as described, no authority survives closure; closure now verifies that nothing else can act as owner, and the linearization point and its limits are documented. SUPPLY-01: Cosign evaluated offline; release provenance stays deferred |
| Migrations | `0001`–`0014` **unchanged** by this GO (no migration correction was needed) |
| Workflows | `spike-ci.yml` unchanged by this GO. The scratch workflow gained per-tool jobs; it keeps `contents: read`, no secrets, no `id-token`, no publishing, scratch branch or manual dispatch only. `advisory-evidence` remains a fixture-policy test. Required checks and branch protection unchanged. The scratch branch and its runs are kept |
| Interface change | Log `reason` fields now carry fixed codes instead of messages (OBS-02). Three historical tests that matched message text now match the exact code, each as specific as before |

**Admission request (not acted on; the runtime criterion stays outstanding).** A first-party design that gives each adapter its own OS identity, aggregate cgroup limits and a real filesystem quota needs a privileged supervisor. The only one evaluated is nsjail. If the owner wants D-01 met that way, the request is: **admit nsjail 3.6** (tag `3.6`, commit `f78475530b46d0186111a9096b30725f816b55fe`, kafel `76d0f41bf3eb5c4008713d64b9767b461a9129a3`), built from source with libnl-3 and libnl-route-3 (LGPL-2.1-only, dynamically linked), libprotobuf (BSD-3-Clause) and zlib, as an **E-3 runtime dependency of the worker host**. That would need root or unprivileged user namespaces on that host, a parent cgroup for aggregate limits, licensing review for distributing LGPL libraries with a deployment, and security review. No such admission is made or assumed here.

**Remaining limitations.** The isolation prototype is not a verified sandbox: denying `memfd_create`, `memfd_secret` and `execveat` closes the paths tested, not every path. No dedicated adapter identity, no aggregate cgroup limit and no filesystem quota in the prototype (D-01). Owner authority used inside a migration window has lasting effects; closure ends the authority only. Application audit assertions remain claims by their role. Advisory unavailability is inferred from tool error text. Gitleaks's own exit status does not distinguish a non-repository from a clean history. No specialist, licensing or legal acceptance is claimed, and no High or Critical risk is accepted.

**CI evidence for code head `bcdc8a5`.** PR run **48762210786**: 9 of 9 jobs succeeded, no workflow step skipped. `db-integration`: 233 tests, none skipped. `offline-checks`: every suite passed; 8 skipped tests, all platform- or privilege-specific, listed in [CA-AIR-003 §5](reviews/CA-AIR-003-deepseek.md#after). Scratch run **48762255456**: 8 of 8 jobs succeeded (gate, advisory scanning for both tools, secret history, image SBOM with Syft refused, signing, sandbox comparison, privileged identity). Before evidence: run 48752928203 on `713e5c9` (reproduction tests only). The final head that contains this record has its own PR run and manual dispatch, reported on the pull request (a record cannot name the commit that contains it).

## <a id="final-prep"></a>18. Final Syft evaluation and acceptance preparation (GO 2026-12-11)

| Item | Record |
|---|---|
| Starting head | `8bcd73dd201c1b7d80b82bf5069a85ae788b291b` (main `b1c6d6454a2f25ac80ae023fc402d77a25a47980`) |
| Public-domain disposition | `github.com/xi2/xz` `v0.0.0-20171230120015-48954b6210f8`, LICENSE blob `b56f2e6a…`, classified as an identified public-domain dedication and approved as that exact component for Syft 1.57.2 E-1 evaluation only ([F-2 §5.3](governance-amendment-f2.md#b12-amendment) and its later-dispositions table, [tool evaluation §6.7](tool-evaluation-record.md#b12-tr05)). The gate enforces it per tool, version, classification and scope |
| TR-05 | **Performed (E-1).** Syft 1.57.2 (archive `ad92bd3e…`, binary `17cc40c1…`, commit `1a72047f…`) scanned the PostgreSQL image (index `e3d24f69…`, `linux/amd64` manifest `e923a22a…`) and the source tree; CycloneDX 1.6; compared with the inventory-derived SBOM ([tool evaluation §6.7](tool-evaluation-record.md#b12-tr05)) |
| DeepSeek | The owner accepted the CA-AIR-003 reconciliation direction for final internal engineering review. AT-28 is recorded as **performed** ([§12](#at)). This is not independent security acceptance, and architectural limitations remain |
| Sandbox direction | nsjail 3.6 retained as the preferred evaluated candidate; E-3 admission **not approved**; D-01 outstanding; the nine containment requirements are recorded separately in the [exit matrix §6](exit-matrix.md#containment) |
| Exit matrix | [Consolidated CA-MS-04 exit matrix](exit-matrix.md): seven features, P0–P12, every AT, carried CA-MS-03 obligations, and six criteria that need an explicit owner disposition before Tier 1 completion ([§7](exit-matrix.md#dispositions)) |
| Correction of an earlier statement | AT-23 was reported as "Pass on synthetic fixtures". Against the plan's expected result ("advisory job fails on the unreviewed Critical") it is **evaluation-only evidence, not met as specified** |
| Migrations, contracts, engine | Unchanged by this GO (`0001`–`0014`, contracts, rule profiles, engine, replay digests) |

**CI evidence.** Scratch run **48768271011** on `2574883`: 8 of 8 jobs succeeded, no skipped steps (TR-05 above; the other evaluations repeated with the same outcomes). Earlier the same GO: scratch run 48768089208 on `51be23a`, 8 of 8 (TR-05 without the manifest digest). The final head that contains this record has its own PR run and manual dispatch, reported on the pull request (a record cannot name the commit that contains it).

## <a id="owner-dispositions"></a>19. Final owner scope dispositions (GO 2026-12-13)

| Item | Record |
|---|---|
| Reviewed head | `ff7e3f83c5621bdbe06838818e7307c870e0c214` (main `b1c6d6454a2f25ac80ae023fc402d77a25a47980`). 79 files changed, 12,890 additions and 104 deletions, 44 development commits (as verified by the owner) |
| CI verified by the owner | Manual dispatch 48768863767: 9/9 passed. PR run 48768875806: 9/9 passed. Scratch evaluation run 48768271011: 8/8 passed on code head `2574883`. No workflow step was skipped |
| Dispositions | All six recommendations of [exit matrix §7](exit-matrix.md#dispositions) were approved with explicit conditions. Each is recorded with its receiving gate and the verification required there ([owner dispositions §2](owner-dispositions.md#dispositions)): D1 AC-1/AT-23 to a scanner-admission and CI-enforcement GO, before CA-REL-0 acceptance; D2 AC-2/AT-25 to the first release-artifact gate (CA-FEAT-COM-004, D9); D3 AC-6 to formal security acceptance; D4 P11 to X-1; D5 D-01 a mandatory Tier 2 and Tier 3 blocker, with the prototype restricted to synthetic internal engineering; D6 data classification before the first non-synthetic acquisition |
| Retained deferrals | D-02, D-03, D-04, D-05 and CA-DEC-005, with their downstream gates ([owner dispositions §3](owner-dispositions.md#retained)) |
| Statuses | 1. Internal engineering completion: accepted in principle, not completed.<br>2. Formal security acceptance: outstanding.<br>3. Real infrastructure authorization: not authorized.<br>4. External deployment authorization: not authorized ([owner dispositions §1](owner-dispositions.md#statuses)) |
| Final matrix | [Exit matrix §9](exit-matrix.md#final) |
| Not done | No High or Critical residual risk accepted; S-03-01 to S-03-12 open; no specialist appointed; X-1 to X-6 not executed; no runtime dependency admitted; no real infrastructure; CA-MS-05 not started; no implementation expansion. This GO changes documentation only. Code, tests, migrations `0001`–`0014`, contracts, rule profiles, engine and workflows are unchanged |

## <a id="integration"></a>20. Controlled integration and Tier 1 completion (GO 2026-12-13)

| Field | Value |
|---|---|
| Authorization | Owner's "GO — CA-MS-04 controlled integration and Tier 1 engineering acceptance", 2026-12-13 |
| Integration | PR #59 integrated on 2026-12-13 (normal merge commit `0f877e6`, parents `b1c6d64` and `321d124`; tags `ca/pr-59-321d124` and `ca/main-before-integration-b1c6d64`; push run 49124447462: offline-checks, db-integration with 233 PostgreSQL tests and advisory-evidence passed; the six PR-only jobs were skipped on push and are not counted as passed); backup bundle `cloud-autopsy-before-pr59-integration-20261213-202512.bundle` |
| Frozen | Migrations 0012, 0013 and 0014 (SHA-256 `d64d45da…2d40`, `2131ad67…dc15`, `96b443c8…5037`) |
| Dispositions | The six owner dispositions D1 to D6 of 2026-12-13 ([owner dispositions](owner-dispositions.md)) |
| Statuses | 1. Internal engineering completion: **completed (Tier 1)**.<br>2. Formal security acceptance: outstanding.<br>3. Real infrastructure authorization: not authorized; D-01 is a mandatory blocker.<br>4. External deployment authorization: not authorized |
| Retained | AC-1/AT-23 before CA-REL-0 acceptance, AC-2, AC-6, P11, D-01, D-02 to D-05, data classification beyond `synthetic`, CA-DEC-005, S-03-01 to S-03-12. No High or Critical risk accepted |
| Recorded | 2026-12-14, in the CA-MS-05 documentation update ([CA-MS-05 record](../ca-ms-05/README.md)) |
