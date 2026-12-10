# CA-MS-04 proposed implementation plan (P0 to P12)

**Status: PROPOSED; NOT AUTHORIZED; REVISED AFTER THE F-2 DISPOSITION (2026-12-10).** No work package may start until (1) F-2, approved with amendments by the owner, is effective, which needs controlled integration and owner acceptance ([F-2](governance-amendment-f2.md)), and (2) a separate CA-MS-04 internal engineering GO is given. Under F-2 that GO needs no human specialist appointment. This page implements nothing.

## <a id="official"></a>1. Official CA-MS-04 scope

From [MASTER-ROADMAP](../../product/MASTER-ROADMAP.md#ca-ms-04):

| Field | Content |
|---|---|
| Features | CA-FEAT-FND-005, FND-006, FND-010, FND-012, FND-013, PSEC-001, PSEC-005 |
| Architecture decisions | CA-PAD-003, CA-PAD-009 |
| Acceptance criteria | AC-1 advisory scanning in CI; AC-2 signed build artifacts; AC-3 database TLS; AC-4 purge and tombstones for the existing store (CA-DEC-005 as dispositioned); AC-5 audit log module; AC-6 threat model with PTB boundaries reviewed |
| Verification | CI checks; CA-TEST-SEC-005, 007 and 008 extended |
| Outstanding risk | CA-PRISK-004 |
| Carried in | CA-MS-03 deferral of adapter OS identity, network isolation, filesystem confinement and escape verification (ING-003); S-03-01 to S-03-12 |

## <a id="packages"></a>2. Work packages

| WP | Title | Features | Requirements | Risks | Decisions | Acceptance | S-03 items | Findings | Needs a specialist for acceptance |
|---|---|---|---|---|---|---|---|---|---|
| P0 | Threat model and security architecture | PSEC-001 | CA-PRQ-PSEC-001, CA-SEC-012 | CA-PRISK-024, CA-PRISK-025 | CA-PAD-002, 008 | AC-6 (review part outstanding) | All, as inventory | All | Security reviewer (review of record) |
| P1 | Tenant authorization and database privilege hardening | FND-009 (hardening), FND-007 | CA-PRQ-ENT-001, CA-SEC-005 | CA-PRISK-025 | CA-PAD-004, 006, 013 | Migration `0012`; limitation and privilege tests | S-03-01, 02, 07, 09 | RLS-01, RLS-02, ROLE-01, ROLE-02, QUEUE-01, CA4-OBS-01 (high-priority verification target) | Security and database specialists for the tenant-authority decision |
| P2 | Verified PostgreSQL TLS | FND-010 | CA-PRQ-ENB-011 | CA-PRISK-004 (transport) | CA-PAD-004 | AC-3 | — | TLS-01 | Security reviewer (verification policy, certificates) |
| P3 | Linux adapter sandbox and filesystem confinement | ING-003 (deferred scope) | CA-PRQ-ACQ-001, CA-PRQ-PRN-003 | CA-PRISK-024, CA-PRISK-002 | CA-PAD-008 | Mechanism selected by comparison and prototype; escape tests fail; refusal without isolation | S-03-03, 12 | ARCH-02, PROC-01 (escape hatch), CRED-01 | Security reviewer (sandbox acceptance, CA-PAD-008) |
| P4 | Network isolation and resource limits | ING-003 (deferred scope) | CA-PRQ-ACQ-006 (design only) | CA-PRISK-024 | CA-PAD-008 | No-network test; limit tests | S-03-03 | NET-01, PROC-02, VAL-02 | Security reviewer |
| P5 | Credential and sensitive-field protection | URM-002 (registry `0.2`) | CA-PRQ-ACQ-002 (design), CA-PRQ-ACQ-003, CA-SEC-001 | CA-PRISK-024 | CA-PAD-009 | No credential or descriptor reaches the child; no unkeyed digest | S-03-08, 09, 12 | CRED-01, CRED-02, ID-02, CLOUD-01 (design only) | Security reviewer (CA-PAD-009) |
| P6 | Logging allowlists and privacy | FND-011 (hardening) | CA-SEC-005, CA-SEC-009 | CA-PRISK-025 | CA-PAD-017 | Every event schema-checked | S-03-06, 10, 11 | LOG-01, LOG-02 | Security reviewer; privacy specialist for log retention |
| P7 | Platform audit log | FND-013 | CA-PRQ-ENT-003, CA-SEC-008 | CA-PRISK-025 | CA-PAD-004 | AC-5; tamper test detects any edit | S-03-07 | AUDIT-01, QUEUE-02 | Security reviewer |
| P8 | Retention, purge and tombstones | FND-012 | CA-PRQ-ENT-005, CA-PRQ-RPT-009, CA-OBL-011, CA-SEC-007 | CA-PRISK-025 | CA-DEC-005, CA-PAD-005 | AC-4 | — | AUDIT-01 | Database and privacy specialist (CA-DEC-005); security reviewer |
| P9 | Advisory scanning and dependency governance | FND-005, FND-004 | CA-OBL-008, CA-SEC-011 | CA-PRISK-004 | CA-PAD-003; D3, D6, D7, D10; R-09 | AC-1 | — | SC-02, CI-01 | Security reviewer (D6, D10); licensing reviewer (each tool) |
| P10 | Signed build artifacts, SBOMs and provenance | FND-006 | CA-PRQ-ENT-008, CA-OBL-008 | CA-PRISK-004 | CA-PAD-003; D9 | AC-2 (release artifacts; not commit signing, no history rewrite) | — | SC-01, CI-01 | Security reviewer (D9); licensing reviewer (each tool) |
| P11 | Vulnerability disclosure policy | PSEC-005 | CA-PRQ-PSEC-003 | CA-PRISK-007 | — | Published channel and response targets | — | — | Legal counsel for safe-harbour wording; channel needs X-1 |
| P12 | Adversarial verification | All above | CA-SEC-012 | All above | — | Test plan below passes | All | All | Security reviewer (review of results) |

### <a id="order"></a>2.1 Proposed order

1. P0 first, because it fixes the threat IDs every other package cites.
2. P1 and P2: first reproduce CA4-OBS-01 on real PostgreSQL (AT-04a), then the additive migration `0012` (AT-04b); migration-credential separation and the privilege window; observe the actual connection's TLS state (AT-08b) before the secure mode.
3. P5 and P6: code-local hardening with no new tool.
4. P3 and P4: sandbox mechanism comparison and prototype first ([CA-AIR-001 §5.21](reviews/CA-AIR-001-deepseek.md#c21)), with no preference for a first-party launcher merely to avoid a dependency; then confinement, network isolation and limits.
5. P7 then P8: the audit log before purge, so that purge is audited.
6. P9 and P10: only after the tool requests are dispositioned; they need workflow changes.
7. P11: text only; the channel stays a separate action.
8. P12 runs throughout and closes the milestone.

### <a id="scope-limits"></a>2.2 What each package does not do

No package uses a real credential, contacts a provider, activates an AI route, admits a dependency without approval, changes a CI workflow or branch protection without a named approval, edits migrations `0001` to `0011`, or claims specialist acceptance.

## <a id="test-plan"></a>3. Security acceptance and adversarial test plan

"Owner-acceptable" means the owner may record engineering acceptance under F-2 Tier 1 once the test passes in CI. "Specialist" means security acceptance additionally needs the named specialist.

| Test ID | WP | Adversarial case | Expected result | Acceptance |
|---|---|---|---|---|
| AT-01 | P1 | As `ca_platform_app`, `SET LOCAL ca.tenant_id` to tenant B and read | Rows of B are visible: **documented limitation test** | Specialist (decision record) |
| AT-02 | P1 | Session-level `SET ca.tenant_id` anywhere in the source | Static check fails the build | Owner-acceptable |
| AT-03 | P1 | Start `tenant_transaction` on a connection with a leftover setting | Refused before any statement | Owner-acceptable |
| AT-04 | P1 | `ca_platform_app` inserts a job as `succeeded`, `leased` or with attempts above 0 | AT-04a (before the fix): the insert **succeeds** on real PostgreSQL, reproducing CA4-OBS-01. AT-04b (after migration `0012`): refused (SQLSTATE 42501) | Owner-acceptable |
| AT-05 | P1 | ROLE-01 regression cases 1 to 5 ([CA-AIR-001 §5.1](reviews/CA-AIR-001-deepseek.md#c1)) | All refused as specified | Owner-acceptable |
| AT-06 | P1 | A runtime role process given a readable migrator credential | Process refuses to start | Owner-acceptable |
| AT-07 | P1 | Log in as `ca_migrator` outside a window; `SET ROLE ca_owner` from a runtime role | Both refused | Owner-acceptable |
| AT-07b | P1 | A `ca_migrator` session opened during a window is still connected when the window closes | Session terminated; `pg_stat_activity` shows none; new login refused; closure audited | Owner-acceptable |
| AT-08 | P2 | Wrong CA; wrong hostname; expired certificate; server with TLS off; forced downgrade | Every connection refused; no plaintext fallback, loopback included | Specialist |
| AT-08b | P2 | Observe the actual connection: `pg_stat_ssl` for the role's own backend, before the change and in secure mode | Before: recorded as observed (no assumption). Secure mode: TLS on every connection | Owner-acceptable |
| AT-09 | P3 | Adapter reads the worker's home, the secret directory, `/proc/<worker>/environ` or another adapter's directory | Read fails | Specialist |
| AT-10 | P3 | Adapter writes outside its working directory; creates a setuid file; calls `ptrace` | Fails | Specialist |
| AT-11 | P3 | Sandbox prerequisites missing (no user namespaces, no launcher capability) | Adapter refused, typed failure, nothing runs | Owner-acceptable |
| AT-11b | P3 | Comparison and prototype of the candidate mechanisms on the CI runner | Selection recorded with security properties, operational complexity and maintenance | Specialist (CA-PAD-008) |
| AT-12 | P4 | Adapter opens TCP and UDP sockets, resolves DNS, connects to the database port | All fail | Specialist |
| AT-13 | P4 | Fork bomb; memory balloon; CPU spin; descriptor exhaustion | Contained by limits; job fails typed; worker unaffected | Owner-acceptable |
| AT-14 | P5 | Worker holds a live TLS database connection and has read its password file while running an adapter | No descriptor or secret in the child | Owner-acceptable |
| AT-15 | P5 | Registry `0.2` entry declares `digest` without an approved requirement | Registry load refused | Owner-acceptable |
| AT-16 | P6 | Event with an unregistered field holding a non-secret-looking value | Field dropped and counted | Owner-acceptable |
| AT-17 | P6 | Canary secrets in every input path (environment, adapter stderr, request headers, native objects) | No canary in any log line or metric (extends CA-TEST-SEC-005) | Owner-acceptable |
| AT-18 | P7 | Edit, delete or reorder one audit record directly as the table owner | Verifier reports `tampered` at that position | Owner-acceptable; specialist for the design |
| AT-19 | P7 | Relay marks an event published without delivering it | Reconciler reports the gap | Owner-acceptable |
| AT-20 | P8 | Purge an expired run, then replay it | Replay reports "unavailable", never "corrupt" | Specialist (CA-DEC-005) |
| AT-21 | P8 | Purge across an audit segment boundary | Chain verifies from the checkpoint as `purged_by_policy` | Specialist |
| AT-22 | P8 | `ca_lifecycle` attempts direct `DELETE` or `UPDATE` | Refused; only the purge function works | Owner-acceptable |
| AT-23 | P9 | Inject a known-vulnerable pinned version into a scratch inventory | Advisory job fails on the unreviewed Critical | Specialist (D6) |
| AT-24 | P9 | Plant a synthetic secret in an old commit on a scratch branch | History scan reports it | Owner-acceptable once the tool is approved |
| AT-25 | P10 | Alter one byte of a built artifact or its SBOM | Signature or provenance verification fails | Specialist (D9) |
| AT-26 | P12 | Fuzz the adapter-result parser and identity parser with malformed, oversized and boundary inputs | Typed rejection only; no crash, no partial acceptance | Owner-acceptable |
| AT-27 | P12 | Complete result with zero resources and full-scan coverage | Accepted and labelled `adapter_asserted` | Owner-acceptable |
| AT-29 | P5 | Credential file: symlinked file or directory, group- or world-readable, wrong owner, extra hard links, oversized | Each refused with the failing check named | Owner-acceptable |
| AT-31 | P3 | Start the worker role in the secure operating mode with `--allow-unsupported-platform` | Refused at start-up (PROC-01 secondary aspect) | Owner-acceptable |
| AT-30 | P1 | `fail()` with an unregistered error code, or a retry flag inconsistent with the code's class | Refused before any statement | Owner-acceptable |
| AT-28 | P12 | Multi-model adversarial review of each package's diff: ChatGPT (architecture and technical), DeepSeek (adversarial security), Claude (implementation and verification) | Every finding dispositioned in a review record with original and reconciled severity | Owner (record only; not verification) |

**Regression guard for every package:** contract profiles 1–5, rule profiles 1–4 and migrations 0001–0011 byte-identical; the six replay digests unchanged; all existing CI jobs green.

## <a id="exit"></a>4. Exit statuses (kept separate, [F-2 §3](governance-amendment-f2.md#statuses))

| Status | Meaning for CA-MS-04 | Who records it |
|---|---|---|
| Internal engineering completed | P0 to P12 implemented, tests pass in CI, findings dispositioned, owner engineering acceptance (F-2 Tier 1) | Owner |
| Security acceptance outstanding, or security-accepted | Specialist acceptances in [F-2 §6](governance-amendment-f2.md#kept) recorded or not | Security reviewer, database and privacy specialist, licensing reviewer; owner confirms |
| Real infrastructure integration authorized | Not applicable to CA-MS-04, which is synthetic-only. Each later Tier 2 GO needs CA-MS-04 security acceptance | Owner |
| External deployment authorized | Not applicable to CA-MS-04 | Owner, after the Tier 3 gates |

"Internal engineering completed" does not block later synthetic-only GOs, such as adapter development against mock APIs ([F-2 §4](governance-amendment-f2.md#future)).
