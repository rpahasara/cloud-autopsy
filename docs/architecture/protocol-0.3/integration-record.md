# Protocol 0.3 first increment (`restricted-1`): controlled integration record

Recorded under the "Protocol 0.3 Restricted Increment — Controlled Integration" GO (2026-12-18). The integration is an internal engineering disposition within Tier 1 restricted synthetic engineering. It is not formal architecture, security, privacy, cryptography or production acceptance, and it accepts no High or Critical residual risk.

## <a id="references"></a>1. References

| Item | Value |
|---|---|
| Repository | `rpahasara/cloud-autopsy` |
| Design package integration (PR #65) | merge commit `3283c634013f35d5d48908be7a149eb8425f7f6c` (parents `1b05385ccae8e9718b75bfed899d543fd4fd0e2e` and `7cd00e98b00d01ab0a706256c8244a3ffb94040f`; tree `e7d51207318a36ef16cd31ae82ef2504d9170d8e`); push CI run 50125954305 succeeded |
| Main before this integration | `3283c634013f35d5d48908be7a149eb8425f7f6c` |
| Approved implementation head (PR #66) | `f47087061093cfa65def4b612fe62dbe75e7520f` |
| Approved tree | `a1975c8c1f61f08a8c9b65f37e7a21c8f29389b2` |
| Approved CI | PR run 50127003111 (success); full manual dispatch 50222429766 (success, 10 of 10 jobs, 0 skipped steps) |
| Earlier manual dispatch on the same head | 50220839688: failed in `offline-checks`, collector step (F-TELEMETRY-TIMESTAMP, [§6](#flake)); kept as part of the verification history |
| Merge command | `gh pr merge 66 --merge --match-head-commit f47087061093cfa65def4b612fe62dbe75e7520f` (after `gh pr ready 66`) |
| Merge commit | `2289cce6b5fed8a84afd69859a2f88aebd781183` |
| First parent | `3283c634013f35d5d48908be7a149eb8425f7f6c` (approved main baseline) |
| Second parent | `f47087061093cfa65def4b612fe62dbe75e7520f` (approved implementation head) |
| Merged tree | `a1975c8c1f61f08a8c9b65f37e7a21c8f29389b2`, equal to the approved tree |
| Method | Normal merge commit. No squash, rebase, force-push, administrative override, protection bypass or tag. The head branch was not deleted |

## <a id="preintegration"></a>2. Pre-integration checks (all passed before the PR state changed)

| Check | Result |
|---|---|
| PR #66 open, draft, base `main` | Yes |
| Main equals the approved baseline | `3283c63`, confirmed again immediately before the merge |
| Head and tree equal the approved references | `f470870`, tree `a1975c8` |
| Ahead and behind main | 3 ahead, 0 behind |
| Files differing from main | 7, all within the reviewed scope ([§4](#scope)) |
| Approved CI targets the exact head | PR run 50127003111 and dispatch 50222429766 both on `f470870` |
| Full dispatch | 10 of 10 jobs succeeded, 0 skipped workflow steps |
| Required checks and protections | Ruleset `main protection` (deletion, non-fast-forward, required `offline-checks` and `db-integration`, no bypass actors); both required checks green; merge state `CLEAN` |
| Blocking review findings | None: no reviews or review threads open; P3-GPT-001 to 009 dispositioned |
| Working tree | Clean |
| Preservation | Established on the identical tree before the merge and re-executed after it ([§5](#preservation)) |

## <a id="ci"></a>3. Push CI on `2289cce`

Push-triggered run 50258691947 on `2289cce6b5fed8a84afd69859a2f88aebd781183`: **success**.

| Job | Result |
|---|---|
| `offline-checks` (required) | Executed, success, 0 of 23 steps skipped. Product kit 204 OK; unit 96 OK (1 skipped); supply-chain 81 OK; contracts 326 OK; engine 154 OK; API 60 OK; app 580 OK (7 skipped); eval 19 OK; collector 233 OK; browser 54 OK; held-out 37 OK |
| `db-integration` (required) | Executed, success, 0 of 13 steps skipped |
| `advisory-evidence` | Executed, success, 0 of 8 steps skipped |
| `collector-kind`, `collector-watch-kind`, `collector-logs-kind`, `collector-configmap-kind`, `k8s-adapter-kind`, `incident-eval-smoke`, `product-kit-isolated` | Not executed: skipped by workflow design on push (these run on pull requests by path filter and on manual dispatch). They executed and succeeded on `f470870` in dispatch 50222429766, whose tree equals the merged tree |

## <a id="scope"></a>4. Integrated scope (internal engineering disposition only)

| File | Change |
|---|---|
| `src/cloud_autopsy/core/protocol_v3.py` | New: exact-version 0.3 manifest, job and result contracts; provider event, observation and resource-change identities; host-derived temporal intervals; trusted provider validation; lifecycle change and effect semantics; P-2 per-capability coverage; within-result duplicate handling and conflict quarantine; trusted binding, manifest, partition, scope and provider-profile consistency |
| `src/cloud_autopsy/app/aws_profile_v3.py` | New: synthetic AWS EC2 0.3 provider profile, pinned 0.3 and base 0.2 manifest digests, scope-bound profile instances |
| `src/cloud_autopsy/core/vectors/aws-ec2-adapter-manifest-0.3.json` | New: synthetic 0.3 manifest |
| `tests/app/test_protocol_v3.py` | New: 83 executable protocol tests, including the vector matrix assertion |
| `docs/architecture/protocol-0.3/increment-1.md` | New: increment record (files, reuse, AWS profile, matrix, determinism, boundaries, findings, follow-ups) |
| `docs/architecture/protocol-0.3/wp4a-proposal.md` | New: proposed WP4-A, not started |
| `docs/architecture/protocol-0.3/README.md` | Two contents rows |

Accepted within the restricted synthetic scope, by the owner's GO: the items above; P3-GPT-001 to 009 corrections and dispositions; deterministic aggregation of apparent clock discrepancy flags; separate affected-event (`apparent_clock_discrepancies`) and affected-delivery (`apparent_clock_discrepancy_deliveries`) counters; deterministic ordering of unidentified-event observations; and the trusted binding consistency checks ([increment record §7](increment-1.md#findings)).

The `restricted-1` boundary is unchanged: `withhold` actor policy only, empty principal channel and actor schemes, non-present actors only, inferred changes refused, `state_version` null, no runtime entry point, no worker or agent dispatch, no persistence ([increment record §6](increment-1.md#boundaries)).

## <a id="preservation"></a>5. Preservation

Re-executed on merged `main` (`2289cce`):

| Check | Result |
|---|---|
| Byte identity against `3283c63` (contracts, engine, collector, synthetic, API, 0.1 protocol, registry, identity, every existing vector, synthetic adapter, isolation, examples, migrations 0001 to 0014, kind deployment, workflows, product kit, evaluation, held-out, benchmarks, prototype, phase 2 docs, ADRs, CA-MS-04 reviews) | 46 groups identical |
| Changes against the pre-0.3 baseline `1b05385` | Only `docs/architecture/` (the #65 package, CA-DEC-010 pointer sentences, this increment's documents) and the four new 0.3 source, manifest and test files |
| Protocol 0.1 and 0.2, `core/errors.py`, worker, AWS and Kubernetes profiles, Kubernetes agent, database package, tools, `docs/product`, `docs/platform`, deployment, workflows | Identical to `1b05385` |
| Migrations | No new migrations; 0012, 0013 and 0014 at their frozen hashes |
| Six replay digests | clock-unknown `f9934a8b`, config-cause `c95ad803`, configmap-conflict `c9277c48`, configmap-unavailable `080a1cd3`, no-symptom `58e15e48`, symptom-before-change `98229e03` (unchanged) |
| Deterministic collector outputs | 147 of 147 identical to the recorded baseline |
| DeepSeek source reports and archived evaluation evidence | Checksums OK |
| Candidate `7796c08` | Tag `ca/pr-50-7796c08` at `7796c08af69be00c264e5a6f945af53eca03d76b`; manifest `d0a29195…` |
| ADR status | CA-DEC-006, CA-DEC-009 and CA-DEC-010 Proposed |
| Contracts suite and 0.3 suite | 326 tests OK; 83 tests OK |

Established through tree equality (the merged tree equals the tree verified before the merge, so these were not re-run locally after the merge): the full local regression of [§7](#local) and the full manual dispatch 50222429766. Established through byte identity of `docs/product` and `docs/platform`: the 160 feature entries and their classifications, ING-004 Partially implemented, G11, G12 and G13 open with the other receiving gates, the CA-MS-04 and CA-MS-05 obligations, T1 to T7, S1 and S2, the D12 independent-mode lock and PR #14. No feature classification changed.

## <a id="flake"></a>6. F-TELEMETRY-TIMESTAMP (tracked in issue #67)

| Item | Value |
|---|---|
| Failed manual run | 50220839688, `offline-checks`, step "Collector tests" |
| Test | `test_watch_session_signals_and_byte_identity_of_the_replayed_bundle` in `tests/collector/test_collector_telemetry.py` |
| Failure | Forbidden substring `3102` found in the generated wall-clock timestamp `1797566310203` |
| Byte identity | The test file and the collector source are identical between `main` and the reviewed head |
| Subsequent run | Full manual dispatch 50222429766 on the same head succeeded |
| Classification | Existing test reliability defect caused by an incidental numeric substring match |
| Status | Outstanding; non-blocking for this restricted integration; not fixed under the integration GO |
| Recommended correction | Deterministic timestamp injection, or structured field-aware sensitive-data assertions, without reducing secret-leak detection coverage |

## <a id="local"></a>7. Local regression observations on `f470870`

| Suite | Result |
|---|---|
| contracts | 326 OK |
| app | 580 OK, 43 skipped (no local database) |
| engine | 154 OK |
| api | 60 OK |
| eval | 19 OK |
| product kit | 204 OK, 6 skipped |
| unit | 96 OK, 1 skipped |
| supply-chain tests | 81 OK |
| held-out | 37 OK, 2 skipped |
| D12 | 10 OK |
| collector | 233 OK on an isolated rerun |
| browser | 54 OK, 1 skipped, on an isolated rerun |
| supply-chain check, documentation validation, phase 1c, phase 1d, shared-acquisition sync, AWS fixtures | Exit 0 |

Separate observations: while several heavy suites ran concurrently on the workstation, the collector suite reported 1 failure and the browser suite reported timeout errors waiting for the dashboard to become ready (a different set of tests on each run). Both passed when rerun in isolation. No root cause beyond concurrent local load is claimed. Skipped tests are skipped, not passed. In CI dispatch 50222429766: app 7 skipped, unit 1 skipped.

## <a id="matrix"></a>8. Vector implementation and deferral matrix

The authoritative matrix is [increment record §4](increment-1.md#matrix); the test module asserts it.

| Class | Vectors |
|---|---|
| Fully implemented | V01, V02, V04, V07, V08, V10 to V14, V16, V17, V19 to V27, V29 to V39 (32); V41 to V58 (reconciliation); V59 to V61 (P3-GPT-007 to 009) |
| Implemented, host-side only | V03, V05 (adapter withholding awaits WP4-A) |
| Implemented, event identities only | V18 (provider event identity separation; not principal-reference verification) |
| Deferred to WP3 | V15 |
| Deferred to persistence (CA-MS-08) | V06, V40 |
| Deferred to provider migration | V09, V28 |
| Deferred to specialist or sandbox verification | None |

## <a id="followups"></a>9. Outstanding follow-ups (none corrected under this GO)

| ID | Record |
|---|---|
| F-TELEMETRY-TIMESTAMP | [§6](#flake); issue #67 |
| F-P2-TYPE-REFUSAL | [Increment record §8](increment-1.md#followups): raw `TypeError` instead of a typed refusal on five protocol 0.2 result paths; correction needs authorization to modify 0.2 |
| F-DB-IMPORT | [CA-MS-06 integration record](../../platform/ca-ms-06/integration-record.md#followups) |
| F-UNICODE | [CA-MS-06 integration record](../../platform/ca-ms-06/integration-record.md#followups) |

## <a id="reviews"></a>10. Remaining specialist reviews

| Review | Scope | Status |
|---|---|---|
| Architecture approver (CA-DEC-008) | Formal disposition of CA-DEC-010 and the 0.3 package | Not performed |
| Security reviewer | Threat assessment, host validation, trusted binding assumptions (including the 0.2 caller guarantee recorded for P3-GPT-009) | Not performed |
| Privacy reviewer | Principal references, retention, erasure, rotation, lookup (before WP3) | Not performed |
| Cryptography reviewer | Keyed-reference construction and key management (before WP3) | Not performed |
| Provider specialists | Facts marked *not verified*; V3 sandbox evidence per source | Not performed |
| CA-MS-08 data architecture | Persistence of 0.3 evidence; V06 and V40 | Not performed |
| CA-MS-09 engine reviewer | Use of effects, intervals and conflicts in reasoning | Not performed |

## <a id="wp4a"></a>11. WP4-A receiving requirements

WP4-A remains proposed and not started ([proposal](wp4a-proposal.md)). Before its own authorization, and as its acceptance evidence:

- 0.2 output from the synthetic AWS adapter byte-identical for every fixture scenario; 0.3 output accepted by `protocol_v3` with a profile bound to the trusted binding.
- `restricted-1` limits unchanged: `withhold` only, empty principal channel, `userIdentity` never projected, no present actors, no inferred changes.
- V03 and V05 completed on the adapter side; V59 and V60 properties exercised with CloudTrail duplicates and multi-instance entries across delivery permutations; negative fixtures for each refusal the adapter can trigger.
- No runtime, worker or agent activation; no persistence; no new dependency, migration, credentials or real cloud access; the pinned manifest digests change only with a reviewed adapter version change.
- The 147 collector outputs, six replay digests, 0.2 vectors and a full zero-skip manual dispatch preserved.

## <a id="unchanged"></a>12. Unchanged by this integration

Protocol 0.1 and 0.2 and their semantics; existing AWS and Kubernetes adapters; existing contracts, registries, manifests and executable vectors; migrations 0001 to 0014; the 160 catalog entries and their classifications; CA-DEC-006, 009 and 010 Proposed; G11, G12 and G13 open; ING-004 Partially implemented.
