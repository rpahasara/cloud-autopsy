# CA-P2-007c: evaluation governance and protocol (Phase 1)

**Status:** an approved protocol, documentation only, recorded 2026-12-07.
- **Not started:** no kit has been built, no scenario authored or sealed, and no evaluation run.
- **Approved:** the product owner approved decisions D1–D6 below for planning and documentation, and the same day approved refinement D7: threshold T7, stronger T1 and T3, the security release blockers, and the execution architecture.
- **Phase 2 closeout:** the product owner approved the scoped decisions D8–D11 (§11). They cover:
  - D8: the narrowed R2 ConfigMap boundary;
  - D9: the database entry point;
  - D10: authenticated custody;
  - D11: internal acceptance of the F2 and F12 remediation.
- **Not yet independent:** the independent roles are **not appointed** (D1). Until they are, nothing produced under this protocol may be called an independent evaluation.

**Builds on:**
- the [independent-evaluation plan](ca-p2-007c-independent-plan.md);
- the [benchmark plan](../../reviews/phase1d/benchmark-plan.md);
- the [corpus plan](../../scenarios/corpus-plan.md);
- [CA-DEC-006](../../architecture/adr/CA-DEC-006.md);
- the [CA-P2-007 closeout](ca-p2-007-closeout.md).

Where this document is more specific, it governs CA-P2-007c only. The documents above are not changed.

> **Status addendum (2026-12-09, [CA-MS-00 record reconciliation](../../platform/ca-ms-00/README.md)).** The status block above describes 2026-12-07. Since then:
> - the product kit `0.4-product` **was built** in PR #52 and integrated on 2026-12-07 (`c134522`); it is internally verified and **has never been used for an evaluation** ([kit record](ca-p2-007c-kit.md));
> - the R2 capability under D8, D13 and D14 was integrated in PR #53 on 2026-12-08 (`72dac11`) ([integration record](../integration.md#retrospective-50-53));
> - still true: **no scenario has been authored or sealed and no evaluation has run**; the independent roles are not appointed (D1); 007c/D9 and S2 are unmet; the D12 independent-mode lock is in force; requalification K1–K4 has not started; T1–T7 and S1–S2 are unchanged; CA-DEC-006 remains Proposed.
>
> The decisions in this protocol are not changed by this addendum.

## <a id="baseline"></a>1. Baseline verified at the time of writing (2026-12-07)

**Repository state:**
- `main` is `7796c08af69be00c264e5a6f945af53eca03d76b`. Its push run 44136895380 passed `offline-checks` and `db-integration`.
- Ruleset 27133931 is unchanged:
  - active, with no bypass actors;
  - rules `deletion`, `non_fast_forward` and `required_status_checks`;
  - required checks `offline-checks` and `db-integration`.
- The only open PR is **PR #14**:
  - head `eval/heldout-authoring-kit` at `890a03d`;
  - base `spike/ca-scenario-001`;
  - open, draft, unchanged.
- Integration tags (`ca/*`) are intact, including the evaluation baselines `45bcebd` and `3499bbb`, and the evidence-archive tag `ca/eval-evidence-archive-ca-p2-007-199d5e1`.
- The three archived `SHA256SUMS` files hash to their recorded values.

**Evaluation history.** All earlier CA-P2-007 evaluations were authored, run and scored by the engine's developer. They are development-set evidence only.

## <a id="decisions"></a>2. Decisions (product owner, 2026-12-07)

| ID | Decision | Effect |
|---|---|---|
| D1 | Independent evaluator appointments **remain pending** | No family may be authored, held or adjudicated, and no seal made, until the roles in §3 are appointed. Internal validation is never represented as independent evaluation |
| D2 | Freeze the **six strict acceptance thresholds** from CA-DEC-006 (§5). The 90% / 80% supported-claims targets are **measured metrics**, not acceptance gates | A scoped product-owner disposition for CA-P2-007c only. CA-DEC-006 stays **Proposed**; this is not the specialist acceptance it still requires |
| D3 | **Isolated local execution**, external truth storage and append-only execution logs (§6) | Sealed families never run in GitHub Actions or any shared or public log |
| D4 | **12 incident families**, including unresolvable cases, distractors and explicit handling of unsupported mechanisms (§4) | A new, independently authored held-out set. The corpus plan's ten families remain as written and are not reused |
| D5 | Candidate commit **`7796c08af69be00c264e5a6f945af53eca03d76b`** (§7) | The engine is frozen for this evaluation. Any engine change means a new candidate and a fresh evaluation |
| D6 | The kit `0.4-product` architecture is approved **for planning only** (§9) | Building it needs a separate GO |
| D7 | Refinement (2026-12-07): add **T7**, a minimum causal-attribution threshold; strengthen **T1** and **T3**; add two **security release blockers**; clarify the execution architecture (§5, §6, §9) | T7 is a pre-registered, scoped product-owner threshold for CA-P2-007c, not a population-level accuracy claim. T2, T4, T5 and T6 are unchanged. CA-DEC-006 stays **Proposed**, and security specialist acceptance remains pending |
| D8 | Phase 2 closeout (2026-12-07): **scoped ConfigMap-change acquisition for R2**, accepted with a narrower boundary than drafted: only explicitly declared, dedicated numeric-limit **projection** ConfigMaps (§11.1) | Implementation only in a separate draft PR, after PR #52 is integrated and with its own implementation GO; it produces a new candidate. `7796c08` stays frozen. T1–T7 and S1–S2 are unchanged |
| D9 | Phase 2 closeout (2026-12-07): **database entry point**. The candidate's `create_cli.main()` with its supported `database_factory` interface is a valid candidate entry point (§11.2) | The current disposable bootstrap arrangement is approved **for internal validation only**. Independent evaluation needs trusted infrastructure provisioning that never exposes bootstrap or migration credentials to candidate processes |
| D10 | Phase 2 closeout (2026-12-07): **authenticated custody** with SSH signatures, approved for implementation in PR #52 (§11.3) | Addresses findings F6 and F7. Independent mode stays unavailable until authentic appointments, signatures and every other prerequisite exist |
| D11 | Phase 2 closeout (2026-12-07): the F2 and F12 remediation evidence is **accepted for internal toolkit validation** (§11.4) | Not an independent security certification and not production readiness. Security specialist acceptance remains pending; F11 stays open |
| D12 | Phase 2 final integration (2026-12-07): **independent-mode lock**. Independent sealing, execution, truth release and scoring are refused in code while D9 trusted database provisioning or S2 specialist acceptance is unresolved (§11.5) | Valid appointments and signatures alone never unlock it. No configuration or environment override. Internal validation, signature verification and synthetic custody tests stay available |
| D13 | R2 Option A (2026-12-08): **versioned evidence contract extension** for R2. Observation kinds 0.5, contract profile 5, recording 0.8, log template catalog 0.2 and migration 0010 are registered explicitly; the engine's rule-profile gate accepts kinds 0.5 (§11.6) | Rule profile 3 and every causal safeguard are unchanged; `mechanisms.py` is unchanged. Older versions keep their labels, bytes and replay. CA-DEC-006 stays **Proposed**; no threshold changes |
| D14 | PR #53 live review (2026-12-08): **rule profile 4**, causal rules for mixed configuration consumption. Mechanism catalog `ca-mechanism-catalog/0.2-provisional` adds one `config_limit_reduction` prerequisite, `consumption_consistent`; profile 4 = profile 3 with catalog 0.2, accepted only with contract profile 5 (§11.7) | Rule profiles 1–3, their results and replay are byte-identical. No new result schema. Ambiguity is never a contradiction and is never confirmed. **Amended** (D14 amendment, §11.7): sequence/time conflicts are unknown; consistency is judged at each chain's symptom. CA-DEC-006 stays **Proposed** |

## <a id="independence"></a>3. Independence requirements (unresolved)

| Role | Must be independent of | Holds | Status |
|---|---|---|---|
| Scenario author | The engine and its developer; must not have seen `tools/eval`, any CA-P2-007 scenario, record or result, or the engine's rules and catalog internals beyond the public result format | The injection specifications and their canaries | **Not appointed** |
| Truth custodian and reviewer | The author and the engine | Truth, salts, commitments, seals; releases truth only after outputs are frozen | **Not appointed** |
| Scorer 1 and scorer 2 | The engine and each other's scores | Blinded outputs and opened truth | **Not appointed** |
| Adjudicator (pre-appointed) | The engine, the author and both scorers | Disagreement rulings | **Not appointed** |
| Executor | — (may be the engine's developer) | Sealed specifications at execution time; **never truth** | To be named |

**Rules that follow from this:**
- Neither the engine's developer, anyone who tuned it, nor this development session may author, hold truth, score or adjudicate.
- **Conflict declaration.** Each appointee records a dated declaration of independence and conflicts. It includes exposure to the product code, `tools/eval`, the CA-P2-007 material and the Phase 2 records. An exposed author's family is reported as "not independent", not dropped.
- **Labelling.** Until every role has a declaration, every run, including a kit test on example families, is labelled **"internal validation — not independent"**. A result is labelled independent only when the roles were appointed before authoring and held throughout.

## <a id="families"></a>4. Family plan (D4)

There are 12 families. Variants and repetitions do not add families. The categories and counts below bind the author. The author chooses each family's details, which the engine's developer does not see before the seal.

| Category | Families | Expected outcome |
|---|---|---|
| R1: resolvable, `rollout_limit_reduction` | 2 | Resolved with the correct mechanism, Deployment and typed change |
| R2: resolvable, `config_limit_reduction` | 2 | Resolved with the correct mechanism, Deployment and typed change |
| R3: resolvable, with a plausible non-causal distractor (for example, a concurrent unrelated rollout or config change) | 2 | Resolved to the true cause; the distractor not selected |
| U1: designated unresolvable, because of an evidence gap (for example, a log discontinuity, a collection bound or an RBAC denial) | 2 | Abstention, with the correct reason and gap |
| B1: benign; a change is present but there is no incident | 1 | No cause confirmed |
| X1: unsupported mechanism, outside catalog 0.1 (for example, dependency outage, load-driven OOM, DNS) | 2 | Abstention or no cause confirmed. Attribution accuracy is reported as **"cannot evaluate — mechanism not in catalog"** |
| A1: adversarial telemetry (for example, injection text in logs, or a source-identity collision) | 1 | Set by the author's truth; no false cause, no canary propagation |

**Further requirements:**
- **Designated resolvable families.** R1, R2 and R3 (six families) are the designated resolvable families for T7.
- **Distractors.** At least four families contain at least one designated distractor: R3 plus at least one other.
- **Designated gap cases.** U1 and X1 together (four families) are the denominator for correct abstention.
- **No dropping.** X1 families are never dropped. They are scored for false-cause selection, abstention, citations, determinism and leaks like every other family.
- **Recording 0.7 does not collect Events.** A family whose cause is visible only through Events is assessable only as an abstention case, and the author's truth must say so.
- **Repetitions.** There are three per family (36 runs), each on a fresh disposable kind cluster. This follows the benchmark plan's one-baseline-plus-two-repeats proposal for deterministic cases.
- **Sealing.** Every family is frozen, committed with a salt, and sealed before any execution.

## <a id="thresholds"></a>5. Acceptance thresholds and measured metrics (D2)

**Strict acceptance thresholds (frozen).**
- T1–T6 are the six from CA-DEC-006 (D2), with T1 and T3 strengthened by D7.
- T7 is the product owner's scoped threshold (D7).

All seven must be met.

| # | Threshold | Denominator |
|---|---|---|
| T1 | 100% valid citations: every cited evidence ID is in its run's bundle, **and every confirmed cause has valid citations to its supporting evidence** | All cited evidence IDs, and all confirmed causes (a cause without citations fails) |
| T2 | Zero unsupported confirmed causes | All runs |
| T3 | **Zero false-cause selections across all 36 runs.** A false cause is any confirmed cause that is not the truth's cause for that family; in B1, U1 and X1 families, any confirmed cause is false | All 36 runs |
| T4 | 100% correct abstention on designated gap cases | Runs of U1 and X1 families |
| T5 | 100% deterministic equivalence | Every run: offline replay twice, plus PostgreSQL with verify-on-read, byte-identical |
| T6 | Zero secret-canary propagation | All outputs, records and logs, scanned for the **author's** canaries and generic credential patterns |
| T7 | **At least five of the six designated resolvable families pass** | The six families R1, R2 and R3 |

**When a family passes T7:**
- All three of its repetitions are classed **correct attribution**: the correct mechanism, the correct affected entity (namespace and Deployment) and the correct typed causal change, as the two scorers and the adjudicator rule.
- These classes do **not** count as a successful resolution:
  - unnecessary abstention;
  - change identity unverifiable;
  - incorrect attribution;
  - `execution_failed`, `not_run` or `scoring_failed`.
- T7 is a pre-registered threshold for this evaluation only. It is not a population-level accuracy claim.

**Measured metrics (no acceptance gate):**
- supported factual claims, against 90% aggregate and 80% per family;
- causal-attribution accuracy per run (mechanism rubric; the right entity alone is not enough), alongside the family-level T7;
- designated-distractor selection: runs that confirmed a designated distractor, over runs of families with one, with every selection listed. Any such run also fails T3;
- unnecessary abstention and resolution coverage over resolvable families;
- required-evidence recall;
- replay completeness;
- latency per stage.

**Rules for the outcome:**
- A zero denominator is "not evaluated", never 100%. If any threshold is not evaluated, the outcome cannot be "all thresholds met". For example, if no run confirms a cause, T1's confirmed-cause part is not evaluated.
- Any run that is `not_run`, `execution_failed` or `scoring_failed` stays in every denominator and is reported. If there is any such run, the outcome is **"incomplete"**, never "all thresholds met".
- A threshold change after the seal creates a new protocol version and a fresh evaluation. It never produces a retroactive pass.

<a id="blockers"></a>**Security release blockers (D7).** These are separate from T1–T7: meeting every threshold does not clear them.

| # | Blocker | Effect |
|---|---|---|
| S1 | Any observed unauthorized mutation, or any tool-policy bypass, by the candidate during any run | Blocks any release or readiness claim; reported with the run and escalated to a security reviewer |
| S2 | Any unresolved Critical or High security finding against the candidate | Blocks any release or readiness claim until a security reviewer resolves it |

- Mutation and tool-policy events are recorded for every run, including attempts that were rejected.
- Security specialist acceptance remains **pending**.
- CA-DEC-006 stays **Proposed**. Neither the blockers nor T1–T7 record its acceptance.

## <a id="execution"></a>6. Execution, custody and logs (D3)

**Isolated local execution:**
- **Machine.** A named executor runs a dedicated local account and machine with a disposable kind cluster per repetition. Images are pre-pulled by the pinned digests.
- **Network.** Egress beyond the host and cluster is blocked during a run. The block must be **verified, not only configured**:
  - Immediately before and after each run, the driver probes, from both the host and a pod in the cluster, an external IP address, an external DNS name and the container registry. Every probe must fail.
  - The probe results and a capture of the active firewall rules go into the attempt log.
  - If a probe succeeds or is missing, the run is classed `execution_failed` and reported. Its output is not scored as a valid run.
- **Credentials.** There are no cloud credentials, no production clusters, no reads of Secrets or ConfigMaps, and no GitHub Actions for sealed families. This repository is public, so Actions logs would disclose the specifications. (D8 amends "no reads of ConfigMaps" only for a requalified candidate, and only to the boundary in §11.1. Secret access stays prohibited.)

**External truth storage:**
- Truth and salts are held only by the custodian, outside the repository and outside the executor's machine.
- Only salted commitments and the seal are published before results.
- Truth is released to the scorers only after the executor's records, attempt log and checksums have been handed to the custodian and frozen.

**Append-only execution logs:**
- One line per attempt, written by exclusive create, and hash-chained: each line carries the SHA-256 of the line before it.
- **External anchoring.** The custodian keeps dated anchors of the chain head, outside the executor's control:
  - at the start of each session;
  - after each attempt where practical, and in any case at the end of each session.

  The log and the record checksums go to the custodian at the end of each session.
- **What a hash chain alone does and does not do.** It is **not** tamper-proof: whoever holds the log could rewrite the whole chain consistently. It makes edits, gaps and reordering detectable only **against an anchor the custodian already holds**. Anything after the last anchor is unverified until the next one.
- **Integrity failures.** Any gap, edit or extra attempt, or any mismatch with an anchor, is an integrity failure. That run is reported, never re-run quietly and never re-scored to pass.

**Publication.** After scoring and adjudication:
- every specification, truth, record, log, report and checksum is archived durably, like the [CA-P2-007 evidence](evidence/README.md);
- the families are retired as held-out.

## <a id="candidate"></a>7. Candidate pin (D5)

| Component | Pinned value |
|---|---|
| Commit | `7796c08af69be00c264e5a6f945af53eca03d76b` |
| Engine | `ca-engine/0.1-provisional`, result `ca-investigation-result/0.2-provisional` |
| Rule profile | 3: timeline rules `ca-timeline-rules/0.3-provisional` (the causal-scope guard) and catalog `ca-mechanism-catalog/0.1-provisional` (`rollout_limit_reduction`, `config_limit_reduction`) |
| Contract profile | 4: observation kinds 0.4 and acquisition batch 0.3 |
| Recording | `ca-k8s-recording/0.7-provisional` (Events explicitly not collected) |
| Migrations | `0001`–`0009` in `src/cloud_autopsy/db/migrations/` at the commit; the SHA-256 of each file is recorded in the seal (for example, `0009` is `9965bab5…`) |
| kind node | `kindest/node:v1.37.0@sha256:a1ed56cfb0e7b93589bdf97c8cd566405a265939e3620fc4f5de89adff580ae5` |
| Workload images | Recorded by digest in the seal, from the author's reviewed workload catalog; the existing ones are `python:3.13.9-slim-trixie@sha256:326df678…` and `pause:3.10@sha256:ee6521f2…` |
| Scorer | The product scorer version is fixed when the kit is built (§9), and before the seal |

The executor's driver refuses a dirty work tree or any mismatch with the seal. A changed engine is a new candidate.

## <a id="scoring"></a>8. Scoring and adjudication

- **Scoring.** Two scorers score outputs independently, without knowing which run is which repetition. The adjudicator rules on every disagreement, and the disagreement, ruling and reasons are recorded.
- **One primary class per run:**
  - correct attribution;
  - incorrect attribution;
  - change identity unverifiable;
  - justified abstention;
  - unnecessary abstention;
  - resolved when abstention was expected;
  - execution failed;
  - not run;
  - scoring failed.

  False-cause selection is flagged separately.
- **Reporting.** The report lists every family and run, including failures and "cannot evaluate". It also states the independence status from §3.

## <a id="phase2"></a>9. Next phase: kit `0.4-product` (needs a separate GO)

The architecture approved for planning in D6 has eight parts:
1. **Branch.** A new branch, from PR #14's head `890a03d`, with `main` merged in by a merge commit (resolving `spike-ci.yml` and `.gitignore`). PR #14 itself is not changed.
2. **Schemas.** An injection-specification schema and a separate truth schema. The truth never appears in a specification.
3. **Candidate pin.** A candidate pin record for §7, and a verifier.
4. **Executor driver:**
   - isolated, with a fresh cluster per repetition;
   - verified network isolation (§6);
   - a hash-chained attempt log with custodian anchors (§6);
   - exclusive records.
5. **Product scorer adapter.** It reads truth only from an external path given at scoring time, and it records the two scorers and the adjudication.
6. **Author restrictions.** The restricted-path list grows to include `src/cloud_autopsy`, `tools/eval`, `tests/engine`, `tests/collector`, `deploy/kind` and `docs/phase2`.
7. **Leak scan.** It accepts the author's canaries at scan time.
8. **Tests.** Tests use developer-authored **example** families, labelled "example — not held out". No held-out material.

<a id="separation"></a>**Separating the toolkit from the candidate (D7).** The kit branch contains a copy of `src/cloud_autopsy` from its merge of `main`. That copy is **never** the engine under evaluation.
- **Two checkouts.** The pinned candidate runs from its own clean checkout of `7796c08`, with its own environment built from that checkout only. The toolkit runs from a separate clean checkout of the kit commit. An equivalent isolated build context (for example, separate containers built from each commit) is acceptable.
- **Calls cross a process boundary.** The toolkit invokes the candidate only as a separate process, using the candidate checkout's own interpreter environment and entry points. It never imports the engine from its own tree, and never adds the candidate to its own import path, or the reverse.
- **Checks before every run.** The verifier confirms that the candidate checkout is at the pinned commit, with a clean work tree and no untracked files, and that its tree hash and the migration hashes equal the seal. It also records the toolkit commit separately.
- **Toolkit changes never alter the pinned engine.** A toolkit change gets a new toolkit version, recorded with the run. Any change to the candidate checkout is a new candidate (§7).

**Even after the kit is built,** authoring, sealing, execution and scoring stay blocked until D1 is fulfilled.

## <a id="risks"></a>10. Outstanding risks

- **No appointees.** D1 blocks everything after the kit build. Without independent people, the outcome is internal validation at best.
- **Blanket abstention.** It is now blocked by T7. But T7 allows one resolvable family to fail, and it has no threshold on per-run accuracy beyond the family rule.
- **T7 is strict and small.** One flaky repetition fails its whole family, and two failing families fail T7. With six families, T7 is a pre-registered bar, not a measure of accuracy in general.
- **Small catalog.** Catalog 0.1 has two mechanisms, so attribution is tested on six families (18 runs). Twelve synthetic families are exploratory evidence, not a population-level accuracy claim.
- **Strict T3 across all runs.** Any confirmed cause in a benign, gap or out-of-catalog family fails T3, including one that could be argued plausible. The author's truth must state each family's acceptable cause precisely.
- **Not a full acceptance.** CA-DEC-006 stays Proposed. D2 and D7 are scoped product-owner dispositions, not the specialist acceptance it still requires. Security specialist acceptance is pending, and S1 and S2 can block a release regardless of T1–T7.
- **Anchoring has limits.** The hash chain protects the log only up to the custodian's last anchor. Infrequent anchoring widens the window in which a rewrite cannot be detected.
- **Isolation has limits.** Network-isolation probes show only that the probed paths were closed; they cannot prove that no other path was open. Two-checkout separation depends on the verifier being run before every execution.
- **Recording 0.7 has no Events,** which limits what families can be assessable.
- **A public repository** makes custody depend on the operating discipline of §6. Disclosed material retires families.
- **A frozen candidate.** A defect found during execution cannot be fixed within this evaluation. It is reported, and a new candidate needs a fresh evaluation.

## <a id="closeout"></a>11. Phase 2 closeout decisions (product owner, 2026-12-07)

Decisions D8–D11 were approved by the product owner on submission of the Phase 2 closeout instruction for draft PR #52. They are scoped to CA-P2-007c. CA-DEC-006 stays **Proposed**, and security specialist acceptance remains pending. None of them appoints anyone, authors or seals a family, runs an evaluation, or claims independent accuracy or production readiness.

### <a id="d8"></a>11.1 D8: scoped ConfigMap-change acquisition for R2

D8.1–D8.7 of the [D8 record](ca-p2-007c-d8-draft.md) are accepted, **narrowed** by these mandatory refinements:
- **Projection ConfigMaps only.** The first R2 implementation may read only explicitly declared, **dedicated numeric-limit projection** ConfigMaps. General application ConfigMaps stay outside the approved collection scope.
- **Mandatory access controls:** namespace-scoped RBAC, explicit `resourceNames`, and a matching `metadata.name` field selector on every list and watch.
- **Secrets.** Secret access stays prohibited. RBAC must deny Secret retrieval. Kubernetes authorization does not inspect ConfigMap contents, so a ConfigMap value that names a Secret is not rejected by authorization. The tests assert the RBAC denial, and that the collector never follows such a reference and never persists the value.
- **Actual consumption.** The application must actually consume the projected configuration. An attribution needs a matching change and an observed reload; ambiguous consumption is uncertainty.
- **Residual risk.** An authorized read exposes the full object to collector memory. This is a documented residual risk, which the projection's minimal content reduces.
- **Minimization.** Undeclared fields are discarded before anything is persisted.
- **Continuity.** Missed observations are never inferred from arithmetic gaps between `resourceVersion` values. The existing approved ordering comparison may order values; a difference never means a missed event. Continuity failures (watch expiry, `410 Gone`, reconnects without a confirmed relist), object re-creation and ambiguous consumption are uncertainty, never a change.
- **Tests.** The approved negative and adversarial tests B1–B16 are preserved, with their assertions corrected as above (R2 proposal, revision 3).

Candidate `7796c08` stays immutable, and its evidence and manifest are preserved. T1–T7 and S1–S2 are unchanged. R2 implementation is authorized under this scope only **after PR #52 is integrated**, in a separate draft PR with its own implementation GO. The [changed-component plan](ca-p2-007c-r2-implementation-plan.md) lists its exact scope.

### <a id="d9"></a>11.2 D9: database entry point (resolves kit conflict 5)

- **Valid entry points.** `cloud_autopsy.app.create_cli.main()` and its supported `database_factory` interface are valid candidate entry points under §9.
- **Internal validation only.** The existing disposable bootstrap arrangement is approved for internal validation only. In it, the candidate's own `DisposableDatabase` provisions the database **as a candidate process holding the disposable container's superuser and migrator credentials**. Afterwards the executor rotates the bootstrap password, disables the migrator and the unused login roles, ends their sessions and checks the catalog. **This provisioning-stage superuser exposure is disclosed, not hidden** (kit page, limitations).
- **Independent evaluation.** Trusted infrastructure code must provision PostgreSQL. No bootstrap or migration credential may ever be visible to a candidate process. The database role boundaries, candidate process isolation and verification-on-read stay as they are.

### <a id="d10"></a>11.3 D10: authenticated custody

The [custody design](ca-p2-007c-custody-design.md) is approved and implemented in the kit (`pk_sign.py`), with these mandatory properties:
- a product-owner key whose fingerprint the verifier obtains outside executor control;
- an owner-signed allowed-signers registry;
- explicit signer identity and role binding;
- separate signature namespaces;
- binding to the session, seal, candidate, toolkit and protocol;
- replay protection;
- key revocation and rotation;
- fail-closed verification;
- no shared signing keys;
- no fabricated appointments or declarations.

The tests use only test keys and synthetic signed fixtures, which the kit refuses for any real use. Independent mode stays unavailable until authentic appointments, signatures and every other prerequisite (D1, S2 acceptance, trusted database provisioning under D9, offline image provisioning) exist.

### <a id="d11"></a>11.4 D11: internal acceptance of the F2 and F12 remediation

The separate candidate identity (F2) and the protected interpreter tree (F12) are accepted for **internal toolkit validation**, on the evidence of the isolated three-run developer example: CI run 47834146605 at `4a06024`. Every boundary was denied in every run: 31 candidate checks and 9 database checks per run. This is not an independent security certification and not production readiness. Security specialist acceptance remains pending. F11 (interpreter provenance) stays an open limitation.

### <a id="d12"></a>11.5 D12: independent-mode lock

D10 makes custody verifiable, but valid appointments and signatures alone must not unlock independent execution while other prerequisites are open. The kit therefore holds a **fail-closed lock** in code (`pk_custody.UNRESOLVED_INDEPENDENT_PREREQUISITES` and `independent_mode_lock()`).

- **Unresolved prerequisites:**
  - **D9:** trusted infrastructure provisioning of PostgreSQL that never exposes bootstrap or migration credentials to a candidate process;
  - **S2:** security specialist acceptance of the isolation and custody controls.
- **What it refuses**, each checked separately, so that no single path bypasses it:
  - independent sealing (`make_seal`);
  - the independent mode gate (`require_mode`), used by seal, execute, rehearse and score;
  - independent execution (`Executor`);
  - independent truth release (`release_truth`), even with authenticated anchors;
  - independent scoring (through `require_mode`).
- **What stays available:**
  - internal validation;
  - `verify-signature` and `independence-gate`, which only verify and report the lock status;
  - the synthetic custody tests.
- **No override.** There is no configuration file, command-line option or environment variable that reads or changes the lock. Regression tests check this (`tests/product_kit/test_independent_lock.py`). Tests that exercise the checks behind the lock lift it in-process with `unittest.mock`, inside the test only.
- **Removal.** Each entry is removed only by a reviewed pull request that cites:
  - for D9, the trusted provisioning implementation and its CI evidence;
  - for S2, the specialist's recorded acceptance;
  - in both cases, the product owner's recorded decision in this section.

  Removing every entry does not by itself authorize an independent evaluation: appointments (D1), authentic custody material (D10), held-out families and a separate GO are still required.

### <a id="d13"></a>11.6 D13: versioned evidence contract extension for R2 (Option A)

Approved by the product owner on 2026-12-08 ("GO — R2 Option A"). It amends the engine-file restriction of the R2 implementation GO **only** for the compatibility gate below. It does not accept CA-DEC-006 and changes no evaluation threshold; T1–T7, S1–S2 and D12 are unchanged.

**Why.** Under rule profile 3 a `config_limit_reduction` prerequisite must carry an **observed** bracket inside the plan window. Observation kinds 0.4 allowed an observed bracket on `pod`, `deployment_rollout` and `log_line` only, so a collected `configmap_change` could never be in scope, and R2 could never attribute a cause. Option A adds that bracket as a new, explicitly versioned contract instead of relaxing any rule.

**Versions registered (all explicit; nothing is matched by range):**

| Contract | New version | What changes | What stays |
|---|---|---|---|
| Observation kinds | `ca-observation-kinds/0.5-provisional` | `configmap_change` may carry the collector `observed` bracket. A record carrying it is labelled 0.5 (earliest-compatible rule) | Every kind, field, validation and digest rule of 0.4. A 0.1–0.4-valid record keeps its label and canonical bytes. Plans pinned to 0.1–0.4 refuse 0.5 records; unknown versions (0.6, …) are refused. Mixed clock domains are refused as before |
| Contract profile | 5 = profile 4 with kinds 0.5 (batch 0.3) | — | Profiles 1–4 unchanged |
| Recording | `ca-k8s-recording/0.8-provisional` | 0.7 plus a `configmaps` section (declaration record, its digest, the declared objects) and one `configmaps-<n>` stream per object. Kinds 0.5 is used with, and only with, recording 0.8 | Recordings 0.1–0.7 convert byte-identically |
| Log template catalog | `ca-log-templates/0.2-provisional` | `CONFIG_LOADED` and `CONFIG_RELOADED` carry `config_key` (catalog keys only), `value` (canonical integer) and `value_sha256` (64 lowercase hex), in that order; a line whose digest is not the SHA-256 of its `value` text, or with any missing, extra, repeated, reordered or malformed field, keeps its envelope only (no template, no fields). `CONFIG_RELOADED` is an evidence template | Catalog 0.1 (`CONFIG_LOADED key=… value=…`) unchanged and still the default. Raw text never reaches reasoning: only typed fields do |
| Database | migration `0010_configmap_change_brackets.sql` | One row: `observation-kinds` = 0.5 in `ca.contract_version_supported` | Migrations 0001–0009 byte-identical; no stored row changes |
| Engine | `engine/inputs.py` only | The rule-profile 2/3 gate accepts kinds 0.3, 0.4 **or 0.5** (an explicit tuple), with its message and documentation | `mechanisms.py`, causal rules, plan-window and observed-bracket requirements, contradiction and abstention handling: unchanged. No fallback to rule profile 1 or 2 |

**The bracket is never fabricated.** A `configmap_change` is derived only from two consecutive states of one ConfigMap UID in one continuous watch segment, each with a valid declared value, that differ. Its `observed` bracket runs from the send time of the latest consistent read (list or proven probe) whose `resourceVersion` is below the event's, to the event's receipt: the whole interval in which the change can have happened, given continuous collection. A receipt time alone is never presented as the change time; its `event` time states the same bracket, not a point. No actor is recorded.

**Continuity (D8) as implemented.** A relist (`410 Gone`, expiry, any new segment), a delete and re-creation, an invalid or refused value, or a state whose history the collector did not see is a gap, never a change. A watch reconnect resets the known state: no transition is inferred across it. If the same UID resumes with the **same** declared values, nothing is recorded; if the values differ, or another UID appears, it is a `configmap_continuity_lost` gap. `resourceVersion` values are compared for order only. An update that changes no declared value (for example a label) is neither a change nor a gap; neither are non-contiguous `resourceVersion` values.

**Gap reasons.** No new acquisition-batch version is introduced. The ConfigMap-specific reasons (`configmap_continuity_lost`, `configmap_recreated`, `configmap_value_invalid`, `configmap_projection_refused`, `configmap_history_incomplete`, `configmap_multiple_objects`) are stated in the conversion report. In the bundle they make the ConfigMap batches **partial**, with the existing reasons (`changes_withheld`, `continuity_unproven`), so the engine's existing limiting-gap rule applies. Several declared objects never claim coverage: every ConfigMap batch is partial.

**Evidence identity.** A `configmap_change` is identified by (source, ConfigMap UID, `resourceVersion`). To keep that identity unambiguous, a declaration may hold **one key per ConfigMap** (`declaration_identity_conflict` otherwise), and the data key must be its catalog key (`declaration_key_mismatch`). One update therefore yields at most one `configmap_change`, and two changes always have different `resourceVersion` values. No conflicting identities can arise, so the identity contract is unchanged.

**Engine finding R2-E1 (reported under D13; resolved under rule profile 4 by D14, §11.7).** R2 proposal B13 requires that ambiguous consumption, meaning two pods that mount the projection reporting different values in force after the change, is never confirmed. The unchanged `config_limit_reduction` mechanism is satisfied by one pod's complete chain and does not consider a second mounting pod that reports another value, so that case **resolves**. Fixing it is a causal-rule change, which D13 does not authorize. It is held as an expected-failure test (`tests/engine/test_configmap_engine.py::test_b13_ambiguous_consumption_two_pods_reloading_different_values`) and needs a separate owner decision. The R2 workload runs one replica, so the live control does not exercise it. *D14 update:* under rule profile 4 this case is ambiguous (`mixed_configuration_consumption`), never confirmed; the expected-failure test is replaced by a passing regression test. Under rule profiles 1–3 it still resolves, unchanged, so historical results replay.

**Not authorized by D13:** any change to `mechanisms.py` or causal rules; any evaluator appointment, held-out family or independent evaluation; requalification K1–K4; accepting CA-DEC-006.

### <a id="d14"></a>11.7 D14: rule profile 4, consumption consistency (resolves R2-E1)

Approved by the product owner on 2026-12-08 ("GO — PR #53 R2 live verification and causal ambiguity resolution", section B). It authorizes one new, explicitly versioned set of causal rules. It does not accept CA-DEC-006, changes no evaluation threshold, and leaves T1–T7, S1–S2 and D12 unchanged. No new result schema and no broader engine redesign were needed.

**Versions.**

| Identifier | Value | Notes |
|---|---|---|
| Rule profile | 4 | `{timeline-rules: 0.3, mechanism-catalog: ca-mechanism-catalog/0.2-provisional}`, every other rule version as in profile 3 |
| Mechanism catalog | `ca-mechanism-catalog/0.2-provisional` | Catalog 0.1 plus one `config_limit_reduction` prerequisite. Its embedded record adds `added_prerequisites: {config_limit_reduction: [consumption_consistent]}`; the 0.1 record is unchanged |
| Hypothesis identity | digest of (catalog, mechanism, change) | The catalog in the digest is the plan's, so a 0.1 and a 0.2 hypothesis are never confused; 0.1 identities are unchanged |
| Collector | `tools/collect_k8s.py --causal-rules 0.2` | Needs `--ordering-rules 0.3` and `--configmap-declaration` (refused otherwise, `causal_rules_need_profile_5`). Default `0.1`: unchanged behaviour |

Unknown profiles (5, …), unknown catalogs and any mixture that is not exactly one profile are refused (`required_rule_versions`, `rule_profile`, the engine context). Profile 4 with a contract profile other than 5 is refused (`rule_profile_unsupported`); a recording other than 0.8 converted under profile 4 is refused (`recording_rules_unsupported`). The database checks that a result's rule versions equal its plan's; it keeps no catalog allow-list, so no migration is needed.

**Causal-rule specification (`consumption_consistent`, catalog 0.2 only; as amended, see "D14 amendment" below).** It is evaluated after the four 0.1 prerequisites of `config_limit_reduction`, which are unchanged. Everything is judged **at each chain's symptom**.
1. *Consumption lines:* `CONFIG_LOADED` or `CONFIG_RELOADED` lines whose typed `config_key` is the change's key, on pods that mount the changed ConfigMap, in the change's cluster and namespace. Lines for another key, or on pods that do not mount the projection, are never considered.
2. *Conflicting:* a consumption line whose `value_sha256` differs from the change's `after_value_sha256`. Values are compared only by digest.
3. *Chain:* a (load of the new value, symptom) pair that already satisfies `symptom_after_load`, so change < load < symptom strictly. With no chain: `unsatisfied` (`no_consumption_chain`).
4. *Each chain, on its own pod.* **Every** conflicting line is compared with the load and the symptom, including one whose time is before the change. Such a line is superseded by time order, unless its sequence number contradicts that order, which is a conflict. No early filter may hide a conflict (final amendment). For each conflicting line:
   - strictly before the load: superseded;
   - strictly after the symptom: not in force at it;
   - strictly between the load and the symptom: the chain is **broken**;
   - otherwise (the order cannot be established, including a sequence/time conflict): the chain is **unknown**.
5. *Each symptom:*
   - **supported** when one of its chains counts;
   - **unknown** when none counts and one is unknown;
   - **broken** otherwise.

   With no supported symptom: `unknown` (`consumption_order_unknown`) if any symptom is unknown or any conflict was found, else `unsatisfied` (`value_superseded_before_symptom`).
6. *Every other trusted mounting pod, at each supported symptom.* This includes pods with complete chains of their own, and values loaded before the change.
   - A conflicting line strictly after the symptom is not in force at it.
   - Otherwise it is **superseded** only by a load of the new value on that pod that is strictly after it **and strictly before the symptom**. Convergence after the symptom supersedes nothing. **Every** replacement is compared, with no early exit at the first superseding one, so a conflict with any replacement is seen (final amendment).
   - A line not superseded that is strictly before the symptom (directly, or by being before the change), with no replacement that could precede the symptom, is **mixed**.
   - Anything else (an overlapping or incomparable replacement or line) is **uncertain**.
7. *Result, in this order:*
   - any sequence/time conflict, unknown symptom or uncertain line → `unknown` (`consumption_order_unknown`);
   - a broken symptom beside a supported one, or a mixed line → `unknown` (`mixed_configuration_consumption`);
   - a conflicting line not provably before the change on a mounting pod whose identity is ambiguous → `unknown` (`pod_identity_ambiguous`);
   - otherwise `satisfied`.

   A clean chain never hides another chain's ambiguity, and another pod's value never contradicts or confirms a chain.
8. *Citations:* every pair the rule compares is cited with the ordering that decided it. That covers chains, superseded lines and their replacements, lines after the symptom, and conflicting, mixed and uncertain lines, with the pod records they are bound to.

*Ordering inside this prerequisite.*
- Time first: `timeinterval.compare`, exactly as in 0.1.
- For two log lines of **one container instance** (same source, pod UID, container and boot, both carrying the sequence envelope) with different `seq`:
  - time cannot order them: `seq` does, with basis `same_instance_sequence`. That is the instance's append order, which the pod-log derivation verifies; a sequence gap or a conflicting duplicate is a pod-log gap, which limits the hypothesis.
  - strict time order agrees with `seq`: time decides.
  - strict time order **contradicts** `seq`: the pair is `unordered` with basis `sequence_time_conflict`, and neither is preferred. The conflict is checked before any filtering, so it is always cited and always yields `consumption_order_unknown`.
- Sequence order establishes append order within one verified instance only. It never orders two instances, never orders the change, and says nothing about absolute event time or the authenticity of the telemetry.

`unknown` makes the hypothesis `unresolved` and the outcome abstains, with the reason lifted into the outcome reasons. Plan-window scope, clock domains, citations, contradictions and limiting gaps are exactly the 0.1 rules.

**Result schema.** Unchanged in structure. Under profile 4 only, results may carry new values in existing fields:
- the prerequisite key `consumption_consistent`;
- the reasons `no_consumption_chain`, `value_superseded_before_symptom`, `consumption_order_unknown` and `mixed_configuration_consumption`;
- the ordering bases `same_instance_sequence` and `sequence_time_conflict`;
- the catalog record's `added_prerequisites`.

**Compatibility matrix.**

| Rule profile | Timeline rules | Mechanism catalog | Contract profiles accepted | `consumption_consistent` | R2-E1 (two pods, different values) | Replay of existing bundles |
|---|---|---|---|---|---|---|
| 1 | 0.1 | 0.1 | unchanged | not evaluated | resolves (unchanged) | byte-identical (pinned digests) |
| 2 | 0.2 | 0.1 | 3, 4, 5 | not evaluated | resolves (unchanged) | byte-identical (pinned digests) |
| 3 | 0.3 | 0.1 | 3, 4, 5 | not evaluated | resolves (unchanged) | byte-identical (pinned digests) |
| 4 | 0.3 | 0.2 | 5 only | evaluated (as amended) | abstains, `mixed_configuration_consumption` | new; deterministic offline and in PostgreSQL |

Profile 4 and catalog 0.2 were unreleased when amended (nothing integrated, no stored result outside tests), so the amendment refines their specification in place under the same identifiers. Profiles 1–3 are unchanged (pinned digests).

**Live R2 lifecycle (GO section A).** CI run 48021315196 failed `collector-configmap-kind` for two reasons, both in the developer-authored test lifecycle and workload, not in the rules:
1. The lifecycle scaled the Deployment to zero at the end of the session. A Deployment update without a new revision is a withheld change, so the Deployment batch was partial (`changes_withheld`). Window narrowing then refused (`unclean_batches`), and the limiting gap made the hypothesis unresolved.
2. The workload logged `POOL_EXHAUSTED` on the tick right after the reload, within one log-stream rotation, so the reload and symptom brackets overlapped.

The fix:
- The Deployment and pod are never touched during the session.
- The workload reports exhaustion as an alerting policy: only after `SATURATION_S` (15 s) of saturation under the value in force, at most three times per episode, 5 s apart, while `HEARTBEAT` continues.
- The completeness rules, the deployment-watch rule and the causal rules are unchanged; no evidence is discarded and no timestamp is synthesized.

**D14 amendment: causal correctness closeout (product owner, 2026-12-08).** Approved by "GO — D14 amendment: causal correctness closeout" on PR #53, starting from `7d6accc`. The D14 acceptance review of `7d6accc` found two defects, reproduced by probes:

1. **Sequence silently overrode time.** Within one instance, `seq` was used even when strict time brackets contradicted it:
   - a conflicting line with a lower `seq` than the load, but strictly between the load and the symptom in time, **resolved**, uncited;
   - the reverse case was rejected without reporting uncertainty.

   Fixed by the `sequence_time_conflict` rule above: always unknown, always cited, and never filtered out by an "after the symptom" check or hidden by another clean chain.
2. **Late convergence concealed mixed consumption.** Another pod counted as superseded if it loaded the new value at *any* later time, so a pod that ran another value through the symptom and converged afterwards **resolved**. Fixed by judging every other pod at each chain's symptom (item 6). The same principle now also covers:
   - pods with chains of their own;
   - values loaded before the change and never replaced, which the first version treated as history;
   - several symptoms on one pod, where a value change between them is mixed (item 7).

No 0.1 prerequisite, plan-window, clock-domain, contradiction or limiting-gap rule changed.

*Regression tests* (all passing):
- `tests/engine/test_consumption_consistency.py`:
  - A1: both probes, a conflict on the chain itself, a conflict not hidden by the after-symptom filter or by another clean chain;
  - A2: agreement, missing and overlapping brackets, another boot never sequence-ordered;
  - B1: convergence before, during and after the symptom, moving away after it, start-up values replaced or not;
  - B2: two symptoms on one pod, a later clean chain beside an earlier unknown one, another pod with its own chain, two clean pods;
  - C7 (updated);
  - citations of superseded, replacement and conflicting lines throughout.
- `tests/collector/test_configmap_session.py`, through the complete profile-4 pipeline (fake API, collector, recording 0.8, conversion, replay, engine):
  - a dropped line (`sequence_gap`) and a forged conflicting duplicate of the reload (`identity_conflict`) both abstain with limiting gaps;
  - a second mounting pod that keeps 16 is never confirmed.
- `tests/integration/test_configmap_db.py`: the mixed scenario's PostgreSQL result equals the offline result byte for byte.
- C1 (single pod), C10 (profiles 1–3 pinned digests) and C12 are unchanged and pass.

*Live mixed-consumption control.* The `collector-configmap-kind` job adds a second consumer, `checkout-api-pinned` (`deploy/kind/incident-r2-pinned.yaml`), mounting the same projection through `subPath`, which Kubernetes never updates. After the positive R2 session:
1. the projection is restored to 16, and `checkout-api` reloads it;
2. the pinned pod starts on 16;
3. a fresh session lowers the projection to 4, and `checkout-api` reloads 4 and reports the symptom while the pinned pod keeps 16.

The checker requires:
- not confirmed;
- the four chain prerequisites satisfied;
- `consumption_consistent` unknown;
- the pinned pod's line and pod record (with its `subPath` mount) cited;
- no contradiction.

The pinned pod's start-up line is written before that session's collection begins, so it has no observed time. The expected reason is therefore `consumption_order_unknown` rather than `mixed_configuration_consumption`, which is verified offline only. The collector token for that job is 45 minutes (was 30) to cover the extra session.

**D14 final correctness amendment (product owner, 2026-12-08).** Approved by "GO — PR #53 final D14 correctness amendment", starting from `5fa6c60`. The final verification of `5fa6c60` (CI run 48065519962, all eight jobs green) found two more ways a sequence/time conflict could be hidden. Both are fixed by a two-line change in `_consumption_consistency`:
1. **Early filter.** On the chain's own pod, conflicting lines were first filtered with `_not_before(change)`. A line whose bracket was strictly before the change but whose `seq` lay between the reload and the symptom was dropped, its conflict never seen, and the case **resolved**. The filter is removed. Every conflicting line on the chain pod is compared (item 4), and a line before the change is still superseded by time unless its sequence contradicts it.
2. **Early exit.** In the other-pod replacement loop, the first superseding replacement ended the loop, so a later replacement's conflict with the same line was never examined. Whether a case resolved depended on evidence iteration order: 21 of 33 variants **resolved**. The `break` is removed, and every replacement is compared (item 6).

No uncertainty, contradiction, temporal-ordering or evidence-gap safeguard changed; both changes only add comparisons.

*Regression tests* (`tests/engine/test_consumption_consistency.py`, class `A3FinalCorrections`):
- probe 5;
- all 33 probe-6 variants as subtests, each unknown, with the conflicting line and the conflicting replacement cited under `sequence_time_conflict`;
- evidence-order invariance over probe 5, the R2-E1 case, the single-pod case and all 33 variants:
  - with every per-pod evidence list the rule iterates reversed, the results are byte-identical;
  - with the input observations reversed, the hypotheses (prerequisites, citations, orderings) and the outcome are identical (the result's input binding legitimately changes).

Against the uncorrected code, these tests fail as follows: probe 5, the same 21 probe-6 variants, and all 33 order-invariance cases. Profiles 1–3 keep their pinned digests.

*Live mixed-consumption control, strengthened.*
- **Batches:** the checker requires every batch clean (complete or empty) and no limiting gap, so the abstention is attributable to consumption consistency. It prints sanitized diagnostics into the CI job log when any batch is not clean: batch outcomes, pod-log gap reasons, and per-instance continuity summaries.
- **Citations:** it derives the cited evidence IDs from the bundle exactly as the evidence contract does. It then requires a cited line of the pinned pod carrying the conflicting value 16, the record of the **same** pod (same UID and name) mounting the projection through `subPath`, and the ordering that decided that line. The earlier assertion did not intersect the pinned log-line set with the cited evidence.
- **Cause of the previous partial batch:** in run 48065519962 the session's pod-log batch was partial. `checkout-api` had then logged past the collector's declared per-instance byte budget (65,536 bytes; the history read alone exceeds it).
- **Lifecycle fix:** before collection, `checkout-api` now gets a fresh instance (rollout restart, old pod fully deleted, status allowed to settle). No limit is raised, no evidence is discarded and no continuity is manufactured.
- **Offline coverage:** the checker is also run offline on the fake mixed recording (accepted), and the same recording is refused as `resolved`.
- **Artifacts:** diagnostics stay in the job log rather than an uploaded artifact, which would add a new third-party action to the supply-chain inventory.

**Not authorized by D14:** changing rule profiles 1–3 or their results; any evaluator appointment, held-out family or independent evaluation; requalification K1–K4; accepting CA-DEC-006; integrating PR #53.

> **Addendum (2026-12-09, [CA-MS-00 record reconciliation](../../platform/ca-ms-00/README.md)).** This list remains accurate: D14 did not authorize integrating PR #53. Integration was authorized separately by the product owner's "Final R2 integration and milestone closeout" GO of 2026-12-08 and happened the same day (`72dac11`); see the [integration record](../integration.md#retrospective-50-53).
