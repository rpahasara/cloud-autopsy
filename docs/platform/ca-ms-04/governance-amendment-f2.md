# F-2: staged assurance amendment

**Status: APPROVED WITH AMENDMENTS by the product owner (2026-12-10); NOT YET EFFECTIVE.** F-2 becomes effective only when this record is integrated into `main` under a controlled-integration GO **and** the owner accepts that integration. Until then, every prerequisite in the current records applies unchanged, including the mandatory security-reviewer appointment before CA-MS-04 starts. F-2 amends the staged governance model recorded as F-1 in the [CA-MS-01 Stage 1 dispositions](../ca-ms-01/dispositions.md#f-1). The owner's disposition is in [§9](#disposition).

| Field | Value |
|---|---|
| Proposed in | Owner's "GO: CA-MS-04 governance amendment and security review preparation", 2026-12-10 (PR #58 at `4eb910d`) |
| Dispositioned in | Owner's "GO: Approve F-2 with amendments", 2026-12-10, against reviewed head `4eb910d9a737c257984a9e0203c8d9f61031cbdb` (CI run 48525991585, 8/8, verified by the owner) |
| Decided by | Ravindu Pahasara, product owner |
| Baseline | `main` at `b71e41c4e17cda7411453d38e69e585320d98f51` (CA-MS-03 integrated, PR #57) |
| Amends, on effect | The F-1 "Unchanged" clause on CA-MS-04; the CA-MS-04 prerequisite in the master roadmap; the Stage 2 blocker table; the CA-MS-01 blocker matrix; the authority register's staged-disposition analysis ([§7](#affected)) |
| Does not amend | CA-DEC-008, A-1, A-2, any CA-PAD or CA-DEC status, any gate, D12, T1–T7, S1–S2, the CA-P2-007c protocol, the tiered dependency policy |
| Prepared with | AI assistance (Claude). The AI system drafted this text; it does not approve it and is not an authority ([authority register](../ca-ms-01/authority-register.md)) |

## <a id="purpose"></a>1. Purpose

F-1 let CA-MS-03 start after Stage 1 without specialist appointments, under conditions, and kept the security-reviewer appointment as a hard prerequisite to *start* CA-MS-04. **The owner has decided not to require human specialist appointments before internal synthetic engineering.** F-2 implements that decision. It moves every human specialist gate to the point where the risk actually arrives: security acceptance of a control, real infrastructure integration, and external release. No specialist obligation is removed. Each stays attached to a named gate.

## <a id="tiers"></a>2. Three-tier assurance model (approved)

### <a id="tier-1"></a>2.1 Tier 1: internal engineering assurance

Applies only to internal engineering on synthetic data, mock provider APIs, synthetic fixtures, local disposable databases and disposable CI infrastructure. No real credential, provider account, external provider access, customer data, production data or production deployment is in scope.

| Element | Requirement |
|---|---|
| Architecture and technical review | **ChatGPT**, AI-assisted |
| Implementation and verification | **Claude**, AI-assisted |
| Additional adversarial security review | **DeepSeek**, AI-assisted |
| Review records | Each review is recorded in `docs/platform/<milestone>/reviews/` with the model, the date, the baseline, the repository access given and the limitations. It is labelled **AI-assisted**, never "independent" or "specialist". Each finding gets a written disposition using the [seven-way classification](reviews/CA-AIR-001-deepseek.md#classes), exact source references, the original reported severity and the reconciled severity |
| Agreement between models | Never treated as verification. Only a test, or a human specialist record, verifies |
| Automated security tests and CI | Every accepted control has an automated test in this repository's CI that fails if the control is removed. A control without such a test is recorded as "designed, not verified" |
| Owner-controlled engineering acceptance | The owner records an explicit, dated **engineering acceptance (F-2 Tier 1)** per work package or milestone. It is not security acceptance, not specialist acceptance and not a release-gate decision |

**AI systems remain AI-assisted reviewers, not independent approval authorities.** None counts towards an independence requirement.

**Risk limits under Tier 1 (existing limits retained):**
1. The owner may accept documented **Low and Medium** residual risks, as A-1 already allows, provided no mandatory control, independent review or release gate is waived.
2. **High or Critical** residual risks cannot be accepted by the owner alone. Each is fixed and verified by a test, or the affected capability stays unused and blocked, or the risk stays open as a blocker until the independent risk acceptance authority (unappointed) records an acceptance.
3. An AI system's severity rating is an input to the owner's classification, not a decision.

### <a id="tier-2"></a>2.2 Tier 2: real infrastructure integration

Applies to any work that uses a real cluster, cloud account, credential, provider API, external network endpoint, customer data or AI route. **F-2 authorizes none of it.** Each integration needs, before it starts:
1. a separate owner GO naming the integration, the account or cluster, and the data involved;
2. an explicit credential decision (CA-PAD-009 security acceptance) and, where data leaves the platform, a data-egress decision (CA-DEC-004 and CA-OD-004);
3. verified scope restrictions (least-privilege templates, denied-write and denied-secret tests, CA-PRQ-ACQ-005) and verified runtime boundaries (the CA-MS-04 adapter sandbox and network isolation, security-accepted);
4. every applicable specialist prerequisite recorded as satisfied, or recorded as blocking. **No silent waiver:** a prerequisite can be deferred only by an explicit owner disposition that names the later gate where it binds, and that gate is kept.

### <a id="tier-3"></a>2.3 Tier 3: external and commercial assurance

1. Genuinely independent specialist reviews remain mandatory at every gate that requires them: security, licensing, independent architecture, database and privacy, evaluation, risk acceptance, legal and external penetration testing ([authority register §2](../ca-ms-01/authority-register.md#independent-roles)).
2. **AI systems are not independent reviewers and not approval authorities.**
3. No independent certification, security acceptance, verified tenant isolation or commercial security readiness is claimed on the strength of Tier 1 assurance.

## <a id="statuses"></a>3. Separate statuses

Every milestone and capability record uses these statuses separately. None implies another.

| Status | Meaning | Recorded by | Implies |
|---|---|---|---|
| **Internal engineering completed** | Synthetic-only implementation done, tests pass in CI, findings dispositioned, owner engineering acceptance (F-2 Tier 1) recorded | Owner | Nothing about security acceptance, real infrastructure or release |
| **Security acceptance outstanding** / **security-accepted** | Whether the specialist acceptances that apply to the milestone are recorded | Named specialists; owner confirms | Security-accepted is required before Tier 2 or Tier 3 use of the capability |
| **Real infrastructure integration authorized** | A separate Tier 2 GO for a named integration, with its prerequisites recorded | Owner, after the Tier 2 prerequisites | Nothing about external deployment |
| **External deployment authorized** | A Tier 3 release decision for a named deployment | Owner, after the Tier 3 specialist gates | — |

## <a id="future"></a>4. Synthetic-only engineering for later milestones

To avoid a recurring internal engineering blocker, **later milestones may receive separately authorized, synthetic-only internal engineering GOs without a human specialist appointment**. This includes developing provider adapters against mock APIs, synthetic fixtures and disposable local test infrastructure (for example the internal-engineering part of CA-MS-05 to CA-MS-07).

- **F-2 does not itself authorize any milestone.** Each needs its own GO, which states the synthetic-only scope.
- **"Internal engineering completed" for CA-MS-04 does not block later synthetic development.** Later synthetic engineering may start on its own GO while CA-MS-04 security acceptance is outstanding.
- What *is* blocked until the applicable specialist acceptances are recorded: real cloud credentials, external provider access, customer data, production deployment, and any reliance on a CA-MS-04 control as security-accepted. A later milestone may be "internal engineering completed" and still "real infrastructure integration not authorized".
- The dependency of CA-MS-05 onwards on CA-MS-04 is read per status: synthetic engineering depends on CA-MS-04 **internal engineering**, and Tier 2 work depends on CA-MS-04 **security acceptance**.

## <a id="prerequisite"></a>5. Prerequisite amendment

On effect, F-2 replaces the CA-MS-04 clause of F-1 with:

> **CA-MS-04 under F-2.** CA-MS-04 may receive a **separate internal engineering GO** for synthetic-only work under Tier 1, without a prior human specialist appointment. Without that GO, CA-MS-04 does not start. CA-MS-04 can reach **"internal engineering completed"** under Tier 1. It is **security-accepted** only when the security reviewer records the acceptances listed in [§6](#kept), and the database and privacy specialist records CA-DEC-005, unless the owner explicitly defers an item to a named later gate where it stays binding.

**Conditions** (all must hold for any Tier 1 GO):
1. contract profiles 1–5, rule profiles 1–4 and migrations 0001–0011 preserved byte-identically; schema changes only as new additive migrations;
2. dependencies and tools only under the [tiered dependency policy](../ca-ms-01/dependency-policy.md) and the categories in [§5.1](#dependency-categories);
3. no real infrastructure credential, cloud account, external provider access or AI integration in the product;
4. no customer or production data, no production deployment;
5. CI workflow and branch-protection changes only by a separate, explicit owner approval naming the change;
6. no claim that a control is independently verified or security-accepted;
7. every High or Critical finding handled as in [§2.1](#tier-1);
8. repository actions X-1 to X-6 stay unexecuted unless separately authorized.

### <a id="dependency-categories"></a>5.1 Dependency and tool categories

The tiered dependency policy is preserved. F-2 distinguishes four uses, each with its own approval:

| Category | Scope | Approval needed |
|---|---|---|
| **E-1 Provisional tool evaluation** | Running a tool in a disposable synthetic environment (a scratch CI job or a disposable local VM), never on `main`'s required checks, never shipped, no repository secret, results recorded as evaluation evidence only | Owner approval naming the tool and version; and, if the policy requires a specialist for the tool's tier, the narrow exception in [§5.2](#exception) |
| **E-2 Approved internal development-tool use** | Use in CI or development (tier T7 `build-and-test` or `ci-only`), not shipped | As the policy's T7 row: owner; security reviewer for anything with network access; licence classification recorded (`pending` allowed only for permissive licences while unshipped) |
| **E-3 Runtime dependency admission** | Imported or executed by the product at runtime (T1 to T6) | As the policy's tier rows, unchanged: owner plus security reviewer, and licensing reviewer where the policy says so |
| **E-4 Distribution of shipped third-party components** | Any component in a shipped artifact | Licence review by the licensing reviewer before shipping; NOTICE obligations; D2. Unchanged |

TR-01 to TR-07 ([requests](dependency-requests.md)) remain requests until each is dispositioned. No licensing obligation is waived.

### <a id="exception"></a>5.2 Proposed narrow evaluation exception (for owner review; not approved)

*Status note (2026-12-11): the text below is the proposal as approved on 2026-12-10, kept unchanged. X-EVAL was later approved as a restricted framework, and condition 2 was amended by [§5.3](#b12-amendment).*

Where the policy requires a specialist approval that would prevent E-1 evaluation, the owner may approve **X-EVAL**: a tool evaluated under E-1 without that specialist's prior approval, if all of the following hold:
1. the environment is disposable and holds only synthetic data, with no repository secret, no cloud credential and no write token;
2. the tool's licence is classified, and copyleft or unknown licences are excluded unless the licensing reviewer has approved them;
3. network access is limited to the tool's own advisory or download endpoints, named in the approval;
4. the tool is pinned by exact version and artifact hash, digest or commit SHA;
5. its results are recorded as evaluation evidence, never as approval, and the tool is not added to required checks;
6. adopting the tool under E-2, E-3 or E-4 still needs the full approval for that category.

X-EVAL waives no licensing obligation and approves no tool.

### <a id="b12-amendment"></a>5.3 Restricted amendment to X-EVAL condition 2 (owner, 2026-12-11; B-12)

The owner disposed of blocker B-12 in the GO "CA-MS-04 restricted licence exception and DeepSeek follow-up" (2026-12-11). Condition 2 above is amended for **evaluation only**:

> Evaluation-only execution of separately licensed security tools containing identified MPL, LGPL, GPL and Creative Commons components is permitted, where the actual licences permit the intended activity and their applicable conditions are satisfied.

This is a narrow internal engineering policy exception. It is not a waiver of copyright or licensing obligations, and it is not dependency admission. It holds only while all of the following hold:

1. E-1 disposable evaluation only;
2. no runtime product dependency is admitted;
3. no third-party binary, library or tool image is redistributed;
4. nothing is incorporated into shipped Cloud Autopsy artifacts;
5. the project's licensing position is not modified;
6. no unknown or unidentified licence is approved;
7. licence notices and applicable attribution requirements are preserved;
8. no new mandatory CI dependency is introduced;
9. no actual customer data or credentials are used;
10. no independent legal or specialist acceptance is claimed.

**How it is enforced.** The evaluation gate ([`tools/tool_eval/evaluate.py`](../../../tools/tool_eval/evaluate.py), policy in [`tools.json`](../../../tools/tool_eval/tools.json) `evaluation_exception`) keeps three outcomes apart: `execution_permitted` (every component under the normal permitted list), `evaluation_permitted_under_exception` (some component needs an identified licence from the exception list: MPL-2.0, LGPL-2.1, GPL-2.0, CC-BY-4.0, CC-BY-SA-4.0) and a refusal. The exception applies only in the `e1-evaluation` scope; any other scope is refused (`refused:scope`). Unknown licences, an unlisted licence, a wrong identity, a mismatched hash and version drift are refused in every scope, and the refusal tests are retained ([`test_tool_eval.py`](../../../tools/supply_chain/test_tool_eval.py)). The licence gate is not disabled.

**Why the activity is permitted by the licences themselves.** The tools are run unmodified, internally, on disposable runners, and are not distributed. MPL-2.0, LGPL-2.1 and GPL-2.0 attach their source and notice obligations to distribution or modification, not to running the program. The CC-BY and CC-BY-SA components are documentation files inside Go modules; their conditions attach to sharing that material, which does not happen. This is an engineering reading, not legal advice (condition 10).

**What it does not cover.** A component whose licence is not identified, or whose licence class is outside the four named families, stays blocked: the public-domain dedication of `github.com/xi2/xz` (bundled in Syft) needed its own owner ruling. *Later (2026-12-11): the owner approved that one component, at that exact version, for evaluating Syft 1.57.2 only; see the table below and [tool evaluation §6.7](tool-evaluation-record.md#b12-tr05).* No other public-domain dedication or unidentified licence is covered. Admission under E-2, E-3 or E-4 still needs the full approval for that category (condition 6 of §5.2).

## <a id="kept"></a>6. Obligations kept, and where they bind

| Obligation | Before F-2 | Under F-2 |
|---|---|---|
| Security-reviewer appointment | Prerequisite to start CA-MS-04 | Prerequisite to **security-accept** CA-MS-04 and to **authorize** any Tier 2 work (CA-MS-05 to 07 real integration and later). Not a prerequisite for Tier 1 GOs |
| Security acceptance of the CA-PAD-008 sandbox | CA-MS-04 acceptance; CA-MS-05 to 07 | Unchanged |
| Security acceptance of CA-PAD-009 credentials | Before any real credential | Unchanged |
| Security acceptance of CA-PAD-010 and CA-DEC-004 | Before any AI route or egress | Unchanged |
| D3, D5, D6, D9, D10 security acceptance | CA-MS-04 acceptance | Unchanged |
| CA-DEC-005 with the database and privacy specialist | CA-MS-04 purge acceptance | Unchanged |
| Licensing review | Before admission or shipping, per tier | Unchanged (E-2 to E-4) |
| CA-PRQ-PSEC-001 threat model "reviewed by the named security reviewer" | CA-MS-04 acceptance | Unchanged. AI-assisted review is interim evidence, not the review |
| Independent High-risk acceptance authority | Any High residual risk | Unchanged; stated explicitly for Critical |
| CA-MS-01 Stage 2 | Outstanding | Unchanged: outstanding |
| CA-DEC-008 | Partial owner-role disposition | Unchanged: not accepted in its entirety |
| S-03-01 to S-03-12 | Open for specialist review | Unchanged |
| CA-MS-02, D12, T1–T7, S1–S2, CA-DEC-006, CA-REL-4 independent evaluation | As recorded | Unchanged |

## <a id="affected"></a>7. Records affected on effect

| Record | Current text or rule | Effect on integration and acceptance |
|---|---|---|
| [F-1 §5.1](../ca-ms-01/dispositions.md#f-1) "Unchanged" clause | CA-MS-04 keeps its mandatory security-reviewer prerequisite | Replaced by [§5](#prerequisite). A dated addendum records this; the original text is kept |
| [Stage 2 blockers §6](../ca-ms-01/dispositions.md#stage-2), first row | Reviewer appointment blocks CA-MS-04 and every later milestone | Blocks CA-MS-04 security acceptance and every Tier 2 authorization; not Tier 1 GOs |
| [CA-MS-01 blocker matrix](../ca-ms-01/README.md#blockers) | CA-MS-04 "Required to start" | "Required to security-accept"; real-integration rows gain "Required to authorize" |
| [Authority register §4 and §5](../ca-ms-01/authority-register.md#staged-disposition) | "CA-MS-04 keeps 'security reviewer named' as a hard prerequisite" | Superseded for Tier 1 engineering only; the AI rule in the register's preamble is unchanged |
| [MASTER-ROADMAP CA-MS-04](../../product/MASTER-ROADMAP.md#ca-ms-04) prerequisites | Security reviewer named (mandatory) | Tier 1 GO for engineering; reviewer for security acceptance |
| MASTER-ROADMAP CA-MS-05 onwards | Depend on CA-MS-04 | Read per status ([§4](#future)) |
| A-1 | Owner may accept Low and Medium risks | Unchanged; High and Critical excluded |
| A-2, CA-DEC-008 | Independent roles unappointed; partial disposition | Unchanged |
| CA-PAD-003 dependency framework | Admission approvals by tier | Unchanged; [§5.1](#dependency-categories) adds use categories, and X-EVAL is proposed only |
| CA-PAD-008, 009, 010, 013 | Security acceptance pending | Unchanged |
| CA-P2-001 D3, D5, D6, D9, D10 | Pending security acceptance | Unchanged |
| R-09 (G-8) | Evaluate a secret scanner during CA-MS-04, subject to dependency and security review | Evaluation under E-1 (and X-EVAL if approved); adoption under E-2 |
| CA-PRQ-PSEC-001 and traceability PSEC-001 | Reviewed by the named security reviewer | Unchanged |
| Gates D, I, E, S1, S2 | Not passed | Unchanged |

## <a id="residual"></a>8. Residual risk of the amendment

| Risk | Effect | Mitigation |
|---|---|---|
| AI-assisted review misses a defect that a specialist would find | A flawed control is built on | Controls are not relied on for real data until security acceptance; tests make claims checkable |
| Correlated errors across models | Multi-model agreement looks like confirmation | Agreement is never verification |
| Rework after a later specialist review | Engineering effort lost | Additive migrations only; behaviour pinned by tests |
| Status drift ("internal engineering completed" read as "accepted") | Over-claiming | Four separate statuses ([§3](#statuses)), stated next to every status |
| Synthetic engineering accumulates on unaccepted foundations | Larger rework later | Accepted by the owner as the cost of not blocking internal work; Tier 2 cannot start before acceptance |
| Owner as sole decision-maker on Low and Medium | No second person on those calls | Unchanged from A-1; High and Critical excluded |

## <a id="disposition"></a>9. Owner disposition (2026-12-10)

| Item | Disposition |
|---|---|
| F-2 direction and the three-tier model | **Approved with amendments** |
| Amendment A: internal assurance | Human specialist appointments not required before internal synthetic engineering; ChatGPT for architecture and technical review, Claude for implementation and verification, DeepSeek for additional adversarial security review; automated security tests and CI; explicit owner engineering acceptance. AI systems remain AI-assisted reviewers, not authorities. Limits on High and Critical acceptance retained |
| Amendment B: later milestones | Synthetic-only engineering GOs without a specialist appointment may be given separately, including adapters against mock APIs; F-2 authorizes none; four separate statuses; no real credentials, external provider access, customer data or production deployment; specialist requirements kept at real security-acceptance, real-infrastructure and external-release gates |
| Amendment E: dependency governance | Tiered policy preserved; four use categories; a narrow synthetic-only exception proposed for owner review; TR-01 to TR-07 remain requests |
| Effect | Only after controlled integration of this record into `main` and owner acceptance |
| Not decided | X-EVAL ([§5.2](#exception)); TR-01 to TR-07; any CA-MS-04 GO |

Later dispositions (recorded here so the amendment and its conditions stay together):

| Date | Item | Disposition |
|---|---|---|
| 2026-12-11 | X-EVAL | Approved as a restricted framework (CA-MS-04 GO; [implementation record §2](implementation-record.md#f2)) |
| 2026-12-11 | B-12: X-EVAL condition 2 | **Restricted amendment approved** for E-1 evaluation of identified MPL, LGPL, GPL and CC components under ten conditions ([§5.3](#b12-amendment)). Not admission, not a licence waiver |
| 2026-12-11 | Public-domain dedication of `github.com/xi2/xz` `v0.0.0-20171230120015-48954b6210f8` (LICENSE blob `b56f2e6a2ca4e686c1a1a32d401fea5ff0ea6ab3`) | **Approved as that exact component, solely for E-1 evaluation of Syft 1.57.2**, under the same ten conditions. Classified as an identified public-domain dedication, not as CC0-1.0, the Unlicense or another standardized licence. No blanket permission for unidentified licences; no runtime admission, redistribution, shipped-dependency approval or legal acceptance (GO "CA-MS-04 final Syft evaluation and acceptance preparation", section A) |
| 2026-12-11 | nsjail 3.6 | Retained as the **preferred evaluated candidate** for future adapter containment. E-3 runtime admission **not approved**; D-01 outstanding ([exit matrix §6](exit-matrix.md#containment)) |
