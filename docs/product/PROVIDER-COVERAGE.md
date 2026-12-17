# Provider and resource coverage

**Status: PROPOSED** coverage plan. **This is the only place where coverage is stated.** A cell becomes "Internally verified" only when its feature is implemented and verified in the way the [validation strategy](VALIDATION-STRATEGY.md) requires, and the change cites the commit and evidence. Target releases are **Proposed** plans, not commitments.

Baseline: `72dac11`. Everything except the Kubernetes subset in §2 is **Not started** today.

## 1. Coverage levels (C1 to C7)

Coverage levels say **what the product does** for a provider and category. They are different from **validation layers V1 to V7** in [VALIDATION-STRATEGY](VALIDATION-STRATEGY.md), which say **how a claim was checked**. A cell is written as a coverage level plus a status, for example "AWS compute, C1 to C3, Internally verified (V1 to V3)". Revision 1 of this package used L1 to L7 for both; those labels are retired to avoid ambiguity.

| Level | Capability | Meaning when verified |
|---|---|---|
| C1 | Inventory | Resources of the category are discovered, identified (`car:` IDs) and kept current, with coverage claims and gaps |
| C2 | Change history | Changes are detected with intervals and, where provider audit evidence exists, actors |
| C3 | Relationships | Typed edges to related resources, with validity intervals |
| C4 | RCA evidence | The category's changes and states are usable as cited evidence by at least one verified causal mechanism |
| C5 | Posture | Versioned misconfiguration and compliance rules evaluated with evidence |
| C6 | Cost | Cost attributed to the resources, with waste and optimization signals |
| C7 | Remediation | Typed remediation actions available (export-only plans from CA-REL-5; execution only in CA-REL-8) |

Health monitoring (CA-MS-28) is not a separate level: it needs C1 and C2 plus a health signal catalog entry for the category.

## 2. Kubernetes: current state in detail

### 2.1 Conditions that apply to every Kubernetes claim below

| Condition | Value at the baseline |
|---|---|
| Kubernetes version tested | **v1.37.0 only**, the `kindest/node` image pinned by digest in [deploy/kind/cluster.yaml](../../deploy/kind/cluster.yaml). No other server version, and no managed distribution (EKS, AKS, GKE, OKE), has been tested |
| Cluster type | Disposable kind clusters only. The collector refuses any API server that is not loopback (`127.0.0.1`, `::1`, `localhost`) |
| Scope | One namespace per run, read-only ServiceAccount token; Secrets are never read |
| Resources listed and watched | Pods, ReplicaSets, Deployments and Events (`v1`, `apps/v1`), namespaced; plus pod logs and declared projection ConfigMaps from the recording versions below |
| Data | Synthetic workloads only; data classification `synthetic` |
| Verification | Developer-authored CI jobs (`collector-kind`, `collector-watch-kind`, `collector-logs-kind`, `collector-configmap-kind`) and the CA-P2-007a/b development-set evaluations. Validation layers V1 to V4 only; no V5 |

### 2.2 What each recording version captures

A capability exists only for runs that pin a recording version which captures it. Older versions are unchanged and still replay.

| Recording | Adds | Observation kinds | Contract profile |
|---|---|---|---|
| 0.1, 0.2 | List snapshots with declared coverage windows (0.1) or snapshot instants (0.2) | 0.1, 0.2 | 1, 2 |
| 0.3 | Collector provenance | 0.2 | 2 |
| 0.4 | List plus watch with resourceVersions and bookmarks; observed times and deletions | 0.3 | 3 |
| 0.5 | Pod logs from the Kubernetes API, typed log templates | 0.4 | 4 |
| 0.6 | Completeness classification and a predefined incident window | 0.4 | 4 |
| 0.7 | As 0.6, with Events **explicitly not collected** (owner decision of 2026-11-14, scoped to the synthetic rollout milestone) | 0.4 | 4 |
| 0.8 | As 0.7, plus declared projection ConfigMaps (declared numeric keys only) | 0.5 | 5 |

### 2.3 Coverage by resource and signal

| Resource or signal | C1 | C2 | C3 | C4 | Version conditions |
|---|---|---|---|---|---|
| Pods | Internally verified | Internally verified (watch, from recording 0.4) | Partially implemented (pod to ReplicaSet to Deployment via owner references in evidence) | Internally verified (both mechanisms need `pod` evidence) | One namespace, kind v1.37.0 |
| Deployments, ReplicaSets | Internally verified | Internally verified (rollouts, from recording 0.4) | Partially implemented | Internally verified (`rollout_limit_reduction` needs `deployment_rollout`) | As above |
| Events | Internally verified (recordings 0.1 to 0.6) | Not applicable | Not applicable | Not started: no mechanism reads `k8s_event`; Events cannot corroborate (004d) | Not collected in recordings 0.7 and 0.8 |
| Pod logs (typed templates) | Internally verified (recording 0.5 onwards) | Not applicable | Not applicable | Internally verified (both mechanisms need `log_line`) | Only workloads using the declared log envelope; log template catalog 0.1 or 0.2 |
| Declared projection ConfigMaps (D8, D13) | Internally verified (recording 0.8 only) | Internally verified (recording 0.8 only) | Internally verified (mounting pods) | Internally verified (`config_limit_reduction` needs `configmap_change`, observation kinds 0.5, contract profile 5; rule profile 4 adds the consumption-consistency prerequisite of catalog 0.2) | Dedicated numeric-limit ConfigMaps only; no general ConfigMaps; never Secrets |
| Nodes, Services, Ingress, HPA, PVC, StatefulSets, DaemonSets, Jobs | Disposable-cluster verified through the adapter on kind v1.37.0 (CA-MS-05; integrated 2026-12-15 by PR #60, merge `72193a6`) | Disposable-cluster verified (one live change observed per type), pending integration | Disposable-cluster verified for the edges present in the synthetic workloads, others fixture verified; pending integration (edge records only; graph storage CA-MS-08) | Not started (CA-MS-09) | kind v1.37.0 only, single node, synthetic workloads; gaps, relists, throttling and limits fixture verified only; Nodes only under an explicit cluster grant ([CA-MS-05 §5](../platform/ca-ms-05/README.md#coverage)) |
| CRDs, PersistentVolumes, NetworkPolicies, Gateway API, RBAC objects, other cluster-scoped objects | Not started | Not started | Not started | Not started | — |
| Real (non-kind) clusters and other Kubernetes versions | Not started; target CA-REL-1 | — | — | — | Today the client refuses non-loopback servers |
| Managed Kubernetes (EKS, AKS, GKE, OKE) control-plane metadata | Not started; via the cloud adapters | — | — | — | — |

"Internally verified" in this table means verified by developer-authored checks on kind v1.37.0 with synthetic data. It does not mean independently evaluated, correct in general, or verified on any other Kubernetes version.

## 3. Provider by category matrix

Cell format: **current status → target release for C1 to C3** (inventory, change history, relationships). C4 to C7 targets are in §4. Targets follow [MASTER-ROADMAP](MASTER-ROADMAP.md) revision 2 and the provider order in [CA-OD-001](OWNER-DECISIONS.md). All current statuses are "Not started" unless stated.

| Category | AWS | Azure | GCP | Oracle Cloud | Kubernetes | Private cloud (vSphere, OpenStack) | On-premises |
|---|---|---|---|---|---|---|---|
| Compute (VMs, scale groups) | Partially implemented (EC2 instance C1 to C3, synthetic fixtures only, internally verified V1 and V2; not sandbox-verified; CA-MS-06) → REL-1 | Not started → REL-1 | Not started → REL-5 | Not started → REL-6 | Partially implemented (pods, §2) → REL-1 | Not started → REL-6 | Not started → REL-6 |
| Containers and orchestration | Not started → REL-1 (EKS, ECS) | Not started → REL-1 (AKS) | Not started → REL-5 (GKE) | Not started → REL-6 (OKE) | Internally verified for the §2 subset → REL-1 general | Not started → REL-6 | Not started → REL-6 |
| Serverless | Not started → REL-1 (Lambda) | Not started → REL-1 (Functions) | Not started → REL-5 (Cloud Run, Functions) | Not started → REL-6 | Not applicable | Not applicable | Not applicable |
| Networking (VPC/VNet, subnets, routes, security groups/NSGs, peering, NAT) | Partially implemented (VPC, subnet and security group inventory and relationships, synthetic fixtures only; no change history; not sandbox-verified; CA-MS-06) → REL-1 | Not started → REL-1 | Not started → REL-5 | Not started → REL-6 | Not started → REL-1 (Services, NetworkPolicies) | Not started → REL-6 | Not started → REL-6 |
| Load balancing and edge (LB, CDN, WAF, API gateways) | Not started → REL-1 (LB), REL-5 (CDN, WAF) | Not started → REL-1 (LB), REL-5 | Not started → REL-5 | Not started → REL-6 | Not started → REL-1 (Ingress, Gateway API) | Not started → REL-6 | Not started → REL-6 |
| DNS | Not started → REL-5 | Not started → REL-5 | Not started → REL-5 | Not started → REL-6 | Not applicable | Not started → REL-6 | Not started → REL-6 |
| Storage (object, block, file) metadata | Not started → REL-1 | Not started → REL-1 | Not started → REL-5 | Not started → REL-6 | Not started → REL-1 (PV, PVC) | Not started → REL-6 | Not started → REL-6 |
| Databases (relational, NoSQL, cache, warehouse) | Not started → REL-1 (RDS, Aurora, DynamoDB, ElastiCache) | Not started → REL-1 (SQL, Cosmos DB, Cache for Redis) | Not started → REL-5 | Not started → REL-6 | Not applicable | Not started → REL-6 | Not started → REL-6 |
| Messaging and streaming | Not started → REL-5 | Not started → REL-5 | Not started → REL-5 | Not started → REL-6 | Not applicable | Not applicable | Not started → REL-6 |
| Identity and access (metadata, policies, no secrets) | Not started → REL-1 | Not started → REL-1 | Not started → REL-5 | Not started → REL-6 | Not started → REL-1 (RBAC objects) | Not started → REL-6 | Not started → REL-6 |
| Secrets and keys (metadata only, never values) | Not started → REL-5 | Not started → REL-5 | Not started → REL-5 | Not started → REL-6 | Never (Secrets are excluded) | Not started → REL-6 | Not started → REL-6 |
| Security services (findings ingestion) | Not started → REL-5 | Not started → REL-5 | Not started → REL-5 | Not started → REL-6 | Not applicable | Not applicable | Not applicable |
| Observability (metrics, logs, traces as evidence) | Not started → REL-5 (CloudWatch) | Not started → REL-5 (Azure Monitor) | Not started → REL-5 (Cloud Monitoring) | Not started → REL-6 | Not started → REL-5 (Prometheus, Loki, OpenTelemetry) | Not started → REL-6 | Not started → REL-6 |
| Management and governance (orgs, policies, tags) | Not started → REL-5 | Not started → REL-5 | Not started → REL-5 | Not started → REL-6 | Not applicable | Not started → REL-6 | Not applicable |
| Cost and billing | Not started → REL-5 | Not started → REL-5 | Not started → REL-5 | Not started → REL-6 | Not started → REL-5 (allocation) | Not started → REL-6 | Not started → REL-6 |
| AI and ML services | Not started → REL-6 | Not started → REL-6 | Not started → REL-6 | Not started → REL-6 | Not applicable | Not applicable | Not applicable |
| Analytics | Not started → REL-6 | Not started → REL-6 | Not started → REL-6 | Not started → REL-6 | Not applicable | Not applicable | Not applicable |
| Developer and CI/CD (deploy events as change evidence) | Not started → REL-5 | Not started → REL-5 | Not started → REL-5 | Not started → REL-6 | Not started → REL-5 (GitOps controllers) | Not applicable | Not started → REL-6 |
| Hybrid and edge | Not started → REL-6 | Not started → REL-6 | Not started → REL-6 | Not started → REL-6 | Not applicable | Not started → REL-6 | Not started → REL-6 |
| Backup and recovery | Not started → REL-6 | Not started → REL-6 | Not started → REL-6 | Not started → REL-6 | Not applicable | Not started → REL-6 | Not started → REL-6 |

**CA-MS-03 note (integrated, PR #57).** The synthetic resource type registry `ca-resource-registry/0.1` declares entries for Kubernetes, AWS, Azure and GCP types. A declared capability is not a verified capability: those entries carry synthetic vectors only, no provider adapter exists, and **no cell in this matrix changes**. Coverage cells change only when an adapter reaches the level with evidence ([implementation record](../platform/ca-ms-03/implementation-record.md#urm-002)).

**CA-MS-05 note (draft PR #60, pending integration, 2026-12-14; integrated 2026-12-15 by PR #60, merge `72193a6`, [integration record](../platform/ca-ms-05/README.md#integration)).** The k8s-core adapter covers eleven Kubernetes types at C1 to C3 against recorded synthetic fixtures and mocks, and, after the owner approved the `k8s-adapter-kind` job (G2), through the adapter path on a disposable kind v1.37.0 cluster with real-token authorization tests ([coverage matrix](../platform/ca-ms-05/README.md#coverage)). The row for the eight new types states that level and is **pending integration**. The owner classified CA-FEAT-ING-005 as Internally verified within this fixture and disposable-cluster scope (2026-12-14); this matrix's cells change only when the work is integrated on `main`, and then only within that scope. Rows for Pods, Deployments and ReplicaSets keep their collector-based status. Real clusters, managed distributions and versions other than v1.37.0 remain outstanding.

**CA-MS-06 note (integrated 2026-12-17 by PR #63, merge `b9292b3`, [integration record](../platform/ca-ms-06/integration-record.md)).** The AWS cells above are internally verified against recorded synthetic responses only (V1 contract and unit tests, V2 recorded-response replay, CI PostgreSQL). No cell is sandbox-verified (V3) or higher. CloudTrail changes carry no actor and no interval (protocol 0.3, [CA-DEC-010](../architecture/adr/CA-DEC-010.md), Proposed). The other AWS categories stay Not started.

## 4. Higher coverage levels by release

| Level | CA-REL-1 Internal engineering MVP | CA-REL-4 Minimum commercial release | CA-REL-5 Optional capabilities | CA-REL-6 Enterprise | CA-REL-7 and 8 |
|---|---|---|---|---|---|
| C4 RCA evidence | Kubernetes, AWS and Azure categories in the MVP set, for change-induced incident mechanisms | Mechanism catalog evaluated at V5 (CA-MS-33) | Plus GCP; observability signals | Plus Oracle Cloud, private cloud, on-premises | Cross-provider causal chains |
| C5 Posture | — | — | Baseline rules and benchmarks for AWS, Azure, Kubernetes (GCP when added) | Compliance framework mappings | Attack paths |
| C6 Cost | — | — | Cost ingestion, attribution, waste, rightsizing for AWS and Azure (GCP when added) | Oracle and private-cloud rate cards | Forecasting and predictive cost risk |
| C7 Remediation | — | — | Typed plans, export only (no execution) | Same | Human-approved execution, then policy pre-authorized low-risk actions (CA-REL-8) |

## 5. Rules for changing this matrix

1. A status may move to "Implemented" or "Internally verified" only in a change that cites the commit and the verification evidence, including the validation layers (V1 to V7) used.
2. Target releases change only by a roadmap revision approved by the product owner.
3. Marketing, sales and documentation may state coverage only as shown here, including the level, status and version conditions. "Supports AWS" alone is not an allowed claim; "AWS compute inventory and change history (C1, C2; internally verified)" is. For Kubernetes, the tested server version must be stated.
