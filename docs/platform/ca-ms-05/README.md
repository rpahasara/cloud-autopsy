# CA-MS-05 Kubernetes adapter generalization: implementation record

**Status: IMPLEMENTED ON DRAFT PR [rpahasara/cloud-autopsy#60](https://github.com/rpahasara/cloud-autopsy/pull/60); TIER 1 ENGINEERING ACCEPTED IN PRINCIPLE BY THE OWNER (2026-12-14), SUBJECT TO THE FINAL RETRY CHECK AND CONTROLLED INTEGRATION ([§17](#closeout)); NOT INTEGRATED.** F-2 Tier 1 internal synthetic engineering for CA-REL-1. This record does not claim production readiness, universal Kubernetes support, independent verification or security acceptance. The four F-2 statuses stay separate and none implies another:

**Update (2026-12-15).** Integrated on `main` by PR #60 (normal merge commit `72193a6`, owner's controlled-integration GO); the status line above is the pre-merge record and is kept as written. Integration facts and the post-merge status are in [§18](#integration). The dedicated G13 follow-up is recorded in [§19](#g13-follow-up) and [its implementation record](g13-shared-acquisition.md).

**Update (2026-12-17).** The G13 follow-up ([§19](#g13-follow-up)) was integrated on `main` by PR #61 (normal merge commit `464624d`, parents `72193a6` and `53b815c`, tree `667ff30…` equal to the approved head; push CI run 49974501708 succeeded). G13 stays open; ING-004 stays Partially implemented; classifications unchanged. Integration facts: [G13 record §15](g13-shared-acquisition.md#g13-integration).

| F-2 status | State |
|---|---|
| Internal engineering completion | Implemented on a draft branch; accepted in principle by the owner subject to the final retry check and controlled integration; not integrated |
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
| Dependencies | None added. Standard library only in the adapter; no migration. One owner-approved, non-required CI job (`k8s-adapter-kind`, G2) added by the corrections GO; existing jobs unchanged |
| Corrections | Owner's "GO — CA-MS-05 focused verification and corrections" (2026-12-14) on reviewed head `c5de77b`: G2 workflow approval, disposable-cluster verification, findings CA5-GPT-001 to 005 ([§15](#findings)), PSEC-001/005 classification |
| Closeout | Owner's "GO — CA-MS-05 final engineering closeout" (2026-12-14) on reviewed head `e764bbe`: dispositions, G13 assignment, gate clarifications, final retry-admission check ([§17](#closeout)) |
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
| kind jobs (`collector-kind`, `collector-watch-kind`, `collector-logs-kind`, `collector-configmap-kind`) and `deploy/kind/*` | Required PR jobs | **Unchanged** (the workflow diff is additions only). The CA-MS-05 manifests in `deploy/kind/ca-ms-05/` are applied only by the new, owner-approved `k8s-adapter-kind` job ([approval](kind-approval-request.md)) |

### 2.2 Layering decision

The layer rules (`tools/supply_chain` LAYER_RULES) allow `worker` to import only `contracts` and `core`, so the adapter **cannot import the collector**. The adapter therefore re-implements the list, watch, projection and continuity algorithms of the verified collector in the worker layer, following the same rules (opaque resourceVersions, bookmarks, relist on 410, no deletion inferred from failed scans), and is verified against recorded fixtures. The collector itself is not modified, and its transport is reused directly only from the `app` layer (the agent). This is a deviation from the literal wording "reuse the verified logic": the logic is reused by design, not by import. Recorded for review.

### 2.3 Feature, component, requirement and test map

| Feature | Components | Product requirements | Tests |
|---|---|---|---|
| ING-004 Collector as first adapter | `core/protocol_v2.py`, `worker/adapters/k8s_adapter/*`, `worker/adapters/k8s_core_adapter.py`, `app/k8s_profile.py`, registry and manifest vectors, `worker/runtime.py`, `app/platform_worker.py` | CA-PRQ-ACQ-001, CA-PRQ-PRN-007 | `test_ca_ms05_protocol` (22), `test_ca_ms05_k8s_adapter` (19), `test_ca_ms05_runtime_security` (17), `test_ca_ms05_acquisition_parity` (10), `test_ca_ms05_db` job processing, `tests/kind/ca_ms05_kind.py` |
| ING-005 Real clusters and core types | `specs.py`, `requests.py`, `continuity.py`, `relationships.py`, `permissions.py`, `deploy/kind/ca-ms-05/*`, `tools/k8s_fixtures.py` | CA-PRQ-ACQ-003, CA-PRQ-ACQ-008; CA-PRQ-URM-002 (with URM-003) | `test_ca_ms05_k8s_adapter`, `test_ca_ms05_continuity` (19), `test_ca_ms05_relationships` (13), `k8s-adapter-kind` |
| ING-006 In-cluster agent | `app/k8s_agent.py` | CA-PRQ-ACQ-006 | `test_ca_ms05_agent` (25) |
| ING-019 Scheduling | `app/scheduler.py`, `app/platform_worker.py` (retry budget), `db/queue.py` (`delay_seconds`, `job_age_ms`) | CA-PRQ-ACQ-004, CA-PRQ-ACQ-007, CA-PRQ-PRN-004 | `test_ca_ms05_scheduler` (27), `test_ca_ms05_retry` (9), `test_ca_ms05_db` (28) |

Requirement IDs and acceptance criteria follow [TRACEABILITY](../../product/TRACEABILITY.md) ([PRODUCT-REQUIREMENTS](../../product/PRODUCT-REQUIREMENTS.md)). Against those criteria: ING-004's "existing kind jobs and recordings 0.1 to 0.8 unchanged and green **through the adapter**" is met only in part, because the recordings are still produced by the unchanged collector, not by the adapter; ING-004 is therefore classified **Partially implemented**, with the deferred-scope proposal in [§16](#gpt-005). ING-005's "disposable clusters of supported versions" is outstanding (G1 to G3). ING-006's "mTLS enrolment; signed binary" is outstanding (G4, G5); only "opens no listening port" is verified. ING-019's criteria are met in Tier 1 form.

## <a id="features"></a>3. Four-feature matrix

| Feature | Tier 1 result | Verified by | Not done in Tier 1 (receiving gate in [§13](#gates)) |
|---|---|---|---|
| ING-004 | **Partially implemented; G13 outstanding.** k8s-core adapter on `ca-adapter-protocol/0.2`, exact versions, manifest and registry pinned by digest, platform-side validation before persistence, integrated with job processing; collector/adapter parity pinned | Unit, adversarial, child-process runtime, parity, PostgreSQL integration, and the adapter path on a disposable kind v1.37.0 cluster | Recordings 0.1 to 0.8 produced through the adapter and one shared implementation ([§16](#gpt-005), G13); formal security acceptance; non-synthetic data |
| ING-005 | **Internally verified within the approved fixture and disposable-cluster scope** (owner, 2026-12-14). Eleven types (Pods, Deployments and ReplicaSets kept; Nodes, Services, Ingress, HPA, PVC, StatefulSets, DaemonSets, Jobs added) at C1, C2 and C3; disposable-cluster verified on kind v1.37.0 with real-token authorization tests | Fixtures and mocks; `k8s-adapter-kind` ([§5](#coverage)) | Real and managed clusters, other Kubernetes versions (G1, G3) |
| ING-006 | **Partially implemented; loopback-only agent foundation.** Outbound-only agent: config contract bound to tenant and binding, assignment checks before acquisition, pull scheduling interface with typed refusals, bounded transfer, backoff, shutdown, mTLS with verified server; loopback mode only; in-memory gateway model | Mocks, local loopback servers, ephemeral test certificates. The agent's own HTTPS transport (the collector's) carried the kind acquisitions | In-cluster mode, non-loopback endpoints, durable gateway, enrolment, signing (G4, G5, G11) |
| ING-019 | **Internally verified within the approved single-process scheduling and PostgreSQL scope** (owner, 2026-12-14, subject to the final retry check, done in [§17](#closeout)). Scheduler on the PostgreSQL queue: two-phase emission, explicit slots, groups, intervals and jitter, targeted acquisition with explicit capacity rejection, token buckets, backoff, Retry-After, retry budgets enforced in the worker with a retry-admission deadline, backpressure for all work, fairness, duplicate suppression, metrics | Deterministic unit tests and real-PostgreSQL integration tests | Load and soak testing at production scale; distributed limits (G6, G12) |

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

Status vocabulary for this table: **declared** (in the registry and manifest), **mock or fixture verified**, **disposable-cluster verified**, **partial**, **unsupported**, **real infrastructure outstanding**. "Disposable-cluster verified" means: **through the adapter path** (`k8s_adapter.acquire` with a real ServiceAccount token over the agent's `CollectorTransport`, then `protocol_v2.decode_result` with the trusted profile), on one disposable single-node **kind v1.37.0** cluster (`kindest/node:v1.37.0`, pinned by digest) with synthetic workloads, in the `k8s-adapter-kind` CI job ([§12](#verification)). It is not evidence for any other Kubernetes version, distribution, multi-node topology or real cluster. No cell is a universal Kubernetes claim, and C4 is out of scope (CA-MS-09).

| Type | API group/version, scope | C1 inventory | C2 change history | C3 relationships | Real infrastructure |
|---|---|---|---|---|---|
| Pod | v1, namespaced | Fixture verified; **disposable-cluster verified** (4 pods; identity, projection, canaries absent) | Fixture verified; **disposable-cluster verified**: added, modified, deleted observed (force delete) | Fixture verified; **disposable-cluster verified**: runs_on (observed, 4), owned_by ReplicaSet, StatefulSet, DaemonSet, Job (declared), mounts_claim (declared) | Outstanding |
| Deployment | apps/v1, namespaced | Fixture verified; **disposable-cluster verified** | Fixture verified; **disposable-cluster verified**: modified observed (scale) | **Disposable-cluster verified** as target of owned_by and scales; template_claim PVC: fixture verified only | Outstanding |
| ReplicaSet | apps/v1, namespaced | Fixture verified; **disposable-cluster verified** | Fixture verified; **disposable-cluster verified**: modified observed (scale) | Fixture verified; **disposable-cluster verified**: owned_by Deployment (declared) | Outstanding |
| Node | v1, **cluster** (explicit grant only) | Fixture verified; **disposable-cluster verified** with grant and cluster-scoped token; no grant gives `cluster_scope_not_granted`; namespaced token gives `permission_denied` | Fixture verified; **disposable-cluster verified**: modified observed (label) | Target of runs_on; in a namespaced result it stays unresolved by name (not invented) | Outstanding |
| Service | v1, namespaced | Fixture verified; **disposable-cluster verified** | Fixture verified; **disposable-cluster verified**: modified observed | Fixture verified; **disposable-cluster verified**: selects_pods **inferred** (selector match, equal to the `app=web` pods) | Outstanding |
| Ingress | networking.k8s.io/v1, namespaced | Fixture verified; **disposable-cluster verified** | Fixture verified; **disposable-cluster verified**: deleted observed | Fixture verified; **disposable-cluster verified**: routes_to_service (declared) | Outstanding |
| HorizontalPodAutoscaler | autoscaling/v2, namespaced | Fixture verified; **disposable-cluster verified** | Fixture verified; **disposable-cluster verified**: modified observed | Fixture verified; **disposable-cluster verified**: scales Deployment (declared). Scales StatefulSet or ReplicaSet: fixture verified only | Outstanding |
| PersistentVolumeClaim | v1, namespaced | Fixture verified; **disposable-cluster verified** | Fixture verified; **disposable-cluster verified**: modified observed | Target of mounts_claim and template_claim (disposable-cluster verified) | Outstanding |
| StatefulSet | apps/v1, namespaced | Fixture verified; **disposable-cluster verified** | Fixture verified; **disposable-cluster verified**: modified observed | Fixture verified; **disposable-cluster verified**: template_claim PVC (declared) | Outstanding |
| DaemonSet | apps/v1, namespaced | Fixture verified; **disposable-cluster verified** | Fixture verified; **disposable-cluster verified**: modified observed | template_claim: fixture verified only (the kind DaemonSet mounts no claim); target of owned_by: disposable-cluster verified | Outstanding |
| Job | batch/v1, namespaced | Fixture verified; **disposable-cluster verified** | Fixture verified; **disposable-cluster verified**: added and modified observed | template_claim: fixture verified only; target of owned_by: disposable-cluster verified | Outstanding |
| Events, pod logs, projection ConfigMaps | as before | Unchanged collector capabilities (recordings 0.1 to 0.8) | Unchanged | Unchanged | Unchanged |
| PersistentVolume, NetworkPolicy, Gateway API, CRDs, RBAC objects, other cluster-scoped objects | — | Unsupported | Unsupported | Unsupported | — |
| ConfigMaps (general), Secrets | — | Unsupported by design (never acquired) | — | — | — |

Per-type canonical identity: `car:k8s:<partition>:<cluster-id>[/<namespace>]:<type>:<metadata.uid>`. The cluster ID comes only from the trusted binding; a `clusterName` or any field outside the projection is refused. A deleted and recreated object has a new UID and therefore a new identity. Every projection is an exhaustive field allowlist (`specs.SCHEMAS`): metadata identity, labels and owner references, plus the few spec and status fields each relationship or change needs. Annotations, environment, arguments, images pull secrets, IP addresses, TLS secret names and every other field are dropped and counted in `diagnostics.fields_dropped`.

Per-type limits (maximum items per list): Pods and ReplicaSets 2,000; Services, PVCs, Deployments and Jobs 1,000; Nodes, StatefulSets, DaemonSets, Ingresses and HPAs 500. Exceeding one gives a typed `limit_reached` gap, never a silent truncation.

**Disposable-cluster results (run 49326961579, head `af71903`, kind v1.37.0).** Inventory of all ten namespaced types in `ca-ms05-a` (14 resources) with valid `car:k8s:kind-synthetic:` identities and allowlisted projections; the planted annotation, environment value, Secret and ConfigMap canaries absent from every result. 14 edges: 9 declared, 4 observed, 1 inferred. An empty namespace the token may read is **complete with no resources and full-scan coverage for all ten types**; a namespace without a binding gives a **partial** result with `permission_denied` gaps and no coverage, so missing coverage is never reported as an empty inventory. Eleven single-type watch jobs each observed the live change made during the window, complete with event-continuity coverage and no gap. Real-token authorization: 245 checks, including 78 denials each paired with a positive control ([§11.1](#rbac-real)). Not exercised on the cluster: 410 relist with inferred changes, throttling and Retry-After, mid-collection permission changes, page and output limits, and unsupported versions (fixture verified only).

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
| Configuration | `ca-k8s-agent-config/0.1`: `agent_id`, `mode`, `binding` (the tenant and binding it serves), `platform` (url, CA, client certificate and key paths), `cluster` (server, CA, token path), `limits` (max backoff 1 to 3,600 s, consecutive failures 1 to 1,000, request timeout 1 to 120 s). Unknown fields refused; files hold secrets, the config holds paths |
| Trusted identity | The binding and cluster come from platform configuration; the agent is identified by its client certificate. `AgentGateway` offers jobs whose tenant **and** binding are the agent's own and validates each result with protocol 0.2 and the trusted profile |
| Assignment checks | Before any acquisition the agent refuses a malformed (`assignment_invalid`) or out-of-scope (`assignment_out_of_scope`: another tenant, binding or adapter, an undeclared type, a scope mismatch) assignment; nothing is acquired or submitted, and repeated refusals reach the failure limit |
| Gateway model | **In-memory Tier 1 model, not a durable lease-backed production gateway**: pending jobs, leases (job runtime plus 30 s, expired leases return the job) and accepted results live in one process. Results are bounded before parsing (1 MiB) and against the job's `max_output_bytes`; ownership is checked before duplicate semantics; the pending set is bounded |
| Outbound only | No listener, server, port or callback. Verified by patching socket bind and listen during a full run |
| Scheduling interface | Pull: `POST /v1/agent/assignments/claim` (200 with one job, 204 none); `POST /v1/agent/results`: 202 accepted; 200 identical duplicate from the same agent; 403 not this agent's assignment; 409 `result_conflict` (a different result was already accepted: final, never counted as delivered); 410 `lease_expired`; 413 too large; 400 and 422 typed refusals |
| Bounded transfer | Assignment at most 1 MiB; reply at most 64 KiB; result at most the job's `max_output_bytes` |
| TLS | Mutual TLS, verified server certificate, TLS 1.2 or later. A rogue CA and a client without a certificate are refused in tests |
| Failure recovery | Only an unreachable platform is retried: full-jitter exponential backoff (seeded RNG, injected clock) within the job's runtime; then the result is dropped and the platform lease expires (at-least-once). Platform refusals are final |
| Shutdown | `stop()` ends the loop after the current step |
| Logging | Codes only; a token canary never appears in logs, errors or results |
| Modes | `loopback` enabled. `in_cluster` designed and refused (`mode_not_authorized`); non-loopback platform or cluster endpoints refused (`platform_not_loopback`, `cluster_not_loopback`). The collector's loopback-only `check_server` boundary stays effective |
| Enrolment | Design only: a one-time short-lived enrolment token issued to an authenticated tenant administrator; key generated on the agent; CSR over verified TLS; short-lived client certificate bound to tenant, binding and agent ID; renewal over mTLS; revocation by binding. No endpoint, CA or registration exists. Release signing stays with AC-2 and D9 |

Verified with mocks, local loopback HTTPS servers and ephemeral OpenSSL test certificates (25 tests). In Tier 1 the agent runs the adapter in-process; production placement of the adapter in the isolation runtime is part of G4.

## <a id="scheduling"></a>10. Scheduling and fairness (P7)

| Mechanism | Implementation | Verified by |
|---|---|---|
| Plans | Per tenant and binding; resource-type groups with full-scan intervals of 60 s to 24 h and jitter up to 20 % | Unit |
| Two-phase emission | `plan_round` proposes; `acknowledge` after a durable enqueue (created, or the identical existing job) removes or advances work; `release` keeps it pending and records the failure (CA5-GPT-001) | Unit; PostgreSQL `EnqueueCorrectnessDbTests` |
| Slots | The interval slot is tracked explicitly (never derived from a jittered time); a fresh scheduler starts at the current slot; a late scan covers the slot it ran in; missed slots are not replayed | Unit |
| Targeted acquisition | Event-triggered requests for types and namespaces, coalesced within 30 s. `request_targeted` returns `pending`, `coalesced` or `rejected` (`targeted_capacity`, with a retry hint) at the per-tenant or process cap; a rejected request was never accepted (CA5-GPT-002) | Unit; PostgreSQL `TargetedBackpressureDbTests` |
| Throttling | Per-binding token bucket; Retry-After honoured (seconds only, bounded to 1 h; HTTP dates refused) | Unit; PostgreSQL `test_throttled_…` (requeued no earlier than Retry-After) |
| Retries | Enforced **in the worker and queue path** for 0.2 jobs (CA5-GPT-003): attempts are the job's durable `attempts`, elapsed time is the database clock since `created_at` (`queue.job_age_ms`), so both hold across worker restarts and between workers. Beyond either budget, or a Retry-After past the remaining duration: final `retry_budget_exhausted` (cause kept in the summary). `permission_denied` and `resource_type_unsupported` are final at once (`acquisition_not_authorized`, `acquisition_resource_type_unsupported`, or `acquisition_failed_final` when both occur; invalid jobs, manifests and bindings were already final); 0.1 classes unchanged. A partial result with a throttled scope succeeds as `acquisition.partial` with the typed gap; the scope is re-acquired by the next scan or a targeted request | Unit (`test_ca_ms05_retry`); PostgreSQL `RetryBudgetDbTests` |
| Retry admission | The duration and attempt budgets are also a **retry-admission deadline** for 0.2 jobs: a retry (attempt 2 or later, requeued or reclaimed after a crash) claimed when the job is older than `max_total_ms` by the database clock, or beyond `max_attempts`, fails final with `retry_budget_exhausted` **before the adapter starts**; nothing is acquired or published. It is **not a hard execution deadline**: an attempt admitted inside the budget runs to its own `max_runtime_ms` (at most 120 s) and its result is accepted, so the budget can be exceeded by at most one admitted attempt's runtime; a failure after that is final through the same budget. A first attempt is not a retry and is admitted however long it waited. 0.1 jobs have no admission check ([§17](#closeout)) | Unit `RetryAdmissionTests` (8, real worker path and adapter runtime); PostgreSQL (2) |
| Backpressure | Queue depth and oldest-job age per tenant, with high and low watermarks (hysteresis); **all** new enqueues of a tenant under pressure wait, full scans and targeted requests alike; deferred, never dropped | Unit; PostgreSQL saturation and recovery |
| Fairness | Round-robin across tenants, per-tenant burst; within a tenant targeted and scheduled work alternate; pressure on one tenant never holds another; `FairWorker` bounds per-tenant and global concurrency | Unit; PostgreSQL saturation test (a 2-job tenant finishes within 2 rounds beside a 30-job tenant) |
| Duplicate suppression | Deterministic idempotency keys (`scan:<binding>:<group>:<slot>`, `tgt:<binding>:<sha256>:<window>`) and job IDs derived from them (`request_job_id`, UUIDv5); a restarted scheduler collapses onto existing jobs | Unit; PostgreSQL |
| Delivery | Leases and at-least-once: a crashed worker's job re-runs after lease expiry; stale acknowledgements refused; concurrent workers process each job once per lease | PostgreSQL crash and concurrency tests |
| Metrics | Queue depth by state, oldest claimable job age, expired leases, scheduler counters | PostgreSQL |

All clocks are injected and all randomness seeded. No external queue is used. **Pending scheduler requests are not durable until successfully enqueued**: a scan proposal or an accepted targeted request held by `Scheduler` lives only in process memory until `acknowledge` follows a durable enqueue (or a confirmed identical existing job); if the process stops first, the request is lost. A restarted scheduler re-plans scans for the current slot (missed slots are not replayed) but has no record of targeted requests it had accepted; their triggering events must re-request them. Durable handling of accepted scheduling requests is part of G12. **Every limit here is in-process**: one scheduler instance enforces its caps, pressure state, token buckets and fairness over what it plans, and one `FairWorker` over its claims. They are not globally enforced distributed limits; two scheduler processes would each apply their own, and only the queue's idempotency keys (a database constraint) hold across processes. No production-scale scheduling claim is made (G6).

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

### <a id="rbac-real"></a>11.1 Real-token authorization on the disposable cluster

Run by `tests/kind/ca_ms05_kind.py rbac` with two ephemeral 30-minute ServiceAccount tokens (`ca-k8s-core`, bound by the namespaced Role in `ca-ms05-a` and `ca-ms05-empty`; `ca-k8s-core-cluster`, bound only by the Nodes ClusterRole). Every request is **valid**: real object names from the cluster, complete bodies (the object itself for update, a `minimal()` valid object for create), and writes sent with `dryRun=All`. A denial counts only when the disposable cluster's administrator sent the **identical** request first and it succeeded (or, for upgrade subresources and TokenRequest, reached the handler with a status other than 401 or 403), so a validation error can never pass as a denial. Each token's view is also confirmed with a SelfSubjectAccessReview.

| Area | Positive control (must succeed) | Denied (403 after the admin control) |
|---|---|---|
| Ten namespaced types | list and watch with the namespaced token; SSAR allows list | get, create, update, patch, delete of each type (50 pairs); SSAR denies each verb |
| Secrets and ConfigMaps | admin get of the planted objects | get and list (4 pairs) |
| Pod subresources | admin reaches exec, attach, port-forward and proxy | all four (4 pairs) and pods/log (1) |
| Tokens and impersonation | admin TokenRequest; admin impersonating the ServiceAccount | TokenRequest (1); impersonating the administrator (1) |
| Cluster scope | cluster token watches Nodes | namespaced token lists Nodes, Namespaces, PersistentVolumes, ClusterRoles, StorageClasses, all-namespace Pods (6); cluster token watches each namespaced type and lists Namespaces (11) |

Result on run 49326961579: 245 checks, 0 failures, 78 denials each with a positive control. This establishes the RBAC templates' behaviour on kind v1.37.0 only.

Only trusted first-party code runs. The isolation prototype is used only for synthetic fixtures; D-01 remains outstanding; nsjail is not admitted; no real provider or third-party adapter is run; the network-denial policy is unchanged.

## <a id="verification"></a>12. Verification and historical compatibility (P9, P11)

Local results on the corrections head (Windows host, Python 3.13, no Docker; PostgreSQL and kind tests run only in CI and are reported in the PR with the run IDs):

| Suite | Result |
|---|---|
| `tests/app` | 373 run, OK, 42 skipped (PostgreSQL- or POSIX-gated, plus the host-gated isolation run) |
| `tests/contracts` | 301 run, OK (includes the isolation-import test for the new entry script) |
| `tests/engine`, `tests/api`, `tests/eval` | 154, 60 and 19 run, OK |
| `tests/collector` | 202 run, OK. **Unresolved transient test observation:** one earlier local full-suite run reported 1 error; its error text was not captured and its root cause is not known. Two subsequent local re-runs (202 OK each) and every CI run passed; those results remain valid evidence. The collector is byte-identical to `0f877e6`; no collector change is authorized or made |
| `tests/product_kit` | 204 run, OK, 6 skipped; D12 lock test (10) OK |
| CA-MS-05 focused tests | 169 run, OK, 1 skipped (isolation host gate): protocol 22, adapter 19, continuity 19, relationships 13, runtime security 17, agent 25, scheduler 27, retry 17, parity 10 |
| CI only | `tests/integration/test_ca_ms05_db.py` (30, PostgreSQL); `tests/kind/ca_ms05_kind.py` (`k8s-adapter-kind`: 245 authorization checks, 109 acquisition checks) |
| `tools/supply_chain/supply_chain.py check` | All checks PASS with every new file tracked |
| `tools/k8s_fixtures.py --check` | The eight committed fixtures equal their generators (the six original files unchanged; `api_unavailable` and `throttled_partial` added) |
| `tools/validate_docs.py`, `validate_phase1c.py`, `validate_phase1d.py` | PASS |

Byte-identical to the baseline (checked by diff against `0f877e6`): `contracts` (contract profiles 1 to 5), `engine` (rule profiles 1 to 4), `collector`, `synthetic`, `api`, `core/protocol.py`, `core/registry.py`, `core/identity.py`, every existing file in `core/vectors`, `worker/isolation.py`, the synthetic adapter, `examples`, migrations 0001 to 0014 (0012 `d64d45da…2d40`, 0013 `2131ad67…dc15`, 0014 `96b443c8…5037`), every existing `deploy/kind` file, `tools/product_kit`, `tests/product_kit`, `tools/eval`, `tools/heldout`, `tools/benchmarks`, `prototype`, `docs/phase2`, `docs/architecture/adr` and the CA-MS-04 reviews. `.github/workflows/spike-ci.yml` differs only by the 125 added lines of the approved job (no line removed or changed). No new migration. The DeepSeek source reports (AIR-001 `f0a85514…4573`, AIR-003 `83c84060…4c04`) and the three archived evaluation evidence sets pass their SHA256SUMS. Candidate `7796c08` (tag `ca/pr-50-7796c08`) and its manifest (`d0a29195…354a`) are unchanged. CA-DEC-006 stays Proposed. PR #14, D12, T1 to T7 and S1 to S2 are untouched; independent evaluation is unchanged.

The six replay digests are unchanged (`ca-investigation-result-sha256/0.2-provisional`): clock-unknown `f9934a8b…`, config-cause `c95ad803…`, configmap-conflict `c9277c48…`, configmap-unavailable `080a1cd3…`, no-symptom `58e15e48…`, symptom-before-change `98229e03…`.

## <a id="gates"></a>13. Tier 1 limitations and receiving gates

| ID | Criterion Tier 1 cannot complete | Proposed receiving gate |
|---|---|---|
| G1 | Real (non-kind) clusters and managed Kubernetes (EKS, AKS, GKE, OKE) | CA-MS-05 Tier 2 GO with the security reviewer, after D-01 |
| G2 | ~~The new types on a disposable kind cluster, including real-token 403 tests~~ **Closed for kind v1.37.0**: approved 2026-12-14, implemented as `k8s-adapter-kind` ([disposition](kind-approval-request.md#disposition)), passed on run 49326961579 ([§5](#coverage), [§11.1](#rbac-real)) | Done in this PR; other versions stay with G3 |
| G3 | Kubernetes versions other than v1.37 | Tier 2 version-matrix GO |
| G4 | Agent `in_cluster` mode, non-loopback endpoints (a boundary change) and the adapter inside the isolation runtime in the agent | Threat review and Tier 2 GO; D-01 |
| G5 | Agent enrolment, registration and signed agent artifacts | AC-2 and D9 release-artifact gate (CA-FEAT-COM-004); Tier 3 for deployment |
| G6 | Scheduling at production scale (load, soak, multi-worker fairness under real latency) | CA-MS-14 operational readiness |
| G7 | C4 RCA evidence for the new types | CA-MS-09 |
| G8 | Graph storage and validity intervals for edges | CA-MS-08 |
| G9 | Watch streams are sequential within one job (each gets an equal share of the window) | Adapter revision before real-cluster scale (with G1) |
| G10 | The collector transport reports no Retry-After value to the agent (a 1 s default applies) | Additive transport change, with G4 |
| G11 | A durable, lease-backed agent gateway on the PostgreSQL queue (the Tier 1 gateway is an in-memory model). Must include **durable assignments, lease-generation fencing, duplicate-result semantics and restart recovery** | With G4; required **before any non-loopback agent activation** |
| G12 | **Distributed concurrency limits** and **durable handling of accepted scheduling requests** (Tier 1 limits are per scheduler and worker process; pending requests are in process memory until enqueued, [§10](#scheduling)) | CA-MS-14 operational readiness, with G6; required **before production scheduling** |
| G13 | ING-004 recordings 0.1 to 0.8 produced through the adapter, and one shared acquisition implementation (original, retained). **Revision recorded 2026-12-15** ([CA-DEC-009](../../architecture/adr/CA-DEC-009.md)): closure requires accepted evidence for R-A to R-F of the [criterion revision](g13-criterion-revision.md); the gate stays open | **Owner-approved proposal ([§16](#gpt-005)), assigned to a dedicated CA-MS-05 follow-up GO.** Does not block separately authorized synthetic AWS or Azure adapter engineering; **mandatory before real Kubernetes adapter integration** |

The owner approved retaining G1 and G3 to G13 at these receiving gates on 2026-12-14 ([§17](#closeout)). Outstanding obligations preserved, unchanged by this milestone: AC-1 and AT-23 before CA-REL-0 acceptance, AC-2, AC-6, P11, D-01, D-02 to D-05, data classification beyond `synthetic` (D6), CA-DEC-005, and all twelve S-03 items. No High or Critical risk is accepted; there is no formal security acceptance.

## <a id="stops"></a>14. Stop conditions observed

The PR is a draft and is not merged. CA-MS-06 is not started. X-1 to X-6 are not executed. No dependency is admitted and nsjail is not admitted; the only workflow change is the owner-approved `k8s-adapter-kind` job (additions only; required checks and branch protection unchanged). No real cluster, cloud account or provider integration is used, no customer data is used, and no production readiness is claimed. Every CA-MS-04 downstream security obligation is preserved ([§13](#gates)).

## <a id="findings"></a>15. Review findings CA5-GPT-001 to 005: dispositions

Each finding was reproduced (or disproved) on the reviewed head `c5de77b` with a reproduction script before any change, then corrected and covered by permanent tests. "Before" is the exact behaviour observed on `c5de77b`; "after" is the behaviour the named tests now require.

| Finding | Reproduced on `c5de77b` (before) | Disposition and correction | After, and permanent tests |
|---|---|---|---|
| **CA5-GPT-001** scheduler state advanced before a durable enqueue | **Confirmed.** A `make_job` failure advanced the slot-16 scan's due time to slot 17 territory, so a re-plan emitted nothing: the scan was silently skipped. An enqueue failure mid-round left the targeted request popped and the scan advanced. Additionally found: the slot was derived from the jittered due time, so a negative jitter re-planned the **previous** slot's key (`scan:b1:all:16` emitted twice, the second a duplicate the queue suppressed) | Defect, corrected: two-phase emission (`plan_round` proposes, `acknowledge` after the durable enqueue or the identical existing job, `release` keeps it pending with the failure recorded and the token refunded); explicit slot tracking; restart starts at the current slot | Construction failure, enqueue failure midway, refused enqueue (conflicting key), interruption after enqueue before acknowledgement (same process and restarted process), duplicate enqueue after restart, stale acknowledgement, negative jitter, missed slots: `EnqueueCorrectnessTests` (unit, 6) and `EnqueueCorrectnessDbTests` (PostgreSQL, 3). Deterministic job IDs and immutable idempotency semantics unchanged |
| **CA5-GPT-002** targeted acquisition bypassed tenant pressure | **Confirmed.** With depth 50 against a high watermark of 1, six targeted requests in a row were emitted and none deferred; a full pending set returned `None`; targeted work always went first within a tenant, so sustained events could starve scans | Defect, corrected: pressure defers targeted and scheduled work alike (held, not dropped); `TargetedDecision` with explicit `rejected`/`targeted_capacity` and a retry hint at the per-tenant or process cap (not accepted work); targeted/scheduled alternation within a tenant | Sustained targeted load beside scans, saturation, recovery below the low watermark, tenant isolation of pressure, fairness between kinds, token-bucket exhaustion with refund: `TargetedBackpressureTests` (unit, 5), `TargetedBackpressureDbTests` (PostgreSQL, 2). Limits are in-process, not distributed ([§10](#scheduling)) |
| **CA5-GPT-003** retry budgets only in standalone `RetryPolicy` tests | **Confirmed.** The worker requeued a throttled 0.2 job with whatever Retry-After the adapter reported and never applied a total-duration budget; `permission_denied` and `resource_type_unsupported` failures were retried until `max_attempts` | Defect, corrected in the worker and queue path: durable attempts plus the database clock (`queue.job_age_ms`), final `retry_budget_exhausted`, final authorization and unsupported-type codes for 0.2 only. No migration was needed: `created_at` and `attempts` already persist, so the budget holds across restarts without a schema change | Repeated throttling, Retry-After beyond the remaining budget, persistent transport failure across fresh worker connections, the database-clock budget, a crash counting as an attempt, authorization and configuration errors final at once, partial acquisition with a throttled scope, stale lease still refused: `test_ca_ms05_retry` (unit, 9), `RetryBudgetDbTests` (PostgreSQL, 8). Two synthetic fixtures added (`api_unavailable`, `throttled_partial`) |
| **CA5-GPT-004** agent authorization | **Confirmed.** An unrelated enrolled agent received 409 `already_accepted` for another agent's job; a **different** second result also received 409 and the agent counted any 409 as delivered; a non-string `job_id` raised `TypeError`; a 5 MB body was parsed before refusal; claims matched the binding ID but not the tenant; the agent did not know its own binding and acquired malformed or foreign assignments | Defect, corrected ([§9](#agent)): agent configuration names its tenant and binding; `check_assignment` before acquisition; gateway tenant-and-binding matching, ownership before duplicate semantics (403, 200 duplicate, 409 `result_conflict`), leases with expiry (410), 413 before parsing and against the job limit, typed 400s, bounded pending set; only 200/202 count as delivery | `GatewayAuthorizationTests` (7) and assignment, refusal and delivery tests in `test_ca_ms05_agent` (25 in all). The gateway stays an in-memory model; a durable lease-backed gateway is G11. In-cluster mode and non-loopback endpoints stay refused |
| **CA5-GPT-005** duplicated list, pagination and watch logic | **Confirmed as a design cost, not a behavioural defect**: two independent implementations exist by layer rule | Pinned now; sharing deferred with an explicit proposal ([§16](#gpt-005)) | `test_ca_ms05_acquisition_parity` (10): six parity cases and four intended divergences run against one scripted API, so neither side can drift silently |

## <a id="gpt-005"></a>16. CA5-GPT-005: shared acquisition primitives, deferred-scope proposal

**Assessment.** The layer rules allow `worker` to import only `contracts` and `core`; the collector lives in its own package, imported by `app`. A shared implementation would have to move pure primitives (page consistency, continue-token handling, restart on 410, watch-line framing, event application) into a layer both may import (`core` or a new pure module under `contracts`), then rewire the collector onto them. The collector is Internally verified on kind and produces recordings 0.1 to 0.8 whose bytes feed the six replay digests; its behaviour differs from the adapter's on purpose in four places (pinned in the parity suite): an RV change between pages (collector reports `rv_changed`, adapter restarts), the page bound (collector keeps a flagged partial list, adapter never reports one), a repeated continue token (collector follows it, adapter treats it as a loop) and throttling (collector makes one attempt, adapter honours Retry-After). Rewiring the collector therefore changes either recording semantics or adapter semantics, and it touches code this GO requires byte-identical.

| Item | Proposal |
|---|---|
| Missing criterion | ING-004: "existing kind jobs and recordings 0.1 to 0.8 unchanged and green **through the adapter**" |
| Reason | Producing legacy-compatible recordings through the adapter needs either the collector rewired onto shared primitives (not byte-identical) or a second recording writer in the adapter path (a third implementation). Both are disproportionate inside a corrections GO that preserves the collector byte-identically |
| Remaining duplication | Paginated consistent list, 410 restart, watch framing and event application exist twice (`collector/client.py`, `collector/watch.py`; `worker/adapters/k8s_adapter/continuity.py`). Projection schemas differ by design (the adapter's are allowlists for eleven types; the collector's serve recordings) |
| Regression risks of sharing | Recording byte changes, therefore replay-digest changes; behaviour changes on the four pinned divergences; the verified kind jobs' expectations; layer-rule exceptions |
| Smallest bridge | 1) Move the four parity-equal primitives (page shape and RV check, continue-token validation, 410 restart, duplicate-UID check) into a pure module both layers may import, with the parity suite as the gate; 2) give the adapter a `recording` output mode that writes recording 0.8 documents from its own streams; 3) run the existing kind jobs' recording checks against that mode beside the collector until byte equality is shown, then retire the collector's copy |
| Receiving milestone | **A dedicated CA-MS-05 follow-up GO** (owner assignment, 2026-12-14). It does not block separately authorized synthetic AWS or Azure adapter engineering, and it is mandatory before real Kubernetes adapter integration. The shared-code refactoring is not started under the closeout GO |
| Verification required | Parity suite extended to watch and event application; byte-identical recordings 0.1 to 0.8 from the adapter mode on the existing kind jobs; all six replay digests unchanged; collector tests unchanged and green |

ING-004 is classified **Partially implemented** until that criterion is met; it is not marked fully implemented. **Owner disposition (2026-12-14):** this proposal is approved and CA5-GPT-005 is accepted as an explicitly deferred architectural obligation (G13). Preserved until G13: the original ING-004 acceptance criterion, the ten parity and divergence tests, the four intentional behavioural differences, the remaining duplicated acquisition logic (recorded, not removed), historical recording compatibility and all six replay digests.

## <a id="closeout"></a>17. Final engineering closeout (owner GO, 2026-12-14)

### 17.1 Owner dispositions

| Item | Disposition |
|---|---|
| G2 | Satisfied for disposable kind v1.37.0 synthetic verification only |
| PSEC-001, PSEC-005 and the catalog counts | Classifications and recalculated counts accepted |
| CA5-GPT-001 to 004 | Corrections accepted, subject to the focused retry-budget check (§17.2) |
| CA5-GPT-005 | Accepted as an explicitly deferred architectural obligation; the §16 proposal approved; G13 assigned to a dedicated CA-MS-05 follow-up GO, mandatory before real Kubernetes adapter integration, not blocking separately authorized synthetic AWS or Azure adapter engineering |
| G1, G3 to G13 | Retained at their receiving gates ([§13](#gates)), with the G11 and G12 contents stated there |
| Four-feature matrix | ING-004 Partially implemented (G13 outstanding); ING-005 Internally verified within the approved fixture and disposable-cluster scope; ING-006 Partially implemented (loopback-only agent foundation); ING-019 Internally verified within the approved single-process scheduling and PostgreSQL scope, subject to §17.2 |
| Tier 1 engineering | Accepted in principle, subject to the final check and controlled integration. Formal security acceptance, Tier 2 and Tier 3 remain outstanding and unauthorized |

### 17.2 Final retry-budget check: retry admission

**Question.** In the actual 0.2 worker path, can a retry that was legitimately scheduled inside its duration budget start the adapter when the worker is delayed or restarted and the next claim happens after the budget expired?

**Reproduced on `e764bbe`.** The budget was checked only when an attempt failed (`_retry_v2`), never when a retry was claimed. With the real `platform_worker._process` and the real adapter runtime (a child process replaying the `core-inventory` fixture), a 60 s budget and attempt 2 claimed at a database-clock age of 75 s, the adapter ran and the job **succeeded and published `acquisition.completed`** after its budget had expired. A crash-reclaimed attempt beyond the policy's `max_attempts` also ran.

**Correction (smallest).** `_retry_admission_v2`, called for 0.2 jobs after the job is decoded and before the runtime starts: a claim with `attempts > 1` whose job age exceeds `max_total_ms`, or whose attempt number exceeds `max_attempts`, is failed final with `retry_budget_exhausted` (summary `admission: refused`); the adapter does not start and nothing is published. A stale lease at that point is reported as stale, not overwritten. Unchanged: 0.1 jobs (no admission check), first attempts (a backlog is not a retry), the jittered delays, Retry-After handling, the final failure classes, the queue's own `max_attempts`, at-least-once delivery and stale-lease refusal.

**Admission deadline, not execution deadline.** The check decides only whether an attempt may **start**. An attempt admitted inside the budget is not interrupted when the budget passes during its run; it is bounded by its own `max_runtime_ms` (at most 120 s), its result is accepted, and if it fails the failure is final through the same budget. The total retry duration can therefore exceed `max_total_ms` by at most one admitted attempt's runtime.

| Scenario (budget 60 s, 3 attempts) | Before (`e764bbe`) | After |
|---|---|---|
| Retry claimed at 30 s | Adapter runs; succeeds | Adapter runs; succeeds |
| Retry claimed at 75 s (delayed or restarted worker) | **Adapter runs; succeeds and publishes** | Adapter not started; `retry_budget_exhausted`, final; nothing published |
| Retry claimed at exactly 60 s / 60.001 s | Runs / runs | Runs / refused (inclusive deadline) |
| Attempt 4 after a crashed attempt 3 | **Adapter runs** | Adapter not started; final |
| First attempt claimed at 1 h | Runs | Runs (not a retry) |
| Admitted retry at 58 s that fails | Final through the budget | Unchanged |
| 0.1 job, attempt 7, 1 h old | Runs | Runs (no admission check) |

Permanent tests: `test_ca_ms05_retry.RetryAdmissionTests` (8, offline, real worker path and runtime) and, against PostgreSQL with a real delay and a restarted worker connection, `RetryBudgetDbTests.test_a_retry_claimed_after_the_duration_budget_does_not_run` and `test_a_retry_claimed_inside_the_duration_budget_runs`. The existing `test_duration_budget_is_measured_by_the_database_clock` keeps its assertions; its second attempt is now refused at admission instead of after running.

### 17.3 Line endings

Twelve files committed on this branch had CRLF line endings, against the repository's LF convention: `deploy/kind/ca-ms-05/{namespaced,workloads}.yaml`, `app/k8s_agent.py`, `app/platform_worker.py`, `app/scheduler.py`, `db/queue.py`, `worker/runtime.py`, `tests/app/test_ca_ms05_{agent,retry,scheduler}.py`, `tests/kind/ca_ms05_kind.py` and `tools/k8s_fixtures.py`. For `db/queue.py`, `worker/runtime.py` and `app/platform_worker.py`, which existed at the baseline with LF, every line showed as changed. The closeout commit normalizes them to LF; contents are otherwise unchanged. The PR's diff statistics therefore change from those recorded at `e764bbe` (56 files, 11,676 additions, 874 deletions); the final figures are in the PR description.

## <a id="integration"></a>18. Post-merge integration record (2026-12-15)

Recorded after the fact to remove status ambiguity; nothing above is rewritten. Wording such as "draft PR #60", "pending integration" or "not integrated" in this record and in the product documents dated 2026-12-14 describes the state **before** this merge.

| Item | Value |
|---|---|
| Authorization | Owner's "GO — Controlled integration of Cloud Autopsy PR #60 (CA-MS-05)", Tier 1 internal synthetic integration only |
| Method | `gh pr merge 60 --merge --match-head-commit 00223ca2c0c31a851405a62bdf90a67dc5ecdea4` (normal merge commit; no squash, rebase or bypass) |
| Merge commit | `72193a63e234ca58531b98a130ab9bcb7f96c56b` (2026-12-15), parents `0f877e6` and `00223ca`; tree identical to the approved head `00223ca` |
| Pre-merge CI on `00223ca` | Pull request run 49354560952 and dispatch run 49354570870: 10 of 10 jobs succeeded, no skipped steps; PostgreSQL 263 tests, RBAC 245, acquisition 109 |
| Post-merge CI on `72193a6` | Push run 49466761589: success. `offline-checks` 373 tests (7 skipped tests), `db-integration` 263 tests, `advisory-evidence` success; the 7 pull-request-only jobs were skipped by design and are not counted as passed |
| Protection | Ruleset 27133931 on `main` unchanged: deletion and non-fast-forward rules, required checks `offline-checks` and `db-integration` |
| Branch and tags | `feat/ca-ms-05-kubernetes-adapter` kept; no tag created |

Post-merge status (classifications unchanged, now on `main`): ING-004 Partially implemented (G13 open); ING-005 Internally verified within the approved fixture and disposable-cluster scope; ING-006 Partially implemented (loopback-only foundation); ING-019 Internally verified within the approved single-process scheduling and PostgreSQL scope. Internal engineering completion: integrated (Tier 1). Formal security acceptance: outstanding. Tier 2 and Tier 3: not authorized. Gates G1 and G3 to G13 unchanged.

## <a id="g13-follow-up"></a>19. G13 follow-up (dedicated GO, 2026-12-15)

Implemented on a separate draft PR, not integrated: [G13 record](g13-shared-acquisition.md). In short: the parity-equal acquisition rules now have one implementation (`contracts/k8s_acquisition.py`, with a test-enforced byte-identical copy in the isolated adapter package), used by the collector and the adapter; the four divergences and the ten parity tests are unchanged; two adapter defects found on the way were corrected (G13-F1, G13-F2). Recordings 0.1 to 0.8 through the adapter are **blocked** within the bounded refactoring by security-boundary, protocol and design constraints listed in that record; G13 stays open and ING-004 stays Partially implemented, pending owner decisions.

Corrections GO (2026-12-15, same draft PR): the copy mechanism is accepted for the extracted primitives only (it does not close G13); G13-GPT-001 (adapter resourceVersion `end` / `relist` taken as control flow), G13-F3 (collector crash or false `consistent` on a malformed item UID) and PD-7 (adapter accepted duplicate JSON keys, NaN / Infinity, lone surrogates) are corrected; G13-F5 (the same UID crash in the app-layer recording reader) is recorded and not corrected; the recording-compatibility options are a design-only record, [g13-recording-options.md](g13-recording-options.md). Details: [G13 record §12](g13-shared-acquisition.md#g13-corrections). G13 stays open; ING-004 stays Partially implemented; no security acceptance.

Final corrections GO (2026-12-15, same draft PR): G13-F5 corrected (recording reader 0.1 to 0.3); G13-GPT-002 corrected (adapter BOOKMARK metadata); G13-F6 (the watch-recording reader 0.4 to 0.8 has the same UID crash) recorded, not corrected; PD-7 exponent overflow assessed (no evidence impact); the two recurring pod-log test failures stabilized in the harness with a bounded reliability campaign; Option C adopted as architectural direction in [CA-DEC-009](../../architecture/adr/CA-DEC-009.md), with the [criterion revision](g13-criterion-revision.md), the [compatibility matrix](g13-compatibility-matrix.json) and the [replay plan](g13-replay-plan.md) (plan only). Details: [G13 record §13](g13-shared-acquisition.md#g13-final). G13 stays open; ING-004 stays Partially implemented.

Final integration-readiness GO (2026-12-16, same draft PR): the earlier corrections are accepted within their Tier 1 engineering scopes. The G13-F6 malformed-UID defect family is corrected across the watch-recording reader, revision tracking, completeness classification and pod-log facts (0.4 to 0.8). G13-F7 (a list-valued item resourceVersion) is recorded, not corrected. The replay subsystem is deferred to a dedicated follow-up PR, and a controlled-integration procedure is prepared, not executed. Details: [G13 record §14](g13-shared-acquisition.md#g13-integration-readiness). G13 stays open; ING-004 stays Partially implemented; integrating the PR does not close G13.

Integrated (2026-12-17): PR #61 was merged into `main` by a normal merge commit, `464624d` (parents `72193a6` and `53b815c`; tree equal to the approved head), under the owner's controlled-integration GO. The paragraphs above that say "same draft PR" or "not integrated" describe the state before this merge. Post-merge CI, the re-executed preservation checks, G13-F7 and the outstanding obligations are in [G13 record §15](g13-shared-acquisition.md#g13-integration). G13 stays open and ING-004 stays Partially implemented.
