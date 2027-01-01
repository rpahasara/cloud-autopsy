# CA-MS-06 AWS adapter: Tier 1 synthetic engineering stage

**Status: IMPLEMENTED ON A DRAFT PR, NOT INTEGRATED. Tier 1 internal synthetic engineering only.** Recorded fixtures, deterministic doubles and the existing local disposable PostgreSQL only. No AWS account, sandbox, SDK, endpoint, credential or customer data was used. Nothing here is an IAM, sandbox (V3), independent (V5) or production verification. CA-MS-06 and its five features are **not complete**.

**Integrated (2026-12-17).** PR #63 was merged into `main` by a normal merge commit, `b9292b3` (parents `6d4b6fa` and `1aba498`; tree equal to the approved head), under the owner's controlled-integration GO. Statements above and below that say "draft PR" or "not integrated" describe the state before this merge. CA-MS-06 is **not complete**. Integration facts, CI, preservation and outstanding work: [integration record](integration-record.md).

**Update (2026-12-17, Stage 1 review).** The slice was accepted in principle within its synthetic scope, and four review findings were reproduced and corrected on this PR (AWS-GPT-001 to 004). The broker was hardened, PR #62 was integrated (`main` `6d4b6fa`) and merged into this branch, the owner's conditional classifications were prepared, and protocol 0.3 was proposed as [CA-DEC-010](../../architecture/adr/CA-DEC-010.md) (Proposed, design only). Details are in the [Stage 1 corrections](stage1-review-corrections.md). Where this record and that one differ, the Stage 1 record is current; the text below keeps the Stage 0 wording except where marked.

| Item | Value |
|---|---|
| GO | CA-MS-06 — AWS Adapter Tier 1 Synthetic Engineering GO (2026-12-17) |
| Baseline | `main` `464624d7bf7cfd31a1992be9c4c19095d475bce3` (PR #61 merge commit; tree `667ff30adb90ab615eafed979072f86c16cf1f59`; post-merge push run 49974501708 and pre-merge dispatch 49746099430 succeeded) |
| Branch | `feat/ca-ms-06-aws-synthetic-adapter` (draft PR to `main`) |
| Separate documentation PR | PR #62, documentation only: the PR #61 integration record (§2 of the GO). Not part of this PR |
| Scope | Architectural preflight; staged plan for the five features and eight MVP categories; the first synthetic vertical slice (EC2 compute inventory with network relationships, health and CloudTrail change evidence); credential-broker contract with a synthetic double |
| Not authorized and not done | AWS sandbox activation, any AWS access, live STS or credential exchange, SDK admission, protocol or schema version changes, migrations, isolation or trust-boundary changes, Kubernetes permission changes, G13 work, CA-MS-07, X-1 to X-6, merging |
| Unchanged gates | G13 open; ING-004 Partially implemented; CA-DEC-006 and CA-DEC-009 Proposed; every CA-MS-04 and CA-MS-05 security and operational gate, including G11 and G12 |

## <a id="baseline"></a>1. Baseline verification

Verified before any change: `origin/main` is `464624d`, a normal merge commit with parents `72193a6` and `53b815c`, tree `667ff30…`; push run 49974501708 on it succeeded; the working tree was clean. The documentation-only reconciliation of the PR #61 integration is on PR #62 (branch `docs/ca-ms-05-pr61-integration-record`), separate from this PR.

## <a id="preflight"></a>2. Architectural preflight

Reviewed: [MASTER-ROADMAP](../../product/MASTER-ROADMAP.md#ca-ms-06), [FEATURE-CATALOG](../../product/FEATURE-CATALOG.md), [TRACEABILITY](../../product/TRACEABILITY.md), [PRODUCT-REQUIREMENTS](../../product/PRODUCT-REQUIREMENTS.md), [PROVIDER-INTEGRATION-ARCHITECTURE](../../product/PROVIDER-INTEGRATION-ARCHITECTURE.md), [PROVIDER-COVERAGE](../../product/PROVIDER-COVERAGE.md), [UNIVERSAL-RESOURCE-MODEL](../../product/UNIVERSAL-RESOURCE-MODEL.md), [PLATFORM-ARCHITECTURE](../../product/PLATFORM-ARCHITECTURE.md), [SECURITY-ARCHITECTURE](../../product/SECURITY-ARCHITECTURE.md), [VALIDATION-STRATEGY](../../product/VALIDATION-STRATEGY.md), the CA-MS-03, CA-MS-04 and CA-MS-05 records, and the owner decisions CA-OD-001 (AWS first), CA-OD-006 (sandbox accounts by separate GO, layered spending controls), CA-PAD-003 (dependency framework only, nothing admitted), CA-PAD-008 (out-of-process adapters behind a versioned protocol) and CA-PAD-009 (federated, short-lived, per-job credentials; no long-lived keys).

### 2.1 Reusable platform components (inventory)

| Component | Where | Reused as is? | Finding |
|---|---|---|---|
| Adapter protocol 0.2 (manifest, job, result, changes, relationships, diagnostics) | `core/protocol_v2.py` | Yes, unchanged | Provider-neutral apart from naming: a job without sub-scopes is called `cluster` scope and needs a trusted `ClusterGrant`. An AWS account-and-region binding fits that rule exactly (§5.2). Changes carry **no actor and no time interval** (§8, P-1) |
| Resource type registry 0.2 (drop-only sensitive handling) | `core/registry.py` | Yes, unchanged | A new registry **document** under the existing `ca-resource-registry/0.2` contract; no contract change |
| Identity (`car:`) and trusted bindings | `core/identity.py` | Yes, unchanged | `car:aws:aws:<account>/<region>:<type>:<id>`; scope only from the binding. The CA-MS-03 synthetic registry already carried `aws.ec2.instance` vectors |
| Synthetic registry 0.1 AWS entries | `core/vectors/ca-resource-registry-0.1-synthetic.json` | Not used by the adapter, unchanged | Declares `aws.ec2.instance` and `aws.s3.bucket` without relationships or health; kept as historical vectors |
| Provider profile interface | `protocol_v2.ProviderProfile` | Yes | AWS profile implements `conforms` and `derive`; binding-scoped region check added through an optional `for_binding` hook (§6.3) |
| Worker runtime: fixed entry points, separate process, bounded I/O, controlled environment | `worker/runtime.py` | Yes | Nine `aws-ec2-fixture-*` entries added to the approved table; no mechanism changed |
| Isolation prototype (CA-MS-04 P3/P4) | `worker/isolation.py` | Yes, unchanged | Reads the whole `worker/adapters` directory; the new package needs no policy change |
| Job processing, retry budget, final versus retryable failures | `app/platform_worker.py`, `app/scheduler.py` | Yes | Provider-neutral; one optional binding hook added (§6.3) |
| Queue, outbox, identities, RLS tenancy | `db/queue.py`, `db/tenancy.py`, migrations 0011 to 0014 | Yes, unchanged | `provider_binding.provider` accepts `aws`; no migration |
| Strict decoding lessons (PD-7, G13-F3/F5/F6) | `contracts`, `k8s_watch_recording` | Pattern reused | Strict JSON, identifiers type-checked before any use as keys, typed refusals |
| Supply-chain and layer checks | `tools/supply_chain` | Yes, unchanged | `app` may import `worker`; the adapter package imports only the standard library |

### 2.2 Prerequisites still blocking live AWS integration (not waived)

| Prerequisite | Source | State |
|---|---|---|
| AU4 Labs AWS sandbox account(s), with owner, spending ceiling and layered controls, activated by a separate GO | CA-OD-006, CA-PRQ-ENB-007, EVL-008 | **Blocked**: no account exists; proposal in §10 |
| SDK or signing client admitted under the dependency framework | CA-PAD-003 | **Blocked**: assessment in §9, nothing admitted |
| Live credential broker: STS AssumeRole with external ID from a federated platform identity | CA-PAD-009, ING-002 | **Blocked**: contract and synthetic double only (§6.5) |
| Outbound network path for adapters (the isolation prototype denies sockets) | CA-MS-04 P3/P4, CA-PAD-008 | **Blocked**: needs an isolation design change under its own GO; not changed here |
| Formal security acceptance of adapters and isolation (D-01 and CA-MS-04 obligations) | CA-MS-04 | Outstanding |
| Real IAM permission tests (writes and secret reads denied for the adapter identity) | PSEC-002 | **Blocked** on the sandbox |
| Actor and interval representation for change evidence | ING-008 | **Blocked** on protocol 0.2 (proposal P-1, §8) |
| Durable operations (G11, G12) | CA-MS-05 | Unchanged, outstanding |

## <a id="features"></a>3. Feature-by-feature plan and status

Acceptance criteria are those of [TRACEABILITY](../../product/TRACEABILITY.md); statuses below are proposals for the owner. The [FEATURE-CATALOG](../../product/FEATURE-CATALOG.md) rows are **not changed** by this PR.

| Feature | Acceptance criterion (TRACEABILITY) | Security implications | Evidence required | Receiving gates | This stage | Proposed status |
|---|---|---|---|---|---|---|
| CA-FEAT-EVL-008 Sandbox account harness (V3) | Synthetic workloads in AU4 Labs accounts activated by a separate GO; budgets, alerts, quotas, region, service and size limits, tagging, automated cleanup and daily cost monitoring in place and tested before the first workload | Spending and blast-radius risk (CA-PRISK-023); no customer data | Demonstration; inspection of spending controls; cleanup test | Sandbox activation GO | Requirements proposal only (§10) | Proposed (unchanged) |
| CA-FEAT-ING-002 Credential broker | Credentials minted per job and scope, expire with the job; none stored in the core database | PTB-2 to PTB-3 crossing; external ID protection; no long-lived keys; no credential in evidence or diagnostics | Test (V1, V3) | Live STS design and security review; sandbox | Internal contract and synthetic double, V1 tests (§6.5); no live exchange | Proposed (V1 contract only) |
| CA-FEAT-ING-007 AWS adapter, MVP categories | MVP categories at C1 to C3 in sandbox accounts; allowlist excludes secret-returning reads | Read allowlist; projection; adapter isolation; host-side validation | V2, V3 | Sandbox, SDK admission, isolation network design | Compute (EC2) plus network relationship targets implemented against synthetic fixtures (V1, V2) | Partially implemented (synthetic fixtures only), pending owner classification |
| CA-FEAT-ING-008 AWS change events and actors | Changes with intervals and actors; delivery delay recorded as a gap | CloudTrail records hold identities, IPs and request parameters (personal and secret data) | V2, V3 | Protocol proposal P-1; sandbox | CloudTrail LookupEvents synthetic evidence as observed changes; delay recorded as `continuity_gap`; **actors and intervals not representable** | Partially implemented (synthetic, no actors), pending owner classification |
| CA-FEAT-PSEC-002 Adapter permission tests in sandbox | Writes and secret reads denied for every adapter identity | Least privilege | Test (V3) | Sandbox, live broker | Synthetic representation tests only (§6.2): **not IAM tests**; least-privilege template prepared | Proposed (unchanged) |

## <a id="categories"></a>4. AWS MVP resource categories (plan)

Planning a category does not implement or verify it. Only the compute row's EC2 instance part (with network types as relationship targets) is implemented, against synthetic fixtures. Operations are AWS API read actions; each needs its own allowlist entry, projection, fixture set and review before implementation.

| Category | Resource types (planned) | Candidate read-only operations | Identity and scope | Pagination and throttling | Health signals | Change history | Relationships | Projection rules | Forbidden operations | Known limitations |
|---|---|---|---|---|---|---|---|---|---|---|
| Compute | EC2 instance (**implemented, synthetic**), Auto Scaling group, launch template (metadata) | `ec2:DescribeInstances`, `ec2:DescribeInstanceStatus` (**implemented**), `autoscaling:DescribeAutoScalingGroups`, `ec2:DescribeLaunchTemplates` | Account and region binding; `InstanceId`, ASG name plus ARN generation | `NextToken`, `MaxResults`; EC2 request throttling (`RequestLimitExceeded`) | Instance and system status checks; ASG instance health | CloudTrail management events | Subnet, VPC, security groups, ASG membership | No tags, user data, key names, IPs, IAM ARNs, launch-template user data | `GetPasswordData`, `DescribeInstanceAttribute` (userData), `GetConsoleOutput`, `GetLaunchTemplateData`, all writes | Status checks are not application health; stopped instances have none |
| Containers and managed Kubernetes | EKS cluster, node group; ECS cluster, service | `eks:ListClusters`, `eks:DescribeCluster`, `eks:ListNodegroups`, `ecs:ListClusters`, `ecs:DescribeServices` | Cluster ARN; ECS service ARN | Per-service tokens; describe calls are per resource (fan-out bounded) | EKS cluster status, ECS deployment and running counts | CloudTrail | Cluster to subnets, security groups, node roles (ARN only) | No cluster CA data, no kubeconfig, no task-definition environment | `eks:DescribeCluster` certificate data must be dropped; `ecs:DescribeTaskDefinition` environment values excluded; writes | In-cluster objects stay with the Kubernetes adapter (G13 still gates real clusters) |
| Serverless | Lambda function | `lambda:ListFunctions`, `lambda:GetFunctionConfiguration` | Function ARN | `Marker` pagination; Lambda control-plane throttling | Function state, last update status | CloudTrail | Function to VPC subnets and security groups, execution role (ARN) | Environment variables **dropped** (secrets); no code location | `lambda:GetFunction` (code URL), `GetFunctionConfiguration` environment values, writes | Invocation health needs CloudWatch (REL-5) |
| Networking | VPC, subnet, security group (**implemented as relationship targets, synthetic**), route table, NAT gateway, peering | `ec2:DescribeVpcs`, `DescribeSubnets`, `DescribeSecurityGroups` (**implemented**), `DescribeRouteTables`, `DescribeNatGateways`, `DescribeVpcPeeringConnections` | IDs within account and region | `NextToken` | NAT gateway and peering state | CloudTrail | Subnet to VPC, routes to targets | Security-group rules excluded in this slice (posture, C5); descriptions excluded | Writes | Rules and reachability analysis not planned for C1 to C3 |
| Load balancing | ALB/NLB, target group, listener | `elasticloadbalancing:DescribeLoadBalancers`, `DescribeTargetGroups`, `DescribeTargetHealth`, `DescribeListeners` | ARN | `Marker`; ELB API throttling | Target health | CloudTrail | LB to subnets, security groups, targets | No certificates' private data; listener rules summarized | Writes | Classic ELB out of scope |
| Storage metadata | S3 bucket, EBS volume, EFS file system | `s3:ListAllMyBuckets`, `s3:GetBucketLocation`, `ec2:DescribeVolumes`, `elasticfilesystem:DescribeFileSystems` | Bucket name plus creation-date generation (name-based identity already in the CA-MS-03 vectors); volume ID | S3 global listing then per-bucket region; EC2 tokens | Volume state; EFS lifecycle state | CloudTrail management events only (data events are not planned) | Volume to instance attachment | **Never object listing or object reads**; bucket policies excluded | `s3:GetObject`, `s3:ListBucket` (object keys), `GetBucketPolicy` content, writes | Data-plane changes are not observed |
| Managed databases | RDS instance and cluster (Aurora), DynamoDB table, ElastiCache cluster | `rds:DescribeDBInstances`, `DescribeDBClusters`, `dynamodb:ListTables`, `DescribeTable`, `elasticache:DescribeCacheClusters` | ARN | `Marker` / `ExclusiveStartTableName` | DB instance status, cluster status | CloudTrail; RDS events later | DB to subnets, security groups, parameter groups | No master user secret ARN values, no endpoints' credentials, no item data | `rds:DownloadDBLogFilePortion`, `dynamodb:Scan`/`GetItem`/`Query`, writes | Performance and storage metrics need CloudWatch |
| Identity metadata | IAM role, policy (metadata) | `iam:ListRoles`, `iam:ListPolicies`, `iam:GetPolicyVersion` (document digest review needed) | Role and policy ARN (global service) | `Marker`; IAM is global and rate limited | None | CloudTrail (global events in us-east-1) | Role to attached policies; instance profile to role | Trust and permission documents need a review before any projection; **no credential reports, no access-key data** | `iam:GenerateCredentialReport`, `GetCredentialReport`, `ListAccessKeys` details, `CreateAccessKey`, writes | Global service versus regional binding needs a scope decision |

## <a id="slice"></a>5. Implemented: first synthetic vertical slice

| Item | Value |
|---|---|
| Registry | [`ca-resource-registry-0.2-aws-ec2.json`](../../../src/cloud_autopsy/core/vectors/ca-resource-registry-0.2-aws-ec2.json), `aws-ec2-registry`, digest `…abcd2b9f…`, existing contract `ca-resource-registry/0.2` (sensitive fields dropped) |
| Manifest | [`aws-ec2-adapter-manifest-0.2.json`](../../../src/cloud_autopsy/core/vectors/aws-ec2-adapter-manifest-0.2.json), `aws-ec2` `0.1.0`, digest `…cf9a19fd…`, existing protocol `ca-adapter-protocol/0.2`, dependencies `python-stdlib` only |
| Types | `aws.ec2.instance` (compute: inventory, health, change events), `aws.ec2.vpc`, `aws.ec2.subnet`, `aws.ec2.securityGroup` (network: inventory, relationship targets) |
| Operations | `ec2:DescribeInstances`, `ec2:DescribeInstanceStatus`, `ec2:DescribeVpcs`, `ec2:DescribeSubnets`, `ec2:DescribeSecurityGroups`, `cloudtrail:LookupEvents`. Nothing else is representable (§6.2) |
| Relationships | `in_subnet`, `in_vpc`, `uses_security_group` (instance); `in_vpc` (subnet, security group). Basis `declared`; structural only, never connectivity or causal evidence |
| Adapter | [`worker/adapters/aws_adapter`](../../../src/cloud_autopsy/worker/adapters/aws_adapter/adapter.py) (standard library only) and entry script `aws_ec2_adapter.py` |
| Platform profile | [`app/aws_profile.py`](../../../src/cloud_autopsy/app/aws_profile.py): pinned digests, projection allowlist, binding-region check, edge derivation, least-privilege template |
| Transport | Deterministic fixture transport only; 16 generated fixtures (17 after Stage 1) ([`tools/aws_fixtures.py`](../../../tools/aws_fixtures.py)), checked against the generator by a test. Fixture bodies are SDK-shaped JSON, **not** the EC2 Query/XML or CloudTrail wire protocols, and no request is signed |
| Runtime | `aws-ec2-fixture-<name>` entry points for nine fixtures |
| Persistence | Existing queue, outbox and `resource_identity` contracts through `platform_worker.process_one`; no migration |
| Credential broker | [`app/credential_broker.py`](../../../src/cloud_autopsy/app/credential_broker.py): contract and synthetic double only |

### 5.1 Projection (what may leave the adapter)

| Type | Projected fields | Dropped (counted in `fields_dropped`) |
|---|---|---|
| Instance | `InstanceId`, `InstanceType`, `State.Name`, `Placement.AvailabilityZone`, `LaunchTime`, `SubnetId`, `VpcId`, `SecurityGroups[].GroupId`, `StatusChecks.{InstanceStatus,SystemStatus}` | Tags, user data, key name, private and public IPs, IAM instance profile ARN, network interfaces, block devices, security-group names, reservation owner (used only for the account check) |
| VPC | `VpcId`, `CidrBlock`, `State`, `IsDefault` | Tags, DHCP options, tenancy, owner |
| Subnet | `SubnetId`, `VpcId`, `CidrBlock`, `AvailabilityZone`, `State` | ARN, flags, owner |
| Security group | `GroupId`, `GroupName`, `VpcId` | Rules (`IpPermissions`), descriptions, owner |
| CloudTrail event | Nothing is kept as data: only the instance identifier of an accepted change | `CloudTrailEvent` (user identity, source IP, request and response parameters), username, access key ID |

### 5.2 Design decisions inside the existing contracts

1. **Scope.** An AWS binding is one account and one region (`scope = [account, region]`, no sub-scopes). Protocol 0.2 calls a job without sub-scopes a `cluster` job and requires a trusted `ClusterGrant`; the AWS manifest declares only `cluster`. The term is Kubernetes-flavoured but the rule (an explicit trusted grant per binding and types) is what an account-level scope needs. Recorded as a naming limitation, not changed.
2. **Health.** Status checks come from a second read (`DescribeInstanceStatus`) and are attached to the instance projection. Missing evidence is `unknown`; `unknown` is never treated as healthy. A failed status read is a gap of the instance stream, so the stream loses coverage although the inventory is complete (protocol 0.2 gaps are per type). Conservative by design.
3. **Change history.** `cloudtrail_lookup_events` is the manifest's event source; changes are `observed` and allowed only in `watch` jobs. Because LookupEvents gives no continuity proof and delivers with a delay, every watch job reports `continuity_gap` for instances and never claims `event_continuity`; a result with no events is still partial.
4. **Deletion.** No inferred change is ever produced. *Stage 0 wording:* a `TerminateInstances` event is an observed deletion only when the call did not fail (`errorCode` absent); the listing is kept as listed. **Corrected in Stage 1 (AWS-GPT-002):** an accepted `TerminateInstances` call is `modified` (termination started), never `deleted` ([Stage 1 corrections](stage1-review-corrections.md) §3).
5. **Account and region.** Inside the adapter: owner account and availability zone are checked against the job's scope. On the platform: identities come only from the trusted binding, the projection carries no account-bearing field, and the bound profile rejects zones outside the binding's region.

## <a id="integrity"></a>6. Evidence integrity, failure handling and security controls

### 6.1 Failure handling (GO §8)

| Case | Behaviour | Test (tests/app/test_ca_ms06_aws_adapter.py unless stated) |
|---|---|---|
| Duplicate JSON keys, NaN/Infinity, non-object, invalid UTF-8, truncated body | `invalid_response`; nothing from the listing | `test_strict_response_decoding` |
| Malformed identifiers (wrong prefix, wrong length, upper-case, empty) | Item refused (`id_invalid`), stream `invalid_response` | `test_unhashable_and_malformed_identifiers_are_refused_without_a_crash`, `test_invalid_items_scenario` |
| Unhashable identity fields (list, object) and int, bool, null, missing | Type-checked before any key use; refused, no crash | same |
| Account mismatch (reservation or object owner) | Refused (`account_mismatch`) | `test_account_and_region_mismatches_are_refused`, `test_identities_come_from_the_binding_only` |
| Region mismatch | Refused in the adapter; rejected by the bound platform profile | `test_account_and_region_mismatches_are_refused`, `test_platform_profile_rejects_out_of_region_zones_and_unbound_bindings` |
| Duplicate resources | Identical: counted once (`duplicates`); conflicting: all withheld, `invalid_response`; duplicate identities in a result are rejected by the platform | `test_invalid_items_scenario` |
| Malformed pagination token | `invalid_response` | `test_pagination_tokens` |
| Repeated pagination token | `invalid_response` (loop stopped) | `test_pagination_tokens` |
| Expired pagination state | One restart (`list_restarts`), then `resource_version_expired` | `test_pagination_tokens` |
| Too many pages | `limit_reached` after `MAX_PAGES` requests | `test_page_count_is_bounded` |
| Throttling and Retry-After | Bounded retries with backoff and a validated, capped hint; `throttled` on exhaustion; `retry_after_ms` reported and used by the queue | `test_throttling_retries_with_retry_after_then_succeeds`, `test_retry_after_values_are_bounded_and_validated`, integration test |
| Retry-budget exhaustion | Attempts and runtime budget both bound retries; the queue's retry budget applies across jobs | `test_retry_budget_is_bounded`, integration test |
| Server errors, transport failures | `api_unavailable`, `timeout` after bounded retries | `test_server_errors_and_transport_failures` |
| Partial responses (page without items) | Listing withheld, `invalid_response` | `test_partial_pages_and_missing_item_arrays` |
| Permission denial | `permission_denied`, never retried; final job failure `acquisition_not_authorized` | `test_partial_permission_and_unsupported_types`, integration test |
| Missing provider evidence (no status, no events) | Health `unknown`; no events is not "no change" (`continuity_gap` stays) | `test_health_signals_and_unknown_is_never_healthy`, `test_no_events_is_not_evidence_of_no_change` |
| Invalid timestamps (launch time, event time) | Item or event refused, `invalid_response` | `test_invalid_items_scenario`, `test_invalid_cloudtrail_evidence` |
| Unordered or duplicated CloudTrail events | Sorted by time and event ID; inversions counted (`ordering_anomalies`); duplicates counted; conflicting duplicates withheld | `test_invalid_cloudtrail_evidence`, `test_cloudtrail_changes_are_observed_ordered_and_never_continuous` |
| Failed and read-only calls in CloudTrail | Not changes | `test_cloudtrail_changes_are_observed_ordered_and_never_continuous` |
| Duplicate job delivery | Idempotency key gives one job; re-delivery after lease expiry re-runs at least once and records no new identities | `tests/integration/test_ca_ms06_aws_db.py::test_duplicate_delivery_and_redelivery_are_idempotent` |
| Oversized responses and results | Response over 256 KiB: `limit_reached`; result over the job limit: changes dropped first, then a failed `limit_reached` result; a result the job cannot hold is rejected by the platform | `test_strict_response_decoding`, `test_output_limits` |
| Sensitive-data projection | Planted values in tags, user data, IPs, ARNs, CloudTrail identities and parameters never appear in any result; any extra field rejects the result | `test_planted_sensitive_values_never_reach_any_result`, `test_fields_outside_the_projection_reject_the_whole_result` |
| Cross-tenant acquisition | Job and result refused for another tenant, binding or account; the worker sees only its tenant's jobs (RLS) | `TenancyTests`, integration `test_cross_tenant_and_missing_grant_or_profile_are_refused` |

### 6.2 Security verification (GO §9), synthetic representation only

| Claim | Evidence |
|---|---|
| Only approved reads can be represented | Manifest operations equal the six-entry catalogue; every registry operation is in it; the adapter's caller refuses anything else before the transport (`test_only_approved_read_operations_are_represented`, `test_the_adapter_never_calls_an_operation_outside_the_job`) |
| Writes refused | A manifest adding `ec2_terminate_instances` and similar is refused by the decoder; a changed registry is not the approved digest (`test_write_and_secret_returning_operations_are_refused_by_the_manifest_decoder`, `test_a_changed_registry_or_manifest_is_not_approved`) |
| Secret-returning reads refused | `GetPasswordData`, `DescribeInstanceAttribute`, Secrets Manager and SSM parameter reads are in `FORBIDDEN_ACTIONS`, absent from manifest, template and broker; the broker refuses them (`test_forbidden_actions_are_refused`) |
| Unrelated accounts and regions refused | §6.1 rows |
| Malformed provider responses fail safely | §6.1 rows; no exception escapes the adapter for any fixture |
| Raw sensitive values cannot enter persisted evidence | Projection plus profile allowlist; integration test checks the persisted event payload |
| Isolation and host-side validation remain effective | Same runtime path and validator; the isolation run is executed where the host provides the mechanisms and reported as skipped otherwise (`test_runs_unchanged_under_the_isolation_prototype`) |
| Kubernetes acquisition unchanged | All existing suites, the four collector kind jobs and `k8s-adapter-kind`; the Kubernetes profile has no `for_binding`, so its validation path is unchanged |

**These are synthetic tests of what the adapter, registry, manifest, profile and broker can represent. They are not real IAM authorization tests**; real denial of writes and secret reads for an AWS identity remains outstanding until a separately authorized sandbox validation (PSEC-002, V3).

### 6.3 Changes to existing files

| File | Change | Effect on existing behaviour |
|---|---|---|
| `worker/runtime.py` | Nine `aws-ec2-fixture-*` entries in the approved table (fixed script, fixed arguments) | None for existing entries; isolation, environment and limits unchanged |
| `app/platform_worker.py` | If a trusted profile has `for_binding`, the worker binds it to the job's trusted binding before decoding and validating (a misfitting binding is `binding_invalid`, final) | None for Kubernetes (its profile has no such method) |
| `core/protocol_v2.py` (Stage 1, AWS-GPT-003) | Three optional `ProviderProfile` restriction hooks (`admits_resource`, `admits_change`, `admits_coverage`) that can only narrow the generic checks; the AWS profile admits only full inventory projections from listing operations, identifier-only CloudTrail changes and `full_scan` coverage | None for Kubernetes: the defaults restrict nothing and its profile does not override them; protocol version, documents and error codes unchanged ([Stage 1 corrections](stage1-review-corrections.md) §4) |

### 6.4 Least-privilege permission template

[`aws-ec2-read-policy-template.json`](aws-ec2-read-policy-template.json): the six read actions, `Resource: *` (Describe and LookupEvents do not support resource-level permissions) and an `aws:RequestedRegion` condition filled in per binding. A design artefact for the sandbox stage: not deployed, not IAM-verified. A test keeps it equal to the manifest.

### 6.5 Credential broker contract (ING-002)

Per job and per adapter; tenant, binding, job, adapter and manifest digest must agree; actions are exactly the manifest permissions of the job's operations (a scan job gets no CloudTrail permission); write, secret-returning and non-Describe/Lookup actions refused; target role must be in the binding's account; external ID held only as an opaque `secretref:` reference; TTL within the STS session range sized from the job runtime; references are opaque, expire, can be revoked and never resolve for another job; `LiveBroker.issue` always refuses (`broker_live_exchange_unavailable`). Not wired into job processing in this stage: the synthetic adapter needs no credential. **Hardened in Stage 1:** exact operation-to-action mapping, a pinned manifest digest and adapter version, account and region scope, a job-authorization lifetime shorter than the STS session, and distinct references per issuance that revoke earlier ones ([Stage 1 corrections](stage1-review-corrections.md) §6).

## <a id="coverage"></a>7. AWS coverage matrix (staged)

Columns follow the GO: D designed; I implemented against synthetic fixtures; V internally verified within synthetic scope (V1 contract and unit tests, V2 recorded-response replay, plus the local PostgreSQL integration where stated); S sandbox verified; R independently reviewed; P production ready. **No cell is S, R or P.** [PROVIDER-COVERAGE](../../product/PROVIDER-COVERAGE.md) cells are not changed by this PR; any change there is an owner classification.

| Category | C1 inventory | C2 change history | C3 relationships | Health signal | Notes |
|---|---|---|---|---|---|
| Compute: EC2 instance | D, I, V (V1, V2, PostgreSQL) | D, I, V (observed CloudTrail changes, V1, V2); **actors and intervals Blocked** (P-1) | D, I, V (to subnet, VPC, security groups) | D, I, V (status checks; unknown explicit) | S Blocked (sandbox) |
| Compute: Auto Scaling, launch templates | D | D | D | D | Not implemented |
| Networking: VPC, subnet, security group | D, I, V (relationship targets and inventory) | Not implemented (no event mapping) | D, I, V (subnet and group to VPC) | — | Rules, routes, NAT, peering not implemented |
| Containers and managed Kubernetes | D | D | D | D | Not implemented |
| Serverless | D | D | D | D | Not implemented |
| Load balancing | D | D | D | D | Not implemented |
| Storage metadata | D | D | D | D | Not implemented; data plane Unsupported |
| Managed databases | D | D | D | D | Not implemented |
| Identity metadata | D | D | D | — | Not implemented; credential data Unsupported (never) |
| Secrets values, object contents, database items | Unsupported (never read) | — | — | — | Excluded by design |

Outstanding for ING-007 and ING-008: C1 to C3 for the seven unimplemented categories; V3 (sandbox) for every category; V4 (development-set evaluation of AWS-sourced evidence) for every category; actor attribution.

## <a id="limitations"></a>8. Remaining architectural limitations and smallest proposals

| ID | Limitation | Smallest justified proposal (not implemented) |
|---|---|---|
| P-1 | Protocol 0.2 changes carry no actor and no time interval, so ING-008 ("changes with intervals and actors") cannot be met | Additive `ca-adapter-protocol/0.3` change fields: `interval {not_before, not_after}` and `actor {kind, principal_ref, attribution: provider_recorded}` with principal values projected (no access keys, no source IPs) and a review of personal-data handling. Needs a protocol GO; 0.2 stays accepted unchanged. **Stage 1:** direction approved for design; proposal [CA-DEC-010](../../architecture/adr/CA-DEC-010.md) (Proposed, not implemented) |
| P-2 | Gaps are per type, so a failed health read withholds inventory coverage | Per-capability coverage in a future protocol version; until then the conservative behaviour stays. **Stage 1:** assessed in CA-DEC-010 as a separately approvable section of 0.3 |
| P-3 | `cluster` scope naming for account-and-region jobs | Documentation alias only; no contract change proposed |
| P-4 | No live transport: SigV4 signing, EC2 Query/XML parsing, endpoints, retries against real throttling | SDK or stdlib client under CA-PAD-003 (§9) plus an isolation design for outbound HTTPS to allowlisted AWS endpoints only |
| P-5 | Persistence keeps identities and event summaries only (no resource snapshots, attributes or edges) | Resource snapshots, change records and edges belong to CA-MS-08 (URM-003 to URM-005) |
| P-6 | CloudTrail LookupEvents is rate limited and returns management events only, with delay | For production: an organization trail to an S3 location with EventBridge notification, read through its own reviewed operations; data events out of scope |
| P-7 | Region-scoped binding versus global services (IAM, S3 listing) | Scope decision before the identity-metadata and storage categories. **Update 2027-01-01:** decided for S3 by the owner (partition and owning account; no creation-date generation), see the [Stage 3B design](../../architecture/protocol-0.3/aws-stage3b-s3-design.md). IAM stays open |

## <a id="sdk"></a>9. SDK dependency assessment (for later approval; nothing admitted)

**Stage 1:** superseded by the focused botocore admission proposal with exact candidate versions, hashes and controls, and by the outbound transport comparison ([Stage 1 corrections](stage1-review-corrections.md) §8). Nothing is admitted.

| Option | Packages (all would be new runtime dependencies of the adapter process only) | Licences | For | Against |
|---|---|---|---|---|
| A. `boto3` | `boto3`, `botocore`, `s3transfer`, `jmespath`, `python-dateutil`, `urllib3`, `six` (through `python-dateutil`) | Apache-2.0 (`boto3`, `botocore`, `s3transfer`); MIT (`jmespath`, `urllib3`, `six`); Apache-2.0 or BSD-3-Clause dual (`python-dateutil`) | Official; signing, retries, pagination, endpoint resolution | Largest surface; `s3transfer` not needed |
| B. `botocore` only (**recommended for review**) | `botocore`, `jmespath`, `python-dateutil`, `urllib3`, `six` | As above | Same signing, protocol and pagination code without the resource layer | Still a large data package (service models); frequent releases |
| C. Standard-library client | None (hand-written SigV4, Query/XML and JSON protocols) | — | No supply-chain addition | Signing and protocol bugs; maintenance per service; CA-PAD-003 lists this as high effort |

Admission requirements before any use (CA-PAD-003, CA-P2-001/D6): exact versions chosen at admission time and hash-locked; SBOM entries; licence review; advisory scanning; confinement to the adapter process role with a per-tier import allowlist (the `worker` layer rule and the supply-chain check must be extended explicitly); `python-dateutil` is already pinned in the database test environment but is **not** admitted for adapters; no SDK credential chain may be used (credentials only from the broker, never from environment variables, shared files or instance metadata, which the SDK would otherwise search by default); retries configured so the platform's retry budget stays authoritative. Exact versions are deliberately not chosen here: they must be read from the index at admission and reviewed then.

## <a id="sandbox"></a>10. Proposed sandbox account and spending controls (not activated)

Per CA-OD-006 and CA-PRQ-ENB-007, for a future activation GO, which must name the account, owner and ceiling:

1. A dedicated AU4 Labs AWS account in its own organizational unit; no customer data; synthetic workloads only; no production credentials.
2. Service control policies: allowed regions (one, for example `us-east-1`); allowed services (EC2, VPC, CloudTrail, plus each later category); denied instance types above a small size; denied purchases of reservations and savings plans; denied disabling of CloudTrail and budgets.
3. Service quotas lowered where supported (running on-demand instances, EBS storage, elastic IPs).
4. AWS Budgets with alerts at 50, 80 and 100 percent of a named monthly ceiling, plus a budget action that applies a deny policy at 100 percent; budgets lag billing data and are not a hard limit (CA-PRISK-023).
5. Mandatory tags (`ca:owner`, `ca:expires`, `ca:run-id`) enforced by policy; a scheduled cleanup removing expired or untagged resources; teardown after each test run.
6. Daily cost review by a named owner; a documented manual shutdown procedure (close or suspend workloads, revoke roles).
7. Adapter identity: a role assumable only through the broker's federated identity with an external ID, carrying exactly the template's actions; a separate deny-test identity for PSEC-002.
8. CloudTrail organization trail retained for the evaluation of ING-008; no data events.

## <a id="verification"></a>11. Verification

Local (Windows, Python 3.13; PostgreSQL and kind run only in CI) and CI results for the final head are recorded in the draft PR description, so this record does not change after the last run. New tests: `tests/app/test_ca_ms06_aws_adapter.py` (50 tests at Stage 0, 73 after the Stage 1 corrections; the isolation test is skipped where the host lacks the mechanisms and is not counted as passed) and `tests/integration/test_ca_ms06_aws_db.py` (6 tests, CI PostgreSQL).

## <a id="preservation"></a>12. Preservation

Unchanged: the six historical replay digests, the 147 deterministic collector outputs, the historical recordings (`examples/`), the archived evaluation evidence, migrations 0001 to 0014 (no new migration), contract and rule profiles, `core/protocol.py`, `core/protocol_v2.py` (Stage 1: additive optional hooks only, see §6.3), `core/registry.py`, `core/identity.py` and every existing vector, the Kubernetes adapter package and profile, the collector, the shared acquisition copy, the isolation launcher, workflows and required checks, candidate `7796c08` and its manifest, PR #14, T1 to T7, S1 to S2, the D12 lock, the 160 catalog entries, CA-DEC-001 to 009 (006 and 009 Proposed). G13 stays open (G13-F7, R-B, the seven matrix entries, replay-to-matrix agreement, R-E, the R-A to R-F review, CA-DEC-009 acceptance, G13 closure and the ING-004 review are outstanding and not touched); ING-004 stays Partially implemented. No High or Critical risk is accepted.

## <a id="next"></a>13. Recommended next AWS stage (separate GO)

1. Owner classification of ING-007 and ING-008 for this stage; decision on proposal P-1 (actors and intervals).
2. Synthetic stage 2: compute remainder (Auto Scaling), load balancing and managed databases on the same pattern, then storage metadata and Lambda; still fixtures only.
3. SDK admission decision (§9) and the isolation design for outbound HTTPS, each under its own GO.
4. Sandbox activation GO (§10), then V3 for the implemented categories and the first real IAM permission tests (PSEC-002).
