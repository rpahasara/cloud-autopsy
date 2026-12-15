# Provider integration architecture

**Status: PROPOSED** (decisions [CA-PAD-008](DECISION-REGISTER.md), [CA-PAD-009](DECISION-REGISTER.md), [CA-PAD-017](DECISION-REGISTER.md)). Only the Kubernetes collector exists today, and it reads one namespace of a disposable kind cluster ([CURRENT-STATE](CURRENT-STATE.md)). **No cloud integration is to be activated without a separate GO**, and each provider's activation also needs the security review in [SECURITY-ARCHITECTURE](SECURITY-ARCHITECTURE.md).

## 1. Adapter model

An adapter is an out-of-process component that:
1. receives a **job** (tenant, provider account binding, declared scope, resource types, time window, limits);
2. obtains a **short-lived read credential** for exactly that scope from the credential broker;
3. performs **bounded, allowlisted reads** against provider APIs;
4. emits **acquisition batches** (the existing contract, extended) with observations, coverage claims and typed gaps;
5. holds no state that is not in the batch, and never writes to the database directly.

```mermaid
flowchart TB
  subgraph Sandbox["Adapter sandbox: own identity, no inbound network"]
    M["Adapter manifest"] --> R["Request planner"]
    R --> L["Rate limiter and retry policy"]
    L --> C["Provider client: allowlisted operations only"]
    C --> N["Normalizer and minimizer"]
    N --> B["Batch writer: coverage, gaps, versions"]
  end
  BRK["Credential broker"] -->|scoped, expiring credential| C
  C -->|HTTPS to provider endpoints only| P["Provider APIs"]
  B -->|local channel| ING["Ingest service"]
```

## 2. Adapter protocol and compatibility contract

The adapter protocol is a versioned contract (`ca-adapter-protocol/0.1`, Proposed). It is exact-match, as all existing contracts are.

### 2.1 Adapter manifest

Each adapter ships a manifest, which is reviewed and pinned by digest:

| Field | Content |
|---|---|
| `adapter_id`, `adapter_version` | For example `aws-core/0.1.0` |
| `protocol_version` | Adapter protocol version it implements |
| `provider`, `partitions` | Supported providers and partitions |
| `resource_types` | Registry type keys and registry version |
| `operations` | **Exhaustive allowlist** of provider API operations it may call, each with the HTTP method or SDK operation name; read-only operations only for acquisition adapters |
| `required_permissions` | The minimal provider permission set (for example an IAM policy document, an Azure role definition, GCP IAM roles), published to customers |
| `event_sources` | Event feeds it can consume (for example EventBridge, Event Grid, Pub/Sub, Kubernetes watch) |
| `limits` | Default and maximum pages, items, bytes, concurrency, request rate |
| `sensitive_fields` | Fields it drops or digests |
| `dependencies` | Pinned third-party packages, with their SBOM references (CA-PAD-003) |

**The ingest service refuses any batch whose observations are outside the adapter's declared types, scope or registry binding.** The adapter's real API calls are checked against `operations` in CI tests, using recorded responses, and in sandbox-account tests.

### 2.2 Batch extensions

The acquisition batch gains, in a new version:
- `scope`: the account binding and resource-type set the batch claims coverage for;
- `coverage_basis`, extended with `full_scan` (enumerated every page of a list for the scope), `event_continuity` (an event stream with proven continuity, analogous to `watch_continuity`) and `sampled` (never claims coverage);
- `throttled`, `permission_denied` and `api_unavailable` gap reasons, with the affected types and scopes.

### 2.3 Compatibility rules

- The ingest service accepts only adapter and protocol versions on an allowlist recorded in the database, as `contract_version_supported` does today.
- A provider API version change requires a new adapter version. Both versions may run during a transition, and their batches are distinguishable.
- Third-party adapters (a later marketplace) run under the same manifest, sandbox and review rules, and are labelled with their publisher.

## 3. Acquisition modes

| Mode | Used for | Credentials held by | Network direction | Default for |
|---|---|---|---|---|
| **Agentless, platform-side** | Cloud control-plane APIs (AWS, Azure, GCP, OCI) | Platform broker, via federation (no long-lived keys) | Platform to provider | AU4 Labs dedicated and SaaS deployments |
| **Agentless, customer-side edge collector** | Same APIs, for customers who do not federate to AU4 Labs | Customer | Edge to provider; edge to platform (outbound only) | Regulated customers; hybrid mode |
| **Agent, in-cluster** | Kubernetes clusters, especially private ones | Namespaced or cluster-scoped read ServiceAccount, customer's choice | Agent to platform, outbound only | Kubernetes |
| **Agent, host or hypervisor** | On-premises and private cloud (vSphere, OpenStack, bare metal) | Customer | Agent to platform, outbound only | On-premises |
| **Observability query** | Metrics, logs, traces in the customer's existing systems | Platform or edge, per query scope | Query to backend | All, CA-PAD-017 |
| **Cost export ingestion** | AWS CUR / Data Exports, Azure Cost Management exports, GCP Billing export, OCI cost reports | Read access to the export location | Pull | FinOps (CA-REL-5) |

All agents are **outbound-only**: no inbound listener on customer networks. Agent enrolment uses a one-time token and mTLS. Agent binaries are signed, and their manifests are pinned.

## 4. Event-driven and scheduled discovery

| Mechanism | Provides | Coverage claim |
|---|---|---|
| Full scan per scope (scheduled) | Completeness | `full_scan` when every page succeeded |
| Incremental scan (`modified since`, where the API supports it) | Efficiency | Only with proven API semantics; else `sampled` |
| Provider change events (AWS CloudTrail and EventBridge, Azure Activity Log and Event Grid, GCP Cloud Audit Logs and Pub/Sub, Kubernetes watch) | Timeliness and actor attribution | `event_continuity` only when the feed proves no loss (sequence or bookmark continuity); otherwise a gap |
| Configuration-history services (AWS Config, Azure Resource Graph change history, GCP Cloud Asset Inventory feeds) | Prior state | As declared by the service; the service's own coverage limits are recorded as gaps |

Scheduling is per (tenant, account, resource-type group), with jittered intervals. Events trigger targeted re-reads of the affected resources. The periodic full scan reconciles them (see [UNIVERSAL-RESOURCE-MODEL](UNIVERSAL-RESOURCE-MODEL.md) §6).

## 5. Throttling, backpressure and partial failure

- **Client side.** Each adapter keeps a token bucket per (provider, account, region, API family), seeded from published provider limits and adapted on throttling responses. Retries use exponential backoff with full jitter, are bounded by count and total time, and honour `Retry-After`.
- **Platform side.** Bounded job queues per adapter type; adaptive concurrency limits; per-tenant fair scheduling, so one large tenant cannot starve others; queue-depth metrics with alerts.
- **Partial failure semantics.** A failure never silently shrinks the inventory. A throttled or failed page produces a **partial** batch with `throttled`, `permission_denied` or `api_unavailable` gaps for exactly the affected scope. Resources in that scope keep their last known state with status **stale**, and are never marked deleted.
- **Cost guard.** Some APIs are metered (for example some configuration-history and query services). Adapters declare metered operations, and the scheduler enforces per-tenant budgets.

## 6. Credentials, workload identity and least privilege

| Provider | Platform-side (SaaS) | Customer-side (self-hosted or edge) | Published least-privilege template |
|---|---|---|---|
| AWS | Cross-account IAM role per customer account, assumed with STS using an external ID from a federated platform identity | Instance or task role; IAM Roles Anywhere | IAM policy listing only the manifest's read actions; read-only managed policies are not used because they are broader than needed |
| Azure | Multi-tenant app registration with federated credentials; customer grants a custom read role at subscription or management-group scope | Managed identity | Custom role definition with only the manifest's `*/read` actions |
| GCP | Workload Identity Federation from the platform's identity to a customer service account, via impersonation | Attached service account | Custom role with only the manifest's `get` and `list` permissions |
| OCI | Instance principals or federated identity per tenancy | Instance principal | Policy statements with `inspect` and `read` verbs only |
| Kubernetes | Not used (no inbound access to clusters) | In-cluster agent ServiceAccount; namespaced Roles by default, cluster read optional | Role and ClusterRole manifests listing exact verbs and resources, with `resourceNames` where possible, as `deploy/kind/rbac*.yaml` do today |
| On-premises | Not used | Agent with local service account | Per-platform documentation |

Rules:
- The **credential broker** is the only component that can mint provider credentials. It issues them per job and per adapter, with the shortest lifetime the provider allows. It never stores long-lived customer secrets: where a provider forces a secret (some on-premises systems), the secret stays on the customer-side edge.
- **Secrets and sensitive data are never read.** Acquisition manifests exclude secret-value operations (for example AWS Secrets Manager `GetSecretValue`, Azure Key Vault secret get, GCP Secret Manager access, Kubernetes Secrets), as the current collector excludes Secrets.
- **Permission tests.** Each adapter has automated tests, run in a dedicated sandbox account with a separate GO, proving that:
  - its declared permissions suffice;
  - write operations and secret reads are denied for its identity, as the kind jobs prove 403s today.

## 7. Future provider extensibility

Adding a provider requires:
- registry types;
- an adapter manifest and implementation;
- a least-privilege template;
- permission tests;
- recorded-response fixtures;
- a coverage-matrix entry.

No core change is needed. Priority order is in the [master roadmap](MASTER-ROADMAP.md):
- Kubernetes, then AWS, then Azure (CA-REL-1; order per [CA-OD-001](OWNER-DECISIONS.md));
- GCP (CA-REL-5, optional capability);
- Oracle Cloud, private cloud (VMware vSphere, OpenStack) and on-premises (CA-REL-6);
- further providers by customer demand.

## 8. Relationship to the existing collector

The Kubernetes collector already has the properties the adapter protocol generalizes:
- an exhaustive request allowlist and a GET-only client;
- declared bounds;
- field allowlist projection;
- continuity proofs (`watch_continuity`, `log_sequence_continuity`);
- typed gaps;
- real-token negative permission tests.

CA-MS-05 refactors it into the first adapter:
- the same code paths, contract profiles and rule profiles;
- new versions only for new capabilities (for example real-cluster server binding instead of loopback-only, and cluster-scoped types);
- every behaviour exercised by the existing kind jobs stays green throughout.

**CA-MS-05 implementation note (draft PR #60, pending integration, 2026-12-14; integrated 2026-12-15 by PR #60, merge `72193a6`, [integration record](../platform/ca-ms-05/README.md#integration); G13 follow-up: [G13 record](../platform/ca-ms-05/g13-shared-acquisition.md)).** As built in Tier 1 ([record](../platform/ca-ms-05/README.md)):
- protocol `ca-adapter-protocol/0.2` is a new, additive exact version (cluster scope by trusted grant, watch mode, changes, relationships, diagnostics); 0.1 is unchanged;
- the layer rules forbid the worker layer from importing the collector, so the adapter re-implements the collector's verified list, watch, projection and continuity algorithms rather than sharing its code paths; the collector, its recordings and its kind jobs are unchanged;
- the platform validates every result against a trusted provider profile (field allowlist, edge re-derivation) before persistence;
- the loopback-only server boundary is unchanged; the agent's in-cluster mode is designed and refused until a Tier 2 GO.
