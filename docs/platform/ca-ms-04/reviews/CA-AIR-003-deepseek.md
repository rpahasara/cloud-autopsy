# CA-AIR-003: DeepSeek AI-assisted adversarial review of CA-MS-04, record and reconciliation

**Status: RECORDED; EACH FINDING REPRODUCED OR DISPROVED BY A TEST; CORRECTIONS ON THE DRAFT BRANCH; NOT A SPECIALIST REVIEW.** This records an **AI-assisted review** produced with DeepSeek, an AI system. DeepSeek is not a human specialist, not an independent reviewer and not an approval authority (F-2 Amendment A). Its findings are claims to test. The reconciliation was prepared by Claude, another AI system; agreement between two AI systems is not verification. No finding is reported as resolved by this record; each disposition below is proposed for owner review.


**Owner disposition (2026-12-11).** The owner accepted this reconciliation's direction for final internal engineering review (GO "CA-MS-04 final Syft evaluation and acceptance preparation", section C). AT-28 is recorded as performed. That is not independent security acceptance, and it does not mean every architectural limitation is resolved.
## <a id="record"></a>1. Review record

| Field | Value |
|---|---|
| Record ID | CA-AIR-003 |
| Reviewer | DeepSeek (AI system). **AI-assisted; no reviewer of record** |
| Commissioned by | The product owner |
| Reviewed commit | `31b55ad8f39c52dc96af77675db66928a20e842d`, an **earlier commit** than the head the owner submitted with this report (`62595f6`). The corrections of CA-AIR-002 (CA4-GPT-001 to -006) were made after `31b55ad`, so each finding is reconciled both at `31b55ad` and at the current head |
| Tests | **DeepSeek executed no tests** (its own statement: tests were read, not executed) |
| Received | 2026-12-11, with the owner's GO "CA-MS-04 restricted licence exception and DeepSeek follow-up" |
| Original source | [`source/CA-AIR-003-deepseek-original.txt`](source/CA-AIR-003-deepseek-original.txt), stored byte for byte (CRLF line endings kept, `-text` in [`.gitattributes`](source/.gitattributes)) |
| Size and SHA-256 | 21,473 bytes; `83c840606b19eccb867cc92f2f37d9c315002abdf1147973aaaf223a951c4f04` (listed in [`source/SHA256SUMS`](source/SHA256SUMS); verified before staging, after staging and after commit `08c23e9`) |
| Reconciliation prepared by | Claude (AI system), 2026-12-11 |
| Reconciliation status | Proposed for owner review |

### 1.1 Files DeepSeek declared inaccessible

DeepSeek states that it could not read, at `31b55ad`: `.github/workflows/spike-ci.yml`; `.github/workflows/incident-eval.yml`; the full contents of `tests/integration/test_ca_ms04_db.py`, `tests/app/test_ca_ms04_p1_p2_p5.py`, `tests/app/test_ca_ms04_p6.py` and `tests/integration/test_ca_ms04_audit_lifecycle_db.py` (it read only `tests/app/test_ca_ms04_p3_p4.py`); `docs/platform/ca-ms-04/threat-model.md`; and the implementation record beyond line 288. Its findings on CI and test coverage are therefore incomplete by its own account. These declarations are preserved here unchanged.

### 1.2 Limitations of this reconciliation

1. Each test was written by Claude from the finding as stated. A test that passes before a correction disproves only the failure mode it exercises, not every reading of the finding.
2. Several line numbers cited by DeepSeek do not match `31b55ad` (for example `tls_settings` is at `roles.py` line 148 there, not 98 to 104). The findings are reconciled by their substance, not their citations.
3. The containment work is a prototype. **It is not a verified security sandbox**, and no finding below makes it one. Denying individual system calls closes the specific paths tested; it does not prove the sandbox secure.

## <a id="method"></a>2. Method: before and after

1. Commit `713e5c9` added the reproduction tests only (and the probe code they drive), with no product correction, and was pushed. Its CI run is the **before** evidence: run **48752928203** (`offline-checks` job 149872976830 failed with 8 failures, all of them the new tests; `db-integration` job 149872976783 passed, 232 tests, none skipped).
2. Commits `fe99a6d` and `bcdc8a5` apply the corrections. Their CI runs are the **after** evidence ([§5](#after)).
3. A test that fails before is a **reproduced defect (RD)**. A test that passes before is **disproved for that failure mode (DIS)** and kept as a permanent regression. A finding that was valid at `31b55ad` but already corrected before this GO is **corrected earlier (CE)**, with the correcting commit named. No finding is reported as reproduced without a failing test.

## <a id="matrix"></a>3. The eight findings

DeepSeek's identifiers and severities are kept as it gave them; the reconciled severity is this record's proposal. "At `31b55ad`" is read from that commit's source; "before" is run 48752928203 on `713e5c9`.

| ID | DeepSeek severity and status | Reconciled severity | At `31b55ad` | At the current head, before correction | Disposition (proposed) | Correction and regression coverage |
|---|---|---|---|---|---|---|
| ISO-01 | High, "confirmed" | **Medium** before correction: code execution inside the confinement, not an escape; **Low** residual | Valid: `memfd_create` and `execveat` were not denied | **RD.** Code written to an anonymous memory file executed under full isolation, by descriptor (`fexecve`, i.e. `execveat`) and through `/proc/self/fd`. The executed image's own `socket` call was **refused**: it ran under the inherited seccomp filter, Landlock domain, `no_new_privs` and rlimits. Attribution: with `nnp`, Landlock and rlimits only, the memory file executes (Landlock mediates paths, not anonymous files) | **Reproduced and corrected.** This is arbitrary native code execution *inside* the already untrusted adapter process, which could already run any system call through `ctypes`; it is **not a containment escape**. What it bypassed is the prototype's rule that only approved files execute | `fe99a6d`: seccomp denies `memfd_create`, `memfd_secret` and `execveat` on x86_64 and aarch64; the launcher's own `execve` stays allowed. Tests: `test_air003_iso01_code_written_to_anonymous_memory_cannot_be_executed` (with an unisolated positive control that must execute, both exec paths), `test_air003_iso01_attribution` (seccomp with `nnp` refuses at `memfd_create`), `SeccompProgramTests` (every listed call compared) |
| ISO-02 | Medium, "confirmed" | **Medium** at `31b55ad`; **Low** residual after CA4-GPT-002 (the shared-identity limitation stays with ARCH-02) | Valid: `kill`, `tgkill` and `tkill` were not denied | **DIS** (corrected earlier). `test_air003_iso02_the_launching_worker_cannot_be_signalled`: the positive control signals the parent; the isolated adapter gets EPERM | **CE by CA4-GPT-002** (`5f5021e`): `tkill` and the pidfd calls are denied and `kill`, `tgkill` and the signal-queue calls are allowed only towards the adapter's own pid. Not duplicated | Existing CA4-GPT-002 tests (same-uid target with a positive control) plus the new parent probe. **Kept limitations**: no dedicated adapter identity (the adapter keeps the worker's uid) and no aggregate cgroup limit in the first-party prototype ([tool evaluation record §3](../tool-evaluation-record.md#tr02)) |
| ISO-03 | Medium, "unverified hypothesis" | **Low** (defence in depth); corrected | Valid as a latent path: `execveat` not denied | The `fd` case of the ISO-01 test runs `execveat(fd, "", AT_EMPTY_PATH)` on a memory file: **RD** through ISO-01. No inherited descriptor exists to execute (`close_fds`), so the inherited-descriptor scenario itself stays a hypothesis | **Corrected with ISO-01** (defence in depth, as suggested) | `fe99a6d` (`execveat` denied); same tests |
| TLS-02 | Medium, "confirmed" | **Incorrect as stated** (no severity); the related development-mode default **Low**, corrected | **Incorrect as stated**: at `31b55ad`, `tls.verified_context` already raised on a missing CA file and secure mode called it before any connection; `tls_settings` never returned `(None, minimum)` | **DIS.** `test_air003_tls02_secure_mode_without_a_trusted_ca_fails_before_any_connection`: unset or empty `CA_PG_SSL_ROOT_CERT` gives a configuration error and the database adapter is never called. **RD for a related gap**: development mode (no TLS) was selected by default for any host, so a remote database configured without `CA_SECURITY_MODE` silently ran without TLS | **Premise disproved; the related default-selection gap corrected.** The owner asked that no production or external configuration silently select development mode | `fe99a6d`: development mode, default or explicit, refuses any database host that is not loopback, `localhost` or a Unix-socket path (`development_mode_remote_refused`); historical loopback use is unchanged (`test_air003_tls02_development_mode_keeps_loopback_and_local_sockets`). Existing TLS integration tests (AT-08, AT-08b) unchanged |
| AUDIT-02 | Medium, "confirmed" | **Medium** at `31b55ad`; **Low** residual (false claims within a role's own event types) | Valid: `ca_audit.append` was granted to five roles with no per-event policy, so any of them could append any event, including database-generated ones | **DIS** (corrected earlier). New tests: no ordinary role can forge any database-generated event (42501) or write records directly; a role cannot claim another operational role's assertion (worker as relay, relay as worker, app as worker, worker as migration controller, relay as administrator: all 42501); the actor is the database session role, cannot be supplied in details (22023), and no role can `SET ROLE` to another | **CE by CA4-GPT-003** (`e390adc`, migration `0013` provisional correction): a per-event policy names the roles that may assert each event and its closed detail schema; database-generated events cannot be asserted. DeepSeek's remedy (revoke `append` from worker and relay) was not taken, because each keeps one legitimate assertion (`adapter.isolation_refused`, `relay.reconciled`) | `tests/integration/test_ca_air003_db.py` `AuditAssertionTests`; CA4-GPT-003 tests. **Kept**: an application assertion records what a role *claims*, with `origin = application_assertion`; it is not an established fact, and a compromised role can still make false claims within its own event types |
| MIGRATION-01 | Low, "confirmed" | **Low**, unchanged | The window described is real: between `NOLOGIN` and `REVOKE` an open session can `SET ROLE ca_owner`; closure then terminates it | **DIS for survival.** A session already acting as `ca_owner` is terminated by closure; a `SET ROLE` issued between `NOLOGIN` and `REVOKE` succeeds and its session is terminated; one issued after `REVOKE` is refused (42501); owner authority cannot create roles, memberships or logins; no owner-capable session remains after a successful closure | **Window confirmed as described; no surviving authority.** Reversing `NOLOGIN` and `REVOKE` would not end a session that already holds owner authority, so the correction defines and verifies the end state instead | `fe99a6d`: closure is verified only when nothing else can act as `ca_owner` (`owner_exposure`: no owner-capable backend, no other member, `ca_owner` cannot log in), and the **linearization point** is documented in `migration_window.py`. New test: a role that gains owner membership during the window makes closure critical, not closed. **Kept limitations**: actions taken with owner authority before the linearization point persist (closure ends authority, not its effects); the ordering between authentication and `pg_stat_activity` is relied on, not locked |
| OBS-02 | Medium, "confirmed" | **Medium**, reproduced; **Low** residual | Valid: `consumer_error` and `configuration_error` carried bounded free text | **RD.** Four low-entropy synthetic secrets (`hunter2-synthetic`, `letmein`, `summer2026`, `Password1`) reached the log through `reason`; three high-entropy ones were redacted. The schema test found two free-text fields | **Reproduced and corrected** | `fe99a6d`, `bcdc8a5`: every reason is a closed, event-specific vocabulary (`CONFIGURATION_REASONS`, `CONSUMER_REASONS`, `SHUTDOWN_REASONS`) filled from fixed error codes (`ConfigError.code`, `ConsumerError.code`, `RuntimeConfigError.code`); no message is logged. Redaction stays as defence in depth. Tests: low- and high-entropy leakage, no free-text kind remains, every code raised is in the vocabulary, an end-to-end refusal logs its code and not its message, and canaries in **every** field of every event (the former `text` exemption is gone). Historical refusal tests now compare the exact code instead of a message substring, each as specific as before |
| SUPPLY-01 | Deferred, "confirmed" | **Medium** (SC-01, DR) for release provenance; unchanged | Valid as stated: provenance was unsigned and verification checked digests only | Unchanged by this GO's code until Cosign ran | **Partially addressed; release provenance still deferred.** The OpenSSL Ed25519 policy evaluation (CA-AIR-002) remains separate evidence. Cosign 3.1.6 was executed offline under the B-12 exception: [implementation record §12 (AT-25)](../implementation-record.md#at) and [tool evaluation record §5](../tool-evaluation-record.md#signing) | `tools/tool_eval/run_tools.py sign`: the signed statement is the provenance record, which binds artifact and SBOM digests; the trusted signer is supplied independently (the fingerprint recorded at key generation selects the verification key, never the bundle); alteration of artifact, SBOM or record, a wrong signer, an invalid signature and a missing signature are each refused. Unsigned development artifacts, signed synthetic evaluation artifacts and production-release provenance stay distinct; no release is signed and nothing is published |

## <a id="air001"></a>4. DeepSeek's reassessment of the 25 CA-AIR-001 findings

DeepSeek reassessed all 25 at `31b55ad`. Its classification is shown unchanged next to the implementation record's ([§5](../implementation-record.md#findings)) and this reconciliation's reading at the current head. Where DeepSeek's downgrade rested on one of its new findings, the reconciliation follows that finding's disposition above.

| ID | DeepSeek at `31b55ad` | Implementation record | Reconciliation at the current head |
|---|---|---|---|
| ARCH-01 | Partially resolved (AL) | AL | Agree: architectural limitation |
| ARCH-02 | Partially resolved (MIT) | MIT (partial) | Agree **partial**: ISO-01 corrected, ISO-02 corrected earlier; still no dedicated adapter identity, not a verified sandbox |
| RLS-01 | Unresolved (AL) | AL, not accepted (B-06) | Agree |
| RLS-02 | Resolved (MIT) | MIT | Agree |
| ROLE-01 | Incorrect (INC) | INC | Agree |
| ROLE-02 | Partially resolved (MIT) | MIT | MIT with the MIGRATION-01 limitation recorded: authority ends at the linearization point; effects of its use persist |
| PROC-01 | Resolved (MIT) | MIT | Agree |
| PROC-02 | Resolved (MIT), aggregate disk unbounded | MIT, disk bounded per file only | MIT. Since CA4-GPT-002 the runtime also bounds the working directory's total by **polling**, which is a budget, **not a filesystem quota**; nsjail's size-limited tmpfs is a real capacity bound ([tool evaluation record §3](../tool-evaluation-record.md#tr02)) |
| NET-01 | Resolved (MIT) | MIT | Agree |
| CRED-01 | Resolved (MIT) | MIT | Agree |
| CRED-02 | Resolved (Fixed) | Fixed | Agree |
| VAL-01 | Incorrect (INC) | INC | Agree |
| VAL-02 | Deferred (FO) | FO | Agree |
| ID-01 | Resolved (MIT) | MIT | Agree |
| ID-02 | Resolved (MIT) | MIT | Agree |
| QUEUE-01 | Resolved (Fixed) | Fixed | Agree |
| QUEUE-02 | Partially resolved (MIT) | MIT, needs consumer ledgers | Agree: partial |
| LOG-01 | Partially resolved (MIT), OBS-02 | MIT | MIT, with OBS-02 corrected (closed vocabularies; no free-text field) |
| LOG-02 | Unresolved (AL) | AL | Agree |
| SC-01 | Deferred (DR), SUPPLY-01 | DR | DR for release provenance; signature policy evaluated with OpenSSL and with Cosign offline on a synthetic artifact (SUPPLY-01) |
| SC-02 | Resolved (MIT) | MIT | Agree |
| CI-01 | Deferred (DR); workflows not read | DR | Agree: DR. DeepSeek could not read the workflows, so its assessment does not cover them |
| TLS-01 | Partially resolved (Fixed), because of TLS-02 | Fixed | **Fixed**: TLS-02's premise is disproved. The related development-mode default is corrected |
| AUDIT-01 | Partially resolved (MIT), because of AUDIT-02 | MIT, no external checkpoint | MIT: AUDIT-02 was corrected earlier by CA4-GPT-003; no external trusted checkpoint |
| CLOUD-01 | Deferred (FO) | FO | Agree |

## <a id="after"></a>5. After-correction evidence

Code head `bcdc8a5` (corrections `fe99a6d`, runner and refusal-code corrections `bcdc8a5`):

| Evidence | Result |
|---|---|
| PR run **48762210786** | 9 of 9 jobs succeeded, no workflow step skipped |
| `offline-checks` job 149904740443 | Every suite passed. All new CA-AIR-003 tests passed. ISO-01 attribution printed: with `nnp`, Landlock and rlimits only, the memory file executed; with `nnp` and seccomp, refused at `memfd_create` (EPERM). Skipped tests, reported separately from steps: 1 in `prototype/tests` (Windows junction) and 7 in `tests/app` (two Windows junctions, the off-POSIX refusal, the unsupported-platform refusal on Windows, the database-driver mode, and two privileged OS-identity tests that run in the scratch `privileged-identity` job instead) |
| `db-integration` job 149904740460 | 233 tests, **none skipped**, all passed, including the nine tests of `test_ca_air003_db` (four AUDIT-02, five MIGRATION-01) and the corrected single-writer refusal code |
| Scratch run **48762255456** | 8 of 8 jobs succeeded: the TR-02 comparison shows the first-party prototype refusing the memory-file execution at `memfd_create` and the parent signal with EPERM ([tool evaluation §6.8](../tool-evaluation-record.md#b12-tr02)); AT-25 Cosign cases as in SUPPLY-01 |

Regression in between, recorded: PR run 48759303718 on `fe99a6d` failed one historical DB test (`test_5_relay_killed_after_delivery_before_acknowledgement`): the single-writer refusal logged the generic `consumer_file_invalid` instead of a code as specific as the message it replaced. `bcdc8a5` passes the consumer's own code (`consumer_in_use`) through; the test was not weakened.

## <a id="kept"></a>6. Restrictions kept

High and Critical risks are not accepted by this record or by any AI system; the restrictions of F-2 Amendment A on accepting them stand. Nothing here is a security acceptance, a specialist review or approval of an external deployment. DeepSeek's recommendation that these findings block external deployment is recorded and not overridden.
