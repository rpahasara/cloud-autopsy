# CA-P2-007c: R2 capability gap and a proposal for safe ConfigMap-change acquisition

**Status: PROPOSAL — NOT APPROVED. Nothing here is implemented.** The approved protocol (§6) forbids ConfigMap reads by the evaluation, and the security constraints forbid reading ConfigMap values. Any change to that boundary needs explicit product-owner approval. CA-DEC-006 remains Proposed. Candidate `7796c08` is not modified.

## 1. Finding: where ConfigMap-change evidence is unavailable at `7796c08`

R2 (`config_limit_reduction`) needs a `configmap_change` observation, `pod` observations whose ConfigMap volumes mount that ConfigMap, and a `CONFIG_LOADED` or `CONFIG_RELOADED` log line whose key and value digest match the change (`engine/mechanisms.py`).

The evidence path, read-only at the candidate checkout:

| Step | Component at `7796c08` | ConfigMap change available? |
|---|---|---|
| Kubernetes source | The API server holds ConfigMaps and their `resourceVersion` history (only the current version is served) | Yes, at the source |
| Collector permissions | `deploy/kind/rbac-incident.yaml`: pods, events, pods/log, deployments, replicasets in `ca-incident`. ConfigMaps deliberately absent | **No: first break** |
| Acquisition | `collector/collect.py` and `collector/watch.py`: `RESOURCES` = deployments, events, pods, replicasets | **No** |
| Recording conversion | `app/k8s_recording.py`: `configmaps` is in `UNSUPPORTED`. Snapshots under kinds 0.2 yield only `configmap_metadata` (key names, no values), never `configmap_change` | **No** |
| Watch recording | `app/k8s_watch_recording.py`: `configmap_change` is listed in `RELEVANT_KINDS`, but no converter produces it | **No** |
| Observation contract | `contracts/evidence.py`: `configmap_change` requires `data_key`, before and after values with their SHA-256s, `previous_resource_version`, and optionally `actor` | Defined, but requires values |
| Evidence bundle | Only `synthetic/scenario_001.py` and the hand-made `examples/bundles` contain `configmap_change` | Only in hand-made data |
| Timeline and causal rules | `engine/mechanisms.py` evaluates `configmap_change` hypotheses; `SYMPTOM_BY_CONFIG_KEY` maps `pool.maxConnections` to `POOL_EXHAUSTED`; consumption requires `CONFIG_LOADED` or `CONFIG_RELOADED` | Ready, if the observations existed |
| Investigation result | Without a `configmap_change`, the engine cannot form the hypothesis and abstains or attributes elsewhere | No correct attribution |
| Database replay | Migrations 0001–0009 store observations generically; no ConfigMap-specific schema. Replay of the example bundles with `configmap_change` is expected to work but was **not verified** here | Probably yes |

Two further gaps, in the workload rather than the candidate engine:
- `deploy/kind/incident_workload.py` reads `DB_POOL_MAX` from its environment. Its only ConfigMap holds the script. There is no ConfigMap-sourced limit and no reload.
- It logs `CONFIG_LOADED key=pool.maxConnections value=…`; `collector/logline.py` parses the key and value but there is no `value_sha256`, which the engine needs to bind consumption to the change.

**Consequence.** A sealed R2 family cannot be correctly attributed by `7796c08` from live collection. T7 is therefore capped at four of six resolvable families and cannot pass. The kit implements T7 as approved and does not lower it (kit doc §9, conflict 1).

## 2. Options for the product owner

1. **Keep the protocol; accept that T7 cannot pass for `7796c08`.** The evaluation then measures everything else honestly.
2. **Replace R2 in the composition** with a family the candidate can resolve. This is a protocol change (the composition is fixed by D-decisions) and needs approval.
3. **Develop safe ConfigMap-change acquisition (below) and evaluate a new candidate.** This changes the product and the protocol's §6 boundary, and needs approval for both. `7796c08` stays the frozen candidate for anything already sealed.

## 3. Proposal: safe ConfigMap-change acquisition (for a future candidate)

### 3.1 Principles
- Namespace-scoped and least privilege.
- Read only what a declaration allows: named ConfigMaps, named keys, numeric values in a bounded format.
- Never read Secrets; never persist raw responses or unlisted values.
- Sanitise before anything is written to disk or the database.
- Backward compatible: recordings without the new kind replay exactly as before.

### 3.2 Collection scope and RBAC
- A new, optional RBAC profile (for example `rbac-incident-config.yaml`) adds `get`, `list` and `watch` on `configmaps` in the incident namespace only, ideally restricted with `resourceNames` to the declared ConfigMaps. (`list` and `watch` cannot be restricted by `resourceNames` in Kubernetes RBAC, so prefer `get` on named objects plus a watch with a field selector on `metadata.name`.)
- No access to `secrets`. The S1 allowlist in the evaluation would gain exactly these requests, and nothing else.
- The collector refuses to start with the config profile unless a declaration is supplied.

### 3.3 Declaration and allowlist
Reuse the pattern of `collector/limits.py`, which already keeps only declared numeric environment limits:
- a declaration names `(configmap name, data key, catalog key)`, for example `("checkout-db-pool", "pool.maxConnections", "pool.maxConnections")`, with at most eight entries;
- a value is kept only when the key is declared and the value is a canonical non-negative integer of at most six digits;
- keys whose names look like credentials (the existing `_CREDENTIAL_KEY` rule) are refused even if declared;
- every other key is reduced to its name (as `configmap_metadata` already does), and every other value is dropped and counted, never stored.

### 3.4 Sanitisation before persistence
- The collector parses each ConfigMap response in memory, applies the allowlist, and writes only the sanitised projection to the recording. Raw responses are never written.
- The projection keeps: name, namespace, UID, `resourceVersion`, the declared key, the integer value and its SHA-256, and the managed-fields manager as `actor` where present (no free text).
- Values outside the allowlist cannot reach the bundle, the database or logs because they are never in the projection.

### 3.5 Producing `configmap_change`
- Snapshot mode has only the current version, so it can produce `configmap_metadata` and a current value, but not a change. A change needs either the watch (successive versions within the session) or a baseline recorded at session start.
- In watch mode, consecutive versions of a declared key with different values yield one `configmap_change` with before and after values, their digests and `previous_resource_version`.
- The `configmap_change` contract already requires values; with the allowlist, only declared integers can appear, which keeps the contract unchanged.

### 3.6 Workload and log binding
- The reviewed catalog would need a workload entry that reads the limit from a mounted ConfigMap and reloads it (for example by watching the mounted file), and logs `CONFIG_LOADED` or `CONFIG_RELOADED` with `key`, `value` and `value_sha256`.
- `collector/logline.py` would accept `value_sha256` for declared keys only.

### 3.7 Contract, recording and migration changes
- **Recording profile:** a new version (for example 0.8) that lists `configmaps` as a converted resource under a declaration, and the declaration digest in the recording header.
- **Acquisition and source contracts:** `k8s.configmaps` becomes a declared, optional query.
- **Observation kinds:** `configmap_change` is unchanged; `configmap_metadata` unchanged.
- **Database:** observations are stored generically, so no table change is expected. A new migration (0010) would register the new recording and contract versions in the version registries if they are enumerated there. Migrations 0001–0009 are not edited.

### 3.8 Verification
- **Offline:** contract vectors for the sanitised projection; property tests that undeclared keys, non-integer values, credential-like keys and Secret references never appear in any output; replay of old recordings byte-identical.
- **Live (disposable kind only):** a run that changes a declared key, with the audit log showing only the allowed ConfigMap requests and no Secret access; canary values placed in undeclared keys must not appear in any output (T6-style scan).
- **Deterministic replay:** offline twice byte-identical and database replay matching, as in T5.

### 3.9 Backward compatibility
- The config profile and declaration are opt-in. Without them, collection, recording, bundles and results are unchanged, and existing recordings replay exactly.
- The engine needs no change: it already consumes `configmap_change`.

### 3.10 Security and privacy risks

| Risk | Mitigation |
|---|---|
| ConfigMaps often contain sensitive values despite guidance | Values read only for declared keys and bounded integers; everything else reduced to key names in memory |
| Over-broad RBAC (cluster-wide or all ConfigMaps) | Namespace RBAC with named-object `get`; the evaluation audits any other ConfigMap request as a `tool_policy` event |
| Raw responses persisted by mistake | Projection-only writing; tests scan all outputs for planted values in undeclared keys |
| Declaration used to exfiltrate | Declaration limited to eight integer keys; credential-like keys refused; declaration digest recorded and reviewed |
| `actor` leaking user identities | Kept only as the managed-fields manager name, already bounded by the `ACTOR` pattern |
| Protocol boundary drift | Requires explicit approval to change §6; a new candidate, new manifest and new seal |

### 3.11 Effort and order (estimate)
1. Declaration and sanitiser with offline tests.
2. Watch-mode change detection and recording profile 0.8.
3. RBAC profile and catalog workload with reload and `value_sha256`.
4. Migration 0010 if needed; database replay tests.
5. Live kind verification with audit and canary scans.
6. Security review (S2) before any evaluation uses it.

**Stop point:** none of the above is to be implemented until the product owner approves both the product change and the protocol §6 change.
