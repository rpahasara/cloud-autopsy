# AWS Stage 2: synthetic implementation record (with the WP4-A integration record)

**Status: IMPLEMENTED FOR REVIEW, SYNTHETIC ONLY, NOT INTEGRATED, NOT ACTIVATED.** Prepared under the owner's "CA-MS-06 — WP4-A Controlled Integration and AWS Stage 2 Synthetic Implementation GO" (2026-12-18). The Stage 2 implementation is in a draft pull request and stops at the implementation review checkpoint. Merging it is not authorized. Nothing here is formal architecture, privacy, security or provider-specialist acceptance. AI review is not an approval authority. CA-DEC-006, CA-DEC-009 and CA-DEC-010 stay Proposed. ING-004 stays Partially implemented, G13 stays open, and no feature classification changes.

**Update 2026-12-19 (Controlled Integration and B-1 GO):** integrated on `main` at `03926c7` ([integration record](relationship-identity-implementation.md#integration70)). B-1 is addressed by the `ca-adapter-protocol/0.4` relationship-identity increment in a separate draft pull request, which is not integrated ([record](relationship-identity-implementation.md)). The Stage 2 0.3 behaviour, documents and pins are unchanged by it.

**Update 2026-12-19 (Final Security and Integration Readiness GO):** the checkpoint was accepted in principle within its Tier 1 restricted synthetic scope. B-2 is corrected by an additive host check ([§12a](#b2)). B-1 stays open and is tracked, with a [design proposal](relationship-identity-proposal.md). The owner's dispositions are in [§12b](#dispositions), local browser observations in [§14a](#browser), and the [Stage 3 plan](aws-stage3-proposal.md) is prepared, not implemented. PR #70 stays in draft.

Contents: [1 WP4-A integration record](#wp4a) · [2 Baseline](#baseline) · [3 Scope](#scope) · [4 Registry, manifest and profile](#evolution) · [5 Permissions](#permissions) · [6 Identity and scope](#identity) · [7 Projections](#projections) · [8 Coverage per type](#coverage) · [9 Shared primitives](#primitives) · [10 CloudTrail](#cloudtrail) · [11 Provider sources and assumptions](#sources) · [12 Architectural blockers](#blockers) · [12a B-2 correction](#b2) · [12b Dispositions](#dispositions) · [13 Privacy](#privacy) · [14 Evidence](#evidence) · [14a Local browser observations](#browser) · [15 Limitations and gates](#limitations) · [16 Preservation](#preservation) · [17 Integration procedure](#integration)

## <a id="wp4a"></a>1. WP4-A integration record (integrated scope)

This section records what is **integrated on `main`**. Sections 3 to 17 describe the **proposed Stage 2 changes**, which are not integrated.

| Item | Value |
|---|---|
| Pull request | [rpahasara/cloud-autopsy#69](https://github.com/rpahasara/cloud-autopsy/pull/69) (merged; integration record posted in its conversation) |
| Approved head and tree | `3ed7069844ab985fada3a7e18d8ea01844079c70`, tree `871a8011c7c46ae9a67344d0d2e7743137409f00` |
| Pre-merge CI on the approved head | PR run 50306798782 and manual dispatch 50306804934 (10/10 jobs, 0 skipped steps) |
| Merge | merge commit `2f2c59d55d025e9d56993c5ec5c66c9f8ba26d2d`, via `gh pr merge 69 --merge --match-head-commit 3ed7069…`. No squash, rebase, force-push, protection bypass, administrative override or tag. The branch was not deleted. |
| Parents | first `0d2e0b62cc44f39344680b8c38f905dffddd3eb2` (previous `main`), second `3ed7069844ab985fada3a7e18d8ea01844079c70` (approved head) |
| Tree equality | merge tree `871a8011c7c46ae9a67344d0d2e7743137409f00`, equal to the approved tree |
| Push CI | run 50325913709: success. Executed: `offline-checks` (23 steps), `db-integration` (13), `advisory-evidence` (8), each with 0 skipped steps. Skipped by workflow design on push (they run on pull requests and dispatch): the four collector kind jobs, `incident-eval-smoke`, `k8s-adapter-kind`, `product-kit-isolated`. |

**Integrated WP4-A scope.** It covers the in-process `ca-adapter-protocol/0.3` output of the synthetic EC2 adapter (`adapter_v3.py`) and the `consistent_record` extraction, with the WP4A-GPT-001 and WP4A-GPT-002 corrections. It adds 76 tests and the [WP4-A record](wp4a-implementation.md). The runtime entry point stays on 0.2.

**Owner dispositions** (engineering dispositions within Tier 1 restricted synthetic scope, not formal acceptance):

- `PLAIN_ID_ASSUMPTION` is accepted for synthetic fixtures only. It must not be carried into live acquisition without provider verification and separate authorization.
- L6 stays mandatory before any live CloudTrail acquisition.

## <a id="baseline"></a>2. Stage 2 baseline

The verified merge commit `2f2c59d` is the Stage 2 baseline. Before any implementation change, these baselines were captured or re-verified on it:

- **WP4-A 0.3:** 138 output digests, aggregated as `8a5384b3…1a695d`. They cover the 17 fixture scenarios under 8 job configurations (scan and watch, health and relationships on or off, resource, byte and runtime limits), plus the WP4A-GPT-001 contested source and the WP4A-GPT-002 threshold source. `tests/app/test_aws_stage2.py` (`BaselineTests`) recomputes them and compares.
- **Protocol 0.2:** the 119 and 34 baselines were identical on `2f2c59d`.

All of them stayed identical after every Stage 2 change ([§16](#preservation)).

## <a id="scope"></a>3. Scope

| Type | Native type | Listing (token field) | Identity |
|---|---|---|---|
| `aws.autoscaling.group` | `AWS::AutoScaling::AutoScalingGroup` | `DescribeAutoScalingGroups` (`NextToken`) | `AutoScalingGroupARN` |
| `aws.elbv2.loadBalancer` | `AWS::ElasticLoadBalancingV2::LoadBalancer` | `DescribeLoadBalancers` (`NextMarker`) | `LoadBalancerArn` |
| `aws.elbv2.targetGroup` | `AWS::ElasticLoadBalancingV2::TargetGroup` | `DescribeTargetGroups` (`NextMarker`), members by `DescribeTargetHealth` | `TargetGroupArn` |
| `aws.rds.dbInstance` | `AWS::RDS::DBInstance` | `DescribeDBInstances` (`Marker`) | `DbiResourceId` |

The four EC2 types are kept unchanged, for 8 types in total. Everything is fixture-driven, in-process and `restricted-1`. There is no botocore, signing, STS, egress, sandbox, real account, database connection, secret retrieval, worker, scheduler, agent or runtime activation.

**Files.**
- New: `worker/adapters/aws_adapter/{specs_stage2,relationships_stage2,adapter_stage2}.py`, `app/aws_profile_stage2.py`, `core/vectors/ca-resource-registry-0.2-aws-stage2.json`, `core/vectors/aws-ec2-adapter-manifest-0.3-stage2.json`, `tests/app/{aws_stage2_fixtures,test_aws_stage2}.py`.
- Changed: `adapter.py`, `adapter_v3.py` and `transport.py`, by default-preserving parameters only ([§9](#primitives)). Under the 2026-12-19 GO, `core/protocol_v3.py` gains the additive `relationships_observed` predicate (default `True`) and its use in `_check_unit` ([§12a](#b2)).

## <a id="evolution"></a>4. Registry, manifest and profile evolution (D-S2-1)

| Artefact | Stage 2 | Approved EC2 artefacts |
|---|---|---|
| Registry | `ca-resource-registry-0.2-aws-stage2.json`, `registry_id` `aws-stage2-registry`, digest `5f34d953…577f7a`. The first four entries are byte-identical to the EC2 registry's. | `aws-ec2-registry`, `abcd2b9f…` (unchanged) |
| Manifest | `aws-ec2-adapter-manifest-0.3-stage2.json`, `ca-adapter-protocol/0.3`, adapter `aws-ec2` version **`0.2.0`**, digest `ba9defb7…536067`, 0.2 view `416ae06f…f1b5be`. Evidence projection `aws.cloudtrail.stage2/0.1`. | 0.2 `cf9a19fd…`, 0.3 `cd25e24c…`, version `0.1.0` (unchanged) |
| Trusted profile | `app/aws_profile_stage2.py` (`AwsProfileStage2`), pins both digests | `aws_profile.py`, `aws_profile_v3.py` (unchanged) |

- **Adapter version `0.2.0`** is the adapter's version. It is not protocol 0.2: the manifest names `ca-adapter-protocol/0.3` explicitly.
- **Adapter ID kept (`aws-ec2`).** It is compatible with the trusted identity and authorization model:
  - Authorization binds the manifest **digest**, and a result must echo the job's adapter ID, version and digest.
  - Identities come from the trusted binding, never from the adapter ID.
  - The runtime entry-point table that names `aws-ec2` still maps only to the 0.2 path and is unchanged.
  - Selection is exact on (protocol, adapter version): 0.2 goes to `adapter.acquire`, 0.3 version `0.1.0` to WP4-A, 0.3 version `0.2.0` to Stage 2, and anything else is refused.
- **Separation is tested.**
  - The approved manifest is not expanded.
  - The Stage 2 manifest does not decode against the EC2 registry (`registry_binding_mismatch`).
  - The EC2 profiles do not admit Stage 2 projections.
  - The Stage 2 loader refuses another digest.

## <a id="permissions"></a>5. Permissions

`required_permissions` and the least-privilege template (`permission_template`, a design artefact that is applied nowhere) contain exactly the six existing reads plus five new ones:

- Existing: `ec2:DescribeInstances`, `ec2:DescribeInstanceStatus`, `ec2:DescribeVpcs`, `ec2:DescribeSubnets`, `ec2:DescribeSecurityGroups`, `cloudtrail:LookupEvents`.
- New: `autoscaling:DescribeAutoScalingGroups`, `elasticloadbalancing:DescribeLoadBalancers`, `elasticloadbalancing:DescribeTargetGroups`, `elasticloadbalancing:DescribeTargetHealth`, `rds:DescribeDBInstances`.

The template uses `Resource: *` with `aws:RequestedRegion`, as for EC2.

`specs_stage2.FORBIDDEN_ACTIONS` extends the EC2 list with the write actions of the three services, plus `autoscaling:DescribeLaunchConfigurations` and `ec2:DescribeLaunchTemplateVersions` (both can return user data), log downloads, `rds-db:connect`, `rds-data:ExecuteStatement`, `secretsmanager:DescribeSecret` and `kms:GenerateDataKey`. Tests check that no forbidden action appears in the manifest, the template or the catalogue, and that every catalogue action is a `Describe*` or `LookupEvents`. No write operation, database connection, secret retrieval or arbitrary provider request exists.

## <a id="identity"></a>6. Identity and scope validation

**Scope.** Every ARN in a projection is parsed with a type-specific pattern. It is in scope only when partition, region and account equal the job's; otherwise the item is refused (`partition_mismatch`, `region_mismatch`, `account_mismatch`). The ARNs checked are:

- the identity ARN;
- the RDS instance ARN;
- the target group ARNs of an Auto Scaling group;
- the load balancer ARNs of a target group.

Zones must be in the region.

The host checks the same rules again: the profile is bound to the trusted binding's partition, account and region (`specs_stage2.in_scope`), and an unbound profile is refused (`binding_inconsistent`).

**Agreement checks.** These must agree, or the item is refused:

- the Auto Scaling group name and the target group name with their ARNs;
- the load balancer `Type` with its ARN kind (`app`, `net`, `gwy`);
- the RDS `DBInstanceIdentifier` with its ARN (identifiers are stored in lower case).

**RDS (D-S2-2).**
- The identity is `DbiResourceId`. AWS documents it as Region-unique and immutable; the registry entry is immutable and not name-based.
- `DBInstanceArn` is projected only as a scope assertion and a mutable, reusable alias. `DBInstanceIdentifier` is checked but never projected or used as identity.
- Tested behaviour:
  - Rename keeps the identity.
  - Recreation under the same name and ARN produces a different identity.
  - A historical event is never bound by name, by ARN or by matching a listed instance.
  - Conflicting scope assertions contest the binding.
  - Conflicting deliveries are withheld.
  - Unresolved references are kept as events without changes.
- Durable alias resolution (linking aliases across results) is a **receiving requirement for CA-MS-08**. Nothing here links results.

**Auto Scaling and ELBv2.** The identity is the ARN, used under `ARN_IDENTITY_ASSUMPTION` ([§11](#sources)): the group UUID and the 16-hex suffix are taken to make the ARN unique for the resource's lifetime.

## <a id="projections"></a>7. Projections

Only these fields leave the adapter. The host allowlist (`specs_stage2.conforms`) refuses any other field (`result_field_not_allowed`).

| Type | Projected | Never projected |
|---|---|---|
| Auto Scaling group | ARN, `MinSize`, `MaxSize`, `DesiredCapacity`, members (`InstanceId`, `LifecycleState`, `HealthStatus`), `VPCZoneIdentifier`, `TargetGroupARNs` | group `Status` (free text), launch templates and configurations, mixed-instance policies, classic `LoadBalancerNames`, warm pools, tags, service-linked role, scaling policies and activities |
| Load balancer | ARN, `Type`, `Scheme`, `State.Code`, `VpcId`, `AvailabilityZones` (`SubnetId`, `ZoneName`), `SecurityGroups` | DNS name, hosted zone, addresses and allocations, `State.Reason`, listeners, certificates, IPAM pools |
| Target group | ARN, `TargetType`, `Protocol`, `Port`, `VpcId`, `LoadBalancerArns`, and for **instance** groups only `Targets` (`Id`, `Port`, `State`, documented `Reason`) | health-check path and matcher, target descriptions, health-check port, target zone, anomaly data, IP, Lambda and ALB targets |
| RDS DB instance | `DbiResourceId`, `DBInstanceArn`, `Engine`, `EngineVersion`, `DBInstanceClass`, `DBInstanceStatus`, `AvailabilityZone`, `MultiAZ`, `DBSubnetGroup` (`VpcId`, subnet IDs), `VpcSecurityGroups` (IDs) | endpoints, master user name and secret, KMS key IDs, monitoring role, CA certificate and certificate details, database name, `PubliclyAccessible` (deferred), associated roles, domain memberships, tags, contents |

**Enumerations and unknown values.** Enumerations come from the references in [§11](#sources). An unknown value is never accepted through a permissive fallback:

- An unknown load balancer state, RDS status, Auto Scaling lifecycle state or member health value refuses the item (`state_unknown`).
- An unknown target health state, or a reason not documented for its state, withholds that target.

**RDS engines (D-S2-3).** The allowlist holds exactly the official `CreateDBInstance` `Engine` identifiers of RDS for MySQL, PostgreSQL, MariaDB, Oracle, SQL Server and Db2: `mysql`, `postgres`, `mariadb`, `oracle-ee`, `oracle-ee-cdb`, `oracle-se2`, `oracle-se2-cdb`, `sqlserver-ee`, `sqlserver-se`, `sqlserver-ex`, `sqlserver-web`, `sqlserver-dev-ee`, `db2-ae`, `db2-ce`, `db2-se`.

- Aurora (`aurora-*`), RDS Custom (`custom-*`), Neptune and DocumentDB are recognized and excluded (`engine_excluded`). No documented engineering decision includes them, and `DescribeDBInstances` can return Neptune and DocumentDB instances.
- Every other value is refused (`engine_unknown`). Nothing is inferred from a marketing name.
- Excluded instances are not projected and make inventory `partial` with `resource_type_unsupported`. Discovery of DB instances is never claimed complete when one was excluded.

## <a id="coverage"></a>8. Coverage per type (P-2)

| Type | inventory | relationships (supported subset) | health | changes |
|---|---|---|---|---|
| Auto Scaling group | `full_scan` listing | `has_member` (instances), `in_subnet`; complete relative to this subset | **unsupported** (declared without operations): group health is never derived from capacity, member health or status | at most `partial` / `query_window` |
| Load balancer | `full_scan` | `in_vpc`, `in_subnet`, `uses_security_group` | **unsupported**: `State.Code` is provider operational state (metadata), not application availability | at most `partial` |
| Target group | `full_scan` | `in_vpc`, `has_target` (instance members). **Never complete** when a group's targets are withheld (non-instance type: `resource_type_unsupported`), a health query failed (typed gap), was skipped by the call bound (`limit_reached`), or a target was withheld (`invalid_response`) | **unsupported**: per-target states are member metadata; no target-group health is derived | at most `partial` |
| RDS DB instance | `full_scan`; `partial` with `resource_type_unsupported` when an engine is excluded | `in_vpc`, `in_subnet`, `uses_security_group` | **unsupported**: the raw allowlisted status is inventory metadata | at most `partial` |

Details:

- **Target health calls.** There is one unpaginated `DescribeTargetHealth` call per instance target group, at most `MAX_HEALTH_CALLS` = 50 per job (provisional), and only when target-group relationships are requested.
- **Empty projections.** An empty or missing instance projection is never read as "no targets". An instance group whose successful query returns no targets is `Targets: []` and complete. A list at the `MAX_TARGETS` bound is reported with `limit_reached`, because it cannot be told from a truncated one ([§12a](#b2)).
- **Independence.** Each `(type, capability)` unit is reported independently, so one failing read does not reduce another unit (tested).
- **Unsupported is never complete.** An unsupported unit carries no gap and keeps the result `partial`. The host refuses any other outcome for an operation-less capability, and refuses `complete` changes (`event_continuity`) for every type.

## <a id="primitives"></a>9. Shared primitives (one acquisition path)

These primitives are generalized, not duplicated:

| Primitive | Generalization | 0.2 and WP4-A behaviour |
|---|---|---|
| `adapter.Caller` | `CATALOGUE` class attribute (Stage 2 uses the reviewed superset); `pages(..., token_field="NextToken", subject=None)`; `token_field=None` reads one unpaginated page; `subject` names the resource of a per-resource read | defaults unchanged; tested that the 0.2 request shape and refusal of uncatalogued operations hold |
| `adapter_v3.Caller` | passes `token_field` and `subject` through | unchanged |
| `adapter.consistent_record` | `sources` (admitted event sources; the record must equal the outer one) and `mutating` (names never read-only) | defaults are the EC2 values |
| `transport` | request key `service:Action[?subject][#token]` | unchanged without a subject |
| Projection, scope, relationships, event grouping, bounds, assembly | `specs_stage2`, `relationships_stage2` (EC2 rules reused), the WP4-A `_lookup`, `_history` and `_assemble` structure over one generalized event projection | unchanged |

Retry, throttling, strict bodies (duplicate keys, non-finite numbers, lone surrogates, size), repeated-token refusal, page limits and runtime budget are the reviewed rules, applied to every token style.

## <a id="cloudtrail"></a>10. CloudTrail (separate Stage 2 evidence projection and trusted table)

The reviewed table (`adapter_stage2.CHANGE_TABLE`, and separately the profile's `CHANGE_SEMANTICS`; tests check they agree) maps each accepted call to one `requested` change of one type:

| Service | Calls → change |
|---|---|
| EC2 | the WP4-A table, unchanged |
| ELBv2 | `CreateLoadBalancer` added; `DeleteLoadBalancer` deleted; `ModifyLoadBalancerAttributes`, `SetSecurityGroups`, `SetSubnets` modified; `CreateTargetGroup` added; `DeleteTargetGroup` deleted; `ModifyTargetGroup`, `RegisterTargets`, `DeregisterTargets` modified (target group) |
| Auto Scaling | `CreateAutoScalingGroup` added; `DeleteAutoScalingGroup` deleted; `UpdateAutoScalingGroup`, `SetDesiredCapacity` modified |
| RDS | `CreateDBInstance` added; `DeleteDBInstance` deleted; `ModifyDBInstance`, `RebootDBInstance`, `StartDBInstance`, `StopDBInstance` modified |

**General rules.**
- Effects:
  - A failed call is an event with no change.
  - There is no completed transition, no deletion from absence and no inferred change.
  - A requested deletion leaves the listed resource in the inventory.
- Multi-resource events change only their reviewed type: `RegisterTargets` naming instances changes the target group only.
- Events of types whose changes were not requested are outside the projection.

**What WP4-A rules are preserved.**
- Scope: the scope checks (AWS-GPT-001 to 004) and the event identifier.
- Deliveries: every identical delivery is reported and changes cite the earliest; conflicting copies are all withheld.
- Identities: the provider event identity and resource-change identity are formed by the host.
- Time: raw time and observation brackets.
- Actors: actor withholding (`withheld`/`unknown`, never present) and the empty principal channel.

**Reference resolution.**
- ELBv2 and Auto Scaling: an in-scope ARN of the type (the identity) resolves the resource.
  - A name is never resolved.
  - An out-of-scope ARN is withheld and counted (`event_resource_out_of_scope`).
  - An ARN whose stated owner disagrees is contested: no change, `invalid_response` on that type's changes, and the event is kept.
- RDS (D-S2-2): names and ARNs only assert scope.
  - A change is bound only when the record's response elements state `dbiResourceId` with an in-scope `dBInstanceArn` (`RDS_BINDING_ASSUMPTION`). Otherwise the event is kept with no change.
  - Any RDS ARN of the event outside the scope contests the binding.
  - A malformed stated identifier refuses the event.
  - Only these two response-element fields are read; nothing else from the response elements leaves the adapter.
- Unresolvable names and ARNs give events without changes. They are counted in the adapter only, so `event_unresolved` keeps counting withheld events only (specification §3).
- Changes coverage is always at most `partial` (`continuity_gap`).

## <a id="sources"></a>11. Provider documentation and unresolved assumptions

All sources are official AWS references, read 2026-12-18:

| Fact | Source |
|---|---|
| `LoadBalancerState.Code`: `active`, `provisioning`, `active_impaired`, `failed`; `Reason` is free text | [API_LoadBalancerState](https://docs.aws.amazon.com/elasticloadbalancing/latest/APIReference/API_LoadBalancerState.html) |
| `LoadBalancer` fields, `Type`, `Scheme` | [API_LoadBalancer](https://docs.aws.amazon.com/elasticloadbalancing/latest/APIReference/API_LoadBalancer.html) |
| `TargetHealth` `State` and `Reason` values, reasons per state | [API_TargetHealth](https://docs.aws.amazon.com/elasticloadbalancing/latest/APIReference/API_TargetHealth.html) |
| `DescribeTargetHealth`: one target group per call, not documented as paginated; `HealthUnavailable` (500), `InvalidTarget`, `TargetGroupNotFound` (400) | [API_DescribeTargetHealth](https://docs.aws.amazon.com/elasticloadbalancing/latest/APIReference/API_DescribeTargetHealth.html) |
| `TargetDescription.Id` per target type (instance ID, IP, Lambda ARN, ALB ARN) | [API_TargetDescription](https://docs.aws.amazon.com/elasticloadbalancing/latest/APIReference/API_TargetDescription.html) |
| `TargetGroup` fields and `TargetType`, `Protocol` values | [API_TargetGroup](https://docs.aws.amazon.com/elasticloadbalancing/latest/APIReference/API_TargetGroup.html) |
| ELBv2 pagination `Marker`/`NextMarker`, `PageSize` 1–400 | [API_DescribeLoadBalancers](https://docs.aws.amazon.com/elasticloadbalancing/latest/APIReference/API_DescribeLoadBalancers.html), [API_DescribeTargetGroups](https://docs.aws.amazon.com/elasticloadbalancing/latest/APIReference/API_DescribeTargetGroups.html) |
| ELB throttling: `ThrottlingException` ("Rate exceeded"), per account and Region | [elb-api-throttling](https://docs.aws.amazon.com/elasticloadbalancing/latest/userguide/elb-api-throttling.html) |
| Auto Scaling `Instance.LifecycleState` values; `HealthStatus` described as `Healthy` or `Unhealthy` | [API_Instance](https://docs.aws.amazon.com/autoscaling/ec2/APIReference/API_Instance.html) |
| `AutoScalingGroup` fields; name pattern | [API_AutoScalingGroup](https://docs.aws.amazon.com/autoscaling/ec2/APIReference/API_AutoScalingGroup.html) |
| Auto Scaling `ThrottlingException` (400), `AccessDeniedException` (403) | [CommonErrors](https://docs.aws.amazon.com/autoscaling/ec2/APIReference/CommonErrors.html) |
| RDS `Engine` identifiers (25 values, including Aurora and RDS Custom) | [API_CreateDBInstance](https://docs.aws.amazon.com/AmazonRDS/latest/APIReference/API_CreateDBInstance.html) |
| `DbiResourceId` is Region-unique and immutable | [API_DBInstance](https://docs.aws.amazon.com/AmazonRDS/latest/APIReference/API_DBInstance.html) |
| A recreated instance can reuse the name and ARN with a new `DbiResourceId`; names change at switchover while resource IDs do not | [blue-green-deployments-considerations](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/blue-green-deployments-considerations.html) |
| DB instance status values (35) | [accessing-monitoring](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/accessing-monitoring.html) |
| `DescribeDBInstances`: `Marker`, `MaxRecords` 20–100; can return Neptune and DocumentDB instances; `DBInstanceNotFound` (404) | [API_DescribeDBInstances](https://docs.aws.amazon.com/AmazonRDS/latest/APIReference/API_DescribeDBInstances.html) |
| RDS throttling: `ThrottlingException` ("Rate exceeded"); SDKs retry it by default | [rds-api-throttling](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/rds-api-throttling.html) |

**Documented codes vs synthetic representation.** `ThrottlingException` is documented for all three services. Only Auto Scaling documents its HTTP status (400); the ELB and RDS pages do not state one. The adapter classifies throttling by code (or HTTP 429), whatever the status. The fixtures' status codes, error strings and `Retry-After` headers are a synthetic SDK-shaped rendering, not captured provider responses.

**Unresolved assumptions** (synthetic only; each must be verified with the provider before any live acquisition, under separate authorization):

| ID | Assumption | Where |
|---|---|---|
| A-1 | An Auto Scaling group ARN (group UUID) and an ELBv2 ARN (16-hex suffix) name one resource for its lifetime and are not reused by a recreated resource of the same name | `ARN_IDENTITY_ASSUMPTION` |
| A-2 | `DbiResourceId` is `db-` followed by 26 upper-case letters or digits. A real identifier outside this pattern would be refused, a conservative failure. | `DBI_PATTERN_ASSUMPTION` |
| A-3 | An accepted RDS call's CloudTrail record states `dbiResourceId` and `dBInstanceArn` in its response elements. If it does not, RDS events stay unresolved (no change), a conservative failure. | `RDS_BINDING_ASSUMPTION` |
| A-4 | `unhealthy.draining` carries no reason, or an unhealthy or draining reason (the reference defines no reasons for it) | `UNHEALTHY_DRAINING_ASSUMPTION` |
| A-5 | Auto Scaling member `HealthStatus` is exactly `Healthy` or `Unhealthy`; the reference describes these values but gives no enumeration | `ASG_HEALTH` |
| A-6 | Content of CloudTrail `ResourceName` for ELBv2 and Auto Scaling events (ARN or name). The adapter handles both conservatively: names are never resolved. | `adapter_stage2._scoped_refs` |
| A-7 | Auto Scaling group names are limited to `[A-Za-z0-9._-]{1,255}`, a conservative subset of the documented pattern. Other names are refused. | `ASG_NAME` |
| A-8 | The RDS status values in the user guide table are the API values; the page does not label them as such | `RDS_STATUSES` |
| A-9 | A target group's `LoadBalancerArns` array is bounded at 16 (the reference says a group is used with one load balancer) | `MAX_REFS` |
| — | EC2: `PLAIN_ID_ASSUMPTION` (WP4-A), unchanged and synthetic only | `adapter_v3` |

## <a id="blockers"></a>12. Architectural blockers (reported, not worked around)

The GO requires stopping where the existing protocol cannot accurately represent a required capability, and reporting the smallest blocker. The protocol was not changed or weakened. Disposition 2026-12-19: B-1 is acknowledged and stays open; B-2 is confirmed as a receiving-boundary weakness, not accepted as residual risk, and corrected in [§12a](#b2).

| ID | Blocker | Effect in this stage | Smallest fix (needs its own decision) |
|---|---|---|---|
| B-1 | A relationship target `uid` must match `[A-Za-z0-9][A-Za-z0-9._:-]{0,127}` (protocol 0.2, reused by 0.3), which cannot hold an ARN (`/`). No edge can target an ELBv2 load balancer or target group. | The associations Auto Scaling group → target group and target group → load balancer are not edges. They are projected as scope-checked ARN attributes (`TargetGroupARNs`, `LoadBalancerArns`) and are outside the supported relationship subset. Severity: **Low** (the evidence is retained). | Open. Options compared in the [design proposal](relationship-identity-proposal.md) (recommended: CAR targets in a reviewed protocol revision). **Tracked:** a mandatory receiving requirement before CA-MS-08 dependency-graph completeness and any RCA capability that relies on these relationships. |
| B-2 | The host's `complete` relationships check was only "every derived edge is reported", with no per-resource predicate like `health_observed`. A forged `complete` claim for a target group whose members were withheld or not acquired was accepted (reproduced on `452bf0a`). | **Corrected** ([§12a](#b2)): an additive `relationships_observed` predicate refuses claims that the received evidence contradicts. Severity was **Medium**. The residual (omission or fabrication of a well-formed list) is an acquisition-authenticity limitation; the untrusted and out-of-process adapter gates stay closed. | Done (additive host check; no wire or version change) |

## <a id="b2"></a>12a. B-2 correction (receiving boundary)

**Reproduction.** On the reviewed head `452bf0a`, an IP target group result with its relationships coverage forged to `complete` (gaps removed, status restated) was accepted by `protocol_v3.validate_result`. The test `test_limitation_b2_host_cannot_refuse_complete_over_withheld_targets` passed.

**Cause.** `_check_unit` accepted `complete` relationships when inventory was complete and every host-derived edge was reported. A target group without `Targets` derives no `has_target` edge, so missing members were invisible to the edge rule.

**Correction (additive; no wire field, no protocol version change):**

- `ProviderProfileV3.relationships_observed(type, native)`: a new profile predicate, analogous to `health_observed`. It **defaults to `True`**, which keeps the increment-1 rule for every existing profile (the WP4-A EC2 profile and the test profiles). `_check_unit` refuses `complete` relationships (`result_invalid` / `coverage_outcome_invalid`) unless every resource of the unit passes it.
- `AwsProfileStage2.relationships_observed` applies `specs_stage2.targets_observed` to target groups. It delegates other types to the WP4-A profile (`True`).
- `targets_observed` is False when the accepted projection shows incomplete member discovery:
  - non-instance target type (identities unsupported);
  - no `Targets` (not requested, failed or skipped: an absent list is not evidence of no targets);
  - a list at the `MAX_TARGETS` bound;
  - two entries for one `(Id, Port)` with different readings.
- The adapter now reports a list **at** the bound (not only over it) with `limit_reached`, so its own claim stays truthful. This changes Stage 2 evidence only for a group with exactly 1000 instance targets.

**What the host can and cannot distinguish:**

| Evidence in the projection | Meaning | Complete relationships |
|---|---|---|
| `Targets: []` | observed empty list | accepted |
| `Targets` with fewer than `MAX_TARGETS` distinct `(Id, Port)` entries | observed list | accepted (see residual below) |
| no `Targets` | missing: not acquired, failed or skipped | refused |
| `Targets` at the bound | possibly truncated | refused (fail closed) |
| contradictory entries for one `(Id, Port)` | contradictory | refused |
| malformed entry | invalid | whole result refused (`result_field_not_allowed`, existing allowlist) |
| `TargetType` `ip`, `lambda` or `alb` | unsupported identity type | refused |

Partial claims over the same evidence stay valid, and the valid edges of the other groups are kept (tests 12–13).

**Case classes (tests in `B2CorrectionTests`):**

- **Host can refuse independently:**
  - IP, Lambda and ALB groups forged complete;
  - an instance group without member evidence;
  - a failed health query (403, 500, throttling) then a forged claim;
  - call-cap exhaustion;
  - a list at the bound (truncated, or exactly at the bound);
  - contradictory target entries;
  - malformed target records;
  - a job without `DescribeTargetHealth` (the existing rule "complete needs every required operation"; the adapter also refuses to run).
- **Detectable only through truthful adapter assertions:**
  - an adapter that withholds a provider entry (an IP target in an instance group, a malformed or conflicting entry) and also drops the gap leaves a well-formed list that cannot be told from a full one;
  - the tests record that such a forgery is accepted.
- **Need a stronger future evidence boundary:**
  - proof that a well-formed list is the provider's whole answer: no omission, no fabricated or empty list;
  - this requires independently verified acquisition (for example, host-side or brokered acquisition with response custody), which is not authorized.

**Trust boundary.** The host distinguishes three things:

- structural consistency, checked;
- adapter-asserted coverage, accepted only where not contradicted;
- independently verified completeness, never claimed.

`coverage_verified` stays `false` on every result (tested). The correction does not solve arbitrary evidence fabrication. The untrusted-adapter and out-of-process activation gates stay closed pending the receiving-boundary security review.

## <a id="dispositions"></a>12b. Owner dispositions (2026-12-19, engineering, not formal acceptance)

- **B-1.** The relationship identifier format is not widened. `TargetGroupARNs` and `LoadBalancerArns` keep their scope validation and stay outside the supported edge subset. No shortened, aliased or hashed substitutes are used. See the [proposal](relationship-identity-proposal.md).
- **Protocol test.** The exact-set change to the 0.3 module allowlist in `test_protocol_v3.py` is accepted. The set stays closed and exact, and the Stage 2 profile and adapter stay unreachable from runtime dispatch (tested).
- **Health.** Accepted within restricted synthetic scope:
  - Auto Scaling group health: unsupported.
  - Load balancer health: unsupported; operational state stays metadata.
  - Target-group health: unsupported as a separate capability.
  - RDS health: unsupported.
  - Instance target-health observations are used only for the target-member relationship projection.
  - Each of these health capabilities is a **future engineering requirement**; none is expanded here.

## <a id="privacy"></a>13. Privacy (`restricted-1`)

- The actor policy is `withhold` only. Actors are `withheld` or `unknown`, never present. There are no principal or issuer references, no canonicalization, no keyed digests, no actor lookup and no inferred change. The principal channel is empty. WP3 is deferred.
- Every Stage 2 fixture carries planted canaries in every new forbidden-field category: DNS names, addresses, endpoints, master user names and secret ARNs, KMS keys, monitoring and service-linked roles, certificates, database names, tags, health-check paths, target descriptions, IP and Lambda targets, classic load balancers, launch templates, free-text reasons and statuses, request parameters, response elements, identities, source addresses, user agents and error messages.
- Tests show that no canary appears in:
  - result bytes, the accepted evidence, diagnostics or the refusal counters;
  - host refusal messages (tampered results), adapter error messages or projection errors;
  - logs (nothing is logged).
- No forbidden field name appears anywhere in a result.
- The host refuses any tampered sensitive field (`result_field_not_allowed`).

## <a id="evidence"></a>14. Evidence

- `tests/app/test_aws_stage2.py` has 105 tests in 14 classes. Every result is validated through `protocol_v3.decode_result`, whose wire contract is unchanged (the only host change is the additive B-2 predicate):
  - artefacts, pins, permissions, selection and runtime isolation;
  - success, empty listings and replay;
  - pagination per token style, repeated tokens and page limits;
  - scope and identity;
  - malformed bodies, duplicate keys, lone surrogates, non-finite values, denial, throttling and its recovery, retry exhaustion, server errors, runtime, resource and byte limits;
  - unknown states;
  - RDS identity;
  - engines;
  - target groups, including the call bound;
  - the B-2 correction (`B2CorrectionTests`, 13 tests covering the GO's 14 cases, the default-predicate preservation and `coverage_verified` false);
  - Auto Scaling;
  - CloudTrail;
  - privacy;
  - coverage independence;
  - baselines.
- Expected outcomes come from the GO, the specification and the references in [§11](#sources).
- Mutation checks: a permissive engine allowlist, a `complete` claim over withheld targets, an RDS binding without stated evidence, and a non-`requested` effect each make tests fail. For B-2, these mutations are each caught: disabling the host predicate (7 failing tests), reverting the bound check (2), removing the contradiction check (1), and reverting the adapter's at-bound gap.
- One existing test changed: the 0.3 activation guard in `tests/app/test_protocol_v3.py` is an exact set of the modules that reference `core.protocol_v3`. The separate trusted Stage 2 profile (D-S2-1) is the one addition, and the set stays exact. The Stage 2 tests additionally assert that no product module imports the Stage 2 profile or adapter path.
- Full regression, preservation and CI results are reported with the draft pull request and its checkpoint.

## <a id="browser"></a>14a. Local browser observations (test environment; recorded, not passes)

- During the Stage 2 implementation regression, the **full local browser suite did not pass** on the Windows development host. It failed twice, with different tests each time:
  - run 1 (655 s): 12 failures in `test_cdp_startup` startup counts and in the `test_white_cards_hold_their_layout_through_band_morphs` animation-frame checks;
  - run 2 (368 s): 1 connect timeout in `test_overview_shows_the_preview_label_and_never_a_verified_badge`.
- All **18 implicated tests passed when rerun on their own**: 17 passed and 1 skipped (POSIX-only, pre-existing).
- **All 54 browser tests passed in CI** (runs 50342076046 and 50342089463).
- Concurrent load on the host is an **observed circumstance, not an independently established root cause**.
- No browser timeout or assertion was changed, and no browser debugging was undertaken. Heavy suites are run sequentially, with nothing else running on the host.

## <a id="limitations"></a>15. Limitations and gates

- Synthetic, in-process and not activated. Real AWS access, botocore, signing, STS, brokered egress, the sandbox, customer data, persistence, migrations, the worker, the scheduler, agents and the runtime are all out of scope and not authorized.
- **Gates before any live acquisition:** L6 (WP4-A); verification of A-1 to A-9 and `PLAIN_ID_ASSUMPTION`; a receiving-boundary security review before any untrusted or out-of-process adapter (B-2 is corrected structurally; acquisition authenticity is not established, [§12a](#b2)); B-1 before CA-MS-08 dependency-graph completeness; IAM verification of the permission template in an authorized sandbox; specialist provider, security and privacy reviews.
- Out of scope by decision:
  - warm pools, scaling activities, launch templates and policies;
  - listeners;
  - Aurora clusters, RDS Custom, Neptune and DocumentDB;
  - snapshots, parameter groups and replicas;
  - `PubliclyAccessible`;
  - group, load-balancer, target-group and database health.
- Provisional bounds: `MAX_HEALTH_CALLS` 50, `MAX_MEMBERS` 1000, `MAX_TARGETS` 1000, `MAX_REFS` 16, `MAX_CAPACITY` 100000, and per-type listing caps 500/500/1000/500.
- Durable RDS alias resolution is a CA-MS-08 receiving requirement.

## <a id="preservation"></a>16. Preservation

The following are unchanged:

- Protocols 0.1 and 0.2. Protocol 0.3 wire contracts and existing valid-result semantics: `core/protocol_v3.py` changes only additively (the B-2 predicate defaults to `True`). All 83 protocol 0.3 tests and the 138 WP4-A outputs are unchanged.
- The AWS 0.2 and WP4-A 0.3 paths, and the Kubernetes paths.
- The approved registry and manifest documents and their pins.
- The 0.2 baselines (119 and 34) and the WP4-A 0.3 baselines (138).
- The 6 replay digests, the 147 collector outputs and migrations 0001–0014.
- Evidence and rule profiles, the DeepSeek sources, candidate `7796c08` and its manifest.
- PR #14, T1–T7, S1–S2, the D12 lock, and the 160 features and their classifications.
- CA-DEC-006, 009 and 010 (Proposed); G11, G12 and G13; and the CA-MS-04 and CA-MS-05 obligations.

The follow-ups are kept without correction: #67, F-P2-TYPE-REFUSAL, F-DB-IMPORT, F-UNICODE, the test-environment observations, the plain-ID assumption, L6 and the specialist reviews.

## <a id="integration"></a>17. Integration procedure (proposed; not authorized)

If the owner authorizes integration in a later GO:

1. Verify that the draft pull request's head and tree equal the reviewed values, that it is mergeable with no unresolved findings, and that the required checks pass on that exact head (PR run plus a full manual dispatch: 10 jobs, 0 skipped steps).
2. Mark it ready, then merge it with a merge commit pinned to the reviewed head. Use no squash, rebase, force-push, bypass, administrative override, tag or branch deletion.
3. Verify the merge commit, both parents, tree equality and push CI, distinguishing executed jobs from jobs skipped by design.
4. Record the integration in the pull request conversation and in this document.
5. Re-run the preservation checks on the merged `main`.

Activation stays separately gated.
