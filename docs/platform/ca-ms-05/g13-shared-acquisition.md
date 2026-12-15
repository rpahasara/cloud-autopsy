# CA-MS-05 G13: shared acquisition primitives and recordings through the adapter

| Item | Value |
|---|---|
| GO | CA-MS-05 Dedicated G13 Architectural Follow-up GO (bounded Tier 1 synthetic engineering, implementation, testing and draft PR preparation only) |
| Baseline | `main` `72193a63e234ca58531b98a130ab9bcb7f96c56b` (PR #60 merge commit; parents `0f877e6` and `00223ca`; tree equal to the approved head `00223ca`) |
| Branch | `feat/ca-ms-05-g13-shared-acquisition` (draft PR to `main`; not merged) |
| Findings addressed | CA5-GPT-005 ([CA-MS-05 §16](README.md#gpt-005)); ING-004 criterion "existing kind jobs and recordings 0.1 to 0.8 unchanged and green **through the adapter**" |
| Outcome | **Part 1 done:** one shared implementation of the parity-equal acquisition rules, used by the collector and the adapter, with no layer exception and no isolation change. **Part 2 stopped:** recordings 0.1 to 0.8 cannot be produced through the adapter within this bounded refactoring; the precise blockers are in [§7](#g13-recordings). G13 stays open; ING-004 stays Partially implemented |
| Status | Provisional, unreviewed. Not accepted, not integrated, no security acceptance, no production readiness |

## <a id="g13-baseline"></a>1. Baseline and preservation

Verified before any change: `origin/main` is `72193a6`, a normal merge commit whose parents are `0f877e6` (CA-MS-04 integration) and `00223ca` (the approved PR #60 head), with a tree identical to `00223ca`; CI runs 49354560952 (pull request, `00223ca`), 49354570870 (dispatch, `00223ca`) and 49466761589 (push, `72193a6`) all succeeded; the working tree was clean. The CA-MS-05 preservation check against the baseline itself returned `fail=0`.

Preserved and re-checked on the G13 head (`RESULT` of the preservation script against `72193a6`: only the files listed in [§9](#g13-files) differ):

| Item | Result |
|---|---|
| Migrations 0012, 0013, 0014 | Hashes unchanged (`d64d45da…`, `2131ad67…`, `96b443c8…`); no new migration |
| DeepSeek source reports `CA-AIR-001`, `CA-AIR-003` | `OK` |
| Archived evidence 43585433667, 43609551789, 43609551810 | `OK` (byte-identical) |
| Candidate `ca/pr-50-7796c08` | `7796c08af69be00c264e5a6f945af53eca03d76b`; manifest `d0a291955cac02dfab1987133bd061f87729b9e4289923fb7bad0e0ab7ef354a` |
| CA-DEC-006 | Proposed |
| Unchanged trees | `.github`, `deploy`, `examples` (all checked-in recordings), `docs/phase2`, `docs/architecture/adr`, CA-MS-04 review sources, `tools`, `tests/product_kit`, `prototype`, and the `app`, `api`, `core`, `db`, `engine`, `synthetic` packages |
| Six replay digests | Identical, full values in [§8.4](#g13-digests) |

CA-MS-04 obligations (AC-1/AT-23, AC-2, AC-6, P11, D-01 to D-05, D6, CA-DEC-005), S-03-01 to S-03-12, the D12 lock, PR #14, T1 to T7, S1 to S2, the DeepSeek evidence, every gate other than G13, and G11 and G12 as stated in [CA-MS-05 §17](README.md#closeout) are untouched by this change: none of their files changed and no High or Critical risk is accepted.

## <a id="g13-constraints"></a>2. Constraints found in P0

1. **Layer rules** (`tools/supply_chain/supply_chain.py` `LAYER_RULES`): `collector` may import `app` and `contracts`; `worker` may import `contracts` and `core`. The only layer both may import is **`contracts`**. `core` is not importable by the collector without a layer exception, which the GO forbids.
2. **Isolation.** The adapter runs as `worker/adapters/k8s_core_adapter.py` under Landlock with read access to the interpreter and `worker/adapters` only (`worker/isolation.py`), and imports its sibling package by relative import. It **cannot import `cloud_autopsy.contracts`** (or any product package) at run time. Widening the Landlock read set would change a CA-MS-04 isolation boundary, which the GO forbids.
3. Therefore no single file can be imported by both callers at run time. The shared module lives in `contracts` (the source) and the adapter carries a **byte-identical copy**, enforced by a test in the required `offline-checks` job. The module imports nothing, so the same bytes behave the same in both places. This is the one design choice the owner is asked to confirm ([§11](#g13-decisions), decision 1).

## <a id="g13-architecture"></a>3. Architecture before and after

Before (baseline `72193a6`): two independent implementations of the same rules.

```text
collector/client.py   status table, page shape, collection RV, duplicate UID, continue token, 410 restart  (+ collector policy)
collector/watch.py    watch status, ERROR envelope, framing, F3 RV order, recording entries               (+ collector policy)
worker/adapters/k8s_adapter/continuity.py   the same rules written again                                  (+ adapter policy)
```

After (G13 head):

```text
contracts/k8s_acquisition.py            single source: pure, import-free, deterministic
  |-- imported by collector/client.py, collector/watch.py         (collector -> contracts: permitted)
  `-- byte-identical copy: worker/adapters/k8s_adapter/k8s_acquisition.py
        `-- imported (relative) by continuity.py                 (no new edge: same package, isolation unchanged)
```

Dependency directions: `contracts` imports nothing; `collector` gains an edge to `contracts` (already permitted and already used); the adapter package gains a module inside itself. No cycle, no layer exception, no new dependency, no change to the isolation read set, the request allowlist (`requests.py`), the permission allowlist or RBAC. `supply_chain.py check`: inventory, workflows, images, dependency-manifests, imports, layers, secrets and sbom all PASS.

## <a id="g13-module"></a>4. Shared module: interfaces and ownership

Every function returns a neutral code; each caller maps it to its own vocabulary, so no recorded or reported value changes.

| Primitive | Rule it owns | Collector mapping | Adapter mapping |
|---|---|---|---|
| `classify_status(status)` | `ok` 200, `expired` 410, `denied` 401/403, `throttled` 429, `not_found` 404, `bad_request` 400/405/406/415/422, `unavailable` otherwise | `_failure`: denied, rate_limited, invalid, invalid, unavailable; list 410 restarts; watch 410 relists, 401/403 ends `denied` | `_status_reason`: permission_denied, throttled, resource_type_unsupported, invalid_response, api_unavailable; list 410 with a token restarts; watch 410 relists |
| `check_list_page(page, apiVersion, listKind)` | object; string `apiVersion` and `kind`; expected type; object `metadata`; list `items` (in that order) | any code: `invalid` / `list_shape_invalid` | `page_type_mismatch`: `resource_type_unsupported`; any other: `invalid_response` |
| `ListAttempt.same_collection(rv)` | every page reports the first page's collection resourceVersion (equality only, never ordered) | change: `rv_changed` (divergence 1) | change: restart (divergence 1) |
| `ListAttempt.first_sighting(uid)` | a UID appears once per attempt; a new attempt carries nothing over | `invalid` / `item_duplicate` | `invalid_response` |
| `may_restart(restarts, max)` | the bound on restarts | after 410: `expired` / `list_expired` when exhausted | after 410 or an RV change: `resource_version_expired` when exhausted |
| `next_continue_token(metadata)` | absent, null or empty ends the list; otherwise a non-empty printable-ASCII string of at most 8192 characters, else `continue_token_invalid` | `invalid` / `continue_token_invalid` | `invalid_response` (G13-F2) |
| `printable(text, n)` | the collector's printable rule (space included) | `_printable` is now this function | used through `next_continue_token` |
| `classify_watch_event(doc)` | envelope (object, known `type`, object `object`); `ERROR` 410 `expired`, 401/403 `denied`, else `unavailable` | `invalid_line`; relist; `denied` / `unavailable` with the integer code | `invalid_response`; relist; `permission_denied` / `invalid_response` |

Deliberately **not** in the shared module (caller policy): the four intentional divergences; resourceVersion syntax; JSON decoding and size bounds; projection; watch-line framing; event application. Decided ownership: the shared module owns the rules above; the collector owns recording facts, F3 decimal ordering and its projection; the adapter owns stream state, inference, Retry-After and its projection.

## <a id="g13-divergences"></a>5. The four intentional divergences and other differences

The four intentional divergences are unchanged, stay in the callers and are marked `G13 divergence n` in the code; the ten parity and divergence tests of `test_ca_ms05_acquisition_parity` are unchanged and pass.

| # | Divergence | Collector | Adapter |
|---|---|---|---|
| 1 | Collection RV changes between pages | `rv_changed`, no restart | restart (bounded) |
| 2 | Page bound reached | `truncated`, partial list kept and flagged | `limit_reached`, never a partial inventory |
| 3 | Repeated continue token | followed (bounded by `max_pages`) | pagination loop, `invalid_response` |
| 4 | 429 | `rate_limited` after one attempt | Retry-After honoured within bounds |

P0 also found pre-existing differences that are not among the four. They are kept as they are (behaviour preserving), pinned by the characterization suites, and listed here so they are visible, not endorsed:

| # | Difference | Collector | Adapter | Pinned by |
|---|---|---|---|---|
| PD-1 | 410 on the first page (no continue token) | restarts | `api_unavailable` | `410_on_first_page` |
| PD-2 | Collection RV syntax | printable, at most 256 (list mode records it; watch mode then requires the F3 decimal rule) | `[A-Za-z0-9._~-]{1,128}` | `collection_rv_with_space`, `collection_rv_200_chars` |
| PD-3 | Item without UID, or outside the namespace | kept if the projection accepts it | the list fails | `item_without_uid`, `two_items_without_uid` |
| PD-4 | Watch HTTP 5xx, 404, 429 | reconnect (bounded) | 5xx and 404 end the stream; 429 Retry-After then resume | existing CA-MS-05 and collector suites |
| PD-5 | `ERROR` event other than 410, 401, 403 | `unavailable` with the code | `invalid_response` | `error_500`, `error_without_code` |
| PD-6 | Event application | F3 decimal order: a regression or a redelivered event ends the segment | opaque RVs: redelivery dropped and counted, ordering anomaly relists | `DesignDifferenceTests` |
| PD-7 | JSON decoding | strict (`canonical.loads`) | `json.loads` with a size bound | `body_not_json` and collector suites |

## <a id="g13-findings"></a>6. Findings and corrections

Each was reproduced on the baseline before any change (rows of `test_g13_acquisition_characterization`, verified against the unchanged sources).

| ID | Finding | Before (baseline) | Disposition | After |
|---|---|---|---|---|
| G13-F1 | A server continue token outside the adapter's request allowlist (a space, a control character, over 8192 characters, a number) raised `RequestRefused` out of `Acquirer.list_all`. In the fixture entry point the process fails; in the agent, `step()` catches only `ValueError`, `KeyError`, `TypeError`, so the exception leaves the agent loop | exception | Defect, corrected: only that refusal, and only for a server token, becomes `invalid_response` for the stream; every other `RequestRefused` still raises | `invalid_response`, other streams continue |
| G13-F2 | The adapter treated any falsy `continue` (`0`, `false`, `[]`, `{}`) as the end of the list, and raised `TypeError` on a list token | `continue: 0` after one page reported **one of five pods as a complete inventory** | Defect, corrected by the shared continue-token rule (the collector's rule) | `invalid_response`, no inventory |
| G13-F3 | The collector raises `TypeError` out of `collect_list` on a list-valued item UID (watch mode ends the reader `reader_failed`) | exception | **Pre-existing, not changed**: fixing it changes collector-observable behaviour, outside the G13 relaxation. Pinned by `test_uid_that_is_not_hashable`; owner decision 3 | unchanged |
| G13-F4 | The shared module's first docstring used the word guarded by `test_no_kubeconfig_or_cluster_credentials_are_read`, failing that test at `760c65b` | n/a (introduced in this branch) | Corrected at `2519884` by rewording; the guard is unchanged | passes |

Also changed by adopting the shared page-shape order in the adapter: a page whose `items` is not a list now fails before an RV change could restart the list (`rv_change_on_a_page_whose_items_are_invalid`; before: restarted and listed). Seven adapter characterization rows changed in total, each keeping its baseline value in a comment; **no collector row changed**.

## <a id="g13-recordings"></a>7. Recordings 0.1 to 0.8: compatibility matrix and P3 blockers

| Version | What it records | Producer | Byte-identical historical | Adapter-generated | Compatibility transformation | Status through the adapter |
|---|---|---|---|---|---|---|
| 0.1 | responses declaring a coverage window | `synthetic/k8s_recordings.py` (no live producer); 3 checked-in examples | Yes: `examples/` unchanged | No | None | **Unsupported**: no live path (collector or adapter) can truthfully declare a coverage window (B-LIVE) |
| 0.2 | responses with a snapshot instant | `synthetic/k8s_recordings.py`; 2 checked-in examples | Yes: `examples/` unchanged | No | None | **Unsupported**: nothing places a list at an API-server instant (B-LIVE) |
| 0.3 | collector list mode, four collections | collector `collect.run` | Collector output **byte-identical** before and after G13 on 11 deterministic scenarios (147 files) | No | None | **Blocked**: B-PROJ, B-EVENTS, B-POLICY |
| 0.4 | list + watch + consistent-read probes | collector `run_watch` (kind: `collector-watch-kind`) | Not comparable byte for byte across runs (thread timing); collector suites and kind job green | No | None | **Blocked**: B-PROBE, B-RV, B-PROJ, B-EVENTS |
| 0.5 | 0.4 + pod logs | collector (`collector-logs-kind`) | as 0.4 | No | None | **Blocked**: as 0.4 + B-LOG |
| 0.6 | 0.5 + completeness, incident window | collector | as 0.4 | No | None | **Blocked**: as 0.5 |
| 0.7 | 0.6 without Events | collector | as 0.4 | No | None | **Blocked**: B-PROBE, B-RV, B-PROJ, B-LOG |
| 0.8 | 0.7 + declared projection ConfigMaps | collector (`collector-configmap-kind`) | as 0.4 | No | None | **Blocked**: as 0.7 + B-CM |

No adapter-generated recording exists, no compatibility transformation was introduced, and no legacy collector output is presented as adapter evidence. The collector code paths that write recordings are **not retired**.

Blockers, each verified on the G13 head:

| ID | Blocker | Evidence | What removing it requires |
|---|---|---|---|
| B-PROJ | Recordings hold collector-projected objects; the adapter's projection is a different allowlist | Collector and adapter projections of the 20 items in `examples/k8s-recordings`: **0 of 20 identical** (for example the collector keeps the revision annotation, `specDigest` and conditions; the adapter keeps `apiVersion` on owner references, `nodeName` and volume names) | The collector's sanitizing projection inside the adapter (a security-relevant allowlist change), or raw objects leaving the adapter (refused by design) |
| B-EVENTS | Recordings 0.3 to 0.6 contain an Events stream; the adapter has no Events type (eleven types) | `specs.SPECS` | A new adapter type with its own C1 to C3 evidence, permissions and RBAC |
| B-LOG | Recordings 0.5 to 0.8 contain pod logs; the adapter's request allowlist forbids the `log` segment | `requests.FORBIDDEN_SEGMENTS` | Widening the adapter request allowlist (a security boundary) |
| B-CM | Recording 0.8 contains ConfigMap projections; the allowlist forbids `configmaps` | `requests.FORBIDDEN_SEGMENTS` | Widening the adapter request allowlist (a security boundary) |
| B-PROBE | Recordings 0.4 to 0.8 derive verified coverage from consistent-read probes sent beside the watch on a session clock; the adapter sends no probes and `ca-adapter-protocol/0.2` carries no such facts | `continuity.py`, `core/protocol_v2.py` | A probe mechanism and protocol fields (a protocol change) |
| B-RV | Recordings 0.4 to 0.8 declare `rv_comparison: k8s-1.37-decimal` and the collector ends a segment on a regression; the adapter treats resourceVersions as opaque **by design** | PD-6, `DesignDifferenceTests` | Reversing a CA-MS-05 design decision |
| B-POLICY | Recording 0.3 records the collector's outcomes; divergences 1 and 2 give the adapter different outcomes on the same input | parity suite | Running collector policy in the adapter, which removes the adapter's fail-closed behaviour |
| B-LIVE | 0.1 and 0.2 have no live producer at all | `synthetic/k8s_recordings.py` is the only writer | Not removable by acquisition code |

Each of these exceeds "bounded refactoring" and several change security boundaries the GO requires preserved. Per the GO's stop rule, the P3 work stopped here with the evidence preserved; the criterion was not reinterpreted.

## <a id="g13-verification"></a>8. Verification

### 8.1 New and changed tests

| Suite | Tests | What it pins |
|---|---|---|
| `tests/app/test_g13_acquisition_characterization.py` | 5 (27 list cases, 12 first-page statuses, both status tables over 100 to 599, 14 watch-line envelopes, the unhashable UID) | both sides' complete observable result, recorded on the baseline before any change |
| `tests/app/test_g13_watch_stream_parity.py` | 9 (7 parity, 2 design differences) | one open watch stream read by both sides: resume after close, bookmarks, ERROR 410 and 403 mid-stream, a truncated last line, a line over the bound, a malformed envelope, RV regression, redelivery; verified identical on `72193a6` |
| `tests/contracts/test_k8s_acquisition.py` | 18 | every primitive; byte identity of the adapter copy; the module imports nothing; LF line endings |
| `tests/app/test_ca_ms05_acquisition_parity.py` | 10, **unchanged** | six parity cases and the four divergences |

### 8.2 Collector output compatibility

Collector list mode (recording 0.3, bundle and report) was run at `72193a6` and on the G13 head with the same synthetic `FakeApi`, the same deterministic client clock and 11 scenarios (clean; collection RV change; 410 once with restart; 410 exhausted; 403; 429; 503; duplicate item; body not JSON; page bound; item RV drift). All **147 output files are byte-identical** (listing digest `c42a1aaf3fb8385e74de29d6a67d4f5dfd1b1501b28bb29491bf29d0c8a1489b` on both). Watch-mode recordings (0.4 to 0.8) depend on thread timing, so byte comparison across runs is not meaningful; their compatibility rests on the unchanged collector suites, on replay re-verification (`k8s_watch_recording.verify_bundle`) and on the four collector kind jobs. No normalization was introduced to compare them.

### 8.3 Suites

Local results (Windows, no Docker; PostgreSQL and kind run only in CI), on the G13 head unless stated: see the draft PR description for counts and CI run identifiers, recorded there so that recording them does not change the head under test.

### 8.4 <a id="g13-digests"></a>Replay digests

Recomputed on the G13 head and compared with the baseline values computed the same way on `72193a6` (the CA-MS-05 preservation record):

| Case | Outcome | Baseline `72193a6` | G13 head | Equal |
|---|---|---|---|---|
| clock-unknown | abstained | `f9934a8b3a8ce443c3bb4207127e505550f753f09f582f58b772910c98be46e7` | `f9934a8b3a8ce443c3bb4207127e505550f753f09f582f58b772910c98be46e7` | Yes |
| config-cause | resolved | `c95ad8038fada020162fa4add60429e500eabe1ced7687bf9b50e8b0868f58a5` | `c95ad8038fada020162fa4add60429e500eabe1ced7687bf9b50e8b0868f58a5` | Yes |
| configmap-conflict | abstained | `c9277c489fdd345455671ce8be5ddd49ffc332eddc0fe7ae3afbba22bea6d9b4` | `c9277c489fdd345455671ce8be5ddd49ffc332eddc0fe7ae3afbba22bea6d9b4` | Yes |
| configmap-unavailable | abstained | `080a1cd3f47a11d1ce853e641a2d37cdd712c9ac554faf0eb2d456ebc158ecac` | `080a1cd3f47a11d1ce853e641a2d37cdd712c9ac554faf0eb2d456ebc158ecac` | Yes |
| no-symptom | abstained | `58e15e48f5dfc9067742bffb3bd5cdd29d30f7fd886898d175b223af1004c980` | `58e15e48f5dfc9067742bffb3bd5cdd29d30f7fd886898d175b223af1004c980` | Yes |
| symptom-before-change | abstained | `98229e03cb56d1cbcaa3862cf0b234075c9a207b3883bd11d8d8919d980e1ae4` | `98229e03cb56d1cbcaa3862cf0b234075c9a207b3883bd11d8d8919d980e1ae4` | Yes |

All values are `ca-investigation-result-sha256/0.2-provisional`.

### 8.5 Kind

No workflow changed and no job was added. The existing jobs whose path filters include `src/cloud_autopsy/collector/`, `contracts/` or `worker/` run on the draft PR: `collector-kind`, `collector-watch-kind`, `collector-logs-kind`, `collector-configmap-kind` (the rewired collector, recordings 0.3 to 0.8) and `k8s-adapter-kind` (the rewired adapter path and the real-token RBAC tests, scope unchanged). They exercise the shared primitives on both sides on a disposable kind v1.37.0 cluster; they do not, and cannot, show recordings produced through the adapter ([§7](#g13-recordings)).

### 8.6 Transient collector observation

The unresolved transient collector error recorded in [CA-MS-05 §12](README.md#verification) is tracked here: every local collector run during G13 is listed in the draft PR description with its result, and any failure with its full diagnostics. No root cause is claimed.

## <a id="g13-files"></a>9. Changed files

| File | Change |
|---|---|
| `src/cloud_autopsy/contracts/k8s_acquisition.py` | New: the shared primitives (source) |
| `src/cloud_autopsy/worker/adapters/k8s_adapter/k8s_acquisition.py` | New: byte-identical copy for the isolated adapter |
| `src/cloud_autopsy/collector/client.py` | Uses the shared status table, page shape, RV equality, duplicate UID, restart bound, token rule and printable rule; divergences marked |
| `src/cloud_autopsy/collector/watch.py` | Uses the shared watch status table and event envelope |
| `src/cloud_autopsy/worker/adapters/k8s_adapter/continuity.py` | Uses every primitive; G13-F1 and G13-F2 corrections; divergences marked |
| Three test files ([§8.1](#g13-verification)) | New |
| This record, CA-MS-05 README §18 and §19, FEATURE-CATALOG, CURRENT-STATE, MASTER-ROADMAP, TRACEABILITY, PROVIDER-COVERAGE, PROVIDER-INTEGRATION-ARCHITECTURE, product README | Documentation |

Contract profiles 1 to 5, recording versions, observation kinds, the adapter protocol, projections, request and permission allowlists, RBAC manifests, workflows and migrations are unchanged.

## <a id="g13-security"></a>10. Security and residual risks

- The shared module performs no I/O and imports nothing; it reads no credential, environment, cluster configuration file or database. It only decides on values a caller already decoded.
- The adapter's isolation read set, seccomp policy, request allowlist and forbidden segments are unchanged. G13-F1 turns an exception into a typed gap without echoing the token (the gap is a fixed code).
- G13-F2 removes a path by which a malformed `continue` value made a partial list look like a complete inventory, which could later be read as deletions.
- Residual: the physical copy could drift. Mitigated by the byte-identity test in the required `offline-checks` job; the copy has no imports, so it cannot reach anything the source cannot.
- Residual: G13-F3 (collector crash on a list-valued UID) remains; impact is a failed collection run on a hostile or broken API server, not data exposure.
- Residual: PD-1 to PD-7 remain different between the two sides.
- Residual (unchanged): G13 is open, so real Kubernetes adapter integration stays blocked.
- No High or Critical risk is accepted. This is not a security acceptance.

## <a id="g13-decisions"></a>11. Assessments, proposed dispositions and owner decisions

**ING-004.** The criterion "existing kind jobs and recordings 0.1 to 0.8 unchanged and green through the adapter" is **not met**: kind jobs and recordings are unchanged and green, but no recording is produced through the adapter. Proposed: **stays Partially implemented**; the row records the shared primitives and the blocker.

**G13** ("ING-004 recordings 0.1 to 0.8 produced through the adapter, and one shared acquisition implementation"). The second half is met for the parity-equal rules ([§4](#g13-module)); the remaining duplication is listed below. The first half is blocked ([§7](#g13-recordings)). Proposed: **G13 stays open**; it is **not** proposed for closure.

Remaining duplication (recorded, not removed): list-loop control flow (pagination, page counting, timing stamps) exists twice; watch-line framing exists twice and is transport-specific; event application exists in the adapter and, for recordings, in the app-layer converter (`app/k8s_watch_recording.py`); projections differ by design; the collector's recording writers are the only writers.

Owner decisions requested:

1. Confirm the physical-copy mechanism (contracts source plus a test-enforced byte-identical copy in the adapter package) as satisfying "one shared implementation" for the shared rules, or direct another mechanism (each alternative needs a layer exception or an isolation change).
2. Decide how the blocked recording half of G13 is to be pursued: a separate GO that authorizes the security-boundary and protocol changes in [§7](#g13-recordings) (Events type, `log` and `configmaps` requests, probes, decimal RV comparison, a collector-compatible projection), or another course the owner sets. The criterion itself is the owner's; it is not reinterpreted here.
3. Authorize, or not, correcting G13-F3 in the collector (crash to a typed `invalid` outcome), which changes collector-observable behaviour on hostile input.
4. Keep or converge each of PD-1 to PD-7.

Remaining gates: G1, G3 to G12 unchanged; G13 open as above. G11 (durable assignments, lease-generation fencing, duplicate-result semantics, restart recovery) before non-loopback agent activation and G12 (distributed concurrency limits, durable accepted scheduling requests) before production scheduling are unchanged.
