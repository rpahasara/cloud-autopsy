# F-2: staged assurance amendment (proposed)

**Status: PROPOSED; NOT APPROVED; NOT EFFECTIVE.** This page proposes an amendment to the staged governance model recorded as F-1 in the [CA-MS-01 Stage 1 dispositions](../ca-ms-01/dispositions.md#f-1). It takes effect only if the product owner records an explicit F-2 disposition and that record is integrated into `main`. Until then, every prerequisite stated in the current records applies unchanged, including the mandatory security-reviewer appointment before CA-MS-04 starts.

| Field | Value |
|---|---|
| Source | Product owner's "GO: CA-MS-04 governance amendment and security review preparation", 2026-12-10 |
| Prepared for | Ravindu Pahasara, product owner |
| Baseline | `main` at `b71e41c4e17cda7411453d38e69e585320d98f51` (CA-MS-03 integrated, PR #57) |
| Amends, if approved | F-1 "Unchanged" clause on CA-MS-04; the CA-MS-04 prerequisite in the master roadmap; the Stage 2 blocker table; the CA-MS-01 blocker matrix ([§5](#affected)) |
| Does not amend | CA-DEC-008, A-1, A-2, any CA-PAD or CA-DEC status, any gate, D12, T1–T7, S1–S2, the CA-P2-007c protocol |
| Prepared with | AI assistance (Claude). The AI system drafted this proposal; it does not approve it and is not an authority ([authority register](../ca-ms-01/authority-register.md)) |

## <a id="purpose"></a>1. Purpose

F-1 let CA-MS-03 start after Stage 1 without the specialist appointments, under conditions. It kept the security-reviewer appointment as a hard prerequisite to *start* CA-MS-04. The owner intends to use AI-assisted security assurance during internal synthetic engineering instead of requiring a human specialist appointment before every implementation milestone.

F-2 makes that possible for CA-MS-04 synthetic internal engineering only. It does so by moving the human security-reviewer gate from the *start* of CA-MS-04 to the points where the risk actually arrives: security acceptance of CA-MS-04 controls, and the start of any real infrastructure integration. No specialist obligation is removed. Each one stays attached to a named gate.

## <a id="tiers"></a>2. Three assurance tiers

### <a id="tier-1"></a>2.1 Tier 1: internal engineering assurance

Applies only to internal engineering on synthetic data, local disposable databases and disposable CI infrastructure. No real credential, provider account, customer data, production data or external AI integration is in scope.

| Element | Requirement |
|---|---|
| AI-assisted architecture and security review | Each security-relevant work package is reviewed with AI assistance before owner engineering acceptance. The review record states the model, the date, the baseline reviewed, the repository access given and the limitations. It is labelled **AI-assisted**, never "independent" or "specialist" |
| Adversarial review by multiple models | Security-relevant designs and changes are reviewed by at least two AI systems from different providers or model families, prompted independently. Each finding gets a written disposition. Agreement between models is not treated as verification |
| Reproducible automated tests | Every accepted control has an automated test in this repository's CI that fails if the control is removed. A control without such a test is recorded as "designed, not verified" |
| Documented security findings | Findings and dispositions are recorded in `docs/platform/<milestone>/reviews/` with the seven-way classification used in [CA-AIR-001](reviews/CA-AIR-001-deepseek.md#classes) and exact source references |
| Owner-controlled engineering acceptance | The owner records an explicit, dated **engineering acceptance (F-2 Tier 1)** per work package. It is not security acceptance, not specialist acceptance and not a release-gate decision |

**Risk limits under Tier 1:**
1. The owner may accept documented **Low and Medium** residual risks, as A-1 already allows, provided no mandatory control, independent review or release gate is waived.
2. **High or Critical** residual risks cannot be accepted by the owner alone. Each one is either fixed and verified by a test, or the affected capability stays unused and blocked, or the risk stays open as a blocker until the independent risk acceptance authority (unappointed) records an acceptance.
3. An AI system's severity rating is an input to the owner's classification, not a decision.

### <a id="tier-2"></a>2.2 Tier 2: real infrastructure integration

Applies to any work that uses a real cluster, cloud account, credential, provider API, external network endpoint, customer data or AI route. **F-2 authorizes none of it.** Each integration needs, before it starts:
1. a separate owner GO naming the integration, the account or cluster, and the data involved;
2. an explicit credential decision (CA-PAD-009 security acceptance) and, where data leaves the platform, a data-egress decision (CA-DEC-004 and CA-OD-004);
3. verified scope restrictions (least-privilege templates, denied-write and denied-secret tests, CA-PRQ-ACQ-005) and verified runtime boundaries (the CA-MS-04 adapter sandbox and network isolation, accepted by the security reviewer);
4. every applicable specialist prerequisite recorded as satisfied, or recorded as blocking. **No silent waiver:** a prerequisite can only be deferred by an explicit owner disposition that names the later gate where it binds, with that gate kept.

### <a id="tier-3"></a>2.3 Tier 3: external and commercial assurance

1. Genuinely independent specialist reviews remain mandatory at every gate that requires them today: security, licensing, independent architecture, database and privacy, evaluation, risk acceptance, legal and external penetration testing ([authority register §2](../ca-ms-01/authority-register.md#independent-roles)).
2. **AI systems are not independent reviewers and not approval authorities.** No AI output counts towards an independence requirement or substitutes for a reviewer of record.
3. No independent certification, security acceptance, verified tenant isolation or commercial security readiness is claimed on the strength of Tier 1 assurance.

## <a id="prerequisite"></a>3. Proposed prerequisite amendment

If approved, F-2 replaces the CA-MS-04 clause of F-1 with:

> **CA-MS-04 under F-2.** CA-MS-04 may receive a **separate internal engineering GO** for synthetic-only work under Tier 1, without a prior security-reviewer appointment. Without that GO, CA-MS-04 does not start. Under F-2, CA-MS-04 can reach **"engineering complete (F-2 Tier 1)"**. It reaches **"accepted"** only when the security reviewer records the acceptances listed in [§4](#kept), and the database and privacy specialist records CA-DEC-005, unless the owner explicitly defers an item to a named later gate where it stays binding.

**Conditions** (all must hold):
1. contract profiles 1–5, rule profiles 1–4 and migrations 0001–0011 preserved byte-identically; schema changes only as new additive migrations;
2. no new third-party dependency or external tool admitted except by a separate owner approval under the [dependency policy](../ca-ms-01/dependency-policy.md), with the licensing and security reviews the policy requires recorded as outstanding where they are unappointed;
3. no real infrastructure credential, cloud account, provider integration or AI integration activated;
4. no customer or production data;
5. CI workflow and branch-protection changes only by a separate, explicit owner approval naming the change;
6. no claim that a CA-MS-04 control is independently verified or security-accepted;
7. every High or Critical finding handled as in [§2.1](#tier-1) rule 2;
8. repository actions X-1 to X-6 stay unexecuted unless separately authorized.

**Not authorized by F-2:** CA-MS-05, CA-MS-06, CA-MS-07 or any other real infrastructure integration; CA-MS-02; any independent evaluation; any appointment.

## <a id="kept"></a>4. Obligations kept, and where they bind

| Obligation | Today | Under F-2 |
|---|---|---|
| Security-reviewer appointment | Prerequisite to start CA-MS-04 | Prerequisite to **accept** CA-MS-04 and to **start** CA-MS-05, CA-MS-06, CA-MS-07 and any Tier 2 work |
| Security acceptance of the CA-PAD-008 sandbox | CA-MS-04 acceptance; CA-MS-05 to 07 | Unchanged |
| Security acceptance of CA-PAD-009 credentials | Before any real credential | Unchanged; also a CA-MS-05 start prerequisite |
| Security acceptance of CA-PAD-010 and CA-DEC-004 | Before any AI route or egress | Unchanged |
| D3, D5, D6, D9, D10 security acceptance | CA-MS-04 acceptance | Unchanged |
| CA-DEC-005 with the database and privacy specialist | CA-MS-04 purge acceptance | Unchanged |
| Licensing review of any new tool or dependency | Before admission or shipping, per tier | Unchanged |
| CA-PRQ-PSEC-001 threat model "reviewed by the named security reviewer" | CA-MS-04 acceptance | Unchanged. The Tier 1 AI-assisted review is recorded as interim evidence, not as the review |
| Independent High-risk acceptance authority | Any High residual risk | Unchanged; extended explicitly to Critical |
| CA-MS-01 Stage 2 | Outstanding | Unchanged: outstanding |
| CA-DEC-008 | Partial owner-role disposition | Unchanged: not accepted in its entirety |
| CA-MS-02, D12, T1–T7, S1–S2, CA-DEC-006, CA-REL-4 independent evaluation | As recorded | Unchanged |

## <a id="affected"></a>5. Decisions and prerequisites affected

| Record | Current text or rule | Effect if F-2 is approved |
|---|---|---|
| [F-1 §5.1](../ca-ms-01/dispositions.md#f-1) "Unchanged" clause | CA-MS-04 keeps its mandatory security-reviewer prerequisite | Replaced by [§3](#prerequisite); the reviewer gate moves to CA-MS-04 acceptance and Tier 2 starts |
| [Stage 2 blockers §6](../ca-ms-01/dispositions.md#stage-2), first row | Reviewer appointment blocks CA-MS-04 and every later milestone | Blocks CA-MS-04 acceptance and CA-MS-05 onwards; not CA-MS-04 Tier 1 engineering |
| [CA-MS-01 blocker matrix](../ca-ms-01/README.md#blockers) | CA-MS-04 "Required to start" | "Required to accept"; CA-MS-05 to 07 gain "Required to start" |
| [Authority register §4 and §5](../ca-ms-01/authority-register.md#staged-disposition) | "CA-MS-04 keeps 'security reviewer named' as a hard prerequisite" | Superseded for CA-MS-04 engineering only; the AI rule in the register's preamble is unchanged |
| [MASTER-ROADMAP CA-MS-04](../../product/MASTER-ROADMAP.md#ca-ms-04) prerequisites | Security reviewer named (mandatory) | Tier 1 GO for engineering; reviewer for acceptance |
| MASTER-ROADMAP CA-MS-05, 06, 07 | Depend on CA-MS-04 | Also depend explicitly on CA-MS-04 **security acceptance** and the reviewer appointment, not on engineering completion alone |
| A-1 | Owner may accept Low and Medium risks | Unchanged; F-2 states that High and Critical are excluded |
| A-2, CA-DEC-008 | Independent roles unappointed; partial disposition | Unchanged |
| CA-PAD-003 dependency framework | Admission approvals by tier | Unchanged; F-2 adds no admission authority |
| CA-PAD-008, 009, 010, 013 | Security acceptance pending | Unchanged |
| CA-P2-001 D3, D5, D6, D9, D10 | Pending security acceptance | Unchanged; CA-MS-04 may prepare designs and synthetic implementations, not dispose of them |
| R-09 (G-8) | Evaluate a secret scanner during CA-MS-04, subject to dependency and security review | Evaluation may run under Tier 1; admission stays subject to the policy |
| CA-PRQ-PSEC-001 and traceability PSEC-001 | Reviewed by the named security reviewer | Unchanged; not met by Tier 1 |
| Gates D, I, E, S1, S2 | Not passed | Unchanged |

## <a id="residual"></a>6. Residual risk of the amendment

| Risk | Effect | Mitigation |
|---|---|---|
| AI-assisted review misses a defect that a specialist would find | A flawed control is built on | Controls are not relied on for real data until Tier 2 acceptance; tests make every claim checkable; specialist review still precedes acceptance |
| Correlated errors across models | Multi-model agreement looks like confirmation | Agreement is never verification; only a test or a human specialist record verifies |
| Rework after a later specialist review | Engineering effort lost | Bounded: additive migrations only, every behaviour pinned by tests |
| Status drift ("engineering complete" read as "accepted") | Over-claiming | Distinct status words; every lifecycle document keeps "not security-accepted" next to the status |
| Owner as sole decision-maker on Low and Medium | No second person on those calls | Unchanged from A-1; High and Critical excluded |

## <a id="disposition"></a>7. Owner disposition requested

| Item | Options |
|---|---|
| F-2 as written | Approve; approve with changes; reject |
| CA-MS-04 Tier 1 internal engineering GO | Separate decision after F-2 is integrated; not requested here |
