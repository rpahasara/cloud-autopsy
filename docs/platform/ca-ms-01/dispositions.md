# CA-MS-01 Stage 1 owner dispositions (record)

**Status: RECORDED AND INTEGRATED; STAGE 1 ACCEPTED (2026-12-09).** This page records the product owner's explicit Stage 1 dispositions. They took effect as recorded decisions when this record was integrated into `main` (PR #56, merge commit `e98b59e`, push run 48300795316) and the owner accepted Stage 1; the staged exception F-1 is effective. **CA-MS-01 is not complete:** Stage 2 specialist reviews are outstanding ([§6](#stage-2)).

| Field | Value |
|---|---|
| Source | Product owner's "GO: CA-MS-01 Stage 1 owner dispositions", 2026-12-09 |
| Decided by | Ravindu Pahasara, product owner, acting in the roles confirmed by A-1 |
| Date | 2026-12-09 |
| Reviewed package | PR #56 at `1e61ee17cf0b54079dc02cda0c255bebf76544f1` (CI run 48295302329, 8/8 passed, independently verified by the owner) |
| Baseline | `main` at `aa974a322ffcf7443008b85172512d93571514d2` |
| Scope | Governance dispositions only. **No milestone implementation, dependency admission, account, AI route, repository setting change, issue closure or author configuration change is authorized by this record.** |

**Common conditions** (apply to every row):
- every specialist condition and independent acceptance requirement attached to a decision in the [architecture review](architecture-decisions.md) and the [historical matrix](historical-decisions.md) is preserved;
- no historical gate (D, I, E, S1, S2) is retrospectively passed; D12 stays locked; T1–T7 and S1–S2 are unchanged; CA-DEC-006 stays Proposed;
- no AI system is an approval authority, and none is counted as an independent reviewer.

## <a id="authorities"></a>1. Authorities

| ID | Disposition | Scope and conditions | Authority |
|---|---|---|---|
| A-1 | **Approved** | Ravindu Pahasara confirmed for product ownership, requirements authority, engineering leadership, architecture leadership, repository maintenance and dependency upgrade ownership, with the limits in the [register](authority-register.md#owner-roles). The owner may accept documented **Low and Medium** residual risks within that authority, provided the acceptance does not waive a mandatory control, an independent review or a release gate | Owner |
| A-2 | **Approved** | Every independent role in [register §2](authority-register.md#independent-roles) recorded as unappointed; the gates that depend on them recorded as Blocked. No AI system is an independent approval authority. **CA-DEC-008: partial owner-role disposition only; the ADR is not Accepted** | Owner |

## <a id="owner-decisions"></a>2. Owner decisions

No milestone implementation is authorized by these dispositions.

| ID | Disposition | Scope and conditions | Authority |
|---|---|---|---|
| CA-OD-001 | **Approved** | AWS, then Azure, then GCP | Owner |
| CA-OD-002 | **Approved (direction only)** | Proprietary commercial core as the preferred direction. Final licensing remains subject to qualified licensing and legal review (CA-P2-001/D2, deferred by E-2) | Owner; licensing reviewer and counsel for D2 |
| CA-OD-003 | **Approved** | No customer data used for model training by default | Owner |
| CA-OD-004 | **Approved** | Tenant-specific route authorization in addition to platform CA-DEC-004 security approval | Owner; security reviewer per route |
| CA-OD-005 | **Approved** | Single-tenant (self-hosted or dedicated) initial deployments | Owner |
| CA-OD-006 | **Approved** | Architectural direction and layered spending controls. Each account's creation and activation requires a separate GO | Owner |
| CA-OD-007 | **Approved** | PR #14 preserved unchanged | Owner |
| CA-OD-008 | **Approved** | Master roadmap adopted as the living product plan, under the conditions in its [record](owner-decisions.md#ca-od-008) | Owner |

## <a id="architecture"></a>3. Platform architecture decisions

| ID | Disposition | Scope and conditions | Authority |
|---|---|---|---|
| CA-PAD-001 | **Approved**, option 2 | Vision adopted as a product document; charter amended by Amendment 1 (E-1) | Owner |
| CA-PAD-002 | **Approved**, option C | For internal engineering. Independent architecture review recommended before CA-REL-2; process boundaries are not claimed as verified security controls until reviewed | Owner |
| CA-PAD-003 | **Approved**, option 3, **framework only** | No new dependency admitted. Licence approvals need the licensing reviewer; advisory services and shipped components need the security reviewer | Owner |
| CA-PAD-004 | **Approved**, option 3 | For internal synthetic scope. Independent architecture review before identities carry external data | Owner |
| CA-PAD-005 | **Approved**, option A | Object storage (option C) deferred until required | Owner |
| CA-PAD-006 | **Approved**, option 1 | PostgreSQL queue and outbox behind a queue interface | Owner |
| CA-PAD-007 | **Deferred** to CA-MS-26 | — | Owner |
| CA-PAD-008 | **Approved**, option 2, **protocol design** | Security acceptance of the adapter sandbox outstanding | Owner; security reviewer for the sandbox |
| CA-PAD-009 | **Approved design direction, security acceptance pending** | No real credential may be used until the security reviewer accepts it | Owner; security reviewer |
| CA-PAD-010 | **Approved design direction, security acceptance pending** | Preserve provider-agnostic AI routing that supports local inference and separately approved external APIs. **No AI provider selected, no model route activated, no external data egress authorized** | Owner; security reviewer (CA-DEC-004) |
| CA-PAD-011 | **Approved**, export-only direction | Remediation execution and autonomy deferred to their governed milestones (CA-MS-26, CA-MS-27) | Owner; security reviewer and red team for execution |
| CA-PAD-012 | **Approved**, canonical structured report architecture | Renderer selection deferred (CA-MS-10) | Owner |
| CA-PAD-013 | **Approved**, tenant-key foundation only | Full isolation model deferred (CA-MS-18) | Owner; security reviewer and penetration test for isolation |
| CA-PAD-014 | **Approved**, option 3 | Staged deployment sequence; distribution terms depend on D2 | Owner |
| CA-PAD-015 | **Deferred** to CA-MS-11 | — | Owner; security reviewer |
| CA-PAD-016 | **Approved**, deterministic rule format | Authorization engine deferred (CA-MS-21) | Owner |
| CA-PAD-017 | **Approved**, observability integration direction | Adapter specifics deferred (CA-MS-14) | Owner |
| CA-PAD-018 | **Approved** | As written | Owner |
| CA-PAD-019 | **Approved**, option 2 | Kubernetes, AWS and Azure MVP | Owner |
| CA-PAD-020 | **Deferred** to CA-MS-12 | — | Owner; security reviewer |
| CA-PAD-021 | **Approved** as written | — | Owner |

## <a id="historical"></a>4. Historical decisions

| ID | Disposition | Scope and conditions |
|---|---|---|
| CA-P2-001/D1 | **Superseded** by subsequent owner GOs | Gates D and I remain unpassed |
| D2 | **Deferred** (E-2) until qualified licensing and legal review | Specialist acceptance outstanding |
| D3 | Pending | Specialist (security) acceptance outstanding |
| D4 | **Accepted** | Contracts layer is standard-library only |
| D5 | Pending | Specialist (security) acceptance outstanding |
| D6 | Pending | Specialist (security) acceptance outstanding. The GitHub settings in G-1 to G-3 are owner-approved separately; they do not dispose of D6's tooling questions |
| D7 | **Partially disposed** | Owner confirmed as dependency upgrade owner only; licensing and security reviewer appointments outstanding |
| D8 | Pending | Independent architecture acceptance outstanding |
| D9 | **Deferred** | To the first shipped artifact (CA-MS-04, CA-FEAT-FND-006) |
| D10 | Pending | Specialist (security) acceptance outstanding; the CI-only exception stays recorded |
| D11 | **Obsolete** | Resolved by controlled integrations into `main` |
| CA-DEC-001 to 005, 007 | **Unchanged: Proposed** | Applicable pending or deferred reviews preserved ([matrix](historical-decisions.md#ca-dec)) |
| CA-DEC-006 | **Unchanged: Proposed** | — |
| CA-DEC-008 | **Partial owner-role disposition** (A-1, A-2) | ADR not Accepted; independent roles unappointed |

## <a id="charter-policy"></a>5. Charter, licensing, dependency policy, staged disposition, repository security

| ID | Disposition | Scope and conditions |
|---|---|---|
| E-1 | **Approved** | [Charter Amendment 1](charter-amendment.md) appended, dated, to the [charter](../../product-charter.md). Historical text and every current runtime restriction preserved |
| E-2 | **Approved** | CA-P2-001/D2 deferred until qualified licensing and legal review |
| E-3 | **Approved** | [Tiered dependency policy](dependency-policy.md) framework. No dependency admission, installation, licensing change or scanner activation |
| F-1 | **Approved with restrictions** | See [§5.1](#f-1) |
| R-07 (G-1) | **Approved** | Enable private vulnerability reporting. **Execution pending a separate instruction** ([execution instructions](execution-instructions.md)) |
| R-05 (G-2) | **Approved** | Enable GitHub secret scanning. Execution pending |
| R-06 (G-3) | **Approved** | Enable push protection. Execution pending |
| R-01 (G-4) | **Approved** | Close issue #1 as superseded. Execution pending |
| R-02 (G-5) | **Approved** | Close issue #8 as development-harness implementation completed, **not** independent evaluation. Execution pending |
| R-03 (G-6) | **Approved** | Keep issues #2 to #7, #9 and #10 open |
| R-08 (G-7) | **Approved** | Use a GitHub noreply email for future commits. Execution pending |
| R-09 (G-8) | **Approved** | Evaluate a maintained secret scanner during CA-MS-04, subject to dependency and security review |
| R-04 | Covered by CA-OD-007 | PR #14 preserved |

### <a id="f-1"></a>5.1 F-1: staged CA-MS-01 disposition and CA-MS-03 prerequisite

- **CA-MS-01 status:** Stage 1 dispositioned; Stage 2 specialist reviews outstanding; **milestone not complete.**
- **Prerequisite amendment:** CA-MS-03 may receive a **separate internal engineering GO** after this Stage 1 record has been **integrated and accepted**. Without that GO, CA-MS-03 does not start.
- **Permitted CA-MS-03 scope under this exception:** internal synthetic-data engineering; platform module structure and import boundaries; versioned resource identity and type registry; provider adapter protocol; PostgreSQL-backed queue and outbox; tenant-aware schema foundations; additive migrations only; platform observability foundations.
- **Conditions:**
  1. contract profiles 1–5, rule profiles 1–4 and migrations 0001–0010 preserved byte-identically;
  2. no new third-party dependency;
  3. no real infrastructure credential;
  4. no cloud provider or AI integration activated;
  5. no customer or production data collected;
  6. no CI workflow or branch protection change;
  7. no claim that new security boundaries are independently verified;
  8. security-sensitive changes recorded for subsequent specialist review.
- **Unchanged:** CA-MS-04 keeps its mandatory security-reviewer prerequisite and every other applicable specialist approval. Stage 2 obligations cannot be silently waived, or deferred in a way that removes their downstream gates. CA-MS-02 remains blocked under its protocol. CA-REL-4 independent evaluation remains mandatory. D12 remains locked.

**Addendum (2026-12-10): F-2.** The product owner approved amendment F-2 with amendments on 2026-12-10. **It is not yet effective**: it takes effect only after controlled integration of its record into `main` and owner acceptance. On effect, the CA-MS-04 clause above is replaced by [F-2 §5](../ca-ms-04/governance-amendment-f2.md#prerequisite), and the first row of §6 binds at CA-MS-04 security acceptance and Tier 2 authorization instead of at the CA-MS-04 start. The text above is kept as recorded.

## <a id="stage-2"></a>6. Remaining Stage 2 blockers

| Blocker | Needed for | Blocks |
|---|---|---|
| **Security reviewer appointment** | Prerequisite of CA-MS-04 | CA-MS-04 and every milestone after it (CA-MS-05 onwards all depend on CA-MS-04) |
| Security acceptance of CA-PAD-008 sandbox, CA-PAD-009, CA-PAD-010 | Use of real credentials; any adapter handling external data; any AI route | CA-MS-04 acceptance; CA-MS-05 to 07; CA-MS-17 |
| Security acceptance of D3, D5, D6, D10; CA-DEC-004, 005 | Pinning, locking, advisory tooling, runner exception, egress, retention | CA-MS-04 acceptance |
| Licensing reviewer or counsel appointment; D2; licence reviews | Licence and distribution decision; any shipped dependency; NOTICE | CA-FEAT-FND-003, 005; CA-MS-06 SDKs; CA-MS-10 renderer; CA-MS-12 |
| Independent architecture reviewer: D8; CA-DEC-002, 003; review of CA-PAD-002, 004 | Formal acceptance of contract terms and storage and time models | Before CA-REL-2 (external data) |
| Database and privacy specialist: CA-DEC-005 | Retention, purge, tombstones | CA-MS-04 purge acceptance |
| Evaluation reviewer: CA-DEC-006, 007 | Evaluation and performance gates | Gate E; CA-MS-02, CA-MS-33 |
| Independent High-risk acceptance authority | Any High residual-risk acceptance | Any High-risk acceptance |
| CA-P2-007c roles (007c/D1), 007c/D9, S2 | Independent evaluation | CA-MS-02, CA-MS-33, CA-REL-4 |
| Legal counsel | Customer agreements, contributor policy, IP assignment | CA-MS-12, CA-MS-30 |

## 7. Follow-up recorded, not performed

- **Promotion to ADR files.** The decision register's rule is that an approved CA-PAD decision is promoted into an ADR file with the next free CA-DEC number. Promotion is not done in this record; until it is, the CA-PAD ID and this record are authoritative. It needs a separate documentation change.
- **SECURITY.md** will need updating once private vulnerability reporting is actually enabled.
