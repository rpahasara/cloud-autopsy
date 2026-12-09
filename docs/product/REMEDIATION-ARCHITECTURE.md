# Remediation architecture

**Status: PROPOSED** (decision [CA-PAD-011](DECISION-REGISTER.md)). **Nothing is implemented, and the current product has no write path to any infrastructure.** The Phase 1 [charter](../product-charter.md) and the [SRS](../srs.md) §2.3 exclude remediation and Kubernetes write permissions. That exclusion stands until the charter amendment in CA-PAD-001 is approved. Export-only plans are targeted for CA-REL-5 (CA-MS-31). Execution against customer infrastructure is targeted for CA-REL-8 only, after the security gates in [SECURITY-ARCHITECTURE](SECURITY-ARCHITECTURE.md) §A7.

The existing read-only implementation boundary (CA-FR-014, CA-SEC-001, CA-SEC-002) is preserved for every read-plane component in every release.

## 1. Non-negotiable rules

1. **Separated authority.** All infrastructure write authority lives in the remediation plane:
   - a separate deployment (process role `remediate`);
   - a separate database role and audit store;
   - separate workload identities;
   - separate customer-granted write principals.

   The read plane cannot obtain write credentials.
2. **No AI authority.** No model ever holds cloud or cluster credentials of any kind, read or write, calls the executor, approves a plan, edits an approved plan, or evaluates an autonomy policy. A model may *suggest* a plan, which becomes a typed draft that humans and deterministic checks must process. This holds in every release, including policy-governed autonomy (§5).
3. **Exact-action approval.** An approval is bound to the plan's content digest, its target resources, its preconditions and an expiry. Any change to the plan invalidates the approval.
4. **Least privilege, short-lived.** Execution credentials are minted per execution, scoped to the plan's target resources and action types, and expire at the end of the execution window.
5. **Everything audited.** Every state transition, credential issuance, provider call and verification result is in the append-only remediation audit log, which is signed and anchored.
6. **Fail safe.** On any unexpected state, precondition failure or loss of verification, the execution stops starting new steps and alerts. It never improvises.
7. **Honest about limits.** The product never promises that an operation can be stopped mid-flight or reversed. §4.1 states what emergency stop and rollback can and cannot do.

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
| **Rollback and compensation** | Conditional (§4.1). Per-step compensating actions where the action type and provider support them; irreversible actions require a stricter approval policy and cannot be pre-authorized |
| **Emergency stop and revocation** | A tenant-level and global kill switch stops further steps from starting and revokes issued write credentials where the provider allows. Customers can also revoke the write principal in their own cloud at any time. Limits are in §4.1; drills are part of the security gate |
| **Audit** | Signed, hash-chained remediation log; exportable to the customer's SIEM |

### 4.1 What emergency stop and rollback can and cannot do

**Emergency stop:**
- **Can:** prevent any further step from starting; cancel queued steps; revoke issued short-lived credentials and, where the provider supports it, invalidate active sessions; refuse new executions for the tenant or globally until cleared.
- **Cannot:** recall a provider API call that the provider has already accepted. Many provider operations are asynchronous (for example an instance resize, a scaling activity, a database modification or a Kubernetes rollout) and continue after the call returns. Credential revocation may also take effect only after the provider's own propagation delay.
- **So:** after a stop, the plane re-reads the affected resources, records which steps were not started, which completed and which were in flight, and marks in-flight steps `outcome_unknown` until fresh evidence settles them. The product states this in the UI and the remediation report.

**Rollback:**
- **Offered only when all of these hold:** the action type declares a compensating action; the provider supports it for this resource; and a fresh read shows the resource still in the state the plan produced. If someone or something changed the resource since, rollback is not offered automatically, because it could overwrite a newer change.
- **Otherwise:** the plan is marked `irreversible` or `needs_manual_intervention`, with the evidence. Some changes cannot be reversed at all (for example deleted data without a snapshot, or a replaced resource with a new identity), and the action catalog flags them in advance.
- **Rollback is a new execution** with its own preconditions, credentials and audit. It is not a guaranteed undo.

## 5. Policy-governed autonomy (later)

After human-approved execution has a verified operating record (CA-MS-27, CA-REL-8), a tenant may **pre-authorize** narrowly defined actions. A pre-authorization is a policy (CA-PAD-016) that names:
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
| CA-REL-1 to CA-REL-4 | None. Deterministic recommendations only (CA-MS-29); no plans, no write credentials anywhere |
| CA-REL-5 (CA-MS-31) | Typed plans and previews, **export only**: IaC pull requests, CLI runbooks, tickets. No product write credentials anywhere |
| CA-REL-8 (CA-MS-26) | Human-approved execution for a small action catalog on Kubernetes and one cloud, behind the security gate |
| CA-REL-8 (CA-MS-27) | Policy pre-authorized low-risk actions, per tenant opt-in |
