# CA-MS-05 Kubernetes adapter generalization: implementation record

**Status: IMPLEMENTED ON DRAFT PR [rpahasara/cloud-autopsy#60](https://github.com/rpahasara/cloud-autopsy/pull/60); NOT INTEGRATED; NOT ACCEPTED.** F-2 Tier 1 internal synthetic engineering for CA-REL-1. This record does not claim production readiness, universal Kubernetes support, independent verification or security acceptance. The four F-2 statuses stay separate and none implies another:

| F-2 status | State |
|---|---|
| Internal engineering completion | Implemented on a draft branch; not integrated; owner acceptance not given |
| Formal security acceptance | Outstanding (no security reviewer appointed; D-01 outstanding) |
| Tier 2 real-infrastructure authorization | Not authorized. No real, managed or developer cluster was contacted |
| Tier 3 external deployment authorization | Not authorized |

## <a id="summary"></a>1. Summary

| Field | Value |
|---|---|
| Authorization | Owner's "GO — CA-MS-05 Kubernetes Adapter Generalization" (2026-12-14), under F-2 Tier 1 |
| Baseline | `main` at `0f877e61b3f6bb45feaf601f3838f273d9553c7a` (CA-MS-04 integration) |
| Branch | `feat/ca-ms-05-kubernetes-adapter`, draft PR #60 |
| Head | in the PR description (a record cannot carry the SHA of the commit that contains it) |
| Features | CA-FEAT-ING-004, ING-005, ING-006, ING-019 |
| Architecture decisions respected | CA-PAD-008 (adapter protocol, exact versions, platform-side validation), CA-PAD-009 (least privilege, no secrets, no writes) |
| Data | Synthetic only: recorded fixtures, mocks, local loopback endpoints, disposable PostgreSQL. Data classification `synthetic` |
| Dependencies | None added. Standard library only in the adapter; no workflow change; no migration |
| Prepared with | AI assistance (Claude). Not an authority and not an independent reviewer |

## <a id="p0"></a>2. P0: inventory, compatibility baseline and map

### 2.1 Inventory at the baseline

| Asset | State at `0f877e6` | CA-MS-05 treatment |
|---|---|---|
| `src/cloud_autopsy/collector` (client, collect, watch, project, podlogs, configmaps, limits, logline) | Internally verified on kind v1.37.0 for Pods, ReplicaSets, Deployments, Events, pod logs and projection ConfigMaps in one namespace; recording versions 0.1 to 0.8; loopback-only `check_server` | **Unchanged, byte-identical.** Legacy interfaces, recording versions and outcomes preserved. Its verified TLS transport is reused by the agent ([§8](#agent)) |
| `core/protocol.py` (`ca-adapter-protocol/0.1`) and `core/registry.py` | Integrated by CA-MS-03; registry accepts 0.1 and 0.2 documents since CA-MS-04 | **Unchanged.** Protocol 0.2 is additive in a new module |
| `core/vectors/*` (registry 0.1, synthetic manifest and vectors) | Historical vectors | **Unchanged.** Two new vector files added |
| `worker/runtime.py` approved entry points | 16 `synthetic-k8s` entry points | Six `k8s-core-fixture-*` entry points added; existing entries unchanged |
| `worker/isolation.py` prototype (CA-MS-04, D5) | Restricted synthetic use; D-01 outstanding | **Unchanged.** Used only in a host-gated test |
| `app/platform_worker.py`, `db/queue.py` | 0.1 job processing; at-least-once queue | Additive 0.2 dispatch; additive `delay_seconds`; new registered codes; 0.1 path unchanged |
| Migrations 0001 to 0014 | 0012 to 0014 frozen | **Unchanged; no new migration** |
| kind jobs (`collector-kind`, `collector-watch-kind`, `collector-logs-kind`, `collector-configmap-kind`) and `deploy/kind/*` | Required PR jobs | **Unchanged.** New fixture manifests live separately in `deploy/kind/ca-ms-05/` and are not applied by any job ([kind approval request](kind-approval-request.md)) |

### 2.2 Layering decision

The layer rules (`tools/supply_chain` LAYER_RULES) allow `worker` to import only `contracts` and `core`, so the adapter **cannot import the collector**. The adapter therefore re-implements the list, watch, projection and continuity algorithms of the verified collector in the worker layer, following the same rules (opaque resourceVersions, bookmarks, relist on 410, no deletion inferred from failed scans), and is verified against recorded fixtures. The collector itself is not modified, and its transport is reused directly only from the `app` layer (the agent). This is a deviation from the literal wording "reuse the verified logic": the logic is reused by design, not by import. Recorded for review.

### 2.3 Feature, component, requirement and test map

| Feature | Components | Product requirements | Tests |
|---|---|---|---|
| ING-004 Collector as first adapter | `core/protocol_v2.py`, `worker/adapters/k8s_adapter/*`, `worker/adapters/k8s_core_adapter.py`, `app/k8s_profile.py`, registry and manifest vectors, `worker/runtime.py`, `app/platform_worker.py` | CA-PRQ-ACQ-001, CA-PRQ-PRN-007 | `test_ca_ms05_protocol` (22), `test_ca_ms05_k8s_adapter` (19), `test_ca_ms05_runtime_security` (17), `test_ca_ms05_db` job processing |
| ING-005 Real clusters and core types | `specs.py`, `requests.py`, `continuity.py`, `relationships.py`, `permissions.py`, `deploy/kind/ca-ms-05/*`, `tools/k8s_fixtures.py` | CA-PRQ-ACQ-003, CA-PRQ-ACQ-008; CA-PRQ-URM-002 (with URM-003) | `test_ca_ms05_k8s_adapter`, `test_ca_ms05_continuity` (19), `test_ca_ms05_relationships` (13) |
| ING-006 In-cluster agent | `app/k8s_agent.py` | CA-PRQ-ACQ-006 | `test_ca_ms05_agent` (16) |
| ING-019 Scheduling | `app/scheduler.py`, `db/queue.py` (`delay_seconds`) | CA-PRQ-ACQ-004, CA-PRQ-ACQ-007, CA-PRQ-PRN-004 | `test_ca_ms05_scheduler` (16), `test_ca_ms05_db` (15) |

Requirement IDs and acceptance criteria follow [TRACEABILITY](../../product/TRACEABILITY.md) ([PRODUCT-REQUIREMENTS](../../product/PRODUCT-REQUIREMENTS.md)). Against those criteria: ING-004's "existing kind jobs and recordings 0.1 to 0.8 unchanged and green **through the adapter**" is met only in part, because the recordings are still produced by the unchanged collector, not by the adapter (a recording-producing adapter path would change recording behaviour, which this GO preserves). ING-005's "disposable clusters of supported versions" is outstanding (G1 to G3). ING-006's "mTLS enrolment; signed binary" is outstanding (G4, G5); only "opens no listening port" is verified. ING-019's criteria are met in Tier 1 form.

## <a id="features"></a>3. Four-feature matrix

| Feature | Tier 1 result | Verified by | Not done in Tier 1 (receiving gate in [§13](#gates)) |
|---|---|---|---|
| ING-004 | k8s-core adapter on `ca-adapter-protocol/0.2`, exact versions, manifest and registry pinned by digest, platform-side validation before persistence, integrated with job processing | Unit, adversarial, child-process runtime and PostgreSQL integration tests | Recordings 0.1 to 0.8 produced through the adapter (they stay with the collector); formal security acceptance; non-synthetic data |
| ING-005 | Eleven types (Pods, Deployments and ReplicaSets kept; Nodes, Services, Ingress, HPA, PVC, StatefulSets, DaemonSets, Jobs added) at C1, C2 and C3 against recorded fixtures shaped on Kubernetes v1.37 | Fixtures and mocks only | Real clusters, other Kubernetes versions, a kind job for the new types and real-token 403 tests (G1, G2, G3) |
| ING-006 | Outbound-only agent: config contract, trusted identity, pull scheduling interface, bounded transfer, backoff, shutdown, mTLS with verified server; loopback mode only | Mocks, local loopback servers, ephemeral test certificates | In-cluster mode, non-loopback endpoints, enrolment, signing (G4, G5) |
| ING-019 | Scheduler on the PostgreSQL queue: groups, intervals and jitter, targeted acquisition, token buckets, backoff, Retry-After, budgets, backpressure, fairness, duplicate suppression, metrics | Deterministic unit tests and real-PostgreSQL integration tests | Load and soak testing at production scale (G6) |

## <a id="protocol"></a>4. Adapter manifest and protocol integration (P1)

### 4.1 Protocol `ca-adapter-protocol/0.2` (additive)

`core/protocol_v2.py` is a new module. Protocol 0.1 is unchanged and still exact-version: a 0.2 document is refused by the 0.1 validator and vice versa (`protocol_version_mismatch`). Additions:

| Area | 0.2 addition |
|---|---|
| Manifest | `acquisition_scopes` (namespaced, cluster) and `operation_permissions` (each operation's API group, resource and verb) |
| Job | `acquisition_scope`, `mode` (scan or watch), `watch_window_ms`. A cluster-scoped job needs a trusted `ClusterGrant(tenant, binding, types)` from platform configuration, never from the job (`cluster_scope_not_granted`) |
| Result | `changes` (basis observed or inferred, stream segment and sequence), `relationships` (basis declared, observed or inferred, with evidence path), `diagnostics` (bounded counters: duplicates, fields dropped, list restarts, ordering anomalies, retry-after, watch resumes) |
| Gap reasons | 0.1 reasons plus `continuity_gap`, `invalid_response`, `resource_type_unsupported`, `resource_version_expired` |
| Validation | A trusted `ProviderProfile` re-checks every resource against the provider field allowlist (`result_field_not_allowed`) and re-derives every edge from the result's own resources (`relationship_rejected`). An inferred change requires a `continuity_gap` gap and full-scan coverage on its stream (`change_rejected`) |

The adapter never writes to the database. `platform_worker` decodes the job with the trusted grant, runs the approved entry point, validates the result with the trusted profile, and only then records identities and one outbox event (`acquisition.completed` or `acquisition.partial`, with change and relationship counts by basis). A failed acquisition publishes nothing; a throttled one is requeued no earlier than its Retry-After (`queue.fail(..., delay_seconds)`).

### 4.2 Registry and manifest

| Artifact | Identifier | Digest (`ca-jcs-profile-sha256/0.1-provisional`) |
|---|---|---|
| Resource registry `ca-resource-registry/0.2` | `k8s-core-registry`, `core/vectors/ca-resource-registry-0.2-k8s-core.json` | `5233684fde444d663d8fc2679e00619885011e1326d272809ceab58a3903f936` |
| Adapter manifest | `k8s-core` 0.1.0, `core/vectors/k8s-core-adapter-manifest-0.2.json` | `3dd74e3b1a3a2a90c0815446c88b20ed1c3bf12c6400cbb009eb96d26bcf55ff` |

Both digests are pinned in `app/k8s_profile.py` (`APPROVED_REGISTRY_DIGEST`, `APPROVED_MANIFEST_DIGEST`); loading refuses any other bytes. Manifest partitions: `fixture-synthetic`, `kind-synthetic`. Limits: 5,000 resources, 1 MiB output, 120 s runtime. The registry contains no Secret, ConfigMap, CRD or RBAC type.

### 4.3 Runtime entry points

Six approved entry points `k8s-core-fixture-<name>` run `k8s_core_adapter.py fixture <name>` as a child process (`python -I -S -B`) that replays a recorded synthetic fixture and opens no socket: `core-inventory`, `cluster-nodes`, `watch-changes`, `continuity-gap`, `permission-denied`, `throttled`. An entry point of another adapter is refused (`entry_point_mismatch`). Under the CA-MS-04 isolation prototype the same entry runs unchanged where the host provides Landlock and seccomp; on hosts without them the test is **skipped, not passed**.

## <a id="coverage"></a>5. C1, C2 and C3 coverage matrix (P2 to P4, P10)

Status vocabulary for this table: **declared** (in the registry and manifest), **mock or fixture verified**, **disposable-cluster verified**, **partial**, **unsupported**, **real infrastructure outstanding**. Every cell is limited to Kubernetes v1.37 API shapes, synthetic data and the Tier 1 conditions. No cell is a universal Kubernetes claim, and C4 is out of scope (CA-MS-09).

| Type | API group/version, scope | C1 inventory | C2 change history | C3 relationships | Real infrastructure |
|---|---|---|---|---|---|
| Pod | v1, namespaced | Mock or fixture verified; disposable-cluster verified through the unchanged collector (kind) | Mock or fixture verified (adapter); disposable-cluster verified through the collector | Fixture verified: runs_on Node (observed), owned_by ReplicaSet, StatefulSet, DaemonSet, Job (declared), mounts_claim PVC (declared) | Outstanding |
| Deployment | apps/v1, namespaced | As Pod | As Pod | Fixture verified: template_claim PVC; target of owned_by (ReplicaSet) and scales (HPA) | Outstanding |
| ReplicaSet | apps/v1, namespaced | As Pod | As Pod | Fixture verified: owned_by Deployment (declared) | Outstanding |
| Node | v1, **cluster** (explicit grant only) | Mock or fixture verified | Mock or fixture verified | Target of runs_on | Outstanding |
| Service | v1, namespaced | Mock or fixture verified | Mock or fixture verified | Fixture verified: selects_pods (**inferred**: selector match, not connectivity) | Outstanding |
| Ingress | networking.k8s.io/v1, namespaced | Mock or fixture verified | Mock or fixture verified | Fixture verified: routes_to_service (declared, same namespace) | Outstanding |
| HorizontalPodAutoscaler | autoscaling/v2, namespaced | Mock or fixture verified | Mock or fixture verified | Fixture verified: scales Deployment, StatefulSet or ReplicaSet (declared) | Outstanding |
| PersistentVolumeClaim | v1, namespaced | Mock or fixture verified | Mock or fixture verified | Target of mounts_claim and template_claim | Outstanding |
| StatefulSet | apps/v1, namespaced | Mock or fixture verified | Mock or fixture verified | Fixture verified: template_claim PVC | Outstanding |
| DaemonSet | apps/v1, namespaced | Mock or fixture verified | Mock or fixture verified | Fixture verified: template_claim PVC | Outstanding |
| Job | batch/v1, namespaced | Mock or fixture verified | Mock or fixture verified | Fixture verified: template_claim PVC | Outstanding |
| Events, pod logs, projection ConfigMaps | as before | Unchanged collector capabilities (recordings 0.1 to 0.8) | Unchanged | Unchanged | Unchanged |
| PersistentVolume, NetworkPolicy, Gateway API, CRDs, RBAC objects, other cluster-scoped objects | — | Unsupported | Unsupported | Unsupported | — |
| ConfigMaps (general), Secrets | — | Unsupported by design (never acquired) | — | — | — |

Per-type canonical identity: `car:k8s:<partition>:<cluster-id>[/<namespace>]:<type>:<metadata.uid>`. The cluster ID comes only from the trusted binding; a `clusterName` or any field outside the projection is refused. A deleted and recreated object has a new UID and therefore a new identity. Every projection is an exhaustive field allowlist (`specs.SCHEMAS`): metadata identity, labels and owner references, plus the few spec and status fields each relationship or change needs. Annotations, environment, arguments, images pull secrets, IP addresses, TLS secret names and every other field are dropped and counted in `diagnostics.fields_dropped`.

Per-type limits (maximum items per list): Pods and ReplicaSets 2,000; Services, PVCs, Deployments and Jobs 1,000; Nodes, StatefulSets, DaemonSets, Ingresses and HPAs 500. Exceeding one gives a typed `limit_reached` gap, never a silent truncation.

The adapter distinguishes four conditions: an **unavailable API** (5xx or transport failure: `api_unavailable`), an **unsupported type or version** (404, or another apiVersion or kind served: `resource_type_unsupported`), a **denied permission** (401 or 403: `permission_denied`) and an **empty inventory** (200 with zero items: complete, no gap). A malformed body is `invalid_response`.

## <a id="allowlists"></a>6. Request and permission allowlists (P5)

### 6.1 Request allowlist

Exactly 22 request shapes exist (`requests.all_path_shapes()`): one list and one watch for each of the eleven types. Lists are `GET <collection>?limit=<n>[&continue=<opaque>]`. Watches are `GET <collection>?watch=1&resourceVersion=<opaque>&allowWatchBookmarks=true&timeoutSeconds=<s>`. Collections are `/api/v1/namespaces/{ns}/{pods,services,persistentvolumeclaims}`, `/api/v1/nodes`, `/apis/apps/v1/namespaces/{ns}/{deployments,replicasets,statefulsets,daemonsets}`, `/apis/batch/v1/namespaces/{ns}/jobs`, `/apis/networking.k8s.io/v1/namespaces/{ns}/ingresses` and `/apis/autoscaling/v2/namespaces/{ns}/horizontalpodautoscalers`.

The `Authorizer` checks every request **before** a path is built: operation allowlisted, operation in the job, type in the job, namespace valid and in the job, cluster scope authorized, and no namespace for a cluster type. Refusals are typed (`operation_not_allowlisted`, `operation_not_in_job`, `type_not_in_job`, `namespace_invalid`, `namespace_not_in_job`, `cluster_scope_not_authorized`, `namespace_for_cluster_type`, `namespaced_type_in_cluster_job`). No path segment may be one of: secrets, configmaps, exec, attach, portforward, proxy, log, token, serviceaccounts, roles, rolebindings, clusterroles, clusterrolebindings, scale, status, eviction, binding, ephemeralcontainers, tokenreviews, subjectaccessreviews, certificatesigningrequests, customresourcedefinitions. Only GET is used.

### 6.2 RBAC templates (`permissions.py`, `deploy/kind/ca-ms-05/`)

| Template | Kind | Rules |
|---|---|---|
| `namespaced(ns)` | Role `ca-k8s-core-reader` | list and watch on pods, services, persistentvolumeclaims (core); deployments, replicasets, statefulsets, daemonsets (apps); horizontalpodautoscalers (autoscaling); jobs (batch); ingresses (networking.k8s.io) |
| `cluster()` | ClusterRole `ca-k8s-core-cluster-reader` | list and watch on nodes only. Never implied: needs a separate binding and a trusted ClusterGrant |
| `logs(ns)` | Role `ca-k8s-pod-log-reader` | get on pods/log (the existing typed-log capability; separate and optional) |
| `projection_configmaps(ns, names)` | Role `ca-projection-configmap-reader` | get on configmaps restricted by `resourceNames` to declared projection ConfigMaps |

`check_template` refuses wildcards, write verbs, `get` outside logs and named ConfigMaps, and every excluded resource: Secrets, arbitrary ConfigMaps, exec, attach, port-forward, proxy, pod mutation, deletion, RBAC administration, token creation, impersonation and non-resource URLs. The historical kind permission tests (`rbac*.yaml` and their 403 checks) are unchanged.

## <a id="continuity"></a>7. Change continuity (P3)

| Case | Behaviour | Test |
|---|---|---|
| Baseline | Paginated list; its resourceVersion starts the watch | continuity: baseline and pagination |
| Pagination | `continue` tokens followed up to 50 pages; a token loop or page overrun is `limit_reached` | continuity, security: relist loop bounded |
| Add, modify, delete | Recorded as **observed** changes with stream segment and sequence | continuity, PostgreSQL `test_observed_changes` |
| Bookmarks | Advance the stream position only; no change recorded | continuity |
| Interruption | Resume from the last seen resourceVersion, up to 20 resumes | continuity |
| Expired resourceVersion (410) | Relist (up to 2); changes across the gap are **inferred** by comparing full snapshots, with a `continuity_gap` gap and full-scan coverage | continuity, PostgreSQL `test_continuity_gap_…` |
| Relist exhausted | `resource_version_expired` gap; no inferred change | continuity |
| Duplicates | Dropped and counted (`diagnostics.duplicates`) | continuity |
| Out-of-order events | Counted (`ordering_anomalies`). resourceVersion is treated as opaque and never compared numerically, since it is not globally ordered | continuity |
| Delete and recreate | Two identities (different UIDs): one deletion, one addition | continuity |
| Permission change mid-collection | 403 on a later page or watch: `permission_denied` gap; nothing inferred | continuity |
| Failed, throttled or incomplete scan | Never implies deletion; no change is manufactured across any gap | continuity, protocol `change_rejected` |

No actor is inferred from `managedFields` or controllers (managedFields is not in any projection). Historical recording versions 0.1 to 0.8 are unchanged.

## <a id="relationships"></a>8. Relationship evidence and limitations (P4)

Each edge carries its relationship name, source and target identities, basis, scope and evidence path. The platform re-derives every edge from the result's own resources with the same reviewed pure function (`relationships.derive`) and rejects any edge it cannot reproduce exactly.

| Edge | Basis | Evidence |
|---|---|---|
| Pod runs_on Node | observed | `spec.nodeName` |
| Pod owned_by ReplicaSet, StatefulSet, DaemonSet, Job | declared | `metadata.ownerReferences` (controller, UID-matched) |
| ReplicaSet owned_by Deployment | declared | `metadata.ownerReferences` |
| Pod mounts_claim PVC | declared | `spec.volumes[].persistentVolumeClaim.claimName` |
| Deployment, StatefulSet, DaemonSet, Job template_claim PVC | declared | `spec.template.spec.volumes[].persistentVolumeClaim.claimName` |
| Service selects_pods Pod | **inferred** | `spec.selector` label match |
| Ingress routes_to_service Service | declared | `spec.rules[].http.paths[].backend.service.name`, `spec.defaultBackend` |
| HPA scales Deployment, StatefulSet, ReplicaSet | declared | `spec.scaleTargetRef` |

Limitations, enforced and tested: cross-cluster edges are refused; cross-namespace edges are refused except to cluster-scoped targets (Nodes), which carry no namespace; an edge to an object not in the result is not created (never invented); a selector match means "selected by", **not** network connectivity; inferred edges are not causal evidence; ownerReferences are matched by UID, not by name. These are edge records only; graph storage and validity intervals are CA-MS-08.

## <a id="agent"></a>9. Agent architecture and verification (P6)

| Aspect | Design and Tier 1 implementation |
|---|---|
| Responsibilities | One process per binding: claim a job, acquire through the adapter with a live transport, submit the result, back off, shut down |
| Configuration | `ca-k8s-agent-config/0.1`: `agent_id`, `mode`, `platform` (url, CA, client certificate and key paths), `cluster` (server, CA, token path), `limits` (max backoff 1 to 3,600 s, consecutive failures 1 to 1,000, request timeout 1 to 120 s). Unknown fields refused; files hold secrets, the config holds paths |
| Trusted identity | The binding and cluster come from platform configuration; the agent is identified by its client certificate. `AgentGateway` offers jobs of the agent's own binding only and validates each result with protocol 0.2 and the trusted profile |
| Outbound only | No listener, server, port or callback. Verified by patching socket bind and listen during a full run |
| Scheduling interface | Pull: `POST /v1/agent/assignments/claim` (200 with one job, 204 none); `POST /v1/agent/results` (200, 202 or 409) |
| Bounded transfer | Assignment at most 1 MiB; reply at most 64 KiB; result at most the job's `max_output_bytes` |
| TLS | Mutual TLS, verified server certificate, TLS 1.2 or later. A rogue CA and a client without a certificate are refused in tests |
| Failure recovery | Full-jitter exponential backoff (seeded RNG, injected clock); undeliverable results are dropped and the platform lease expires (at-least-once) |
| Shutdown | `stop()` ends the loop after the current step |
| Logging | Codes only; a token canary never appears in logs, errors or results |
| Modes | `loopback` enabled. `in_cluster` designed and refused (`mode_not_authorized`); non-loopback platform or cluster endpoints refused (`platform_not_loopback`, `cluster_not_loopback`). The collector's loopback-only `check_server` boundary stays effective |
| Enrolment | Design only: a one-time short-lived enrolment token issued to an authenticated tenant administrator; key generated on the agent; CSR over verified TLS; short-lived client certificate bound to tenant, binding and agent ID; renewal over mTLS; revocation by binding. No endpoint, CA or registration exists. Release signing stays with AC-2 and D9 |

Verified with mocks, local loopback HTTPS servers and ephemeral OpenSSL test certificates (16 tests). In Tier 1 the agent runs the adapter in-process; production placement of the adapter in the isolation runtime is part of G4.

## <a id="scheduling"></a>10. Scheduling and fairness (P7)

| Mechanism | Implementation | Verified by |
|---|---|---|
| Plans | Per tenant and binding; resource-type groups with full-scan intervals of 60 s to 24 h and jitter up to 20 % | Unit |
| Targeted acquisition | Event-triggered requests for types and namespaces, coalesced within 30 s | Unit |
| Throttling | Per-binding token bucket; Retry-After honoured (seconds only, bounded to 1 h; HTTP dates refused) | Unit; PostgreSQL `test_throttled_…` (requeued no earlier than Retry-After) |
| Retries | Exponential backoff with full jitter; maximum attempts and maximum total duration; then `retry_budget_exhausted` (final) | Unit; PostgreSQL `QueueDelayTests` |
| Backpressure | Queue depth and oldest-job age per tenant, with high and low watermarks (hysteresis); due scans deferred, never dropped | Unit; PostgreSQL `test_dispatch_…` |
| Fairness | Round-robin across tenants, per-tenant burst; `FairWorker` bounds per-tenant and global concurrency | Unit; PostgreSQL saturation test (a 2-job tenant finishes within 2 rounds beside a 30-job tenant) |
| Duplicate suppression | Deterministic idempotency keys (`scan:<binding>:<group>:<slot>`, `tgt:<binding>:<sha256>:<window>`) and job IDs derived from them (`request_job_id`, UUIDv5); a restarted scheduler collapses onto existing jobs | Unit; PostgreSQL |
| Delivery | Leases and at-least-once: a crashed worker's job re-runs after lease expiry; stale acknowledgements refused; concurrent workers process each job once per lease | PostgreSQL crash and concurrency tests |
| Metrics | Queue depth by state, oldest claimable job age, expired leases, scheduler counters | PostgreSQL |

All clocks are injected and all randomness seeded. No external queue is used.

**Defect found by CI and corrected.** The first PostgreSQL run showed that `dispatch` let the caller choose a random job ID, so a restarted scheduler re-planning the same slot built a different payload under the same idempotency key, which the queue correctly refused (`idempotency key reused with a different request`). Job IDs are now derived from tenant, binding and key, and `make_job` receives that ID; a unit test and the PostgreSQL duplicate-suppression test cover it.

## <a id="security"></a>11. Security and leakage tests (P8)

| Threat | Test and outcome |
|---|---|
| Tenant substitution | A result validated against another tenant's binding is `result_job_mismatch`; a forged tenant in a job is `job_not_authorized` |
| Invalid cluster identity | A `clusterName` field is `result_field_not_allowed`; identities always use the binding's cluster |
| Malformed native data | Missing UID, non-string UID, non-string labels, nested status are refused |
| Malformed API responses | Empty, `null`, arrays, wrong item shapes, deeply nested JSON, a Secret item in a Pod list: typed `invalid_response`, never a crash |
| Unexpected sensitive fields | Annotations, env values, args, image pull secrets, cluster and load-balancer IPs, TLS secret names: absent from results (canaries checked in the serialized output) |
| Oversized responses | A page over 1 MiB is `limit_reached`; a result over `max_output_bytes` is refused by the platform (`result_limit_exceeded`) or degraded by the adapter to a typed gap |
| Pagination loops | Bounded restarts and pages |
| Unsupported API versions | Another apiVersion or kind served: `resource_type_unsupported`; another protocol version: `protocol_version_mismatch` |
| Unauthorized types and operations | Secrets, ConfigMaps, CRDs, get, delete and unlisted operations refused before a path is built; an out-of-scope resource in a result is `result_out_of_scope` |
| Credential and canary leakage | The agent's synthetic token canary never appears in logs or results; the adapter and agent source contain no kubeconfig, service-account path or environment access |

Only trusted first-party code runs. The isolation prototype is used only for synthetic fixtures; D-01 remains outstanding; nsjail is not admitted; no real provider or third-party adapter is run; the network-denial policy is unchanged.

## <a id="verification"></a>12. Verification and historical compatibility (P9, P11)

Local results at the final code commit (Windows host, Python 3.13; PostgreSQL tests need the CI database and are reported in the PR):

| Suite | Result |
|---|---|
| `tests/app` | 326 run, OK, 42 skipped (PostgreSQL- or POSIX-gated, plus the host-gated isolation run) |
| `tests/contracts` | 301 run, OK (includes the isolation-import test for the new entry script) |
| `tests/engine`, `tests/api`, `tests/eval` | 154, 60 and 19 run, OK |
| `tests/collector` | 202 run, OK (collector unchanged) |
| CA-MS-05 focused tests | 122 run, OK, 1 skipped (isolation host gate) |
| `tools/supply_chain/supply_chain.py check` | All checks PASS with every new file tracked |
| `tools/k8s_fixtures.py --check` | The six committed fixtures equal their generators |

Byte-identical to the baseline (checked by diff against `0f877e6`): `contracts`, `engine`, `collector`, `synthetic`, `api`, `core/protocol.py`, `core/registry.py`, `core/identity.py`, every existing file in `core/vectors`, `worker/isolation.py`, the synthetic adapter, `examples`, migrations 0001 to 0014 (0012 `d64d45da…2d40`, 0013 `2131ad67…dc15`, 0014 `96b443c8…5037`), every existing `deploy/kind` file, `.github`, `tools/product_kit`, `tests/product_kit`, `tools/eval`, `tools/heldout`, `tools/benchmarks`, `prototype`, `docs/phase2`, `docs/architecture/adr` and the CA-MS-04 reviews. No new migration. The DeepSeek source reports (AIR-001 `f0a85514…4573`, AIR-003 `83c84060…4c04`) and the three archived evaluation evidence sets pass their SHA256SUMS. Candidate `7796c08` (tag `ca/pr-50-7796c08`) and its manifest (`d0a29195…354a`) are unchanged. CA-DEC-006 stays Proposed. PR #14, D12, T1 to T7 and S1 to S2 are untouched; independent evaluation is unchanged.

The six replay digests are unchanged (`ca-investigation-result-sha256/0.2-provisional`): clock-unknown `f9934a8b…`, config-cause `c95ad803…`, configmap-conflict `c9277c48…`, configmap-unavailable `080a1cd3…`, no-symptom `58e15e48…`, symptom-before-change `98229e03…`.

## <a id="gates"></a>13. Tier 1 limitations and receiving gates

| ID | Criterion Tier 1 cannot complete | Proposed receiving gate |
|---|---|---|
| G1 | Real (non-kind) clusters and managed Kubernetes (EKS, AKS, GKE, OKE) | CA-MS-05 Tier 2 GO with the security reviewer, after D-01 |
| G2 | The new types on a disposable kind cluster, including real-token 403 tests for writes and Secrets with ephemeral ServiceAccount tokens | Workflow approval for one new kind job ([request](kind-approval-request.md)); existing jobs unchanged |
| G3 | Kubernetes versions other than v1.37 | Tier 2 version-matrix GO |
| G4 | Agent `in_cluster` mode, non-loopback endpoints (a boundary change) and the adapter inside the isolation runtime in the agent | Threat review and Tier 2 GO; D-01 |
| G5 | Agent enrolment, registration and signed agent artifacts | AC-2 and D9 release-artifact gate (CA-FEAT-COM-004); Tier 3 for deployment |
| G6 | Scheduling at production scale (load, soak, multi-worker fairness under real latency) | CA-MS-14 operational readiness |
| G7 | C4 RCA evidence for the new types | CA-MS-09 |
| G8 | Graph storage and validity intervals for edges | CA-MS-08 |
| G9 | Watch streams are sequential within one job (each gets an equal share of the window) | Adapter revision before real-cluster scale (with G1) |
| G10 | The collector transport reports no Retry-After value to the agent (a 1 s default applies) | Additive transport change, with G4 |

Outstanding obligations preserved, unchanged by this milestone: AC-1 and AT-23 before CA-REL-0 acceptance, AC-2, AC-6, P11, D-01, D-02 to D-05, data classification beyond `synthetic` (D6), CA-DEC-005, and all twelve S-03 items. No High or Critical risk is accepted; there is no formal security acceptance.

## <a id="stops"></a>14. Stop conditions observed

The PR is a draft and is not merged. CA-MS-06 is not started. X-1 to X-6 are not executed. No dependency is admitted, no workflow is changed, no real provider integration is activated, no customer data is used, and no production readiness is claimed.
