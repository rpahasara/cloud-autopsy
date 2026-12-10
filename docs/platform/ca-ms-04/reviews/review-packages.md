# CA-MS-04 review packages for ChatGPT and DeepSeek (prepared, not sent, not performed)

- **Status:** Prepared for the owner to send. **No review has been requested, performed or received.** This file contains no review result, and none may be added except the text actually received, recorded under a new record ID (CA-AIR-002 and later) together with its source file and SHA-256, as CA-AIR-001 was.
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

## 5. Recording the results

When a reply arrives, the owner (or Claude on the owner's instruction) stores it unchanged under `reviews/source/`, records its SHA-256, and reconciles every finding in a new CA-AIR record. The classification uses the existing scheme (reproduced defect, architectural limitation, mitigated, deferred requirement, incorrect, unverified hypothesis, future obligation). A confirmed defect follows the P12 rule: reproduce it, add a permanent regression, apply the smallest fix, and show the test failing before and passing after.
