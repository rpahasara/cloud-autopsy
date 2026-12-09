# Kubernetes and telemetry collection architecture (Proposed)

Owner: Architecture lead; security design reviewer: Security reviewer. Decisions: CA-DEC-001/003/004/007. Issues #3/#4/#9/#10. Trace: CA-FR-001/002/003/005/013/014; CA-NFR-003/004/009; CA-SEC-001/002/005/008/009/010. See [diagrams](diagrams.md) F3–F5 and [security tests](security.md).

> **Addendum (2026-12-09).** This Proposed design is preserved as written. The collection paths implemented in Phase 2 differ from it in places; see [As implemented in Phase 2](#as-implemented-2026-12-09). No ADR is amended or accepted by that addendum.

## Collection topology and source plan

One collector identity reads one isolated namespace. Investigator input selects a reviewed scenario/query ID, not a cluster address, resource expression, PromQL/LogQL string or arbitrary URL. Endpoint registry binds cluster identity, CA trust, namespace, source kind and allowed query templates. Verify TLS and hostname; reject redirects and host changes. Metrics/log identities are separate read-only source credentials. Deployment metadata comes from pinned sanitized fixture content, not arbitrary repository URLs.

| Source | Allowed evidence | Query and coverage behavior |
|---|---|---|
| Kubernetes core v1 | Events, Pods, explicitly named synthetic ConfigMaps | Namespace path only; bounded list/watch for events/pods; ConfigMaps fetched by approved name and sampled at declared fixture checkpoints |
| Kubernetes apps/v1 | Deployments and ReplicaSets | Namespace list/watch; preserve UID, owner references, resourceVersion and relevant declared fields |
| Prometheus | Fixed query registry for error rate, volume and declared pool signals | Bounded range, step and sample counts; distinguish absent series, empty interval and failed query |
| Loki | Fixed workload/namespace selectors and declared log templates | Bounded range, line/byte count and pagination; truncation produces gap; no direct pods/log permission |
| Fixture/deployment metadata | Sanitized, versioned change references and configuration-consumption records | Verify digest before ingest; never treat author-supplied actor text as authenticated audit identity |

Collection minimizes fields before durable storage, but the collector necessarily receives API responses before filtering. Kubernetes RBAC cannot filter object fields; Pod/Deployment specs may contain inline sensitive values and ConfigMaps may contain sensitive text. Synthetic-only scope and source authorization are prerequisites, not a redaction guarantee. Skip unneeded environment/annotation fields and raw headers. Retain only declared sanitized representation and its integrity digest; record that original-source bytes were not retained.

## Proposed RBAC permission specification

The following is a review example, not an applied manifest or implementation artifact. An authorized environment maintainer would provision the ServiceAccount and namespace-scoped RoleBinding separately. RoleBindings reference only this Role and the collector account; no ClusterRoleBinding or default broad reader role is allowed.

```yaml
apiVersion: rbac.authorization.k8s.io/v1
kind: Role
metadata:
  name: cloud-autopsy-evidence-reader
  namespace: ca-synthetic
rules:
  - apiGroups: [""]
    resources: ["events", "pods"]
    verbs: ["get", "list", "watch"]
  - apiGroups: ["apps"]
    resources: ["deployments", "replicasets"]
    verbs: ["get", "list", "watch"]
  - apiGroups: [""]
    resources: ["configmaps"]
    resourceNames: ["ca-scenario-001-config"]
    verbs: ["get"]
```

Explicitly absent: Secrets, namespaces/nodes, serviceaccounts/token, pods/log, pods/exec, pods/attach, pods/portforward, proxy subresources, RBAC objects, impersonation, bind, escalate, create, update, patch and delete. No wildcard resources, API groups, verbs or non-resource URLs. Base permissions do not include events.k8s.io; using that API group requires an explicitly reviewed compatibility amendment, not permission fallback.

ConfigMap name restriction is real object-level authorization for `get`. Do not add broad `list/watch` to emulate field filtering. A future named ConfigMap watch needs a matching name selector and version-specific authorization tests; the current proposal uses explicit checkpoint reads. [Kubernetes RBAC documentation](https://kubernetes.io/docs/reference/access-authn-authz/rbac/) documents the resourceName selector limitation. Current snapshots do not recover past ConfigMap values; the synthetic fixture plan must capture before/after values and consumption evidence. Without those checkpoints, record a gap and abstain on that mechanism.

## List/watch continuity and clock evidence

For each supported resource stream: initial bounded list, capture collection resourceVersion, then watch from that opaque value. Persist cursor only with the corresponding durable ingest batch. Preserve source timestamps and observation/ingestion timestamps separately; resourceVersion is a concurrency cursor, never a numeric clock or cross-resource ordering key. Retry transient failures with bounded backoff and jitter; denied access fails closed, never escalates permissions. Coalesce duplicate delivery by source-qualified identity and version/digest.

On watch-history expiration (`410 Gone`), invalidate the stream cache, relist and restart the watch, while recording the unobserved interval as a continuity gap. A new snapshot cannot prove what changed during the gap. Bookmarks may advance observed continuity but are not guaranteed heartbeats. These handling requirements follow [Kubernetes API list/watch semantics](https://kubernetes.io/docs/reference/using-api/api-concepts/). Events are observations with finite source retention, not a complete audit log. Claims about authenticated actors require a separately approved audit source; ordinary Events do not establish actor identity.

Retry exhaustion, response too large, missing pagination, rate limiting and query timeout each produce typed partial/failure state and expected-source gaps. Explicit clean-empty responses preserve query scope and coverage. Compare expected sources against observed coverage before sealing; no silent partial success. The proposed run limits in CA-DEC-007 remain provisional and must be configured and tested before implementation evaluation; no unlimited fallback.

## Credential and network controls

Propose short-lived projected ServiceAccount credentials mounted only in the collector, with TLS validation and rotation/reconnect tests. Non-collector pods disable automatic ServiceAccount token mounting. No host networking, host mounts, privileged containers, shared write-capable kubeconfig, cloud metadata access or shell/exec tool endpoint. Runtime fixture acquisition has no write rights; fixture setup is a separately controlled human/evaluator operation outside the collector.

Collector egress permits only the declared API server and metrics/log endpoints plus explicitly necessary DNS. Model sandbox has no cluster route; the core API/engine cannot reach arbitrary internet destinations. A kind network configuration must actually enforce the chosen controls. Kubernetes NetworkPolicy depends on supporting networking enforcement and cannot alone express a domain/TLS provider policy; validate the effective route and use an approved egress proxy for any future external provider. See [Kubernetes NetworkPolicy scope](https://kubernetes.io/docs/concepts/services-networking/network-policies/).

CA-TEST-SEC-001 must prove positive allowed reads and negative mutations, secret/subresource reads, cross-namespace and RBAC escalation attempts with the actual collector credential. Separate CA-TEST-SEC-006 verifies blocked model internet access; CA-TEST-SEC-009 covers all input/retry bounds; CA-TEST-FR-005 covers continuity gaps. No RBAC or network test has been run.

## <a id="as-implemented-2026-12-09"></a>As implemented in Phase 2 (addendum, 2026-12-09)

Recorded under [CA-MS-00 record reconciliation](../../platform/ca-ms-00/README.md). This section **documents differences only**. It does not amend this design, [CA-DEC-001](../adr/CA-DEC-001.md), [CA-DEC-003](../adr/CA-DEC-003.md) or any other ADR, and it does not accept any of them; all CA-DEC decisions remain Proposed. Each implemented difference was authorized by its own Phase 2 record, cited below, under the synthetic-only pre-gate authorization. Reconciling the design and the ADRs with the implementation is an open item for the architecture and security reviewers (CA-DEC-008, not yet appointed).

| Topic | Phase 1C design (above) | Implemented on `main` (2026-12-09) | Authorized by |
|---|---|---|---|
| Log source | Loki, fixed selectors; "no direct pods/log permission" | `pods/log` **get** through the Kubernetes API, namespace-scoped, in the incident RBAC variant ([`deploy/kind/rbac-incident.yaml`](../../../deploy/kind/rbac-incident.yaml)); lines reduced to typed templates with no message text; a no-log variant exists ([`rbac-incident-nolog.yaml`](../../../deploy/kind/rbac-incident-nolog.yaml)). No Loki collector exists | [CA-P2-004g](../../phase2/ca-p2-004/ca-p2-004g.md), [002e](../../phase2/ca-p2-002/ca-p2-002e.md) (kinds 0.4 allow `log_line` from `kubernetes_api`); [milestone plan](../../phase2/milestone-incident/plan.md) §4–§7 |
| Metrics source | Prometheus fixed query registry | No Prometheus collector; the `prometheus` source kind is registered in the contracts and used only in synthetic data | Deferred in the milestone plan §4.8 |
| ConfigMaps | Named synthetic ConfigMaps by **get** at declared checkpoints; "do not add broad list/watch"; a future named watch needs a matching name selector and version-specific authorization tests | **get, list and watch** restricted by `resourceNames` to one declared projection ConfigMap ([`rbac-incident-config.yaml`](../../../deploy/kind/rbac-incident-config.yaml)), field-selected by name, dedicated numeric-limit projection only; recording 0.8, observation kinds 0.5 | D8 (narrowed) and D13 ([protocol §11.1, §11.6](../../phase2/ca-p2-007/ca-p2-007c-protocol.md#d8)), PR #53 |
| Events, Pods, Deployments, ReplicaSets | Namespace list/watch | As designed: namespaced list, and list + watch with consistent-read probes ([004e](../../phase2/ca-p2-004/ca-p2-004e.md), [004f](../../phase2/ca-p2-004/ca-p2-004f.md)) | 004e, 004f |
| Credentials and endpoint | Projected, short-lived ServiceAccount credentials; endpoint registry with CA trust | A bearer token read from a token file given to the CLI (`--token-file`), for a **loopback-only** API server of a disposable `kind` cluster in CI; TLS verified against a given CA file; no kubeconfig, proxies, redirects or environment lookups | 004e |
| Negative tests | "No RBAC or network test has been run" | Real-token 403 checks for writes and Secrets, and audit-log checks, run in the kind CI jobs ([`tests/kind/`](../../../tests/kind/kind_checks.py)). Network egress controls are not implemented | 004e, 004g, D8 |

Still absent, as in the design: Secrets, nodes, exec, attach, port-forward, proxy subresources, RBAC objects, impersonation, cluster-scoped roles and any write verb.
