# CA-AIR-002: ChatGPT AI-assisted review of the CA-MS-04 head, record and reconciliation

**Status: RECORDED FROM THE OWNER'S GO; FINDINGS REPRODUCED OR DISPROVED; FIXES ON THE DRAFT BRANCH; NOT A SPECIALIST REVIEW.** This records an **AI-assisted review** produced with ChatGPT, an AI system, of the exact head the owner submitted. ChatGPT is not a human specialist, not an independent reviewer and not an approval authority (F-2). Nothing here is security acceptance.

## <a id="record"></a>1. Review record

| Field | Value |
|---|---|
| Record ID | CA-AIR-002 |
| Reviewer | ChatGPT (AI system). **AI-assisted; no reviewer of record** |
| Commissioned by | The product owner |
| Reviewed head | `31b55ad8f39c52dc96af77675db66928a20e842d` (draft PR [rpahasara/cloud-autopsy#59](https://github.com/rpahasara/cloud-autopsy/pull/59)), against main `b1c6d64` |
| Received | 2026-12-11, as findings CA4-GPT-001 to CA4-GPT-006 and the AT-10 observations, stated in the owner's GO "CA-MS-04 tool evaluation, security review and final hardening" (section D and E) |
| Original source | **No raw ChatGPT output was supplied**, so none is stored and no checksum is recorded. The findings below are taken from the owner's GO as transmitted; the GO's wording governs. If the owner supplies the raw output later, it is stored unchanged under `source/` with its SHA-256 and this record is checked against it |
| Reconciliation prepared by | Claude (AI system), 2026-12-11 |
| Reconciliation status | Proposed for owner review |

### 1.1 Limitations

1. Two AI systems are involved (ChatGPT found, Claude reconciled and fixed). Neither is independent; agreement between them is not verification.
2. Each test below was written by Claude from the finding as stated. A test that passes before the fix disproves only the specific failure it injects, not every reading of the finding.
3. The containment work is a prototype. **It is not a verified security sandbox.**

## <a id="method"></a>2. Method: before and after

1. Commit `dbb45fa` added the reproduction tests only, with no product change, and was pushed. Its CI run is the **before** evidence: run **48625077518** (`offline-checks` job 149433469669, `db-integration` job 149433470196).
2. Commits `68ba0c0` to `f1f5c1f` apply the fixes and add the fix-phase regressions. Their CI run is the **after** evidence ([§4](#after)).
3. A test that fails before is a **reproduced defect (RD)**. A test that passes before is recorded as **disproved for that failure mode (DIS)**, and is kept as a permanent regression. No finding is reported as reproduced without a failing test.

## <a id="matrix"></a>3. Finding matrix

Classes: **RD** reproduced defect, **DIS** disproved for the tested failure mode, **AL** architectural limitation, **DR** deferred requirement.

### CA4-GPT-001: migration-window failure handling

Source: `src/cloud_autopsy/db/migration_window.py` at `31b55ad` (`open_window` granted LOGIN, then membership; `migrate_in_window` closed in `finally` but the opening path had no rollback, and `close_window` stopped at its first failing statement).

| Fault injected | Before (`dbb45fa`) | Class | Fix | After |
|---|---|---|---|---|
| Membership GRANT fails after LOGIN (partial activation) | FAIL: window left `{login: true}` | RD | `open_window` closes on any failure | Pass |
| REVOKE fails once during closure | ERROR: fault propagated, window open | RD | `close_window` retries every step until verified or the deadline | Pass |
| Audit callback fails at opening | FAIL: window left open | RD | Close, then raise | Pass |
| Audit callback fails after apply | Pass | DIS | — | Pass |
| Audit callback fails at closing | Pass | DIS | Raised after a verified close | Pass |
| Migrator connection cannot be created | Pass | DIS | — | Pass |
| Migration execution fails | Pass | DIS | — | Pass |
| Migrator connection close fails | FAIL: window left open | RD | Close failure recorded (`migrator_close_failed`), window still closed | Pass |
| Closure cannot be verified (persistent fault) | Not testable before (no state existed) | RD by inspection of the missing state; new test | Role marked critical (`COMMENT ON ROLE`), `MigrationWindowCritical` raised; `open_window` and `migrate_in_window` refuse until `recover()` | Pass |
| Concurrent request | Not testable before | New control | Session advisory lock 7238471000015; second controller gets `MigrationWindowBusy` | Pass |
| Controller crash with the window open and a live migrator session | Not testable before | New control | Next `migrate_in_window` closes the window as an audited recovery and terminates the session | Pass |

### CA4-GPT-002: adapter containment

Source: `src/cloud_autopsy/worker/isolation.py` and `runtime.py` at `31b55ad`.

| Concern | Before | Class | Fix | After |
|---|---|---|---|---|
| Same-uid interference: signal another process of the worker's uid | FAIL: `allowed` | RD | seccomp allows `kill`, `tgkill`, `rt_sigqueueinfo`, `rt_tgsigqueueinfo` only to the adapter's own pid; `tkill` and the pidfd calls denied; Landlock ABI ≥ 6 signal scoping | Pass (`denied:EPERM`) |
| Same-uid interference: ptrace of a target that admits any tracer | Pass | DIS | — | Pass (and now attributed, see AT-10) |
| Executing a file the adapter wrote in its working directory | FAIL: executed | RD | Landlock execute right only on the interpreter file and the ELF loader | Pass (`denied:EACCES`) |
| Aggregate working-directory capacity (6 × 4 MiB against 8 MiB) | FAIL: `exited` | RD | Runtime budget (`workdir_bytes`, `workdir_files`) checked every 0.1 s; status `workdir_limit` (FINAL) | Pass |
| Aggregate threads | FAIL as written: the thread probe died with `RuntimeError`, giving no report | Test defect, not a product defect | Probe reports the refusal | Pass: threads are bounded by `RLIMIT_AS`; the count is printed |
| Dedicated identity | Not implemented | AL (D-01) | Not done under Tier 1: a separate uid needs a privileged supervisor so that the worker can still signal and remove the adapter. Compared with nsjail in TR-02 | — |
| Writable or broad execution paths | Execute was granted on read-only trees (`/usr`, the interpreter prefix) | RD by inspection, covered by the written-file test | Execute narrowed to two files | Pass |

The working-directory budget is a polling check: an adapter can exceed it for up to one interval before it is stopped. It is not a filesystem quota (D-01).

### CA4-GPT-003: audit event authorization

Source: `0013_platform_audit.sql` at `31b55ad`: `ca_audit.append` accepted any event name in its list from any granted role, and any JSON object as details.

| Test | Before | Class | Fix (provisional `0013`, `0014`) | After |
|---|---|---|---|---|
| A role asserts a database-generated event (`job.state_changed`, `lifecycle.purged`, `audit.purged`) | FAIL: accepted | RD | `ca_audit.event_policy`: database events are written only by internal triggers and functions through `write_record`, granted to no role | Pass (`42501`) |
| A role asserts an event outside its responsibility (relay asserts `security_config.changed`) | FAIL: accepted | RD | Per-event role list checked against `session_user` | Pass (`42501`) |
| Undeclared, sensitive, free-text or out-of-enum details | FAIL: accepted (4 cases) | RD | Per-event detail schema (`int`, `bool`, bounded identifier, enum, bounded identifier array) | Pass (`22023`) |
| Origin recorded | ERROR: column absent | RD | `origin` column (`database` or `application_assertion`), included in the record digest | Pass |

Hash-chain integrity shows only that records were not changed after writing. **It is not proof that an application assertion is true**; the `origin` column says which records the database itself generated.

### CA4-GPT-004: audit snapshot consistency

| Test | Before | Class | Fix | After |
|---|---|---|---|---|
| A purge commits between reading records and reading the boundary | FAIL: `tampered` | RD | `verify` reads records and boundary in one `REPEATABLE READ` read-only snapshot | Pass (`intact`) |
| Concurrent append, purge and verify (61 verifications) | FAIL: `tampered` reported | RD | Same | Pass (only `intact`) |
| Trusted checkpoint older than the retention boundary | FAIL: `rewritten` | RD | Reported `checkpoint_unverifiable` (`trusted_checkpoint_precedes_retention_boundary`), never `intact` | Pass |
| Trusted checkpoint exactly at the boundary | FAIL: `rewritten` | RD | Compared with the boundary hash | Pass; a wrong hash is `rewritten` |

Trusted checkpoints are still held by the caller; an external checkpoint store is deferred (D-02).

### CA4-GPT-005: purged-run availability

| Test | Before | Class | Fix | After |
|---|---|---|---|---|
| A purged run whose payload is kept because another run shares it | FAIL: run still loaded | RD | `read_sealed_run` checks the tombstone state first; `purged` raises `EvidencePurgedByPolicy` whatever the payload state | Pass |
| A purged run with no evidence records | FAIL: run still loaded | RD | Same | Pass |
| Corruption of a run that was not purged | Pass | DIS | Missing bytes on an unpurged run stay `EvidenceCorrupt` | Pass |

On databases below `0014` (historical upgrade replays) the tombstone check is skipped, so earlier behaviour is unchanged there.

### CA4-GPT-006: runtime credential isolation

| Test | Before | Class | Fix | After |
|---|---|---|---|---|
| Secure mode with per-role directories under one OS identity | FAIL: started | RD | `_secure_password` refuses when another login role's credential is readable by the process, and refuses euid 0 | Pass (message names no path) |
| Distinct OS identities per role (disposable users; worker reads its own credential, not the relay's or migrator's) | Skipped offline (needs root) | — | Runs in the scratch workflow's `privileged-identity` job | See [§4](#after) |
| `bootstrap.per_role_dirs` without a separate migration directory | Accepted | RD by inspection | Raises `ValueError` (no callers relied on it) | — |

Directory separation under one uid is **not** credential isolation; only distinct OS identities are, and secure mode now refuses to start without them.

### AT-10 observations

| Requirement | Before | Fix | After |
|---|---|---|---|
| The setuid test must measure whether privilege increases | Checked only that a setuid bit could be set | Runs `sudo -n id -u` unisolated (must print `0`, else the test is skipped as not verified), under `rlimits` only (still `0`: the rlimits are not what refuses), and under `nnp` (not `0`) and full isolation (`denied:EACCES`) | See [§4](#after) |
| Positive controls show the tested mechanism caused each refusal | ptrace control was refused by Yama on the runner | Target process admits any tracer (`PR_SET_PTRACER_ANY`); evaluation-only mechanism subsets attribute each refusal: `nnp` alone refuses nothing; `nnp+seccomp` refuses ptrace and signal; `nnp+landlock` refuses ptrace and `/proc/<pid>/environ` (and signal at ABI ≥ 6) | See [§4](#after) |
| No uncontrolled resource exhaustion | — | Every probe is bounded (fixed counts and sizes, time limits) | — |

## <a id="after"></a>4. After-fix evidence

**After:** pull-request run **48711440072** on `86d6a44`, all 9 jobs succeeded.

- `db-integration` (job 149735462563): 224 PostgreSQL tests passed, none skipped. That includes the 23 CA-AIR-002 database tests.
- `offline-checks` (job 149735462622): every containment and AT-10 test ran and passed. The skips are Windows-only cases, the off-POSIX credential refusal, one database-mode CLI case, and the two distinct-identity tests, which need root.
- The two distinct-identity tests ran and passed in the scratch workflow's `privileged-identity` job (run 48711745569, job 149736487640), using disposable OS users.

Two defects found during the fix phase were in my own code and tests, not in the findings:

- The thread probe died without a report. The probe now reports the refusal.
- A privileged-rewrite simulation called the old digest signature. That test now follows the corrected signature, and its assertions are unchanged.

**Observations printed by the tests (run 48711440072):**

| Test | Observation |
|---|---|
| AT-10 attribution | Target admits any tracer. `nnp` only: ptrace, signal and `/proc/<pid>/environ` all **allowed**. `nnp+seccomp`: ptrace and signal **EPERM**, environ allowed. `nnp+landlock` (ABI 8): ptrace and signal **EPERM**, environ **EACCES** |
| AT-10 setuid | Unisolated `sudo -n id -u` printed `0` (so the probe can measure elevation). With rlimits only it was still `0`; with `nnp` it did not elevate; full isolation refused the execution (EACCES) |
| CA4-GPT-002 threads | 6 of 200 threads under a 256 MiB address space (`denied:MemoryError`) |
| TR-02 probes | See the [tool evaluation record §3](../tool-evaluation-record.md#tr02) |
