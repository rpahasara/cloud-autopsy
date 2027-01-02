# AWS Stage 3B-2 (S3 general purpose buckets): implementation record, with the PR #78 integration record

**Status: IMPLEMENTED IN A DRAFT PULL REQUEST, SYNTHETIC ONLY. NOT INTEGRATED, NOT ACTIVATED.**

- **Authority.** The owner's "GO — controlled integration of PR #78, followed by AWS Stage 3B-2 synthetic implementation" (2027-01-02). Phase A authorized the integration of PR #78 ([§1](#integration78)). Phase B decided on the recovery of the invocation ledger ([disposition](protocol-0.5-lifecycle-hardening.md#disposition)). Phase C authorized this increment under the [approved design](aws-stage3b-s3-design.md).
- **Scope.** A bucket inventory from invented responses. No AWS call, credential broker, live activation, persistence, deployment, Lambda, Azure, dependency or migration.
- **No acceptance.** No specialist gate is closed and no residual risk is accepted.

**In short**

1. A separate adapter `aws-s3` `0.1.0` lists buckets under protocol 0.5 and registry contract 0.3. Its manifest and registry have exactly the digests approved in the design.
2. Only the bucket name and region are reported. A bucket belongs to its partition and account; the region is metadata.
3. Credentials of another account or partition stop the run **before** the adapter starts.
4. An interrupted or contradictory listing fails as a whole. A listing with anything withheld is never `complete`.
5. **No existing module under `src/` was edited.** Protocol and ledger behave as before.
6. This shows which host run delivered the bytes. It does **not** show that AWS was read, or that no bucket is missing ([§8](#limits)).

Contents: [1 PR #78 integration](#integration78) · [2 What was added](#added) · [3 Security boundaries](#boundaries) · [4 Tests](#tests) · [5 Mutation checks](#mutation) · [6 Independent review](#review) · [7 Baselines and regression](#baselines) · [8 Limitations](#limits) · [9 Open points](#open)

## <a id="integration78"></a>1. PR #78 integration record (protocol 0.5 lifecycle hardening)

| Item | Value |
|---|---|
| Reviewed head | `0232a472360e42e48bd41456bf48b1aaeb3ba72e` |
| Reviewed tree = merged tree | `fbf4b3b0da529cfbc6c4d2036c99db10c35ad212` |
| Merge commit, resulting `main` | `ebdc29aa3db4c653a30f2747b70e4333acc66dbd`, 2027-01-02T04:54:53Z |
| Parents | `c6ce559d6d4d7272f4f37e5fed8360e77b15493b` (main), then the reviewed head |
| Commands | `gh pr ready 78`, then `gh pr merge 78 --merge --match-head-commit 0232a472360e42e48bd41456bf48b1aaeb3ba72e` |
| Not used | squash, rebase, force-push, check bypass, tag, branch deletion |

| CI run | Event, commit | Result | Skipped (not passes) |
|---|---|---|---|
| 53244633454 | pull request, `0232a47` | 10/10 jobs successful | 66 path-gated steps |
| 53244637421 | manual dispatch, `0232a47` | 10/10 jobs successful | 0 steps |
| 53250860407 | push, `ebdc29a` | 3 jobs successful: offline-checks, db-integration, advisory-evidence | 7 whole jobs, which run only on pull requests and manual dispatch |

**Not reclassified by the merge.** The full local regression of that head failed: 17 of 19 steps, two failed tests, now tracked in issues [79](https://github.com/rpahasara/cloud-autopsy/issues/79) and [80](https://github.com/rpahasara/cloud-autopsy/issues/80). The invalid mutation rounds stay invalid. One timing mutation still survives ([RC-6](protocol-0.5-lifecycle-hardening.md#disposition)).

Every other branch, every tag and candidate `7796c08` are unchanged.

## <a id="added"></a>2. What was added

| File | Content |
|---|---|
| `worker/adapters/aws_adapter/specs_s3.py` | Name rules, projection, grouping of repeated names, host checks. Pure functions |
| `worker/adapters/aws_adapter/adapter_s3.py` | The listing: requests, retries, pages, owner comparison, status |
| `app/aws_profile_s3.py` | Trusted profile with both digests pinned |
| `core/vectors/ca-resource-registry-0.3-aws-s3.json`, `aws-s3-adapter-manifest-0.5.json` | The two documents of [design §7](aws-stage3b-s3-design.md#configuration) |
| `tests/app/aws_s3_fixtures.py`, `test_aws_stage3b_s3.py` | Synthetic responses, credential issuer and executor; tests |

**Changed existing test.** `test_protocol_v5.ActivationTests` keeps its exact sets and now names the new profile and adapter. The design expected this. No other expectation changed.

**How a run works**

1. The host opens an invocation. The synthetic issuer returns a reference, and the account and partition it observed from its session.
2. The trusted profile compares both with the binding. On any difference the run fails and the adapter is not started.
3. The adapter sends `ListBuckets` with the region filter and page size on every page, to the region's own endpoint.
4. The ledger captures the bytes, compares the credential references, and only then reads the result.
5. The host forms each identity: `car:aws:aws:<account>:aws.s3.bucket:<name>`, with a new generation for every acquisition.

**Details the design left open**

| Point | Choice |
|---|---|
| Form of `Owner.ID` (new assumption **A-13**) | The pages read for the design state none. 1 to 256 visible ASCII characters count as well formed; anything else refuses the listing |
| Regions of other partitions | `cn-` and `us-gov-` regions are refused in the partition `aws`, in profile and adapter |
| Equality of repeated items | Every member is compared after decoding, including its JSON type. The order of members does not matter |
| Null `ContinuationToken` | Malformed. Only a page without that member ends the listing (A-6) |
| A redirect that carries another error code | Still a redirect: `adapter_error`, no second request |
| Access-denied codes of other services, without status 403 | Judged by the status: `adapter_error` for 4xx, `api_unavailable` with retry for 5xx |
| Coverage the host admits | `complete` or `partial` after a full scan for the inventory, `unsupported` for the rest. The design's rule table does not mention this method |

## <a id="boundaries"></a>3. Security boundaries

| Boundary | Control | What remains |
|---|---|---|
| Account and partition | `admits_session`: exactly these two attributes, equal to the binding, asked before the start and again before acceptance | Synthetic values. They prove nothing about real credentials |
| Permission | One operation, `s3:ListAllMyBuckets`. The existing credential broker refuses this adapter, which is correct until its own reviewed change | The permission shows every bucket name of the account, in all regions |
| Region | In every request, on every item, in the host's check of every result | A bucket that AWS leaves out silently cannot be seen |
| Attempt, job, tenant | The ledger of protocol 0.5, unchanged | As recorded [there](protocol-0.5-implementation.md#limits) |
| Owner evidence | Two different owners, or a malformed one, refuse the listing without a stated cause | Equal or missing owners prove nothing |
| Completeness | The host refuses a `complete` that the status, coverage or gaps of the same result contradict, and every estimate (`sampled`, `unknown`) | **A result that leaves out or invents a well-formed bucket and claims `complete` is accepted.** `coverage_verified` is always false |
| Privacy | Two reported fields; fixed codes for everything withheld | Bucket names are chosen by customers and may contain personal data |

Nothing states that a bucket is the same as in an earlier acquisition. Changes cannot be requested, and health and relationships are `unsupported`.

## <a id="tests"></a>4. Tests

`test_aws_stage3b_s3.py` has 91 tests. Every accepted or refused result goes through the real 0.5 ledger and host.

| Topic | Cases |
|---|---|
| Wrong credentials | 15 altered sessions (other account or partition, malformed account, missing or extra attribute): the adapter never starts. Released or used reference of another attempt, credentials issued for another tenant, job or attempt, one reference for two tenants |
| Account, partition, region | Bindings the profile cannot represent; 13 wrong region values; names that state another account or region, in adapter and host |
| Mixed attempts, replay | Output exchanged between two attempts or ledgers; changed bytes; equal listings of two attempts get two generations; a replay gives the same one |
| Tenants | Jobs, grants, bindings and references of another tenant |
| Pages | Every page order, short and empty pages, repeated and malformed tokens, 50 and 51 pages, failure on a later page, expired credentials with a page token |
| Repeated names | Equal, different and unusable twins in every order, on one page and on several |
| Responses | Malformed, oversized and hostile bodies; every row of the design's error table |
| Forged results | Forged completeness, estimates, resources, scope, edges, events, changes and health |
| Limits | 4,999, 5,000 and 5,001 buckets; output and runtime limits at their exact edges |
| Privacy | Planted values in every forbidden member, in withheld names, tokens, error texts, references and sessions; none in bytes, results, receipts, refusals or logs |

What the host cannot detect has a test of its own, so that the limitation stays visible: an invented bucket is accepted.

## <a id="mutation"></a>5. Mutation checks

150 mutations of the two adapter modules, the profile and the two pinned documents, each in its own scratch copy and run against `test_aws_stage3b_s3.py`. The unmodified control passes. They cover every line of the [design's list](aws-stage3b-s3-design.md#tests) that concerns these files.

| Result | Count | Meaning |
|---|---|---|
| Detected by a failing test | 147 | |
| Refused while loading | 2 | A changed registry or manifest no longer matches its pinned digest, so no test starts |
| Not detected | 1 | An unbound profile that looks at a session. The next comparison, with the binding it does not have, refuses in every case. No observable change |

The mutations of protocol and ledger in that list were run for [3B-1](protocol-0.5-implementation.md#mutation) and the [lifecycle hardening](protocol-0.5-lifecycle-hardening.md#tests). Those modules are unchanged, so they were not run again. The surviving timing mutation there is still open.

**Earlier rounds, not counted.** Two were stopped: the first was too slow, the second ran on code that the review then changed. The third was complete, with 151 mutations. Four survived it and one could not be applied. Two survivors were missing test cases, one pointed to a variable without effect, which was removed, and the last is the one in the table.

## <a id="review"></a>6. Independent review

An AI reviewer, not a specialist review, attacked the change with probes. It compared 433 random listings with its own reading of the design and found no difference in names, gaps or status. It found no exception, hang or leak from a hostile response, and no wrong session that was accepted.

| ID | Finding | Disposition |
|---|---|---|
| S-1 | The host accepted an inventory reported as `sampled` without any gap, or as `unknown` beside admitted buckets | Corrected: `admits_coverage` |
| S-2 | A redirect with a throttling code was requested again and could end as `complete`. Some other errors were judged by their code although the design judges them by their status | Corrected |
| S-3 | A null page token ended the listing as `complete` | Corrected: malformed |
| S-4 | A test and this record said that every contradicted completeness claim is refused. Counters in the diagnostics are not compared | Wording corrected. The counters are not evidence |
| S-5 | The wait between attempts, one provider check and one privacy check were not really tested | Tests added or replaced |
| S-6 | A name that states an account and a region of another form had the wrong reason | Corrected |
| S-7 | Some malformed jobs gave an unplanned exception type | Corrected. The host decodes every job first |
| S-8 | Numbers in unknown members are compared after decoding, so `1.0` and `1.00000000000000001` count as equal | Kept. The listing is `partial` in both cases |
| S-9 | The host accepts a `partial` result that keeps buckets of earlier pages after a failed page. The adapter never does this | Open limitation. The profile does not see the gaps; a rule would need a protocol change |
| S-10 | Undocumented signs of an incomplete page, for example `IsTruncated`, are ignored | Open point for the AWS review |

Each corrected finding was reproduced first and has a test.

## <a id="baselines"></a>7. Baselines and regression

Captured on `ebdc29a` before the first code change and again on this increment, with the same scripts.

| Output | Count | Result |
|---|---|---|
| AWS 0.2 outputs | 119 and 34 | unchanged |
| WP4-A (0.3), AWS Stage 2 (0.3), B-1 (0.4) | 138, 45, 45 | unchanged |
| Stage 3A outputs collected from the older tests | 410 | unchanged |
| Protocol 0.5: digests, jobs, generations, accepted and refused results of the synthetic providers | 134 | unchanged |
| Collector recordings, replay digests, candidate `7796c08` manifest | 147, 6, 1 | unchanged |

The full sequential regression, pull-request CI and manual CI run on the final commit. A document inside that commit cannot hold them, so they are in the checkpoint comment of the pull request, with every failure and skipped test.

## <a id="limits"></a>8. Limitations

- **Association is not proof of acquisition.** An adapter that invents or repeats output is not noticed ([BL-6](aws-stage3b-s3-design.md#decisions)).
- **Session attributes are fixture values.** No documented field of the response names the account (BL-2).
- **Provider behaviour is taken from documentation.** Assumptions A-1 to A-13 are not verified against real responses (BL-3).
- **Responses are JSON in the shape of an SDK.** S3 answers in XML, and no live parser is reviewed (BL-4).
- **Earlier pages.** The host cannot refuse a `partial` result that keeps the buckets of a listing that broke off (S-9).
- **Names.** Old and reserved names are withheld. An account that has one never gets a `complete` listing of that region.
- **Size.** At most 50 pages and 5,000 buckets for each account and region.
- **No tracking over time.** Each acquisition gives new identities, and consumers must not join them by name. Retention is open (BL-5).
- **Recovery.** A lost answer of the issuer stops the ledger ([disposition](protocol-0.5-lifecycle-hardening.md#disposition)).

## <a id="open"></a>9. Open points

- **Not authorized and not done:** merging, activation, AWS calls, credential broker changes, recovery option C, persistence, Lambda, Azure, CA-MS-08.
- **Specialist reviews, all open:** security (session evidence, permission scope, hostile responses), privacy (customer-chosen names), AWS provider behaviour (A-1 to A-13) and architecture.
- **Decisions and gates, all open:** CA-DEC-006, 009 and 010 (Proposed); G11, G12 and G13; BL-2 to BL-6 of the design; RC-1 to RC-6 of the disposition.
- **Unexplained failures:** issues [75](https://github.com/rpahasara/cloud-autopsy/issues/75), [79](https://github.com/rpahasara/cloud-autopsy/issues/79) and [80](https://github.com/rpahasara/cloud-autopsy/issues/80).
