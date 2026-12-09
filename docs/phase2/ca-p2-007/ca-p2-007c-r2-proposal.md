# CA-P2-007c: R2 capability gap and a proposal for safe ConfigMap-change acquisition

**Status: REVISION 3. The basis of decision [D8](ca-p2-007c-d8-draft.md), accepted in scoped and narrowed form on 2026-12-07 ([protocol §11.1](ca-p2-007c-protocol.md#d8)). Not implemented.**
- **Scope.** Implementation is authorized only after PR #52 is integrated, in a **separate draft PR** with a separate implementation GO. The [changed-component plan](ca-p2-007c-r2-implementation-plan.md) sets its scope.
- **Revision 3 changes.** It applies the owner's refinements:
  - only dedicated numeric-limit projection ConfigMaps (item 5);
  - no inference from `resourceVersion` arithmetic (item 10);
  - a corrected Secret-reference test (B4);
  - corrected assertions in B1, B9, B13 and B16.
- **Candidate.** `7796c08` is not modified, and stays the frozen candidate for anything sealed against it.
- **Unchanged:** T1–T7 and S1–S2. CA-DEC-006 remains Proposed.

> **Status addendum (2026-12-09, [CA-MS-00 record reconciliation](../../platform/ca-ms-00/README.md)).** "Not implemented" was accurate when this revision was written. The proposal was since implemented under the [changed-component plan](ca-p2-007c-r2-implementation-plan.md) in PR #53, after PR #52 was integrated, and PR #53 was **integrated into `main`** on 2026-12-08 (`72dac11`; [integration record](../integration.md#retrospective-50-53)). The R2 capability is internally verified on synthetic kind workloads only. No requalification (K1–K4) or independent evaluation has taken place; T1–T7, S1–S2 and CA-DEC-006 (Proposed) are unchanged.

## 1. Finding: where ConfigMap-change evidence is unavailable at `7796c08`

R2 (`config_limit_reduction`) needs a `configmap_change` observation, `pod` observations whose ConfigMap volumes mount that ConfigMap, and a `CONFIG_LOADED` or `CONFIG_RELOADED` log line whose key and value digest match the change (`engine/mechanisms.py`).

The evidence path, read-only at the candidate checkout:

| Step | Component at `7796c08` | ConfigMap change available? |
|---|---|---|
| Kubernetes source | The API server holds ConfigMaps and their `resourceVersion` (only the current version is served) | Yes, at the source |
| Collector permissions | `deploy/kind/rbac-incident.yaml`: pods, events, pods/log, deployments, replicasets in `ca-incident`. ConfigMaps deliberately absent | **No: first break** |
| Acquisition | `collector/collect.py` and `collector/watch.py`: `RESOURCES` = deployments, events, pods, replicasets | **No** |
| Recording conversion | `app/k8s_recording.py`: `configmaps` is in `UNSUPPORTED`. Snapshots under kinds 0.2 yield only `configmap_metadata` (key names, no values), never `configmap_change` | **No** |
| Watch recording | `app/k8s_watch_recording.py`: `configmap_change` is in `RELEVANT_KINDS`, but no converter produces it | **No** |
| Observation contract | `contracts/evidence.py`: `configmap_change` requires `data_key`, before and after values with their SHA-256s, `previous_resource_version`, optional `actor` | Defined; requires values |
| Evidence bundle | Only `synthetic/scenario_001.py` and the hand-made `examples/bundles` contain `configmap_change` | Only in hand-made data |
| Timeline and causal rules | `engine/mechanisms.py` evaluates `configmap_change` hypotheses; `SYMPTOM_BY_CONFIG_KEY` maps `pool.maxConnections` to `POOL_EXHAUSTED`; consumption needs `CONFIG_LOADED` or `CONFIG_RELOADED` | Ready, if the observations existed |
| Investigation result | Without a `configmap_change`, no config hypothesis is formed | No correct attribution |
| Database replay | Migrations 0001–0009 store observations generically | Expected to work; **not verified** |

The workload has two further gaps: `deploy/kind/incident_workload.py` reads `DB_POOL_MAX` from its environment (its ConfigMap holds only the script) and never reloads; and it logs `CONFIG_LOADED key=… value=…` with no `value_sha256`, which the engine needs to bind consumption to a change.

**Consequence.** A sealed R2 family cannot be correctly attributed by `7796c08` from live collection, so T7 is capped at four of six resolvable families and cannot pass. The kit implements T7 as approved and does not lower it.

## 2. The proposed boundary (corrected)

### 2.1 Authorization (server side)
1. **Namespace-scoped RBAC with explicit `resourceNames`.** A new, optional Role in the incident namespace only, granting `get`, `list` and `watch` on `configmaps` restricted to the declared ConfigMap names. No ClusterRole, no other namespace, no other verbs.
2. **`metadata.name` field selectors for list and watch.** Kubernetes authorizes a `list` or `watch` against `resourceNames` only when the request carries a `metadata.name` field selector; an unfiltered list is denied. The collector issues exactly one `list`/`watch` per declared name with `fieldSelector=metadata.name=<name>`. This must be demonstrated on the pinned kind version before approval of the implementation (test plan B2), not assumed.
3. **No Secret access, unchanged.** The collector's Secret restrictions stay exactly as they are; no rule mentions `secrets`.

### 2.2 What an authorized read exposes
4. **Authorized ConfigMap reads expose the full object to the collector's memory.** Kubernetes has no field-level authorization for ConfigMaps: a permitted `get` returns every key in `data` and `binaryData`, every annotation and label, and `managedFields`. Client-side sanitization reduces what is **kept**, not what is **received**. Anyone who can change the collector, or read its memory, sees the whole object. This is the central residual risk of this proposal and must be accepted explicitly (D8).
5. **Sanitized configuration source. D8 requires the workload-side projection for the initial implementation.** The options evaluated, in order of preference:
   - **Workload-side projection:** the workload owner publishes only the declared numeric limits in a separate, dedicated ConfigMap (for example `checkout-api-limits`) that contains nothing else. The collector is authorized only for that object, so the full object is the sanitized projection. Cost: a workload convention; the evidence then depends on the projection being maintained.
   - **In-cluster projection service:** a small controller with ConfigMap read access in the namespace that publishes declared numeric fields (and their `resourceVersion`) to an object or endpoint the collector can read. It moves the full-object exposure into a component outside the candidate, with its own review.
   - **Admission or audit feed** of declared fields only. Heavier; not recommended for the first increment.

   **Accepted (D8):** the initial R2 implementation reads **only** explicitly declared, dedicated numeric-limit projection ConfigMaps. General application ConfigMaps, including the workload's own script ConfigMap, are outside the approved scope. The projection service and the admission feed are not part of the initial implementation. Full-object exposure to collector memory stays a documented residual risk (item 4), limited by the projection's minimal content.

### 2.3 Data minimization
6. **Persist only** the declared numeric configuration fields (bounded canonical integers of at most six digits, as `collector/limits.py` does for environment limits) and essential identity metadata: namespace, name, UID, `resourceVersion`, and the observation time.
7. **Discard** undeclared key names, all annotations and labels, `binaryData`, `managedFields` beyond what item 9 allows, and every raw response. (This is stricter than today's `configmap_metadata`, which keeps key names; for declared ConfigMaps under this profile, undeclared key names are not kept either.)
8. **Keep sensitive values out of every sink.** Parsing happens in memory; only the projection crosses into the recording. Values never appear in:
   - logs and exception messages (errors carry the key's catalog name and a reason code, never a value or an undeclared key name);
   - the API audit log (the policy for the collector stays at Metadata level, so request and response bodies are not logged);
   - temporary files (no spooling of responses to disk; the HTTP client reads into memory with a size cap);
   - database records (only the projection is ingested).
9. **`managedFields.manager` is not an authenticated actor.** It is a client-supplied string. If kept at all, it is recorded as `field_manager` and labelled unauthenticated; it is never mapped to `actor` or used as attribution evidence.

### 2.4 Evidence semantics
10. **Uncertainty, never invention.** A `configmap_change` is produced only from two consecutive observed versions of the same object (same UID) within a continuous watch, with a declared key whose value parsed in both. Each of these produces a gap (uncertainty) observation instead of a change:
    - a continuity failure: `410 Gone`, an expired watch, a closed watch, or a reconnect without a confirmed relist of the same UID. **Missed observations are never inferred from arithmetic gaps between `resourceVersion` values.** Values are shared across the cluster and are not contiguous per object. The candidate's approved ordering rule (`contracts/resourceversion.py`, `RV_COMPARISON`) may still order two values of one resource type for the existing continuity proof, but a difference between values never means a missed event. A change is produced only from two consecutive events of the same UID received in one continuous watch;
    - deletion and re-creation (UID change);
    - a value that is invalid, out of range or undeclared;
    - a change seen only as a different current value at a later snapshot, with no observed transition (incomplete history).
11. **Consumption must be observed.** Attribution requires a matching configuration-change observation and a workload reload observation (`CONFIG_LOADED` or `CONFIG_RELOADED` with the declared key and a `value_sha256` equal to the change's `after_value_sha256`), from a pod that mounts that ConfigMap, after the change. Without that, or where consumption is ambiguous (for example two pods reloading different values, or a reload whose time cannot be ordered against the change), the engine's existing rules must abstain or leave the hypothesis unconfirmed. **The application must actually consume the projected configuration** (D8). The engine already requires this; the proposal keeps that requirement and adds tests for it with live data.

### 2.5 Compatibility
12. **Existing Secret restrictions are preserved** (no change to Secret handling, RBAC or redaction).
13. **Backward compatibility and deterministic replay.** The ConfigMap profile is opt-in and needs a declaration. Without it, collection, recording, bundles, results and the database are unchanged, and existing recordings replay byte-identically. With it, replay of the same recording twice is byte-identical and the database replay matches (T5).

## 3. Changes this would need (in the separate implementation PR)
- **RBAC:** `deploy/kind/rbac-incident-config.yaml` (Role with `resourceNames`), never applied by default.
- **Collector:** a ConfigMap declaration (`(configmap, key, catalog key)`, at most eight), per-name field-selected list and watch, in-memory projection, size caps, value-free errors.
- **Recording profile:** a new version (for example 0.8) that lists `configmaps` as converted under a declaration, with the declaration's digest in the header.
- **Contracts:** `k8s.configmaps` becomes a declared optional query. `configmap_change` keeps its fields; `actor` stays absent (item 9). A new gap reason set for item 10.
- **Workload catalog:** a reviewed entry that reads its limit from a mounted projection ConfigMap, reloads on change, and logs `value_sha256`; `collector/logline.py` accepts `value_sha256` for declared keys only.
- **Database:** observations are stored generically; a new migration (0010) only if the contract-version registries must list the new profile. Migrations 0001–0009 are not edited.
- **Candidate requalification:** a new candidate commit, manifest and verifier run; nothing sealed against `7796c08` changes (see D8).

## 4. Negative and adversarial test plans (one per boundary)

All live tests run on disposable kind clusters with synthetic data only, and inspect the API audit log and every output file.

| # | Boundary | Test (expected result) |
|---|---|---|
| B1 | Undeclared ConfigMap | `get`, `list` (with and without a name selector) and `watch` on a ConfigMap not in `resourceNames` are **denied (403)**. This includes the workload's general application ConfigMap. The audit log shows the denials as tool-policy events |
| B2 | Unfiltered collection | `list` and `watch` on `configmaps` without a `metadata.name` field selector are **denied**; with the declared name they succeed. Run on the pinned kind version |
| B3 | Cross-namespace | Any ConfigMap request in another namespace, and cluster-wide, is **denied** |
| B4 | Secrets | **(corrected)** `get`, `list` and `watch` on `secrets` in every namespace are **denied (403) by RBAC**, shown in the audit log. Kubernetes authorization does not inspect ConfigMap contents, so a declared projection ConfigMap whose value is a string naming a Secret is **served**, not rejected. The assertions are: that value fails the numeric parse and yields a value-free gap; the collector issues **no** request for the named Secret (the audit log shows none); and neither the string nor any Secret byte appears in any output, log or temporary file. A Secret with a canary value exists in the namespace for the scan |
| B5 | Mutations | `create`, `update`, `patch`, `delete` and `deletecollection` on ConfigMaps are **denied**; the kit's S1 classification records them |
| B6 | Undeclared data | Canary values placed in undeclared keys, `binaryData`, annotations and labels of the declared ConfigMap **never appear** in recordings, bundles, results, database rows, logs or temporary files (T6-style scan of every output and of the collector's temporary directory) |
| B7 | Error paths | Malformed, oversized, non-integer and credential-like values produce value-free errors; a forced exception during parsing does not print the value (scan stderr and logs for the canaries) |
| B8 | Actor | A forged `managedFields.manager` (for example `kube-system:admin`) is recorded only as an unauthenticated `field_manager`, never as `actor`, and never changes attribution |
| B9 | Watch gaps | **(corrected)** A forced `410 Gone`, an expired or closed watch, and a reconnect without a relist produce gap observations and **no** `configmap_change`. Adversarial: non-contiguous `resourceVersion` values between two consecutive events, caused by unrelated objects changing, produce **neither** a gap **nor** a change by themselves. No arithmetic on `resourceVersion` anywhere |
| B10 | Re-creation | Delete and re-create the ConfigMap with a different value: **no** change across UIDs; a gap instead |
| B11 | Invalid values | Values out of range or invalid before or after: **no** change; a gap |
| B12 | Incomplete history | A value changed before collection began, seen only as a different current value: **no** change |
| B13 | Consumption | The engine **does not confirm** the cause for: a change without a matching reload log; a reload with a different `value_sha256`; a reload from a pod that does not mount the projection; a reload before the change; and ambiguous consumption (two pods reloading different values) |
| B14 | Positive control | A declared key change with a matching reload: a single `configmap_change`, correctly attributed |
| B15 | Compatibility | Every existing recording and example bundle replays byte-identically without the profile; offline twice identical and database replay matching with it |
| B16 | Projection only | **(corrected: mandatory)** Each declared ConfigMap is a dedicated projection: the authorized object contains only declared numeric keys. Adding an undeclared key, `binaryData`, or a non-numeric value fails the catalog lint, and the collector refuses the declaration at run time. Declaring a general application ConfigMap is refused |

## 5. Security and privacy risks

| Risk | Mitigation | Residual |
|---|---|---|
| Full object in collector memory (item 4) | Projection ConfigMap only; in-memory parsing; no persistence beyond the projection | Accepted by D8 as a documented residual risk; limited to the projection's content |
| Over-broad RBAC | `resourceNames`, namespace Role, field selectors; B1–B3; audit | Misconfiguration of a future Role; caught by B1–B3 in CI |
| Sensitive values persisted | Projection-only writing; B6, B7 | Defects in new code; covered by canary scans |
| Unauthenticated actor | Item 9; B8 | None if the field is never used for attribution |
| Invented changes | Item 10; B9–B12 | Lower recall (more abstention), accepted |
| Protocol drift | D8 accepted with a narrowed scope; new candidate, manifest and seal | Any widening (for example general application ConfigMaps) needs a new decision |

## 6. Stop point
Nothing in this document is implemented. D8 is accepted in scoped form. Implementation is authorized only after PR #52 is integrated, in a separate draft PR, with its own implementation GO.
