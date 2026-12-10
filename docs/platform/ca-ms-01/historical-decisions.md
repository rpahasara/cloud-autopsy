# CA-MS-01 historical decision disposition matrix (proposed)

**Status: DISPOSITIONED (2026-12-09); integrated (PR #56, `e98b59e`)** ([Stage 1 dispositions](dispositions.md#historical)): D1 superseded, D4 accepted, D7 partially disposed (upgrade owner only), D9 deferred, D11 obsolete, D2 deferred (E-2); D3, D5, D6, D8, D10 pending specialists; CA-DEC-001 to 007 unchanged (Proposed); CA-DEC-008 partial owner-role disposition. No historical gate is passed. Originally proposed: this matrix classifies the [CA-P2-001 decisions D1 to D11](../../phase2/ca-p2-001/decisions-required.md) and [CA-DEC-001 to 008](../../architecture/adr/README.md) against `main` at `aa974a3`. The matrix itself records no disposition. When the owner (and, where required, the named specialist) decides an item, a dated disposition is **appended** to the original record; the original text is never rewritten.

**Implementation is not approval.** That code exists, was merged under an owner GO and passes CI shows that an item was *implemented provisionally*. It does not retrospectively accept the decision, pass a gate, or satisfy a specialist review.

Classes:
- **P**: implemented provisionally; formal acceptance still required.
- **F**: requires formal acceptance; the owner can give it.
- **O**: made obsolete or superseded by later integrations; recommend recording it as such.
- **S**: requires specialist review before acceptance.
- **D**: must remain deferred.

## <a id="ca-p2-001"></a>1. CA-P2-001 decisions D1 to D11

| ID | Subject | Current state (evidence) | Class | Recommended action | Authority |
|---|---|---|---|---|---|
| D1 | Authorize CA-P2-001 and 002 as Phase 2 items, or a scoped Gate D deferral | Work proceeded as "bounded preparatory development under product-owner direction D1" ([002a](../../phase2/ca-p2-002/ca-p2-002a.md)) and later Phase 2 GOs; four integrations and PRs #50 to #55 landed | O | Append: superseded by the later owner GOs; **Gates D and I remain unpassed**; no retrospective Gate I approval | Owner |
| D2 | Product licence and distribution model | Undecided; no `LICENSE` file; repository public | S | Decide via the [licensing package](licensing-distribution.md) after the licensing reviewer is appointed | Owner + licensing reviewer |
| D3 | Python 3.13; pin exact patch | CI uses the floating `3.13` line; incident images pin `python:3.13.9-slim-trixie` by digest | P, S | Keep 3.13; defer exact-patch pinning to the first shipped artifact (CA-MS-04 or CA-MS-19) | Maintainer + security reviewer |
| D4 | Contracts layer standard-library only | Implemented: `src/cloud_autopsy/contracts` imports only the standard library; enforced by `supply_chain.py` | P, F | Owner may accept as architecture lead; CA-PAD-003's core tier keeps it | Owner |
| D5 | Packaging and hash-locked requirements | Implemented provisionally: hash-locked `requirements-db.txt` (CA-P2-003b-1); no `pyproject.toml` | P, S | Accept hash locks as policy ([dependency policy](dependency-policy.md)); lock-file tool and build backend need security review | Maintainer + security reviewer |
| D6 | Advisory and security services (pip-audit, Dependabot alerts, secret scanning, push protection) | Not enabled; dated manual OSV checks only ([CA-MS-00 security review](../ca-ms-00/README.md#security-review)) | S | Owner may separately authorize the GitHub settings ([repository security](repository-security.md)); tool adoption needs the security reviewer (CA-MS-04) | Security reviewer + owner |
| D7 | Name upgrade owner, licensing reviewer, security reviewer | Upgrade owner recorded as the product owner for most components, "Unassigned" for four; reviewers unappointed | F (upgrade owner), S (reviewers) | Confirm the owner as upgrade owner ([register §1](authority-register.md#owner-roles)); reviewers stay **Blocked** | Owner |
| D8 | Contract terms (canonical JSON, integer range, precision, limits) | Implemented provisionally as the "D8 direction" in CA-P2-002a to e | P, S | Needs the independent architecture reviewer; until then provisional | Independent architecture reviewer |
| D9 | Build provenance and signing | No shipped artifact exists | D | Remain deferred to CA-MS-04 (CA-FEAT-FND-006) | Security reviewer |
| D10 | Mutable runner label `ubuntu-24.04` for CI only | In use; recorded exception | P, S | Keep as recorded CI-only exception; acceptance needs the security reviewer; revisit when CI builds shipped artifacts | Security reviewer |
| D11 | Land code on the stacked branch line or on `main` | All Phase 2 work landed on `main` (integrations 1 to 4, PRs #50 to #55) | O | Append: obsolete; resolved by integration on `main` | Owner |

## <a id="ca-dec"></a>2. CA-DEC-001 to 008

All eight remain **Proposed** with no approval record.

| ID | Subject | Current state | Class | Recommended action | Authority |
|---|---|---|---|---|---|
| CA-DEC-001 | System boundary and allowed sources | Engine scope implemented with documented differences (`pods/log`, ConfigMaps by `resourceNames`; no Prometheus or Loki) ([Phase 1C addendum](../../architecture/phase1c/collection.md#as-implemented-2026-12-09)) | P, S | Keep for the engine; propose a successor for platform scope via CA-PAD-008 and 009; reconcile the differences with architecture and security reviewers | Architecture + security reviewers |
| CA-DEC-002 | Evidence store and provenance | PostgreSQL store, migrations 0001 to 0010, verify-on-read | P, S | Extended (not accepted) by CA-PAD-004 and 005; formal acceptance needs the architecture and database specialists | Independent architecture + database reviewers |
| CA-DEC-003 | Timestamp provenance and skew | `ca-time-interval/0.2`; numeric heuristics provisional | P, S | Accept only after clock-fixture benchmarking and architecture review | Independent architecture reviewer |
| CA-DEC-004 | Model boundary and data egress | Implemented as a restriction: synthesis disabled (`SYNTHESIS_MODES = ("disabled",)`) | P, S | Must stay Proposed with egress disabled; CA-PAD-010 and CA-OD-004 build on it | Security reviewer |
| CA-DEC-005 | Evidence lifecycle and replay after expiry | Not implemented (no purge or tombstones) | D, S | Defer to CA-MS-04 | Security + database/privacy reviewers |
| CA-DEC-006 | Evaluation and security gates | Proposed; governs CA-P2-007c thresholds | D | **Must remain Proposed** (GO restriction); revisit only with the evaluation reviewer under CA-MS-02 | Evaluation reviewer |
| CA-DEC-007 | Performance and capacity budgets | Not benchmarked | D, S | Defer to benchmarking with the evaluation reviewer | Evaluation reviewer |
| CA-DEC-008 | Accountability and approval authorities | This package prepares it ([authority register](authority-register.md)) | F (owner roles), S (independent roles) | Owner may confirm the owner roles (partial disposition); the ADR is **not** Accepted while independent roles are unappointed | Owner; independent roles when appointed |

## <a id="by-class"></a>3. Summary by class

| Class | Items |
|---|---|
| Implemented provisionally, formal acceptance required (P) | D3, D4, D5, D8, D10; CA-DEC-001, 002, 003, 004 |
| Owner can formally accept (F) | D4, D7 (upgrade owner); CA-DEC-008 (owner roles only) |
| Obsolete or superseded (O) | D1, D11 |
| Specialist review required (S) | D2, D3, D5, D6, D7 (reviewers), D8, D10; CA-DEC-001 to 005, 007, 008 (independent roles) |
| Must remain deferred (D) | D9; CA-DEC-005, 006, 007 |
