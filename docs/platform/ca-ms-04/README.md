# CA-MS-04 Security and supply-chain foundation: governance amendment and review preparation

**Update (2026-12-13): CA-MS-04 INTEGRATED (PR #59, merge `0f877e6`, push run 49124447462) AND TIER 1 INTERNAL ENGINEERING COMPLETED;** formal security acceptance, Tier 2 and Tier 3 outstanding ([implementation record §20](implementation-record.md#integration)).

**Update (2026-12-10): F-2 IS EFFECTIVE** (PR #58, merge `b1c6d6454a2f25ac80ae023fc402d77a25a47980`, push run 48548901705, owner acceptance 2026-12-10), **and CA-MS-04 engineering has started** under its GO on draft PR #59. See the [implementation record](implementation-record.md). **Update (2026-12-11):** under the GO for tool evaluation, security review and final hardening, see the [tool evaluation record](tool-evaluation-record.md) and the ChatGPT review record [CA-AIR-002](reviews/CA-AIR-002-chatgpt.md). Blockers B-01 and B-02 are resolved; B-11 is replaced by per-version tool dispositions. **Update (2026-12-13):** the owner approved the six exit dispositions with conditions ([owner dispositions](owner-dispositions.md)). The Tier 1 engineering scope is accepted in principle, subject to final controlled integration and post-integration verification. CA-MS-04 is not completed. The rest of this file is the preparation record, kept as written.

**Status (preparation, historical): PREPARATION ONLY; CA-MS-04 NOT STARTED; F-2 APPROVED WITH AMENDMENTS (2026-12-10) BUT NOT YET EFFECTIVE.** This package records the amended governance amendment F-2, the AI-assisted security review CA-AIR-001 with all 25 original findings reconciled, and the proposed CA-MS-04 plan. It is documentation only. No security control is implemented, no tool is installed, no dependency is admitted and no specialist review is marked completed. F-2 takes effect only after controlled integration of this record and owner acceptance. CA-MS-04 then still needs its own synthetic-only internal engineering GO.

| Field | Value |
|---|---|
| Milestone | [CA-MS-04](../../product/MASTER-ROADMAP.md#ca-ms-04), release CA-REL-0 |
| Authorization | Owner's "GO: CA-MS-04 governance amendment and security review preparation", 2026-12-10 (preparation and documentation only) |
| Baseline | `main` at `b71e41c4e17cda7411453d38e69e585320d98f51` |
| Branch | `docs/ca-ms-04-governance-security-preparation` (draft pull request) |
| Prepared with | AI assistance (Claude). Not an authority and not an independent reviewer |

## <a id="contents"></a>Contents

| Deliverable | Record | State |
|---|---|---|
| F-2 governance amendment, with every affected decision and prerequisite | [governance-amendment-f2.md](governance-amendment-f2.md) | Approved with amendments 2026-12-10; not yet effective |
| DeepSeek AI-assisted review record and complete finding disposition matrix (25 original findings and CA4-OBS-01) | [reviews/CA-AIR-001-deepseek.md](reviews/CA-AIR-001-deepseek.md) | Recorded; reconciliation proposed |
| Original DeepSeek source reports (CA-AIR-001 and CA-AIR-003), kept separately | [reviews/source/](reviews/source/README.md) | Stored unchanged; SHA-256 verified |
| Consolidated exit matrix (seven features, P0–P12, acceptance tests, carried obligations, criteria needing owner disposition) | [exit-matrix.md](exit-matrix.md) | Prepared 2026-12-11; owner dispositions added and final matrix in §9 (2026-12-13) |
| Final owner scope dispositions (six dispositions, four statuses, retained deferrals, downstream blockers) | [owner-dispositions.md](owner-dispositions.md) | Recorded 2026-12-13; CA-MS-04 not completed |
| DeepSeek AI-assisted review of `31b55ad` (eight findings and the 25-finding reassessment), record and reconciliation | [reviews/CA-AIR-003-deepseek.md](reviews/CA-AIR-003-deepseek.md) | Recorded 2026-12-11; dispositions proposed |
| Twelve-security-item reconciliation (S-03-01 to S-03-12) | [CA-AIR-001 §4](reviews/CA-AIR-001-deepseek.md#s-03) | Proposed; all items stay open |
| Technical reconciliation, including the owner's additional dispositions | [CA-AIR-001 §5](reviews/CA-AIR-001-deepseek.md#technical) | Proposed |
| Proposed threat model | [threat-model.md](threat-model.md) | Proposed; not specialist-reviewed |
| Security architecture design | [security-architecture.md](security-architecture.md) | Proposed |
| Work packages P0 to P12, with traceability | [implementation-plan.md](implementation-plan.md#packages) | Proposed; not authorized |
| Security acceptance and adversarial test plan | [implementation-plan.md §3](implementation-plan.md#test-plan) | Proposed |
| Dependency and tool approval requests | [dependency-requests.md](dependency-requests.md) | Requests only |
| CA-MS-03 completion record | [§1](#ca-ms-03-completion) | Recorded |
| Remaining governance blockers | [§2](#blockers) | Updated |
| Roadmap and traceability updates | [§3](#updates) | Recorded |

## <a id="ca-ms-03-completion"></a>1. CA-MS-03 completion (baseline reconciliation)

| Item | Record |
|---|---|
| Pull request | PR #57, Universal Platform Core Foundation, merged 2026-12-10 with a normal merge commit pinned to the reviewed head |
| Reviewed head | `328d9d13207224abe09ded347773fa93451b5664` |
| Merge commit | `b71e41c4e17cda7411453d38e69e585320d98f51` (parents `e98b59e`, `328d9d1`; tree identical to the reviewed head) |
| Push CI on `main` | Run 48493077246: success. `offline-checks` and `db-integration` ran every step; the six kind and kit jobs are skipped on push by their `if:` conditions, as on earlier push runs |
| Full manual CI on the approved head | Run 48490422045: 8 of 8 jobs passed, no skipped steps |
| PostgreSQL tests | 168 in `db-integration`, all passing, including seven real-process crash scenarios and the API identity test |
| Preservation tags | `ca/main-before-integration-e98b59e`, `ca/pr-57-328d9d1` |
| Owner acceptance | Accepted as completed **within its F-1 internal engineering scope**, 2026-12-10 |
| Migration `0011` | **Frozen.** Later schema corrections are new additive migrations |
| Deferrals preserved | Adapter OS identity, network isolation, filesystem confinement and escape verification → CA-MS-04; external observability exporters → CA-MS-14; historical evidence-schema tenancy → CA-MS-18; provider-specific capability verification → the provider adapter milestones |
| Open security items | S-03-01 to S-03-12, for specialist review |
| Not claimed | Production readiness, independently verified tenant isolation, commercial security acceptance, any deferred capability as implemented |

The [CA-MS-03 implementation record](../ca-ms-03/implementation-record.md#integration) carries the same entry. Its historical sections are unchanged.

## <a id="blockers"></a>2. Remaining governance blockers

| ID | Blocker | Blocks | Resolved by |
|---|---|---|---|
| B-01 | F-2 approved with amendments but not yet effective | Any CA-MS-04 start | Controlled integration of PR #58 and owner acceptance |
| B-02 | No CA-MS-04 internal engineering GO | All P0 to P12 work | Separate owner GO |
| B-03 | Security reviewer unappointed | Once F-2 is effective: CA-MS-04 **security acceptance** (AC-6 review; CA-PAD-008 sandbox, CA-PAD-009; D3, D5, D6, D9, D10; CA-DEC-004) and every real-infrastructure or external-release authorization. Not synthetic-only engineering GOs | Appointment with the evidence in [register §3](../ca-ms-01/authority-register.md#appointment-requirements) |
| B-04 | Database and privacy specialist unappointed | CA-DEC-005; AC-4 acceptance | Appointment |
| B-05 | Licensing reviewer unappointed; D2 deferred | E-3 admission and E-4 distribution of any tool in [dependency-requests](dependency-requests.md); E-1 evaluation of tools whose tier needs a specialist, unless the X-EVAL exception is approved | Appointment |
| B-06 | Independent High and Critical risk acceptance authority unappointed | Acceptance of any High or Critical residual risk (RLS-01, ROLE-02, TLS-01 before Tier 2; sandbox escape) | Appointment |
| B-07 | Workflow and setting changes need explicit approval | P2 CI certificates, P9 scanning jobs, P10 signing permissions; ruleset coverage | Owner approval naming each change |
| B-AIR-1 | **Resolved 2026-12-10.** Source stored unchanged and SHA-256 verified; 25 original findings match the source; original severities recorded and reconciled | — | — |
| B-08 | CA-MS-01 Stage 2 outstanding | CA-MS-01 completion | Specialist dispositions (unchanged) |
| B-09 | CA-MS-02 blocked (007c/D1, 007c/D9, S2; D12 lock) | CA-MS-33, CA-REL-4 | Unchanged |
| B-11 | X-EVAL narrow evaluation exception and TR-01 to TR-07 not dispositioned | E-1 tool evaluation that needs a specialist | Owner disposition |
| B-10 | X-1 to X-6 not executed | Private vulnerability reporting (P11 channel), secret scanning and push protection settings | Separate authorization |

## <a id="updates"></a>3. Roadmap and traceability updates in this change

| Document | Change |
|---|---|
| [MASTER-ROADMAP](../../product/MASTER-ROADMAP.md#ca-ms-03) | CA-MS-03 status: completed within F-1. CA-MS-04 status: preparation recorded; F-2 approved with amendments, not yet effective |
| [FEATURE-CATALOG](../../product/FEATURE-CATALOG.md) | CA-MS-03 features lose the "pending integration" qualifier; statuses otherwise unchanged |
| [CURRENT-STATE](../../product/CURRENT-STATE.md#platform-core) | CA-MS-03 work is on `main` |
| [TRACEABILITY](../../product/TRACEABILITY.md#ca-ms-03-evidence) | §6 evidence marked integrated; CA-MS-04 preparation evidence added |
| [RISK-REGISTER](../../product/RISK-REGISTER.md) | CA-PRISK-009 qualifier updated |
| [DECISION-REGISTER](../../product/DECISION-REGISTER.md) and [OWNER-DECISIONS](../../product/OWNER-DECISIONS.md) | CA-MS-03 integrated; F-2 approved with amendments, not yet effective |
| [CA-MS-01 README](../ca-ms-01/README.md#blockers), [dispositions](../ca-ms-01/dispositions.md#f-1), [authority register](../ca-ms-01/authority-register.md#staged-disposition) | CA-MS-03 row completed; dated F-2 addenda; historical text kept |
| [Product README](../../product/README.md) | Status table rows for CA-MS-03 and CA-MS-04 |

No requirement, feature, acceptance criterion or decision status is changed. CA-FEAT-ING-003 stays partially implemented, and its deferred scope stays in CA-MS-04.

## <a id="invariants"></a>4. Invariants for this change

- Documentation only: Markdown under `docs/`. No source, test, contract, migration, CI workflow, deployment, dependency, inventory, licence, repository setting or visibility change.
- Migrations `0001` to `0011` byte-identical; contract profiles 1–5 and rule profiles 1–4 byte-identical.
- PR #14 unchanged at `890a03d`; all tags, archived evidence, candidate `7796c08` and its manifest preserved.
- D12 locked; T1–T7 and S1–S2 unchanged; CA-DEC-006 Proposed; CA-DEC-008 not accepted in its entirety; no independent evaluation.
- No reviewer appointed; no specialist review marked completed; no AI system counted as a reviewer or authority.
- No real credential, cloud account, provider or AI integration, customer or production data; X-1 to X-6 not executed.
