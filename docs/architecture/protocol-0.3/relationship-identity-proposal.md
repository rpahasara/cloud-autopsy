# B-1: relationship target identity, bounded design proposal

**Status: PROPOSED FOR REVIEW. NOT IMPLEMENTED, NOT AUTHORIZED FOR IMPLEMENTATION.** Prepared under the owner's "CA-MS-06 — AWS Stage 2 Final Security and Integration Readiness GO" (2026-12-18), section 2. Under that GO the relationship identifier format is not widened. Nothing here changes a contract, vector, test or classification. It is not architecture acceptance, and CA-DEC-010 stays Proposed.

**Update 2026-12-19:** under the owner's "CA-MS-06 — AWS Stage 2 Controlled Integration and B-1 Canonical Relationship Identity GO", Option 2 is implemented as the restricted `ca-adapter-protocol/0.4` increment in a draft pull request. It is not integrated. See the [implementation record](relationship-identity-implementation.md), which also answers the open questions on global types ([§11](relationship-identity-implementation.md#global)) and on dangling references ([§6](relationship-identity-implementation.md#dangling)). The proposal below is kept as reviewed.

## <a id="problem"></a>1. Problem

Protocol 0.2 relationship rules are reused unchanged by 0.3 (`protocol_v2._edges`). They require a relationship target `uid` to match `NATIVE_UID = [A-Za-z0-9][A-Za-z0-9._:-]{0,127}`. That pattern fits Kubernetes UIDs and EC2 IDs (`i-…`, `vpc-…`), but not identities that contain `/` or exceed 128 characters:

| Provider | Identity | Representable today |
|---|---|---|
| AWS ELBv2 | `arn:aws:elasticloadbalancing:…:loadbalancer/app/web/…` | No (`/`) |
| AWS Auto Scaling | `arn:aws:autoscaling:…:autoScalingGroupName/web-asg` | No |
| AWS IAM, KMS | `arn:aws:iam::…:role/…`, `arn:aws:kms:…:key/…` | No (`/`) |
| AWS Lambda | `arn:aws:lambda:…:function:name` | Only up to 128 characters and without a `$LATEST` qualifier |
| Azure | `/subscriptions/…/resourceGroups/…/providers/…` | No |
| GCP | `//compute.googleapis.com/projects/…/zones/…/instances/…` | No |
| Kubernetes | object UID | Yes |

The Stage 2 consequence is that Auto Scaling group → target group and target group → load balancer are kept as scope-checked ARN attributes (`TargetGroupARNs`, `LoadBalancerArns`). They are explicitly outside the supported relationship-edge subset ([Stage 2 record §12](aws-stage2-implementation.md#blockers)). No shortened identifier, alias or hash substitute is used.

**Tracking.** B-1 is a **mandatory receiving requirement before CA-MS-08 dependency-graph completeness** and before any RCA capability that relies on these relationships. It stays open until a reviewed contract change lands.

## <a id="requirements"></a>2. Requirements for any solution

1. **Reversible:** the target identity can be parsed back to the provider's identity. No hashing or truncation.
2. **Scope-aware:** the host can check the target's partition, account, subscription, project or cluster against the trusted binding, or against an explicitly reviewed cross-scope rule.
3. **Provider-neutral:** one grammar for AWS, Azure, GCP and Kubernetes. Provider rules stay in the trusted profile.
4. **Host-derivable:** the host keeps deriving the expected edges from accepted projections (`profile.derive`). Complete relationships still mean "every derived edge is reported", plus the B-2 `relationships_observed` predicate.
5. **Bounded:** fixed maximum length and segment counts. Strict ASCII. Canonical form (one spelling per identity, including case rules for Azure).
6. **Compatible:** 0.2 and 0.3 results stay valid byte for byte. Existing `uid` targets keep their meaning.
7. **Persistence-ready:** CA-MS-08 can join an edge target to an accepted resource without a lookup by name.

## <a id="options"></a>3. Options compared

| | Option 1: provider-specific native identifier validation | Option 2: canonical resource references (CAR) as targets | Option 3: separately versioned relationship identity contract |
|---|---|---|---|
| Idea | Keep `target.uid` but validate it with the **target type's** registry identity pattern (an ARN for ELBv2), not the global `NATIVE_UID` | Add a target form carrying the target's CAR: `car:<provider>:<partition>:<scope>:<type>:<native_id>`, with the native ID percent-encoded (`core/identity.format_car`, already used for every accepted resource) | A new contract (for example `ca-relationship-ref/0.1`) defining typed target references (`car`, `native`, `name`), versioned apart from the adapter protocol |
| Reversible | Yes (it is the native identity) | Yes (`parse_car`) | Yes, by design |
| Scope-aware | Only through per-provider parsing in the profile (as `in_scope` does for ARNs); Kubernetes and Azure each need their own | **Yes, structurally:** partition and scope segments are explicit fields the host compares with the binding | Yes, if it embeds a CAR |
| Provider-neutral | No: each provider's grammar enters host validation; Azure case-insensitivity and GCP `//` names need special cases | **Yes:** one grammar, with the provider in the CAR; limits already defined (4096 bytes, 8 scope segments) | Yes |
| Host derivation | Unchanged | The profile derives target CARs from projections (it already formats the source identity) | As Option 2 |
| Wire change | Validation only; but a 0.3 host would accept identifiers a 0.2 host refuses, which is a semantic change needing a version | New target field or form, so a protocol version (0.4, or a reviewed 0.3 revision) | New contract, plus a protocol version that adopts it |
| Global resources (S3 buckets, IAM) | Grammar only; no scope semantics | Needs a reviewed scope rule per global type (for example, a bucket scoped by partition and owning account) | As Option 2 |
| Review surface | Small per type, but grows with every provider | One contract change, reused by CA-MS-07 and later | Largest: a new contract with its own lifecycle |
| Main risk | Provider grammars drift into the host; inconsistent scope checks | Choosing scope rules for global and cross-account resources | Over-engineering before a second consumer exists |

## <a id="recommendation"></a>4. Recommendation

**Option 2, CAR targets, introduced as an additive target form in a reviewed protocol revision.** Use Option 3's discipline (a versioned schema with its own conformance vectors), but not a separate contract until a second consumer needs one.

- **Wire.** A relationship target carries either the existing `{type, uid, name, namespace}` (unchanged; 0.2 and 0.3 meaning kept) or `{type, car}`. They are mutually exclusive, and the host refuses both or neither.
- **Host.**
  - `parse_car` strictness applies to the `car` field.
  - The CAR type must equal `target.type`.
  - The partition and scope must equal the binding's, unless a reviewed profile rule admits a named cross-scope relation.
  - The profile's `derive` yields CAR targets for ARN-identified types.
- **Edges.** Stage 2 would gain `aws.autoscaling.group --registers_with--> aws.elbv2.targetGroup` and `aws.elbv2.targetGroup --attached_to--> aws.elbv2.loadBalancer`. Completeness would then be relative to the enlarged subset.
- **Compatibility.** Existing vectors and baselines stay byte-identical. Selection is by exact protocol version.
- **Persistence (CA-MS-08).** The edge target is the CAR, the same key as the resource identity. That makes the join exact and keeps durable RDS alias resolution separate.

**Open questions for the owner and reviewers:**

- Scope rules for global types (S3 buckets, IAM roles) and for cross-account references (a target group in another account).
- Azure canonical case.
- Whether a CAR target may name a type the job did not request. Recommended: yes, as a dangling reference, never as an accepted resource.

## <a id="sequencing"></a>5. Sequencing

| Increment | Needs B-1? | Recommendation |
|---|---|---|
| AWS Stage 3 (EBS, S3, Lambda; [proposal](aws-stage3-proposal.md)) | Its core relationships target EC2 instances, subnets, security groups and VPCs, all representable today. Lambda → IAM role, KMS key and layer would need B-1, but they are excluded as sensitive or out of scope anyway. | Stage 3 may precede B-1, with ARN-valued associations kept as scoped attributes as in Stage 2 |
| CA-MS-07 (Azure) | **Yes, for almost every relationship:** every Azure resource ID contains `/` | **The relationship-identity increment should precede CA-MS-07** |
| CA-MS-08 graph completeness | Yes | B-1 is a mandatory receiving requirement |

## <a id="out"></a>6. Out of scope

The following are out of scope: implementation, contract or vector changes, a protocol version change, persistence design changes, and any acceptance.
