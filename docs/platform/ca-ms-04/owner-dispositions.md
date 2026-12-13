# CA-MS-04 final owner scope dispositions

**Status: OWNER DISPOSITIONS RECORDED, 2026-12-13. CA-MS-04 IS NOT COMPLETED.** The owner's "GO — CA-MS-04 final owner scope dispositions" approves the six dispositions recommended in [exit matrix §7](exit-matrix.md#dispositions), each with explicit conditions. This record states them. It does not change any original acceptance criterion. Each criterion stays visible as written, with its current state and the gate that receives it.

The authorized CA-MS-04 Tier 1 engineering scope is **accepted in principle**. This is subject to final controlled integration and post-integration verification. The milestone is **not** marked completed. No High or Critical residual risk is accepted. All twelve S-03 security-review items (S-03-01 to S-03-12) remain **open**. This record was prepared with AI assistance (Claude). It is not an independent review, and Claude is not an authority.

| Field | Value |
|---|---|
| Authorization | Owner's "GO — CA-MS-04 final owner scope dispositions", 2026-12-13 |
| Reviewed head | `ff7e3f83c5621bdbe06838818e7307c870e0c214` (draft [rpahasara/cloud-autopsy#59](https://github.com/rpahasara/cloud-autopsy/pull/59)) |
| Expected main | `b1c6d6454a2f25ac80ae023fc402d77a25a47980` |
| CI evidence verified by the owner | Manual dispatch 48768863767: 9/9 passed. PR run 48768875806: 9/9 passed. Scratch evaluation run 48768271011: 8/8 passed on code head `2574883`. Both final CI runs target the exact reviewed head, with no skipped workflow steps. All six approved security tools have been evaluated |

## <a id="statuses"></a>1. The four statuses

These are the separate statuses of [F-2 §3](governance-amendment-f2.md#statuses). None implies another.

| # | Status | CA-MS-04 state (2026-12-13) | What changes it |
|---|---|---|---|
| 1 | **Internal engineering completion** (F-2 Tier 1) | **Accepted in principle; not completed.** Subject to final controlled integration of PR #59 and post-integration verification on `main` | A separate controlled integration approval, then the owner's record of completion after post-integration verification |
| 2 | **Formal security acceptance** | **Outstanding.** No security, database/privacy or licensing reviewer is appointed (B-03 to B-05). There is no High/Critical risk authority (B-06). S-03-01 to S-03-12 are open. The AC-6 independent threat-model review is carried here (disposition 3) | Named specialists record their acceptances, and the owner confirms them |
| 3 | **Real infrastructure authorization** (Tier 2) | **Not authorized.** Blocked by status 2 and by D-01 (disposition 5) | A separate Tier 2 GO for a named integration, after its prerequisites are met |
| 4 | **External deployment authorization** (Tier 3) | **Not authorized.** Blocked by statuses 2 and 3, D-01, AC-1 (disposition 1), AC-2 (disposition 2) and an operational disclosure channel (disposition 4) | A Tier 3 release decision for a named deployment, after the Tier 3 specialist gates |

## <a id="dispositions"></a>2. The six dispositions

### <a id="d1"></a>Disposition 1: AC-1 / AT-23, advisory scanning in CI

| Field | Record |
|---|---|
| Original criterion (unchanged) | AC-1: "Advisory scanning in CI". AT-23: "Advisory job **fails on the unreviewed Critical**" |
| State | **Not met as specified.** No CI job runs a scanner, and there is no severity gate. Evaluation-only evidence: pip-audit 2.10.1 and OSV-Scanner 2.7.1 on synthetic fixtures (E-1), with unavailable and failed scans never treated as clean |
| Owner disposition | **Deferred** to a separate scanner-admission and CI-enforcement GO |
| Conditions | 1. It must be resolved **before CA-REL-0 acceptance**, and before any applicable downstream infrastructure or release gate.<br>2. The requirement for an advisory job that fails on unreviewed Critical findings is **retained**.<br>3. The synthetic pip-audit and OSV-Scanner evidence is preserved as **evaluation-only**.<br>4. The non-required `advisory-evidence` job is a fixture-policy test. It must **not** be described as an operational vulnerability scanner |
| Receiving gate | Scanner-admission and CI-enforcement GO; at the latest, the CA-REL-0 gate |
| Verification required at that gate | One scanner admitted as a CI dependency (E-2), with exact version, hash, licence and disposition. A CI job that runs it on the repository's real dependency inventory. The job fails on an unreviewed Critical finding. The job fails, rather than passing, when the scan is unavailable, fails or is stale. The severity policy is reviewed by the security reviewer (D6). AT-23 is re-run as originally specified and passes in CI |

### <a id="d2"></a>Disposition 2: AC-2 / AT-25, signed build artifacts

| Field | Record |
|---|---|
| Original criterion (unchanged) | AC-2: "Signed build artifacts". AT-25: "One altered byte fails verification" |
| State | **Not met.** No release artifact exists, and none is signed. Evaluation-only evidence: the signature policy shown with ephemeral OpenSSL keys, and Cosign 3.1.6 offline on a synthetic artifact (AT-25 passes on both). There is also a reproducible synthetic source artifact with unsigned provenance and an SBOM digest (internally verified) |
| Owner disposition | **Production artifact signing deferred** to the first release-artifact gate, under [CA-FEAT-COM-004](../../product/FEATURE-CATALOG.md) and CA-P2-001/D9 |
| Conditions | 1. These requirements are retained:<br>• a trusted signing identity;<br>• key custody;<br>• binding of artifact and SBOM;<br>• provenance;<br>• signature verification;<br>• the applicable release approvals.<br>2. The successful OpenSSL and Cosign synthetic evaluation evidence is preserved.<br>3. **No unsigned artifact may be represented as a signed release artifact** |
| Receiving gate | The first release-artifact gate (CA-FEAT-COM-004, D9). It applies before any artifact is distributed, and in any case before Tier 3 |
| Verification required at that gate | D9 decided: signing identity, key custody, and the transparency-log or offline decision. Signing tool admitted. The release artifact is signed and its SBOM and provenance are bound to its digest. Verification succeeds on the published artifact and fails on one altered byte (AT-25 on a real release artifact). Release approval is recorded |

### <a id="d3"></a>Disposition 3: AC-6, threat model reviewed

| Field | Record |
|---|---|
| Original criterion (unchanged) | AC-6: "Threat model with PTB boundaries reviewed" |
| State | **Independent review not performed.** The [threat model](threat-model.md) is active for internal synthetic engineering |
| Owner disposition | The independent threat-model review is **carried to formal security acceptance** (status 2) |
| Conditions | 1. The existing threat model, [CA-AIR-001](reviews/CA-AIR-001-deepseek.md), [CA-AIR-002](reviews/CA-AIR-002-chatgpt.md) and [CA-AIR-003](reviews/CA-AIR-003-deepseek.md) are accepted as **AI-assisted internal engineering evidence**.<br>2. Independent review is **not** marked complete.<br>3. The security reviewer remains **unappointed** (B-03) |
| Receiving gate | Formal security acceptance of CA-MS-04. It already gates every Tier 2 GO |
| Verification required at that gate | An appointed security reviewer reviews the threat model and the PTB boundaries, and records the review with its findings and dispositions. AI reviews do not count towards it |

### <a id="d4"></a>Disposition 4: P11 / CA-FEAT-PSEC-005, published disclosure channel

| Field | Record |
|---|---|
| Original criterion (unchanged) | P11: "Published channel and response targets" |
| State | **Not met.** [Draft process](vulnerability-disclosure-process.md) only, not adopted. There is no reporting channel |
| Owner disposition | The published vulnerability disclosure channel is **deferred to X-1** |
| Conditions | 1. The current disclosure process remains a **draft**.<br>2. No operational private reporting channel may be claimed until X-1 has been separately authorized, executed and verified.<br>3. An operational disclosure channel is **required before external testing or deployment**.<br>4. No legal safe-harbour approval is implied |
| Receiving gate | The X-1 authorization. At the latest, before any external testing and before Tier 3 |
| Verification required at that gate | X-1 authorized and executed. The private reporting channel is verified to work end to end, with a test report received and triaged. `SECURITY.md` names the channel and the response targets. Safe-harbour wording is offered only with legal approval |

### <a id="d5"></a>Disposition 5: D-01 / CA-FEAT-ING-003, runtime containment

| Field | Record |
|---|---|
| Original criteria (unchanged) | P3: "Mechanism selected by comparison and prototype; escape tests fail; refusal without isolation". P4: "No-network test; limit tests". The ING-003 obligations carried from CA-MS-03 are OS identity, network isolation, filesystem confinement and escape verification. The nine containment requirements are in [exit matrix §6](exit-matrix.md#containment) |
| State | The first-party prototype (Landlock, seccomp, rlimits, fail closed) passes its escape and limit tests on the CI runner. It has no dedicated adapter OS identity, no namespaces, no per-jail or aggregate cgroup limits and no filesystem quota. nsjail 3.6 provides most of these **in evaluation only** |
| Owner disposition | The first-party prototype is **approved for restricted synthetic internal engineering only**. Complete runtime containment implementation is **deferred** |
| Conditions | 1. All nine containment requirements in [exit matrix §6](exit-matrix.md#containment) are preserved.<br>2. **D-01 remains a mandatory blocker for every Tier 2 and Tier 3 authorization.**<br>3. nsjail 3.6 is retained as the preferred evaluated candidate. **E-3 runtime admission is not approved.**<br>4. There is no claim of verified hostile-code containment, independently verified tenant isolation or production sandbox readiness.<br>5. Future synthetic adapter engineering may use trusted first-party code, mocks and disposable synthetic fixtures, each under a separate F-2 GO.<br>6. No real tenant data, no infrastructure credentials and no execution of untrusted third-party adapters |
| Receiving gate | Any Tier 2 GO (real infrastructure) and any Tier 3 decision. Also any GO that would introduce non-synthetic data, credentials or third-party adapter code |
| Verification required at that gate | All nine requirements of [exit matrix §6](exit-matrix.md#containment) met by an admitted mechanism (E-3 if nsjail, with licensing review of its LGPL libraries). This includes a dedicated adapter OS identity, namespaces, per-jail and parent cgroup limits, a filesystem capacity bound, execution restrictions and a reviewed privileged-supervisor boundary. The escape, network and limit tests (AT-09 to AT-14, AT-11b) pass on the admitted mechanism. Specialist acceptance under CA-PAD-008 is recorded |

### <a id="d6"></a>Disposition 6: CA-FEAT-FND-010, data classification beyond `synthetic`

| Field | Record |
|---|---|
| Original scope (unchanged) | CA-FEAT-FND-010: "Database TLS and data classification beyond `synthetic`". AC-3 (database TLS) is internally verified. Classification is part of the feature but not of AC-3 |
| State | Classification beyond `synthetic` **not started**. No non-synthetic data exists under Tier 1 |
| Owner disposition | **Deferred** to the first milestone that requests access to non-synthetic data |
| Conditions | Classification, handling rules, retention requirements and the applicable privacy decisions must be established **before acquisition, not afterwards** |
| Receiving gate | The GO of the first milestone that requests non-synthetic data access. It is a prerequisite of that milestone's start, not of its completion |
| Verification required at that gate | Classification levels and their handling rules are defined. Retention requirements are set for each level, consistent with CA-DEC-005. The privacy decisions are recorded by the database and privacy specialist (B-04). The schema refuses unclassified data. All of this is in place before the first acquisition |

## <a id="retained"></a>3. Retained deferrals

These are unchanged. Each keeps its downstream gate.

| ID | Deferral | Downstream gate |
|---|---|---|
| D-02 | External trusted audit checkpoint (outside the database) | Design and key/storage decision; before Tier 2 use of the audit log as evidence of integrity |
| D-03 | Verified restore path for purged evidence | CA-DEC-005 disposition |
| D-04 | Connection pooling (TR-07): it must keep tenant context transaction-local, refuse session state and keep TLS verification to the server | A future pooling GO |
| D-05 | Consumer-side delivery ledgers for real consumers | The first milestone with a real consumer |
| CA-DEC-005 | Final retention values (the current values are provisional) | Database and privacy specialist (B-04); before non-synthetic data (see disposition 6) |

## <a id="downstream"></a>4. Remaining downstream blockers

| Blocker | Blocks |
|---|---|
| Final controlled integration approval for PR #59, then post-integration verification | Internal engineering completion of CA-MS-04 (status 1) |
| AC-1 / AT-23 (disposition 1) | CA-REL-0 acceptance; applicable infrastructure and release gates |
| B-03 security reviewer; AC-6 review (disposition 3); S-03-01 to S-03-12; CA-PAD-008 sandbox acceptance; AT-08 TLS policy; AT-18 audit design; D6, D9 | Formal security acceptance (status 2), and through it every Tier 2 GO |
| B-04 database and privacy specialist: CA-DEC-005, the tenant-authority decision (AT-01, RLS-01), log retention | Formal security acceptance; non-synthetic data (disposition 6) |
| B-05 licensing reviewer: licence reviews (FND-005); admission of any evaluated tool, including nsjail and its LGPL libraries | AC-1 enforcement; D-01 by nsjail; any distribution |
| B-06 High/Critical risk authority | Any acceptance of a High or Critical risk. None is accepted |
| D-01 runtime containment (disposition 5) | Every Tier 2 and Tier 3 authorization; any non-synthetic data, credentials or third-party adapter |
| AC-2 production signing (disposition 2) | The first release-artifact gate (CA-FEAT-COM-004); Tier 3 |
| X-1 operational disclosure channel (disposition 4); X-2 to X-6 | External testing; Tier 3 |
| Data classification (disposition 6) | The first milestone that requests non-synthetic data |
| D-02 to D-05 | As in [§3](#retained) |

## <a id="unchanged"></a>5. Not changed by this record

- No acceptance criterion is removed, reworded or marked met.
- No code, test, migration, contract or workflow is changed.
- Migrations `0001`–`0014` are at their reviewed versions.
- Historical contracts, causal rules, engine behaviour, examples, all six replay digests, candidate manifests, archived evidence and both original DeepSeek reports are preserved.
- PR #14, D12, T1–T7, S1–S2 and CA-DEC-006 are unchanged.
- Required CI checks and branch protection are unchanged.
- X-1 to X-6 are not executed.
- No runtime dependency is admitted.
- No real infrastructure is activated.
- CA-MS-05 is not started.
- No further implementation expansion is initiated.
