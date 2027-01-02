# AWS Stage 3B (S3 general purpose buckets): synthetic design, with the PR #74 integration record

**Status: DESIGN INTEGRATED ON `main` AT `bd21978` (PR #76), DECISIONS D-1 TO D-8 APPROVED. INCREMENT 3B-1 IS INTEGRATED AT `c6ce559` (PR #77, [record](protocol-0.5-implementation.md)); ITS LIFECYCLE HARDENING IS INTEGRATED AT `ebdc29a` (PR #78, [record](protocol-0.5-lifecycle-hardening.md)). INCREMENT 3B-2 (S3 ADAPTER) IS IN A DRAFT PULL REQUEST, NOT INTEGRATED ([record](aws-stage3b2-s3-implementation.md)).** The rest of this document is kept as written before the integration.

- **Authority.** The owner's "GO — PR #74 controlled integration and AWS Stage 3B design" (2027-01-01). Phase A authorized the integration of PR #74 ([§1](#integration74)). Phase B authorized this design only. The owner's "GO — Protocol 0.5 architecture decision and final Stage 3B design amendment" (2027-01-01) approved D-1 to D-8 in principle and required the amendments [listed in §15](#decisions). Increments 3B-1 and 3B-2 each need their own implementation GO.
- **Scope.** Documentation only. No code, protocol, registry, manifest, vector, migration, dependency or workflow is changed, and no AWS call was made.
- **No acceptance.** Nothing here is a security, privacy, provider or architecture acceptance. No residual risk is accepted, and every specialist review stays open.

**Result in short**

1. **Protocol 0.4 cannot carry an S3 bucket under the owner's identity decisions.** It puts the region into the identity and takes the generation from the adapter ([§4](#assessment)).
2. **Approved way:** an exact `ca-adapter-protocol/0.5` with a registry contract `0.3`, and then a separate S3-only adapter ([§5](#protocol), [§7](#configuration)). No existing protocol module is edited.
3. **A result is accepted only through the invocation that produced it.** The host opens the invocation, issues the credentials, captures the bytes and fixes their digest. Bytes and a separate record can never be paired ([§5](#association)).
4. **Each invocation gives its own generation,** also when one job is tried again. The design never says that a bucket seen today is the bucket seen yesterday ([§6](#identity)).
5. **This proves which host run delivered the bytes, not that AWS was really read.** No documented response field is stated to hold the AWS account ID, so ownership rests on the credential session ([§8](#ownership)).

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
| A-4 | Order, snapshot behaviour across pages and the delay before a new bucket is listed | Order is never used. A name that appears twice makes the listing partial, and the reason for the repetition stays unknown |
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

**A further gap, in every version.** A result names its job by ID only. In a second probe, a failed result made for one job was accepted by 0.4 under another job with the **same ID and different limits**. A result also cannot say which attempt produced it. 0.4 is not changed. For 0.5, [the association](#association) closes both.

**Everything else fits.** A manifest with the S3 operation, an empty event source list and the four capabilities decodes under the existing rules, and an inventory job is authorized.

## <a id="protocol"></a>5. Proposed protocol increment: `ca-adapter-protocol/0.5` (needs its own GO)

0.5 is 0.4 with the five changes below. Manifest, job and result keep their fields. Versions 0.1 to 0.4 keep accepting and refusing exactly what they do today. **The protocol modules name no provider.** Everything specific to AWS is in the trusted AWS profile.

### 5.1 Registry contract `ca-resource-registry/0.3`

`identity` gains `scope`, and `generation` may be host-assigned:

- `"scope": "binding"`: the present rule, for every existing kind of type;
- `"scope": "owner"`: allowed only for a name-based type without sub-scope and with `"generation": {"source": "host", "rule": "acquisition-scoped/0.1"}`. The two go together: each without the other is refused.

**Owner-scoped types carry no claim over time.** Whatever a profile says, the following is refused:

| Where | Refused for an owner-scoped type |
|---|---|
| Registry | Any declared capability other than `inventory`, which excludes `change_events` and `configuration_history`; any relationship from it or to it |
| Manifest | Operations under `changes` or `relationships`. The **empty** declaration stays allowed: it is how a capability is reported as `unsupported` |
| Job | `changes` requested in a job that names it |
| Result | Any change or edge that names it. Events need `changes`, so a job that names it accepts none |

One case is left to the trusted profile: an event of a job for **other** types can mention a bucket only inside provider-specific content, which the protocol does not interpret.

First seen, last seen, re-created, deleted and "same as before" are not derivable either. Lifting any of this needs another reviewed increment.

**Older hosts must not accept it.** A probe of the existing code showed the risk: an internal object that merely looks like a 0.2 registry is accepted by the public 0.2 and 0.4 functions. Three rules follow.

- **Own module and class** (`core/registry_v3.py`). The existing loader is not extended, because it is shared by every host and its `Registry` object does not record its version. On the new object, every name that an older host reads (`registry_id`, `digest`, `types`, `entry`, `extract`, `normalize`, `sanitize`, `capability_status`) raises `registry_version_unsupported`. In the probe, an object that refuses every read was refused by each older function tried, for failed results too. 0.5 uses differently named members.
- **The compatibility view lives for one call.** 0.5 reuses the shared internal rules through a registry-shaped view. It is created inside one 0.5 call and disabled when the call ends, on errors as well. It is never returned, stored, logged or passed to a profile. A disabled view refuses every read.
- **No older-shaped inner object leaves 0.5.** At 0.3 and 0.4, `Manifest` and `Job` expose a 0.2-shaped `base`. The 0.5 manifest and job are their own types without it. The inner objects are rebuilt from the documents in each call.

### 5.2 Trusted profile rules

- `host_identity(type_key)` returns `None` by default. For one named type it returns an exact tuple: the number of leading binding segments that form the owning scope, and the generation rule. For `aws.s3.bucket` it is `(1, "acquisition-scoped/0.1")`.
- `admits_session(binding, session)` returns `False` by default. The protocol treats `session` as a small map of bounded strings and does not interpret it. The AWS profile decides what account and partition mean.
- Registry and profile must agree for every type of the job. One without the other, a malformed value, zero segments or all segments is refused when the invocation is opened, before any credential is requested.

### 5.3 Host-formed identity

The host takes the leading segments from the trusted binding, computes the generation and builds the identity. The compatibility view supplies this to the shared rules in place of the registry's own extraction. **No existing module needs an edit:** a probe with the unchanged 0.4 code and such an object gave `car:aws:aws:000000000000:aws.s3.bucket:ca-synthetic-a` with the host's generation. A native object that carries a generation is refused as a field outside the allowlist.

### 5.4 <a id="association"></a>Invocation, capture and acceptance (D-3 as amended)

**The problem.** Two attempts of one job share every identifier in the result. If a caller could hand over bytes and a record separately, the bytes of attempt A could be validated with the record of attempt B, and would take B's generation.

**The rule.** The host keeps an **invocation ledger** (`core/invocation_v5.py`). One entry belongs to exactly one run of an adapter for one job. Only the ledger creates entries and links their parts.

**Trust root.** The ledger is constructed with one credential issuer and a fixed table: for each adapter ID and version, its manifest, registry, profile and **executor**. None of them can be passed in or replaced per call. An executor that returns foreign bytes could otherwise seal them under any entry. Whoever constructs the ledger is trusted, and nothing in this design checks them.

| Step | What the host does | What is fixed from then on |
|---|---|---|
| 1. Open | Decodes the job under 0.5 against the table, the binding and any cluster grant. Creates a new random `acquisition_id` | `acquisition_id`, the canonical job bytes and `job_digest`, the binding, the grant, the trusted configuration and the profile's identity rules |
| 2. Issue | Asks the issuer for credentials for this `acquisition_id` and `job_digest` | The **issued** reference and the session attributes |
| 3. Check | Compares the issuer's answer with the entry, and asks the profile to admit the session. **On any refusal the adapter is never started** | |
| 4. Run | Starts the executor once, with the canonical job bytes. The executor fetches the credentials from the issuer by `acquisition_id`. The ledger does not tell it which reference to expect | The **released** reference (issuer's record) and the **used** reference (executor's own record) |
| 5. Capture | After a clean end, takes digest and size of the exact output bytes, before anything is parsed | `result_digest`, `result_size`. No second run and no second capture |
| 6. Accept | `accept(acquisition_id, data)`. Everything else comes from the entry | The verdict |

A **clean end** has today's meaning in the runtime: the process exited by itself with code 0, within the time and output limits, and its work directory was removed.

**Checks in `accept`, in this order, before the bytes are parsed:**

1. The entry exists and was captured.
2. Exactly one reference was released. Issued, released and used reference are equal, and the issuer's records name this `acquisition_id` and `job_digest`.
3. The profile still gives the identity rules and trusted configuration fixed at opening, and admits the session.
4. `data` has the captured size and digest.

Then the bytes are decoded and the boundary of binding, partition and configuration is checked, and only then is a resource read. A refusal uses the existing reason `binding_inconsistent`. It names no reference, digest or byte of the result.

**States**

| State | Entered when | Next | `accept` |
|---|---|---|---|
| `opened` | Step 1 succeeded | `running`, `failed` | Refused |
| `running` | Steps 2 and 3 succeeded; set **before** the executor starts | `captured`, `failed` | Refused |
| `captured` | Step 5 succeeded | `accepted`, `rejected` | Decides. Wrong bytes are refused and leave the state unchanged |
| `accepted` | The captured bytes are valid | none | Same bytes give the same result again. Other bytes are refused |
| `rejected` | The captured bytes are not a valid result | none | The same refusal again |
| `failed` | Issuer refusal or error, failed check, unclean end, or any exception or interruption before capture | none | Refused |

**Amended by the owner's lifecycle decisions (2027-01-01):** `opened` and `captured` can also become `abandoned`, a final state, on an explicit host call. `rejected` also covers a broken association and a failed validation of the trusted boundary. Details and the rules for lost issuer answers: [hardening record](protocol-0.5-lifecycle-hardening.md#lifecycle).

- Every other transition is refused. A state never goes back.
- **Parallel attempts are allowed.** After a lost lease, attempt B can start while A still runs. Their entries are independent. Which attempt counts for the job is decided by the job lease, as today.
- **Removal.** Entries are removed only by an explicit host call, and only from a final state. The ledger keeps the `acquisition_id`, the reference and the job ID with its `job_digest` of a removed entry, so none of them can be used again. Replay of a removed entry is refused.
- **Limits.** Entries and these remainders have a fixed maximum. A full ledger refuses to open and never evicts.

**What is bound**

- **`job_digest`** is the canonical digest of the whole authorized job document: tenant, binding, partition, scope, adapter and version, manifest, **registry, types, operations, requested capabilities and limits**, sub-scopes, acquisition scope, mode, watch window, actor policy and time window.
- **Inputs outside the job document** are held in the entry: the cluster grant and the profile's identity rules. A grant withdrawn later stops new invocations. It does not change a captured one.
- **One job ID means one configuration.** The ledger refuses to open a job ID of a tenant again with another `job_digest`.
- **One reference means one invocation.** A reference that any other entry has or had is refused.
- **`result_digest`** is `ca-host-capture-sha256/0.1`: SHA-256 over the raw bytes. A digest of the decoded document would not do, because two different byte strings can decode to the same document. The probe confirmed this.
- **No other way in.** 0.5 has no public `validate_result`, `decode_result` or `failed_result`. No function takes a result together with a record, a job, a reference or an executor, and no function registers bytes as captured.
- **The accepted value** carries `acquisition_id`, `job_digest` and `result_digest`, so that a later consumer can enforce one result per acquisition.

**Where the expected credential reference comes from.** Not from the job, the binding, the adapter or its result: none of them holds one. It is the **issued** reference: the answer of the trusted issuer in step 2, kept in the ledger before the adapter starts. It is compared with two later records, one made by the issuer at release and one made by the executor at use. This detects a mix-up between invocations on the host. It does not detect an issuer and executor that are both wrong in the same way, and it says nothing about whose account the credentials open.

**Replay.** Calling `accept` again with the same `acquisition_id` and the same bytes gives the same result and the same identities. Replay uses the original entry and never opens a new one. **It lasts as long as the process and the entry.** 3B-1 keeps the ledger in memory, without export or import. After a restart nothing can be accepted or replayed, and the job has to run again. Durable replay needs stored receipts. A stored receipt is only as trustworthy as its storage, so this is CA-MS-08 work, like the durable rule of one accepted result per acquisition ([BL-5](#decisions)).

**What this establishes, and what it does not**

| Statement | Established? |
|---|---|
| These bytes were the output of this invocation, for exactly this job configuration | Yes, as far as the host itself is trusted |
| This invocation was given this credential reference | Yes, as far as issuer and executor are trusted |
| The session belongs to the bound account | Only if the issuer really observed it. Not in synthetic work |
| The adapter called the provider, with these credentials | **No** |
| The bytes are fresh. The adapter did not invent them or repeat an earlier output | **No** |

An adapter that stores its output of attempt A and prints it again in attempt B has truthfully produced B's bytes. Association cannot show this. An `acquisition_id` repeated by the adapter would not help, because an adapter can copy any value it is given, and a digest only shows that bytes did not change. Neither is used as proof of a real acquisition. For the same reason, two attempts with byte-identical output are both valid, each with its own generation.

### 5.5 Platform-made failures

For an entry in state `failed` or `rejected`, the ledger itself builds a `failed` result from a fixed list of reasons. It accepts no adapter bytes for it, and it carries no resources, coverage or other evidence. It is marked as made by the platform, holds no `result_digest`, and can be read again with the same content. Bytes of an unclean run are discarded and can never be captured later.

### 5.6 Exact dispatch

0.5 is selected only by its exact version string. There is no upgrade, downgrade or fallback. A 0.4 document is refused by 0.5, and the reverse.

## <a id="identity"></a>6. Identity and generation

| Concept | Value for a bucket | Source |
|---|---|---|
| Identity scope | Partition and owning account | Trusted binding |
| Native identifier | Bucket name | Listing, checked by adapter and host |
| Generation | One value per invocation | Host |
| Acquisition scope | Account and region | Trusted binding, recorded in the job |
| Location | `BucketRegion`, metadata only | Listing, must equal the bound region |

Identifier: `car:aws:<partition>:<account>:aws.s3.bucket:<name>`. The bucket ARN is neither built nor projected.

### Generation rule `acquisition-scoped/0.1`

```
digest     = canonical digest of {"algorithm": "ca-host-generation-sha256/0.1",
                                  "tenant_id", "binding_id", "job_id", "acquisition_id", "type"}
generation = "a1." + lower-case base32 of the 32 digest bytes, without padding   (55 characters)
```

`acquisition_id` is the random UUID that the [invocation ledger](#association) creates for **each attempt**, before credentials are requested. The job ID alone is not enough: a retry keeps the job ID, so a bucket deleted and re-created between two attempts would keep its identity.

Illustration for the synthetic tenant `…0001`, binding `…0002`, job `…00a1` and acquisition `…00b1`: `a1.4ni7dtfmprxbhuoqhzcscrnnt3zt22qz2ipokvrropa7mjfwusda`. Acquisition `…00b2` of the same job gives a different value.

- **Replay is stable.** The same bytes accepted again through their original ledger entry give the same identities.
- **Two attempts or two jobs never share an identity,** even for the same name, region and `CreationDate`.
- **What a consumer may conclude** from two records with one CAR and two generations: the same name was listed in the same account twice. It may **not** conclude that it is the same bucket, and equally not that it was re-created.
- **No difference between acquisitions may be read as a change.** Every generation differs, so a naive comparison would report every bucket as deleted and added. Counts must come from one acquisition, never from adding several.
- **Not inputs:** `CreationDate`, region, ARN, response order, and anything else from the response.

**One accepted result per acquisition.** In memory, the ledger allows one capture per invocation, so there is no second result to accept. Storage is not protected in the same way: today's identity storage silently merges equal keys, and nothing there refuses a second, different result for an acquisition. The durable rule therefore **stays open for CA-MS-08**.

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

The digests are computed with the existing canonical digest over the documents below. They are proposals, to be pinned at implementation. Earlier stages also pin the 0.2-shaped form of their manifest. 0.5 does not expose that form, so its profile pins the complete manifest only.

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
| `admits_session` | Exactly `account` and `partition`; a 12-digit account equal to the bound account; partition equal to the bound partition |
| `conforms` | Exactly `Name` and `BucketRegion`; an accepted name; the region equals the bound region; no contradiction by an account-reserved suffix |
| `admits_resource` | The type from `aws.s3_list_buckets` only, with both fields present |
| `derive` | No edge |
| `admits_change`, `admits_event`, `car_target_native` | Always false |

**Limits (provisional).** 1,000 buckets per page, 50 pages, 5,000 buckets per result, 1 MiB output, 120 seconds. An entry with a 63-character name needs about 175 bytes, so 5,000 entries need about 875 kB. A region with more buckets gives a partial result.

## <a id="ownership"></a>8. Ownership, partition, region and tenant isolation

**The gap.** For EBS, the host compares an owner field with the binding. For S3 there is nothing to compare ([A-1](#evidence)). If the credentials belonged to another account, its buckets would be recorded under the bound account, and no check of the response could notice. The [association](#association) alone does not help either: it shows which credentials a run was given, not whose they are.

**Session attributes.** The credential issuer's answer in step 2 holds the account and the partition **observed from the issued session**. They are never copied from the binding, the job or the role configuration.

- **Who checks them.** The trusted AWS profile, in `admits_session`. The protocol only makes sure that the check happens **before the adapter starts** and again before acceptance, and that the default is refusal. With a wrong session, no bucket name of the other account is ever requested.
- **Region.** A session has no region. The acquisition region is part of the job scope, and so of `job_digest`. The AWS profile compares it with the bound region and with every `BucketRegion`.
- **Why the source matters.** The existing synthetic `CredentialReference` copies its account and region from the binding. Comparing that with the binding would always succeed and prove nothing, so it cannot serve here.
- **Validity.** An expired or revoked reference is not released, so the run fails. Revoking a reference later does not undo a capture. Whether a late result still counts for the job is decided by the job lease, as today.
- **Limit, stated plainly.** In synthetic work the session attributes are separate fixture values, so that a wrong account can be represented and refused. They do not show that real credentials belong to the account.

**Contradicting owner IDs inside one listing (D-8).** `Owner.ID` is compared in memory between pages. If two pages name different owners, the listing contradicts itself and is refused with `invalid_response`. **The refusal does not say why.** Mixed credentials are one possible cause, a faulty response is another, and nothing here tells them apart. The value is never projected, logged, counted or reported. Equal or missing values prove nothing. An `Owner` or `Owner.ID` that is present but malformed refuses the listing as well.

**Mandatory before live use**

1. The credential broker reads the account and partition of the session it issued, for example with [GetCallerIdentity](https://docs.aws.amazon.com/STS/latest/APIReference/API_GetCallerIdentity.html), which returns the account and needs no permission. The broker makes that call, never the adapter.
2. One fixed session serves the whole listing. Credentials are not refreshed between pages.
3. The broker contract is extended by a reviewed change. Today it accepts only protocol 0.2 jobs and manifests, one pinned manifest, a fixed operation catalogue, and `ec2` and `cloudtrail` read actions. **It therefore refuses this adapter.** That refusal is correct and stays until then.
4. A least-privilege policy is reviewed, including whether `s3:ResourceAccount` can pin the account.

**Checks**

| Boundary | Adapter | Host |
|---|---|---|
| Partition | Job partition is `aws`; the request goes to the region's own endpoint | Binding, job, manifest and profile agree; the AWS profile checks the session partition |
| Account | Different owners on two pages refuse the listing | Identity scope from the binding; the AWS profile checks the session account |
| Region | `bucket-region`, endpoint and job scope are one value; each item must carry it | `BucketRegion` equals the bound region |
| Tenant | None: the adapter reports the job's identifiers | Tenant and binding of job, result and binding agree, and the job is the one fixed in the ledger entry. The identity key starts with the tenant |
| Attempt | None: the adapter is not told its `acquisition_id` | Ledger entry, credential references, size and digest of the bytes |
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
| The same name twice, equal in every member | One entry kept, `invalid_response`. The repetition is not explained by the documentation, and nothing is concluded from it |
| The same name twice with any difference, `CreationDate` included, or where one of the entries is unusable | No entry kept, `invalid_response` |
| Different `Owner.ID` on two pages ([D-8](#decisions)), or a malformed one on any page | Whole listing refused, `invalid_response` |
| `Owner` or `Owner.ID` missing or null | No effect |
| `Prefix` in the response, although none was sent | Whole listing refused, `invalid_response` |
| More items than `max-buckets` | Whole listing refused, `invalid_response` |
| `Buckets` missing, null or not a list | Whole listing refused, `invalid_response` |
| Token empty, too long, not a string, outside the accepted characters, or repeated | Whole listing refused, `invalid_response` |

`CreationDate` is read for one purpose only: to notice that two entries differ. It is never kept. **Neither a repeated name nor a difference shows that a bucket changed during the listing.** Both only show that the evidence is not clean, which is enough to withhold `complete`.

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
- Credential references, session attributes, `acquisition_id` and digests stay in the host. They appear in no adapter input, result, refusal or log. `result_digest` is a digest over customer names and is treated as sensitive.
- `s3:ListAllMyBuckets` exposes all bucket names of the account, in every region, to the credential holder. The region filter limits what is requested, not what is permitted.

## <a id="threats"></a>12. Threats considered

| Threat | Control | What remains |
|---|---|---|
| Credentials of another account | Session account checked by the AWS profile before the adapter starts; broker check before live use | Not provable in synthetic work. A broker that copies the account from the binding would defeat the control |
| Contradicting evidence about the owner during a listing | One fixed session; owner comparison between pages | The cause stays unknown. Two sessions of one account look the same |
| Output of attempt A validated as attempt B | Ledger entry with the captured digest; no function takes bytes and a record; issuer and executors fixed at construction | Whoever constructs the ledger, and the executors themselves, are trusted |
| Result of one job configuration used for another with the same job ID | `job_digest` fixed in the entry; the ledger refuses a second configuration | Across restarts, the job queue must enforce it |
| Run started with other credentials than recorded | Issued, released and used reference compared; no reference serves twice | Issuer and executor wrong in the same way |
| Profile, grant or registry changed after opening | Held in the entry and compared again | Changed host code |
| Adapter repeats an old output or invents one | **None.** Association is not proof of acquisition | Open limitation |
| Forged or exchanged receipt | Receipts cannot be imported | Durable receipts need protected storage (CA-MS-08) |
| Registry 0.3, or its internal view, used by an older host | Own class that refuses older reads; view limited to one call; no inner objects exposed | Host code that builds an older registry object by hand |
| Adapter forges or repeats a generation | The host computes it; a supplied one is refused | A second result for one acquisition in storage, until CA-MS-08 refuses it |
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
| Registry 0.3 | Owner scope with an immutable type, a sub-scope, a generation path, an unknown rule, missing or extra fields; each half of the pair alone; any capability but `inventory` declared for an owner-scoped type; a relationship from or to one; the manifest with an empty and with a non-empty `changes` and `relationships` |
| Isolation from older hosts | **Every** public 0.1 to 0.4 function that takes a registry, given the new object and a disabled view, with complete, empty, partial and failed results; a 0.4 manifest that names the 0.3 registry's digest; the view after success, refusal and exception; 0.5 manifest and job given to every older function; no inner object reachable from a returned value; the existing runtime given a 0.5 job |
| No claim over time | A job with `changes` for an owner-scoped type; a change, legacy edge or canonical edge that names one, and any event in such a job, each with a profile that would allow it |
| Neutrality | No provider name in the 0.5, ledger and registry modules; the same tests with two synthetic providers of different scope lengths |
| Agreement | Registry without profile rule and the reverse; malformed rule: list, subclass, boolean, zero, all segments, negative, unknown generation rule |
| Generation | Exact vectors; another tenant, binding, job, acquisition or type; order of resources; a generation in the native object |
| **Cross-attempt substitution** | Two attempts of one job, A and B: A's bytes with B's ID and the reverse; before and after the other was accepted; A complete and B empty or failed; B opened, running, failed or removed; both running at once. Byte-identical outputs of A and B: both accepted, with different generations |
| **Changed bytes** | One byte changed, added or removed; same length with other content; another spelling that decodes to the same document; a changed status, gap or name; a changed buffer after capture |
| **Credential references** | Issued, released and used reference: each different from the other two, each missing; released twice; the same reference for two invocations, also after the first was removed; issuer answer or release record for another acquisition, job digest or tenant; malformed reference; expired or revoked before the run; revoked after capture |
| **Reused job ID** | The same ID with other limits, operations, types, capabilities, registry, manifest, scope, actor policy or time window: each refused at opening, also after the first entry was removed. With **two separate ledgers**, each configuration's output refused by the other ledger. The same ID in two tenants allowed. The caller's job object changed after opening: no effect |
| **Legitimate replay** | Same ID and bytes several times, in any order with other entries, after later attempts were opened, run and accepted: equal results and identities. No new entry, credential or run. Refused after removal and in a new ledger |
| **States** | Every allowed transition, and **every other pair of states refused**; issuer exception; executor exception; interruption; timeout, non-zero end, output over the limit, work directory not removed; bytes of a failed run never acceptable; wrong bytes leave the entry usable; rejected output stays rejected; removal from each state; full ledger; duplicate random ID; concurrent runs of one entry |
| Session | Missing, extra, non-string or oversized attributes; profile default; **a refused session never starts the executor** and releases no credentials; the check repeated in `accept` |
| Frozen inputs | Profile that changes its identity rules, configuration or session answer after opening; grant changed or withdrawn after opening |
| Trust root | No call accepts an issuer, executor, manifest, registry or profile; the table cannot be changed after construction |
| Public surface | The exact set of public names of the 0.5 and ledger modules. None takes a result together with a job, record, reference or executor. No import of entries |
| Platform-made failure | From refused credentials and from each kind of unclean run; cannot carry resources, coverage or adapter bytes |
| Order | Association before parsing; boundary before any resource is read |
| Privacy | Canary references, IDs, digests and session values are absent from adapter input, results, refusals, exceptions and logs |

### S3 adapter and profile

| Group | Cases |
|---|---|
| Positive | One and several buckets, one and several pages, empty listing, empty and short pages with a token, names with 3 and 63 characters, periods, a matching reserved suffix, every page order with equal accepted content |
| Identity | No region in any identifier; one name under two regional bindings gives one CAR and two generations; one name in two jobs; changed `CreationDate`; equal names in two tenants and two accounts |
| Ownership | Session of another account or partition, a malformed account, a region among the session attributes; job of another region; `Owner` absent or null, or on some pages only: no effect. Two different owners, or a malformed one beside a valid one: listing refused, without a stated cause. The value never appears anywhere |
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

- **Identity:** region put back into the scope; generation constant, taken from the native object, from `CreationDate`, or without tenant, binding, job, acquisition or type; profile rule or registry rule ignored; a malformed profile rule accepted (zero or all segments); a relationship, change or event that names an owner-scoped type accepted; `changes` accepted in a job that names one; non-empty `changes` or `relationships` accepted in a manifest.
- **Association:** bytes not compared; size or digest check dropped; digest taken from the decoded document; job digest dropped, or each part of the job left out of it; each of the three references left out of the comparison; a reference accepted twice; the executor told which reference to expect; second capture or run accepted; an entry accepted in each wrong state; an executor or issuer accepted per call; `running` set after the start; removal that forgets job ID or reference; a changed profile rule used; a new entry or generation on replay; the caller's job object used after opening.
- **Boundary:** session check skipped, done only after the run, allowed by default, or its account filled from the binding; association or boundary checked after the resources; exact configuration weakened; adapter bytes used in a platform-made failure.
- **Isolation:** each refusing member of the new registry object restored; the view left enabled after success or error; an inner object exposed; a 0.3 document accepted by the existing loader.
- **Listing:** filter dropped, only on the first page, or another region; `max-buckets` dropped; short page taken as last; missing list read as empty; repeated token accepted; earlier pages kept after a failure; oversized page accepted; unrequested `Prefix` ignored; different owners ignored.
- **Items:** missing region accepted; region check removed in the adapter, in the host; directory bucket admitted; suffix contradiction ignored; matching suffix used as ownership; name rules removed in the adapter, in the host; duplicate collapsed silently; conflicting entry kept; items checked before grouping.
- **Errors:** credential error treated as a page token; redirect followed; throttling as final.
- **Coverage:** `complete` with a withheld item, a repeated name or a cut listing; a failed listing turned into an empty `complete`; health or relationships claimed as anything but `unsupported`.
- **Privacy:** `CreationDate`, `Owner` or a name in a diagnostic.

### Baselines that must stay identical

AWS 0.2 (119 and 34), WP4-A (138), Stage 2 (45), B-1 (45), Stage 3A (410), collector (147), the six replay digests, all pinned registries, manifests and vectors, migrations 0001 to 0014, and candidate `7796c08`. The pre-change outputs are captured on the exact base commit before the first code change.

Then: the full local regression, strictly sequential, on AC power and without standby; pull-request CI; and a full manual CI run with no skipped step. Every failed or skipped test is reported.

**Expected guard changes.** The exact-set activation guards will have to name the new modules, and nothing else. The existing test that the 0.1/0.2 registry loader refuses `ca-resource-registry/0.3` stays **unchanged**. Any other changed expectation must be reported as a finding.

## <a id="implementation"></a>14. Exact implementation scope (after a separate GO)

Two increments, each with its own draft pull request and checkpoint. The second starts only after the first is integrated.

| Increment | New files | Changed files |
|---|---|---|
| **3B-1: protocol 0.5 and registry 0.3**, provider-neutral | `core/protocol_v5.py`, `core/registry_v3.py`, `core/invocation_v5.py`, conformance vectors with synthetic types, a synthetic credential issuer and executor in the tests, tests | Test guards and documentation. **No existing module under `src/`** |
| **3B-2: S3 adapter** | `worker/adapters/aws_adapter/specs_s3.py`, `adapter_s3.py`, `app/aws_profile_s3.py`, the two documents of [§7](#configuration), fixtures, tests | Guards, documentation |

3B-1 runs synthetic executors in the tests only. Connecting the real process runtime is an activation and needs its own GO: `AdapterRuntime.run` decodes every result as 0.1 or 0.2 today.

If 3B-1 turns out to need an edit to an existing module, it stops and reports this before the edit.

Not touched in either: existing profiles, manifests, registries, vectors, `identity.py`, `registry.py`, `protocol.py`, `protocol_v2.py`, `protocol_v3.py`, `protocol_v4.py`, `errors.py`, the shared AWS caller and transport, the credential broker, collector, database, migrations, workflows, dependencies, runtime, worker and scheduler.

## <a id="decisions"></a>15. Blockers and owner decisions

**Blockers**

| ID | Blocker | Needed for |
|---|---|---|
| BL-1 | Protocol 0.4 cannot express the identity and generation decisions. The way to close it is approved in principle; 3B-1 still needs its GO | Any S3 implementation |
| BL-2 | No documented evidence of the account in the response; the broker cannot issue or confirm these credentials | Live use |
| BL-3 | Assumptions A-1 to A-12 are not verified against real responses | Live use |
| BL-4 | Live XML decoding has no reviewed parser | Live use |
| BL-5 | One accepted result per acquisition across restarts, protected storage of receipts, one configuration per job ID, and retention of per-acquisition identities. **Open** | Persistence (CA-MS-08) |
| BL-6 | No evidence that an adapter really called the provider | Any claim of genuine acquisition |

**Decisions** (owner, 2027-01-01: all approved in principle, D-3 with a mandatory amendment)

| ID | Decision |
|---|---|
| D-1 | A new exact protocol 0.5 with registry 0.3, as increment 3B-1. No hooks in 0.4 |
| D-2 | Generation rule `acquisition-scoped/0.1`. No bucket can be followed from one scan to the next |
| D-3 | **Amended.** A host-owned association of invocation, job configuration, credential reference, session and captured bytes, in an invocation ledger. It replaces the standalone acquisition record of the first draft |
| D-4 | A separate `aws-s3` adapter, in increment 3B-2 |
| D-5 | `CreationDate` is left out completely |
| D-6 | Buckets with old or reserved names are withheld, and the listing is partial |
| D-7 | A repeated name makes the listing partial. Equal entries are kept once. It is not evidence of a change |
| D-8 | `Owner.ID` is compared between pages, in memory, only to refuse. It is not evidence of a cause |

**Amendments required by the owner, and where they are**

| Requirement | Section |
|---|---|
| Association of invocation, record, reference and result; exact job configuration; captured digest; no pairing of bytes with a record; replay | [§5.4](#association) |
| Origin of the expected credential reference | [§5.4](#association) |
| Association is not proof of acquisition | [§5.4](#association), [§12](#threats), BL-6 |
| Adversarial tests | [§13](#tests) |
| Provider-neutral protocol, AWS rules in the profile | [§5](#protocol), [§8](#ownership) |
| Registry 0.3 and its view unusable by older hosts | [§5.1](#protocol) |
| No continuity, change or target for owner-scoped types | [§5.1](#protocol) |
| Owner contradiction and repeated names: no stated cause | [§8](#ownership), [§9](#acquisition) |
| One accepted result per acquisition stays open | [§6](#identity), BL-5 |

**Details chosen in this amendment, to be confirmed with the 3B-1 GO**

- The ledger is in memory and cannot export or import entries. Replay ends with the process.
- Issuer and executors are fixed when the ledger is constructed.
- A wrong session stops the invocation before the adapter starts.
- No existing module under `src/` is edited.
- A job that names an owner-scoped type cannot request `changes`, for any of its types.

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
| First draft of this design: a standalone acquisition record, passed in by the caller | Replaced by the [invocation ledger](#association), because such a record could be paired with bytes of another attempt |
| First draft: one added parameter in the 0.2 and 0.3 modules | Not needed. No existing module is edited |
| CA-MS-06 record, [storage row and P-7](../../platform/ca-ms-06/README.md): bucket name plus creation-date generation; regional binding versus global services | Superseded for S3 by the owner decisions of 2027-01-01. IAM is still open |
| CA-MS-03 synthetic registry: `CreationDate` as the generation path | A pinned grammar fixture. It stays unchanged and must never be used as S3 configuration |
