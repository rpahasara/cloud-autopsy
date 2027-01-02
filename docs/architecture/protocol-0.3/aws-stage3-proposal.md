# AWS Stage 3: proposed receiving plan (EBS volumes, S3 buckets, Lambda functions)

**Status (2026-12-31, owner decision): split into three separately authorized increments.**

| Increment | Type | State |
|---|---|---|
| **Stage 3A** | EBS volumes ([§2](#ebs)) | Integrated on `main` at `c483cd9`, synthetic only, not activated ([record](aws-stage3a-ebs-implementation.md)) |
| **Stage 3B** | S3 buckets ([§3](#s3)) | **Design integrated at `bd21978`** ([design](aws-stage3b-s3-design.md)). Protocol 0.4 cannot carry it. Increment 3B-1 (protocol 0.5) is integrated at `c6ce559`, synthetic only ([record](protocol-0.5-implementation.md)); its lifecycle hardening is integrated at `ebdc29a` ([record](protocol-0.5-lifecycle-hardening.md)). Increment 3B-2 (S3 adapter) is in a draft pull request, synthetic only, not integrated ([record](aws-stage3b2-s3-implementation.md)) |
| **Stage 3C** | Lambda functions ([§4](#lambda)) | **Not authorized, not started.** Needs its own GO and the sensitive-response security review |

For EBS, the implementation record governs wherever it differs from this plan ([§5b](#reconciliation3a)). The text below is kept as the proposal that was reviewed.

**Original status: PROPOSED, NOT STARTED, NOT AUTHORIZED FOR IMPLEMENTATION.** Prepared under the owner's "CA-MS-06 — AWS Stage 2 Final Security and Integration Readiness GO" (2026-12-18), section 12. It needs its own GO. It builds on the [Stage 2 implementation](aws-stage2-implementation.md) and the [B-1 proposal](relationship-identity-proposal.md). Provider facts come from the official AWS references listed in [§6](#sources), read 2026-12-18. Where those references are silent, this plan says so and records an assumption to verify. No identity or scope assumption from Stage 2 is carried over silently.

## <a id="common"></a>1. Rules common to the three types

- **Execution.** Synthetic, fixture-driven, in-process, `restricted-1`. It would use a new pinned registry and manifest (adapter version `0.3.0`) and a separate trusted profile, as Stage 2 did. Existing documents and pins stay unchanged.
- **Data that is never read.** No object contents, object keys, Lambda environment variables, function code or code locations, secrets, bucket policies or ACLs. No `Get*` call that returns any of them is authorized.
- **Coverage.**
  - Health is `unsupported` unless a reviewed provider health signal exists ([§2](#ebs) EBS is the only candidate).
  - Changes are CloudTrail `requested` only, at most `partial`.
  - Relationships are complete only relative to the supported subset, with the B-2 `relationships_observed` predicate where membership can be incomplete.
- **Scope.** Each type states its scope model explicitly ([S3 differs](#s3)), and the trusted profile checks it against the binding.

## <a id="ebs"></a>2. EBS volumes (`aws.ec2.volume`)

| Aspect | Proposal |
|---|---|
| Native and canonical identity | `VolumeId`; CAR `car:aws:<partition>:<account>/<region>:aws.ec2.volume:<VolumeId>`. The format of `VolumeId` is **not stated** in the reference, so a `vol-` pattern is an assumption to verify. `volumeArn` is returned and could be projected only as a scope assertion. |
| Scope | Regional API; each volume is located in one Availability Zone (`availabilityZone`). The zone must be in the job's region. The `ownerId` must equal the bound account. |
| Read-only permissions | `ec2:DescribeVolumes` (`NextToken`/`MaxResults`; range not stated), `ec2:DescribeVolumeStatus` (health candidate) |
| Allowlisted metadata | `VolumeId`, `VolumeType` (`standard`, `io1`, `io2`, `gp2`, `sc1`, `st1`, `gp3`, `gp3a`, `io2a`), `Size`, `Iops`, `Throughput`, `State` (`creating`, `available`, `in-use`, `deleting`, `deleted`, `error`), `AvailabilityZone`, `Encrypted` (Boolean), `MultiAttachEnabled`, and per attachment `InstanceId`, `State` (`attaching`, `attached`, `detaching`, `detached`, `busy`), `DeleteOnTermination` |
| Forbidden | `KmsKeyId`, `SnapshotId`, `SourceVolumeId`, `OutpostArn`, `Operator`, tags, attachment `Device` and `AssociatedResource` (AWS-managed attachments have no `instanceId`; such attachments are withheld) |
| Inventory | `full_scan` listing |
| Health | **Candidate, needs separate review:** `DescribeVolumeStatus` reports `ok`, `impaired`, `warning` or `insufficient-data`. The reference states that status does not reflect volume state, so `error` volumes are not indicated. Until reviewed: `unsupported`. If adopted: `insufficient-data` is not a reading, and complete health needs a reading for every volume (`health_observed`). |
| Relationships | `attached_to` the instance: an EC2 instance ID, representable today. Complete only when every attachment is projected. An AWS-managed attachment without an `instanceId` makes the unit partial (B-2 predicate). |
| Changes (CloudTrail `ec2.amazonaws.com`) | `CreateVolume` added; `DeleteVolume` deleted; `AttachVolume`, `DetachVolume`, `ModifyVolume` modified; all `requested`. To verify: the `ResourceName` form for volume events (ID or ARN). |
| Identity and lifecycle limits | ID reuse after deletion is not stated; assume no reuse and record it. `deleted` may still appear in listings, which is metadata, never a completed transition. Multi-attach volumes list several instances. |

## <a id="s3"></a>3. S3 buckets (`aws.s3.bucket`): different scope model

| Aspect | Proposal |
|---|---|
| Native and canonical identity | The bucket **name** is unique across all accounts and regions **within a partition** (general-purpose buckets). It is **not immutable across time**: a deleted name "might not become available immediately" and may be reused by **another account**. `CreationDate` "can change" (for example on policy edits), so it cannot tell incarnations apart. The general-purpose ARN `arn:<partition>:s3:::<name>` carries no region or account, and that form is not stated on the fetched pages (to verify). `BucketArn` is returned for directory buckets only. Proposed CAR: `car:aws:<partition>:<account>:aws.s3.bucket:<name>`, scoped by partition and owning account. This needs the B-1 global-type scope decision. |
| Scope | **Account-wide listing, not regional.** `ListBuckets` returns the buckets owned by the caller. Use only paginated requests with `bucket-region` equal to the job's region, so that `BucketRegion` is returned and the region scope holds; requests at a different regional endpoint are not supported. Bucket ownership comes from the credentials (the binding account). The response's `Owner` (`DisplayName`, canonical `ID`) is never projected. |
| Read-only permissions | `s3:ListAllMyBuckets` only. Not authorized: `s3:GetObject`, `s3:ListBucket` (object keys), `s3:GetBucketPolicy`, `s3:GetBucketAcl`, `GetBucketLocation` (no longer a best practice) and `HeadBucket` (it returns a location even when unauthorized). |
| Allowlisted metadata | `Name`, `BucketRegion`, and `CreationDate` (inventory metadata only, never identity or ordering evidence) |
| Forbidden | object keys, contents, metadata and versions; owner display names and canonical IDs; policies, ACLs, CORS, website, logging, replication and notification configurations; tags. Encryption, versioning and public-access settings are deferred, with no reads. |
| Inventory | `full_scan` per region, using the `ContinuationToken`/`max-buckets` pagination. Directory buckets are not supported by `ListBuckets` and are excluded, with no completeness claim. |
| Health | `unsupported` |
| Relationships | None in the supported subset. Bucket → KMS key and bucket → notification target need B-1 and are out of scope. |
| Changes | `CreateBucket` added; `DeleteBucket` deleted; `requested` only. Bucket-level calls are management events in CloudTrail event history (90 days). Object-level calls are data events, which event history does not record, so **object changes are never claimed** and changes coverage stays `partial`. To verify: whether bucket-configuration events (`PutBucketPolicy`, …) should map to `modified`, given that their request parameters are sensitive. |
| Identity and lifecycle limits | A name match never proves the same bucket after a deletion (reuse by another account). Events bind only to a bucket that is listed in scope during the job's window, and even then only as a requested change. |

## <a id="lambda"></a>4. Lambda functions (`aws.lambda.function`)

| Aspect | Proposal |
|---|---|
| Native and canonical identity | Unqualified `FunctionArn` (pattern stated in the reference). **No immutable identifier** besides the name and ARN; `RevisionId` is a revision, not an identity. Whether a recreated function of the same name gets the same ARN is **not stated**; assume it does, so the ARN is a **reusable alias**. Results must not bind events across incarnations, and the limitation is recorded as for RDS names (D-S2-2 style). |
| Scope | Regional. The ARN's partition, region and account must equal the binding's. |
| Read-only permissions | `lambda:ListFunctions` (`Marker`/`NextMarker`, at most 50 items per response). **Sensitivity caveat:** the documented response schema includes `Environment.Variables`, so environment variables may transit the adapter even though they are never projected. This needs a security review before admission. `GetFunction` (code location) and `GetFunctionConfiguration` are not authorized. |
| Allowlisted metadata | `FunctionArn`, `Runtime` (allowlist of the reference's values; deprecated runtimes are listed there), `PackageType` (`Zip`, `Image`), `Architectures`, `MemorySize`, `Timeout`, `EphemeralStorage.Size`, `Version`, `VpcConfig` (`VpcId`, `SubnetIds` ≤16, `SecurityGroupIds` ≤5) |
| Forbidden | `Environment` (all of it, including errors), `KMSKeyArn`, `Role`, `Layers`, `Handler`, `Description`, `ImageConfigResponse` (command, entry point, working directory), `FileSystemConfigs`, `CodeSha256`, `CodeSize`, `SigningJobArn`, `SigningProfileVersionArn`, `DeadLetterConfig`, `LoggingConfig`, `TracingConfig`, `MasterArn`, `DurableConfig`, tags, any code location |
| Inventory | `full_scan`. `ListFunctions` returns only a subset of fields; `State` and `LastUpdateStatus` are available only from `GetFunction`, which is not authorized. |
| Health | `unsupported`. `State` is lifecycle metadata, not availability, and is unavailable without `GetFunction`. |
| Relationships | `in_vpc`, `in_subnet`, `uses_security_group`: plain EC2 IDs, representable today. Function → role, KMS key, layer or event source needs B-1 and is out of scope or forbidden. |
| Changes (CloudTrail `lambda.amazonaws.com`) | Create, delete, update-configuration and update-code calls, `requested` only. To verify: CloudTrail event names for Lambda (versioned API names) and their `ResourceName` form. |
| Identity and lifecycle limits | Incarnation ambiguity as above. Published versions and aliases are out of scope. Lambda@Edge replicas (`MasterRegion`) are out of scope. |

## <a id="b1"></a>5. B-1 assessment and sequencing

- **Stage 3's necessary relationships are representable today.** Volume → instance and function → VPC, subnet and security group all target plain EC2 IDs. S3 has no supported relationships.
- **B-1 blocks only relationships already excluded:** function → role, KMS key or layer; bucket → notification target or KMS key.
- **B-1 does bear on identity.** S3 needs the global-type scope rule from the B-1 proposal before its CAR can be finalized.
- **Recommendation.** Stage 3 may precede the relationship-identity increment, subject to the S3 scope decision. **The relationship-identity increment should precede CA-MS-07 (Azure)**, where every resource ID contains `/`, and must precede CA-MS-08 dependency-graph completeness.

**Synthetic fixture and verification requirements** (per type, as Stage 2):

- **Listings:** success and empty; multi-page with each token style; repeated tokens.
- **Scope and identity:** scope mismatch, including a bucket in another region and a foreign owner; invalid identifiers.
- **Responses:** malformed bodies, duplicate keys, invalid Unicode and non-finite values; denial, throttling and retry exhaustion; runtime, resource and byte limits.
- **States:** unknown enumerations.
- **Identity and lifecycle:**
  - S3 name reuse across accounts and `CreationDate` changes;
  - Lambda recreation under the same ARN;
  - EBS AWS-managed attachments and multi-attach;
  - unresolved and contested CloudTrail references;
  - identical and conflicting deliveries.
- **Privacy:** canaries in every forbidden category, including environment variables, object keys, owner display names and policies, absent from result bytes, evidence, diagnostics, refusals, exceptions and logs.
- **Coverage and baselines:** independent coverage per unit; host refusal of tampered results; Stage 2, WP4-A and 0.2 baselines unchanged.

## <a id="reconciliation"></a>5a. Reconciliation with the relationship-identity increment (2026-12-19, documentation only)

The B-1 increment ([record](relationship-identity-implementation.md)) adds canonical relationship targets under `ca-adapter-protocol/0.4`. It does not authorize Stage 3. This plan is reconciled with it as follows:

- **EBS.**
  - **Identity and scope.** Identity stays `VolumeId` under account and region; the `vol-` pattern is still to be verified. The zone must be in the region and `ownerId` must equal the binding account.
  - **Multi-attach.** `attached_to` instance edges keep the legacy form (plain EC2 IDs). A volume with several attachments has one edge per instance.
  - **Completeness.** AWS-managed attachments without `instanceId` make relationships partial under the B-2 pattern. Completeness is conservative.
  - **Health.** `DescribeVolumeStatus` stays a separate review candidate, `unsupported` until reviewed.
- **S3.**
  - **Identity.** S3 follows the [global identity disposition](relationship-identity-implementation.md#global): identity scope is partition plus owning account, and the region is metadata or the acquisition filter, never identity.
  - **Acquisition and ownership.** Account-wide acquisition, filtered by `bucket-region`. Ownership comes from the credentials, never from response text.
  - **Incarnation.** Name reuse is not identity, and `CreationDate` is not an incarnation, so a bucket is a name-based type with a host-assigned generation.
  - **Change binding.** No change is bound by a current name match.
  - **References.** Canonical relationship targets to buckets are refused until a generation rule for references is reviewed.
  - **Gate.** The owner's global-scope decision is a prerequisite.
- **Lambda.**
  - **Identity.** The unqualified ARN is a reusable alias and never establishes continuity; incarnation ambiguity is handled as for RDS names. CloudTrail event names are versioned API names, still to be verified.
  - **Sensitive responses.** `ListFunctions` returns `Environment.Variables`. Whether metadata can be collected without exposing them cannot be shown on the documented API, because dropping fields from the output does not prove they were never read.
  - **Gate.** Lambda sensitive-response admission remains a security review gate, before any Lambda acquisition.
- **Sequencing.**
  - Stage 3 can use the 0.4 target form for any ARN-valued association it is later authorized to add. None is proposed.
  - The relationship-identity increment, once integrated, removes the B-1 precondition for CA-MS-07, subject to the Azure canonical-case review.

## <a id="reconciliation3a"></a>5b. Reconciliation with the EBS provider review (2026-12-31)

| This plan said | Stage 3A does | Why |
|---|---|---|
| Adapter version `0.3.0` | `0.4.0` under protocol 0.4 | `0.3.0` is the B-1 adapter |
| `ownerId` must equal the bound account | At least one of `OwnerId` and `VolumeArn`, each checked | Both are optional in the reference; the impact is recorded |
| The zone must be in the region | Standard zones only; Multi-AZ, Local and Wavelength Zone volumes excluded, coverage partial | Different zone models |
| Plain `DescribeVolumes` listing | Always with `IncludeManagedResources=true` | AWS-managed volumes can be hidden without any sign |
| `DescribeVolumeStatus` as a health candidate | Not added; health `unsupported` | Owner decision |
| Five CloudTrail calls mapped as `requested` | All five deferred; changes `unsupported` | The references do not state the resource references of these events |

**S3 (2027-01-01).** The [Stage 3B design](aws-stage3b-s3-design.md) governs wherever it differs from [§3](#s3) and [§5a](#reconciliation). The differences are [listed there](aws-stage3b-s3-design.md#reconciliation).

**Lesson for 3B and 3C.** Check each listing for documented conditions under which it leaves resources out, before any completeness claim.

## <a id="sources"></a>6. Sources (official AWS references, read 2026-12-18)

- EBS: [API_Volume](https://docs.aws.amazon.com/AWSEC2/latest/APIReference/API_Volume.html), [API_DescribeVolumes](https://docs.aws.amazon.com/AWSEC2/latest/APIReference/API_DescribeVolumes.html), [API_VolumeAttachment](https://docs.aws.amazon.com/AWSEC2/latest/APIReference/API_VolumeAttachment.html), [API_DescribeVolumeStatus](https://docs.aws.amazon.com/AWSEC2/latest/APIReference/API_DescribeVolumeStatus.html)
- S3: [API_ListBuckets](https://docs.aws.amazon.com/AmazonS3/latest/API/API_ListBuckets.html), [API_Bucket](https://docs.aws.amazon.com/AmazonS3/latest/API/API_Bucket.html), [API_GetBucketLocation](https://docs.aws.amazon.com/AmazonS3/latest/API/API_GetBucketLocation.html), [bucket naming rules](https://docs.aws.amazon.com/AmazonS3/latest/userguide/bucketnamingrules.html), [CloudTrail logging for S3](https://docs.aws.amazon.com/AmazonS3/latest/userguide/cloudtrail-logging-s3-info.html)
- Lambda: [API_FunctionConfiguration](https://docs.aws.amazon.com/lambda/latest/api/API_FunctionConfiguration.html), [API_ListFunctions](https://docs.aws.amazon.com/lambda/latest/api/API_ListFunctions.html), [API_VpcConfigResponse](https://docs.aws.amazon.com/lambda/latest/api/API_VpcConfigResponse.html)
- CloudTrail: [API_LookupEvents](https://docs.aws.amazon.com/awscloudtrail/latest/APIReference/API_LookupEvents.html): management and Insights events only, 90 days, two requests per second per account and region.

**Assumptions to verify before any Stage 3 GO:**

- the `VolumeId` pattern and the absence of ID reuse;
- the general-purpose S3 ARN form;
- Lambda ARN reuse on recreation;
- the CloudTrail `ResourceName` forms for all three services and the Lambda event names;
- whether `ListFunctions` populates environment variables.
