# CA-MS-01 owner decisions CA-OD-001 to 008 (decision records, proposed)

**Status: DISPOSITIONED (2026-12-09); integrated (PR #56, `e98b59e`).** The product owner approved all eight decisions in the CA-MS-01 Stage 1 GO; the dispositions and their conditions are recorded in the [Stage 1 dispositions](dispositions.md) and in each record's response line below. The recommendations below are kept as written. Originally each record was a proposal; the response fields were empty until the owner recorded a disposition ([OWNER-DECISIONS §1.1](../../product/OWNER-DECISIONS.md)). The proposals themselves are defined in [OWNER-DECISIONS](../../product/OWNER-DECISIONS.md); these records add the authority, conditions, blocked milestones and residual risk the GO asked for.

Common to every record:
- an approval **does not** start a milestone, create or fund an account, activate an AI provider, change a repository setting, licence file or visibility, or close an issue or PR;
- the product owner is the accountable authority for product direction ([authority register](authority-register.md)); where a specialist authority is also needed, it is named, and the owner's approval is recorded as **conditional** until that authority records its own disposition.

| ID | Subject | Recommended disposition | Owner approval alone sufficient? | Blocks |
|---|---|---|---|---|
| [CA-OD-001](#ca-od-001) | AWS, then Azure, then GCP | Approve | Yes | CA-MS-06, 07, 14 ordering; CA-PAD-019 |
| [CA-OD-002](#ca-od-002) | Proprietary commercial core | Approve as preferred direction, conditional on legal and licensing review | **No**: direction only; the licence and distribution decision (CA-P2-001/D2) needs the licensing reviewer | CA-FEAT-FND-003, CA-REL-2 |
| [CA-OD-003](#ca-od-003) | No customer data for model training by default | Approve | Yes, as policy; contract terms with providers need legal review later | CA-MS-17, any AI route |
| [CA-OD-004](#ca-od-004) | Tenant-specific AI route authorization plus platform security approval | Approve | Yes, as policy; it adds a control and weakens none. Each route still needs CA-DEC-004 security approval | CA-MS-17 |
| [CA-OD-005](#ca-od-005) | Single-tenant (self-hosted or dedicated) initial deployments | Approve | Yes | CA-REL-2 to 4 deployment planning; CA-PAD-014 |
| [CA-OD-006](#ca-od-006) | AU4 Labs-controlled sandbox accounts with layered spending controls | Approve as architectural direction | Yes for direction; every account activation needs its own GO | CA-MS-06, 07, 14 (V3 validation) |
| [CA-OD-007](#ca-od-007) | Preserve PR #14 unchanged | Approve | Yes | Nothing; record clarity |
| [CA-OD-008](#ca-od-008) | Adopt the master roadmap as the living product plan | Approve, with the conditions below | Yes | Every milestone GO after CA-MS-01 |

## <a id="ca-od-001"></a>CA-OD-001 Provider integration order

- **Recommended disposition:** approve AWS first (CA-MS-06), Azure second (CA-MS-07), GCP third as an optional capability (CA-MS-14, CA-REL-5). Kubernetes stays the first adapter (CA-MS-05).
- **Rationale:** AWS and Azure together cover the likely design-partner estates; GCP is not needed to prove the multi-cloud wedge. The market share claim is a hypothesis to test in discovery, not a fact.
- **Alternatives:** Azure first (if early partners are Microsoft-standardized); AWS only (smaller MVP, but not multi-cloud); all three at once (too much adapter work before validation).
- **Security implications:** none by itself. Each adapter brings its own credential and permission design under CA-PAD-009.
- **Authority:** product owner. **Conditions:** revisit if discovery shows a different partner mix. **Residual risk:** ordering based on an untested market hypothesis (CA-OQ-002).
- **Does not authorize:** any provider SDK, adapter work or cloud account.
- **Owner response:** **Approved**. Date: 2026-12-09. Reviewed head `1e61ee1`. Record: [Stage 1 dispositions](dispositions.md#owner-decisions).

## <a id="ca-od-002"></a>CA-OD-002 Proprietary commercial core

- **Recommended disposition:** approve a proprietary commercial core as the **preferred direction**, conditional on qualified legal and licensing review. The binding licence and distribution decision is CA-P2-001/D2, prepared in the [licensing package](licensing-distribution.md).
- **Rationale:** dedicated and self-hosted commercial distribution, with an option for open SDKs later, matches the roadmap and keeps the core's commercial value.
- **Alternatives:** open core; source-available (for example BUSL or a custom licence); fully open source with a paid service. Trade-offs are in the [licensing package](licensing-distribution.md#options).
- **Security implications:** none directly. Distribution model affects copyleft obligations of future dependencies (AGPL, MPL, LGPL).
- **Authority:** product owner for direction; **licensing reviewer (unappointed)** and legal counsel for the licence decision. **Owner approval alone is not sufficient** for D2.
- **Residual risk:** the repository and its full history are already public without a licence file; see the [licensing package](licensing-distribution.md#public-history).
- **Does not authorize:** a `LICENSE` file, licence headers, visibility change or contributor agreement.
- **Owner response:** **Approved (preferred proprietary commercial direction only; final licensing subject to qualified review)**. Date: 2026-12-09. Reviewed head `1e61ee1`. Record: [Stage 1 dispositions](dispositions.md#owner-decisions).

## <a id="ca-od-003"></a>CA-OD-003 No customer data for model training by default

- **Recommended disposition:** approve. Customer data (evidence, results, reports, prompts, responses) is never used to train, fine-tune or evaluate any model, by AU4 Labs or any model provider, without the tenant's specific written agreement.
- **Rationale:** a precondition for enterprise trust and consistent with CA-DEC-004's no-training terms.
- **Alternatives:** opt-out training (weaker trust, regulatory exposure); allowing aggregate anonymized use (anonymization claims are hard to verify).
- **Security implications:** reduces data-exposure surface; requires contractual no-training and retention terms with every external provider.
- **Authority:** product owner. Provider contract terms later need legal review. **Residual risk:** enforcement depends on provider contracts and audit (CA-OQ-006).
- **Owner response:** **Approved**. Date: 2026-12-09. Reviewed head `1e61ee1`. Record: [Stage 1 dispositions](dispositions.md#owner-decisions).

## <a id="ca-od-004"></a>CA-OD-004 Tenant-specific external AI route authorization

- **Recommended disposition:** approve. An external model route is active for a tenant only when a platform-level CA-DEC-004 data-egress and security approval exists for the route **and** that tenant's administrator has authorized it. Default: local models only, or no AI.
- **Rationale:** platform approval decides that a route is safe to offer; tenant approval decides that this customer accepts it. Neither substitutes for the other.
- **Alternatives:** platform approval only (customers cannot refuse a route); tenant approval only (no central security bar).
- **Security implications:** strictly adds a control. It does not satisfy CA-DEC-004, which needs the security reviewer.
- **Authority:** product owner for the policy. Each route remains **blocked** until the security reviewer (unappointed) approves it under CA-DEC-004.
- **Owner response:** **Approved**. Date: 2026-12-09. Reviewed head `1e61ee1`. Record: [Stage 1 dispositions](dispositions.md#owner-decisions).

## <a id="ca-od-005"></a>CA-OD-005 Single-tenant or dedicated initial deployments

- **Recommended disposition:** approve. Private alpha, paid pilots and the minimum commercial release (CA-REL-2 to 4) run as customer self-hosted or AU4 Labs dedicated deployments, one customer per deployment and cloud account. Shared multi-tenant SaaS is an optional later capability with its own isolation gate (CA-MS-18, CA-REL-5).
- **Rationale:** avoids cross-tenant leakage risk (CA-PRISK-003) before value is proven; the schema still carries a tenant key from CA-MS-03.
- **Alternatives:** multi-tenant SaaS first; self-hosted only. See CA-PAD-014.
- **Security implications:** lower blast radius; more deployments to patch, monitor and secure.
- **Authority:** product owner. **Residual risk:** operational cost per customer (CA-OQ-007).
- **Owner response:** **Approved**. Date: 2026-12-09. Reviewed head `1e61ee1`. Record: [Stage 1 dispositions](dispositions.md#owner-decisions).

## <a id="ca-od-006"></a>CA-OD-006 AU4 Labs-controlled sandbox accounts

- **Recommended disposition:** approve as architectural direction: V3 validation of each cloud adapter uses AU4 Labs-owned sandbox accounts with synthetic workloads only, least-privilege adapter identities and layered spending controls (budgets and alerts, low quotas, region, service and size restriction policies, mandatory tagging with automated cleanup, teardown after each run, daily cost review by a named owner, a documented manual shutdown).
- **Rationale:** budgets alone cannot cap spend because billing data lags; layered controls reduce, not eliminate, overspend risk (CA-PRISK-023).
- **Alternatives:** customer or partner accounts (data and liability exposure); emulators only (cannot validate real permissions and APIs).
- **Security implications:** sandbox credentials must never be production credentials, and must be short-lived where possible (CA-PAD-009).
- **Authority:** product owner for direction. **Each account creation, funding and activation needs its own separate GO** naming the account, owner, ceiling and controls.
- **Does not authorize:** creating, funding or activating any account. None exists.
- **Owner response:** **Approved (architectural direction and layered spending controls; account activation requires a separate GO)**. Date: 2026-12-09. Reviewed head `1e61ee1`. Record: [Stage 1 dispositions](dispositions.md#owner-decisions).

## <a id="ca-od-007"></a>CA-OD-007 Preserve PR #14 unchanged

- **Recommended disposition:** approve. PR #14 and branch `eval/heldout-authoring-kit` stay at `890a03d`, open and in draft; no automated or documentation process modifies, rebases or closes them. Its head is already reachable from `main` through PR #52 ([CA-MS-00 record](../ca-ms-00/README.md#matrix)). Closing it later is a separate explicit owner action.
- **Authority:** product owner. **Residual risk:** none beyond a long-open draft PR.
- **Owner response:** **Approved**. Date: 2026-12-09. Reviewed head `1e61ee1`. Record: [Stage 1 dispositions](dispositions.md#owner-decisions).

## <a id="ca-od-008"></a>CA-OD-008 Adopt the master roadmap as the living product plan

- **Recommended disposition:** approve [MASTER-ROADMAP](../../product/MASTER-ROADMAP.md) as the living product plan, on these conditions:
  1. adoption approves the release scopes (CA-REL-0 to 8), milestone order and dependency graph **as a plan**, not any milestone's start: each milestone still needs its own GO;
  2. adoption does not approve any CA-PAD or CA-DEC decision the roadmap cites; their dispositions are recorded separately;
  3. the roadmap is changed only by a documentation PR that cites the reason, under the [documentation lifecycle](../../product/README.md#documentation-lifecycle);
  4. CA-MS-02 stays a parallel track that blocks CA-MS-33 and CA-REL-4, not CA-REL-1 to 3.
- **Rationale:** a single plan makes GOs and status reporting consistent; conditions keep plan adoption from becoming implicit approval.
- **Alternatives:** keep the roadmap as a proposal and decide per milestone (no stable plan); adopt only CA-REL-0 and 1 for now (a narrower commitment; reasonable if the owner wants to revisit after the internal MVP).
- **Security implications:** none directly; the roadmap places CA-MS-04 (security foundation) before external data.
- **Authority:** product owner. **Blocks:** every milestone GO after CA-MS-01 references this plan.
- **Owner response:** **Approved**. Date: 2026-12-09. Reviewed head `1e61ee1`. Record: [Stage 1 dispositions](dispositions.md#owner-decisions).
