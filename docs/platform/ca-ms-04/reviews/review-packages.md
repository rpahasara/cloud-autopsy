# CA-MS-04 review packages for ChatGPT and DeepSeek (prepared, not sent, not performed)

- **Update (2026-12-11):** the owner obtained a ChatGPT AI-assisted review of head `31b55ad` and transmitted its findings in the GO of 2026-12-11. It is recorded and reconciled in [CA-AIR-002](CA-AIR-002-chatgpt.md). The **final DeepSeek package** is in [§6](#final); it has **not been sent**, and no DeepSeek response exists.
- **Status (original):** Prepared for the owner to send. **No review has been requested, performed or received.** This file contains no review result, and none may be added except the text actually received, recorded under a new record ID (CA-AIR-002 and later) together with its source file and SHA-256, as CA-AIR-001 was.
- **Nature of the reviews:** AI-assisted. Neither system is an approval authority or an independent reviewer (F-2). Their findings feed P0-style reconciliation only.
- **Prepared by:** Claude. Claude does not impersonate either reviewer and has not predicted their findings.
- **Subject:** branch `feat/ca-ms-04-security-foundation`, draft pull request [rpahasara/cloud-autopsy#59](https://github.com/rpahasara/cloud-autopsy/pull/59). Pin the exact head SHA when sending; [implementation record §1](../implementation-record.md#summary) gives it.

## 1. What to send (both reviewers)

Send the repository at the pinned head (the repository is public), or these files from it:

| Area | Files |
|---|---|
| Database privileges (P1) | `src/cloud_autopsy/db/migrations/0011_platform_tenancy_queue.sql` (context, frozen), `0012_job_insert_initial_state.sql`, `src/cloud_autopsy/db/migration_window.py`, `src/cloud_autopsy/db/tenancy.py`, `src/cloud_autopsy/db/queue.py`, `tests/integration/test_ca_ms04_db.py` |
| TLS (P2) | `src/cloud_autopsy/db/tls.py`, `src/cloud_autopsy/db/adapter.py`, `src/cloud_autopsy/app/roles.py`, `tests/integration/test_ca_ms04_tls_db.py` |
| Isolation and limits (P3, P4) | `src/cloud_autopsy/worker/isolation.py`, `src/cloud_autopsy/worker/runtime.py`, `src/cloud_autopsy/worker/adapters/synthetic_adapter.py`, `tests/app/test_ca_ms04_p3_p4.py`, `tests/integration/test_ca_ms04_descriptor_db.py` |
| Credentials (P5) | `src/cloud_autopsy/db/credentials.py`, `src/cloud_autopsy/db/bootstrap.py`, `tests/app/test_ca_ms04_p1_p2_p5.py` |
| Observability (P6) | `src/cloud_autopsy/core/observability.py`, `tests/app/test_ca_ms04_p6.py` |
| Audit (P7) | `src/cloud_autopsy/db/migrations/0013_platform_audit.sql`, `src/cloud_autopsy/db/audit.py`, `tests/integration/test_ca_ms04_audit_lifecycle_db.py` |
| Lifecycle (P8) | `src/cloud_autopsy/db/migrations/0014_lifecycle_purge_tombstones.sql`, `src/cloud_autopsy/db/lifecycle.py`, `src/cloud_autopsy/db/read.py` |
| Supply chain and provenance (P9, P10) | `tools/supply_chain/supply_chain.py`, `tools/supply_chain/evidence.py`, `tools/supply_chain/test_evidence.py`, `supply-chain/dependency-inventory.json` |
| Disclosure (P11) | `SECURITY.md`, `docs/platform/ca-ms-04/vulnerability-disclosure-process.md` |
| Claims to test | `docs/platform/ca-ms-04/implementation-record.md`, `threat-model.md`, `reviews/CA-AIR-001-deepseek.md` |

## 2. Instructions common to both

> You are reviewing an internal, synthetic-only engineering milestone (no production, no customer data, no real credentials). Review the files at commit `<head SHA>`. For every finding give: an ID, the file and line, the claim, a concrete reproduction or the reasoning that would reproduce it, the severity you assign and why, and whether it contradicts a claim in `implementation-record.md`. Separate confirmed defects from hypotheses. Do not assume that a control works because a document says so; check the code and the tests. Say explicitly when you could not inspect something.

## 3. Questions for ChatGPT (design and correctness focus)

1. `0012`: can `ca_platform_app` still create a job in a non-initial state by any path (column defaults, `INSERT ... SELECT`, `COPY`, the trigger's `search_path`, a later `UPDATE`)?
2. `migration_window.close_window`: is there a window in which a new `ca_migrator` session can start after `NOLOGIN` but before verification, and does the verification loop prove that privileges are gone?
3. `0013`: does `ca_audit.append` produce a contiguous chain under concurrent transactions, including ones that roll back? Is the digest canonical across sessions with different `TimeZone` or `DateStyle`?
4. `audit.verify`: name a tampering pattern by a non-owner role that is not detected. Is the stated limit (a privileged rewrite is detected only against a separately trusted checkpoint) accurate and complete?
5. `0014`: can a purge and a concurrent ingest of identical content leave a run that points at purged bytes? Does the shared/exclusive advisory lock with the row lock close this under READ COMMITTED and REPEATABLE READ?
6. `read.py`: can a damaged run be reported as `EvidencePurgedByPolicy`, or a purged one as corrupt?
7. `observability.allowlisted`: can any field reach a sink without passing both redaction and the allowlist?

## 4. Questions for DeepSeek (adversarial and systems focus; follow-up to CA-AIR-001)

1. `isolation.py` seccomp program: is the architecture and x32 handling correct on x86_64 and aarch64? Is any listed system call reachable through an alias (for example `socketcall`, `clone3`, `io_uring`), and does denying `clone` without `CLONE_THREAD` break anything it should not?
2. Landlock ruleset: which readable paths could still expose worker or database credentials (`/proc`, `/usr`, the interpreter prefix, inherited descriptors)? Is the ELF-loader execute rule narrow enough?
3. Resource limits: can an adapter exceed memory, CPU, descriptor or file-size bounds (for example through `mmap`, threads or `RLIMIT_AS` semantics)? Is aggregate disk use bounded?
4. The adapter keeps the worker's uid (no dedicated identity). With `PR_SET_DUMPABLE 0`, Yama and the seccomp filter, can it signal, trace or read the worker?
5. Re-examine your CA-AIR-001 findings against this implementation and say which you consider resolved, partially resolved or unresolved, with reasons.
6. `credentials.read_secret`: any remaining race between the directory check and the file open?

## <a id="recording"></a>5. Recording the results

When a reply arrives, the owner (or Claude on the owner's instruction) stores it unchanged under `reviews/source/`, records its SHA-256, and reconciles every finding in a new CA-AIR record. The classification uses the existing scheme (reproduced defect, architectural limitation, mitigated, deferred requirement, incorrect, unverified hypothesis, future obligation). A confirmed defect follows the P12 rule: reproduce it, add a permanent regression, apply the smallest fix, and show the test failing before and passing after.

## <a id="final"></a>6. Final pinned DeepSeek package (prepared 2026-12-11; not sent)

*Update (2026-12-11): the owner supplied a DeepSeek report. It reviewed `31b55ad`, not the head this package pins, and is archived and reconciled as [CA-AIR-003](CA-AIR-003-deepseek.md). Claude sent nothing.*

**For the owner to send. Claude has not sent it, has not predicted the response, and will not write one.** When the genuine report returns, it is stored unchanged under `source/`, with its SHA-256 and size recorded in a `SHA256SUMS` entry. It is then reconciled under a new record, **CA-AIR-003**, using the classification and P12 rules in [§5](#recording). AT-28 stays outstanding until then.

**Pin.** Send the head of draft PR [rpahasara/cloud-autopsy#59](https://github.com/rpahasara/cloud-autopsy/pull/59) as given in the [implementation record §15](../implementation-record.md#ci) (a record cannot name the commit that contains it). Before sending, confirm that the files below match these SHA-256 values (`git show <head>:<path> | sha256sum`). A mismatch means the package is out of date.

| File | SHA-256 (LF content as committed) |
|---|---|
| `src/cloud_autopsy/db/migrations/0012_job_insert_initial_state.sql` | `d64d45da501ea2755e38effa9adc9e1f169187ab84e2cf389086f8dfc8a32d40` |
| `src/cloud_autopsy/db/migrations/0013_platform_audit.sql` | `2131ad67a4f035765a00880e5db52df0a19f5b3897f79dea95ee68776e42dc15` |
| `src/cloud_autopsy/db/migrations/0014_lifecycle_purge_tombstones.sql` | `96b443c856deb84354c1b2bc06029b901a12ee43a8df6197122187f8fc095037` |
| `src/cloud_autopsy/db/migration_window.py` | `ca558cd71b1b8aa2c0f7314a3d83f7d05089819aa3185c7d699787fa2307a09b` |
| `src/cloud_autopsy/db/audit.py` | `8a759d8cf539e4111a0f805c0fccf4b20a279c3a06fe238106c085bcc24bb7aa` |
| `src/cloud_autopsy/db/read.py` | `88e298fff9c359f2d07d4cc9002691ea3a4ea198d64e4a7ddbf53b0bb553f7ad` |
| `src/cloud_autopsy/db/lifecycle.py` | `74caf77c7bceea68e215bfed1b4412f37ab6ef0be3569c2a0d1e705e1e95aa5c` |
| `src/cloud_autopsy/db/credentials.py` | `cafc01bfc02f419309f86a3d666b60efe8975bfea02a228fef413829464250f0` |
| `src/cloud_autopsy/db/bootstrap.py` | `228d63b9b259420bbe71bb235e5a2d7bf98b0ba5f6697ca244711ebb3963420e` |
| `src/cloud_autopsy/db/tls.py` | `3e5655280a6c473da66c0b12cf1c6a8faf9c3f0c9460c0cae2322100071b2fb9` |
| `src/cloud_autopsy/db/queue.py` | `878adeddb0425be9149f30ceacb7aeb8455636e4c91242a2722402861547fd6a` |
| `src/cloud_autopsy/app/roles.py` | `fbc5b84d1947c89c78d908197e8cef2905b3b58b4acc50445cf6150841e14523` |
| `src/cloud_autopsy/core/observability.py` | `554e11b29e62056baa7169450311f57d8dce751cfbbad98fae1d17d18833f041` |
| `src/cloud_autopsy/worker/isolation.py` | `268aa26844dfa9bc342bee71f819c4b49810946dbbf08a5a336a8bf0a7eb619b` |
| `src/cloud_autopsy/worker/runtime.py` | `eb6e7d675ec248ea7c373862b8a03c70a5f57a4e01c4c4b305d6f14e57409d48` |
| `src/cloud_autopsy/worker/adapters/synthetic_adapter.py` | `12d65766adbfc0ccd171e440cddc1fa76e20617419bfea213d20266d5db80223` |
| `tools/supply_chain/evidence.py` | `b40d2746ee1eb60efd48b49556faface91f434e4cb56a47042bf20da7c0bdd3f` |
| `tools/supply_chain/signing_eval.py` | `bd48c83ff0dfccd709b2453b96dad0bf3d12b02c75e5ffb224ae8b4de0173ec6` |
| `tools/tool_eval/evaluate.py` | `6ba136bfbf9ca545eb254d5efa01267827a2b92789e3a154af163062178a19c4` |
| `tools/tool_eval/sandbox_compare.py` | `add5a48d7d15989bc5e4e719584f26a65e40421e7d3c26fba9978668f0541cf8` |
| `.github/workflows/spike-ci.yml` | `df26d7f210a122b1bf523c628ccee3aff5ec3b4188bb452f642488df92e30580` |
| `.github/workflows/ca-ms-04-tool-evaluation.yml` | `f67f4f38945378ce6de36dadb3609a397f520e711bacada9688d90fd454c0e7e` |
| `tests/app/test_ca_ms04_p3_p4.py` | `41ee06aed95181b98a70fa102c03451913836c46f36c846210c52703eb7bdaca` |
| `tests/app/test_ca_ms04_gpt006_credentials.py` | `906f565278a2fdd38291930366a9f027e248e68f106523f8baaeb2bc8f3083cc` |
| `tests/integration/test_ca_ms04_gpt_findings_db.py` | `4bbe97518338029afe7aedc48b791369213034cb8503f65c6020c1bec053092a` |
| `tests/integration/test_ca_ms04_audit_lifecycle_db.py` | `ba13a31c6723b9ff6a904bebf2f3e6798c98d27a5e80cb88d770106e09c060f2` |
| `tests/integration/test_ca_ms04_db.py` | `356a7721980a04aaec21aacf044d39f54e986e640b197263b8adf6c16b21b1a7` |

Also send: [implementation record](../implementation-record.md), [tool evaluation record](../tool-evaluation-record.md), [CA-AIR-002](CA-AIR-002-chatgpt.md), [threat model](../threat-model.md), [CA-AIR-001](CA-AIR-001-deepseek.md).

**Instructions (send unchanged).**

> You are reviewing an internal, synthetic-only engineering milestone (no production, no customer data, no real credentials) at the pinned commit. This is a follow-up to your CA-AIR-001 review of `b71e41c`. For every finding give an ID, the file and line, the claim, a reproduction or the reasoning that would reproduce it, your severity and why, and whether it contradicts a claim in `implementation-record.md`, `tool-evaluation-record.md` or `CA-AIR-002-chatgpt.md`. Separate confirmed defects from hypotheses, and say what you could not inspect.
>
> 1. For each of your 25 CA-AIR-001 findings, state whether you consider it resolved, partially resolved or unresolved at this commit, with reasons.
> 2. `worker/isolation.py`: the self-only signal rule compares the target pid with the adapter's pid as seen at filter installation. Can a signal reach another process through a pid namespace, a thread id, process-group or negative pids, `pidfd` calls, or `io_uring`? Is the execute rule (interpreter file and ELF loader only) bypassable, for example through `memfd`, `/proc/self/fd` or an interpreter feature?
> 3. `worker/runtime.py`: is the polled working-directory budget bypassable within one interval, through hard links, sparse files, or files kept open and unlinked?
> 4. `db/migration_window.py`: in the critical-marker state (`COMMENT ON ROLE`), the advisory lock and crash recovery, is there a sequence that leaves `ca_migrator` able to log in without the marker being set, or that lets two controllers act at once?
> 5. `0013`: can any granted role write a record with `origin = 'database'`, bypass `event_policy` or the detail schema, or exhaust the chain lock? Is `session_user` the right identity check for a SECURITY DEFINER function here?
> 6. `db/audit.py` `verify`: is the single-snapshot read sufficient against a concurrent purge under the isolation level used? Is the `checkpoint_unverifiable` rule complete?
> 7. `db/read.py` and `0014`: can a purged run still be read, or an unpurged damaged run be reported as purged?
> 8. `app/roles.py` `_foreign_credential_readable`: does a check limited to the known role names miss a realistic layout? Is refusing root sufficient?
> 9. `tools/tool_eval/evaluate.py`: can a release artifact pass the integrity and licence gate while bundling a component the gate does not see?
> 10. `tools/supply_chain/signing_eval.py`: does signing the canonical JSON of the provenance record bind the artifact and SBOM sufficiently?
