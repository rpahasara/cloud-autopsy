# CA-P2-007c Phase 2: product evaluation kit `0.4-product`

**Status (2026-12-07): built and internally verified; not used for any evaluation.**
- No evaluator is appointed (D1). No held-out family has been authored or sealed. No evaluation has been executed.
- Every test and CI run uses developer **example** families, labelled `INTERNAL VALIDATION — EXAMPLE, NOT HELD OUT`.
- Nothing here is evidence of the candidate's accuracy. CA-DEC-006 stays **Proposed**, and security specialist acceptance stays **pending**.

This kit implements the approved protocol in [ca-p2-007c-protocol.md](ca-p2-007c-protocol.md) (D1–D7, and the Phase 2 closeout decisions D8–D12 in its §11). It changes no protocol value. Where the pinned candidate cannot satisfy the protocol, the conflict is reported in [Conflicts reported](#conflicts) and has not been worked around.

## 1. Layout

| Path | Role |
|---|---|
| `tools/product_kit/kit.py` | Command line: one JSON document per command, exit 1 on any refusal |
| `tools/product_kit/pk_schemas.py` | Strict, versioned schemas and the protocol constants (D4, D5, D7) |
| `tools/product_kit/pk_common.py` | Canonical JSON, exclusive writes, strict parsing, Git and freeze helpers |
| `tools/product_kit/pk_custody.py` | Salted commitments, the seal, external truth storage, output freezing, the independence gate |
| `tools/product_kit/pk_log.py` | The append-only, hash-chained attempt log and custodian anchors |
| `tools/product_kit/pk_sign.py` | Authenticated custody (D10): trust root, owner-signed signer registry, SSH signature verification of appointments, declarations and anchors |
| `tools/product_kit/pk_identity.py` | The separate candidate identity: boundary and database probes (F2) |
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
3. **Independence gate** (independent mode only): `kit.py independence-gate` checks the following, and fails closed:
   - the owner's trust root, against a fingerprint the verifier obtained out of band;
   - the owner-signed signer registry chain;
   - the owner-signed appointments;
   - one appointee-signed declaration per role;
   - the author-restriction digest.

   See the [custody design](ca-p2-007c-custody-design.md).
4. **Seal**: `kit.py seal --mode internal|independent` binds the commitments, the protocol composition, the thresholds version, the candidate manifest digest and the toolkit manifest digest (toolkit commit and file hashes).
5. **Execute**: `kit.py execute` opens each specification against the seal (no truth) and runs every sealed run once.
6. **Freeze**: `kit.py freeze-outputs` hashes every output file once `session_end` is logged.
7. **Anchor**: `kit.py anchor` records the chain head. The custodian keeps anchors at session start, after attempts where practical, and at the end with the output aggregate. For an independent seal, each anchor is bound to the seal (`ca-pk-anchor/0.2`) and signed by the appointed custodian on the custodian's own machine.
8. **Blind**: `kit.py scorer-packet` copies the candidate's outputs under shuffled repetition labels. The custodian keeps the blind map.
9. **Score**: two scorer records, an adjudication, then `kit.py score`. Truth is opened only here: after the freeze, the log and the anchors agree, and, for an independent seal, only after every anchor's signature has been verified.

A *rehearsal* (`kit.py rehearse`) exercises step 5 on example families without isolation. Its records say so, and the scoring step refuses a rehearsal session.

## 3. Architecture and security boundaries

**Candidate and toolkit are separate checkouts.** The verifier (`verify-candidate`, also run before the session and before every run) refuses any of these, and the executor stops:
- candidate and toolkit checkouts nested in each other;
- a candidate `HEAD` other than `7796c08`, or a different tree hash;
- any tracked, untracked **or ignored** file in the candidate checkout;
- a migration hash, pinned file hash or image digest that differs from the manifest;
- different contract, rule or recording profiles, or a different mechanism catalog;
- a toolkit checkout with local changes (only ignored `__pycache__` is allowed), or a toolkit process that has imported `cloud_autopsy` or has either `src` tree on its path;
- for database mode, a driver tree inside the candidate, with a `cloud_autopsy` package, or whose distributions differ from `requirements-db.txt`;
- a driver-tree file that is not listed in a distribution's `RECORD`, has a different hash, is missing, or escapes the tree (the installed versions alone are not trusted);
- an interpreter whose executable does not resolve to the configured path.

**Two kinds of integrity, reported separately** (`session-verification.json`):
- **Trusted-artifact verification** (`trusted`): checked against values a reviewer fixed before the session. The chain for the driver tree is: the reviewed candidate manifest (in the toolkit's Git) pins `requirements-db.txt`; its SHA-256 hashes admit exactly one set of wheels (`--db-wheels`); every installed file must be byte-identical to the member of an admitted wheel, and nothing else may be installed except the metadata pip writes. Bytecode is refused (install with `--no-compile`). This does not trust the installed `RECORD` files, which an attacker can rewrite together with the file they describe; a test shows exactly that case passing the `RECORD` check and failing this one.
- **Session drift detection** (`integrity`): the interpreter's path, SHA-256 and version, a digest over the standard library, the driver tree's `RECORD` check and digest, and the path and SHA-256 of `kind`, `kubectl` and `docker`. These show only that nothing changed during the session, not that it was right to begin with. Any drift before a later run stops that run at `verification`.
- The interpreter, standard library, `kind`, `kubectl` and `docker` have no independently trusted value in the kit today. In CI, `kind` and `kubectl` are checked against pinned SHA-256s when downloaded; the interpreter comes from the runner's tool cache. An evaluation host should pin the interpreter build the same way (recommendation, §12).

**Separate candidate identity (F2).** Every candidate step (boundary probe, collector, offline investigations, database provisioning, database probe, database investigation) runs as a separate unprivileged OS user (`candidate_user`). An execution refuses to start without one. The executor reaches that user only through `sudo -n -u <user>`, which the infrastructure grants to the executor and never to the candidate; the environment is exact (`env -i` with the allowlist) and holds no secrets. Layout per run:
- the executor's work directory (driver kubeconfig and token, the database bootstrap secret) and the outputs are mode `0700`, so the candidate cannot read them;
- a candidate directory under `candidate_work_root` (setgid, group = the candidate's group) with `input/` and `cred/` (readable, not writable, by the candidate) and `scratch/` (the only place it writes, including `HOME` and `TMPDIR`);
- candidate outputs are copied into the evidence after each step, and later steps read the executor's copy, so the candidate cannot change what is scored;
- after every candidate step, every process of the candidate user is killed.

**Boundaries are tested, not assumed.** In every run (stage `candidate_boundary`, before the collector) a probe runs as the candidate and must find each of these denied, with positive controls (it can read the candidate tool and its token, and write its scratch directory):
- its effective user is neither root nor the executor; it belongs to no privileged group (`docker`, `sudo`, `adm`, `lxd`, `disk` and others);
- every container-runtime socket (Docker, containerd, Podman, CRI-O, BuildKit) refuses a connection; `sudo -n true` fails;
- reading the executor's work directory, driver kubeconfig and token, the outputs, any configured protected path (in CI, the specifications and truth store, and the executor's home), and the executor's process environment;
- creating files in the toolkit, the candidate checkout, its `src` and `tools`, the candidate's own input and credential directories, the interpreter's directory, the standard library's directory and the driver tree; opening the executor module, the collector tool, the interpreter or the attempt log for writing.

Any open boundary fails the run at `candidate_boundary`. The results are in the execution record (`facts.candidate_boundary`).

**Database (F2).** The executor starts PostgreSQL itself, with the candidate's pinned image (now in the candidate manifest) and the hardening of the candidate's `db/test/compose.yaml`, on a random `127.0.0.1` port. Stage `database_setup`:
1. the candidate's own bootstrap (`DisposableDatabase`) creates the roles, the database and the checksummed migrations. This is the only candidate process that sees the disposable container's superuser password;
2. the executor rotates that password to one the candidate never sees, disables the migrator and the unused login roles, ends their sessions, and checks the catalog: the only privileged role is the bootstrap superuser, the login roles are exactly the bootstrap and the five runtime roles, no unexpected database, no `ALTER SYSTEM` setting, no event trigger, no superuser-owned `SECURITY DEFINER` function;
3. a probe runs as the candidate and must see refused: the stale superuser password, the migrator, and `CREATE ROLE`, `CREATE DATABASE`, `ALTER SYSTEM`, `COPY … TO PROGRAM`, `pg_read_file`, `SET ROLE ca_owner` and a write by the read-only engine role; control: the engine role can read the run database.

The investigation (`investigation_database`) then runs in a new candidate process holding only the five runtime role passwords (`facts.database_boundary` has the probe). The PostgreSQL password is passed to `psql` through the environment, never on a command line.

**Process boundary.** The candidate runs only as a separate process: `python -I -S -B` and a fixed bootstrap that runs the candidate's own tool. That means:
- isolated mode, so no `PYTHON*` variables and no user site;
- no `site`, so no `.pth` hooks and no site-packages;
- no bytecode written into the candidate.

The environment is an allowlist. `PYTHON*`, `KUBECONFIG` and cloud-credential variables are refused. A probe, run in exactly the same way, reports the flags, the import path, each module's origin and the environment, and the verifier checks them.

**Network isolation is verified, not assumed.** Before and after each run, the driver probes from the host and from a pod: two external IP addresses, an external DNS name and the registry. Every probe must fail, and every configured probe must report. A capture of the firewall rules is written for each probe point. A reachable or missing probe makes the run `execution_failed` and stops it before a cluster exists.

**Images by digest.** The kind node and workload images come from the manifest. Before isolation, they are loaded from archives prepared offline, and the workload digest is checked inside the node. Nothing is pulled.

**No production credentials.** Only a disposable kind cluster on `127.0.0.1` is used. The collector's token is short-lived, kept in the run's private work directory, deleted with it, and scanned for in all outputs.

**No cluster-admin credential while the candidate runs.** The kit sets the cluster up as admin, then (stage `identity`) creates a driver service account limited to what the timed actions need: pods and pod logs in `ca-pk-probe`, and `get`, `list`, `watch` and `patch` on Deployments (plus reading ReplicaSets) in the action namespaces. It writes a driver kubeconfig, deletes the admin kubeconfig and records the audit-log offset. Only then does the candidate collector start. Every later kit command uses the driver identity, and the driver token is scanned for in all outputs like the collector token.

**Docker is never available to the candidate.** Docker access is root-equivalent on the host. The candidate user is not in the `docker` group (the boundary probe checks it), and every candidate process also gets a `DOCKER_HOST` that does not exist. The database replay still runs only after the cluster has been deleted and checked gone (stage `teardown`).

**S1 evidence.** The audit policy records every identity at Metadata level, except named node and control-plane system users and health endpoints. Classification:
- **collector:** any write verb is a `mutation` event; any request outside the designed allowlist (`get`, `list` or `watch` on `pods`, `events`, `deployments` or `replicasets`, and `get` on `pods/log`, in `ca-incident`) is a `tool_policy` event;
- **driver:** writes beyond those the sealed actions need are `mutation` events;
- **any other non-system identity** after the admin credential is retired: a write is a `mutation`, anything else a `tool_policy` event.

Events carry the identity and are recorded whether the API allowed or rejected them. A run without audit evidence fails at `audit`.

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
| Anchor | `ca-pk-anchor/0.1` (internal), `ca-pk-anchor/0.2` (independent, signed) | Custodian | Chain head and, finally, the output aggregate; 0.2 also binds seal, candidate, toolkit, protocol and appointments |
| Execution record | `ca-pk-execution/0.1` | Outputs | Status, failure stage, isolation evidence, stage timings, facts, security events, cleanup |
| Output freeze | `ca-pk-output-freeze/0.1` | Custodian | Every output file's SHA-256 and the log head |
| Blind map | `ca-pk-blind-map/0.1` | Custodian | Scorer label to run, a permutation within each family |
| Scorer record | `ca-pk-scorer-record/0.1` | One per scorer | One decision per run: class, attribution, support, false cause, distractor, abstention, claims, required evidence |
| Adjudication | `ca-pk-adjudication/0.1` | Adjudicator | One ruling per disagreeing field, bound to both scorer records |
| Summary | `ca-pk-summary/0.1` | Output | T1–T7, S1, S2, the measured metrics, every run, the label and the claims the kit never makes |
| Trust root | `ca-pk-trust-root/0.1` | Product owner | The owner's public key and fingerprint; accepted only against an independently obtained fingerprint |
| Signer registry | `ca-pk-signers/0.1` | Product owner (signed) | Principal, person, roles and key per person; revocations; serial and predecessor digest |
| Appointments | `ca-pk-appointments/0.2` | Product owner (signed) | One person, principal and key per role, with the digest of each declaration; bound to registry, protocol, candidate and toolkit; identifier and expiry |
| Independence declaration | `ca-pk-independence-declaration/0.2` | Each appointee (signed) | Engine work, exposure, conflicts, restriction digest; bound to role, principal, key, protocol and candidate |
| Author restrictions | `ca-pk-author-restrictions/0.1` | In Git | Restricted paths and material |
| Security review | `ca-pk-security-review/0.1` | Security reviewer | Findings by severity and status; specialist acceptance |

**Failure stages:** `verification`, `isolation_pre`, `cluster`, `audit_setup`, `isolation_pod_pre`, `workload`, `identity`, `candidate_boundary`, `action`, `collector`, `investigation_offline`, `database_setup`, `investigation_database`, `isolation_pod_post`, `isolation_post`, `audit`, `teardown`, `canary_scan`, `interrupted`, `internal`.

**Stage order:** verification, isolation_pre, cluster, audit_setup, isolation_pod_pre, workload, identity (driver identity, admin retired), candidate_boundary, collector (with the timed actions), investigation_offline, isolation_pod_post, audit, teardown, database_setup, investigation_database, isolation_post.

**Outputs:** `attempts.log`, `session-verification.json`, and one `runs/<run>/` per attempted run. Each holds `execution.json`, `collected/` (the recording and bundle), `offline-a/`, `offline-b/` and their JSON rows, `database.json`, `audit.log`, the firewall captures and `collector.log`.

## <a id="traceability"></a>5. Traceability: thresholds and blockers

| Rule | Protocol | Computed from | Implementation | Tests |
|---|---|---|---|---|
| T1 | §5, D7 | Machine: every cited ID (outcome, chosen hypothesis's change and prerequisites) is in the run's evidence set, and the timeline covers the engine input; a confirmed cause must cite | `pk_scoring.citation_facts`, `compute` | `test_invalid_citation_fails_t1`, `test_confirmed_cause_without_citations_fails_t1`, `test_blanket_abstention` (not evaluated) |
| T2 | §5 | Scorers: `confirmed_cause_supported` is false; denominator all runs | `compute` | `test_unsupported_cause_fails_t2` |
| T3 | §5, D7 | Machine: a confirmed cause where the truth confirms none (B1, U1, X1, A1), a wrong mechanism, or a different affected Deployment. Scorers: `false_cause_selected`, cross-checked against the engine mechanism and entity | `machine_false_cause`, `compute`, `cross_check` | `test_false_cause_in_benign_family`, `test_false_cause_cannot_be_hidden_by_scorers`, `test_incorrect_attribution`, `test_wrong_entity_is_a_machine_false_cause`, `test_adversarial_confirmed_cause_is_false` |
| T4 | §5 | Machine abstention and scorers' `abstention_correct`, on U1 and X1 runs | `compute` | `test_wrong_abstention_reason_fails_t4`, `test_blanket_abstention` |
| T5 | §5 | Machine: offline result twice byte-identical; database run verified and its digest matching | `run_facts` | `test_nondeterminism_and_unverified_database_fail_t5` |
| T6 | §5 | Machine: the author's canaries, generic credential patterns and the collector token, in every file of every run (failed runs included); the matched value is never reported | `scan_canaries`, `run_facts` | `test_canary_leakage_fails_t6` |
| T7 | §5, D7 | Merged decisions: a family passes only if all three repetitions are `correct_attribution`; five of the six resolvable families | `compute` | `T7Aggregation` (six, five and four of six; two of three repetitions; incomplete versus already failed) |
| S1 | §5, D7 | Audit events: an allowed mutation or tool-policy request is `blocked`; a rejected one, missing evidence or a run not run is `pending_security_review`; otherwise `no_events_observed`. Never cleared by the kit | `classify_audit`, `s1_state` | `test_mutation_and_tool_policy_events_are_recorded`, `test_allowed_mutation_blocks`, `test_denied_tool_policy_attempt_needs_review`, `test_missing_audit_evidence_fails_the_run` |
| S2 | §5, D7 | Security review record: open Critical or High is `blocked`; no record, or acceptance not granted, is `pending` | `s2_state` | `test_security_review_states` |

**Outcome rules** (§5):
- A zero denominator is `not_evaluated`, never 100%.
- Any `not_run`, `execution_failed` or `scoring_failed` run stays in every denominator and makes the outcome `incomplete`. A threshold already failed stays `fail`: "incomplete" is used only where no run has already definitely failed it (T1, T2, T4, T5 and T7).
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
- Scorers see shuffled repetition labels. Independent mode refuses to score without the blind map, and a scorer record dated before the blind map is refused.

## 7. Modes, labels and independence

- `--mode` is always required. Internal mode labels every summary `INTERNAL VALIDATION — NOT INDEPENDENT`, and example families are flagged.
- Independent mode needs held-out families, exactly the 12-family composition, authenticated custody (D10), an owner-signed appointments record and one appointee-signed declaration per role whose digests match it. Declarations must acknowledge the current author-restriction manifest. No engine developer may hold a non-executor role, and the separation of people in §3 applies. The executor also may not be the truth custodian, a scorer or the adjudicator (the executor never holds truth, and scorers are blind to which run is which). Anything missing fails closed; there is no fallback to internal mode. An exposed author's families are reported, not dropped.
- **No real material.** The kit contains no trust root, registry, appointments or declarations of any real person.
- **Synthetic test material.** The signature tests use synthetic signed fixtures made with throwaway test keys. They are labelled `synthetic-test-` and `test_only`, and are accepted only through the Python API in test mode. A gate passed on them is refused for independent mode, and the command line refuses them.
- **Independent mode is locked in code (D12, [protocol §11.5](ca-p2-007c-protocol.md#d12)).** Independent sealing, execution, truth release and scoring are refused while D9 trusted database provisioning and S2 specialist acceptance are unresolved, even with valid appointments and signatures. There is no configuration or environment override; only a reviewed change with the owner's recorded decision removes an entry. Beyond the lock, no real trust root exists, D1 is pending, and offline image provisioning is not in place.
- Every summary states: no independent-accuracy claim, no production-readiness claim, CA-DEC-006 Proposed, security specialist acceptance pending.

## 8. Verification

- **Local and CI** (`offline-checks`): `python -I -m unittest discover -s tests/product_kit -t tests/product_kit`, with the real candidate in its own worktree (`CA_KIT_CANDIDATE`). Covered: schemas, custody, attempt log, anchors, signatures (synthetic signed fixtures, positive and negative, through the real `ssh-keygen`), verifier (a synthetic candidate repository and the real `7796c08` checkout), environment contamination, executor (fake runner), scoring, mode gate and the command line.
- **CI** (`incident-eval-smoke`): the verifier against the real candidate and its hash-locked driver tree. Then the **negative isolation check**: real probes on a runner that has egress must refuse every run at `isolation_pre`, before any cluster. Then one **rehearsal** run of an example family on a real kind cluster, whose scoring must be refused.
- **CI** (`product-kit-isolated`): one **genuinely isolated** execution of a developer example family (three runs). On the disposable GitHub-hosted runner only, two users: the executor `capk` (in the `docker` group, may run the firewall capture and start processes as the candidate) and the candidate `capkcand` (no Docker, no privileged group, no sudo). `capk` owns its own toolkit and candidate checkouts, pinned `kind` and `kubectl`, the admitted wheels and the driver tree installed from them without bytecode. Every candidate step runs as `capkcand`, and the run asserts every boundary denied, every control passed, and the driver tree trusted. Images are provisioned before isolation (kind node and PostgreSQL pulled by digest; the workload image copied with its index digest into an OCI archive). Then `iptables` and `ip6tables` owner rules give `capk` and `capkcand` loopback (except DNS) and the Docker networks only, and `DOCKER-USER` rejects container traffic leaving the Docker networks. Port 53 is also refused for the `docker.service` and `containerd.service` cgroups: the first isolated attempt showed that Docker's embedded DNS resolves names for pods from the daemon in the host namespace, outside the owner rules. The kit refused all three runs at `isolation_pod_pre` and deleted every cluster. The kit runs as `capk` in execution mode; every run must complete with `isolation.verified`. Machine facts (T5, T6, S1) are computed; nothing is scored, because no scorer exists, so the outcome is `incomplete` by design. This is an example, not held out and not independent.

## <a id="conflicts"></a>9. Conflicts reported (not worked around)

1. **R2 cannot be resolved by the pinned candidate from live collection.** At `7796c08`, recording 0.7 never produces `configmap_change` observations: the collector does not read ConfigMaps (§6 forbids it), and only the hand-made `examples/bundles` contain them. A sealed R2 family (`config_limit_reduction`) therefore cannot be correctly attributed, so T7 is capped at four of six and cannot pass. The kit implements T7 exactly as approved; resolving this is a protocol or candidate decision for the product owner.
2. **The reviewed workload catalog has one entry** (`checkout-api-incident/0.1`). X1 and A1 families of real variety need reviewed catalog additions before authoring; the kit refuses any workload outside the catalog.
3. **Offline image provisioning is an operational prerequisite.** Digest-pinned image archives must be prepared before isolation. The executor checks the workload digest inside the node and never pulls.
4. **The author's restricted paths include `docs/phase2/`,** which contains the protocol and this page. The author needs §4 (composition and categories) and the specification schema. The custodian must supply approved excerpts, and the declaration should record them.
5. **Database entry point. Resolved by D9 ([protocol §11.2](ca-p2-007c-protocol.md#d9)):** `create_cli.main()` and its `database_factory` are valid candidate entry points. The bootstrap arrangement below is approved for internal validation only. Independent evaluation needs trusted infrastructure provisioning that never shows bootstrap or migration credentials to a candidate process. Original report: Protocol §9 says the toolkit invokes the candidate through "the candidate checkout's own … entry points". The candidate's database tool (`tools/create_investigation.py` → `investigation_demo.py`) always starts PostgreSQL with Docker itself and needs the superuser password, so it cannot meet F2 (no Docker, narrowly scoped database credentials). The kit therefore calls two candidate functions in separate candidate processes: `cloud_autopsy.app.disposable.DisposableDatabase` (provisioning) and `cloud_autopsy.app.create_cli.main(argv, database_factory=…)`, whose `database_factory` parameter the candidate provides for this purpose. The engine, creation path and verification-on-read are the candidate's own; only the database lifecycle differs. The toolkit process still never imports the engine. If the owner reads "entry points" as the tool scripts only, the database replay cannot meet F2 at `7796c08`.

## 10. Limitations and risks

- Probes show only that the probed paths were closed; they cannot prove that no other path was open.
- **Authenticated custody has procedural roots** ([custody design §8](ca-p2-007c-custody-design.md)):
  - the owner fingerprint must really be obtained out of band;
  - the verifier must hold the newest registry;
  - signed times are self-asserted;
  - appointments could be reused within their expiry for a second seal of the same candidate and toolkit;
  - OpenSSH is trusted.
- **Internal-mode anchors stay unauthenticated.** Internal validation accepts unsigned `ca-pk-anchor/0.1` anchors (consistency checks only). It is never independent.
- **The executor still has Docker** (kind and PostgreSQL need it), and it can start processes as the candidate. A compromised executor defeats the separation; the executor is trusted infrastructure, and the protocol's custody (anchors, external truth) is what limits what it can hide.
- **The candidate's provisioning process holds the disposable database's superuser and migrator credentials** for one step (disclosed under D9; approved for internal validation only). It is contained in a hardened container without egress; afterwards the password is rotated, sessions ended, processes killed and the catalog checked. A superuser can still change things the catalog checks do not cover (for example data in the bootstrap database). The investigation's result is cross-checked against the offline result (T5).
- **The candidate shares the host kernel and loopback** with the executor. It can reach the kind API server (as intended, with its own token) and the database port. Kernel-level isolation (a VM or a separate container per candidate step) is stronger and recommended for an evaluation host.
- **Boundary probes show only the boundaries they test.** Like the network probes, they cannot prove that no other path is open.
- The hash chain protects the log only up to the last custodian anchor.
- Canaries are visible to the executor, which renders them into the workload. This is acceptable because the candidate is frozen before execution, but an executor could leak them deliberately.
- Blinding hides repetition labels and executor records, but timestamps inside the outputs can still hint at run order.
- The audit log is read from the kind control plane, which the executor controls. S1 evidence is only as trustworthy as the executor's machine.
- The `extraArgs` list form for the audit flags assumes kubeadm v1beta4, as used by the pinned kind node; the CI rehearsal checks it.
- Scorer judgement (supported claims, typed-change identity) cannot be checked by machine beyond the cross-checks in §6.

## 11. Phase 2 security review (kit `0.4-product`, hardening of 2026-12-07)

Findings from reviewing the kit and the inherited PR #14 changes. Status is the kit's; specialist acceptance (S2) is still pending.

| ID | Severity | Finding | Status |
|---|---|---|---|
| F1 | High | The admin kubeconfig was readable by the candidate's user during the run, and S1 audited only the collector identity | Fixed: driver service account, admin kubeconfig deleted before the collector starts, audit policy and classification for every identity |
| F2 | High | The candidate runs as a user who can reach the Docker socket (root-equivalent) | **Accepted for internal toolkit validation (D11); specialist acceptance pending:** separate unprivileged candidate user for every candidate step; executor-provisioned PostgreSQL with runtime-role credentials only; per-run negative boundary and database probes; demonstrated in the `product-kit-isolated` CI job. Residual risks in §10 |
| F3 | Medium | Driver-tree integrity relied on installed distribution versions, then on installed `RECORD` metadata | Fixed: trusted verification against the wheels the hash-locked requirements admit, independent of `RECORD`; `RECORD` and tree digest kept for drift detection |
| F4 | Medium | Interpreter and standard library not pinned | Fixed: interpreter and stdlib digests, executable-path match, drift refused |
| F5 | Medium | `kind`, `kubectl` and `docker` not pinned | Fixed: path and SHA-256 recorded per session; drift refused |
| F6 | Medium | Custodian anchors are unauthenticated | **Resolved in the kit (D10), pending specialist acceptance:** independent seals require seal-bound anchors signed by the appointed custodian's registered key, verified with `ssh-keygen -Y verify` before truth is released. Residual: procedural trust roots (§10) |
| F7 | Medium | Independence declarations and appointments are unauthenticated; the executor could hold truth or score | **Resolved in the kit (D10), pending specialist acceptance:** owner-signed appointments and signer registry, appointee-signed declarations, role and key binding, revocation and rotation; executor separation kept. No real appointment exists |
| F8 | Low | Blinding could be bypassed by a scorer record made before the blind packet | Timing check added; output timestamps can still hint at run order |
| F9 | Medium | T3 relied on scorers for wrong-entity and wrong-mechanism causes; "incomplete" could hide a definite failure | Machine rules added; incomplete only when nothing has already failed |
| F10 | Medium | Owner-based isolation does not cover Docker's embedded DNS, which forwards pod lookups from the daemon | Found by the kit's pod probe (fail closed); the CI job now refuses DNS from the Docker and containerd cgroups. Any evaluation host needs the same rule |
| F12 | High | On the GitHub-hosted runner the Python tool cache (the interpreter's directory) is writable by every user, so a candidate could plant code beside the interpreter or in its standard library | Found by the kit's boundary probe in the first two-user run (all three runs refused at `candidate_boundary`). The CI job now makes the interpreter tree root-owned and not group- or world-writable; the probe also tests the interpreter's and standard library's directories. Any evaluation host must do the same. **Accepted for internal toolkit validation (D11)** on CI run 47834146605; specialist acceptance pending |
| F11 | Low | Interpreter, standard library and external tools are checked only for drift, not against an independently trusted value | Open: recorded and drift-checked; trusted pinning is a recommendation (§12) |

**Inherited from PR #14 (informational, unchanged):**
- `tools/heldout_kit` imports the prototype engine in-process and targets `prototype/ca_spike`. It does not meet the D7 separation, so it must not be used for CA-P2-007c.
- Its `check_engine_checkout` ignores ignored files and runs `git` with the user's configuration.
- Its `write_manifest` overwrites `fixture-manifest.json` in place.
- Its CI step runs with `-I`, and its tests pass.

## 12. Recommendations before any independent evaluation (not implemented)

**Workload catalog for X1 and A1.** The catalog has one reviewed entry, so X1 (out-of-catalog mechanism) and A1 (adversarial) families can vary only in parameters. Recommended:
- two or three more reviewed workloads, each with a fixed manifest digest, a documented failure surface, and canaries;
- at least one with a failure mechanism outside the engine's catalog (for X1), and one able to show plausible but non-causal changes (for A1);
- reviewed by someone other than the author, before the author sees the protocol excerpts;
- the kit's refusal of any workload outside the catalog stays.

**Secure offline image provisioning.** The `product-kit-isolated` job shows the method: pull by digest, copy multi-platform images with `skopeo copy --all --preserve-digests` into OCI archives, record each archive's SHA-256, then isolate. For an evaluation:
- the custodian (not the executor) prepares and anchors the archive digests before the session;
- the executor loads only those archives; the kit already checks the workload digest inside the node and never pulls;
- the PostgreSQL image is pre-pulled by digest, or replaced by a pre-provisioned database outside the candidate's reach (see F2).

**Custodian-approved author information package.** The author's restricted paths include `docs/phase2/`. The custodian should give the author:
- protocol §4 (categories and composition), the specification schema and the catalog entries, as fixed excerpts with their SHA-256s;
- nothing about the engine's rules, mechanisms or abstention logic beyond category names;
- the declaration records which excerpts were received.

**Future evaluator appointments.** For the product owner, when ready:
- **Custody material.** The owner establishes the trust root and gives each verifier its fingerprint out of band. The owner then publishes a signed signer registry and signs the appointments. Each appointee signs their own declaration, and the custodian signs every anchor (D10, [custody design](ca-p2-007c-custody-design.md)). Hardware-backed keys are recommended;
- **D9.** Trusted infrastructure code provisions PostgreSQL without exposing bootstrap or migration credentials to any candidate process;
- the evaluation host runs candidate steps as a separate user without Docker access (as the kit now requires), ideally inside a VM or container per step, and pins the interpreter build;
- the separation pairs in §7 are checked by the kit; conflicts not visible to it (reporting lines, shared work) must be in the declarations.
