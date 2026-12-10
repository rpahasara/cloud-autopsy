# CA-MS-04 proposed security architecture

**Status: PROPOSED; DESIGN ONLY; NOT IMPLEMENTED; NOT SECURITY-ACCEPTED; REVISED AFTER THE F-2 DISPOSITION (2026-12-10).** This is the design behind the [threat model](threat-model.md) and the [work packages](implementation-plan.md). Every element is a proposal for owner review, with AI-assisted preparation. Elements that need specialist acceptance are marked **[S]**.

## <a id="principles"></a>1. Principles

1. **Fail closed.** Missing configuration, missing certificates, an unverified identity or an unknown field means refusal, never a degraded mode.
2. **One privilege set per process.** Each process role has its own database login, its own credential file and nothing else.
3. **Controls are tests.** A control exists when a CI test fails without it.
4. **Mature mechanisms over home-grown ones for security boundaries.** A security mechanism is chosen on security properties, operational complexity and maintenance. Avoiding a dependency is not a reason to prefer first-party code. Every tool goes through the [requests](dependency-requests.md) and the [F-2 dependency categories](governance-amendment-f2.md#dependency-categories).
5. **Additive schema change.** Migrations `0001` to `0011` are frozen; corrections are new migrations.
6. **No over-claiming.** Asserted coverage, process separation and RLS keep their limitation labels until verified.

## <a id="components"></a>2. Components

### <a id="tenant-db"></a>2.1 Tenant authorization and database privileges (P1)

- **Tenant authority model** [S]: the decision record described in [CA-AIR-001 §5.2](reviews/CA-AIR-001-deepseek.md#c2). Alternative A is documented for CA-REL-0 and CA-REL-1, C is recommended for initial external deployments and B as the multi-tenant path, with the decision at CA-MS-18.
- **Migration `0012` (proposed, additive):** replace table-level `INSERT` on `ca_platform.job` for `ca_platform_app` with column-level `INSERT` on the enqueue columns (CA4-OBS-01). No other privilege change is proposed without a test that shows it is needed.
- **Credential separation:** bootstrap writes runtime-role passwords and the migrator password to separate directories; process roles refuse to start if a migrator credential is readable.
- **Migrator privilege window** (required control, owner disposition 2026-12-10): `ca_migrator` is `NOLOGIN` and without the `SET` option on `ca_owner` outside a window. Closing a window removes both, terminates every remaining `ca_migrator` session and verifies that none remain. `VALID UNTIL` is at most an extra limit, never the control ([CA-AIR-001 §5.15](reviews/CA-AIR-001-deepseek.md#c15)).
- **CA4-OBS-01:** reproduce on real PostgreSQL first (AT-04a), then correct in migration `0012` (AT-04b).
- **Pooling rules:** [CA-AIR-001 §5.3](reviews/CA-AIR-001-deepseek.md#c3).

### <a id="tls"></a>2.2 Verified PostgreSQL TLS (P2)

As specified in [CA-AIR-001 §5.12](reviews/CA-AIR-001-deepseek.md#c12): `ssl.create_default_context` with a configured CA, `CERT_REQUIRED`, hostname checking, TLS 1.2 minimum, passed as pg8000's `ssl_context`. In the new secure operating mode, **verified TLS is required for every connection, loopback included**, with no insecure fallback and `hostnossl` rejected on the server. The actual connection state is observed (`pg_stat_ssl`) before and after the change: the absence of explicit TLS configuration is not treated as demonstrated plaintext. Certificate lifecycle [S].

### <a id="sandbox"></a>2.3 Linux adapter sandbox and filesystem confinement (P3) [S]

The deferred CA-MS-03 scope: own OS identity per adapter, no inbound network, outbound allowlist, filesystem confinement and escape verification (ING-003). Layers, each tested on its own:

| Layer | Mechanism (standard library where possible) | Failure if unavailable |
|---|---|---|
| Identity | Dedicated unprivileged UID and GID per adapter (`subprocess` `user=`, `group=`, `extra_groups=[]`), started by a minimal launcher that holds only `CAP_SETUID` and `CAP_SETGID`, or by an unprivileged user namespace | Refuse to run the adapter |
| Namespaces | `os.unshare` (Linux, Python 3.12+) for user, mount, PID, IPC, UTS and network namespaces | Refuse |
| Filesystem | Read-only bind of the adapter code and interpreter, a private `tmpfs` working directory, nothing else; Landlock where the kernel supports it, as a second layer | Refuse when neither the mount namespace nor Landlock is available |
| Syscalls | Seccomp filter [S]: needs either a tool (bubblewrap or nsjail) or a reviewed first-party BPF program; see [requests](dependency-requests.md) | Documented gap until decided |
| No new privileges | `PR_SET_NO_NEW_PRIVS` before exec | Refuse |

**No mechanism is preferred in advance.** The table above lists the controls to obtain. The mechanism that provides them (a first-party launcher, bubblewrap, nsjail, gVisor or a hardened container) is selected by the comparison and prototype in [CA-AIR-001 §5.21](reviews/CA-AIR-001-deepseek.md#c21), on security properties, operational complexity and maintenance, and the selection goes to the security reviewer (CA-PAD-008).

### <a id="network"></a>2.4 Network isolation and resource limits (P4)

- **Network:** a fresh network namespace with only a downed loopback. Synthetic adapters need no network, so the CA-MS-04 policy is **no network at all**. The outbound allowlist for real providers (egress proxy, DNS policy) is designed here and implemented only under Tier 2 [S].
- **Limits:** `resource.setrlimit` for address space, CPU seconds, open files, process count and core size (core size 0), applied in the launcher before exec. cgroup v2 memory, CPU and PID limits are used when a delegated cgroup is available, and their absence is reported.
- **Ceilings:** record the rationale for the protocol ceilings (`max_resources` 10,000, output bytes, runtime) or mark them provisional (VAL-02). Aggregate quotas are deferred to CA-MS-18 or CA-MS-19.

### <a id="credentials"></a>2.5 Credential and sensitive-field protection (P5)

- Per-role credential files, never in the environment. Before reading one, the process verifies directory and file ownership, permissions, hard links and size, and opens without following symlinks (`O_NOFOLLOW` relative to a directory descriptor, then `fstat`), on POSIX, the supported platform ([CA-AIR-001 §5.19](reviews/CA-AIR-001-deepseek.md#c19)) (CRED-02).
- Real-socket descriptor test (CRED-01).
- Registry `0.2` with `drop` replacing `digest`; keyed digest only on an approved requirement and key lifecycle [S].
- Brokered short-lived credentials stay Tier 2 (CA-PAD-009) [S].

### <a id="logging"></a>2.6 Logging allowlists and privacy (P6)

- One registered schema per event (fields, types, value forms). Unknown events and fields are dropped and counted.
- Pattern redaction kept as a second layer.
- `tenant_ref` property documented; no keyed reference without a requirement.
- Log retention class proposed under CA-DEC-005 [S].

### <a id="audit"></a>2.7 Platform audit log (P7)

- New schema object via an additive migration: an `audit_event` table with `tenant_id` (or a platform scope), a sequence number, the time, the actor role, an event type from a closed list, an opaque subject reference, `prev_hash` and `hash` (SHA-256 over the canonical record and `prev_hash`).
- Writers have `INSERT` only. No role has `UPDATE`. Only the lifecycle path may delete ([§2.8](#lifecycle)).
- Recorded events: role logins refused by the identity check, migrator activation, migrations applied, tenant and binding creation, purge runs, relay reconciliation gaps, sandbox refusals.
- A verifier walks each chain from its latest checkpoint and reports `intact`, `purged_by_policy` or `tampered`.
- Delivery trust boundary (QUEUE-02): a consumer ledger and a read-only reconciler, both synthetic.

### <a id="lifecycle"></a>2.8 Retention, purge and tombstones (P8) [S]

- Retention classes and periods from CA-DEC-005 as **configuration**, with the proposed values 30 and 180 days marked unaccepted. No value is adopted by this design.
- `ca_lifecycle` gains grants only on a purge function (`SECURITY DEFINER`, fixed `search_path`), not on tables.
- Purge replaces payloads with a tombstone (identifier, digest, class, purge time, authorization reference), so replay of a purged run reports "unavailable", never "corrupt" (FND-012).
- Audit segments are purged only after a checkpoint record ([CA-AIR-001 §5.18](reviews/CA-AIR-001-deepseek.md#c18)).
- Applies to the existing `ca` store through new migrations; historical rows are never rewritten except by purge under policy. The historical-evidence tenancy decision stays at CA-MS-18.

### <a id="supply-chain"></a>2.9 Advisory scanning and dependency governance (P9) [S]

- Advisory scan of the inventoried Python packages and images in CI, failing on unreviewed Critical advisories (FND-005), after a tool is approved ([requests](dependency-requests.md)).
- Full-history secret scanning (R-09).
- CI hardening items from [CA-AIR-001 §5.11](reviews/CA-AIR-001-deepseek.md#c11), each as a separately approved workflow change.

### <a id="provenance"></a>2.10 Signed build artifacts, SBOMs and provenance (P10) [S]

- Build a source distribution and wheel reproducibly in CI. Generate the CycloneDX SBOM with the existing `supply_chain.py sbom`.
- Provenance and signature: either GitHub artifact attestations (needs `id-token: write` and `attestations: write` permissions, which the supply-chain check currently forbids, so it needs a policy and workflow change) or keyless Sigstore signing. Both are tool requests.
- Scope is **signed release artifacts** (SC-01). Signed Git commits are a separate control, for new commits only if adopted. No historical commit is rewritten, and existing tags and evidence are untouched.
- Verification instructions and a CI job that verifies the signature of the artifact it just built.

### <a id="disclosure"></a>2.11 Vulnerability disclosure policy (P11)

- `SECURITY.md` text: scope, how to report, response targets, safe harbour wording [S, legal for the safe harbour].
- The private reporting channel (G-1, R-07) is enabled only by a separate authorization of X-1. Until then the policy names no channel, and that is stated.

### <a id="adversarial"></a>2.12 Adversarial verification (P12)

See the [test plan](implementation-plan.md#test-plan).
