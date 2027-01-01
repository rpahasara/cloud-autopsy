# AWS Stage 3B (S3 general purpose buckets): synthetic design, with the PR #74 integration record

**Status: PROPOSED DESIGN FOR REVIEW. NOT IMPLEMENTED, NOT AUTHORIZED FOR IMPLEMENTATION.**

- **Authority.** The owner's "GO — PR #74 controlled integration and AWS Stage 3B design" (2027-01-01). Phase A authorized the integration of PR #74 ([§1](#integration74)). Phase B authorized this design only.
- **Scope.** Documentation only. No code, protocol, registry, manifest, vector, migration, dependency or workflow is changed, and no AWS call was made.
- **No acceptance.** Nothing here is a security, privacy, provider or architecture acceptance. No residual risk is accepted, and every specialist review stays open.

**Result in short** (an independent review of this design against the code was carried out before publication; its findings are included)

1. **Protocol 0.4 cannot carry an S3 bucket under the owner's identity decisions.** It puts the region into the identity and takes the generation from the adapter ([§4](#assessment)). Stage 3B is **blocked** until the owner decides how to close that gap.
2. **Proposed way:** a narrow, exact `ca-adapter-protocol/0.5` with a registry contract `0.3`, and then a separate S3-only adapter on top ([§5](#protocol), [§7](#configuration)).
3. **Each acquisition attempt gives its own generation,** also when one job is tried again. The design never says that a bucket seen today is the bucket seen yesterday ([§6](#identity)).
4. **No documented response field is stated to hold the AWS account ID.** A wrong credential could not be noticed from the response. Ownership therefore needs a trusted record at the host, whose account comes from the credential session itself ([§8](#ownership)).

Contents: [1 PR #74 integration](#integration74) · [2 Scope](#scope) · [3 Provider evidence](#evidence) · [4 Protocol 0.4 assessment](#assessment) · [5 Protocol increment](#protocol) · [6 Identity and generation](#identity) · [7 Exact configuration](#configuration) · [8 Ownership and isolation](#ownership) · [9 Acquisition](#acquisition) · [10 Completeness](#completeness) · [11 Privacy](#privacy) · [12 Threats](#threats) · [13 Tests](#tests) · [14 Implementation scope](#implementation) · [15 Blockers and decisions](#decisions) · [16 Reconciliation](#reconciliation)

## <a id="integration74"></a>1. PR #74 integration record (0.3 exact trusted configuration)

| Item | Value |
|---|---|
| Reviewed head | `3f117a47c3e8ff614995a52b4590554ca1546bdf` (2 ahead, 0 behind; 11 files; draft; auto-merge off) |
| Reviewed tree = merged tree | `6bfdfc30cf72402c0343f9b3a308c4352ada2aab` |
| Merge commit, resulting `main` | `8182da0c349d273adbe9372bb8f2a72ed425d493`, 2027-01-01T12:51:40Z |
| Parents | `c483cd90b8214c5ad00d4727a46fa7fb7fb4bd5c` (main), then the reviewed head |
| Commands | `gh pr ready 74`, then `gh pr merge 74 --merge --match-head-commit 3f117a47c3e8ff614995a52b4590554ca1546bdf` |
| Not used | squash, rebase, force-push, check bypass, tag, branch deletion |
| References | Every remote branch and tag is unchanged except `main`. The head branch and candidate `7796c08` are kept |

| CI run | Event, commit | Executed | Skipped (not passes) |
|---|---|---|---|
| 53109661141 | pull request, `3f117a4` | 10/10 jobs successful | 66 path-gated steps |
| 53109662176 | manual dispatch, `3f117a4` | **9/10 jobs successful, `product-kit-isolated` failed** | 1 step |
| 53111064753 | manual dispatch, `3f117a4`, a new dispatch | 10/10 jobs successful | 0 steps |
| 53141040522 | push, `8182da0` | 3/3 executed jobs successful | 7 jobs that do not run on push: the four collector kind jobs, `k8s-adapter-kind`, `incident-eval-smoke`, `product-kit-isolated` |

**The failed run stays a failure.** In replicate `EX-R1a-r2`, the pinned workload image was not in the node's `crictl` listing, just after containerd had reported it. Replicates r1 and r3 completed. The kit stopped and pulled nothing, as designed. **The cause is not established**, and the later successful run does not explain it. It is tracked as a CI reliability investigation in [issue 75](https://github.com/rpahasara/cloud-autopsy/issues/75). Image verification, digest pinning, isolation and failure handling are unchanged and must not be weakened by a correction.

## <a id="scope"></a>2. Scope of the proposed increment

| In scope | Not in scope |
|---|---|
| Inventory of general purpose buckets in one account and one region | Directory, table and vector buckets, S3 on Outposts, access points |
| One operation: paginated, region-filtered `ListBuckets` | Every other S3, S3 Control or STS call by the adapter |
| `Name` and `BucketRegion` | Object listing or contents, policies, ACLs, encryption, versioning, tags, configuration |
| Synthetic fixtures, in-process, `restricted-1` | Live AWS access, runtime, worker, scheduler or agent activation, persistence |
| Explicit `unsupported` for health and relationships | Health, relationship and change mappings |

Changes cannot even be requested: no event source is declared, and the existing job rules refuse such a job.

## <a id="evidence"></a>3. Provider evidence (official AWS documentation, read 2027-01-01)

### Stated

| Topic | What AWS states | Consequence |
|---|---|---|
| [ListBuckets](https://docs.aws.amazon.com/AmazonS3/latest/API/API_ListBuckets.html) | Returns the buckets owned by the authenticated sender. Not supported for directory buckets | Ownership follows the credentials; general purpose buckets only |
| Same | `bucket-region` limits the response to one region. Requests to a regional endpoint of another region are not supported | The endpoint region and the filter must both be the bound region |
| Same | `max-buckets` is 1 to 10,000. A token is returned while more buckets can be listed. Without a token, the listing is finished. The token is opaque, at most 1,024 characters | Read until no token is left |
| Same, [listing buckets](https://docs.aws.amazon.com/AmazonS3/latest/userguide/list-buckets.html) | Unpaginated requests are rejected for accounts with a quota above 10,000. Paginated use is strongly recommended | Every request sends `max-buckets` |
| [Bucket](https://docs.aws.amazon.com/AmazonS3/latest/API/API_Bucket.html) | `Name`, `BucketRegion`, `BucketArn` and `CreationDate` are all optional. `BucketArn` is for directory buckets only. `CreationDate` can change, for example after a policy edit | Missing fields must be handled. `CreationDate` proves nothing about incarnation |
| [Naming rules](https://docs.aws.amazon.com/AmazonS3/latest/userguide/bucketnamingrules.html) | 3 to 63 characters from `a-z`, `0-9`, `.` and `-`, with reserved prefixes and suffixes. A name is unique within a partition. Before March 2018, US East (N. Virginia) allowed up to 255 characters, upper case and underscores | [§9](#acquisition) name rules |
| Same, [deleting a bucket](https://docs.aws.amazon.com/AmazonS3/latest/userguide/delete-bucket.html) | After deletion, another account in the partition can create a bucket with the same name | A name never establishes continuity |
| [Namespaces](https://docs.aws.amazon.com/AmazonS3/latest/userguide/gpbucketnamespaces.html) | **New since the earlier plan:** names ending in `-<account>-<region>-an` are reserved for that account. No other account can re-create them | Not a proof of continuity either: the same account can still delete and re-create |
| [Restrictions](https://docs.aws.amazon.com/AmazonS3/latest/userguide/BucketRestrictions.html) | The creating account owns the bucket. Ownership cannot be transferred. Name and region cannot be changed. The default quota is 10,000 | One owner and one region per incarnation |
| [Consistency](https://docs.aws.amazon.com/AmazonS3/latest/userguide/Welcome.html) | Bucket configuration is eventually consistent. A deleted bucket may still appear in a listing | A listed bucket may no longer exist |
| [Service authorization](https://docs.aws.amazon.com/service-authorization/latest/reference/list_s3.html) | `s3:ListAllMyBuckets` names no resource type, so it covers the whole account. Condition keys include `s3:ResourceAccount`. The bucket ARN is `arn:${Partition}:s3:::${BucketName}` | The permission cannot be limited to a region or to buckets. The ARN names neither account nor region |
| [Errors](https://docs.aws.amazon.com/AmazonS3/latest/API/API_Error.html) | `AccessDenied` 403, `ExpiredToken` and `InvalidToken` 400 (both about credentials), `SlowDown` and `ServiceUnavailable` 503, `PermanentRedirect` 301, `TemporaryRedirect` 307 | [§9](#acquisition) error table |
| [Table buckets](https://docs.aws.amazon.com/AmazonS3/latest/userguide/s3-tables-buckets.html), [vector buckets](https://docs.aws.amazon.com/AmazonS3/latest/userguide/s3-vectors-buckets.html), [Outposts](https://docs.aws.amazon.com/AmazonS3/latest/userguide/S3OutpostsWorkingBuckets.html) | Table and vector buckets have their own ARN services. Outposts has its own endpoint and listing call | Separate types, never inferred from this listing |
| [CloudTrail for S3](https://docs.aws.amazon.com/AmazonS3/latest/userguide/cloudtrail-logging-s3-info.html) | Bucket-level calls are logged. How an event names the bucket is not stated there | Change mappings stay unsupported |

### Not stated, and therefore assumed or refused

Each must be verified against real responses before any live use.

| ID | Assumption or gap | Handling |
|---|---|---|
| A-1 | No documented response field is stated to hold the AWS account ID. `Owner.ID` is only called the ID of the owner | `Owner` never establishes ownership. See [§8](#ownership) |
| A-2 | With the filter, every item carries `BucketRegion` in region-code form, in US East (N. Virginia) as well | A missing or different value withholds the item |
| A-3 | The filter returns every bucket of the region. No condition that hides an owned bucket was found on the pages read | Not proof that none exists. `complete` means "as returned" |
| A-4 | Order, snapshot behaviour across pages and the delay before a new bucket is listed | Order is never used. A name that appears twice makes the listing partial |
| A-5 | Token character set, lifetime, and whether it is tied to the request parameters | Parameters never change during a listing. No restart is attempted |
| A-6 | Short or empty pages that carry a token. The AWS examples show tokens on short pages | Only a missing token ends the listing |
| A-7 | The shape of an empty listing after decoding | A missing `Buckets` member is refused, never read as empty |
| A-8 | Which error a request to the wrong endpoint gives | Redirects are never followed; any such error ends the listing |
| A-9 | Whether old names (upper case, underscores, more than 63 characters) still exist, and whether old buckets carry names that are reserved today | Such buckets are withheld and the listing is partial. A page full of very long names can exceed the page byte limit, which ends the listing |
| A-10 | Only directory buckets are explicitly excluded from `ListBuckets`. For table, vector and Outposts buckets the separate API is stated, the exclusion is not | Reserved suffixes and a `BucketArn` withhold the item |
| A-11 | Regional endpoints for the China and European Sovereign Cloud partitions were not found on the pages read | Partition `aws` only |
| A-12 | Member names are SDK-shaped (`Buckets`, `Name`). On the wire S3 answers in XML | Synthetic fixtures are JSON, as for EBS (E-8). A live XML parser needs its own security review |

## <a id="assessment"></a>4. Can protocol 0.4 support this resource?

**No.** A read-only probe ran the existing code at `8182da0` with synthetic values. Nothing was changed.

| Owner decision | What 0.4 with registry 0.2 does | Result |
|---|---|---|
| The region is never part of the identity | The host forms the identity from the full binding scope: `car:aws:aws:000000000000/us-east-1:aws.s3.bucket:ca-synthetic-a`. Under a binding for `us-west-2`, the same name gives another identity | **Conflict** |
| The generation is host-assigned | `Registry.extract` reads it from the adapter's object. The value `adapter-chosen` was accepted as the generation, and repeating it merges the records of two jobs | **Conflict** |
| Global scope only by an explicit trusted rule | Neither the registry nor the profile has a field or method for it | **Missing** |

**Ways around it inside 0.4, all rejected**

| Option | Why not |
|---|---|
| Declare the bucket `immutable`, without a generation | Identity would rest on the name alone, across incarnations |
| Use `CreationDate` as the generation, as the CA-MS-03 synthetic registry does | Forbidden by the owner decision, and the date can change |
| A constant generation such as `unknown` | Merges all incarnations under one key |
| Let the adapter echo a host value | The adapter still supplies it |
| Bind the job to the account only | Gives the right identity, but no trusted field is left for the region. The job scope, the adapter and the credential contract all rely on account and region, and a one-region listing would read as account-wide |
| Add optional hooks to 0.4 | Small, but 0.4 would start to accept identities it refuses today. B-1 set the precedent that this needs a new exact version, and this GO forbids changing existing protocol behaviour |

**Everything else fits.** A manifest with the S3 operation, an empty event source list and the four capabilities decodes under the existing rules, and an inventory job is authorized.

## <a id="protocol"></a>5. Proposed protocol increment: `ca-adapter-protocol/0.5` (needs its own GO)

0.5 is 0.4 with the five changes below. Manifest, job and result keep their fields. Versions 0.1 to 0.4 keep accepting and refusing exactly what they do today.

1. **Registry contract `ca-resource-registry/0.3`.** `identity` gains `scope`, and `generation` may be host-assigned:
   - `"scope": "binding"`: the present rule, for every existing kind of type;
   - `"scope": "owner"`: allowed only for a name-based type without sub-scope and with `"generation": {"source": "host", "rule": "acquisition-scoped/0.1"}`.
   - The two go together: owner scope without a host generation, or a host generation without owner scope, is refused.
   - An owner-scoped type declares no relationship, and no relationship may target it. This keeps canonical and legacy targets to buckets impossible at the registry level.
   - **A separate module and class** (`core/registry_v3.py`), not a third version in the existing loader. That loader is shared by every host, and its `Registry` object does not record its version, so an added version would be accepted everywhere. The new object refuses `entry`, `extract`, `normalize` and `sanitize` with a typed registry error; only the 0.5 host obtains the usable view. Every manifest decoder needs `entry` before it accepts a manifest, so hosts 0.1 to 0.4 cannot decode a manifest against it. A 0.5 host refuses older registries.
2. **Trusted profile rule.** `host_identity(type_key)` returns `None` by default. For one named type it returns an exact tuple: the number of leading binding segments that form the owning scope, and the generation rule. For `aws.s3.bucket` it is `(1, "acquisition-scoped/0.1")`.
   - Registry and profile must agree for every type of the job. One without the other, a malformed value, zero segments or all segments is refused before any resource is read.
   - Nothing in a result can select or influence the rule.
3. **Host-formed identity.** The host takes the leading segments from the trusted binding, computes the generation and builds the identity. A native object that carries a generation is refused as a field outside the allowlist.
4. **Trusted acquisition record.** Validation of adapter output needs a host-side record of the credentials used ([§8](#ownership)). It is an argument of the host call, never part of a result.
5. **Platform-made failures.** Today the platform validates its own failed result through the same function. When no credentials were issued there is no record, so 0.5 gets a separate host-only call that takes the job and a fixed reason and builds the failed result itself. It accepts no adapter bytes and can return only `failed`, without resources, coverage or other evidence.

**Implementation shape.** The shared 0.3 internals gain one parameter for forming a resource identity, whose default is today's `registry.extract`. This follows the way B-1 added `relationships`. `identity.py` needs no change: the CAR grammar already allows an account-only scope.

**Exact dispatch.** 0.5 is selected only by its exact version string. There is no upgrade, downgrade or fallback. A 0.4 document is refused by 0.5, and the reverse.

## <a id="identity"></a>6. Identity and generation

| Concept | Value for a bucket | Source |
|---|---|---|
| Identity scope | Partition and owning account | Trusted binding |
| Native identifier | Bucket name | Listing, checked by adapter and host |
| Generation | One value per acquisition attempt | Host |
| Acquisition scope | Account and region | Trusted binding, recorded in the job |
| Location | `BucketRegion`, metadata only | Listing, must equal the bound region |

Identifier: `car:aws:<partition>:<account>:aws.s3.bucket:<name>`. The bucket ARN is neither built nor projected.

### Generation rule `acquisition-scoped/0.1`

```
digest     = canonical digest of {"algorithm": "ca-host-generation-sha256/0.1",
                                  "tenant_id", "binding_id", "job_id", "acquisition_id", "type"}
generation = "a1." + lower-case base32 of the 32 digest bytes, without padding   (55 characters)
```

`acquisition_id` is a new random UUID that the host issues with the credentials of **each attempt**. It is part of the acquisition record ([§8](#ownership)). The job ID alone is not enough: a retry keeps the job ID, so a bucket deleted and re-created between two attempts would keep its identity.

Illustration for the synthetic tenant `…0001`, binding `…0002`, job `…00a1` and acquisition `…00b1`: `a1.4ni7dtfmprxbhuoqhzcscrnnt3zt22qz2ipokvrropa7mjfwusda`. Acquisition `…00b2` of the same job gives a different value.

- **Replay is stable.** The same result with its own acquisition record gives the same identity. The record must therefore be kept with the result.
- **Two attempts or two jobs never share an identity,** even for the same name, region and `CreationDate`.
- **What a consumer may conclude** from two records with one CAR and two generations: the same name was listed in the same account twice. It may **not** conclude that it is the same bucket, and equally not that it was re-created.
- **No difference between acquisitions may be read as a change.** Every generation differs, so a naive comparison would report every bucket as deleted and added. Counts must come from one acquisition, never from adding several.
- **Not inputs:** `CreationDate`, region, ARN, response order, and anything else from the response.

**One accepted result per acquisition.** The rule holds only if one `acquisition_id` serves one listing. Validation is a pure function and cannot remember earlier calls, and today's identity storage would silently merge equal keys. Before persistence, the platform must therefore refuse a second, different result for an acquisition it has already accepted. This is a CA-MS-08 requirement.

**Alternatives**

| Rule | Decision |
|---|---|
| Keep a generation from first observation until the name disappears (the earlier [disposition](relationship-identity-implementation.md#global)) | Rejected. A bucket deleted and re-created between two listings would keep its generation, so the name would establish continuity. It also needs state |
| Trust account-reserved names (`-an`) as stable | Rejected. The same account can delete and re-create the bucket |
| A rule based on creation events | Possible later. It needs verified change evidence and a separate review |

**Cost.** Identity rows would grow with every scan. Persistence of this type is not authorized and needs a CA-MS-08 decision on retention.

## <a id="configuration"></a>7. Exact proposed configuration

| Item | Value |
|---|---|
| Protocol, registry contract | `ca-adapter-protocol/0.5`, `ca-resource-registry/0.3` |
| Adapter | `aws-s3`, version `0.1.0` |
| Registry | `core/vectors/ca-resource-registry-0.3-aws-s3.json`, `registry_id` `aws-s3-registry` |
| Registry digest | `ca-jcs-profile-sha256/0.1-provisional:52070392045b31b8ee4e080d8634e68bc5d0bf251b66dad73518f37e6aac1431` |
| Manifest | `core/vectors/aws-s3-adapter-manifest-0.5.json` |
| Manifest digest | `ca-jcs-profile-sha256/0.1-provisional:7803a67fb67ff214f2c1cf74b8ab3fd3986b0c24a79ee8b9ebe332c66db07fd4` |
| Trusted profile | `app/aws_profile_s3.py`; `trusted_configuration()` = adapter ID, adapter version, manifest digest, registry digest |
| Permission | `s3:ListAllMyBuckets`, and nothing else |

**Why a separate adapter, not version `0.5.0` of `aws-ec2`.** The eight B-1 types and EBS would otherwise have to move to a new protocol. An S3-only adapter leaves all their outputs alone, and its credentials hold one permission.

The digests are computed with the existing canonical digest over the documents below. They are proposals, to be pinned at implementation. The 0.2 view of the manifest gets its own pin then, as in earlier stages.

**Registry**

```json
{
  "contract_version": "ca-resource-registry/0.3",
  "registry_id": "aws-s3-registry",
  "types": [
    {
      "type": "aws.s3.bucket",
      "provider": "aws",
      "native_type": "AWS::S3::Bucket",
      "category": "storage",
      "identity": {
        "native_id": "Name",
        "kind": "name",
        "case": "sensitive",
        "sub_scope": null,
        "scope": "owner",
        "generation": {
          "source": "host",
          "rule": "acquisition-scoped/0.1"
        }
      },
      "native_schema": "aws:s3#Bucket",
      "normalized_attributes": [
        {
          "name": "bucket_region",
          "path": "BucketRegion",
          "type": "string"
        }
      ],
      "sensitive_fields": [
        {
          "path": "BucketArn",
          "handling": "drop"
        },
        {
          "path": "CreationDate",
          "handling": "drop"
        }
      ],
      "relationships": [],
      "capabilities": {
        "declared": [
          "inventory"
        ]
      },
      "acquisition": [
        "aws.s3_list_buckets"
      ]
    }
  ]
}
```

**Manifest**

```json
{
  "contract_version": "ca-adapter-protocol/0.5",
  "kind": "adapter-manifest",
  "adapter_id": "aws-s3",
  "adapter_version": "0.1.0",
  "provider": "aws",
  "partitions": [
    "aws"
  ],
  "registry": {
    "registry_id": "aws-s3-registry",
    "registry_digest": "ca-jcs-profile-sha256/0.1-provisional:52070392045b31b8ee4e080d8634e68bc5d0bf251b66dad73518f37e6aac1431"
  },
  "resource_types": [
    "aws.s3.bucket"
  ],
  "operations": [
    "aws.s3_list_buckets"
  ],
  "required_permissions": [
    "s3:ListAllMyBuckets"
  ],
  "event_sources": [],
  "limits": {
    "max_resources": 5000,
    "max_output_bytes": 1048576,
    "max_runtime_ms": 120000
  },
  "sensitive_fields": [
    "aws.s3.bucket#BucketArn",
    "aws.s3.bucket#CreationDate"
  ],
  "dependencies": [
    "python-stdlib"
  ],
  "acquisition_scopes": [
    "cluster"
  ],
  "operation_permissions": {
    "aws.s3_list_buckets": [
      "s3:ListAllMyBuckets"
    ]
  },
  "evidence_sources": [],
  "capabilities": {
    "aws.s3.bucket": {
      "changes": [],
      "health": [],
      "inventory": [
        "aws.s3_list_buckets"
      ],
      "relationships": []
    }
  }
}
```

**Trusted profile rules** (each checked by the host, whatever the adapter reports)

| Method | Rule |
|---|---|
| `for_binding` | Partition `aws`, a 12-digit account and a region; exactly two scope segments |
| `bound_scope`, `bound_partition`, `trusted_configuration` | Exact values, as at 0.3 and 0.4 |
| `host_identity` | `(1, "acquisition-scoped/0.1")` for `aws.s3.bucket`, otherwise `None` |
| `conforms` | Exactly `Name` and `BucketRegion`; an accepted name; the region equals the bound region; no contradiction by an account-reserved suffix |
| `admits_resource` | The type from `aws.s3_list_buckets` only, with both fields present |
| `derive` | No edge |
| `admits_change`, `admits_event`, `car_target_native` | Always false |

**Limits (provisional).** 1,000 buckets per page, 50 pages, 5,000 buckets per result, 1 MiB output, 120 seconds. An entry with a 63-character name needs about 175 bytes, so 5,000 entries need about 875 kB. A region with more buckets gives a partial result.

## <a id="ownership"></a>8. Ownership, partition, region and tenant isolation

**The gap.** For EBS, the host compares an owner field with the binding. For S3 there is nothing to compare ([A-1](#evidence)). If the credentials belonged to another account, its buckets would be recorded under the bound account, and no check of the response could notice.

**Trusted acquisition record.** A host-side record made by whoever issues the credentials, not by the adapter:

| Field | Source |
|---|---|
| `acquisition_id` | New for each attempt |
| `credential_reference` | The issued reference |
| `tenant_id`, `binding_id`, `job_id`, `adapter_id`, `adapter_version`, `manifest_digest`, `operations`, `provider`, `region` | The request the credentials were issued for |
| **`session_account`, `session_partition`** | **Observed from the issued session. Never copied from the binding, the job or the role configuration** |

- The two identifiers must be well formed. Every other field must equal the binding and the job. A missing record, a malformed identifier, a different value or a wrong type is refused as `binding_inconsistent`, before status or resources are read. This covers empty, partial and failed adapter results too.
- **Why the source matters.** The existing synthetic `CredentialReference` copies its account and region from the binding. Comparing that with the binding would always succeed and prove nothing, so it cannot serve as this record.
- **Validity.** The record is made when the reference is resolved for the attempt. An expired or revoked reference gives no record. The host has no clock here and does not repeat that check.
- **Limit, stated plainly.** In synthetic work the session account comes from a separate fixture value, so that a wrong account can be represented and refused. It does not show that real credentials belong to the account.

**Contradiction inside one listing (proposed, decision D-8).** `Owner.ID` is compared in memory between pages. If two pages name different owners, credentials were mixed and the whole listing is refused with `invalid_response`. The value is never projected, logged, counted or reported, and equal or missing values prove nothing. It can only refuse, like the name suffix check below.

**Mandatory before live use**

1. The credential broker reads the account and partition of the session it issued, for example with [GetCallerIdentity](https://docs.aws.amazon.com/STS/latest/APIReference/API_GetCallerIdentity.html), which returns the account and needs no permission. The broker makes that call, never the adapter.
2. One fixed session serves the whole listing. Credentials are not refreshed between pages.
3. The broker contract is extended by a reviewed change. Today it accepts only protocol 0.2 jobs and manifests, one pinned manifest, a fixed operation catalogue, and `ec2` and `cloudtrail` read actions. **It therefore refuses this adapter.** That refusal is correct and stays until then.
4. A least-privilege policy is reviewed, including whether `s3:ResourceAccount` can pin the account.

**Checks**

| Boundary | Adapter | Host |
|---|---|---|
| Partition | Job partition is `aws`; the request goes to the region's own endpoint | Binding, job, manifest, profile and acquisition record agree |
| Account | Different owners on two pages refuse the listing | Identity scope from the binding; `session_account` of the acquisition record |
| Region | `bucket-region`, endpoint and job scope are one value; each item must carry it | `BucketRegion` equals the bound region |
| Tenant | None: the adapter reports the job's identifiers | Tenant and binding of job, result, binding and acquisition record agree. The identity key starts with the tenant |
| Name suffix `-<account>-<region>-an` | If it names another account or region, the item is withheld | The same check again |

The suffix check can only refuse. A matching suffix is never evidence of ownership.

## <a id="acquisition"></a>9. Acquisition

Each request: `ListBuckets` with `bucket-region=<bound region>` and `max-buckets=1000`, plus the token after the first page. `prefix` is never sent, and no request goes to the global endpoint.

**Own caller.** The existing error tables are constants used inside the shared request loop, so the S3 adapter brings its own request function and leaves the shared one alone. Parameters use the existing fixture key, as EBS does, and are spelled exactly `bucket-region=<region>&max-buckets=1000&endpoint-region=<region>`. Tests can then check filter and endpoint on every page. `endpoint-region` is part of the synthetic key only, not an AWS parameter.

**Order of checks.** All raw items of the listing are first grouped by name, then checked. Otherwise an invalid entry would be dropped before its valid twin is compared, and the twin would be admitted.

### Names

| Name | Result |
|---|---|
| Current rules met, no reserved prefix or suffix | Admitted |
| Ends with `-<12 digits>-<region>-an` and agrees with the binding | Admitted |
| The same, but another account or region | Withheld, `invalid_response` |
| Any other name ending in `-an`; reserved prefix (`xn--`, `sthree-`, `amzn-s3-demo-`) or suffix (`-s3alias`, `--ol-s3`, `.mrap`, `--x-s3`, `--table-s3`) | Withheld, `resource_type_unsupported` |
| Old form (up to 255 characters, upper case, underscores) in `us-east-1` | Withheld, `resource_type_unsupported` |
| Anything else, including the old form in another region | Withheld, `invalid_response` |

Names are compared exactly, without case folding.

### Evidence

| Evidence | Result |
|---|---|
| `BucketRegion` missing, null or another region | Item withheld, `invalid_response` |
| `BucketArn` present and not null | Item withheld, `resource_type_unsupported` |
| `Name` missing or not a string, or an item that is not an object | Item withheld, `invalid_response` |
| The same name twice, equal in every member | One entry kept, `invalid_response`: the listing moved while it was read |
| The same name twice with any difference, `CreationDate` included, or where one of the entries is unusable | No entry kept, `invalid_response` |
| Different `Owner.ID` on two pages ([D-8](#decisions)) | Whole listing refused, `invalid_response` |
| `Prefix` in the response, although none was sent | Whole listing refused, `invalid_response` |
| More items than `max-buckets` | Whole listing refused, `invalid_response` |
| `Buckets` missing, null or not a list | Whole listing refused, `invalid_response` |
| Token empty, too long, not a string, outside the accepted characters, or repeated | Whole listing refused, `invalid_response` |

`CreationDate` is read for one purpose only: to notice that two entries differ. It is never kept.

### Errors

| Response | Gap | Retry |
|---|---|---|
| Any 403; `ExpiredToken`, `InvalidToken`, `TokenRefreshRequired` | `permission_denied` | No |
| `SlowDown`, other documented throttling, 429 | `throttled` | Within the existing budget |
| Other 5xx, transport failure | `api_unavailable`, or `timeout` | Within the existing budget |
| 301, 307 and every other 4xx, `InvalidArgument` included | `adapter_error` | No; a redirect is never followed |
| Page over the byte limit, more than 50 pages | `limit_reached` | No |

- **A trap for reuse.** In S3, `ExpiredToken` and `InvalidToken` concern credentials, not pagination. They must not enter the existing expired-page-token restart. No error for an expired page token was found on the pages read, so this adapter never restarts a listing.
- `SlowDown` is not in the existing throttling table, so S3 needs its own table. The shared one is not changed.
- Error messages are never kept or logged.

## <a id="completeness"></a>10. Completeness

**What `complete` means here:** every page of one region-filtered listing was read, and every returned bucket was admitted. It means complete **as returned by `ListBuckets`, for general purpose buckets, in this account and region**.

**What it does not mean:** that a listed bucket still exists, that a new bucket is already listed, that the account has no other kind of bucket, or anything about other regions. `coverage_verified` stays false.

| Situation | Inventory unit | Result status, inventory-only job |
|---|---|---|
| All pages read, nothing withheld, no repeated name | `complete`, `full_scan` | `complete` |
| Empty `Buckets` list and no token | `complete`, `full_scan`: none returned | `complete` |
| Listing finished, but an item was withheld, repeated or cut by the limit | `partial`, `full_scan`, with the gap | `partial` |
| Any page failed, was refused or was not reached | None: a failed result carries no coverage, only the gap. Nothing from earlier pages is admitted | `failed` |

- **Health and relationships** are `unsupported` when requested. The existing status rule then makes the result `partial` at best, even with a complete inventory. A plain inventory job is therefore the normal request.
- **Retries.** A failed result can be retried and a partial one counts as done. The table decides which happens.

A missing bucket is never a deletion.

## <a id="privacy"></a>11. Metadata and privacy

**Projected:** `Name` and `BucketRegion`. Nothing else.

**Never projected:** `CreationDate`, `BucketArn`, `Owner` (the ID is compared in memory only, the display name is never read), `Prefix`, tokens, request IDs, error messages and every unknown member.

- **`CreationDate` is left out**, unlike in the earlier plan. It supports no conclusion here, and its presence invites use as an incarnation.
- **A bucket name is chosen by the customer.** Unlike a volume ID, it can hold a person's, project's or customer's name, or an account ID. The name is the identity, so it cannot be dropped. This is an **open question for the privacy review**, before customer data of any kind.
- Names never appear in refusals, diagnostics, exceptions or logs. Withheld names are counted by fixed codes only.
- `s3:ListAllMyBuckets` exposes all bucket names of the account, in every region, to the credential holder. The region filter limits what is requested, not what is permitted.

## <a id="threats"></a>12. Threats considered

| Threat | Control | What remains |
|---|---|---|
| Credentials of another account | Session account in the acquisition record; broker check before live use | Not provable in synthetic work. A broker that copies the account from the binding would defeat the control |
| Credentials changed during a listing | One fixed session; owner comparison between pages | Two sessions of one account look the same |
| Adapter forges or repeats a generation | The host computes it; a supplied one is refused | Two different results accepted for one acquisition, until CA-MS-08 refuses that |
| Name taken over by another account after deletion | New generation per acquisition; no target, no change, no continuity | Consumers must not join by name |
| Region filter ignored or changed | Per-item region check in adapter and host | A bucket left out silently cannot be seen |
| Redirect to another endpoint | Never followed | A live client must enforce it |
| Adapter omits or invents a well-formed bucket | None | Truthful acquisition is an open limitation, as in every stage |
| Version or profile substitution | Exact configuration at 0.5; exact versions | A wrong trusted profile |
| Very large accounts | Page, item, byte and time limits; partial result | No full inventory above the limits |
| Hostile response body | Strict decoding, byte limit | A live XML parser needs its own review |

## <a id="tests"></a>13. Required tests

### Protocol increment (neutral, with synthetic types)

| Group | Cases |
|---|---|
| Compatibility | Every 0.1 to 0.4 vector, output and digest unchanged; every cross-version document, manifest, registry and profile refused, in both directions |
| Registry 0.3 | Owner scope with an immutable type, a sub-scope, a generation path, an unknown rule, missing or extra fields; each half of the pair alone; a relationship from or to an owner-scoped type; every 0.1 to 0.4 manifest decoder and validator given the new registry object |
| Agreement | Registry without profile rule and the reverse; malformed rule: list, subclass, boolean, zero, all segments, negative, unknown generation rule |
| Generation | Exact vectors; replay with the same record; another tenant, binding, job, acquisition or type; **two different results of one job from two attempts**; order of resources; a generation in the native object |
| Acquisition record | Missing; each field substituted alone; wrong types; session account different from the binding; with complete, empty, partial and failed adapter results |
| Platform-made failure | Accepted without a record; cannot carry resources, coverage or adapter bytes; an adapter's failed result without a record is refused |
| Order | The boundary refusals come before any resource is read, by validation and by byte decoding |

### S3 adapter and profile

| Group | Cases |
|---|---|
| Positive | One and several buckets, one and several pages, empty listing, empty and short pages with a token, names with 3 and 63 characters, periods, a matching reserved suffix, every page order with equal accepted content |
| Identity | No region in any identifier; one name under two regional bindings gives one CAR and two generations; one name in two jobs; changed `CreationDate`; equal names in two tenants and two accounts |
| Ownership | No record; record of another account, region, partition, tenant, binding, job, adapter or manifest; `Owner` absent, on some pages only, or hostile: no effect. Two different owners: listing refused. The value never appears anywhere |
| Region | Missing, null, empty, another region, another case, `EU` |
| Names | Every row of the [name table](#acquisition), each boundary length, IP form, two adjacent periods, non-ASCII, control characters, trailing newline |
| Contradictions | Every row of the evidence table, in every order; a valid entry beside an unusable one of the same name, on one page and on two |
| Status | Every row of the [status table](#completeness); the same with unsupported capabilities requested |
| Pagination and errors | Every row of the error table; token repeated, empty, 1,024 and 1,025 characters; failure on a later page; `ExpiredToken` with a page token must not restart; redirect not followed |
| Limits | 4,999, 5,000 and 5,001 buckets; 50 and 51 pages; output and runtime limits |
| Requests | The exact parameters of every request; only one operation ever called; the filter and endpoint region on every page |
| Host refusals | Forged region, extra field, `CreationDate`, generation, edge, event, change, health, `complete` with a gap, another operation |
| Privacy | Canaries in every forbidden member, in withheld names and in error messages, absent from bytes, refusals, exceptions and logs |
| Activation | Exact sets: nothing in the runtime, worker, scheduler or agent refers to 0.5, the profile or the adapter |

### Mutation checks (at least one per line; all must be detected)

- **Identity:** region put back into the scope; generation constant, taken from the native object, from `CreationDate`, or without tenant, binding, job, acquisition or type; profile rule or registry rule ignored; a malformed profile rule accepted (zero or all segments); a relationship from or to an owner-scoped type accepted.
- **Boundary:** acquisition record not checked, each field dropped, checked after the resources, or its session account filled from the binding; adapter bytes accepted by the platform-failure call; the 0.3 registry usable by an older host; exact configuration weakened.
- **Listing:** filter dropped, only on the first page, or another region; `max-buckets` dropped; short page taken as last; missing list read as empty; repeated token accepted; earlier pages kept after a failure; oversized page accepted; unrequested `Prefix` ignored; different owners ignored.
- **Items:** missing region accepted; region check removed in the adapter, in the host; directory bucket admitted; suffix contradiction ignored; matching suffix used as ownership; name rules removed in the adapter, in the host; duplicate collapsed silently; conflicting entry kept; items checked before grouping.
- **Errors:** credential error treated as a page token; redirect followed; throttling as final.
- **Coverage:** `complete` with a withheld item, a repeated name or a cut listing; a failed listing turned into an empty `complete`; health or relationships claimed as anything but `unsupported`.
- **Privacy:** `CreationDate`, `Owner` or a name in a diagnostic.

### Baselines that must stay identical

AWS 0.2 (119 and 34), WP4-A (138), Stage 2 (45), B-1 (45), Stage 3A (410), collector (147), the six replay digests, all pinned registries, manifests and vectors, migrations 0001 to 0014, and candidate `7796c08`. The pre-change outputs are captured on the exact base commit before the first code change.

Then: the full local regression, strictly sequential, on AC power and without standby; pull-request CI; and a full manual CI run with no skipped step. Every failed or skipped test is reported.

**Expected guard changes.** The exact-set activation guards will have to name the new modules, and the registry version guard the new contract. Any other changed expectation must be reported as a finding.

## <a id="implementation"></a>14. Exact implementation scope (after a separate GO)

Two increments, each with its own draft pull request and checkpoint. The second starts only after the first is integrated.

| Increment | New files | Changed files |
|---|---|---|
| **3B-1: protocol 0.5 and registry 0.3**, provider-neutral | `core/protocol_v5.py`, `core/registry_v3.py`, conformance vectors, tests | `core/protocol_v2.py` and `core/protocol_v3.py` (one identity parameter with today's default), guards, documentation |
| **3B-2: S3 adapter** | `worker/adapters/aws_adapter/specs_s3.py`, `adapter_s3.py`, `app/aws_profile_s3.py`, the two documents of [§7](#configuration), fixtures, tests | Guards, documentation |

Not touched in either: existing profiles, manifests, registries, vectors, `identity.py`, `registry.py`, `protocol.py`, `protocol_v4.py`, the shared AWS caller and transport, the credential broker, collector, database, migrations, workflows, dependencies, runtime, worker and scheduler.

## <a id="decisions"></a>15. Blockers and owner decisions

**Blockers**

| ID | Blocker | Needed for |
|---|---|---|
| BL-1 | Protocol 0.4 cannot express the identity and generation decisions | Any S3 implementation |
| BL-2 | No documented evidence of the account in the response; the broker cannot issue or confirm these credentials | Live use |
| BL-3 | Assumptions A-1 to A-12 are not verified against real responses | Live use |
| BL-4 | Live XML decoding has no reviewed parser | Live use |
| BL-5 | One accepted result per acquisition, storage of the acquisition record, and retention of per-acquisition identities | Persistence (CA-MS-08) |

**Decisions**

| ID | Question | Recommendation |
|---|---|---|
| D-1 | How to close BL-1 | A new exact protocol 0.5 with registry 0.3, as increment 3B-1. Not hooks in 0.4 |
| D-2 | The generation rule | `acquisition-scoped/0.1`. Accepts that no bucket can be followed from one scan to the next |
| D-3 | A trusted acquisition record, with the account observed from the session, as a mandatory host input | Yes, for every adapter result under 0.5 |
| D-4 | A separate `aws-s3` adapter | Yes |
| D-5 | `CreationDate` | Leave it out completely |
| D-6 | Buckets with old or reserved names | Withhold them; the listing becomes partial |
| D-7 | A name repeated without any difference | Keep one entry, listing partial. Stricter than EBS, because a repeated name shows that the listing moved |
| D-8 | Comparing `Owner.ID` between pages, in memory, only to refuse | Yes. It detects mixed credentials and never establishes ownership. Without it, such a listing could read as complete |

**Open reviews and gates.** Security, privacy, provider and architecture reviews; CA-DEC-006, 009 and 010 (Proposed); G11, G12 and G13. Also still open, and not part of this work: protocol 0.2 binding consistency, hidden managed EC2 instances, EBS assumptions E-1 to E-10, the load-sensitive collector tests, the product-kit failure ([§1](#integration74)), and Stage 3C.

## <a id="reconciliation"></a>16. Reconciliation with earlier documents

| Earlier statement | Now |
|---|---|
| [Stage 3 plan](aws-stage3-proposal.md#s3): adapter version `0.3.0`, one registry for three types | Separate adapter `aws-s3` `0.1.0`, protocol 0.5 |
| Stage 3 plan: `CreationDate` as inventory metadata | Left out |
| Stage 3 plan: the bucket ARN form is to be verified | Verified. It is not used |
| Stage 3 plan: `CreateBucket` and `DeleteBucket` as requested changes | Unsupported, by owner decision |
| [Global identity disposition](relationship-identity-implementation.md#global): identity is partition and account, region is never identity | Confirmed by the owner and kept |
| Same: generation "from first observation" | Replaced by the acquisition-scoped rule, because a name would otherwise establish continuity |
| CA-MS-06 record, [storage row and P-7](../../platform/ca-ms-06/README.md): bucket name plus creation-date generation; regional binding versus global services | Superseded for S3 by the owner decisions of 2027-01-01. IAM is still open |
| CA-MS-03 synthetic registry: `CreationDate` as the generation path | A pinned grammar fixture. It stays unchanged and must never be used as S3 configuration |
