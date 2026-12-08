# Remediation architecture

**Status: PROPOSED** (decision [CA-PAD-011](DECISION-REGISTER.md)). **Nothing is implemented, and the current product has no write path to any infrastructure.** The Phase 1 [charter](../product-charter.md) and the [SRS](../srs.md) §2.3 exclude remediation and Kubernetes write permissions. That exclusion stands until the charter amendment in CA-PAD-001 is approved. Execution against customer infrastructure is targeted for CA-REL-7 only, after the security gates in [SECURITY-ARCHITECTURE](SECURITY-ARCHITECTURE.md) §A7.

## 1. Non-negotiable rules

1. **Separated authority.** All infrastructure write authority lives in the remediation plane:
   - a separate deployment (process role `remediate`);
   - a separate database role and audit store;
   - separate workload identities;
   - separate customer-granted write principals.

   The read plane cannot obtain write credentials.
2. **No AI authority.** No model ever holds credentials, calls the executor, approves a plan, or edits an approved plan. A model may *suggest* a plan, which becomes a typed draft that humans and deterministic checks must process.
3. **Exact-action approval.** An approval is bound to the plan's content digest, its target resources, its preconditions and an expiry. Any change to the plan invalidates the approval.
4. **Least privilege, short-lived.** Execution credentials are minted per execution, scoped to the plan's target resources and action types, and expire at the end of the execution window.
5. **Everything audited.** Every state transition, credential issuance, provider call and verification result is in the append-only remediation audit log, which is signed and anchored.
6. **Fail safe.** On any unexpected state, precondition failure or loss of verification, the execution stops in a safe state and alerts. It never improvises.

## 2. Remediation plan model

A **typed plan** (`ca-remediation-plan/<version>`) contains:

| Field | Content |
|---|---|
| `plan_id`, `plan_digest` | Content-addressed identity |
| `tenant_id`, `scope` | Accounts, regions, resources (`car:` IDs) |
| `motivation` | Recommendation, finding or incident IDs, with evidence citations |
| `actions` | Ordered list of typed actions from the **action catalog** (for example `k8s.deployment.rollback`, `k8s.configmap.setValue`, `aws.autoscaling.setDesiredCapacity`, `aws.ec2.securityGroup.revokeIngress`, `azure.vm.resize`, `volume.snapshotThenDelete`). Free-form scripts and shell commands are not allowed |
| `parameters` | Fully resolved values; no expressions evaluated at run time |
| `preconditions` | Deterministic checks of current state that must hold immediately before each action (for example the current value equals the value the plan was built on, or a resource is not modified after time T) |
| `expected_effect` | Post-conditions and verification signals |
| `rollback` | The compensating action for each step, or `irreversible` with an explicit flag |
| `blast_radius` | Resources and services affected, from the dependency graph, with coverage gaps listed |
| `risk` | Reversibility, blast radius, change-risk score, timing (maintenance window) |
| `execution_policy` | Step concurrency, pause points, timeouts, stop conditions |

## 3. Lifecycle

```mermaid
stateDiagram-v2
  [*] --> draft
  draft --> previewed: dry run and blast-radius assessment
  previewed --> pending_approval: submitted
  pending_approval --> approved: approval bound to plan digest
  pending_approval --> rejected
  approved --> expired: approval window passed
  approved --> executing: preconditions verified, credential issued
  executing --> paused: pause point or stop condition
  paused --> executing: resumed by approver
  executing --> verifying: all steps applied
  verifying --> succeeded: post-conditions hold
  verifying --> failed_verification
  executing --> halted: emergency stop or precondition failure
  failed_verification --> rolling_back: rollback approved or pre-authorized
  halted --> rolling_back
  rolling_back --> rolled_back
  rolling_back --> needs_manual_intervention
  succeeded --> [*]
  rejected --> [*]
  expired --> [*]
  rolled_back --> [*]
  needs_manual_intervention --> [*]
```

The lifecycle is a typed state machine persisted in PostgreSQL, with database-enforced transitions (CA-PAD-007), as the existing run state machine is.

## 4. Controls in detail

| Control | Design |
|---|---|
| **Dry run and preview** | Uses provider dry-run where available (Kubernetes server-side dry run, AWS `DryRun`, Azure what-if, Terraform plan for IaC-managed resources); otherwise a simulated diff against the current snapshot, labelled as simulated |
| **IaC awareness** | If a resource is managed by IaC (detected from tags, state references or GitOps controllers), the default action is to *generate a change to the IaC source* (a pull request) instead of changing the live resource, to avoid drift |
| **Blast-radius assessment** | Bounded traversal of the dependency graph from targets; lists affected resources and services; coverage gaps in the traversed scope are shown and raise the risk level |
| **Precondition verification** | Fresh read-only acquisition of the targets immediately before each step; compares against plan expectations; a mismatch halts |
| **Human approval** | The approver sees the plan, preview, blast radius, risk and evidence. The approval records approver identity, MFA assertion, plan digest, scope, expiry and comment. Separation of duties: the author cannot approve; high-risk plans need two approvers |
| **Short-lived execution permission** | Credential broker mints write credentials scoped to target resources and action types for the execution window only (for example an AWS session policy restricting the role, an Azure custom role assignment with time-bound activation, a GCP short-lived token with IAM conditions, or a Kubernetes token for a Role with `resourceNames`) |
| **Idempotent execution** | Each step has an idempotency key; the executor checks the current state before applying; re-running a completed step is a no-op |
| **Recovery verification** | After execution, fresh read-only acquisition plus the expected-effect checks, and for incident remediation a re-run of the investigation symptoms; results are evidence |
| **Rollback and compensation** | Per-step compensating actions where the action type supports them; irreversible actions require a stricter approval policy and cannot be pre-authorized |
| **Emergency stop and revocation** | A tenant-level and global kill switch halts all executions and revokes issued write credentials; customers can also revoke the write principal in their own cloud at any time; drills are part of the security gate |
| **Audit** | Signed, hash-chained remediation log; exportable to the customer's SIEM |

## 5. Policy-governed autonomy (later)

After human-approved execution has a verified operating record (CA-MS-27, CA-REL-7), a tenant may **pre-authorize** narrowly defined actions. A pre-authorization is a policy (CA-PAD-016) that names:
- the action types: only those flagged `low_risk` and `reversible` in the action catalog;
- the scope;
- the triggering conditions;
- the maximum blast radius;
- rate limits;
- time windows;
- an expiry;
- the accountable human owner.

Each autonomous execution still goes through the same plan, precondition, credential, verification and audit pipeline. Only the approval step is replaced by a policy evaluation, recorded with the policy version. Autonomy never applies to irreversible actions, IAM or security-control changes, deletions of data, or actions whose blast radius includes unknown coverage.

## 6. Release staging

| Release | Remediation capability |
|---|---|
| CA-REL-4 | Typed plans and previews, **export only**: IaC pull requests, CLI runbooks, tickets. No product write credentials anywhere |
| CA-REL-7 (CA-MS-26) | Human-approved execution for a small action catalog on Kubernetes and one cloud, behind the security gate |
| CA-REL-7 (CA-MS-27) | Policy pre-authorized low-risk actions, per tenant opt-in |
