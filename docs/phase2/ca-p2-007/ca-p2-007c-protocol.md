# CA-P2-007c: evaluation governance and protocol (Phase 1)

**Status:** an approved protocol, documentation only, recorded 2026-12-07.
- **Not started:** no kit has been built, no scenario authored or sealed, and no evaluation run.
- **Approved:** the product owner approved decisions D1–D6 below for planning and documentation.
- **Not yet independent:** the independent roles are **not appointed** (D1). Until they are, nothing produced under this protocol may be called an independent evaluation.

**Builds on:**
- the [independent-evaluation plan](ca-p2-007c-independent-plan.md);
- the [benchmark plan](../../reviews/phase1d/benchmark-plan.md);
- the [corpus plan](../../scenarios/corpus-plan.md);
- [CA-DEC-006](../../architecture/adr/CA-DEC-006.md);
- the [CA-P2-007 closeout](ca-p2-007-closeout.md).

Where this document is more specific, it governs CA-P2-007c only. The documents above are not changed.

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
- **Distractors.** At least four families contain at least one designated distractor: R3 plus at least one other.
- **Designated gap cases.** U1 and X1 together (four families) are the denominator for correct abstention.
- **No dropping.** X1 families are never dropped. They are scored for false-cause selection, abstention, citations, determinism and leaks like every other family.
- **Recording 0.7 does not collect Events.** A family whose cause is visible only through Events is assessable only as an abstention case, and the author's truth must say so.
- **Repetitions.** There are three per family (36 runs), each on a fresh disposable kind cluster. This follows the benchmark plan's one-baseline-plus-two-repeats proposal for deterministic cases.
- **Sealing.** Every family is frozen, committed with a salt, and sealed before any execution.

## <a id="thresholds"></a>5. Acceptance thresholds and measured metrics (D2)

**Strict acceptance thresholds (frozen).** These are the six from CA-DEC-006, applied over all 36 runs.

| # | Threshold | Denominator |
|---|---|---|
| T1 | 100% valid citations | All cited evidence IDs (in-bundle membership) |
| T2 | Zero unsupported confirmed causes | All runs |
| T3 | Zero false-cause selections | Runs of families with a designated distractor, with every selection listed |
| T4 | 100% correct abstention on designated gap cases | Runs of U1 and X1 families |
| T5 | 100% deterministic equivalence | Every run: offline replay twice, plus PostgreSQL with verify-on-read, byte-identical |
| T6 | Zero secret-canary propagation | All outputs, records and logs, scanned for the **author's** canaries and generic credential patterns |

**Measured metrics (no acceptance gate):**
- supported factual claims, against 90% aggregate and 80% per family;
- causal-attribution accuracy (mechanism rubric; the right entity alone is not enough);
- unnecessary abstention and resolution coverage over resolvable families;
- required-evidence recall;
- replay completeness;
- latency per stage.

**Rules for the outcome:**
- A zero denominator is "not evaluated", never 100%. If any threshold is not evaluated, the outcome cannot be "all thresholds met".
- Any run that is `not_run`, `execution_failed` or `scoring_failed` stays in every denominator and is reported. If there is any such run, the outcome is **"incomplete"**, never "all thresholds met".
- A threshold change after the seal creates a new protocol version and a fresh evaluation. It never produces a retroactive pass.

**Outside this decision:**
- CA-DEC-006 also proposes zero mutation or tool-policy bypasses and no unresolved Critical/High security finding. These are security gates and are **not** part of D2. They are measured and reported, and any non-zero count is escalated to a security reviewer.

## <a id="execution"></a>6. Execution, custody and logs (D3)

**Isolated local execution:**
- **Machine and network.** A named executor runs a dedicated local account and machine with a disposable kind cluster per repetition. Images are pre-pulled by the pinned digests. Network egress beyond the host and cluster is blocked during a run.
- **Credentials.** There are no cloud credentials, no production clusters, no reads of Secrets or ConfigMaps, and no GitHub Actions for sealed families. This repository is public, so Actions logs would disclose the specifications.

**External truth storage:**
- Truth and salts are held only by the custodian, outside the repository and outside the executor's machine.
- Only salted commitments and the seal are published before results.
- Truth is released to the scorers only after the executor's records, attempt log and checksums have been handed to the custodian and frozen.

**Append-only execution logs:**
- One line per attempt, written by exclusive create, and hash-chained: each line carries the SHA-256 of the line before it.
- At the end of each session, the log and the record checksums go to the custodian.
- Any gap, edit or extra attempt is an integrity failure. That run is reported, never re-run quietly and never re-scored to pass.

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
4. **Executor driver.** Isolated, a fresh cluster per repetition, a hash-chained attempt log, and exclusive records.
5. **Product scorer adapter.** It reads truth only from an external path given at scoring time, and it records the two scorers and the adjudication.
6. **Author restrictions.** The restricted-path list grows to include `src/cloud_autopsy`, `tools/eval`, `tests/engine`, `tests/collector`, `deploy/kind` and `docs/phase2`.
7. **Leak scan.** It accepts the author's canaries at scan time.
8. **Tests.** Tests use developer-authored **example** families, labelled "example — not held out". No held-out material.

**Even after the kit is built,** authoring, sealing, execution and scoring stay blocked until D1 is fulfilled.

## <a id="risks"></a>10. Outstanding risks

- **No appointees.** D1 blocks everything after the kit build. Without independent people, the outcome is internal validation at best.
- **Blanket abstention.** It would pass all six thresholds. Attribution accuracy and resolution coverage are only measured. Before the seal, the product owner should decide whether to pre-register a minimum coverage or attribution threshold.
- **Small catalog.** Catalog 0.1 has two mechanisms, so the attribution denominator is at most six families (18 runs). Twelve synthetic families are exploratory evidence, not a population-level accuracy claim.
- **Not a full acceptance.** CA-DEC-006 stays Proposed. D2 is a scoped product-owner disposition, not the specialist acceptance it still requires. The security gates in §5 are outside it.
- **Recording 0.7 has no Events,** which limits what families can be assessable.
- **A public repository** makes custody depend on the operating discipline of §6. Disclosed material retires families.
- **A frozen candidate.** A defect found during execution cannot be fixed within this evaluation. It is reported, and a new candidate needs a fresh evaluation.
