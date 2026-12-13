# CA-MS-04 consolidated exit matrix (prepared for final controlled integration review)

**Update (2026-12-13): THE OWNER APPROVED THE SIX DISPOSITIONS OF [§7](#dispositions), WITH CONDITIONS ([owner dispositions](owner-dispositions.md)). THE CA-MS-04 TIER 1 ENGINEERING SCOPE IS ACCEPTED IN PRINCIPLE, SUBJECT TO FINAL CONTROLLED INTEGRATION AND POST-INTEGRATION VERIFICATION. CA-MS-04 IS NOT COMPLETED.** The final acceptance matrix is in [§9](#final). The original criteria below are kept as written.

**Status (2026-12-11, kept as written): PREPARED FOR OWNER REVIEW. NOT ACCEPTED. CA-MS-04 IS NOT INTERNALLY COMPLETED.** This matrix does not accept, waive or move any criterion. Where a criterion cannot be met within the authorized scope, it says so and proposes an owner disposition ([§7](#dispositions)). It was prepared with AI assistance (Claude). It is not an independent review.

The F-2 statuses stay separate ([F-2 §3](governance-amendment-f2.md#statuses)). The table below is the 2026-12-11 evidence view. The four authorization statuses as of 2026-12-13 are in [owner dispositions §1](owner-dispositions.md#statuses):

| Status | State |
|---|---|
| Implementation | P0–P12 implemented, except the items marked partial, deferred or blocked below |
| Internal verification | CI on draft PR #59 (AI-assisted, **not independent**) |
| Specialist acceptance | **None.** No security, database/privacy or licensing reviewer is appointed (B-03 to B-06). S-03-01 to S-03-12 remain **open** |
| Owner acceptance | **Not given** |

## <a id="legend"></a>1. Categories

Each criterion has exactly one category. "Evaluation-only" evidence comes from disposable E-1 runs under X-EVAL. It shows that a mechanism works on synthetic inputs. It admits nothing and is not a CI control.

| Code | Category |
|---|---|
| **IV** | Implemented and internally verified (CI on the branch; not specialist-accepted) |
| **EO** | Evaluation-only evidence |
| **PI** | Partially implemented |
| **DEF** | Explicitly deferred, by a recorded decision |
| **BLK** | Blocked pending admission or specialist acceptance |

A criterion whose acceptance column names a specialist can be **IV** for the engineering part. Its specialist acceptance is then listed in [§8](#gates) and is not repeated as BLK.

## <a id="features"></a>2. The seven official features

| Feature | Milestone criterion | Category | Evidence | What is missing |
|---|---|---|---|---|
| CA-FEAT-FND-005 Licence reviews and advisory scanning | AC-1 advisory scanning **in CI** | **BLK** (EO evidence) | Evidence classifier and the non-required fixture-policy job (IV). pip-audit and OSV-Scanner on synthetic fixtures (EO, AT-23) | No scanner is admitted as a CI dependency: the B-12 exception forbids new mandatory CI dependencies. No severity gate ("fails on the unreviewed Critical"). Licence reviews need the licensing reviewer (D6, B-05) |
| CA-FEAT-FND-006 Build provenance and artifact signing | AC-2 signed build artifacts | **BLK** (EO evidence) | Reproducible synthetic artifact with unsigned provenance and an SBOM digest (IV). Signature policy with OpenSSL (EO) and with Cosign offline (EO, AT-25). Image and source SBOMs with Syft (EO, TR-05) | No signing identity, key custody, OIDC or transparency-log decision (D9); Cosign is not admitted. Release artifacts do not exist yet |
| CA-FEAT-FND-010 Database TLS and data classification | AC-3 database TLS | **IV** | Verified TLS, no plaintext fallback, development mode local-only (AT-08, AT-08b, CA-AIR-003 TLS-02) | Specialist acceptance of the verification policy. Classification beyond `synthetic` is part of the feature but not of AC-3; it is **not started** (see [§7](#dispositions), item 6) |
| CA-FEAT-FND-012 Retention, purge and tombstones | AC-4 purge and tombstones for the existing store | **IV** | Migration `0014`; AT-20, AT-21, AT-22 | Retention values are provisional (CA-DEC-005 Proposed). Restore path D-03. Specialist acceptance |
| CA-FEAT-FND-013 Platform audit log | AC-5 audit log module | **IV** | Migration `0013`; AT-18, AT-19, AT-21; CA-AIR-003 AUDIT-02 tests | External trusted checkpoint D-02. Specialist acceptance of the design |
| CA-FEAT-PSEC-001 Threat model with PTB boundaries | AC-6 threat model **reviewed** | **BLK** | Threat model active for internal use (P0) | The review is a specialist review (B-03). AI reviews (CA-AIR-001/002/003) do not count |
| CA-FEAT-PSEC-005 Vulnerability disclosure policy | P11: published channel and response targets | **BLK** | Draft process ([process](vulnerability-disclosure-process.md)) | Channel needs X-1 (not authorized). Safe-harbour wording needs legal counsel |

## <a id="packages"></a>3. Work packages P0–P12

| WP | Package criterion | Category | Note |
|---|---|---|---|
| P0 | Threat model; all findings dispositioned | **IV** for the dispositions; review **BLK** | 25 + 8 DeepSeek findings, 6 ChatGPT findings and CA4-OBS-01 reconciled |
| P1 | `0012`; limitation and privilege tests | **IV** | AT-01 records the tenant-authority limitation, which needs a specialist decision (B-06) |
| P2 | AC-3 | **IV** | |
| P3 | Mechanism selected by comparison and prototype; escape tests fail; refusal without isolation | **PI** | Comparison done (AT-11b, EO for nsjail). Owner direction: nsjail 3.6 is the preferred candidate, **not admitted**. The prototype fails closed and passes its escape tests, but has no dedicated adapter identity (D-01, carried from CA-MS-03 ING-003) |
| P4 | No-network test; limit tests | **IV** for the prototype; aggregate limits **PI** | No parent cgroup and no filesystem quota (D-01) |
| P5 | No credential or descriptor reaches the child; no unkeyed digest | **IV** | AT-06, AT-14, AT-15, AT-29 |
| P6 | Every event schema-checked | **IV** | Closed vocabularies since CA-AIR-003 OBS-02 |
| P7 | AC-5; tamper detection | **IV** | |
| P8 | AC-4 | **IV** | |
| P9 | AC-1 | **BLK** (EO) | See FND-005 |
| P10 | AC-2 | **BLK** (EO) | See FND-006 |
| P11 | Published channel and response targets | **BLK** | See PSEC-005 |
| P12 | Test plan passes; adversarial reviews | **IV** for AT-26, AT-27; AT-28 **performed** (record) | Fuzzing is seeded and bounded |

## <a id="at"></a>4. Acceptance tests

"Pass" means the expected result of the [test plan](implementation-plan.md#test-plan) was observed in CI on the branch.

| Test | Expected result (plan) | Category | Result |
|---|---|---|---|
| AT-01 | Cross-tenant read possible: documented limitation | **IV** (limitation shown) | Specialist decision outstanding (B-06) |
| AT-02 | Session-level setting fails the build | **IV** | Pass |
| AT-03 | Leftover setting refused | **IV** | Pass |
| AT-04a / AT-04b | Defect reproduced, then refused after `0012` | **IV** | Pass |
| AT-05 | ROLE-01 cases refused | **IV** | Pass |
| AT-06 | Runtime role refuses a readable migrator credential | **IV** | Pass |
| AT-07 / AT-07b | Migrator refused outside a window; window closure terminates sessions | **IV** | Pass; closure verification extended by CA-AIR-003 MIGRATION-01 |
| AT-08 | Bad CA, hostname, expiry, TLS off, downgrade refused | **IV** | Pass (7 cases); specialist acceptance outstanding |
| AT-08b | TLS state observed | **IV** | Pass |
| AT-09 | Adapter cannot read worker or other adapter data | **IV** on the CI runner | Specialist acceptance outstanding |
| AT-10 | No write outside, no setuid, no ptrace | **IV** on the CI runner, with attribution | Specialist acceptance outstanding |
| AT-11 | Missing prerequisites refuse the adapter | **IV** | Pass |
| AT-11b | Comparison and prototype; selection recorded | **EO** for nsjail; **IV** for the prototype | Preferred candidate recorded by the owner; CA-PAD-008 specialist acceptance outstanding |
| AT-12 | TCP, UDP, DNS and database port fail | **IV** | Pass |
| AT-13 | Fork bomb, memory, CPU, descriptors contained | **IV** | Pass (per process; no aggregate cgroup, D-01) |
| AT-14 | No descriptor or secret in the child | **IV** | Pass |
| AT-15 | Registry `0.2` digest without requirement refused | **IV** | Pass |
| AT-16 | Unregistered field dropped and counted | **IV** | Pass |
| AT-17 | No canary in any log or metric | **IV** | Pass, including high- and low-entropy canaries (CA-AIR-003 OBS-02) |
| AT-18 | Tampering detected at its position | **IV** | Pass |
| AT-19 | Relay gap reported | **IV** | Pass |
| AT-20 | Purged run replays as unavailable | **IV** | Pass; CA-DEC-005 specialist |
| AT-21 | Chain verifies across a purge | **IV** | Pass |
| AT-22 | Lifecycle role cannot delete or update directly | **IV** | Pass |
| AT-23 | Advisory job **fails on the unreviewed Critical** | **EO** | Detection shown on synthetic fixtures by both scanners, with unavailable and failed scans never treated as clean. **Not met as specified:** no CI job runs a scanner, and no severity gate exists |
| AT-24 | History scan reports a planted secret | **EO** | Pass on a synthetic repository; acceptance needs the tool approved (not admitted) |
| AT-25 | One altered byte fails verification | **EO** | Pass with OpenSSL and with Cosign offline; no release artifact signed (D9) |
| AT-26 | Fuzzing: typed rejection only | **IV** | Pass (seeded, bounded) |
| AT-27 | Zero-resource complete result labelled `adapter_asserted` | **IV** | Pass |
| AT-28 | Every finding dispositioned with original and reconciled severity | **Performed** (record) | CA-AIR-001 (25), CA-AIR-002 (6, from the owner's GO), CA-AIR-003 (8 and the 25-finding reassessment). Owner accepted the CA-AIR-003 direction for final review (2026-12-11). Not independent; not all limitations resolved |
| AT-29 | Unsafe credential files refused | **IV** | Pass (POSIX) |
| AT-30 | Unregistered error code refused | **IV** | Pass |
| AT-31 | Secure mode refuses the unsupported-platform opt-in | **IV** | Pass |
| TR-05 | Image SBOM evaluation | **EO** | Syft 1.57.2 executed; comparison in [tool evaluation §6.7](tool-evaluation-record.md#b12-tr05) |

## <a id="carried"></a>5. Obligations carried from CA-MS-03

| Obligation | Category | State |
|---|---|---|
| ING-003: adapter OS identity | **BLK** (admission) | Not provided by the prototype. Provided by nsjail in evaluation only. See [§6](#containment) |
| ING-003: network isolation | **IV** | Prototype: seccomp denies socket creation (TCP, UDP, Unix), AT-12. No network namespace |
| ING-003: filesystem confinement | **PI** | Landlock confinement passes AT-09 and AT-10. No filesystem quota (a polling budget is not a quota) |
| ING-003: escape verification | **IV** on the CI runner; specialist **outstanding** | AT-09, AT-10, CA-AIR-003 ISO-01/02/03. Not a verified sandbox |
| S-03-01 to S-03-12 | **BLK** (specialist) | Engineering items addressed as recorded in [CA-AIR-001 §4](reviews/CA-AIR-001-deepseek.md#s-03); every item stays **open** until a specialist accepts it |

## <a id="containment"></a>6. Runtime containment direction (owner GO 2026-12-11, section D)

nsjail 3.6 is the **preferred evaluated candidate** for future adapter containment. It is **not admitted** (E-3 not approved). **D-01 stays outstanding.** Neither the first-party prototype nor the evaluated nsjail configuration is a verified production sandbox.

| Requirement | First-party prototype | nsjail 3.6 (as evaluated, E-1) | State |
|---|---|---|---|
| Dedicated adapter OS identity | **No.** The adapter runs as the worker's user | Yes: uid/gid 65534 (nsjail started as root and dropped to it; no user namespace in this configuration) | Outstanding |
| Namespace isolation | **None.** Network, signals, ptrace and filesystem are denied by seccomp and Landlock instead, and creating namespaces is itself denied | Mount, PID, network, IPC and UTS namespaces | Outstanding for the product |
| Per-jail cgroup limits | No; per-process rlimits only (address space, CPU time, descriptors, file size) | Yes: cgroup v2 `pids.max` and `memory.max` per jail (observed). No CPU cgroup was configured | Outstanding |
| Parent cgroup limits across adapters | No | **Not configured in the evaluation**; needs a delegated parent cgroup on the host | Outstanding |
| Filesystem capacity enforcement | No: a polled working-directory budget, which is not a quota | Yes: a size-limited tmpfs (ENOSPC observed) | Outstanding |
| Execution restrictions | Seccomp allows execute only of the interpreter and the ELF loader; `memfd_create`, `memfd_secret` and `execveat` denied | Kafel policy as evaluated did **not** prevent running written files or memory files | The product needs both: the prototype's execution policy inside nsjail's identity and namespaces |
| Privileged supervisor trust boundary | None needed (unprivileged) | Evaluated as root. In a product it needs root, or unprivileged user namespaces plus cgroup delegation; either way nsjail becomes a privileged, trusted component on the worker host, inside the trust boundary of every tenant's adapter | Design and review needed |
| Dependency admission | — | E-3 runtime admission of nsjail, libnl-3 and libnl-route-3 (LGPL-2.1-only, dynamically linked), libprotobuf and zlib; licensing review for distribution with a deployment. Request: [implementation record §17](implementation-record.md#b12-followup) | **Not approved** under this GO |
| Specialist acceptance | Required (security reviewer, CA-PAD-008) | Required | Outstanding (B-03) |

**These remain explicit blockers** at every real-infrastructure gate (any Tier 2 GO) and every external-deployment gate (Tier 3). No adapter may process real tenant data until D-01 is met and accepted.

## <a id="dispositions"></a>7. Criteria that prevent Tier 1 engineering completion, with proposed owner dispositions

Tier 1 "internal engineering completed" means P0–P12 implemented, tests passing in CI, findings dispositioned, and owner engineering acceptance ([plan §4](implementation-plan.md#exit)). The following criteria cannot be met inside the authorized scope (synthetic only, no runtime or CI dependency admission, no X-1 to X-6, no specialist). **Each needs an explicit owner disposition. Claude recommends; the owner decides.**

| # | Criterion | Why it cannot be met now | Recommended disposition | Owner disposition (2026-12-13) |
|---|---|---|---|---|
| 1 | AC-1 / AT-23: advisory scanning **in CI**, failing on an unreviewed Critical | Needs a scanner admitted as a CI dependency (E-2) and a severity policy reviewed by the security reviewer (D6) | **Record as a deferred criterion**, carried to a named gate: either a separate GO admitting one scanner for CI (with the severity gate implemented then), or the CA-REL-0 gate. AT-23 stays open, with its evaluation evidence | **Approved with conditions**: deferred to a separate scanner-admission and CI-enforcement GO; to be resolved before CA-REL-0 acceptance; AT-23 stays unmet as specified ([D1](owner-dispositions.md#d1)) |
| 2 | AC-2 / AT-25: signed build artifacts | Needs D9 (signing identity, key custody, transparency log) and Cosign admission; OIDC and publishing are prohibited now; no release artifact exists | **Record as deferred to the first release-artifact gate** (CA-FEAT-COM-004). Keep the evaluation as evidence | **Approved with conditions**: production signing deferred to the first release-artifact gate (CA-FEAT-COM-004, D9); no unsigned artifact represented as signed ([D2](owner-dispositions.md#d2)) |
| 3 | AC-6: threat model reviewed | Needs the security reviewer (B-03) | **Record as specialist acceptance outstanding**: Tier 1 completion with the review carried to security acceptance, which already gates every Tier 2 GO | **Approved with conditions**: independent review carried to formal security acceptance; AI reviews accepted as internal engineering evidence only ([D3](owner-dispositions.md#d3)) |
| 4 | P11 / PSEC-005: published channel | Needs X-1 and legal wording | **Record as deferred to X-1** under its own authorization; the draft stays not adopted | **Approved with conditions**: deferred to X-1; draft stays draft; operational channel required before external testing or deployment ([D4](owner-dispositions.md#d4)) |
| 5 | P3/P4 / ING-003: dedicated adapter identity, aggregate limits, filesystem quota (D-01) | Needs a privileged supervisor, which means admitting an unadmitted component | **Record as a runtime-containment blocker** for all Tier 2 and Tier 3 gates (as in [§6](#containment)); prototype accepted, if at all, for synthetic use only | **Approved with conditions**: prototype for restricted synthetic internal engineering only; D-01 a mandatory blocker for every Tier 2 and Tier 3 authorization; E-3 not approved ([D5](owner-dispositions.md#d5)) |
| 6 | FND-010: classification beyond `synthetic` | Not an AC of CA-MS-04 but part of the feature; no non-synthetic data exists under Tier 1 | **Confirm explicitly** that it is carried to the first milestone that admits non-synthetic data, rather than leaving it implied | **Approved with conditions**: deferred to the first milestone requesting non-synthetic data; classification established before acquisition ([D6](owner-dispositions.md#d6)) |

Internal engineering deferrals that do **not** block Tier 1 but must stay recorded: D-02 external audit checkpoint, D-03 restore path, D-04 pooling (TR-07), D-05 consumer ledgers, CA-DEC-005 retention values. **Retained by the owner on 2026-12-13, with their downstream gates** ([owner dispositions §3](owner-dispositions.md#retained)).

## <a id="gates"></a>8. Outstanding specialist and real-infrastructure gates

| Gate | Needed |
|---|---|
| Security reviewer (B-03) | Threat model review (AC-6); sandbox acceptance (CA-PAD-008, AT-09 to AT-13, AT-11b); TLS policy (AT-08); audit design (AT-18); D6, D9; S-03-01 to S-03-12 |
| Database and privacy specialist (B-04) | CA-DEC-005 (AT-20, AT-21); tenant-authority decision (AT-01, RLS-01); log retention |
| Licensing reviewer (B-05) | Licence reviews (FND-005); any admission of an evaluated tool, including nsjail and its LGPL libraries |
| High/Critical risk authority (B-06) | Any High or Critical risk acceptance. None is accepted here |
| X-1 to X-6 | Private reporting channel, secret scanning, push protection (separate authorization) |
| Real infrastructure (Tier 2) | CA-MS-04 security acceptance, and D-01 met and accepted |
| External deployment (Tier 3) | Tier 3 gates, D-01, AC-1 and AC-2 met |

## <a id="final"></a>9. Final seven-feature acceptance matrix (2026-12-13)

Engineering status is the Tier 1 view. "Accepted in principle" means the authorized Tier 1 scope only. It is subject to final controlled integration and post-integration verification, and it is not completion. For every feature, formal security acceptance is **outstanding**, real infrastructure is **not authorized**, and external deployment is **not authorized**.

| Feature | Original criterion (unchanged) | Engineering status (Tier 1) | Owner disposition | Receiving gate | Blocks Tier 2 / Tier 3 |
|---|---|---|---|---|---|
| CA-FEAT-FND-005 Licence reviews and advisory scanning | AC-1 advisory scanning in CI; AT-23 fails on the unreviewed Critical | **Partial.** Evidence classifier and fixture-policy job internally verified; scanners evaluation-only; AT-23 **not met as specified** | [D1](owner-dispositions.md#d1): deferred with conditions | Scanner-admission and CI-enforcement GO; at the latest CA-REL-0 acceptance. Licence reviews: B-05 | Applicable infrastructure and release gates; Tier 3 |
| CA-FEAT-FND-006 Build provenance and artifact signing | AC-2 signed build artifacts; AT-25 | **Partial.** Unsigned synthetic provenance and SBOM digest internally verified; signing evaluation-only; **no artifact signed** | [D2](owner-dispositions.md#d2): deferred with conditions | First release-artifact gate (CA-FEAT-COM-004, D9) | Tier 3 |
| CA-FEAT-FND-010 Database TLS and data classification | AC-3 database TLS | **AC-3 internally verified** (AT-08, AT-08b). Classification **not started** | [D6](owner-dispositions.md#d6): classification deferred with conditions | Security acceptance (TLS policy, B-03). First milestone requesting non-synthetic data (classification) | Non-synthetic data; Tier 2 through security acceptance |
| CA-FEAT-FND-012 Retention, purge and tombstones | AC-4 purge and tombstones for the existing store | **Internally verified** (`0014`; AT-20 to AT-22). Provisional retention values | Retained deferrals D-03 and CA-DEC-005 | B-04; CA-DEC-005 | Non-synthetic data; Tier 2 through security acceptance |
| CA-FEAT-FND-013 Platform audit log | AC-5 audit log module | **Internally verified** (`0013`; AT-18, AT-19, AT-21) | Retained deferral D-02 | Security acceptance of the audit design (B-03); D-02 design decision | Tier 2 through security acceptance |
| CA-FEAT-PSEC-001 Threat model with PTB boundaries | AC-6 threat model reviewed | **Active for internal use; independent review not performed.** AI reviews accepted as internal engineering evidence only | [D3](owner-dispositions.md#d3): review carried to formal security acceptance | Formal security acceptance (B-03) | Every Tier 2 GO |
| CA-FEAT-PSEC-005 Vulnerability disclosure policy | P11 published channel and response targets | **Draft only; no channel** | [D4](owner-dispositions.md#d4): deferred to X-1 with conditions | X-1 authorization, execution and verification | External testing; Tier 3 |

Carried obligation, not one of the seven features: **CA-FEAT-ING-003** runtime containment. The prototype is approved for restricted synthetic internal engineering only ([D5](owner-dispositions.md#d5)). D-01 is a mandatory blocker for every Tier 2 and Tier 3 authorization.
