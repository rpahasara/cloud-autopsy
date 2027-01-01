# Inherited 0.3 partition boundary: security correction (implementation record, with the PR #71 integration record)

**Status: INTEGRATED ON `main` AT `240f3a2`, SYNTHETIC ONLY, NOT ACTIVATED.** The sections below describe the reviewed change as it was prepared; [§10](#integration72) records its integration and [§11](#decisions72) the owner decisions that followed.

- **Authority.** Prepared under the owner's "CA-MS-06 — B-1 Controlled Integration and Legacy Partition Boundary Hardening GO". Part A authorized the integration of PR #71 ([§1](#integration71)); Part B authorized this correction.
- **State.** Integrated through PR #72 under a separate owner GO ([§10](#integration72)).
- **Scope.** A narrow correction of the trusted boundary of `ca-adapter-protocol/0.3`. No wire field, protocol version, registry, manifest, provider or type is added.
- **No acceptance.** Nothing here is a formal security or architecture acceptance. No residual risk is accepted, and every specialist review stays open.

## <a id="integration71"></a>1. PR #71 integration record (B-1, integrated scope)

| Item | Value |
|---|---|
| Reviewed head | `e96718d3df2c695ba4ef91b80835e75b6aa2a86c` (4 ahead, 0 behind; 18 files; draft; auto-merge off) |
| Reviewed tree = merged tree | `9ff7a6d92f92a259b8fe5fb4a4c780fa8de3eb35` |
| Merge commit, resulting `main` | `67522ee34921a67d74665f3ab2ee7c1a8818b16a`, 2026-12-27T07:28:42Z |
| Parents | `03926c731e784989ea875419964d01cdc1256359` (main), then the reviewed head |
| Commands | `gh pr ready 71`, then `gh pr merge 71 --merge --match-head-commit e96718d3df2c695ba4ef91b80835e75b6aa2a86c` |
| Not used | squash, rebase, force-push, check bypass, tag, branch deletion |

| CI run | Event | Executed | Skipped (not passes) |
|---|---|---|---|
| 50746693814 | manual dispatch, `e96718d` | 10/10 jobs successful | 0 steps |
| 50746697362, attempt 2 | pull request, `e96718d` | 10/10 jobs successful | 66 path-gated steps in 6 jobs |
| 52075183802 | push, `67522ee` | 3 jobs successful: offline-checks, db-integration, advisory-evidence | 7 whole jobs, which run only on pull requests and manual dispatch |

**Stale status.** In attempt 1 of the pull-request run, GitHub recorded `collector-logs-kind` as `in_progress` although it had a `success` conclusion, a completion time and only completed steps. The record was unchanged six days later. A rerun was requested on the same commit. Attempt 2 lists ten new jobs, all completed and successful. Why GitHub kept the stale value is not known.

Record in the PR conversation: <https://github.com/rpahasara/cloud-autopsy/pull/71#issuecomment-8242147180>.

## <a id="finding"></a>2. The weakness

`protocol_v3._trusted_boundary` required the binding to match the job and the manifest, and `profile.bound_scope()` to equal `binding.scope`. For AWS that scope is `(account, region)`. The partition was never compared, so a trusted profile bound to another partition with the same account and region passed.

Reproduced on `67522ee` with an `aws` job, binding and manifest:

| Path | Result with a profile bound to `aws-cn` or `aws-us-gov` | Classification |
|---|---|---|
| **Stage 2, 0.3** | Accepted when the native ARNs carried the profile's partition: without relationships, with legacy relationships, and with partial coverage. A `failed` result was accepted too. Example identity: `car:aws:aws:…:arn%3Aaws-cn%3Aelasticloadbalancing…`. | **Confirmed**, with contradictory evidence accepted |
| **WP4-A, 0.3** | Accepted. No output carries an ARN or partition, and the EC2 allowlist refuses one. | **Confirmed at the boundary**; no contradictory evidence can be expressed, so the consequence is theoretical |
| **Stage 1, 0.2** | The profile holds only a region, so it has no partition or account to compare. The projections cannot carry an ARN. | **Theoretical**; not changed |
| **Kubernetes, 0.2** | The profile is not binding-aware. | Not applicable |
| **0.4** | Refused since F-2. | Already protected |

[§16.2 of the B-1 record](relationship-identity-implementation.md#f2) described this residual for Stage 2 only. The inventory shows that the WP4-A path shared the same boundary defect.

**A separate 0.2 property, not changed.** The 0.2 validator compares only the tenant and binding identifiers of a binding with the job. If a caller passes a different binding under the same identifiers, identities form in that binding's partition. This was reproduced here. It is the caller guarantee already recorded for [P3-GPT-009](increment-1.md). The only 0.2 AWS caller, `platform_worker`, loads one binding and uses it to decode the job (which compares partition and scope), to bind the profile and to validate the result.

**Exposure.** 0.3 and 0.4 are not reachable from the worker, runtime, scheduler or agent. This was a defect of the isolated host boundary, not an operational vulnerability.

## <a id="correction"></a>3. Correction

| File | Change |
|---|---|
| `core/protocol_v3.py` | `ProviderProfileV3.bound_partition()`, `None` by default. `_trusted_boundary` refuses (`result_invalid`, `binding_inconsistent`) unless it equals `binding.partition`. |
| `app/aws_profile_v3.py` | `for_binding` keeps the binding's partition, and `bound_partition` returns it. |
| `app/aws_profile_stage2.py` | `bound_partition` returns the partition of the scope the profile already held. |
| `core/protocol_v4.py` | Docstring only. The 0.4 check stays as an independent second layer. |

- **Fail-closed.** An unbound profile, or a 0.3 profile written against the earlier interface that declares only `bound_scope`, is refused.
- **Before any evidence.** The check runs before the status, resources or events are read, so it applies equally to complete, partial, empty and failed results.
- **Changed refusal code.** A mismatched profile with ARNs of the binding's own partition was already refused, as `result_field_not_allowed`. It is now refused earlier, as `result_invalid`.

## <a id="tests"></a>4. Tests

`tests/app/test_partition_boundary.py` (12 tests) covers both 0.3 paths:

- every combination of `aws`, `aws-cn` and `aws-us-gov` for binding and profile, over complete, partial, empty and failed results, with and without legacy relationships, events and changes;
- native ARNs that fit the binding and native ARNs that fit only the mismatched profile;
- contradictory ARNs under the correct profile, including a single contradictory resource;
- unbound, scope-only, wrongly typed and incompatible (0.2, 0.4, other account or region) profiles;
- the byte decoder, and the binding, job and manifest checks that still run first.

The approved manifests serve `aws` only. The other partitions use test-only manifest copies decoded in memory, which approve nothing.

**Changed negative-test expectation.** `test_the_03_boundary_is_unchanged` pinned the acceptance while the defect awaited an owner decision. It is replaced by `test_the_03_boundary_refuses_a_partition_mismatched_profile`, because an existing defect is being corrected. No other existing expectation changed.

`test_the_04_partition_check_stands_on_its_own` was added because the shared check now runs first and would otherwise hide a broken 0.4 layer.

## <a id="mutation"></a>5. Mutation checks

Run at `12d28b7` in separate worktrees; the unmutated code passed afterwards. All 12 were detected.

| Mutation | Failing tests |
|---|---|
| M1 shared partition comparison removed | 7 |
| M2 an undeclared (`None`) partition is tolerated | 3 |
| M3 compared with the manifest instead of the binding | 2 |
| M4 prefix comparison (`aws` matches `aws-cn`) | 5 |
| M5 the interface default reports `aws` | 2 |
| M6 the WP4-A binding drops the partition | 71 |
| M7 WP4-A reports a constant partition | 2 |
| M8 Stage 2 reports a constant partition | 4 |
| M9 an unbound Stage 2 profile reports `aws` | 1 |
| M10 account and region comparison removed | 3 |
| M11 independent 0.4 comparison removed | 1 |
| M12 0.4 boundary hook not passed | 1 |

## <a id="compatibility"></a>6. Compatibility and preservation

Computed with one script at `67522ee` and `12d28b7` and compared entry by entry; all identical:

| Outputs | Aggregate |
|---|---|
| AWS 0.2 (119) | `3ffcf739…` |
| AWS 0.2 (34; no pinned constant in the repository) | `fe87b11f…` |
| WP4-A 0.3 (138) | `8a5384b3…` (pinned) |
| Stage 2 0.3 (45) | `d0c06c6d…` (pinned) |
| 0.4 (45) | `eba75915…` |
| Collector list mode (147) | listing `c42a1aaf…` |
| Six replay digests | as recorded in the CA-MS-05 record |

Byte-identical to `67522ee`: contracts, engine, collector, API, identity, registry, `protocol.py`, every vector, registry and manifest, migrations 0001–0014 (none added), `.github`, product kit and prototype. Candidate tag `7796c08` and its manifest are unchanged. The activation guard tests are unchanged. `coverage_verified` stays false. CA-DEC-006 stays Proposed.

## <a id="regression"></a>7. Local regression

Run at `12d28b7`; later commits on the branch change documentation only. **Execution order:** the suites ran in four parallel lanes, one worktree each and sequential within a lane, with the browser suite last and alone. This was not one fully sequential local run. The `offline-checks` CI job runs its suites one after another.

| Suite | Result |
|---|---|
| app | 841 OK (43 skipped; 828 before, plus 13) |
| contracts | 326 OK |
| engine | 154 OK |
| api | 60 OK |
| eval | 19 OK |
| collector | 233: **1 failure in the lane run**; the full rerun alone passed, 233 OK |
| product kit | 204 OK, against a fresh worktree of `7796c08` |
| prototype | 96 OK (1 skipped) |
| supply chain | 81 OK, plus the offline check |
| heldout | 37 OK (2 skipped) |
| browser | 54 OK (1 skipped) |
| verify-fixtures, three document validators, offline bundles, demo, advisory fixtures | all exit 0 |

The 47 skipped tests existed before and are not counted as passes.

**The collector failure.** `test_pod_log_session.Faults.test_lines_without_a_verified_lower_bound_have_no_observed_time` failed with "no pre-session evidence line was recorded". The collector imports none of the changed modules, and its code and tests are identical to `main`. The test was then repeated on both commits:

| Condition | `67522ee` (`main`) | `12d28b7` |
|---|---|---|
| Alone | 0 of 5 failed | 0 of 5 failed |
| 12 copies at once, three rounds | 6 of 18 failed | 4 of 18 failed |

Every repeated failure had the same assertion. The test is sensitive to machine load, and that predates this change. The exact race inside it was not investigated, and the test was not changed.

**Earlier failures, kept on record (B-1, 2026-12-21).**

- **Product kit:** 1 failure and 2 errors. The scratch worktree of candidate `7796c08` had lost working files, and the kit refused it as unclean. The rerun against a fresh worktree passed 204 of 204. Why the files were lost was not established.
- **Browser:** one 20-second timeout in `test_home_cards_are_fully_visible_at_desktop_sizes_and_zoom`. The rerun passed. The root cause is not known.

## <a id="limitations"></a>8. Remaining assumptions and gates (none accepted or closed)

- **The profile is trusted configuration.** The host checks the partition a profile states. It cannot detect a trusted profile that misreports it.
- **The binding is trusted.** No check here proves that the account belongs to the stated partition or that the region exists in it.
- **0.2 relies on its caller** for binding consistency ([§2](#finding)). Changing that needs its own owner decision.
- **Unchanged B-1 limitations:** truthful acquisition of reference lists, `MAX_REFS` of 16, and independent acquisition authenticity ([B-1 record §14](relationship-identity-implementation.md#limitations)).
- **A load-sensitive collector test** ([§7](#regression)) can fail on a busy machine, on `main` as well.
- **Open gates:** security, privacy, provider and architecture reviews; CA-DEC-006, 009 and 010 (Proposed); G11, G12 and G13.
- **Not authorized and not done:** merging, AWS Stage 3, Azure or GCP, activation, live cloud access, persistence, migrations and dependencies.

## <a id="candidate"></a>9. Integration candidate

The correction is commit `12d28b7`. The candidate is the final head of the draft pull request. A commit cannot record its own SHA, so the head, tree and CI run IDs are recorded in the pull-request conversation.

## <a id="integration72"></a>10. PR #72 integration record

| Item | Value |
|---|---|
| Reviewed head | `9509dec997cf6af6f7feddb65f9ece7880fe3cae` (2 ahead, 0 behind; 9 files; draft; auto-merge off) |
| Reviewed tree = merged tree | `fe9109f8a463426a45ee256cb9503e9c7c2333ad` |
| Merge commit, resulting `main` | `240f3a280234ecab2725e69c43008ecee2cad1c5`, 2026-12-31T05:22:53Z |
| Parents | `67522ee34921a67d74665f3ab2ee7c1a8818b16a` (main), then the reviewed head |
| Commands | `gh pr ready 72`, then `gh pr merge 72 --merge --match-head-commit 9509dec997cf6af6f7feddb65f9ece7880fe3cae` |
| Not used | squash, rebase, force-push, check bypass, tag, branch deletion |

| CI run | Event | Executed | Skipped (not passes) |
|---|---|---|---|
| 52892570697 | manual dispatch, `9509dec` | 10/10 jobs successful | 0 steps |
| 52892569901 | pull request, `9509dec` | 10/10 jobs successful | 66 path-gated steps |
| 52908087440 | push, `240f3a2` | 3 jobs successful: offline-checks, db-integration, advisory-evidence | 7 whole jobs, which run only on pull requests and manual dispatch |

The five AWS baselines were recomputed on `240f3a2` and are unchanged. Record in the PR conversation: <https://github.com/rpahasara/cloud-autopsy/pull/72#issuecomment-8245406729>.

## <a id="decisions72"></a>11. Owner decisions (2026-12-31)

**1. The 0.2 binding property ([§2](#finding)).** The existing 0.2 behaviour stays unchanged in this increment.

- **The limitation, reproduced independently:** called on its own, the 0.2 validator accepts a binding with the job's tenant and binding identifiers but another scope or partition.
- **Mandatory hardening requirement.** It must be corrected **before** any new 0.2 caller is added or any 0.2 trust boundary is expanded.
- **Guarantee to preserve until then.** `platform_worker` loads one trusted binding and uses it to decode the job, bind the profile and validate the result.
- **This is not a residual-risk acceptance.**

**2. The load-sensitive collector test ([§7](#regression)).** It is tracked separately, and the collector is not modified during the EBS implementation.

- **Test:** `test_pod_log_session.Faults.test_lines_without_a_verified_lower_bound_have_no_observed_time`.
- **Evidence kept:** the failure and the comparison in [§7](#regression): 0 of 5 alone on both commits; 6 of 18 on `67522ee` and 4 of 18 on `12d28b7` under load.
- **Open:** the exact race is not investigated and no root cause is claimed.

**3. Stage 3 is split** into 3A (EBS), 3B (S3) and 3C (Lambda). Only 3A is authorized ([plan](aws-stage3-proposal.md)).
