# Provider and resource coverage

**Status: PROPOSED** coverage plan. **This is the only place where coverage is stated.** A cell becomes "Internally verified" only when its feature is implemented and verified in the way the [validation strategy](VALIDATION-STRATEGY.md) requires, and the change cites the commit and evidence. Target releases are **Proposed** plans, not commitments.

Baseline: `72dac11`. Everything except the Kubernetes rows in §2 is **Not started** today.

## 1. Capability levels

Each provider, category and capability cell carries a status (see [README](README.md)) and, where planned, a target release.

| Level | Capability | Meaning when verified |
|---|---|---|
| L1 | Inventory | Resources of the category are discovered, identified (`car:` IDs) and kept current, with coverage claims and gaps |
| L2 | Change history | Changes are detected with intervals and, where provider audit evidence exists, actors |
| L3 | Relationships | Typed edges to related resources, with validity intervals |
| L4 | RCA evidence | The category's changes and states are usable as cited evidence by at least one verified causal mechanism |
| L5 | Posture | Versioned misconfiguration and compliance rules evaluated with evidence |
| L6 | Cost | Cost attributed to the resources, with waste and optimization signals |
| L7 | Remediation | Typed remediation actions available (planned only; execution in CA-REL-7) |

## 2. Kubernetes: current state in detail

| Resource or signal | L1 | L2 | L3 | L4 | Notes |
|---|---|---|---|---|---|
| Pods | Internally verified (one namespace, kind) | Internally verified (list and watch) | Partially implemented (pod to ReplicaSet to Deployment via owner references in evidence) | Internally verified (both mechanisms) | Synthetic data only |
| Deployments, ReplicaSets | Internally verified | Internally verified (rollouts) | Partially implemented | Internally verified (`rollout_limit_reduction`) | — |
| Events | Internally verified (list and watch) | Not applicable | Not applicable | Not started (Events cannot corroborate, 004d) | Not collected in recording 0.7 |
| Pod logs (typed templates) | Internally verified | Not applicable | Not applicable | Internally verified | Only workloads using the declared log envelope |
| Declared projection ConfigMaps (D8) | Internally verified | Internally verified | Internally verified (mounting pods) | Internally verified (`config_limit_reduction`, rule profile 4) | Dedicated numeric-limit ConfigMaps only; no general ConfigMaps; never Secrets |
| Nodes, Services, Ingress, HPA, PVC, StatefulSets, DaemonSets, Jobs, CRDs, cluster-scoped objects | Not started; target CA-REL-1 for core workload, network and scaling types | Not started | Not started | Not started | — |
| Real (non-kind) clusters | Not started; target CA-REL-1 | — | — | — | Today the client refuses non-loopback servers |
| Managed Kubernetes (EKS, AKS, GKE, OKE) control-plane metadata | Not started; via the cloud adapters | — | — | — | — |

## 3. Provider by category matrix

Cell format: **current status → target release for L1 to L3** (inventory, change history, relationships). L4 to L7 targets are in §4. All current statuses are "Not started" unless stated.

| Category | AWS | Azure | GCP | Oracle Cloud | Kubernetes | Private cloud (vSphere, OpenStack) | On-premises |
|---|---|---|---|---|---|---|---|
| Compute (VMs, scale groups) | Not started → REL-1 | Not started → REL-1 | Not started → REL-3 | Not started → REL-5 | Partially (pods) → REL-1 | Not started → REL-5 | Not started → REL-5 |
| Containers and orchestration | Not started → REL-1 (EKS, ECS) | Not started → REL-1 (AKS) | Not started → REL-3 (GKE) | Not started → REL-5 (OKE) | Internally verified for the §2 subset → REL-1 general | Not started → REL-5 | Not started → REL-5 |
| Serverless | Not started → REL-1 (Lambda) | Not started → REL-1 (Functions) | Not started → REL-3 (Cloud Run, Functions) | Not started → REL-5 | Not applicable | Not applicable | Not applicable |
| Networking (VPC/VNet, subnets, routes, security groups/NSGs, peering, NAT) | Not started → REL-1 | Not started → REL-1 | Not started → REL-3 | Not started → REL-5 | Not started → REL-1 (Services, NetworkPolicies) | Not started → REL-5 | Not started → REL-5 |
| Load balancing and edge (LB, CDN, WAF, API gateways) | Not started → REL-1 (LB), REL-3 (CDN, WAF) | Not started → REL-1 (LB), REL-3 | Not started → REL-3 | Not started → REL-5 | Not started → REL-1 (Ingress, Gateway API) | Not started → REL-5 | Not started → REL-5 |
| DNS | Not started → REL-3 | Not started → REL-3 | Not started → REL-3 | Not started → REL-5 | Not applicable | Not started → REL-5 | Not started → REL-5 |
| Storage (object, block, file) metadata | Not started → REL-1 | Not started → REL-1 | Not started → REL-3 | Not started → REL-5 | Not started → REL-1 (PV, PVC) | Not started → REL-5 | Not started → REL-5 |
| Databases (relational, NoSQL, cache, warehouse) | Not started → REL-1 (RDS, Aurora, DynamoDB, ElastiCache) | Not started → REL-1 (SQL, Cosmos DB, Cache for Redis) | Not started → REL-3 | Not started → REL-5 | Not applicable | Not started → REL-5 | Not started → REL-5 |
| Messaging and streaming | Not started → REL-3 | Not started → REL-3 | Not started → REL-3 | Not started → REL-5 | Not applicable | Not applicable | Not started → REL-5 |
| Identity and access (metadata, policies, no secrets) | Not started → REL-1 | Not started → REL-1 | Not started → REL-3 | Not started → REL-5 | Not started → REL-1 (RBAC objects) | Not started → REL-5 | Not started → REL-5 |
| Secrets and keys (metadata only, never values) | Not started → REL-3 | Not started → REL-3 | Not started → REL-3 | Not started → REL-5 | Never (Secrets are excluded) | Not started → REL-5 | Not started → REL-5 |
| Security services (findings ingestion) | Not started → REL-4 | Not started → REL-4 | Not started → REL-4 | Not started → REL-5 | Not applicable | Not applicable | Not applicable |
| Observability (metrics, logs, traces as evidence) | Not started → REL-3 (CloudWatch) | Not started → REL-3 (Azure Monitor) | Not started → REL-3 (Cloud Monitoring) | Not started → REL-5 | Not started → REL-3 (Prometheus, Loki, OpenTelemetry) | Not started → REL-5 | Not started → REL-5 |
| Management and governance (orgs, policies, tags) | Not started → REL-3 | Not started → REL-3 | Not started → REL-3 | Not started → REL-5 | Not applicable | Not started → REL-5 | Not applicable |
| Cost and billing | Not started → REL-3 | Not started → REL-3 | Not started → REL-3 | Not started → REL-5 | Not started → REL-3 (allocation) | Not started → REL-5 | Not started → REL-5 |
| AI and ML services | Not started → REL-5 | Not started → REL-5 | Not started → REL-5 | Not started → REL-5 | Not applicable | Not applicable | Not applicable |
| Analytics | Not started → REL-5 | Not started → REL-5 | Not started → REL-5 | Not started → REL-5 | Not applicable | Not applicable | Not applicable |
| Developer and CI/CD (deploy events as change evidence) | Not started → REL-3 | Not started → REL-3 | Not started → REL-3 | Not started → REL-5 | Not started → REL-3 (GitOps controllers) | Not applicable | Not started → REL-5 |
| Hybrid and edge | Not started → REL-5 | Not started → REL-5 | Not started → REL-5 | Not started → REL-5 | Not applicable | Not started → REL-5 | Not started → REL-5 |
| Backup and recovery | Not started → REL-5 | Not started → REL-5 | Not started → REL-5 | Not started → REL-5 | Not applicable | Not started → REL-5 | Not started → REL-5 |

## 4. Higher capability levels by release

| Level | CA-REL-1 MVP | CA-REL-3 Private beta | CA-REL-4 Commercial V1 | CA-REL-5 Enterprise | CA-REL-6 and 7 |
|---|---|---|---|---|---|
| L4 RCA evidence | Kubernetes, AWS and Azure categories in the MVP set, for change-induced incident mechanisms | Plus GCP; observability signals | Expanded mechanism catalog | Plus OCI, private cloud, on-premises | Cross-provider causal chains |
| L5 Posture | — | Baseline misconfiguration rules for MVP categories | Benchmarks for AWS, Azure, GCP and Kubernetes | Compliance framework mappings | Continuous assurance |
| L6 Cost | — | Cost ingestion and attribution for AWS, Azure, GCP | Waste and rightsizing | Commitments and forecasting | Predictive cost risk |
| L7 Remediation | — | — | Typed plans, export only (no execution) | Same | Human-approved execution (REL-7), then policy-preauthorized low-risk actions |

## 5. Rules for changing this matrix

1. A status may move to "Implemented" or "Internally verified" only in a change that cites the commit and the verification evidence.
2. Target releases change only by a roadmap revision approved by the product owner.
3. Marketing, sales and documentation may state coverage only as shown here, including the level and status. "Supports AWS" alone is not an allowed claim; "AWS compute inventory and change history (internally verified)" is.
