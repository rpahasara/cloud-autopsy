# CA-MS-01 approval authority register (CA-DEC-008 preparation, proposed)

**Status: OWNER ROLES CONFIRMED (A-1), INDEPENDENT ROLES RECORDED AS UNAPPOINTED (A-2), 2026-12-09; integrated (PR #56, `e98b59e`)** ([Stage 1 dispositions](dispositions.md#authorities)). Originally proposed. CA-DEC-008 has a partial owner-role disposition only; the ADR is not Accepted. Roles marked **Unappointed** have no incumbent: no name, qualification, independence declaration or acceptance is recorded, and none is assumed. Every gate that depends on an unappointed role is **Blocked**.

**AI systems are not authorities.** ChatGPT, Claude or any other AI system, including the one that prepared this register, is never an independent security, licensing, legal, architecture or evaluation authority, never a reviewer of record, and never counts towards an independence requirement. AI output may assist a named human reviewer; the human's recorded disposition is what counts.

Rules carried from [CA-DEC-008](../../architecture/adr/CA-DEC-008.md) and the [Phase 1D approval matrix](../../reviews/phase1d/approvals.md):
- product and architecture roles may be combined in a small team;
- High-risk acceptance and security approval need a second, independent person;
- a scenario author cannot solely approve their own ground truth or scorer;
- repository maintainership grants no approval authority.

## <a id="owner-roles"></a>1. Roles proposed for the product owner

Ravindu Pahasara (repository owner `rpahasara`) was **confirmed** for the following roles by A-1 on 2026-12-09. A-1 also authorizes documented acceptance of **Low and Medium** residual risks within the owner's authority, provided it waives no mandatory control, independent review or release gate.

| Role | Proposed incumbent | Scope | Limits |
|---|---|---|---|
| Product ownership | Ravindu Pahasara | Product direction, CA-OD decisions, roadmap, milestone GOs | Cannot accept High risks or security approvals alone |
| Requirements authority | Ravindu Pahasara | Approves requirement baselines (SRS, CA-PRQ) | Specialist-scoped requirements still need the specialist's review |
| Engineering leadership | Ravindu Pahasara | Implementation planning and engineering standards | Implementation is not approval |
| Architecture leadership (architecture approver) | Ravindu Pahasara | CA-PAD dispositions marked owner-sufficient; D4 | Decisions that require an **independent** architecture review (D8; CA-DEC-002, 003) stay blocked |
| Repository maintenance | Ravindu Pahasara | Merges under GO, tags, backups, CI upkeep | Confers no approval authority (CA-DEC-008) |
| Dependency upgrade ownership | Ravindu Pahasara | Owns upgrade cadence and re-pinning for inventory components (D7) | Each licence still needs the licensing reviewer; advisory triage of Critical or High needs the security reviewer |

**Conflict note.** One person holding product, architecture, engineering and maintenance roles is allowed by CA-DEC-008 for a small team. It means **no decision of this person is independently reviewed** unless a specialist role below reviews it. The register therefore keeps every independence-requiring role separate.

## <a id="independent-roles"></a>2. Roles requiring genuinely independent appointment

| Role | Required for | Independence requirement | Status | Gates blocked |
|---|---|---|---|---|
| Security reviewer (Kubernetes and application security) | CA-DEC-004, 005; D3, D5, D6, D9, D10; CA-PAD-009, 010, 013 isolation, 015, 020; CA-MS-04 prerequisite; S2 | Qualified; independent of the sole collector and engine author | **Unappointed** | CA-MS-04 and every milestone after it; S2; any real credential; any AI route |
| Licensing and commercial reviewer (licensing specialist or legal counsel) | CA-P2-001/D2; D7; every licence review; NOTICE obligations; CA-OD-002 condition | Qualified licensing specialist or counsel | **Unappointed** | CA-FEAT-FND-003; any `runtime-shipped` dependency; CA-MS-12 |
| Independent architecture and distributed-systems reviewer | D8 contract terms; CA-DEC-002, 003; review of CA-PAD-002, 004 before CA-REL-2 | A qualified person other than the author | **Unappointed** | Formal acceptance of D8 and CA-DEC-002/003 |
| Database and privacy-lifecycle specialist | CA-DEC-005 retention and deletion; same-run integrity; tombstones | May be combined with the architecture or security reviewer | **Unappointed** | CA-DEC-005 acceptance; CA-MS-04 purge acceptance |
| Evaluation and benchmarking reviewer (evaluation and gate reviewer) | CA-DEC-006, 007; evaluation gates | Cannot solely approve ground truth or scorer they authored | **Unappointed** | Gate E; CA-DEC-006 and 007 acceptance |
| Risk acceptance authority (High risks) | Any High residual-risk acceptance; gate changes | A second person independent of the proposer | **Unappointed** | Any High-risk acceptance. The owner may accept documented Low and Medium risks (A-1) |
| CA-P2-007c roles: scenario author, truth custodian and reviewer, scorer 1, scorer 2, adjudicator | Independent evaluation (007c/D1) | As defined in the [007c protocol §3](../../phase2/ca-p2-007/ca-p2-007c-protocol.md) | **Unappointed. Not to be appointed under this GO** | CA-MS-02, CA-MS-33, CA-REL-4 |
| Legal counsel (commercial and data handling) | Pilot and customer agreements (CA-PRQ-COM-003); terms; contributor agreements | Qualified counsel | **Unappointed** | CA-MS-12, CA-MS-30 |
| External penetration tester | CA-PRQ-PSEC-002 | External firm or individual | Not yet needed | First customer data (CA-REL-2) |

The specialist roles can be combined where the table says so (for example, one security reviewer also covering database and privacy). Independence cannot be collapsed into the product owner.

## <a id="appointment-requirements"></a>3. Specialist appointment requirements

An appointment is recorded only with all of:
1. the person's name and the role or roles, by the IDs above;
2. a short statement of qualification for each role, supplied by the appointee;
3. a dated independence and conflict declaration (exposure to the product code, the CA-P2-007 material and the Phase 2 records, financial or employment relationships with AU4 Labs);
4. the scope of review and the commits or documents it covers;
5. the appointee's own written acceptance of the appointment;
6. the owner's dated confirmation.

None of these exists for any role in §2 today.

## <a id="what-can-proceed"></a>4. What can proceed, and what cannot

| Work | Can proceed with owner only? |
|---|---|
| Recording CA-OD-001 to 008 dispositions | Yes |
| Owner-sufficient CA-PAD dispositions ([review §1](architecture-decisions.md#summary)) | Yes |
| Confirming the owner's own roles (§1) | Yes |
| Charter amendment ([proposal](charter-amendment.md)) | Yes |
| D1, D4, D11 dispositions ([historical matrix](historical-decisions.md)) | Yes |
| Adopting the tiered dependency policy framework (no new dependency) | Yes |
| CA-P2-001/D2 licence and distribution decision | **No**: licensing reviewer |
| D3, D5, D6, D9, D10; CA-DEC-004, 005 | **No**: security reviewer |
| D8; CA-DEC-002, 003 formal acceptance | **No**: independent architecture reviewer |
| CA-DEC-006, 007 | **No**: evaluation reviewer; CA-DEC-006 stays Proposed |
| Any High-risk acceptance | **No**: independent risk acceptance authority |

## <a id="staged-disposition"></a>5. Is a staged disposition possible without weakening controls?

**Approved with restrictions (F-1, 2026-12-09)**: the scope and conditions as recorded are in the [Stage 1 dispositions §5.1](dispositions.md#f-1), which govern where they differ from this analysis. The roadmap makes CA-MS-01 depend on a security reviewer and a licensing reviewer. A formally scoped two-stage disposition would be:

- **Stage 1 (owner):** every item in §4 marked "Yes" is recorded. CA-MS-01 is recorded as **partially dispositioned, not complete**.
- **Stage 2 (specialists):** each "No" item is recorded when its reviewer is appointed. CA-MS-01 is complete only after Stage 2, or after the owner explicitly defers a Stage 2 item to a named later milestone with its blocker kept.

**What it would change.** Only one prerequisite: CA-MS-03 (platform core foundation) could receive a GO after Stage 1 instead of after all of CA-MS-01. F-1 made this prerequisite change: CA-MS-03 may receive a separate internal engineering GO after Stage 1 is integrated and accepted.

**Why it does not weaken existing controls**, provided the conditions below hold:
- CA-MS-03 is internal restructuring on synthetic data, with contract profiles, rule profiles and migrations 0001 to 0010 byte-identical;
- CA-MS-03 admits no new third-party dependency, uses no real credential, contacts no external system and changes no CI workflow or branch protection;
- CA-MS-04 keeps "security reviewer named" as a hard prerequisite, and every milestone that touches real clusters, clouds, credentials or customer data (CA-MS-05 onwards) depends on CA-MS-04, so it stays blocked;
  - *Addendum (2026-12-10):* F-2, approved with amendments and not yet effective, would supersede this point for synthetic-only internal engineering GOs only ([F-2](../ca-ms-04/governance-amendment-f2.md)). The AI rule at the top of this register is unchanged.
- no gate (D, I, E, S1, S2) is treated as passed, and D12 stays locked;
- CA-MS-03's own security-relevant work (tenant key, database roles) is reviewed retrospectively in CA-MS-04's threat model before any external data.

**Residual risk.** Engineering effort in CA-MS-03 could need rework if a later specialist review rejects CA-PAD-002, 004, 005, 006, 008 or the tenant key. That risk is bounded because CA-MS-03 keeps every existing behaviour byte-identical and adds only additive migrations.
