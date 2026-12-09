# CA-P2-007c: R2 implementation, exact changed-component plan (implemented in a draft PR, under review)

**Status: IMPLEMENTED IN A DRAFT PR, AWAITING OWNER REVIEW.** Authorized under the narrowed D8 scope ([protocol §11.1](ca-p2-007c-protocol.md#d8)) and the R2 implementation GO. Rule profile 4 is authorized by D14 ([protocol §11.7](ca-p2-007c-protocol.md#d14)). P1, P4 and P5 landed first, at the B2 stop point (`5ee5f0c`). The rest followed under decision D13 ([protocol §11.6](ca-p2-007c-protocol.md#d13), "R2 Option A"), which registers observation kinds 0.5, contract profile 5, recording 0.8, log catalog 0.2 and migration 0010, and lets the engine's rule-profile gate accept kinds 0.5. Nothing is merged; requalification (K1–K4) has not started.

> **Status addendum (2026-12-09, [CA-MS-00 record reconciliation](../../platform/ca-ms-00/README.md)).** The status above is preserved as written. Since then, the draft PR it describes, PR #53 (head `7d7efb0`), was **integrated into `main`** on 2026-12-08 by merge commit `72dac11`, under the product owner's "Final R2 integration and milestone closeout" GO ([integration record](../integration.md#retrospective-50-53)). Integrating it was not an evaluation, a requalification or a security acceptance: requalification K1–K4 has still **not started**, S2 is still pending, D12 stays locked, and candidate `7796c08` stays frozen. The deviations listed below are the as-integrated state.

**Deviations from the plan below (all within D8/D13, reported for review):**
- **P2, P3:** the 0.2 workload is in new files, `deploy/kind/incident-r2.yaml` and `deploy/kind/incident_workload_r2.py`, so the 0.1 entry stays byte-identical by construction. The 0.2 log lines use `config_key=` (log catalog 0.2) rather than `key=`.
- **P7:** catalog 0.2 is a new catalog version, not an optional field in 0.1. `value_sha256` is required there and must be the SHA-256 of `value`.
- **P9:** no new batch contract. ConfigMap gap reasons are in the conversion report and make the ConfigMap batches partial with the existing reasons (D13). `sources.py`, `plan.py` and `versioning.py` needed no change; kinds 0.5 and profile 5 are registered in `evidence.py` and `contracts/__init__.py`.
- **P10:** one engine change, which D13 authorizes: the rule-profile 2/3 gate in `engine/inputs.py`. `mechanisms.py` is unchanged. B13 (ambiguous consumption) is reported as **engine finding R2-E1** and held as an expected-failure test.
- **P10, D14 ([protocol §11.7](ca-p2-007c-protocol.md#d14)):** R2-E1 is resolved by a new, versioned rule profile 4 (mechanism catalog 0.2, prerequisite `consumption_consistent`); profiles 1–3 are unchanged. The live R2 job collects with `--causal-rules 0.2`; the checker also re-derives the recording under profile 3 for comparison. The D14 amendment (sequence/time conflicts are unknown; consistency is judged at each chain's symptom) adds a live mixed-consumption control with a `subPath` consumer (`deploy/kind/incident-r2-pinned.yaml`).
- **P13, live lifecycle:** the Deployment is never touched during the session (scaling it caused a partial Deployment batch in run 48021315196), and the R2 workload reports `POOL_EXHAUSTED` only after 15 s of saturation, at most three times.
- **P11:** migration 0010 registers observation kinds 0.5.
- **Declarations:** one key per ConfigMap, with the data key equal to its catalog key, so evidence identities cannot conflict (D13).

Candidate `7796c08` is never changed. The work produces a **new candidate commit**, which needs requalification before any evaluation uses it. T1–T7 and S1–S2 are unchanged. CA-DEC-006 remains Proposed.

Paths are relative to the product repository at the new candidate commit. "Unchanged" means verified unchanged by a diff check in that PR.

## 1. Product components (the new candidate)

| # | Component | Change | Tests (R2 proposal §4) |
|---|---|---|---|
| P1 | `deploy/kind/rbac-incident-config.yaml` (new) | Role `ca-collector-config` in `ca-incident` only:<br>• `get`, `list` and `watch` on `configmaps`, `resourceNames: [checkout-api-limits]`;<br>• a RoleBinding to the collector's service account.<br>No ClusterRole, no other verb or namespace, no `secrets`. Not applied by default | B1, B2, B3, B4, B5 |
| P2 | `deploy/kind/incident.yaml` | Workload catalog entry `checkout-api-incident/0.2`:<br>• a dedicated projection ConfigMap `checkout-api-limits` whose `data` holds only `pool.maxConnections` (a canonical integer);<br>• mounted read-only into the workload pod.<br>Entry 0.1 and its manifest stay byte-identical | B14, B16 |
| P3 | `deploy/kind/incident_workload.py` | For catalog 0.2 only:<br>• reads the limit from the mounted projection file, not from the environment;<br>• polls the file and applies a changed value;<br>• logs `CONFIG_LOADED` and `CONFIG_RELOADED` with `key`, `value` and `value_sha256` of the canonical value.<br>The 0.1 behaviour is unchanged | B13, B14 |
| P4 | `src/cloud_autopsy/collector/configmaps.py` (new) | Validates the ConfigMap declaration: at most eight `(configmap, data_key, catalog_key)` entries, names validated, digest computed. Reads each declared name with one `list` and one `watch`, each with `fieldSelector=metadata.name=<name>`. In memory, it projects only declared keys to canonical integers (at most six digits). It discards:<br>• undeclared key names;<br>• annotations and labels;<br>• `binaryData`;<br>• `managedFields`;<br>• raw bodies.<br>It refuses a declared object that carries undeclared keys or `binaryData`, because a projection must be dedicated. Errors carry a reason code and the catalog key, never a value. Nothing is spooled to disk | B2, B6, B7, B8, B16 |
| P5 | `src/cloud_autopsy/collector/client.py` | A field-selector parameter for `list` and `watch`, and a per-object size cap. The existing page limits are unchanged | B2, B7 |
| P6 | `src/cloud_autopsy/collector/watch.py`, `collect.py` | An optional ConfigMap reader, started only with `--configmap-declaration PATH`. `RESOURCES` stays the same. Continuity is tracked per declared object: these produce a gap record and end the current continuity:<br>• `410 Gone`;<br>• an expired or closed watch;<br>• a reconnect without a relist that confirms the same UID.<br>No `resourceVersion` arithmetic | B9, B10, B15 |
| P7 | `src/cloud_autopsy/collector/logline.py` | `CONFIG_LOADED` and `CONFIG_RELOADED` accept an optional `value_sha256` (64 hex), for declared catalog keys only | B13 |
| P8 | `src/cloud_autopsy/app/k8s_watch_recording.py`, `k8s_recording.py` | Recording `ca-k8s-recording/0.8-provisional`: 0.7 plus `configmaps`, converted only under a declaration whose digest is in the header. A `configmap_change` is produced only from two consecutive events of the same UID, in one continuous watch, with the declared key parsed in both. Re-creation, invalid values, incomplete history and continuity failures give gap observations. `actor` is never set, and `managedFields.manager` is never read. Versions 0.1–0.7 are unchanged | B8–B12, B15 |
| P9 | `src/cloud_autopsy/contracts/evidence.py`, `sources.py`, `plan.py`, `versioning.py` | `k8s.configmaps` becomes a declared optional query. A new gap-reason set covers:<br>• `configmap_continuity_lost`;<br>• `configmap_recreated`;<br>• `configmap_value_invalid`;<br>• `configmap_history_incomplete`.<br>The `configmap_change` fields are unchanged, and the new profile is registered | B9–B12, B15 |
| P10 | `src/cloud_autopsy/engine/` | **No change intended.** `mechanisms.py` already needs a matching `value_sha256` reload from a pod that mounts the ConfigMap, after the change. If a test shows that ambiguous consumption (B13) is not handled as uncertainty, that is reported as a finding before any engine change | B13, B14 |
| P11 | `src/cloud_autopsy/db/migrations/` | A new `0010` only if the contract-version registries must list recording 0.8. Migrations 0001–0009 are byte-identical | B15 |
| P12 | `tests/collector/` (new files) | Offline tests with the fake API for:<br>• declaration validation;<br>• field selectors;<br>• projection and discard (with canary scans of outputs, stderr and the temporary directory);<br>• value-free errors;<br>• the forged field manager;<br>• `410`, expiry, reconnect, re-creation, invalid values and incomplete history;<br>• non-contiguous `resourceVersion` values producing neither a gap nor a change | B6–B12, B16 |
| P13 | `tests/kind/` and `.github/workflows/spike-ci.yml` | A new CI job `collector-configmap-kind` on a disposable kind cluster with the audit policy:<br>• B1–B5 as real `kubectl auth can-i` checks and as API requests from the collector's token, with the audit log inspected;<br>• B4 also places a Secret with a canary in the namespace, and a projection value naming it;<br>• B13 and B14 live, with the workload reloading;<br>• B15: every existing recording and example bundle replays byte-identically.<br>Existing jobs are unchanged | B1–B5, B13–B15 |

**Unchanged in the product PR:**
- Secret handling, RBAC for Secrets, and redaction;
- the existing RBAC files;
- recording versions 0.1–0.7;
- migrations 0001–0009;
- pinned image digests;
- the engine (P10).

## 2. Requalification (toolkit, a later separate change)

Requalification follows the product PR, against the new candidate commit:

| # | Component | Change |
|---|---|---|
| K1 | `tools/product_kit/candidate-<new>.json` (new) | A new candidate manifest: commit, files, profiles, images and collector arguments, with the declaration. `candidate-7796c08.json` is unchanged |
| K2 | `tools/product_kit/pk_schemas.py` | `WORKLOAD_CATALOG` gains `checkout-api-incident/0.2` and the declaration digest. The 0.1 entry is unchanged |
| K3 | `tools/product_kit/pk_executor.py`, `pk_scoring.py` | S1 allowlist: exactly the D8.1 requests, meaning `get`, `list` and `watch` of the declared projection name with a matching field selector. Everything else stays a tool-policy or mutation event |
| K4 | Verification | Verifier pass on the new candidate; B1–B16 green; the isolated three-run example with the separate identity (F2) repeated; a security review of the collector path with S2 specialist acceptance before any evaluation uses it |

A new seal is required for any evaluation of the new candidate. Nothing sealed against `7796c08` changes, and results for different candidates are never merged.

## 3. Stop points

1. **Before any code:** PR #52 is integrated, and the product owner gives the implementation GO.
2. **After P1, P4 and P5:** demonstrate on the pinned kind version that `list` and `watch` with `resourceNames` need the `metadata.name` field selector (B2). If Kubernetes behaves differently from the proposal, stop and report. Do not widen RBAC.
3. **After P13:** B1–B16 are all green, and the existing CI jobs are unchanged and green. Then stop for review before requalification (K1–K4).
4. **Any conflict** with D8 (for example a need to read a general application ConfigMap, or to change the engine) is reported, not worked around.
