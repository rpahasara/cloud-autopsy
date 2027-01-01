# Hidden AWS-managed EC2 instances: limitation and correction plan

**Status: LIMITATION RECORDED, CORRECTION PLANNED, NOT AUTHORIZED, NOT STARTED.**

Owner decision of 2027-01-01 ("CA-MS-06 — AWS Stage 3A EBS Final Boundary Hardening GO"): this is a **mandatory acquisition-coverage correction before live use**. It is prepared as a separate versioned increment, and no historical baseline is overwritten.

## <a id="limitation"></a>1. The limitation

AWS can hide instances that its services manage from list operations. Hidden is the default for many accounts, and the response does not say that anything was left out ([managed-resource visibility](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/amazon-ec2-managed-instances.html), read 2026-12-31). `IncludeManagedResources` returns them.

The existing instance listings do not send that parameter:

| Path | Protocol, adapter version | Instance inventory |
|---|---|---|
| AWS Tier 1 | 0.2 | visible instances only |
| WP4-A | 0.3, `0.1.0` | visible instances only |
| Stage 2 | 0.3, `0.2.0` | visible instances only |
| B-1 | 0.4, `0.3.0` | visible instances only |
| Stage 3A | 0.4, `0.4.0` | visible instances only (volumes include managed ones) |

**How to read a result until this is corrected.** `complete` for the EC2 instance inventory means complete over the instances the API lists by default. It does not show that no other instance exists. A missing instance is never evidence of deletion.

**Effect on Stage 3A.** A volume attached to a hidden instance gives a dangling reference. The [zone check](aws-stage3a-ebs-implementation.md#ebs2) cannot examine an instance that was not listed.

## <a id="plan"></a>2. The separate increment

1. **New versions only.** A new adapter version with its own manifest, trusted profile and pins. The five paths above, their pins and their output baselines stay byte-identical.
2. **Listing.** `DescribeInstances` always with `IncludeManagedResources=true`, through the listing-subject extension point that Stage 3A uses for volumes.
3. **Instance status.** Health uses `DescribeInstanceStatus`. A managed instance without a reading must leave health incomplete.
4. **Other listings.** Check every other EC2 listing in use for the same kind of omission.
5. **Privacy.** Operator and owning-service members are never projected.
6. **Tests.** Managed instances listed, a listing without the parameter giving no inventory claim, an exact configuration per version, and unchanged earlier baselines.

## <a id="verify"></a>3. To verify before it starts

| Question | State |
|---|---|
| Does `DescribeInstanceStatus` hide managed instances, and does it accept the same parameter? | Not verified |
| Do VPC, subnet and security-group listings hide resources in a similar way? | Not verified |
| Is any further permission needed? | None found in the reference for volumes; not verified for instances |
| Do managed instances carry every field the instance projection requires? | Not verified |

It needs its own owner GO.
