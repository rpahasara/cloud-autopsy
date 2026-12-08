# Universal resource model

**Status: PROPOSED** (decision [CA-PAD-004](DECISION-REGISTER.md)). Nothing in this document is implemented. The existing observation and evidence contracts are the foundation, and are preserved byte-identically.

## 1. Design goals

1. **Stable identity** for any resource across providers, organizations, accounts, subscriptions, projects, regions, clusters and tenants.
2. **Native semantics preserved.** Provider properties are kept verbatim (after minimization) beside a small normalized core. Normalization never discards meaning.
3. **Provenance on every fact.** Each state, relationship and change is derived from cited observations, with timestamp uncertainty.
4. **History by construction.** The state at any past time is reconstructed from append-only observations, with explicit unknowns where coverage is missing.
5. **Explicit evolution.** Resource types, schemas and mappings are versioned with exact-match pins, as the existing contracts are.

## 2. Layering

```mermaid
flowchart TB
  O[Observations: atomic, provenance-bearing facts, existing contract] --> S[Resource snapshots: state of one resource at an observed interval]
  O --> L[Relationship assertions: typed edges with validity intervals]
  S --> C[Change records: diffs between successive snapshots, with ordering certainty]
  S & L --> G[Inventory and dependency graph at time T]
  C --> T[Timelines for investigation, posture and cost]
```

- **Observations** are unchanged in meaning: the existing evidence identity, content digest, timestamp provenance and acquisition-batch coverage.
- New **observation kinds** carry provider resource state (for example `resource_state`, `resource_deleted`, `change_event`, `cost_line`, `metric_series_summary`, `policy_result`). They are registered in a new observation-kinds version and a new contract profile. Profiles 1 to 5 are not changed.
- **Snapshots, relationships and change records** are *derived data*. They can always be recomputed from observations, and they cite them.

## 3. Resource identity

### 3.1 Canonical resource identifier

A resource is identified by a canonical, provider-qualified identifier (`CA-URM` identity, contract `ca-resource-identity/0.1`, Proposed):

```
car:<provider>:<partition>:<scope-path>:<type>:<native-id>
```

| Component | Meaning | Examples |
|---|---|---|
| `provider` | Registered provider key | `aws`, `azure`, `gcp`, `oci`, `k8s`, `vsphere`, `openstack`, `onprem` |
| `partition` | Provider partition or sovereign cloud | AWS `aws`, `aws-cn`, `aws-us-gov`; Azure `public`, `usgov`, `china`; GCP `global` |
| `scope-path` | Ordered ownership scopes | AWS `account/region`; Azure `tenant/subscription/resource-group`; GCP `organization/folder/project/location`; Kubernetes `cluster-uid/namespace` |
| `type` | Registered resource type key | `aws.ec2.instance`, `azure.compute.virtualMachine`, `k8s.apps.deployment` |
| `native-id` | The provider's own immutable identifier where one exists | AWS ARN resource part; Azure resource ID; GCP full resource name; Kubernetes object UID |

Rules:
- **Immutable native IDs win over names.** Where a provider offers an immutable ID (Kubernetes UID, Azure resource GUID where present, GCP numeric ID), it is the `native-id`, and mutable names are attributes. Where only a name-based ID exists (many AWS ARNs), re-creation under the same name yields the same identifier. A `generation` attribute, derived from creation time or the provider's own generation evidence, distinguishes the two resources, and the ambiguity is recorded. It is never silently merged.
- **Identity is assigned by the registry binding, never by the payload.** The scope path comes from the adapter's registered account binding, as `cluster_id` and `namespace` come from the registry binding today. A payload claiming another account or tenant is rejected.
- **Tenant isolation.** Every identifier is stored with the platform `tenant_id`. The same `car:` identifier can exist in two tenants as two unrelated resources.
- **Existing evidence IDs map in.** A Kubernetes evidence observation's `(cluster_id, namespace, source_uid)` maps to `car:k8s:<cluster>:<cluster-uid>/<namespace>:<type>:<uid>`. Existing evidence IDs are unchanged.

### 3.2 Cross-provider identity links

Some resources are one thing seen from several providers. For example, an EKS node is also an EC2 instance and also a Kubernetes Node object. These are linked by **identity-link assertions**, never by merging records:
- `same_as`: provider evidence states it, for example the Kubernetes Node `providerID` equals the EC2 instance ID.
- `manages` and `backs`: one resource manages or is backed by another, for example an AKS node pool and a VM scale set.

Each link cites the observation that states it. Links inferred heuristically, for example by IP address, are typed `candidate_same_as` and are never used for causal joins until confirmed.

## 4. Resource types and capabilities

The **resource type registry** (`ca-resource-types/<version>`) is versioned. Each entry declares the following.

| Field | Meaning |
|---|---|
| `type` | Key, for example `aws.rds.dbInstance` |
| `category` | Normalized category from the [coverage taxonomy](PROVIDER-COVERAGE.md), for example `database.relational` |
| `native_type` | Provider's own type name and API version |
| `identity` | How the native ID and generation are extracted |
| `normalized_attributes` | The small core: name, region or location, lifecycle state, tags or labels (minimized), created time, size or SKU, network placement |
| `native_schema` | Reference to the provider schema version kept for native properties |
| `sensitive_fields` | Fields never stored, or stored only as digests (secrets, connection strings, user data, environment values) |
| `relationships` | Edge types this resource can declare, with direction |
| `capabilities` | What the platform can do for this type: `inventory`, `change_history`, `rca_evidence`, `posture_rules`, `cost_attribution`, `remediation_actions` |
| `acquisition` | Which adapter APIs supply it, with required permissions |

Capabilities are *declared* in the registry and *earned* in the coverage matrix: a capability appears as available only when its feature is verified.

## 5. Relationships and the dependency graph

### 5.1 Edge model

| Edge type | Meaning | Typical evidence |
|---|---|---|
| `contains` | Ownership scope | Account contains VPC; namespace contains pod |
| `runs_on` | Workload placement | Pod on node; container on VM |
| `attached_to` | Attachment | Volume to instance; ENI to instance |
| `routes_to` | Network path | Load balancer to target group to instance; Service to pods |
| `depends_on` | Declared or observed dependency | Function to queue; app to database (from configuration or traces) |
| `configured_by` | Configuration source | Deployment to ConfigMap; function to parameter |
| `secured_by` | Security control | Instance to security group; resource to IAM policy |
| `billed_to` | Cost allocation | Resource to cost centre or tag group |
| `same_as`, `manages`, `backs`, `candidate_same_as` | Identity links (§3.2) | Provider cross-references |

Every edge has:
- a source and target `car:` ID;
- a type;
- a validity interval with timestamp uncertainty;
- an assertion basis (`declared` from provider configuration, `observed` from runtime evidence, or `inferred` from a heuristic, which is never used as causal support);
- the citing observation IDs.

### 5.2 Storage

PostgreSQL edge tables with range-typed validity intervals, indexed by `(tenant_id, source)`, `(tenant_id, target)` and `(tenant_id, type)`. Traversals are bounded recursive queries with a declared depth and result limit (CA-PAD-005). Graph queries that hit a bound return an explicit "truncated" marker, never a silently partial answer.

## 6. Lifecycle, history and change

- **Snapshots.** A snapshot holds the normalized attributes and the native-properties digest of one resource over the interval the evidence supports. When a resource is not observed in a scan that proved coverage for its scope, the platform may infer it was deleted. Without proven coverage, the resource's state becomes **unknown**, never "deleted".
- **Change records.** A change record is the difference between two successive snapshots. It carries:
  - the change interval (from the last observation of the old state to the first of the new);
  - the actor, if provider audit evidence names one (CloudTrail, Azure Activity Log, GCP Audit Logs, the Kubernetes audit log). An actor is never inferred from other fields, as R2 already refuses to use `managedFields`;
  - the source: a provider change event or a snapshot diff.
- **Historical state reconstruction.** The state of the graph at time T is the set of snapshots and edges whose validity intervals contain T. Where an interval's boundary is uncertain, the answer reports "possibly present" with the uncertainty, as the engine's ordering rules already require.
- **Event and snapshot reconciliation.** Provider change events give timeliness; periodic scans give completeness. A change seen only in a scan has a wide interval. A change seen in an event and confirmed by a scan has a narrow one. Disagreements are recorded as conflicts, not resolved by preference.

## 7. Provenance and timestamp uncertainty

The existing rules apply unchanged:
- raw and parsed timestamps are both kept;
- each timestamp has a clock domain and an uncertainty interval;
- unknown or overlapping uncertainty stays unordered;
- no tie-breaking;
- resource versions and provider sequence tokens are never chronology unless a versioned rule says so for one scope (as `same_instance_sequence` does for one container instance).

New clock domains are registered per provider API: for example, each provider's control-plane event time, the provider's resource `lastModified` time, and the collector's `observed` bracket.

## 8. Provider-specific properties

Native properties are stored after **minimization**:
- fields declared sensitive are dropped or replaced by a digest;
- free text (descriptions, tags with personal data) is kept only where a capability needs it and the tenant's data policy allows it;
- the remainder is canonical JSON with a schema version.

Posture and cost rules may read native properties, and must declare which fields and which native schema version they read. A provider schema change produces a new registry version, and rules pinned to the old version report "not evaluated" rather than mis-reading.

## 9. Schema evolution and compatibility

| Change | Mechanism |
|---|---|
| New resource type | New registry version; additive |
| New normalized attribute | New registry version; rules opt in |
| Provider API change | New `native_schema` version; adapter declares both during transition |
| New observation kind | New kinds version and contract profile; older profiles unchanged |
| Identity rule change | New identity contract version; a mapping table from old to new IDs is recorded as evidence, never rewritten in place |

Compatibility stays **exact-match**: a run plan pins every version it uses, and replay uses those pins. Migrations stay forward-only and additive, as for 0001 to 0010.

## 10. Coverage taxonomy

The normalized categories used by the registry and the [coverage matrix](PROVIDER-COVERAGE.md) are:
- compute;
- containers and orchestration;
- serverless;
- networking;
- load balancing and edge;
- DNS;
- storage (object, block, file);
- databases (relational, non-relational, cache, warehouse);
- messaging and streaming;
- identity and access;
- secrets and keys (metadata only);
- security services;
- observability;
- management and governance;
- cost and billing;
- AI and ML services;
- analytics;
- developer and CI/CD;
- hybrid and edge;
- backup and recovery.
