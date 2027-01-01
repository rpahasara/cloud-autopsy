# AWS Stage 3A (EBS volumes): synthetic implementation record

**Status: INTEGRATED ON `main` AT `c483cd9`, SYNTHETIC ONLY, NOT ACTIVATED.** The sections below describe the reviewed change as it was prepared. Its integration is recorded [separately](trusted-configuration-hardening.md#integration73).

- **Authority.** Prepared under the owner's "CA-MS-06 — Partition Boundary Controlled Integration and AWS Stage 3A (EBS) Synthetic Implementation GO". Part A authorized the integration of PR #72 ([its record](partition-boundary-hardening.md#integration72)). Part C authorized this increment. The owner's "CA-MS-06 — AWS Stage 3A EBS Final Boundary Hardening GO" authorized one correction cycle, recorded in [§15](#hardening).
- **State.** Integrated through PR #73 under a separate owner GO ([record](trusted-configuration-hardening.md#integration73)).
- **Scope.** EBS only. S3 (Stage 3B) and Lambda (Stage 3C) are not authorized and not started ([plan](aws-stage3-proposal.md)).
- **No acceptance.** Nothing here is a formal security, privacy, provider or architecture acceptance. No residual risk is accepted, and every specialist review stays open.

Contents: [1 Design](#design) · [2 Provider sources](#sources) · [3 Assumptions](#assumptions) · [4 Identity and ownership](#identity) · [5 Relationships](#relationships) · [6 Coverage](#coverage) · [7 Change evidence](#changes) · [8 Privacy](#privacy) · [9 Tests](#tests) · [10 Mutation checks](#mutation) · [11 Preservation](#preservation) · [12 Regression](#regression) · [13 Limitations and gates](#limitations) · [14 Candidate](#candidate) · [15 Final boundary hardening](#hardening)

## <a id="design"></a>1. Final design

| Item | Value |
|---|---|
| Type | `aws.ec2.volume`, added to the eight B-1 types, whose output is unchanged |
| Protocol, adapter | `ca-adapter-protocol/0.4` (unchanged), adapter version `0.4.0` |
| Registry | `ca-resource-registry-0.2-aws-stage3a.json`, `registry_id` `aws-stage3a-registry`, digest `ff6061b5…07acc` |
| Manifest | `aws-ec2-adapter-manifest-0.4-stage3a.json`, digest `b430f25d…4d000` |
| Trusted profile | `app/aws_profile_stage3a.py`, which pins both digests |
| New permission | `ec2:DescribeVolumes`, and nothing else |
| Capabilities | inventory and relationships from `DescribeVolumes`; health and changes declared **without operations**, so the host admits only `unsupported` |

**Files.**

- New: `worker/adapters/aws_adapter/{specs,relationships,adapter}_stage3a.py`, the profile, the two vectors, `tests/app/aws_stage3a_fixtures.py` and `tests/app/test_aws_stage3a_ebs.py`.
- Changed: `adapter_stage2.py` gains class-level extension points (type table, order, excluded codes, caller, listing subject). Their defaults are the Stage 2 values, and all Stage 2 and B-1 outputs are byte-identical ([§11](#preservation)).
- Changed: two exact-set activation guards ([§9](#tests)).
- No contract, engine, collector, database or workflow file changed. No dependency was added.
- Changed by the [hardening](#hardening): `core/protocol_v4.py` (two host checks), `app/aws_profile_v4.py` (names its configuration) and one line in `adapter_stage2.py`. The protocol version, the wire format and every registry and manifest are unchanged.

**Selection is exact.** `acquire_selected` serves `0.4` with adapter `0.4.0` here and passes every other pair to the B-1 selection. The B-1 path refuses `0.4.0`. Results, manifests and profiles of the two versions are refused in each other's place, whatever the result holds ([EBS-1](#ebs1)).

## <a id="sources"></a>2. Provider sources (official AWS references, read 2026-12-31)

| Topic | What the reference states | Consequence |
|---|---|---|
| [DescribeVolumes](https://docs.aws.amazon.com/AWSEC2/latest/APIReference/API_DescribeVolumes.html), [Query-Requests](https://docs.aws.amazon.com/AWSEC2/latest/APIReference/Query-Requests.html) | Pagination by `nextToken`, null at the end. A page may be empty and still carry a token. Order is not guaranteed. | Pages are read until no token is left; output does not depend on order. |
| [Managed-resource visibility](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/amazon-ec2-managed-instances.html) | Volumes managed by AWS services can be hidden from list operations. Hidden is the default for many accounts. `IncludeManagedResources` returns them. | **The listing always sends `IncludeManagedResources=true`.** Without it, hidden volumes would be missing without any sign and a complete inventory would be false. |
| [Volume](https://docs.aws.amazon.com/AWSEC2/latest/APIReference/API_Volume.html) | Every member is optional, including `ownerId` and `volumeArn`. States and types are enumerated. `multiAvailabilityZoneConfiguration` is returned only for Multi-AZ volumes. | [§4](#identity) |
| [VolumeAttachment](https://docs.aws.amazon.com/AWSEC2/latest/APIReference/API_VolumeAttachment.html) | Every member is optional. States: `attaching`, `attached`, `detaching`, `detached`, `busy`. `instanceId` and `device` are null for AWS-managed attachments. | [§5](#relationships) |
| [Multi-Attach](https://docs.aws.amazon.com/ebs/latest/userguide/ebs-volumes-multi.html) | `io1`, `io2` and `io2a` only, up to 16 instances in the volume's Availability Zone. | One edge per instance; a list of more than 16 is refused. |
| [Multi-AZ volumes](https://docs.aws.amazon.com/ebs/latest/userguide/ebs-multi-az-volumes.html) | `gp3` and `io2`, with a standby zone list. | Excluded by the GO. |
| [Volume states](https://docs.aws.amazon.com/ebs/latest/userguide/ebs-describing-volumes.html) | `available` means not attached, `in-use` means attached. | Used to detect contradictory attachment evidence. |
| [Resource IDs](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/resource-ids.html), [ID format](https://docs.aws.amazon.com/AWSEC2/latest/APIReference/API_DescribeIdFormat.html) | 17-character identifiers for volumes, among others. Examples show 8 and 17 characters. | [§3](#assumptions) |
| [Service authorization](https://docs.aws.amazon.com/service-authorization/latest/reference/list_amazonec2.html) | ARN form `arn:${Partition}:ec2:${Region}:${Account}:volume/${VolumeId}`; `DescribeVolumes` is a List action. | ARN checks |
| [Eventual consistency](https://docs.aws.amazon.com/ec2/latest/devguide/eventual-consistency.html) | Describe results may lag behind recent calls. | A listing is what the API returned, never proof of the current state. |
| CloudTrail: [LookupEvents](https://docs.aws.amazon.com/awscloudtrail/latest/APIReference/API_LookupEvents.html), [Resource](https://docs.aws.amazon.com/awscloudtrail/latest/APIReference/API_Resource.html), [record contents](https://docs.aws.amazon.com/awscloudtrail/latest/userguide/cloudtrail-event-reference-record-contents.html), [log examples](https://docs.aws.amazon.com/awscloudtrail/latest/userguide/cloudtrail-log-file-examples.html) | None states which resources, names or type strings appear for the five volume calls. | [§7](#changes) |

## <a id="assumptions"></a>3. Unsupported or unverified assumptions

Each is synthetic only and must be verified before any live acquisition.

| ID | Assumption | State |
|---|---|---|
| E-1 | A `VolumeId` is `vol-` and 8 or 17 lower-case hexadecimal digits | The character set is not stated |
| E-2 | A `VolumeId` names one volume for its lifetime and is not reused | **Not stated.** Neither immutability nor absence of reuse is claimed |
| E-3 | `OwnerId` or `VolumeArn` is present in responses | **Not stated.** The [CLI example](https://docs.aws.amazon.com/cli/latest/reference/ec2/describe-volumes.html) shows neither. See the impact in [§4](#identity) |
| E-4 | An attachment's `InstanceId` belongs to the volume's account and region | Only the shared Availability Zone is documented |
| E-5 | `IncludeManagedResources` needs no further permission and returns every hidden volume | Not contradicted by the reference; not verified |
| E-6 | Multi-AZ volumes always carry `multiAvailabilityZoneConfiguration` | As documented; not verified |
| E-7 | Standard zones are the region name and one letter | As documented. Local and Wavelength Zones have longer names and are excluded |
| E-8 | SDK-shaped member names (`Volumes`, `State`), where the wire uses `volumeSet` and `status` | From the CLI and SDK references |
| E-9 | `AuthFailure` handling, `MaxResults` range, and whether deleted volumes stay listed | Not stated or not specific to volumes; nothing depends on them |
| E-10 | Size, IOPS and throughput bounds | Provisional sanity bounds of this project, not AWS limits |

**Not consulted.** An AWS Knowledge Center article on [attachment history](https://repost.aws/knowledge-center/list-attachments-history-ebs-volume) may describe event lookups by volume ID. The site refuses automated reads, so its content was not verified and nothing relies on it.

## <a id="identity"></a>4. Identity, ownership and scope

- **Identity.** `VolumeId`, provisional. The host forms `car:aws:<partition>:<account>/<region>:aws.ec2.volume:<VolumeId>` from the trusted binding.
- **Ownership evidence.** At least one of `OwnerId` and `VolumeArn` must be observed. Null counts as absent. Each one present must agree with the bound partition, region and account and with the `VolumeId`.
- **Missing and contradictory are distinct.** No evidence gives `owner_missing`. A foreign owner or ARN gives `account_mismatch`, `partition_mismatch`, `region_mismatch` or `arn_volume_mismatch`. One valid field never excuses a contradictory other field.
- **Nothing is synthesized.** Only observed fields are projected. No owner is filled in from the binding.
- **Independent host check.** The trusted profile checks the same fields again and refuses a volume without ownership evidence.
- **Zone.** Must be a standard zone of the bound region.

**Impact of the conservative ownership policy (E-3).** If AWS omits both optional fields for a volume, that volume is not admitted. Its inventory and relationships become `partial` with `invalid_response`. If AWS omits both for every volume of an account, **no volume is admitted at all**, although the listing succeeded. Because the CLI example shows neither field, this case is realistic. It must be checked against real responses before live use. Relaxing the rule needs an owner decision.

**Excluded configurations.** Multi-AZ volumes, volumes in Local or Wavelength Zones, and unknown volume types are not projected. Inventory and relationships become `partial` with `resource_type_unsupported`.

**Absent settings stay absent.** A missing `Encrypted` or `MultiAttachEnabled` is never read as false.

## <a id="relationships"></a>5. Relationships

`aws.ec2.volume --attached_to--> aws.ec2.instance`, basis `declared`, evidence `volume.attachments`, with the legacy target form. No new relationship identity contract exists, and a volume is never a canonical target.

| Attachment state | Edge | Reason |
|---|---|---|
| `attached`, `busy` | yes | The attachment exists |
| `attaching`, `detaching` | yes | The API still lists the attachment. The state stays in the projection, and no completed transition is claimed |
| `detached` | no | The entry states that no attachment is left |

| `Attachments` evidence | Result |
|---|---|
| `[]` | Observed empty list; complete |
| Member absent | Stays absent. **Never turned into an empty list.** Relationships `partial` |
| Null, not a list, non-object entries, more than 16 entries | The volume is refused; nothing is truncated |
| AWS-managed entry without instance ID | **Withheld**: the entry stays visible without its reference; `partial` with `resource_type_unsupported` |
| Other volume ID or zone, missing or malformed instance ID, unknown state | Withheld; `partial` with `invalid_response` |
| Entries identical in every member | Counted once |
| Different entries that name one instance, usable or not | The instance is contested: one withheld entry for the usable ones, one for each unusable one, and no edge ([EBS-3](#ebs3)) |
| The named instance was observed in another Availability Zone | No edge; `partial` with `invalid_response`. The entry stays as projected ([EBS-2](#ebs2)) |
| `in-use` without, or `available` with, a current attachment | Edges kept; `partial` |
| Several current attachments without `MultiAttachEnabled` | Edges kept; `partial` |

- **Valid edges survive** beside withheld entries and refused volumes.
- **Host refusal.** `relationships_observed` (the B-2 pattern) refuses a complete claim over missing, withheld or contradictory evidence. `coverage_verified` stays false.
- **Dangling references** to instances that were not listed are reported by the existing 0.4 `dangling` helper and never become resources.

## <a id="coverage"></a>6. Coverage

| Capability | Possible outcomes |
|---|---|
| Inventory | `complete` after a full listing without refused items; otherwise `partial` or `unknown` |
| Relationships | `complete` relative to the supported subset ([§5](#relationships)); otherwise `partial` or `unknown` |
| Health | `unsupported`. `DescribeVolumeStatus` is not requested |
| Changes | `unsupported` ([§7](#changes)) |

A job that requests only volume changes cannot be authorized, because no event source is declared for the type.

## <a id="changes"></a>7. Change evidence: deferred

The GO allows requested-only evidence for five calls **if** the official documentation supports unambiguous resource references. It does not:

| Call | Mapping | What is missing |
|---|---|---|
| `CreateVolume` | deferred | Whether the event names the new volume, which exists only in the response |
| `DeleteVolume`, `ModifyVolume` | deferred | The `ResourceName` and `ResourceType` form for volumes |
| `AttachVolume`, `DetachVolume` | deferred | The same, and which of the volume and the instance is named |

- **Unsupported capability.** Volume changes are declared without operations. The calls are outside the reviewed event table, so they yield no event and no change, and the host refuses any result that claims one.
- **No inference.** A volume missing from a listing is never reported as deleted.
- **To resolve later.** A reviewed, sanitized sample of each event, or an official statement of its resource list, and then a separate GO.

## <a id="privacy"></a>8. Privacy

The projection is a strict allowlist: `VolumeId`, `OwnerId`, `VolumeArn`, `AvailabilityZone`, `State`, `VolumeType`, `Size`, `Iops`, `Throughput`, `Encrypted`, `MultiAttachEnabled`, and per attachment `InstanceId`, `State`, `DeleteOnTermination`.

**Never projected:** KMS, snapshot and source-volume identifiers, Outpost ARNs, device paths, tags, AWS-managed resource ARNs, owning services, operator metadata, timestamps and every other field.

Canaries in each forbidden category are absent from result bytes, identifiers, diagnostics, refusals, exceptions and logs. Refusals carry fixed codes only.

## <a id="tests"></a>9. Tests

`tests/app/test_aws_stage3a_ebs.py` had 62 tests at the implementation commit, synthetic only ([§15](#hardening) adds 20):

- artefact pins and exact differences from B-1, permissions, exact dispatch and activation;
- B-1 output equality for the eight earlier types under every B-1 response and job combination;
- identity, ownership, zone and scope, on the adapter and independently on the host;
- all documented states and types, and unknown ones; Multi-Attach, managed, duplicate and conflicting attachments; empty, missing, null and malformed lists; bounds; dangling references;
- pagination in every order, empty pages, repeated and expired tokens, denial, throttling, retry exhaustion, malformed and oversized responses, and runtime, resource and output limits;
- host refusal of forged edges, fields, scope, health, changes and complete claims;
- privacy canaries.

**Changed guard expectations (exact closed sets).** The Stage 3A modules build on the 0.4 path, so two existing guards name them:

| Guard | Added |
|---|---|
| `test_relationship_identity` | `aws_profile_stage3a.py` uses `protocol_v4` and `aws_profile_v4`; `adapter_stage3a.py` uses `adapter_v4`; `relationships_stage3a.py` uses `relationships_v4` |
| `test_aws_stage2` | `aws_profile_stage3a.py` uses `aws_profile_v4` |

Both guards also require that nothing uses the Stage 3A profile. No other existing expectation changed.

## <a id="mutation"></a>10. Mutation checks

38 targeted mutations were run at the implementation commit in scratch copies, each against the 62 tests. **All 38 were detected**, and the unmutated control passed. They cover:

- **ownership and scope (9):** foreign owner, ARN scope, synthesized owner and zone, on the adapter and the host;
- **unsupported configurations and listing (3):** Multi-AZ projection, missing gaps, listing without managed volumes;
- **attachments (14):** absent or null read as empty, both bounds, volume and zone mismatch, managed marker, dropped entries, conflicts, `detached` edges, state and Multi-Attach contradictions;
- **host completeness (2):** predicate removed or weakened;
- **relationship gaps, unknown states, changes, versions, pins and privacy (10).**

## <a id="preservation"></a>11. Baselines and preservation

Computed with one script at `240f3a2` and at the implementation commit, and compared entry by entry. All are identical:

| Outputs | Aggregate |
|---|---|
| AWS 0.2 (119) | `3ffcf739…` |
| AWS 0.2 (34) | `fe87b11f…` |
| WP4-A 0.3 (138) | `8a5384b3…` |
| Stage 2 0.3 (45) | `d0c06c6d…` |
| B-1 0.4 (45) | `eba75915…` |
| Collector list mode (147) | listing `c42a1aaf…` |
| Six replay digests | as recorded in the CA-MS-05 record |

Byte-identical to `240f3a2`: contracts, engine, collector, API, `protocol.py`, registry and identity code, every earlier vector, registry and manifest, migrations 0001–0014 (none added), `.github`, product kit and prototype. Candidate tag `7796c08` and its manifest are unchanged. CA-DEC-006 stays Proposed.

## <a id="regression"></a>12. Local regression (sequential), implementation commit `c374976`

Historical evidence, kept as recorded. The run after the hardening is in [§15](#hardening-regression).

Run at the implementation commit in one worktree, **strictly one suite at a time**. The whole sequence was run twice, because the first one had failures. **Neither sequence was free of failures.** Every suite has at least one complete passing run on this commit.

| Suite | Discovered | Passed | Failed | Skipped | Run |
|---|---|---|---|---|---|
| app | 903 | 860 | 0 | 43 | second sequence |
| contracts | 326 | 326 | 0 | 0 | second sequence |
| collector | 233 | 233 | 0 | 0 | second sequence |
| product kit | 204 | 204 | 0 | 0 | second sequence |
| engine | 154 | 154 | 0 | 0 | second sequence |
| prototype | 96 | 95 | 0 | 1 | second sequence |
| supply chain | 81 | 81 | 0 | 0 | second sequence |
| api | 60 | 60 | 0 | 0 | second sequence |
| browser | 54 | 51 | **2** | 1 | second sequence |
| browser | 54 | 53 | 0 | 1 | separate run straight after it |
| heldout | 37 | 35 | 0 | 2 | second sequence |
| eval | 19 | 19 | 0 | 0 | second sequence |

verify-fixtures, the three document validators, offline bundles, demo, advisory fixtures and the supply-chain check exited 0. The 47 skipped tests need POSIX, Linux isolation, privileges or the database driver tree. They are not counted as passes. The app suite had 841 tests before; the 62 new ones are the difference.

**First sequence: product kit, 3 errors.** The kit refused the worktree as unclean because of `prototype/out/`. The `demo` step had written it there earlier in the same worktree. This was the order of the local run, not a product defect. With the product kit before `demo`, 204 of 204 passed.

**Browser failures.** The failing tests differed from run to run, mostly page-load timeouts. All nine runs were compared with the Windows power log:

| Run | Commit | In Modern Standby during the run | Result |
|---|---|---|---|
| First sequence | `c374976` | 506 s | 4 errors |
| Rerun | `c374976` | 246 s | 2 errors |
| Rerun | `240f3a2` | 0 s | passed |
| Alternating 1 | `240f3a2` | 0 s | passed |
| Alternating 2 | `c374976` | 533 s | 2 errors |
| Alternating 3 | `240f3a2` | 0 s | passed |
| Alternating 4 | `c374976` | 0 s | passed |
| Second sequence | `c374976` | 488 s | 2 errors |
| Separate run | `c374976` | 0 s | passed |

Every run that overlapped standby failed, and every run without it passed. All failures fell on this commit; `main` was never run during standby. The browser suite imports none of the changed modules, and its inputs are identical on both commits. Standby is therefore the likely cause. It was not reproduced deliberately, so it is not claimed as proven.

## <a id="limitations"></a>13. Remaining limitations and gates (none accepted or closed)

- **Truthful acquisition.** The host cannot detect an adapter that leaves an attachment out, reads an absent list as `[]`, or fabricates a well-formed owner. A test records this.
- **Ownership availability** ([§4](#identity)) may make real inventories partial or empty.
- **Provider assumptions** E-1 to E-10 are unverified.
- **Volume changes and health** are unsupported.
- **Hidden managed EC2 instances (found here, not changed; [owner decision](#hardening-decisions)).** The same visibility setting applies to `DescribeInstances`. The existing EC2 listings of 0.2 to 0.4 do not ask for managed instances, so a `complete` instance inventory could leave out hidden ones. Correcting that changes pinned baselines and needs its own owner decision. It must be settled before live acquisition.
- **The 0.3 boundary has no exact-configuration check** ([EBS-1](#ebs1)). Reproduced, not changed here. Corrected later in PR #74 ([record](trusted-configuration-hardening.md), [integrated](aws-stage3b-s3-design.md#integration74) at `8182da0`).
- **0.2 binding consistency** is a mandatory hardening requirement before 0.2 callers or trust boundaries expand ([decision](partition-boundary-hardening.md#decisions72)).
- **Load-sensitive collector test**, tracked separately ([decision](partition-boundary-hardening.md#decisions72)).
- **Open gates:** security, privacy, provider and architecture reviews; CA-DEC-006, 009 and 010 (Proposed); G11, G12 and G13.
- **Not authorized and not done:** merging, S3, Lambda, Azure, GCP, protocol 0.5, activation, live AWS access, customer data, persistence, migrations and dependencies.

## <a id="candidate"></a>14. Integration candidate

The implementation is commit `c374976` and the boundary hardening is commit `8273490`. The other commits on the branch change documentation only. The candidate is the final head of the draft pull request. A commit cannot record its own SHA, so the head, tree and CI run IDs are recorded in the pull-request conversation.

## <a id="hardening"></a>15. Final boundary hardening (2027-01-01)

One correction cycle on the draft pull request. It started from head `8bad2b6`, tree `ecf2a2e`, on `main` `240f3a2`. Each finding was reproduced on that head before anything was changed.

| Finding | Reproduced | Disposition |
|---|---|---|
| [EBS-1](#ebs1) Exact trusted profile compatibility | Yes, in both directions | Corrected at the 0.4 boundary |
| [EBS-2](#ebs2) Availability Zone consistency across resources | Yes, by acquisition and by the host | Corrected in both |
| [EBS-3](#ebs3) Mixed-validity attachment conflicts | Partly: the gap was honest, but the contested edge was kept | Corrected in the projection |

### <a id="hardening-decisions"></a>Owner decisions

1. **The conservative ownership policy stays.** Ownership evidence is never synthesized. Whether real responses carry `OwnerId` or `VolumeArn` (E-3) is a **mandatory provider-validation gate** before live acquisition.
2. **Hidden managed EC2 instances are a mandatory acquisition-coverage correction** before live use. The 0.2, 0.3 and B-1 outputs are not changed here. The limitation and the separate versioned increment are in the [managed-instance plan](aws-managed-instance-coverage-proposal.md).
3. **EBS health and change evidence stay unsupported.**

### <a id="ebs1"></a>EBS-1: one exact trusted configuration

**Before.** The host compared the protocol version, the job's manifest and the binding, but not which adapter version the profile was reviewed for. Nor did it compare the registry passed for validation with the job.

| Result | Own profile | The other version's profile | The other registry |
|---|---|---|---|
| Stage 3A, no volume admitted: empty, failed, partial, EC2 only | accepted | **accepted** | accepted for EC2 only; otherwise refused as an unknown type |
| Stage 3A with a volume | accepted | refused, only because of the volume | refused as an unknown type |
| B-1: empty, failed, partial, EC2 only, all types | accepted | **accepted** | **accepted** |

Another manifest was already refused (`result_job_mismatch`).

**Correction.** A 0.4 profile names the one configuration it was reviewed for: adapter ID, adapter version, manifest digest and registry digest (`trusted_configuration`). The host requires the job and the registry in use to be exactly that. A profile that names none is refused. The check runs before any resource is read, so it cannot depend on a resource type. No wire field was added.

**Changed negative-test expectation (one).** A Stage 3A result with a volume under the B-1 profile is now refused as `result_invalid` (`binding_inconsistent`), where it was `result_field_not_allowed`. It is still refused, but earlier.

**Same weakness at 0.3, not changed.** The WP4-A profile (adapter `0.1.0`) accepts an EC2-only Stage 2 result (adapter `0.2.0`). The GO covers the 0.4 boundary only, so correcting 0.3 needs its own owner decision. That decision followed, and the correction is integrated at `8182da0` ([record](trusted-configuration-hardening.md), [integration](aws-stage3b-s3-design.md#integration74)).

### <a id="ebs2"></a>EBS-2: Availability Zones across resources

**Before.** A volume in `us-east-1b` with an attachment to an observed instance in `us-east-1a` gave an edge and `complete` relationships. The host accepted both. Each resource passed its own regional check, and nothing compared the two.

**Semantics now.**

- **Contradiction.** An attachment, in any state, that names an instance observed in another zone. Both resources are of one account and region, so zone names are comparable.
- **Adapter.** No edge for that pair, and relationships are `partial` with `invalid_response`. Both projections stay as observed, so the contradiction is visible.
- **Host, independently.** It derives no such edge, so it refuses one in any result (`relationship_rejected`). It also refuses a `complete` claim over the contradiction (`result_invalid`), through a new optional 0.4 profile check, `relationships_consistent`. The check defaults to "no rule", and B-1 does not define one.
- **Kept.** Edges to other instances of the same volume, and the instance's own edges.
- **Dangling references.** An instance that was not acquired, or was refused, contradicts nothing. Its edge stays a reference and does not establish existence.
- **The entry's own zone.** Optional. Missing or null is no contradiction. Another or malformed value withholds the entry, as before.
- **Detached entries** in another zone are contradictory as well. They never had an edge.

**Limit.** If a resource bound leaves the contradictory instance out of the result, the adapter still withholds the edge and reports the gap, but the host cannot see the contradiction. This depends on truthful acquisition.

### <a id="ebs3"></a>EBS-3: contested attachments

**Before.** When a usable entry and an unusable entry named the same instance, the unusable one was withheld and the usable one kept its edge. Coverage was already `partial`, and the order did not matter. The conflict itself was settled silently in favour of the usable entry.

**Semantics now.**

- **Contested:** two or more *different* entries name the same valid `InstanceId`, whatever makes them differ: state, volume, zone, `DeleteOnTermination`, managed-resource members, or a member that is never projected.
- **Result:** no usable entry for that instance is kept and it gets no edge. One empty withheld entry stands for the usable ones, and each unusable entry keeps its own marker. Relationships are `partial` with `invalid_response`.
- **Legitimate duplicate:** only entries equal in every member. They count once and stay `complete`.
- **Deliberately strict:** a null member and an absent one differ, as do two attach times or a `detached` and an `attached` entry. AWS documents neither an order nor a history for this list, so nothing says which entry is current.
- **No contest:** an entry without a valid instance ID contests nothing. Other instances of the volume keep their edges.
- **Privacy:** markers hold at most a documented `State`.

**Limit.** A contest is found within one volume item. The host sees the markers but not which instance they stand for.

### Tests, mutations and outputs

- **Tests:** 20 new, 82 in total: 4 for EBS-1 (each result kind in both directions, with every profile, registry and manifest combination), 11 for EBS-2 and 5 for EBS-3, including every order of the entries.
- **Mutations:** 64 of 64 detected, and the unmutated control passed. 38 repeat [§10](#mutation) (two adapted to the changed lines), and 26 are new: 10 for EBS-1, 11 for EBS-2 and 5 for EBS-3.
- **Stage 3A outputs:** the 62 earlier tests produce 410 distinct inputs. 290 outputs are byte-identical to `8bad2b6`. The other 120 are one contested EBS-3 case in its 120 orders: the contested edge is gone and its entry is withheld. Status, coverage and gaps are equal.

### Preservation

Computed on the corrected tree and identical to `240f3a2`: AWS 0.2 (119 and 34), WP4-A (138), Stage 2 (45), B-1 (45), every earlier vector, registry and manifest, contracts, engine, collector, API, migrations 0001–0014 (none added), `.github`, product kit and prototype. The collector listing (147) and the six replay digests are also unchanged. Candidate tag `7796c08` and its manifest are unchanged, and CA-DEC-006 stays Proposed. The two Stage 3A pins and both activation guard sets are unchanged, and `coverage_verified` stays false.

### <a id="hardening-regression"></a>Local regression after the hardening

Run at commit `8273490` in a clean worktree, **strictly one suite at a time**, on AC power, with the product kit first and `demo` last. The whole sequence was run twice because the first one had two failures. **The second sequence had no failure.**

| Suite | Discovered | Passed | Failed | Skipped | First sequence |
|---|---|---|---|---|---|
| app | 923 | 880 | 0 | 43 | same |
| contracts | 326 | 326 | 0 | 0 | same |
| collector | 233 | 233 | 0 | 0 | **231 passed, 2 failed** |
| product kit | 204 | 204 | 0 | 0 | same |
| engine | 154 | 154 | 0 | 0 | same |
| prototype | 96 | 95 | 0 | 1 | same |
| supply chain | 81 | 81 | 0 | 0 | same |
| api | 60 | 60 | 0 | 0 | same |
| browser | 54 | 53 | 0 | 1 | same |
| heldout | 37 | 35 | 0 | 2 | same |
| eval | 19 | 19 | 0 | 0 | same |
| **Total** | **2187** | **2140** | **0** | **47** | 2138 passed, 2 failed, 47 skipped |

verify-fixtures, the three document validators, offline bundles, advisory fixtures, the supply-chain check and demo exited 0 in both. The 47 skipped tests need POSIX, Linux isolation, privileges or the database driver tree. They are not counted as passes.

**First sequence: two collector failures.**

- `test_configmap_session.Positive.test_profile_4_mixed_consumption_through_the_pipeline`
- `test_window_scope.NarrowedSession.test_a_clean_session_narrows_keeps_everything_and_replays`

Both check real-time collection windows. In the second one, the verified interval began about 0.5 s after the requested start. Collector, contracts, engine and their tests are byte-identical to `main`, and the two test modules import none of the changed files. Run alternately afterwards, both passed 8 of 8 times on `240f3a2` and 8 of 8 on `8273490`. In that first sequence the product kit took 834 s against 397 s in the second, and the collector 462 s against 297 s, so the machine was slower. Load is a possible cause. **It was not reproduced, so no cause is claimed**, and the collector was not modified.

**Standby.** Sleep was already set to "never" on this machine, but the display turns off after 60 s and Modern Standby follows. A process-scoped request kept the display on during the runs. No power setting was changed, and the request ended with the process. The power log shows no standby during either sequence, and the browser suite passed in both (391 s and 445 s). This fits the earlier correlation in [§12](#regression), but still does not prove standby as the cause of the earlier failures.

### Remaining gates

[§13](#limitations) still applies in full. No residual risk is accepted and no specialist review gate is closed. The final head, tree and CI run IDs are recorded in the pull-request conversation, because a commit cannot record its own SHA.
