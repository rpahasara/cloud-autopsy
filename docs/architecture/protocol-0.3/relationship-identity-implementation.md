# B-1: canonical relationship identity, `ca-adapter-protocol/0.4` restricted increment (implementation record, with the PR #70 integration record)

**Status: INTEGRATED ON `main` AT `67522ee` (PR #71), SYNTHETIC ONLY, NOT ACTIVATED.** The [integration record](partition-boundary-hardening.md#integration71) is in the partition-boundary record. The rest of this document is kept as written before the integration, except where an update is marked.

- **Authority.** Prepared under the owner's "CA-MS-06 — AWS Stage 2 Controlled Integration and B-1 Canonical Relationship Identity GO" (2026-12-19).
- **State.** The implementation is in a draft pull request and stops at the review checkpoint. Merging it is not authorized.
- **Scope.** This is a restricted relationship-identity increment, not a general protocol redesign.
- **No acceptance.** Nothing here is a formal architecture, security, privacy or provider-specialist acceptance, and AI review is not an approval authority.
- **Unchanged decisions and gaps.** CA-DEC-006, CA-DEC-009 and CA-DEC-010 stay Proposed. G11, G12 and G13 stay open. No feature classification changes.
- **Residual risk and reviews.** No High or Critical residual risk is accepted, and all outstanding specialist reviews remain open.
- **Boundary hardening.** The "B-1 Final Boundary Hardening and Integration Readiness" GO (2026-12-21) found and corrected three boundary defects in the 0.4 path (F-1 to F-3). See [§16](#hardening). Merging is still not authorized.

## <a id="integration70"></a>1. PR #70 integration record (permanent record; integrated scope)

The owner authorized the controlled integration of the AWS Stage 2 synthetic implementation (PR #70) in the GO above. The dispositions were accepted within Tier 1 restricted synthetic engineering, and they are not formal acceptances. The controlled integration was carried out on 2026-12-19.

**Pre-conditions verified before the merge**

| Item | Value |
|---|---|
| Base `main` | `2f2c59d55d025e9d56993c5ec5c66c9f8ba26d2d` |
| PR head | `d440d4bffecc942f04c6be3c7736c9433216e956` |
| Head tree | `8eecd3f9542f0b934a7cc2881f2d2771c736b9f5` |
| Branch position and size | 0 commits behind main, 5 ahead; 18 files |
| Checks | 10/10 success |
| CI runs on the exact head | PR run 50367903126 and manual run 50367920389 |
| Reviews | 0 reviews, 0 review comments |

**Commands.** `gh pr ready 70`, then `gh pr merge 70 --merge --match-head-commit d440d4bffecc942f04c6be3c7736c9433216e956`. The integration used no squash, rebase, force-push, protection bypass or administrative override. It created no tag and deleted no branch.

| Merge verification | Value |
|---|---|
| Merge commit | `03926c731e784989ea875419964d01cdc1256359` |
| Parents | `2f2c59d55d025e9d56993c5ec5c66c9f8ba26d2d` (main), `d440d4bffecc942f04c6be3c7736c9433216e956` (approved head) |
| Tree | `8eecd3f9542f0b934a7cc2881f2d2771c736b9f5`, identical to the approved head tree |
| Tags | none created |
| Head branch | `feat/aws-stage2-synthetic`, retained |

**Push CI on `main`: run 50435977179, `push`, success, head `03926c7`.**

- **Executed and succeeded, with 0 skipped steps:** offline-checks (23 steps), db-integration (13 steps), advisory-evidence (8 steps).
- **Skipped by design on push (not passes):** collector-watch-kind, collector-logs-kind, collector-configmap-kind, collector-kind, k8s-adapter-kind, incident-eval-smoke, product-kit-isolated. They run on pull requests and on manual dispatch.

**Record in the PR conversation:** <https://github.com/rpahasara/cloud-autopsy/pull/70#issuecomment-7859978348>.

**Dispositions carried forward:**

- `coverage_verified = false` is preserved.
- Independent acquisition authenticity remains unresolved.
- No untrusted or out-of-process adapter activation is authorized.
- B-1 was the next increment, and this record covers it.

## <a id="scope"></a>2. Scope and what is not authorized

**In scope:**

- B-1 Option 2 of the [proposal](relationship-identity-proposal.md): CAR-based relationship targets under the exactly selected `ca-adapter-protocol/0.4`.
- The two restored AWS relationships, with separately versioned registry and manifest documents.
- Conformance vectors.
- This record, the global-identity disposition ([§11](#global)) and the Stage 3 reconciliation ([§12](#stage3)).

**Not authorized, and not done:**

- AWS Stage 3 implementation.
- Azure or GCP provider implementation.
- WP3 principal processing.
- Activation of the runtime, worker, scheduler or agents.
- Database persistence or migrations.
- New dependencies; botocore.
- Brokered egress, live signing or STS.
- Real cloud access, sandbox activation, customer data or secret retrieval.
- G13 closure.
- Formal acceptance.
- Production deployment.
- Merging this implementation.
- X-1 to X-6.

**Blockers.** The GO asked for a blocker report if the existing contract architecture made the change unsafe or materially broader than anticipated. It did neither. 0.4 reuses the 0.3 host code through a behaviour-preserving parametrization ([§3](#design)), and no unrelated contract was modified.

## <a id="design"></a>3. Protocol and compatibility design

**0.4 changes one thing.** `ca-adapter-protocol/0.4` is 0.3 with one change: a relationship target may be canonical (`{type, car}`). The manifest, job and result shapes, the restricted-1 rules, coverage, events, changes, limits and refusals are all the 0.3 rules.

**Shared validation, not a copy.**

- `core/protocol_v3.py` gains version-parametrized internals: `_decode_manifest`, `_authorize_job`, `_decode_job`, `_validate_result`, `_parse_result` and `_failed_result`. The public 0.3 functions call them with `ca-adapter-protocol/0.3`, and 0.3 legacy relationships still go through `protocol_v2._edges`.
- `core/protocol_v4.py` calls the same internals with `ca-adapter-protocol/0.4` and its own edge rule. Nothing else in 0.3 changed.
- Every manifest, job and result check is also bound to the exact version:
  - a 0.3 manifest cannot authorize or decode a 0.4 job;
  - a 0.4 job cannot validate a 0.3 result.
- Profiles declare `protocols`:
  - `ProviderProfileV3.protocols = (0.3,)`, inherited by the existing 0.3 profiles;
  - `ProviderProfileV4.protocols = (0.4,)`.

  So the 0.3 host refuses a 0.4 profile, and the 0.4 host refuses a 0.3 profile.

**Exact dispatch.**

- `protocol_v4.select_protocol` maps exactly 0.1, 0.2, 0.3 and 0.4 to their modules.
- `protocol_v3.select_protocol` is unchanged and still refuses 0.4. 0.3 does not accept canonical targets: they are refused with `relationship_rejected`/`shape_invalid`.
- There is no automatic upgrade, downgrade or fallback.
- On the adapter side:
  - `adapter_v4.acquire_selected` accepts only 0.4 with adapter 0.3.0, delegates every other version to the unchanged Stage 2 selection, and refuses 0.4 with any other adapter version;
  - `adapter_stage2.acquire_selected` is unchanged and still refuses 0.4.

**Behaviour preservation (verified before and after the refactor).**

| Evidence | Before (`03926c7`) | After |
|---|---|---|
| Stage 2 protocol 0.3 outputs: 9 response sets × 5 job configurations = 45 digests, aggregate `d0c06c6d9aa06df8e731b305ccfb2d7863e8ad524f4f34fd168589cbcf10d73a` | captured before any change | identical (also a test: `CompatibilityTests.test_stage2_03_outputs_match_the_pre_implementation_baseline`) |
| Protocol 0.3 tests | 83 | 83 pass (one guard extended, [§13](#evidence)) |
| WP4-A tests | 76 | 76 pass |
| Stage 2 tests | 105 | 105 pass (one guard extended, [§13](#evidence)) |
| WP4-A 0.3 baseline (138), AWS 0.2 baselines (119 and 34), 6 replay digests, 147 collector outputs | — | see [§13](#evidence) |

**Pinned documents.** The pinned Stage 2 registry (`5f34d953…`) and manifest (`ba9defb7…`, base `416ae06f…`), all WP4-A and 0.2 documents, paths, adapter versions and vectors are unchanged. The 0.4 documents are new files:

| Document | Identity | Digest |
|---|---|---|
| `ca-resource-registry-0.2-aws-rel04.json` | `aws-relationship-identity-registry` (registry contract 0.2, unchanged) | `98f82f57a95da6c69fa5028f578a413ef9b6cb7c8bdd0f96c49bb82942cc9e13` |
| `aws-ec2-adapter-manifest-0.4.json` | adapter `aws-ec2` 0.3.0, protocol 0.4 | `3f0b759e3f7d412518178a00d49d9e41918e54f94575ef7f9ce54efe33e57abb`; 0.2 view `242192de3a774b246d51096e233659614d30b570117ac0799d4fff4916ed6e2c` |

Relative to Stage 2, the 0.4 registry adds exactly two relationship declarations, and the 0.4 manifest differs in exactly `contract_version`, `adapter_version` and `registry`. Both facts are checked by a test. Both documents are pinned by digest in `app/aws_profile_v4.py`.

## <a id="target"></a>4. Target contract

A relationship target has exactly one of two forms:

- legacy `{"type", "uid", "name", "namespace"}`: the 0.2/0.3 rules, unchanged;
- canonical `{"type", "car"}`.

Both forms, neither form, extra fields, non-object targets and non-string values are all refused with `relationship_rejected`.

A canonical target is accepted only when every rule below holds (`protocol_v4.resolve_car_target`, then the edge rule):

1. **Grammar.** `car` is a string of at most 1,024 UTF-8 bytes (`MAX_CAR_BYTES`, provisional; the identity contract allows 4,096) that `identity.parse_car` accepts. That parser is strict: one canonical spelling, uppercase percent-encoding, no encoded unreserved characters, NFC, no control or format characters, and 1 to 8 scope segments. It is reversible (`format_car(parse_car(x)) == x`). No alias, shortened identifier or hash is accepted.
2. **Type.** The CAR type equals `target.type`. The relationship `(name, target type)` is declared by the registry for the source type. The target type is permitted by the manifest, but it need not be requested by the job ([§6](#dangling)).
3. **Source.** The source is a resource of the same result.
4. **Provider, partition and scope.** These must be the trusted binding's ([§5](#isolation)).
5. **Host rebuild.** The host rebuilds the identifier from the trusted binding (`identity.make_identity`, including case folding for case-insensitive types) and requires exact equality. The host formatter is authoritative.
6. **Native identifier.** The trusted 0.4 profile accepts the native identifier for the type and the bound scope (`ProviderProfileV4.car_target_native`; deny by default). The AWS profile rules:
   - EC2 IDs match their type's pattern.
   - Auto Scaling group, load balancer and target group ARNs are well formed for their type, and their partition, region and account equal the binding's.
   - RDS instance identifiers match `DbiResourceId`.
   - Every other type is refused.
7. **Incarnation.** The target type is not name-based. A CAR carries no generation and cannot distinguish incarnations, so name-based targets keep the legacy form.
8. **Derivation.** The edge is derived by the trusted profile from the accepted objects, byte for byte in its wire form.
9. **Duplicates.** Duplicates are refused by accepted identity, not by spelling. A legacy target and a canonical target naming the same resource for the same source and relationship are one edge, and the second is refused as a duplicate. A canonical spelling of an edge the profile derives in legacy form is "not derivable".

**Determinism.** Resolution is pure. Accepted edges are sorted by the 0.3 digest order. Two runs give identical bytes and identical accepted edges, which a test checks.

## <a id="isolation"></a>5. Scope and tenant isolation

- **A CAR does not establish tenant authorization.** The CAR has no tenant field. Every canonical target resolves under the trusted binding of the job, so the same CAR under two tenants is two identities with different keys (`test_a_car_does_not_establish_tenant`). Before any edge is read, the 0.3 envelope rules refuse:
  - a result whose `tenant_id` or `binding_id` differs from the job;
  - a binding of another tenant;
  - a binding with the same identifiers but another account, region or partition (`binding_inconsistent`);
  - an unbound profile, or one bound to another scope.
- **Provider and partition.** A mismatch is `result_out_of_scope`. Cross-provider references are therefore refused.
- **Account, region and sub-scope.**
  - For a type without a sub-scope, the CAR scope must equal the binding scope exactly. Widening (an extra segment) and narrowing (account only) are both refused with `result_out_of_scope`.
  - For a sub-scoped type (a Kubernetes namespace, an Azure resource group, a GCP zone), the scope must be the binding scope plus the source's own sub-scope. That sub-scope must be one of the job's sub-scopes (`result_out_of_scope`) and one of the binding's (`identity_scope_violation`). A cross-sub-scope target is refused, which also stops a namespace or resource-group bypass.
- **Native identifiers agree with the CAR scope.** An ARN naming another account, region or partition inside an in-scope CAR is refused by the profile rule (`native identifier`). A valid CAR syntax is never sufficient.
- **Cross-account and cross-provider relationships stay unsupported.** At the adapter, a reference list containing any out-of-scope ARN makes the whole Auto Scaling group or target group invalid (Stage 2 behaviour, unchanged). The out-of-scope ARN never appears as an edge or in the output.

## <a id="dangling"></a>6. Dangling references and CA-MS-08 resolution

**When a dangling reference is allowed.** A canonical target that names no resource of the result is accepted as a reference when rules 1 to 9 hold. The target type must be registered and permitted by the manifest, and may be unrequested. Examples:

- an Auto Scaling group's target group when target groups were not requested;
- a target group that the listing did not return.

The 0.2 and 0.3 rules already accept a legacy uid that names no resource (for example `in_vpc` when VPCs were not requested), and 0.4 keeps that behaviour unchanged.

**What a dangling reference never does:**

- create a resource;
- establish existence, connectivity, reachability, traffic, health or causation;
- create a coverage unit or change one;
- change the result status or gaps (`test_dangling_references_do_not_change_status_or_coverage`).

`protocol_v4.dangling(accepted)` lists the dangling edges. Their identity is the host-formed `ResourceIdentity`.

**Proposed CA-MS-08 resolution (design note, not implemented):**

- Persist a dangling edge as an edge row whose target is `(tenant_id, car)` with no resource foreign key, marked `unresolved`. The CAR is the same key as `ResourceIdentity.key()` for immutable types, so later resolution is an exact join under the same tenant, never a name match.
- Resolve the edge when a later accepted inventory observation of the same tenant, binding and CAR exists. Keep the resolution time and the observation that resolved it as provenance. Never back-date the resource's existence to the edge's time.
- An edge that has been unresolved for longer than the CA-MS-08 retention or recency window stays unresolved. It is never deleted silently, and graph-completeness claims exclude it.
- Name-based types never take this path (rule 7).

This needs the CA-MS-08 persistence review ([persistence.md](persistence.md)) and is not authorized here.

## <a id="restored"></a>7. Restored relationships and B-2 preservation

| Edge | Source attribute | Evidence token | Target |
|---|---|---|---|
| `aws.autoscaling.group --registers_with--> aws.elbv2.targetGroup` | `TargetGroupARNs` | `autoScalingGroup.targetGroupARNs` | CAR of the target-group ARN |
| `aws.elbv2.targetGroup --attached_to--> aws.elbv2.loadBalancer` | `LoadBalancerArns` | `targetGroup.loadBalancerArns` | CAR of the load-balancer ARN |

**Derivation.**

- Both edges are derived by `worker/adapters/aws_adapter/relationships_v4.derive(objects, scope)`, which the adapter and the trusted profile both call. The host rebuilds and compares every CAR.
- The source attributes are the Stage 2 projections, already acquired and scope-checked. No new provider operation, permission or field is involved.
- Basis is `declared`: the provider object names the target. These edges never imply connectivity or traffic.
- The Stage 2 edges are unchanged, still in legacy form.

**Supported subset.** Completeness is relative to the supported subset: Stage 2 plus the two edges. Listeners, rules, classic load balancers, warm pools and traffic sources stay out of scope.

**B-2 is preserved unchanged.**

- `relationships_observed` for target groups is still `specs_stage2.targets_observed`. A non-instance group, missing `Targets`, a list at the bound or contradictory entries cannot claim complete relationships (`B2PreservationTests`).
- The valid partial `attached_to` edge is still emitted when member discovery is incomplete.

**Additional, independent line.** The 0.4 profile also requires the reference list behind each restored edge to be present: absence is never "no references".

- Before F-1 ([§16.1](#f1)), the shared inventory rule required these lists, so the predicate could not fire. The adapter also turned an absent list into `[]`, so an absent list reached the host as an observed empty one.
- Since F-1, the 0.4 adapter keeps an absent list absent and reports the relationships unit `partial`. The 0.4 profile admits that inventory resource, and the predicate is the line that refuses a forged `complete` claim (`result_invalid`, "contradicted by incomplete relationship evidence").

**No verified-coverage claim.** `coverage_verified` stays false. The B-2 limitation also still applies: an adapter that omits or fabricates well-formed entries is not detectable structurally.

## <a id="formatter"></a>8. Adapter-side formatter (bounded shared primitive)

The isolated adapter cannot import trusted core or application code. The Kubernetes adapter's `k8s_acquisition.py` copy shows the same constraint.

**The formatter.** `worker/adapters/aws_adapter/car.py` is a stdlib-only formatter with a deliberately narrow domain:

- every component is 1 to 512 printable ASCII characters;
- the provider and type-key grammar is the identity contract's;
- scopes have 1 to 8 segments;
- the whole CAR is at most 1,024 bytes.

Outside the domain the formatter raises `ValueError`; it never produces a best-effort spelling.

**Equivalence with the host formatter.** Inside the domain the output is exactly `identity.format_car`. Tests check this over:

- every conformance vector;
- every printable ASCII character, in the native, partition and scope positions;
- generated ARNs across three partitions, three regions and three resource kinds.

**The host remains authoritative.** A test replaces the adapter formatter with one that emits lowercase hex. The adapter and the profile then agree with each other, and the host still refuses the edge because it rebuilds the identifier itself (`test_the_host_rebuilds_rather_than_trusts_the_adapter_spelling`).

**Imports.** Another test checks with `ast` that `car.py`, `relationships_v4.py` and `adapter_v4.py` import nothing outside the adapter package and the standard library.

## <a id="vectors"></a>9. Conformance vectors

**File.** `src/cloud_autopsy/core/vectors/ca-relationship-target-0.4.json`: ASCII, LF, provisional and synthetic. The CAR strings are spelled by hand from the grammar.

**Bindings and registries.** The vectors reuse the bindings of `ca-resource-identity-0.1.json`. AWS cases use the 0.4 registry and the trusted 0.4 AWS profile. The Kubernetes, Azure and GCP cases use the synthetic identity registry with no provider check. They are compatibility evidence for the grammar and scope rules only. No Azure or GCP provider and no 0.4 Kubernetes profile exists.

**10 valid cases:**

- AWS target-group, load-balancer and Auto Scaling group ARNs;
- an EC2 instance and a subnet (native uids);
- an RDS `DbiResourceId`;
- a namespaced Kubernetes pod and a cluster-scoped node;
- an Azure VM in a resource group;
- a GCP instance in a zone.

**27 invalid cases, each with an exact code and detail:**

| Category | Cases |
|---|---|
| Malformed | too few fields, wrong scheme |
| Noncanonical | lowercase hex, an encoded unreserved character, a raw `:` |
| Overlong, non-string | — |
| Type | type mismatch, unregistered type |
| Native identifier | contradicts the scope (another account inside an in-scope CAR); wrong type of ARN; query-string channel; free-text channel |
| Scope | unauthorized account, region and partition; widening; narrowing; cross-provider |
| Kubernetes | namespace not in the job; cross-namespace; namespace not in the binding; another cluster |
| Azure | mixed-case alias; name-based storage account |
| Global and name-based | S3 bucket name (name reuse is not identity, [§11](#global)) |
| GCP | zone not in the binding |

**Result-level vectors in `tests/app/test_relationship_identity.py`:**

- restored edges accepted and resolved, and the several-targets case;
- dangling references: target type not requested, target absent from the listing, no status or coverage change;
- forged CARs: account, region, partition, native contradiction, wrong ARN type, type mismatch, undeclared and reversed relationships, noncanonical, overlong, not derivable;
- both or neither form, missing source, bad basis or evidence, extra fields;
- duplicates, legacy plus canonical for one edge, and the canonical spelling of a legacy-derived edge;
- cross-tenant and binding substitution;
- incomplete target-group evidence under B-2;
- determinism.

## <a id="privacy"></a>10. Security and privacy (`restricted-1`)

**Unchanged.**

- Actors are withheld, principals are empty, no actor is present, and no principal is processed.
- No change is inferred.
- There is no verified-coverage claim. The acceptance profile and coverage assertion are the 0.3 constants, checked by a test.

**Canonical identifiers are not a free-text channel.**

- The native part of an accepted AWS CAR must fully match a reviewed identifier pattern: an EC2 ID, a typed ARN, or `DbiResourceId`.
- A query string, a key-value suffix, or any other text is refused. The vectors include `PLANTED` canaries.
- Refusal messages are fixed text. They never echo the identifier, which a test checks for every invalid vector.
- The field-aware canary scenarios of Stage 2 run under 0.4. No canary reaches the result bytes, the accepted result, or any CAR. Nothing is logged.

**Boundaries.** The runtime, worker, scheduler and agent boundaries are unchanged. The exact activation sets are tested:

- `protocol_v4` is referenced only by `app/aws_profile_v4.py`;
- `aws_profile_v4` and `adapter_v4` are referenced by no source module;
- the 0.4 version string appears only in `protocol_v4.py` and `adapter_v4.py`.

## <a id="global"></a>11. Global identity disposition (documentation only; no runtime implementation)

**Update 2027-01-01.** The owner confirmed partition plus owning account as the identity scope, with the region never part of it. For S3, the generation "from first observation" below is replaced by one host-assigned generation per acquisition (approved in principle), because a name must never establish continuity ([Stage 3B design](aws-stage3b-s3-design.md#identity)). Nothing is implemented.

This disposition answers the proposal's open question on global types. It is a proposal for owner review, and nothing here is implemented. No global-scope runtime rule was needed for the vectors. The S3 vector shows only that name-based targets are refused.

**Separate the concepts.**

- **Identity scope** is what makes the identifier unique: provider, partition and the owning scope, recorded in the CAR.
- **Acquisition scope** is where the adapter lists from: one account and region per job.
- **Authorization scope** is what the trusted binding permits.
- **Location** is the region where a resource lives, recorded as metadata.
- **Incarnation** distinguishes a resource from a later re-creation under the same name, through a generation.

These five must never be conflated.

**Proposed rules.**

- **Account-owned global resources.** Examples are S3 general-purpose buckets and IAM roles. Their identity scope is partition plus owning account: `car:aws:<partition>:<account>:<type>:<id>`. The region is never part of a global resource's identity, and a region change never makes a new identity.
- **Region as metadata or acquisition scope.** For a global type the region is metadata (for example `BucketRegion`) or the acquisition filter (a `bucket-region` request). It is never identity.
- **Explicit provider-specific authorization.**
  - A global type needs a profile rule that names it. The rule states how the owning account is established: from the binding's credentials (S3 `ListBuckets` returns only the caller's buckets), never from response text.
  - Without such a rule, the 0.4 scope check refuses an account-only scope for an account-and-region binding, as the `scope-narrowing-account-only` vector shows.
- **S3 name reuse is not identity.** A bucket name can be reused, by another account, after deletion. `CreationDate` can change and is not an incarnation. So:
  - a bucket is name-based: a CAR plus a generation that the host assigns from first observation;
  - change binding never uses a current name match alone;
  - canonical relationship targets to buckets stay refused (rule 7) until the generation question is reviewed.
- **Lambda names and ARNs do not establish continuity.** The unqualified ARN is a reusable alias. Whether a recreated function keeps the ARN is not stated by AWS, so the ARN is assumed reusable. Lambda identity is treated like RDS names (D-S2-2 style): no event binds across incarnations by name or ARN match.

## <a id="stage3"></a>12. Stage 3 reconciliation (documentation only; no Stage 3 implementation)

The [Stage 3 plan](aws-stage3-proposal.md#reconciliation) has been updated to match this increment. In summary:

**EBS volumes**

- **Identity and scope.** Identity is `VolumeId` under account and region; the `vol-` pattern is still to be verified. The zone must be in the region and `ownerId` must equal the binding account.
- **Multi-attach.** Volume `attached_to` instance edges use plain EC2 IDs (legacy form, representable since 0.2). A canonical form is unnecessary unless an ARN-valued target is added.
- **Completeness.** AWS-managed attachments without an `instanceId` make the unit partial under the B-2 pattern. Completeness is conservative.
- **Health.** The health signal (`DescribeVolumeStatus`) stays a separate review candidate and `unsupported` until reviewed.

**S3 buckets**

- **Scope and acquisition.** Global, account-owned identity ([§11](#global)). Acquisition is account-wide `ListBuckets` filtered by `bucket-region`, and the regional scope holds only with that filter.
- **Ownership and incarnation.** Ownership comes from the credentials. Name reuse is not identity. `CreationDate` is not an incarnation.
- **Change binding.** No change is bound by a current name match.
- **Dependencies.** S3 needs the owner's global-scope decision and a generation rule before it is implemented. Canonical relationship targets to buckets stay refused.

**Lambda functions**

- **Identity and event names.** The identity is reusable (an alias). CloudTrail event names are versioned API names, still to be verified.
- **`ListFunctions` returns `Environment.Variables`.** The open question is whether metadata can be collected without exposing environment variables. On the documented API it cannot be shown: dropping sensitive fields from the output does not prove that they were never read.
- **Security review gate.** Lambda sensitive-response admission remains a security review gate, before any Lambda acquisition.

## <a id="evidence"></a>13. Test evidence and documented extensions

**New tests.** `tests/app/test_relationship_identity.py` adds 49 tests: compatibility and baselines, formatter equivalence, conformance vectors, restored relationships, dangling references, canonical-target refusals, B-2 preservation, privacy and activation. The boundary hardening adds 18 more (67 in total): `ReferenceEvidenceTests` (10), `PartitionBoundaryTests` (4) and `IdentityDuplicateTests` (4). See [§16](#hardening).

**Documented extensions of existing tests.** Both stay exact sets, and neither removes or weakens an assertion:

- `test_protocol_v3.test_v03_is_not_activated_in_the_worker_or_runtime`: the exact allowed set adds `core/protocol_v4.py`, which imports the 0.3 internals. Its own activation is tested separately.
- `test_aws_stage2.test_nothing_in_the_runtime_reaches_the_stage2_path`: the exact set of modules referencing the Stage 2 profile becomes `{app/aws_profile_v4.py}`, which extends it. An added assertion checks that `aws_profile_v4` is referenced by no source module. The guard's intent (no runtime path reaches the trusted Stage 2 profile) holds transitively.

**Suite counts and preservation results.** These come from the sequential regression and CI, and are reported at the checkpoint and in the pull request:

- 105 Stage 2, 76 WP4-A, 83 protocol 0.3 and the AWS 0.2 tests;
- the 119 and 34 AWS 0.2 baselines, the 138 WP4-A baseline and the 45 Stage 2 0.3 baselines;
- the 6 replay digests and 147 collector outputs;
- migrations 0001 to 0014, DeepSeek, candidate `7796c08`, PR #14, T1 to T7, S1 to S2, D12 and the 160 features.

## <a id="limitations"></a>14. Limitations and residual risks (none accepted)

- **Synthetic only.** No provider has been contacted, and every provider fact keeps the assumptions recorded in the Stage 2 record.
- **Structural only.**
  - The host checks consistency, scope and derivation. It cannot detect an adapter that omits or fabricates well-formed references.
  - Independent acquisition authenticity remains unresolved, and `coverage_verified` stays false.
- **Provisional bounds.** `MAX_CAR_BYTES` is provisional.
- **Name-based targets.** Name-based target types have no canonical form until a generation rule for references is reviewed.
- **Dangling references are references, not evidence of existence.** Their resolution is CA-MS-08 work, which is not designed in detail here.
- **Compatibility evidence only.** The Azure, GCP and Kubernetes vectors test the grammar and scope rules, not providers. CA-MS-07 needs the Azure canonical-case and resource-ID rules reviewed.
- **Specialist reviews open.** The receiving-boundary security review, the privacy review and the provider reviews remain open.
- **Reference-list authenticity (F-1).** The host refuses a `complete` relationships claim over an absent reference list. It cannot tell an adapter that read an absent field as `[]` from one that observed `[]`; that still depends on truthful acquisition.
- **0.3 partition boundary (F-2).** The 0.3 Stage 2 path keeps the shared boundary check (account and region only). A 0.3 Stage 2 profile bound to another partition still validates a result with ARNs of that partition. This predates B-1 and is left unchanged; it needs a separate owner decision ([§16.2](#f2)). **Update:** the owner authorized the correction, which is in a separate draft pull request ([record](partition-boundary-hardening.md)).

## <a id="procedure"></a>15. Integration procedure (proposed; not authorized)

1. The owner reviews the draft pull request at its exact head and tree, with fresh pull-request and manual-dispatch CI (10/10, 0 skipped manual steps). Failed runs are preserved, and skipped tests are reported separately.
2. Only on a separate owner GO:
   - `gh pr ready <n>`, then `gh pr merge <n> --merge --match-head-commit <approved head>`;
   - no squash, rebase, force-push, bypass, tag or branch deletion;
   - verify the merge commit, its parents, tree equality with the approved head, and push CI (executed vs skipped jobs);
   - record the integration in the pull-request conversation and in the next documentation increment.
3. Stop if any verification fails.

## <a id="hardening"></a>16. Final boundary hardening (F-1 to F-3)

Prepared under the owner's "CA-MS-06 — B-1 Final Boundary Hardening and Integration Readiness GO" (2026-12-21) on draft PR #71.

**Starting state (verified)**

| Item | Value |
|---|---|
| `main` | `03926c731e784989ea875419964d01cdc1256359` |
| PR #71 head | `2e0f0d0c0c7f83ba5d54e4671ebb30b740e7228b` |
| Tree | `6027343f0810870c898a4a2e65ea8673b0f9bd64` |
| Branch position and size | 2 commits ahead, 0 behind; 18 files |
| Working tree | clean |

Each defect was reproduced before it was corrected, with scratch scripts run against `2e0f0d0`. The corrections are in commit `73e04af`, and the same cases are now regression tests.

### <a id="f1"></a>16.1 F-1: missing versus explicitly empty reference evidence

**Finding: reproduced.** The Stage 2 projections (`specs_stage2.project_asg` and `project_target_group`) read an absent `TargetGroupARNs` or `LoadBalancerArns` field as `[]`. The 0.4 adapter therefore asserted `complete` relationships when the raw list was absent. The test used raw synthetic `DescribeAutoScalingGroups` and `DescribeTargetGroups` items, through the 0.4 adapter and the 0.4 host:

| Raw field (Auto Scaling group or target group) | Before (`2e0f0d0`) | After |
|---|---|---|
| absent | relationships `complete`, no gap, accepted `complete`. Same output as `[]` | field absent from the projection, resource kept (inventory `complete`), relationships `partial` with an `invalid_response` gap. A forged `complete` claim is refused |
| `[]` | `complete`, no edges | unchanged |
| valid list | `complete`, one CAR edge per reference | unchanged |
| two to sixteen references (`MAX_REFS`) | `complete`, sixteen edges at the bound | unchanged |
| `null`, a string, an object, a non-string member | item refused; inventory and relationships `partial`, `invalid_response` | unchanged |
| duplicate references | item refused | unchanged |
| seventeen references (over `MAX_REFS`) | item refused | unchanged |
| another account, region or partition | item refused | unchanged |
| one valid group and one with the field absent | relationships `complete` | valid edges kept, relationships `partial` with the gap |

**Provider assumptions.** From the AWS API reference, read on 2026-12-21:

- [`AutoScalingGroup`](https://docs.aws.amazon.com/autoscaling/ec2/APIReference/API_AutoScalingGroup.html) `TargetGroupARNs` and [`TargetGroup`](https://docs.aws.amazon.com/elasticloadbalancing/latest/APIReference/API_TargetGroup.html) `LoadBalancerArns` are both arrays of strings, `Required: No`.
- Neither page, nor [`DescribeAutoScalingGroups`](https://docs.aws.amazon.com/autoscaling/ec2/APIReference/API_DescribeAutoScalingGroups.html) nor [`DescribeTargetGroups`](https://docs.aws.amazon.com/elasticloadbalancing/latest/APIReference/API_DescribeTargetGroups.html), states what an absent field means. The `DescribeAutoScalingGroups` example shows an empty `<TargetGroupARNs />` element, but that is an example, not a rule.
- No convention found states that an empty list is always serialized or always omitted. Optionality is therefore not read as proof that absence means an observed empty collection, and no stronger documented semantics exist to justify that reading.
- Quotas, recorded and not acted on here:
  - [Auto Scaling](https://docs.aws.amazon.com/autoscaling/ec2/userguide/ec2-auto-scaling-quotas.html) allows 50 ELB target groups per group, above the provisional `MAX_REFS` of 16. A group with 17 to 50 target groups is refused whole, as in Stage 2.
  - The [Application Load Balancer quotas](https://docs.aws.amazon.com/elasticloadbalancing/latest/application/load-balancer-limits.html) allow one load balancer per target group. The projection still accepts up to 16 and does not tighten this.

**Correction (0.4 only)**

- `relationships_v4.project` is the 0.4 projection. It is the Stage 2 projection, except that a reference list absent from the provider item is left out of the projection. Only key absence counts: `null` and malformed values keep the Stage 2 refusal.
- `adapter_v4.Context.relationship_gaps` adds `invalid_response` to the relationships unit of a type whose accepted items lack the list. The inventory unit is unaffected.
  - `invalid_response` is the closest existing gap reason: the response did not carry the evidence a complete claim needs.
  - The restricted increment adds no protocol vocabulary. A dedicated reason would be a protocol change for the owner to decide.
- `aws_profile_v4.AwsProfileV4.admits_resource` admits an Auto Scaling group or target-group inventory projection without its list, and still requires every other inventory field. The existing `relationships_observed` line then refuses any `complete` claim.
- Shared code: `adapter_stage2.Context` gains two hooks, `project` and `relationship_gaps`. Their defaults are the Stage 2 behaviour (the `specs_stage2` projector, no extra gap), and `_list` and `_coverage` call them. The Stage 2 0.3 projection functions and output are unchanged: 45 of 45 digests, and the `ReferenceEvidenceTests` 0.3 case.

**Host-independent versus acquisition-dependent**

| The host can refuse, from the received result | Still depends on truthful acquisition |
|---|---|
| a `complete` relationships claim when an accepted projection lacks its reference list | whether a present `[]` was observed or invented from an absent field |
| a reference list that is malformed, duplicated, over the bound or out of scope (allowlist and scope check) | whether a well-formed list is complete: omitted references are not detectable |
| an edge not derived from the accepted list, or a CAR that is not the host's spelling | whether the provider item really carried the references |

A test pins the right-hand column: an adapter patched to read absence as `[]` produces a result that the host accepts as `complete`.

**Changed expectation (explicit).** `B2PreservationTests.test_missing_reference_lists_refuse_complete` forges a complete result with the list deleted.

- Before: refused as `result_field_not_allowed`, because the inventory rule required the field.
- After: refused as `result_invalid` ("complete relationships are contradicted by incomplete relationship evidence"), because the inventory rule now admits it.

The forgery is still refused; only the refusing line changed. The assertion was not weakened: it now also checks the refusal detail.

### <a id="f2"></a>16.2 F-2: trusted profile partition consistency

**Finding: reproduced.** `protocol_v3._trusted_boundary` compares `profile.bound_scope()` with `binding.scope`. For AWS that is `(account, region)`; the partition is not part of it, and `AwsProfileStage2.bound_scope` and `AwsProfileV4` return only those two. A profile bound to `aws-cn` with the binding's account and region therefore passed the shared check.

The forged result rewrote every ARN to `arn:aws-cn:` and had no CAR relationships. Under an `aws` binding and an `aws-cn` profile, the 0.4 host accepted it `complete`, with resource identities such as `car:aws:aws:…:arn%3Aaws-cn%3Aautoscaling…`: the binding partition and the native ARN partition contradict each other. With CAR relationships, the same forgery was refused only because the profile's CARs carried `aws-cn` ("not derivable").

**Correction (0.4 only)**

- `ProviderProfileV4.bound_partition()` is deny-by-default (`None`); `AwsProfileV4` returns the bound scope's partition.
- `protocol_v4._partition_boundary` refuses (`result_invalid`, `binding_inconsistent`) unless the profile is a `ProviderProfileV4` bound to the binding's partition.
- It runs through a new optional `boundary` hook of `protocol_v3._validate_result`, called right after `_trusted_boundary`. 0.3 passes no hook, so its behaviour is unchanged. This is the only change to shared boundary code.

**Tested combinations (`PartitionBoundaryTests`)**

- A partition-mismatched profile refuses each of these, as received, with `aws-cn` ARNs, and without CAR edges:
  - results with CAR targets;
  - results without relationships;
  - results with explicitly empty reference lists;
  - legacy-only EC2 results.
- The correct profile refuses `aws-cn` ARNs as `result_field_not_allowed`.
- A binding in another partition than the job is refused as `result_job_mismatch`.
- An unbound profile, a 0.3 profile claiming 0.4 without the 0.4 interface, and the 0.3-only Stage 2 profile are each refused as `result_invalid`.

**0.3 residual, left unchanged.** The same forgery is still accepted by the 0.3 host with a Stage 2 profile bound to `aws-cn`. This predates B-1, and correcting it would change shared 0.3 boundary behaviour, so it is left for a separate owner decision. `test_the_03_boundary_is_unchanged` pins it. EC2-only paths (0.2 and WP4-A 0.3) carry no partition in their native identifiers.

**Update.** The owner later authorized the correction. The WP4-A 0.3 path was found to share the boundary defect, and the pinning test was replaced by a strict rejection test ([record](partition-boundary-hardening.md)).

### <a id="f3"></a>16.3 F-3: identity-level duplicate semantics

**Finding: reproduced.** `protocol_v4._edge_key` included `target_name` even when the target had a resolved `ResourceIdentity`. A test-only profile derived three `has_member` edges to the same instance, differing only in the optional legacy name (`None`, `node-a`, `node-b`), and the host accepted all three as distinct edges.

**Correction.** A resolved target is keyed by its identity alone (`ResourceIdentity.key()`: tenant, CAR, generation). An unresolved target is keyed by its name, and a resolved and an unresolved target never share a key.

- The 0.2 rules already pin an unresolved target's namespace to the source's sub-scope, which the source identity carries, so the name-and-scope distinction is kept.
- No name-based canonical target contract is introduced: name-based types still cannot be canonical targets.

**Tests (`IdentityDuplicateTests`).** Direct `_edge_key` cases:

- identical canonical edges;
- legacy and canonical forms of one identity;
- resolved targets with different optional names;
- different identities, and the same CAR under another tenant;
- distinct and identical unresolved names;
- unresolved versus resolved.

Result-level cases through a test-only subclass of the 0.4 profile, which adds fixed extra derived edges and is never used outside tests:

- named variants are refused as duplicates;
- legacy plus canonical forms, with and without a name, are refused;
- distinct unresolved names (`a`, `b`, and `web-tg` beside the canonical target-group edge) are accepted;
- the same unresolved name twice is refused.

### <a id="mutation"></a>16.4 Mutation checks

Each corrected safeguard was mutated in a separate worktree at `73e04af`, and `test_relationship_identity` was run once per mutation. All ten mutations were detected (killed), and the restored worktree passed.

| Mutation | Detected by |
|---|---|
| M1: the 0.4 projection reads absence as `[]` | 3 `ReferenceEvidenceTests` |
| M2: the 0.4 adapter drops the relationships gap | 2 `ReferenceEvidenceTests` (the host refuses the adapter's complete claim) |
| M3: the 0.4 inventory rule requires the list | 4 `ReferenceEvidenceTests`, `B2PreservationTests` |
| M4: the 0.4 predicate ignores an absent list | 2 `ReferenceEvidenceTests`, `B2PreservationTests` |
| M5: the 0.4 boundary hook is not passed | 2 `PartitionBoundaryTests` |
| M6: the partition comparison is removed | `PartitionBoundaryTests` |
| M7: the profile type check is removed | `PartitionBoundaryTests` |
| M8: the name-sensitive key is restored | 2 `IdentityDuplicateTests` |
| M9: the resolved key ignores the identity | 31 tests across the module |
| M10: the unresolved key ignores the name | 2 `IdentityDuplicateTests` |

### <a id="compatibility16"></a>16.5 Compatibility evidence

Each digest set was computed with one script in both worktrees, and the sets were compared entry by entry:

| Evidence | `2e0f0d0` | `73e04af` |
|---|---|---|
| AWS 0.2: 17 scenarios × 7 configurations (119) | aggregate `3ffcf739…` | identical (also `V02ByteIdentityTests`) |
| AWS 0.2: 17 scenarios × {scan, watch} (34) | aggregate `fe87b11f…` | identical |
| WP4-A 0.3 (138) | `8a5384b3…`, the pinned `WP4A_BASELINE` | identical |
| Stage 2 0.3 (45) | `d0c06c6d…`, the pinned `STAGE2_03_BASELINE` | identical |
| B-1 0.4 outputs over the same 45 configurations | `eba75915…` | identical: no baseline response set omits a reference list |
| Collector list-mode outputs (147) | listing `c42a1aaf…` | identical |
| Six replay digests | as recorded in the CA-MS-05 record | identical |

The repository holds no pinned constant for the 34-digest AWS 0.2 set. The set above is its recomputation, as defined in the table, compared between the two commits.

Preservation against `main` `03926c7` passed (`fail=0`):

- contracts, engine, collector, API, identity, registry, `protocol.py`, every existing vector, migrations 0001–0014 (no new migration), `.github`, product kit and prototype are all byte-identical;
- DeepSeek SHA256SUMS and the archived evaluation evidence are OK;
- candidate tag `7796c08` and its manifest are unchanged;
- CA-DEC-006 stays Proposed.

Both activation guard sets are unchanged:

- `test_v03_is_not_activated_in_the_worker_or_runtime`;
- `test_nothing_in_the_runtime_reaches_the_stage2_path`, together with the 0.4 module guards of `ActivationTests`.

The new docstrings were written so that the text-based guards still see exactly the reviewed sets. `coverage_verified` stays false.

### <a id="candidate"></a>16.6 Integration candidate

- **Correction commit:** `73e04af`.
- **Integration candidate:** the commit that adds this section, the final head of PR #71. A commit cannot record its own SHA or tree, so the final head SHA, its tree, and the fresh pull-request and manual-dispatch CI runs on it are recorded in the PR #71 conversation and at the controlled integration checkpoint.
- **Still not authorized, and not done:** merging, marking ready, auto-merge, AWS Stage 3, Azure or GCP, activation, persistence or migrations, dependencies, live cloud access, residual-risk approval, closing review gates, and formal acceptance.
