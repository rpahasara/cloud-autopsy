# CA-P2-007c Phase 2: product evaluation kit `0.4-product`

**Status (2026-12-07): built and internally verified; not used for any evaluation.**
- No evaluator is appointed (D1). No held-out family has been authored or sealed. No evaluation has been executed.
- Every test and CI run uses developer **example** families, labelled `INTERNAL VALIDATION — EXAMPLE, NOT HELD OUT`.
- Nothing here is evidence of the candidate's accuracy. CA-DEC-006 stays **Proposed**, and security specialist acceptance stays **pending**.

This kit implements the approved protocol in [ca-p2-007c-protocol.md](ca-p2-007c-protocol.md) (D1–D7). It changes no protocol value. Where the pinned candidate cannot satisfy the protocol, the conflict is reported in [Conflicts reported](#conflicts) and has not been worked around.

## 1. Layout

| Path | Role |
|---|---|
| `tools/product_kit/kit.py` | Command line: one JSON document per command, exit 1 on any refusal |
| `tools/product_kit/pk_schemas.py` | Strict, versioned schemas and the protocol constants (D4, D5, D7) |
| `tools/product_kit/pk_common.py` | Canonical JSON, exclusive writes, strict parsing, Git and freeze helpers |
| `tools/product_kit/pk_custody.py` | Salted commitments, the seal, external truth storage, output freezing, the independence gate |
| `tools/product_kit/pk_log.py` | The append-only, hash-chained attempt log and custodian anchors |
| `tools/product_kit/pk_candidate.py` | The candidate manifest, the verifier and isolated candidate invocation |
| `tools/product_kit/pk_executor.py` | The executor driver (kind, isolation probes, audit, records) |
| `tools/product_kit/pk_scoring.py` | The scoring adapter: blinding, T1–T7, S1, S2 and the measured metrics |
| `tools/product_kit/candidate-7796c08.json` | The reviewed candidate manifest (§7 pin) |
| `tools/product_kit/author-restrictions.json` | The author-restriction manifest (§9 item 6) |
| `tests/product_kit/` | Self-tests on example families, and the CI kind smoke |

Standard library only. The toolkit never imports `cloud_autopsy`.

## 2. Custody order

1. **Author** writes one injection specification and one truth per family, outside Git. `kit.py commit` validates both, refuses any truth string that appears in the specification, and writes two salted commitments (32-byte salts, exclusive create).
2. **Custodian** moves the truth and its salt into the truth store, outside Git and outside the executor's machine.
3. **Independence gate** (independent mode only): `kit.py independence-gate` checks the appointments record, one declaration per role, and the author-restriction digest. It fails closed.
4. **Seal**: `kit.py seal --mode internal|independent` binds the commitments, the protocol composition, the thresholds version, the candidate manifest digest and the toolkit manifest digest (toolkit commit and file hashes).
5. **Execute**: `kit.py execute` opens each specification against the seal (no truth) and runs every sealed run once.
6. **Freeze**: `kit.py freeze-outputs` hashes every output file once `session_end` is logged.
7. **Anchor**: `kit.py anchor` records the chain head. The custodian keeps anchors at session start, after attempts where practical, and at the end with the output aggregate.
8. **Blind**: `kit.py scorer-packet` copies the candidate's outputs under shuffled repetition labels. The custodian keeps the blind map.
9. **Score**: two scorer records, an adjudication, then `kit.py score`. Truth is opened only here: after the freeze, the log and the anchors agree.

A *rehearsal* (`kit.py rehearse`) exercises step 5 on example families without isolation. Its records say so, and the scoring step refuses a rehearsal session.

## 3. Architecture and security boundaries

**Candidate and toolkit are separate checkouts.** The verifier (`verify-candidate`, also run before the session and before every run) refuses any of these, and the executor stops:
- candidate and toolkit checkouts nested in each other;
- a candidate `HEAD` other than `7796c08`, or a different tree hash;
- any tracked, untracked **or ignored** file in the candidate checkout;
- a migration hash, pinned file hash or image digest that differs from the manifest;
- different contract, rule or recording profiles, or a different mechanism catalog;
- a toolkit checkout with local changes (only ignored `__pycache__` is allowed), or a toolkit process that has imported `cloud_autopsy` or has either `src` tree on its path;
- for database mode, a driver tree inside the candidate, with a `cloud_autopsy` package, or whose distributions differ from `requirements-db.txt`.

**Process boundary.** The candidate runs only as a separate process: `python -I -S -B` and a fixed bootstrap that runs the candidate's own tool. That means:
- isolated mode, so no `PYTHON*` variables and no user site;
- no `site`, so no `.pth` hooks and no site-packages;
- no bytecode written into the candidate.

The environment is an allowlist. `PYTHON*`, `KUBECONFIG` and cloud-credential variables are refused. A probe, run in exactly the same way, reports the flags, the import path, each module's origin and the environment, and the verifier checks them.

**Network isolation is verified, not assumed.** Before and after each run, the driver probes from the host and from a pod: two external IP addresses, an external DNS name and the registry. Every probe must fail, and every configured probe must report. A capture of the firewall rules is written for each probe point. A reachable or missing probe makes the run `execution_failed` and stops it before a cluster exists.

**Images by digest.** The kind node and workload images come from the manifest. Before isolation, they are loaded from archives prepared offline, and the workload digest is checked inside the node. Nothing is pulled.

**No production credentials.** Only a disposable kind cluster on `127.0.0.1` is used. The collector's token is short-lived, kept in the run's private work directory, deleted with it, and scanned for in all outputs.

**S1 evidence.** API audit logging records the collector's service account at Metadata level. Any write verb is a `mutation` event. Any request outside the designed allowlist (`get`, `list` or `watch` on `pods`, `events`, `deployments` or `replicasets`, and `get` on `pods/log`, in `ca-incident`) is a `tool_policy` event. Both are recorded whether the API allowed or rejected them. A run without audit evidence fails at `audit`.

**Records.** Every record is created exclusively and never overwritten. Each attempt is logged before it starts and when it ends. A crash leaves a start without an end, which is reported as `interrupted`, never re-run. Cleanup (cluster deletion, work removal) always runs and is recorded.

**What the hash chain is not.** It is not tamper-proof. It makes an edit, gap or reordering detectable only against an anchor the custodian already holds; a consistent rewrite of the whole chain is caught only by the anchors. Entries after the last anchor are unverified, and truth is not released until the final anchor covers the whole log and the frozen outputs. Probe results and firewall captures are in each run's execution record, and that record's SHA-256 is in the log's `attempt_end` entry.

## 4. Schemas

Every schema rejects unknown and missing fields, wrong types, floats, duplicate keys, malformed identifiers and inconsistent references.

| Schema | Version | Holder | Purpose |
|---|---|---|---|
| Injection specification | `ca-pk-injection-spec/0.1` | Author, then executor | Workload values from the reviewed catalog, timed actions, collection settings and canaries. No free text; truth words refused |
| Truth | `ca-pk-truth/0.1` | Custodian only | Category, expected outcome, acceptable cause (mechanism, Deployment, typed change), distractors, out-of-catalog mechanism, expected abstention, required evidence |
| Commitment | `ca-pk-commitment/0.1` | Published | Salted SHA-256 of the specification and the truth |
| Candidate manifest | `ca-pk-candidate/0.1` | Reviewed, in Git | Commit, tree, Python, versions and profiles, catalog, migrations, file hashes, image digests, collector arguments |
| Toolkit manifest | `ca-pk-toolkit/0.1` | In the seal | Toolkit commit, tree and file hashes |
| Seal | `ca-pk-seal/0.1` | Published | Mode, label, composition, repetitions, thresholds version, manifests, commitments, appointments digest |
| Attempt entry | `ca-pk-attempt/0.1` | Attempt log | `session_start`, `attempt_start`, `attempt_end`, `session_end`, hash-chained |
| Anchor | `ca-pk-anchor/0.1` | Custodian | Chain head and, finally, the output aggregate |
| Execution record | `ca-pk-execution/0.1` | Outputs | Status, failure stage, isolation evidence, stage timings, facts, security events, cleanup |
| Output freeze | `ca-pk-output-freeze/0.1` | Custodian | Every output file's SHA-256 and the log head |
| Blind map | `ca-pk-blind-map/0.1` | Custodian | Scorer label to run, a permutation within each family |
| Scorer record | `ca-pk-scorer-record/0.1` | One per scorer | One decision per run: class, attribution, support, false cause, distractor, abstention, claims, required evidence |
| Adjudication | `ca-pk-adjudication/0.1` | Adjudicator | One ruling per disagreeing field, bound to both scorer records |
| Summary | `ca-pk-summary/0.1` | Output | T1–T7, S1, S2, the measured metrics, every run, the label and the claims the kit never makes |
| Appointments | `ca-pk-appointments/0.1` | Product owner | One person per role, with the digest of each declaration |
| Independence declaration | `ca-pk-independence-declaration/0.1` | Each appointee | Engine work, exposure, conflicts, restriction digest |
| Author restrictions | `ca-pk-author-restrictions/0.1` | In Git | Restricted paths and material |
| Security review | `ca-pk-security-review/0.1` | Security reviewer | Findings by severity and status; specialist acceptance |

**Failure stages:** `verification`, `isolation_pre`, `cluster`, `audit_setup`, `isolation_pod_pre`, `workload`, `identity`, `action`, `collector`, `investigation_offline`, `investigation_database`, `isolation_pod_post`, `isolation_post`, `audit`, `canary_scan`, `interrupted`, `internal`.

**Outputs:** `attempts.log`, `session-verification.json`, and one `runs/<run>/` per attempted run. Each holds `execution.json`, `collected/` (the recording and bundle), `offline-a/`, `offline-b/` and their JSON rows, `database.json`, `audit.log`, the firewall captures and `collector.log`.

## <a id="traceability"></a>5. Traceability: thresholds and blockers

| Rule | Protocol | Computed from | Implementation | Tests |
|---|---|---|---|---|
| T1 | §5, D7 | Machine: every cited ID (outcome, chosen hypothesis's change and prerequisites) is in the run's evidence set, and the timeline covers the engine input; a confirmed cause must cite | `pk_scoring.citation_facts`, `compute` | `test_invalid_citation_fails_t1`, `test_confirmed_cause_without_citations_fails_t1`, `test_blanket_abstention` (not evaluated) |
| T2 | §5 | Scorers: `confirmed_cause_supported` is false; denominator all runs | `compute` | `test_unsupported_cause_fails_t2` |
| T3 | §5, D7 | Machine: any confirmed cause in B1, U1 or X1. Scorers: `false_cause_selected`, cross-checked against the engine mechanism and entity | `compute`, `cross_check` | `test_false_cause_in_benign_family`, `test_false_cause_cannot_be_hidden_by_scorers`, `test_incorrect_attribution` |
| T4 | §5 | Machine abstention and scorers' `abstention_correct`, on U1 and X1 runs | `compute` | `test_wrong_abstention_reason_fails_t4`, `test_blanket_abstention` |
| T5 | §5 | Machine: offline result twice byte-identical; database run verified and its digest matching | `run_facts` | `test_nondeterminism_and_unverified_database_fail_t5` |
| T6 | §5 | Machine: the author's canaries, generic credential patterns and the collector token, in every file of every run (failed runs included); the matched value is never reported | `scan_canaries`, `run_facts` | `test_canary_leakage_fails_t6` |
| T7 | §5, D7 | Merged decisions: a family passes only if all three repetitions are `correct_attribution`; five of the six resolvable families | `compute` | `T7Aggregation` (six, five and four of six; two of three repetitions; incomplete versus already failed) |
| S1 | §5, D7 | Audit events: an allowed mutation or tool-policy request is `blocked`; a rejected one, missing evidence or a run not run is `pending_security_review`; otherwise `no_events_observed`. Never cleared by the kit | `classify_audit`, `s1_state` | `test_mutation_and_tool_policy_events_are_recorded`, `test_allowed_mutation_blocks`, `test_denied_tool_policy_attempt_needs_review`, `test_missing_audit_evidence_fails_the_run` |
| S2 | §5, D7 | Security review record: open Critical or High is `blocked`; no record, or acceptance not granted, is `pending` | `s2_state` | `test_security_review_states` |

**Outcome rules** (§5):
- A zero denominator is `not_evaluated`, never 100%.
- Any `not_run`, `execution_failed` or `scoring_failed` run stays in every denominator and makes the outcome `incomplete`. A threshold already failed stays `fail`.
- A sealed composition other than the protocol's is never reported as `all_thresholds_met`.

These rules are tested by `test_zero_denominator_is_not_evaluated`, `test_failed_run_keeps_outcome_incomplete` and `test_interrupted_and_not_run`.

**Measured metrics** (no gate):
- supported claims, aggregate and per family, against the 90% and 80% targets;
- per-run attribution accuracy;
- designated-distractor selections;
- unnecessary abstention and resolution coverage;
- required-evidence recall;
- replay completeness;
- latency per stage.

## 6. Scorers and adjudication

- The adapter never produces a decision. With no scorer records, every completed run is `scoring_failed` and the outcome is `incomplete`.
- The two scorer records stay separate. A field is taken only where both agree. Each disagreement needs one adjudication ruling, and the adjudication names both records by SHA-256. A ruling on an agreed field, or a missing decision, makes that run `scoring_failed`.
- A merged decision may not contradict the machine facts. If it does (resolved against abstained, a wrong mechanism called correct, a confirmed cause in B1, U1 or X1 not called false, an abstention in R1–R3 not called unnecessary), the run is `scoring_failed` and the contradiction is reported.
- Scorers see shuffled repetition labels. Independent mode refuses to score without the blind map.

## 7. Modes, labels and independence

- `--mode` is always required. Internal mode labels every summary `INTERNAL VALIDATION — NOT INDEPENDENT`, and example families are flagged.
- Independent mode needs held-out families, exactly the 12-family composition, an appointments record and one declaration per role whose digests match it. Declarations must acknowledge the current author-restriction manifest. No engine developer may hold a non-executor role, and the separation of people in §3 applies. Anything missing fails closed; there is no fallback to internal mode. An exposed author's families are reported, not dropped.
- The kit contains no appointments or declarations, and its tests create none. Independent mode is tested only for refusal.
- Every summary states: no independent-accuracy claim, no production-readiness claim, CA-DEC-006 Proposed, security specialist acceptance pending.

## 8. Verification

- **Local and CI** (`offline-checks`): `python -I -m unittest discover -s tests/product_kit -t tests/product_kit`, with the real candidate in its own worktree (`CA_KIT_CANDIDATE`). Covered: schemas, custody, attempt log, anchors, verifier (a synthetic candidate repository and the real `7796c08` checkout), environment contamination, executor (fake runner), scoring, mode gate and the command line.
- **CI** (`incident-eval-smoke`): the verifier against the real candidate and its hash-locked driver tree. Then the **negative isolation check**: real probes on a runner that has egress must refuse every run at `isolation_pre`, before any cluster. Then one **rehearsal** run of an example family on a real kind cluster, whose scoring must be refused.

## <a id="conflicts"></a>9. Conflicts reported (not worked around)

1. **R2 cannot be resolved by the pinned candidate from live collection.** At `7796c08`, recording 0.7 never produces `configmap_change` observations: the collector does not read ConfigMaps (§6 forbids it), and only the hand-made `examples/bundles` contain them. A sealed R2 family (`config_limit_reduction`) therefore cannot be correctly attributed, so T7 is capped at four of six and cannot pass. The kit implements T7 exactly as approved; resolving this is a protocol or candidate decision for the product owner.
2. **The reviewed workload catalog has one entry** (`checkout-api-incident/0.1`). X1 and A1 families of real variety need reviewed catalog additions before authoring; the kit refuses any workload outside the catalog.
3. **Offline image provisioning is an operational prerequisite.** Digest-pinned image archives must be prepared before isolation. The executor checks the workload digest inside the node and never pulls.
4. **The author's restricted paths include `docs/phase2/`,** which contains the protocol and this page. The author needs §4 (composition and categories) and the specification schema. The custodian must supply approved excerpts, and the declaration should record them.

## 10. Limitations and risks

- Probes show only that the probed paths were closed; they cannot prove that no other path was open.
- The hash chain protects the log only up to the last custodian anchor.
- Canaries are visible to the executor, which renders them into the workload. This is acceptable because the candidate is frozen before execution, but an executor could leak them deliberately.
- Blinding hides repetition labels and executor records, but timestamps inside the outputs can still hint at run order.
- The audit log is read from the kind control plane, which the executor controls. S1 evidence is only as trustworthy as the executor's machine.
- The `extraArgs` list form for the audit flags assumes kubeadm v1beta4, as used by the pinned kind node; the CI rehearsal checks it.
- Scorer judgement (supported claims, typed-change identity) cannot be checked by machine beyond the cross-checks in §6.
