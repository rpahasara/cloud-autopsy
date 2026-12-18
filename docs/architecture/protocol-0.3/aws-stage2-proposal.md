# AWS Stage 2: proposed resource expansion (receiving plan)

**Update 2026-12-18:** implemented synthetically under the "WP4-A Controlled Integration and AWS Stage 2 Synthetic Implementation GO" (draft pull request, not integrated). Where the implementation differs from this plan, the [implementation record](aws-stage2-implementation.md) governs. The text below is kept as the plan that was authorized.

**Original status: PROPOSED, NOT STARTED, NOT AUTHORIZED FOR IMPLEMENTATION.** Prepared under the "CA-MS-06 — WP4-A Final Integration Readiness" GO (2026-12-18), section 9. It needs its own GO. It builds on the [WP4-A implementation](wp4a-implementation.md) and on its [Stage 2 receiving requirements](wp4a-implementation.md#stage2). Nothing here is provider-specialist, security or privacy approval. Provider facts come from the official AWS API references, read 2026-12-18. Where those references are silent, this document says so instead of assuming.

## <a id="scope"></a>1. Proposed scope

| # | Type (proposed registry name) | Native type | Service |
|---|---|---|---|
| 1 | `aws.autoscaling.group` | `AWS::AutoScaling::AutoScalingGroup` | EC2 Auto Scaling |
| 2 | `aws.elbv2.loadBalancer` | `AWS::ElasticLoadBalancingV2::LoadBalancer` | Elastic Load Balancing v2 |
| 3 | `aws.elbv2.targetGroup` | `AWS::ElasticLoadBalancingV2::TargetGroup` | Elastic Load Balancing v2 |
| 4 | `aws.rds.dbInstance` | `AWS::RDS::DBInstance` | Amazon RDS |

Everything stays **synthetic, fixture-driven and in-process**, under `restricted-1`. There is no botocore, signing, STS, egress, sandbox, real account or runtime activation. Each type's coverage is declared per capability (P-2). A capability the provider evidence cannot support is declared `unsupported` in the manifest, never reported as complete.

## <a id="common"></a>2. Rules common to all four types

- **Scope.** One account and one region per job, as today. Every native ARN is parsed and must name the job's partition, region and account, or the item is refused (as in AWS-GPT-001). Names without ARNs are never used as cross-scope evidence.
- **CloudTrail scope rule (from WP4A-GPT-001).** For a `LookupEvents` resource, only `ResourceName` and `ResourceType` are documented, with no account or region.
  - An event resolves a resource only from an ARN in scope, or from a plain name under an explicitly stated, per-type synthetic assumption.
  - A resource named both in and out of scope is contested: no change, an `invalid_response` gap, and the event is kept.
  - Renamable resources (RDS) need an extra rule ([section 6](#rds)).
- **Deliveries (from WP4A-GPT-002).** Every identical delivery is reported and the host consolidates them. Changes cite the earliest delivery only.
- **Pagination.** Auto Scaling uses `NextToken` and `MaxRecords`; ELBv2 uses `Marker`/`NextMarker` and `PageSize`; RDS uses `Marker` and `MaxRecords`.
  - The reviewed `Caller` rules (repeated-token refusal, page limit, strict bodies) must apply to each token style.
  - The per-operation token field names become declared spec data, not code paths.
- **Throttling and denial.** The operation pages list no throttling error codes. The common-error references must be reviewed by a provider specialist before fixtures encode specific codes.
  - Until then, fixtures model generic throttling (HTTP 400 `Throttling`) and denial (`AccessDenied`), mapped to `throttled` and `permission_denied`.
  - No `Retry-After` header is assumed; the retry budget and backoff are the reviewed 0.2 ones.
- **Lifecycle.** Every CloudTrail call maps only to `added`, `modified` or `deleted` with effect `requested`. A failed call is an event with no change. A `deleted`/`observed_state` claim comes only from an explicit terminal state in a listing that the provider documents. No `transition_started` or `transitioned` effect is proposed for any type.
- **Privacy.** Allowlisted projections only. Tags, DNS names, endpoints, user names, secrets, key IDs, role ARNs, certificate ARNs, IP addresses and free-text descriptions are never projected. Actors stay withheld; the principal channel stays empty.

## <a id="asg"></a>3. EC2 Auto Scaling groups (`aws.autoscaling.group`)

| Item | Proposal |
|---|---|
| Native identity | `AutoScalingGroupARN` (the documented example ARN contains a UUID and the group name, so a recreated group gets a new identity). `AutoScalingGroupName` (1–255 characters) is an attribute. The API reference does not state the uniqueness scope; a specialist must confirm it |
| Scope | ARN partition, region and account equal to the job's |
| Read operations | `autoscaling:DescribeAutoScalingGroups` (`NextToken`, `MaxRecords` default 50, maximum 100; tag filters only, which are not used) |
| Permitted projection | `AutoScalingGroupName`, `AutoScalingGroupARN`, `MinSize`, `MaxSize`, `DesiredCapacity`, `CreatedTime`, `Status` (documented only for deletion in progress), `VPCZoneIdentifier` (subnet IDs), `TargetGroupARNs`, and `Instances[].{InstanceId, LifecycleState, HealthStatus}` |
| Forbidden fields | `Tags`, `ServiceLinkedRoleARN`, `LaunchTemplate`, `LaunchConfigurationName`, `MixedInstancesPolicy`, `Instances[].ImageId` and launch fields, `SuspendedProcesses`, `EnabledMetrics`, `WarmPoolConfiguration`, `Operator`, `TrafficSources` (until reviewed) |
| Inventory | `complete`/`full_scan` after a consistent paginated listing |
| Health | **`unsupported` for the group.** The group has no health field. Members report `HealthStatus`, but the documented text defines only Healthy and Unhealthy, with no full enumeration. Member health stays an attribute, never group health |
| Relationships | `in_subnet` → `aws.ec2.subnet` (many, from `VPCZoneIdentifier`); `has_member` → `aws.ec2.instance` (many, from `Instances`); `registers_with` → `aws.elbv2.targetGroup` (many, from `TargetGroupARNs`). Warm-pool instances need `DescribeWarmPool`: out of scope, recorded as a gap in the relationship evidence |
| CloudTrail mappings | `CreateAutoScalingGroup` added; `UpdateAutoScalingGroup`, `SetDesiredCapacity` modified; `DeleteAutoScalingGroup` deleted (the group shows a deletion status first, so the call is only a request). All `requested`. The event-name semantics come from the API actions; a specialist must confirm the CloudTrail resource forms |
| Unsupported | Health; scaling activities and policies; warm pools; launch templates |
| Pagination and throttling | `NextToken`; `InvalidNextToken` (400) is documented and maps to `invalid_response`. `ResourceContention` (500) is documented and maps to `api_unavailable` after the retry budget |

## <a id="elb"></a>4. ELBv2 load balancers (`aws.elbv2.loadBalancer`)

| Item | Proposal |
|---|---|
| Native identity | `LoadBalancerArn` (immutable); `LoadBalancerName` and `Type` (application, network, gateway) are attributes. The uniqueness scope is not stated in the API reference |
| Read operations | `elasticloadbalancing:DescribeLoadBalancers` (`Marker`/`NextMarker`, `PageSize` 1–400, no default stated; up to 20 ARNs per call, not used) |
| Permitted projection | `LoadBalancerArn`, `LoadBalancerName`, `Type`, `Scheme`, `State.Code`, `VpcId`, `AvailabilityZones[].{ZoneName, SubnetId}`, `SecurityGroups`, `CreatedTime`, `IpAddressType` |
| Forbidden fields | `DNSName`, `CanonicalHostedZoneId`, `CustomerOwnedIpv4Pool`, `IpamPools`, `AvailabilityZones[].LoadBalancerAddresses`, `State.Reason` (free text), tags (a separate API, never called), listener certificates |
| Inventory | `complete`/`full_scan` after a consistent listing |
| Health | `State.Code` as provider-recorded state. **The `LoadBalancerState` code list was not read in this preparation.** Until a specialist confirms it, health is `partial` with `invalid_response` for any code outside a reviewed allowlist, and never `complete` on an unrecognized code |
| Relationships | `in_vpc` → `aws.ec2.vpc` (one); `in_subnet` → `aws.ec2.subnet` (many); `uses_security_group` → `aws.ec2.securityGroup` (many). The load-balancer-to-target-group link comes from the target group side ([section 5](#tg)); listeners are out of scope |
| CloudTrail mappings | `CreateLoadBalancer` added; `SetSubnets`, `SetSecurityGroups`, `SetIpAddressType`, `ModifyLoadBalancerAttributes` modified; `DeleteLoadBalancer` deleted. All `requested` |
| Unsupported | Listeners and rules, attributes, access logs, certificates, tags |
| Pagination and throttling | `Marker`; `LoadBalancerNotFound` (400) is the only documented error and applies only to filtered requests, which are not made |

## <a id="tg"></a>5. Target groups (`aws.elbv2.targetGroup`)

| Item | Proposal |
|---|---|
| Native identity | `TargetGroupArn` (immutable); `TargetGroupName` and `TargetType` (instance, ip, lambda, alb) are attributes |
| Read operations | `elasticloadbalancing:DescribeTargetGroups` (`Marker`, `PageSize` 1–400). For health, `elasticloadbalancing:DescribeTargetHealth`: **one call per target group**, no pagination, `HealthUnavailable` (500) and `TargetGroupNotFound` (400) documented |
| Permitted projection | `TargetGroupArn`, `TargetGroupName`, `TargetType`, `Protocol`, `Port`, `VpcId`, `LoadBalancerArns`, `HealthCheckEnabled`, `HealthCheckProtocol`; per target, **instance targets only**: `Target.Id` (instance ID), `TargetHealth.State` and `TargetHealth.Reason` (both documented enumerations) |
| Forbidden fields | `HealthCheckPath`, `HealthCheckPort`, `Matcher`, `TargetHealth.Description` (free text); for `ip`, `lambda` and `alb` targets, the `Target.Id` (IP addresses, function and load balancer ARNs), which is counted and dropped |
| Inventory | `complete`/`full_scan` after a consistent listing |
| Health | From `DescribeTargetHealth`. States: initial, healthy, unhealthy, unhealthy.draining, unused, draining, unavailable. `complete` only when every listed group's call succeeded; otherwise `partial` with the failing reason. A new per-job cap on health calls is needed (one call per group): over the cap, `partial` with `limit_reached` |
| Relationships | `in_vpc` → `aws.ec2.vpc` (one); `attached_to` → `aws.elbv2.loadBalancer` (many from `LoadBalancerArns`; the reference says a group is used with only one load balancer, so more than one is refused as inconsistent until reviewed); `routes_to` → `aws.ec2.instance` (instance targets only) |
| CloudTrail mappings | `CreateTargetGroup` added; `ModifyTargetGroup`, `ModifyTargetGroupAttributes`, `RegisterTargets`, `DeregisterTargets` modified; `DeleteTargetGroup` deleted. All `requested` |
| Unsupported | Non-instance targets (identity), anomaly detection (`Include`), attributes |

## <a id="rds"></a>6. Amazon RDS DB instances (`aws.rds.dbInstance`)

| Item | Proposal |
|---|---|
| Native identity | `DbiResourceId`, documented as Region-unique and immutable. `DBInstanceIdentifier` can change (`ModifyDBInstance` can rename the instance), so it is an attribute only; `DBInstanceArn` is checked for scope. Owner decision D-S2-2 |
| Read operations | `rds:DescribeDBInstances` (`Marker`, `MaxRecords` 20–100, default 100). The reference notes it can also return Neptune and DocumentDB instances: only an allowlisted set of `Engine` values is projected, and others are counted and dropped (D-S2-3) |
| Permitted projection | `DbiResourceId`, `DBInstanceIdentifier`, `DBInstanceArn`, `DBInstanceClass`, `Engine`, `EngineVersion`, `DBInstanceStatus`, `AvailabilityZone`, `MultiAZ`, `DBSubnetGroup.{VpcId, Subnets[].SubnetIdentifier}`, `VpcSecurityGroups[].{VpcSecurityGroupId, Status}`, `InstanceCreateTime`, `DBClusterIdentifier` |
| Forbidden fields | `MasterUsername`, `Endpoint`, `ListenerEndpoint`, `MasterUserSecret`, `KmsKeyId`, `PerformanceInsightsKMSKeyId`, `MonitoringRoleArn`, `AssociatedRoles`, `CustomIamInstanceProfile`, `TdeCredentialArn`, `TagList`, `CertificateDetails`, `AwsBackupRecoveryPointArn`, `EnhancedMonitoringResourceArn`, and `PubliclyAccessible` (pending security review) |
| Inventory | `complete`/`full_scan` after a consistent listing |
| Health | **`unsupported` initially.** The API reference gives no `DBInstanceStatus` value list (it points to the user guide). It becomes a supported capability only after a specialist-reviewed status table exists |
| Relationships | `in_vpc` → `aws.ec2.vpc`; `in_subnet` → `aws.ec2.subnet` (many); `uses_security_group` → `aws.ec2.securityGroup` (many). Cluster membership (`DBClusterIdentifier`) is an attribute; clusters are not a Stage 2 type |
| CloudTrail mappings | `CreateDBInstance` added; `ModifyDBInstance`, `StartDBInstance`, `StopDBInstance`, `RebootDBInstance` modified; `DeleteDBInstance` deleted. All `requested`. **Rename:** an event naming an identifier cannot be bound to an immutable `DbiResourceId` without further evidence, so such references stay unresolved (event kept, zero changes) unless an in-scope ARN or a reviewed rule resolves them |
| Unsupported | Health (initially), clusters, snapshots, parameter and option groups, Performance Insights, read-replica topology |

## <a id="evolution"></a>7. Manifest and registry evolution

- **Existing pins stay byte-identical:** the 0.2 and 0.3 AWS EC2 manifests, `aws-ec2-registry` and every digest pinned in code. Stage 2 never edits them.
- **New, separately identifiable documents.** Owner decision D-S2-1; recommendation:
  - Registry: `ca-resource-registry-0.2-aws-stage2.json`, `registry_id` `aws-stage2-registry`. It holds the four existing EC2 types byte-identically plus the four new ones, under a new pinned digest.
  - Manifest: `aws-ec2-adapter-manifest-0.3-stage2.json`, same `adapter_id` (`aws-ec2`, for binding continuity), new `adapter_version` `0.2.0`, new pinned digest.
  - This also delivers the separate 0.3 adapter version that WP4-A recommends before any activation.
- **New permissions:** `autoscaling:DescribeAutoScalingGroups`, `elasticloadbalancing:DescribeLoadBalancers`, `elasticloadbalancing:DescribeTargetGroups`, `elasticloadbalancing:DescribeTargetHealth`, `rds:DescribeDBInstances`. CloudTrail reads stay `cloudtrail:LookupEvents`. No write permission is proposed.
- **Evidence source:** a new reviewed projection (for example `aws.cloudtrail.stage2/0.1`) with a per-service event-source allowlist (`autoscaling.amazonaws.com`, `elasticloadbalancing.amazonaws.com`, `rds.amazonaws.com`) and the change tables above, in a new trusted profile version. The `aws.cloudtrail.ec2/0.1` projection is unchanged.
- **Capabilities:** declared per type, with `unsupported` for ASG health and (initially) RDS health.
- **Sensitive fields:** listed per type in the manifest, in addition to the registry `drop` handling.

## <a id="fixtures"></a>8. Synthetic fixture requirements

- A new, separate fixture module or set. The 17 existing EC2 scenarios and their outputs stay frozen.
- Per type:
  - a clean paginated listing (at least two pages, using the type's token style);
  - an empty listing;
  - denial, throttling, then exhausted retries;
  - malformed bodies (duplicate keys, non-finite numbers, invalid Unicode);
  - a repeated token;
  - an item outside the job scope (ARN of another account or region);
  - an item with an invalid identifier;
  - planted canaries in every forbidden field.
- Target groups: instance and IP targets mixed; one group whose health call fails; a health-call cap exceeded.
- RDS: a non-allowlisted engine; a renamed instance (event identifier differs from the listed identifier).
- ASG: a group in deletion status; members in several lifecycle states.
- CloudTrail, per service: each mapped name accepted and failed; read-only calls; plain-name and ARN references, including contested ones; identical and conflicting duplicates across pages.

## <a id="acceptance"></a>9. Acceptance and negative-test criteria

1. The 0.2 EC2 outputs (119 + 34 baselines) and the WP4-A 0.3 outputs are byte-identical to baselines captured **before** any Stage 2 change, without regeneration.
2. Every new fixture result is accepted by the trusted host validator with the new profile bound to the binding. Every out-of-scope, malformed or forbidden-field case is refused or gapped, never projected.
3. One outcome per requested unit; `unsupported` only where the manifest declares it; health never complete with unreadable evidence; relationships follow their listings.
4. No canary appears in result bytes, diagnostics, refusals, logs or host refusal messages; field-aware assertions only.
5. Contested and renamed references produce no change; the events are kept.
6. Delivery permutations change only delivery metadata.
7. Limits: resource, event, change, relationship, byte, page, retry, deadline and health-call caps each produce `limit_reached` or `timeout`, with referential integrity.
8. The isolation and layer rules hold: the adapter imports only the standard library and its own package.
9. Fresh PR CI and a full manual dispatch: 10 jobs, 0 skipped steps.

## <a id="decisions"></a>10. Decisions and reviews before implementation

| ID | Decision or review |
|---|---|
| D-S2-1 | Adapter identity and version for the expanded manifest (recommendation in [section 7](#evolution)) |
| D-S2-2 | RDS identity on `DbiResourceId` and the rename rule |
| D-S2-3 | RDS engine allowlist |
| R-1 | Provider specialist: CloudTrail resource forms per service, throttling codes, `LoadBalancerState` codes, the `DBInstanceStatus` table, and the uniqueness scope of names |
| R-2 | Privacy and security: the forbidden-field lists, `PubliclyAccessible`, and target identifiers |
| R-3 | Receiving gate L6 (provider-request window enforcement) still applies before any live CloudTrail acquisition |
