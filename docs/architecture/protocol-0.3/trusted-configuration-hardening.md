# Exact trusted configuration at the 0.3 boundary (implementation record, with the PR #73 integration record)

**Status: INTEGRATED ON `main` AT `8182da0` (PR #74), SYNTHETIC ONLY, NOT ACTIVATED.** The [integration record](aws-stage3b-s3-design.md#integration74) is in the Stage 3B design. The rest of this document is kept as written before the integration.

- **Authority.** Prepared under the owner's "GO — controlled integration of AWS Stage 3A and targeted protocol 0.3 boundary hardening" (2027-01-01). Its first part authorized the integration of PR #73 ([§1](#integration73)), its second part this correction.
- **State.** A separate draft pull request that stops at the controlled-integration checkpoint. Merging it is not authorized.
- **Scope.** The trusted boundary of `ca-adapter-protocol/0.3` only. No wire field, protocol version, registry, manifest, provider, type, permission, dependency or migration is added.
- **No acceptance.** Nothing here is a formal security or architecture acceptance. No residual risk is accepted, and every specialist review stays open.

## <a id="integration73"></a>1. PR #73 integration record (AWS Stage 3A, EBS)

| Item | Value |
|---|---|
| Reviewed head | `4f9bd66e29d77fb540640c7ea6f0b0121f1f59e2` (4 ahead, 0 behind; 18 files; draft; auto-merge off) |
| Reviewed tree = merged tree | `1870f41a76252b08f06bf3c520b6a36496f55c64` |
| Merge commit, resulting `main` | `c483cd90b8214c5ad00d4727a46fa7fb7fb4bd5c`, 2027-01-01T06:56:41Z |
| Parents | `240f3a280234ecab2725e69c43008ecee2cad1c5` (main), then the reviewed head |
| Commands | `gh pr ready 73`, then `gh pr merge 73 --merge --match-head-commit 4f9bd66e29d77fb540640c7ea6f0b0121f1f59e2` |
| Not used | squash, rebase, force-push, check bypass, tag, branch deletion |

| CI run | Event | Executed | Skipped (not passes) |
|---|---|---|---|
| 53101795209 | manual dispatch, `4f9bd66` | 10/10 jobs successful | 0 steps |
| 53101756017 | pull request, `4f9bd66` | 10/10 jobs successful | 66 path-gated steps |
| 53103642052 | push, `c483cd9` | 3 jobs successful: offline-checks, db-integration, advisory-evidence | 7 whole jobs, which run only on pull requests and manual dispatch |

The branch, every tag and candidate `7796c08` are unchanged. Record in the PR conversation: <https://github.com/rpahasara/cloud-autopsy/pull/73#issuecomment-8275589614>.

## <a id="finding"></a>2. The weakness, reproduced before any change

Two adapter versions share protocol 0.3: WP4-A (`0.1.0`) and AWS Stage 2 (`0.2.0`). Each has its own manifest, registry and trusted profile. The host compared the protocol version, the job's manifest and the binding. It did not compare which version the profile was reviewed for, or whether the registry in use was the job's.

Reproduced on `c483cd9` with 35 results per substitution, for non-empty, empty, partial and failed acquisitions and for platform failures. "Accepted" is the defect:

| Results | Other version's profile | Other registry | Other manifest |
|---|---|---|---|
| WP4-A (15) | **15 accepted** | **15 accepted** | refused |
| Stage 2 with EC2 types only (15) | **15 accepted** | **15 accepted** | refused |
| Stage 2 with every type (5) | **2 accepted** (the failed ones); 3 refused, only because of a resource type | refused, only because of an unknown type | refused |

The byte decoder gave the same answers for the other version's profile. After the correction all of these are refused, and every result is still accepted under its own configuration.

## <a id="correction"></a>3. Correction

- **Declaration.** `ProviderProfileV3.trusted_configuration()` returns the one `(adapter_id, adapter_version, manifest digest, registry digest)` a profile was reviewed for. The default is `None`.
- **Comparison.** `protocol_v3._exact_configuration` requires the job's four values to equal the declaration, and the registry in use to have the job's registry digest. The manifest in use was already compared with the job.
- **Shape.** The declaration must be a plain tuple of four plain strings. Anything else is refused, including objects that would compare equal to everything. There is no wildcard, fallback or default.
- **Order.** It runs after the binding, scope and partition checks and before status, coverage or any resource is read. The outcome cannot depend on what a result holds.
- **Refusal.** `result_invalid`, reason `binding_inconsistent`: both existed before.
- **Cannot be left out.** The shared validator now takes the version's boundary check as a required argument.
- **0.4 stays independent.** `protocol_v4` keeps its own check and its own code. Only one sentence of its documentation changed.

| Profile | Adapter | Manifest | Registry |
|---|---|---|---|
| WP4-A (`aws_profile_v3`) | `aws-ec2` `0.1.0` | `cd25e24c…` | `abcd2b9f…` (the 0.2 EC2 registry) |
| AWS Stage 2 (`aws_profile_stage2`) | `aws-ec2` `0.2.0` | `ba9defb7…` | `5f34d953…` |

## <a id="tests"></a>4. Tests

`tests/app/test_trusted_configuration_v3.py` has 16 tests. Every refusal is checked through direct validation and through byte decoding.

| Requirement | Tests |
|---|---|
| Wrong profile, registry, manifest, adapter ID and adapter version, each alone, in both directions, for all 35 results | `SubstitutionTests` |
| Registries and manifests with the same resource types but another digest | `SameTypesTests` |
| Missing and malformed declarations; near misses in each field; no wildcard | `DeclarationTests` |
| Refusal before any evidence is read; partition and scope still checked on their own | `OrderTests` |
| 0.3 and 0.4 each refuse with the other check removed | `IndependenceTests` |

**Test-only configurations.** Five synthetic manifests already used by tests have other digests: three in `test_protocol_v3`, and one multi-partition manifest per path in `test_partition_boundary`. Each now has one test-only profile with its literal digest. The approved profiles refuse all five.

**Changed negative-test expectation (one).** In `test_partition_boundary`, a Stage 2 result under the WP4-A profile was refused as `result_field_not_allowed`. It is now refused earlier, as `result_invalid` (`binding_inconsistent`).

## <a id="mutation"></a>5. Mutation checks

33 mutations of the new safeguards, each run against the new test file in a scratch copy; an unmodified control passes. **33 of 33 are detected.** They cover the whole check, each compared field, the registry in use, every part of the shape check, a wildcard, case-insensitive comparison, checking only complete or non-empty results, checking after resources are read, both declarations field by field, and the independence of 0.4.

In the first run one mutation survived (case-insensitive comparison), because no near miss changed only the case of a digest. That case was added. In the same run several detections were crashes of the test runner, not assertion failures. The tests were corrected and all mutations were run again.

The 64 Stage 3A mutations were also run again: **64 of 64 are detected.**

## <a id="preservation"></a>6. Baselines and preservation

Compared with the values recorded before this change:

| Baseline | Outputs | Result |
|---|---|---|
| AWS 0.2 | 119 (`3ffcf739…`) and 34 (`fe87b11f…`) | identical |
| WP4-A 0.3 | 138 (`8a5384b3…`) | identical |
| AWS Stage 2 0.3 | 45 (`d0c06c6d…`) | identical |
| B-1 0.4 | 45 (`eba75915…`) | identical |
| AWS Stage 3A 0.4, as integrated | 410 | identical |
| Collector recordings | 147 files | identical |
| Replay digests | 6 | identical |

Manifests, registries, vectors, migrations, workflows, the runtime's approved entry points, the tags and candidate `7796c08` are unchanged. `coverage_verified` stays false.

The 410 Stage 3A outputs are produced by the 62 EBS tests of `8bad2b6`, which was the reference in the Stage 3A record. One of those 62 fails, on `main` as well: it holds the refusal code that Stage 3A later changed ([EBS-1](aws-stage3a-ebs-implementation.md#ebs1)).

## <a id="regression"></a>7. Local regression (sequential), commit `fab7a42`

One strictly sequential run in a clean worktree, on AC power.

| Suite | Discovered | Passed | Failed | Skipped |
|---|---|---|---|---|
| app | 939 | 896 | 0 | 43 |
| contracts | 326 | 326 | 0 | 0 |
| collector | 233 | 233 | 0 | 0 |
| product kit | 204 | 204 | 0 | 0 |
| engine | 154 | 154 | 0 | 0 |
| prototype | 96 | 95 | 0 | 1 |
| supply chain | 81 | 81 | 0 | 0 |
| api | 60 | 60 | 0 | 0 |
| browser | 54 | 53 | 0 | 1 |
| heldout | 37 | 35 | 0 | 2 |
| eval | 19 | 19 | 0 | 0 |
| **Total** | **2203** | **2156** | **0** | **47** |

The app suite grew from 923 to 939: the 16 new tests. verify-fixtures, the three document validators, offline bundles, advisory fixtures, the supply-chain check and demo exited 0. The 47 skipped tests need POSIX, Linux isolation, privileges or the database driver tree. They are not counted as passes.

**Standby.** A process-scoped request kept the display on during the run, and no power setting was changed. The power log shows no standby between its start and its end.

**Earlier unexplained failures stay open.** Two collector tests failed once in the Stage 3A work ([record](aws-stage3a-ebs-implementation.md#hardening-regression)). They passed here. That does not explain the earlier failures, and no cause is claimed.

## <a id="limitations"></a>8. Remaining limitations and gates (none accepted or closed)

- **The profile is trusted configuration.** The host checks what a profile declares. It cannot detect a trusted profile that is itself wrong, or an adapter that misreports its acquisition.
- **Protocol 0.2 is unchanged.** Its binding consistency is still a mandatory hardening requirement before 0.2 callers or trust boundaries expand ([decision](partition-boundary-hardening.md#decisions72)).
- **Hidden managed EC2 instances** are still a mandatory correction before live use, as a separate versioned increment ([plan](aws-managed-instance-coverage-proposal.md)).
- **EBS:** provider assumptions E-1 to E-10, including ownership evidence (E-3), are unverified. Health and change evidence are unsupported.
- **Load-sensitive collector tests** are tracked separately. The collector was not modified.
- **Open gates:** security, privacy, provider and architecture reviews; CA-DEC-006, 009 and 010 (Proposed); G11, G12 and G13.
- **Not authorized and not done:** merging, AWS Stage 3B and 3C, 0.2 boundary changes, collector timing changes, live AWS access, EBS health or change mappings, and runtime activation.

## <a id="candidate"></a>9. Integration candidate

The correction is commit `fab7a42`. The candidate is the final head of the draft pull request. A commit cannot record its own SHA, so the head, tree and CI run IDs are recorded in the pull-request conversation.
