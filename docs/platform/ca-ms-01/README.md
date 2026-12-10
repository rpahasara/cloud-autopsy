# CA-MS-01 Governance and authority closeout

**Status: STAGE 1 DISPOSITIONED; STAGE 2 SPECIALIST REVIEWS OUTSTANDING; MILESTONE NOT COMPLETE.** The product owner recorded the Stage 1 dispositions on 2026-12-09 against the reviewed package at `1e61ee1` ([Stage 1 dispositions](dispositions.md)). They were integrated into `main` on 2026-12-09 (PR #56, merge commit `e98b59e`, push run 48300795316) and Stage 1 was accepted; F-1 is effective. CA-MS-01 completes only when the Stage 2 specialist dispositions are recorded, or the owner explicitly defers a Stage 2 item to a named later milestone with its downstream gate kept. This milestone is documentation only.

| Field | Value |
|---|---|
| Milestone | [CA-MS-01](../../product/MASTER-ROADMAP.md#ca-ms-01), release CA-REL-0 |
| Features | CA-FEAT-FND-002, CA-FEAT-FND-003, CA-FEAT-FND-004, CA-FEAT-FND-005 |
| Requirements and obligations | CA-OBL-007, CA-OBL-008, CA-OBL-010; CA-PRQ-ENT-008; CA-SEC-011 ([TRACEABILITY](../../product/TRACEABILITY.md)) |
| Authorization | Owner's CA-MS-01 preparation GO and Stage 1 dispositions GO, both 2026-12-09 |
| Baseline | `main` at `aa974a322ffcf7443008b85172512d93571514d2` |
| Branch | `docs/ca-ms-01-governance-preparation` (PR #56) |
| Risks addressed | [CA-PRISK-007](../../product/RISK-REGISTER.md), CA-PRISK-011 |

## Contents

| # | Deliverable | Record | State |
|---|---|---|---|
| — | **Stage 1 owner dispositions** | [dispositions.md](dispositions.md) | Recorded 2026-12-09 |
| — | Execution instructions for approved repository actions | [execution-instructions.md](execution-instructions.md) | Prepared, **not executed** |
| 1 | Owner decisions CA-OD-001 to 008 | [owner-decisions.md](owner-decisions.md) | All approved (002 direction only; 006 activation by separate GO) |
| 2 | CA-PAD-001 to 021 | [architecture-decisions.md](architecture-decisions.md) | 21 dispositioned: 10 approved, 2 approved with security acceptance pending, 6 split, 3 deferred |
| 3 | Historical decisions (D1 to D11, CA-DEC-001 to 008) | [historical-decisions.md](historical-decisions.md) | Dispositioned; no gate passed |
| 4, 5 | Authority register and appointment requirements | [authority-register.md](authority-register.md) | Owner roles confirmed; independent roles unappointed |
| 6 | Charter Amendment 1 | [charter-amendment.md](charter-amendment.md), appended to the [charter](../../product-charter.md) | Approved |
| 7 | Licensing and distribution | [licensing-distribution.md](licensing-distribution.md) | D2 deferred; CA-OD-002 direction approved |
| 8 | Tiered dependency policy | [dependency-policy.md](dependency-policy.md) | Framework approved; nothing admitted |
| 9 | Repository security and issues | [repository-security.md](repository-security.md) | Approved; execution pending separate authorization |
| 10 | Blocker matrix | [§1](#blockers) | Updated |
| 11 | Owner checklist | [§2](#checklist) | Stage 1 recorded |
| 12 | Next steps | [§3](#next-steps) | Updated |

Also recorded: **CA-MS-00 completion** (PR #55, `aa974a3`, push run 48272337423, owner acceptance), in the product documents and the [CA-MS-00 record](../ca-ms-00/README.md#completion).

## <a id="blockers"></a>1. Milestone dependency and blocker matrix (CA-REL-0 and CA-REL-1)

The **security-reviewer appointment** is one blocker: it is the hard prerequisite to *start* CA-MS-04. The **additional specialist obligations** are separate: they are acceptances that later gates need, and an appointment alone does not satisfy them.

| Milestone | Depends on | Owner blockers remaining | Security-reviewer appointment | Additional specialist obligations at later gates | Status |
|---|---|---|---|---|---|
| CA-MS-00 | — | — | — | — | **Completed** (PR #55) |
| CA-MS-01 | CA-MS-00 | None (Stage 1 recorded) | Needed for Stage 2 | Security acceptances (D3, D5, D6, D10; CA-DEC-004, 005; CA-PAD-008 sandbox, 009, 010); licensing (D2, licence reviews); independent architecture (D8; CA-DEC-002, 003) | **Stage 1 dispositioned; not complete** |
| CA-MS-02 | CA-MS-01 | — | — | 007c/D1 roles; 007c/D9; S2 acceptance; D12 lock | Blocked (parallel track) |
| CA-MS-03 | CA-MS-01 Stage 1 integrated and accepted (F-1) | **Its own internal engineering GO** | Not required under F-1 | Security-sensitive changes recorded for later specialist review (CA-MS-04 threat model) | **Completed within F-1** (PR #57, `b71e41c`, 2026-12-10; [record](../ca-ms-03/implementation-record.md#integration)) |
| CA-MS-04 | CA-MS-01, CA-MS-03 | GO | **Required to start** | Security acceptance of CA-PAD-009 and the CA-PAD-008 sandbox; D6 tooling; CA-DEC-005 with the database and privacy specialist; licensing review of any new tool | Blocked. Amendment F-2 **approved with amendments 2026-12-10; not yet effective** (effective after controlled integration and owner acceptance). On effect: a synthetic-only engineering GO needs no specialist appointment, and the reviewer is required to security-accept CA-MS-04 and to authorize any real-infrastructure work ([F-2](../ca-ms-04/governance-amendment-f2.md)) |
| CA-MS-05 | CA-MS-03, CA-MS-04 | GO | Via CA-MS-04 | Credential acceptance (CA-PAD-009) before real clusters | Blocked |
| CA-MS-06 | CA-MS-03, CA-MS-04 | GO; sandbox account GO (CA-OD-006) | Via CA-MS-04 | SDK licence and security review (T2) | Blocked |
| CA-MS-07 | CA-MS-03, 04, 06 | GO; sandbox GO | Via CA-MS-04 | As CA-MS-06 | Blocked |
| CA-MS-08 to 11, 28, 29 | Chains through CA-MS-05 to 07 | GO; CA-PAD-015 at CA-MS-11 | Via CA-MS-04 | Renderer licence review (CA-MS-10); identity security review (CA-MS-11) | Blocked |
| CA-MS-12 (CA-REL-2) | All CA-REL-1 milestones | GO; CA-PAD-020 | Via CA-MS-04 | D2 (licensing and legal); legal review of agreements; independent architecture review before external data; penetration test before customer data | Blocked |

The longest path is unchanged in shape. After Stage 1, the binding constraint on the main path is the **security-reviewer appointment** at CA-MS-04; the licensing and independent architecture obligations bind later, at CA-MS-06, CA-MS-10 and CA-REL-2.

## <a id="checklist"></a>2. Owner checklist (Stage 1 recorded 2026-12-09)

| Item | Disposition |
|---|---|
| A-1 Owner roles; Low and Medium risk acceptance | ☑ Approved |
| A-2 Independent roles unappointed; gates blocked; CA-DEC-008 partial | ☑ Approved |
| B-1 to B-8 CA-OD-001 to 008 | ☑ All approved (B-2 direction only; B-6 activation by separate GO) |
| C-1 Priority 1 CA-PAD | ☑ Approved as recorded |
| C-2 CA-PAD-009, 010 | ☑ Design direction approved; security acceptance pending |
| C-3 Priority 2 and 3 CA-PAD | ☑ Approved, split or deferred as recorded |
| D-1, D-2 Historical decisions | ☑ Approved as recorded |
| E-1 Charter Amendment 1 | ☑ Approved; appended |
| E-2 D2 deferral | ☑ Approved |
| E-3 Dependency policy framework | ☑ Approved |
| F-1 Staged disposition | ☑ Approved with restrictions ([§5.1](dispositions.md#f-1)) |
| G-1 to G-8 Repository security and issues | ☑ Approved; **execution not authorized** ([instructions](execution-instructions.md)) |

Exact wording, scope and conditions of every disposition are in the [Stage 1 record](dispositions.md); it governs where this summary differs.

## <a id="next-steps"></a>3. Next steps

1. Owner reviews and, separately, approves integration of PR #56. The Stage 1 dispositions take effect as recorded decisions on integration and acceptance.
2. Owner separately authorizes, if wished, the repository actions X-1 to X-6 ([instructions](execution-instructions.md)), then a documentation PR records the results and updates SECURITY.md.
3. A separate **CA-MS-03 internal engineering GO** may then be issued, limited to the F-1 scope and conditions.
4. Owner seeks a qualified security reviewer (needed to start CA-MS-04) and a licensing reviewer or counsel, with the appointment evidence in [register §3](authority-register.md#appointment-requirements).
5. Stage 2 dispositions are recorded as each reviewer is appointed and reviews.
6. A separate documentation change promotes the approved CA-PAD decisions into ADR files, as the decision register requires ([dispositions §7](dispositions.md)).

## <a id="invariants"></a>4. Invariants for this change

- Documentation only: Markdown under `docs/`. No product source, contract, migration, deployment, CI workflow, branch protection, licence file, inventory, repository setting, visibility or author configuration changed.
- No issue closed; PR #14 unchanged at `890a03d`; all tags, archived evidence, candidate `7796c08` and its manifest preserved.
- D12 locked; T1–T7 and S1–S2 unchanged; CA-DEC-006 Proposed; no K1–K4 or independent evaluation.
- No reviewer or evaluator appointed; no account created; no AI provider or route activated; no dependency admitted; CA-MS-02, 03 and 04 not begun.
