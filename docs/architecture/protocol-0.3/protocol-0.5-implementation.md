# Protocol 0.5, registry 0.3 and the invocation ledger (Stage 3B-1, implementation record)

**Status: INTEGRATED ON `main` AT `c6ce559` (PR #77, [integration record](protocol-0.5-lifecycle-hardening.md#integration77)), SYNTHETIC ONLY. NOT ACTIVATED.** R-1, R-9 and the meaning of `rejected` were decided or taken up afterwards: see the [lifecycle hardening](protocol-0.5-lifecycle-hardening.md). The rest of this document is kept as written before the integration.

- **Authority.** The owner's "GO — Integrate PR #76 and implement Stage 3B-1" (2027-01-01). Phase A authorized the integration of PR #76 ([§1](#integration76)). Phase B authorized this increment. The GO approved D-1 to D-8, including the amended D-3, and the five details chosen in the [design](aws-stage3b-s3-design.md#decisions).
- **Scope.** The provider-neutral foundation only: `ca-adapter-protocol/0.5`, `ca-resource-registry/0.3` and an in-memory invocation ledger, with two invented providers in the tests. No S3, Lambda or Azure adapter, no live call, no credential broker, no persistence, no dependency and no migration.
- **No acceptance.** Nothing here is a security, privacy, provider or architecture acceptance. No residual risk is accepted, and every specialist review stays open.

**In short**

1. A result is accepted only through the invocation that captured its bytes. There is no other public way at 0.5.
2. Identities of owner-scoped types are formed by the host, with a new generation for every invocation.
3. **No existing module under `src/` was edited.** Every earlier output is byte-identical ([§7](#baselines)).
4. This shows which host run delivered the bytes. It does **not** show that a provider was called ([§8](#limits)).

Contents: [1 PR #76 integration](#integration76) · [2 What was added](#added) · [3 Requirements](#requirements) · [4 Tests](#tests) · [5 Mutation checks](#mutation) · [6 Review findings](#review) · [7 Baselines and regression](#baselines) · [8 Limitations](#limits) · [9 Open points](#open)

## <a id="integration76"></a>1. PR #76 integration record (AWS Stage 3B design)

| Item | Value |
|---|---|
| Reviewed head | `fa607cd5faa2621896fc312e1eb6acf36850ba36` (2 ahead, 0 behind; 7 documents; draft; auto-merge off) |
| Reviewed tree = merged tree | `5163da42b84c4710e4d93a048efe859b38818dca` |
| Merge commit, resulting `main` | `bd219789dfabcd4b748c8923eb801986bf5e13e3`, 2027-01-01T14:35:02Z |
| Parents | `8182da0c349d273adbe9372bb8f2a72ed425d493` (main), then the reviewed head |
| Commands | `gh pr ready 76`, then `gh pr merge 76 --merge --match-head-commit fa607cd5faa2621896fc312e1eb6acf36850ba36` |
| Not used | squash, rebase, force-push, check bypass, tag, branch deletion |

| CI run | Event | Executed | Skipped (not passes) |
|---|---|---|---|
| 53145656508 | pull request, `fa607cd` | 10/10 jobs successful | 74 path-gated steps |
| 53145657390 | manual dispatch, `fa607cd` | 10/10 jobs successful | 0 steps |
| 53152638706 | push, `bd21978` | 3 jobs successful: offline-checks, db-integration, advisory-evidence | 7 whole jobs, which run only on pull requests and manual dispatch |

Every branch, all 67 tags and candidate `7796c08` are unchanged. Record in the PR conversation: <https://github.com/rpahasara/cloud-autopsy/pull/76#issuecomment-8283527447>.

## <a id="added"></a>2. What was added

| File | Content |
|---|---|
| `core/registry_v3.py` | `RegistryV3`, a class of its own. `identity` has a `scope`: `binding` (the 0.2 rules) or `owner` (name-based, no sub-scope, host generation, capability `inventory` only, no relationship from or to it). The compatibility view for one call |
| `core/protocol_v5.py` | 0.5 manifest, job and profile, the generation rule, exact configuration, exact dispatch |
| `core/invocation_v5.py` | `InvocationLedger`, the issuer and executor interfaces, receipts, platform-made failures |
| `core/vectors/ca-invocation-0.5.json` and four documents | Two synthetic registries and manifests, generation, identity, refusal, digest and state vectors. Expected values were computed with SHA-256 and base32 without the product code; two of them are the values printed in the design |
| `tests/app/protocol_v5_fixtures.py` | Two invented providers with scopes of two and three segments, a synthetic credential issuer and executor |
| `tests/app/test_protocol_v5.py`, `test_invocation_v5.py` | The tests of [§4](#tests) |

**Changed files outside documentation:** two exact-set guards, as the design expected. `test_protocol_v3` and `test_relationship_identity` now name `core/protocol_v5.py` as one more user of the 0.3 and 0.4 internals. They stay exact sets. The test that the older loader refuses `ca-resource-registry/0.3` is unchanged.

**How the unmodified rules are reused.** Each 0.5 call rebuilds the inner objects from the documents, over a view that looks like an older registry. The view works only inside its `with` block and on its own thread. After the block every read is refused. For owner-scoped types it replaces the identity extraction with the host's own.

**Details settled during implementation**

| Point | Decision | Reason |
|---|---|---|
| 0.5 manifests and jobs have `to_document()`; `document` is refused | Stricter than the design | The older `failed_result` functions read only `job.document`. With that name they built an older failed document for a 0.5 job. Older validators refused it, but it should not exist |
| A broken association rejects the invocation, whatever bytes are offered | The order in the design: association, then bytes | Wrong bytes on a sound association still change nothing |
| The reference of an issuer answer is used up even if that answer is refused | Stricter than the design | An answer meant for another invocation must not be usable later |
| A limit on invocations ever opened (65,536, provisional), besides 1,024 live entries | The design asks for a fixed maximum of what is kept after removal | |
| Released and used references are used up too, also when the run failed or was interrupted | Stricter than the design | Found by the review ([§6](#review)) |
| `MemoryError` is no verdict. An invocation stays `captured` and can be accepted later | The design does not mention it | It says nothing about the result |
| An issuer that cannot give its release records: failure `release_unknown`, nothing captured | A reason of its own | The run had already happened |
| Methods are named `open_invocation` and `_live`, not `open` | An existing test forbids the text of a file-open call in `core` | The test was not touched |

## <a id="requirements"></a>3. The owner's requirements

| # | Requirement | How | Tests |
|---|---|---|---|
| 1 | Exact association | One entry holds job, references, session and captured digest. `accept(acquisition_id, data)` takes nothing else | `SubstitutionTests`, `ChangedBytesTests`, `CredentialReferenceTests`, `ReusedJobTests` |
| 2 | Identities only on the host | The ledger makes the `acquisition_id`; the generation is a digest of host values | `GenerationTests`, `AcceptanceTests` |
| 3 | Immutable inputs, monotonic states | Frozen values; one table of transitions, moved under a lock | `FrozenInputTests`, `StateTests`, `ConcurrencyTests` |
| 4 | No reuse, also after removal | IDs, references and job configurations outlive the entry | `StateTests`, `CredentialReferenceTests` |
| 5 | Wrong session: executor never starts | The profile judges the issuer's observation first; only `True` admits | `SessionTests` |
| 6 | Deterministic replay | The same entry gives the same result and identities | `ReplayTests` |
| 7 | Views cannot escape | [§2](#added) | `IsolationTests`, `CompatibilityTests` |
| 8 | No continuity, change or target | Refused in registry, manifest, job and result, with a profile that allows everything | `NoClaimOverTimeTests`, `RegistryTests`, `ManifestAndJobTests` |
| 9 | Result and receipt stay apart | `AcceptedAcquisition(result, receipt)`; the adapter gets the job bytes only | `AcceptanceTests`, `PrivacyTests` |
| 10 | Nothing verified is claimed | `coverage_verified` is false; `acquisition_authenticity` is the constant `unverified` and cannot be passed in | `AcceptanceTests`, `LimitationTests` |

## <a id="tests"></a>4. Tests

`test_protocol_v5.py` has 55 tests, `test_invocation_v5.py` 90. They cover every row of the "Protocol increment" table of the [design, §13](aws-stage3b-s3-design.md#tests). Synthetic documents only; nothing starts a process or opens a connection.

The concurrency tests run real threads against one ledger: one of many runs of an invocation wins, equal acceptances give equal results, and racing openings of one job ID keep one configuration.

## <a id="mutation"></a>5. Mutation checks

174 mutations, each in its own scratch copy and run against the two new test files; an unmodified control passes. **173 of 174 are detected.** They cover every line of the list in the [design, §13](aws-stage3b-s3-design.md#tests), that is identity, association, boundary and isolation, every one of the 21 job fields in the job digest, and each correction of [§6](#review).

**The one that is not detected changes nothing that can be observed.** It removes the check that an owner-scoped type is name-based. The reused 0.2 rules then refuse the same documents, because an immutable type must not declare a generation.

Mutations that survived at first, and what was done:

| Run | Survivors | Cause |
|---|---|---|
| First (135) | 13, and one that did not apply | Cases missing in the tests, among them: sessions the profile would admit although malformed, each side of the configuration comparison alone, and changed profile rules between the two checks. Cases added |
| Second (159) | 1 | The equivalent one above |
| After the corrections (174) | the same one, and 1 more | The test for R-7 had no malformed JSON. Test added; that mutation was run again with its control |

One mutation is detected while the test fixtures load, not by an assertion: the manifest no longer names the registry digest and is refused.

## <a id="review"></a>6. Review findings

An independent automated review (an AI reviewer, not a specialist review) read the code against the design and attacked it with probes. It found **no way to have wrong bytes, or the bytes of another attempt, accepted**. Its findings:

| ID | Finding | Disposition |
|---|---|---|
| R-1 | An `opened` or `captured` invocation that is never finished cannot be removed. Each one occupies a live entry until the process ends. When all are occupied, every new opening is refused. The same happens when an interruption hits after the capture and before `run` returns: the bytes are lost (10 of about 3,800 randomly timed interruptions in the reviewer's probe) | **Open, owner decision.** The approved design allows removal only from final states. A test records the behaviour. Possible change: an explicit `abandon` (`opened` to `failed`, `captured` to `rejected`) |
| R-2 | Only the issued reference was used up. A reference wrongly released to, or used by, a refused run could later be issued to another invocation and be accepted there | Corrected |
| R-3 | One interruption at a narrow point could leave an invocation claimed and never failed | Corrected. A second interruption during the clean-up itself can still do this; nothing is captured then |
| R-4 | Running out of memory while validating rejected a good capture for good | Corrected |
| R-5 | A replay could still return a value after another thread removed the entry. An acceptance that lost against a rejection gave another refusal than the recorded one | Corrected |
| R-6 | Some errors of a trusted profile, and a malformed grant, left `open_invocation` as raw exceptions with their own text | Corrected |
| R-7 | The refused bytes could be reached through the context of the raised exception | Corrected |
| R-8 | A failed receipt could show a digest after an interruption. A missing release record was reported as refused credentials | Corrected |
| R-9 | An interruption inside `open_invocation`, or between the issuer's answer and its reservation, can leave an entry nobody knows, or a reference that is not used up | **Open, small window.** Recorded in [§8](#limits) |
| R-10 | Missing tests: a reused job ID with another registry, manifest and version; a case-insensitive owner-scoped type; the comparison of verdicts | Added |

A rejected invocation also covers a broken association, and a trusted profile that fails while judging it. The state table of the design describes only an invalid result. The order of checks in the same section implies the wider meaning. **To be confirmed by the owner.**

## <a id="baselines"></a>7. Baselines and regression

Produced by the same scripts from `bd21978` and from this change, and compared file by file. All are equal.

| Output | Count | Result |
|---|---|---|
| AWS 0.2 outputs | 119 and 34 | `3ffcf739…`, `fe87b11f…`, unchanged |
| WP4-A (0.3) | 138 | `8a5384b3…`, unchanged |
| AWS Stage 2 (0.3) | 45 | `d0c06c6d…`, unchanged |
| B-1 (0.4) | 45 | `eba75915…`, unchanged |
| Stage 3A outputs collected from the older tests | 410 | unchanged. One of the 62 older tests in this harness fails on `bd21978` and on this change alike; the harness runs tests of an earlier commit against the newer tree. Not examined further |
| Collector recordings | 147 files | unchanged |
| Replay digests | 6 | unchanged |
| Candidate `7796c08` manifest | 1 | `d0a29195…`, unchanged |

Migrations, existing registries, manifests and vectors, workflows and dependencies have no change in the diff.

The full sequential regression, pull-request CI and manual CI run on the final commit. A document inside that commit cannot hold them, so they are in the checkpoint comment of the pull request, with every failure and skipped test.

## <a id="limits"></a>8. Limitations

- **Association is not authenticity.** An adapter that repeats an earlier output, or invents one, in a new run is accepted. A test shows it. `acquisition_authenticity` therefore stays `unverified` (BL-6).
- **An issuer and an executor that are wrong in the same way are not detected.** The ledger compares what they state.
- **Whoever constructs the ledger is trusted:** the issuer, the executors, the profiles and the configurations.
- **In memory only.** Entries, used identifiers and used references end with the process. One accepted result across restarts stays open (BL-5).
- **Unfinished invocations** occupy live entries (R-1).
- **Interruptions** inside `open_invocation`, or in the moment between the issuer's answer and its reservation, are not covered (R-9). Nothing can be accepted from them.
- **Release records are read once,** after the run. A later second release is not noticed.
- **The issuer is not told** that credentials are no longer needed after a refusal. Revocation belongs to the broker and is not part of this increment.
- **The value inside is a plain 0.3 `AcceptedResult`** without a protocol version. A later consumer must take the whole `AcceptedAcquisition`, and for failures the whole `PlatformFailure`, or it loses the receipt and the origin.
- **Observation identities** of immutable types are equal for two attempts of one job with equal content, as at 0.3 and 0.4. Those of owner-scoped types differ.
- **The limits** 1,024 and 65,536 are provisional.

## <a id="open"></a>9. Open points

- **Owner decisions:** R-1 (giving up an unfinished invocation) and the wider meaning of `rejected` ([§6](#review)).
- **Not authorized and not done:** merging, Stage 3B-2 (the S3 adapter), Lambda, Azure, live access, credential broker changes, runtime, worker, scheduler or agent activation, persistence, receipt storage, changes to 0.2, the collector or managed EC2 acquisition.
- **Open reviews and gates.** Security, privacy, provider and architecture reviews; CA-DEC-006, 009 and 010 (Proposed); G11, G12 and G13; BL-2 to BL-6 of the [design](aws-stage3b-s3-design.md#decisions).
- **Unexplained failure.** The product-kit job of manual run 53109662176 stays a failure without a known cause ([issue 75](https://github.com/rpahasara/cloud-autopsy/issues/75)).
