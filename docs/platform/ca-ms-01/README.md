# CA-MS-01 Governance and authority closeout: decision-preparation package

**Status: PREPARED FOR OWNER DISPOSITION. No decision in this package is approved.** CA-MS-01 is **not complete**: it is complete only when every required disposition is recorded, including those that need independent specialists who are not appointed. This package is documentation only.

| Field | Value |
|---|---|
| Milestone | [CA-MS-01](../../product/MASTER-ROADMAP.md#ca-ms-01), release CA-REL-0 |
| Features | CA-FEAT-FND-002, CA-FEAT-FND-003, CA-FEAT-FND-004, CA-FEAT-FND-005 |
| Requirements and obligations | CA-OBL-007, CA-OBL-008, CA-OBL-010; CA-PRQ-ENT-008; CA-SEC-011 ([TRACEABILITY](../../product/TRACEABILITY.md)) |
| Authorization | Owner's CA-MS-01 preparation GO, 2026-12-09: preparation and review of governance decisions only; no blanket approval and no satisfaction of specialist prerequisites |
| Baseline | `main` at `aa974a322ffcf7443008b85172512d93571514d2` |
| Branch | `docs/ca-ms-01-governance-preparation` |
| Risks addressed | [CA-PRISK-007](../../product/RISK-REGISTER.md), CA-PRISK-011 |

## Contents

| # | Deliverable | Record |
|---|---|---|
| 1 | Owner decisions CA-OD-001 to 007, and CA-OD-008 (master roadmap adoption) | [owner-decisions.md](owner-decisions.md) |
| 2 | Review of CA-PAD-001 to 021 | [architecture-decisions.md](architecture-decisions.md) |
| 3 | Historical decision disposition matrix (D1 to D11, CA-DEC-001 to 008) | [historical-decisions.md](historical-decisions.md) |
| 4, 5 | Approval authority register and specialist appointment requirements | [authority-register.md](authority-register.md) |
| 6 | Proposed charter amendment | [charter-amendment.md](charter-amendment.md) |
| 7 | Licensing and distribution package | [licensing-distribution.md](licensing-distribution.md) |
| 8 | Tiered dependency policy | [dependency-policy.md](dependency-policy.md) |
| 9 | Repository security and issue recommendations | [repository-security.md](repository-security.md) |
| 10 | Milestone dependency and blocker matrix | [§1](#blockers) |
| 11 | Owner approval checklist | [§2](#checklist) |
| 12 | Next steps toward CA-MS-03 | [§3](#next-steps) |

Also recorded in this change: **CA-MS-00 completion** (PR #55, merge commit `aa974a3`, push CI run 48272337423, owner acceptance in the CA-MS-01 GO), in MASTER-ROADMAP, FEATURE-CATALOG, CURRENT-STATE, TRACEABILITY, RISK-REGISTER, the product README and the [CA-MS-00 record](../ca-ms-00/README.md#completion).

## <a id="blockers"></a>1. Milestone dependency and blocker matrix (CA-REL-0 and CA-REL-1)

"Owner-clearable" blockers can be removed by owner dispositions alone. "Specialist" blockers need an appointment that does not exist.

| Milestone | Depends on | Owner-clearable blockers | Specialist blockers | Status |
|---|---|---|---|---|
| CA-MS-00 | — | — | — | **Completed** (PR #55) |
| CA-MS-01 | CA-MS-00 | CA-OD-001 to 008; owner-sufficient CA-PAD dispositions; owner roles (CA-DEC-008 part); charter amendment; D1, D4, D7 (upgrade owner), D11; dependency policy framework | Security reviewer; licensing reviewer (D2); independent architecture reviewer (D8, CA-DEC-002/003) | Decision package prepared; **dispositions outstanding** |
| CA-MS-02 | CA-MS-01 | — | 007c/D1 roles; 007c/D9 trusted PostgreSQL; S2 specialist acceptance; D12 lock | Blocked (parallel track; not started) |
| CA-MS-03 | CA-MS-01 | GO; CA-PAD-002, 003, 004, 005, 006, 008, 013 (tenant key) dispositioned | None for internal synthetic work, **if** the staged option (checklist F-1) is approved; otherwise all of CA-MS-01 | Blocked on CA-MS-01 |
| CA-MS-04 | CA-MS-01, CA-MS-03 | GO; CA-PAD-003 | **Security reviewer named** (hard prerequisite); CA-PAD-009 security acceptance | Blocked |
| CA-MS-05 | CA-MS-03, CA-MS-04 | GO | Via CA-MS-04 | Blocked |
| CA-MS-06 | CA-MS-03, CA-MS-04 | GO; CA-OD-006; sandbox account GO | Via CA-MS-04; SDK licence review | Blocked |
| CA-MS-07 | CA-MS-03, CA-MS-04, CA-MS-06 | GO; CA-OD-001; sandbox GO | Via CA-MS-04 | Blocked |
| CA-MS-08 to 11, 28, 29 | Chains through CA-MS-05 to 07 | GO; CA-PAD-012 (renderer, CA-MS-10); CA-PAD-015 (CA-MS-11) | Via CA-MS-04; renderer licence review | Blocked |
| CA-MS-12 (CA-REL-2) | All CA-REL-1 milestones | GO; CA-PAD-020 | D2 (licensing), legal review, security reviewer | Blocked |

Longest path unchanged: CA-MS-00 → 01 → 03 → 04 → 05 → … → 30 ([MASTER-ROADMAP](../../product/MASTER-ROADMAP.md)). The single binding constraint on that path after owner dispositions is the **security reviewer appointment** (CA-MS-04).

## <a id="checklist"></a>2. Owner approval checklist

Each line is a separate decision, recorded by ID. Ticking a line here is not a decision; the owner's written disposition is.

**A. Authorities**
- ☐ A-1: Confirm Ravindu Pahasara for product ownership, requirements authority, engineering leadership, architecture leadership, repository maintenance and dependency upgrade ownership, with the limits in the [register](authority-register.md#owner-roles); and whether the owner may accept Low and Medium risks.
- ☐ A-2: Record every role in [register §2](authority-register.md#independent-roles) as unappointed, and the gates they block as Blocked.

**B. Owner decisions** ([records](owner-decisions.md))
- ☐ B-1 CA-OD-001 ☐ B-2 CA-OD-002 (direction only) ☐ B-3 CA-OD-003 ☐ B-4 CA-OD-004 ☐ B-5 CA-OD-005 ☐ B-6 CA-OD-006 ☐ B-7 CA-OD-007 ☐ B-8 CA-OD-008 (roadmap adoption)

**C. Architecture decisions** ([review](architecture-decisions.md#summary)), each approve, amend, reject or defer
- ☐ C-1: Priority 1 owner-sufficient: CA-PAD-001, 002, 003 (framework), 004, 005 (A), 006, 008 (protocol), 013 (tenant key), 014, 021.
- ☐ C-2: Approve design direction, security acceptance pending: CA-PAD-009, 010.
- ☐ C-3: Priority 2 and 3: CA-PAD-011 (export-only), 012 (canonical document), 016 (rule format), 017 (direction), 018, 019; defer 007, 015, 020.

**D. Historical decisions** ([matrix](historical-decisions.md))
- ☐ D-1: Append dispositions: D1 superseded, D11 obsolete, D4 accepted, D7 upgrade owner confirmed.
- ☐ D-2: Record D2, D3, D5, D6, D8, D10 and CA-DEC-001 to 005, 007 as awaiting specialists; D9 deferred; CA-DEC-006 stays Proposed.

**E. Charter, licensing, dependencies**
- ☐ E-1: Approve, amend or defer [charter Amendment 1](charter-amendment.md).
- ☐ E-2: Record CA-P2-001/D2 as **deferred** until counsel or the licensing reviewer is appointed ([package](licensing-distribution.md)).
- ☐ E-3: Approve the [tiered dependency policy](dependency-policy.md) framework (no dependency admitted).

**F. Prerequisite change (needs explicit separate approval)**
- ☐ F-1: Approve the [staged CA-MS-01 disposition](authority-register.md#staged-disposition), allowing a CA-MS-03 GO after Stage 1 under the stated conditions. Without F-1, CA-MS-03 waits for all of CA-MS-01.

**G. Repository security and issues** ([recommendations](repository-security.md)), each separately
- ☐ G-1 R-07 private vulnerability reporting ☐ G-2 R-05 secret scanning ☐ G-3 R-06 push protection ☐ G-4 R-01 close #1 ☐ G-5 R-02 close #8 ☐ G-6 R-03 keep others open ☐ G-7 R-08 noreply email ☐ G-8 R-09 scanner in CA-MS-04

## <a id="next-steps"></a>3. Proposed next steps toward CA-MS-03

1. Owner records dispositions for checklist sections A to E (a documentation PR records them, appending to the original records).
2. Owner decides F-1. If approved, CA-MS-01 is recorded as **Stage 1 dispositioned, not complete**.
3. Owner seeks a qualified security reviewer and a licensing reviewer or counsel (appointment needs the evidence in [register §3](authority-register.md#appointment-requirements)). This is the binding constraint for CA-MS-04 and everything after.
4. Owner decides the repository security items (G), which add controls without code changes.
5. With F-1 and the Priority 1 dispositions, a separate CA-MS-03 GO can authorize: platform module layout and import boundaries (FND-007), queue (ENB-002), adapter protocol 0.1 with the Kubernetes collector as first adapter, resource identity and type registry 0.1, and tenant key columns — all synthetic, additive and byte-identical for existing contracts, rules and migrations.
6. CA-MS-04 starts only after a security reviewer is named.

## <a id="invariants"></a>4. Invariants for this change

- Documentation only: Markdown under `docs/`. No product source, contract, migration, deployment, CI workflow, branch protection, licence file or repository setting changed.
- No issue closed; PR #14 unchanged at `890a03d`; all tags, archived evidence, candidate `7796c08` and its manifest preserved.
- D12 locked; T1–T7 and S1–S2 unchanged; CA-DEC-006 Proposed; no K1–K4 or independent evaluation.
- No CA-OD, CA-PAD or CA-DEC decision accepted; no evaluator or reviewer appointed; no account created; no AI provider activated; CA-MS-02, 03 and 04 not begun.
