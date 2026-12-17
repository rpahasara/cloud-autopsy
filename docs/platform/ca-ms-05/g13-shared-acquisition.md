# CA-MS-05 G13: shared acquisition primitives and recordings through the adapter

| Item | Value |
|---|---|
| GO | CA-MS-05 Dedicated G13 Architectural Follow-up GO (bounded Tier 1 synthetic engineering, implementation, testing and draft PR preparation only) |
| Baseline | `main` `72193a63e234ca58531b98a130ab9bcb7f96c56b` (PR #60 merge commit; parents `0f877e6` and `00223ca`; tree equal to the approved head `00223ca`) |
| Branch | `feat/ca-ms-05-g13-shared-acquisition` (draft PR to `main`; not merged) |
| Findings addressed | CA5-GPT-005 ([CA-MS-05 §16](README.md#gpt-005)); ING-004 criterion "existing kind jobs and recordings 0.1 to 0.8 unchanged and green **through the adapter**" |
| Outcome | **Part 1 done:** one shared implementation of the parity-equal acquisition rules, used by the collector and the adapter, with no layer exception and no isolation change. **Part 2 stopped:** recordings 0.1 to 0.8 cannot be produced through the adapter within this bounded refactoring; the precise blockers are in [§7](#g13-recordings). G13 stays open; ING-004 stays Partially implemented |
| Status | Provisional, unreviewed. Not accepted, not integrated, no security acceptance, no production readiness |
| Corrections | CA-MS-05 G13 Focused Corrections and Architecture Review GO (reviewed head `201def8`): G13-GPT-001, G13-F3 and PD-7 corrected; G13-F5 recorded; copy utility added; recording options in a separate design-only record, [g13-recording-options.md](g13-recording-options.md). See [§12](#g13-corrections) |

**Update (2026-12-17).** Integrated on `main` by PR #61 (normal merge commit `464624d`) under the owner's controlled-integration GO, Tier 1 internal synthetic engineering scope only. The table above, §1 to §14 and every "draft PR", "not merged" or "prepared, not executed" statement describe the state **before** this merge and are kept as written. Integration facts: [§15](#g13-integration). G13 stays open; ING-004 stays Partially implemented; CA-DEC-009 stays Proposed.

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
| Unchanged trees | `.github`, `deploy`, `examples` (all checked-in recordings), `docs/phase2`, `docs/architecture/adr`, CA-MS-04 review sources, `tools` (apart from the developer utility `tools/sync_shared_acquisition.py` added by the corrections GO), `tests/product_kit`, `prototype`, and the `app`, `api`, `core`, `db`, `engine`, `synthetic` packages |
| Six replay digests | Identical, full values in [§8.4](#g13-digests) |

CA-MS-04 obligations (AC-1/AT-23, AC-2, AC-6, P11, D-01 to D-05, D6, CA-DEC-005), S-03-01 to S-03-12, the D12 lock, PR #14, T1 to T7, S1 to S2, the DeepSeek evidence, every gate other than G13, and G11 and G12 as stated in [CA-MS-05 §17](README.md#closeout) are untouched by this change: none of their files changed and no High or Critical risk is accepted.

## <a id="g13-constraints"></a>2. Constraints found in P0

1. **Layer rules** (`tools/supply_chain/supply_chain.py` `LAYER_RULES`): `collector` may import `app` and `contracts`; `worker` may import `contracts` and `core`. The only layer both may import is **`contracts`**. `core` is not importable by the collector without a layer exception, which the GO forbids.
2. **Isolation.** The adapter runs as `worker/adapters/k8s_core_adapter.py` under Landlock with read access to the interpreter and `worker/adapters` only (`worker/isolation.py`), and imports its sibling package by relative import. It **cannot import `cloud_autopsy.contracts`** (or any product package) at run time. Widening the Landlock read set would change a CA-MS-04 isolation boundary, which the GO forbids.
3. Therefore no single file can be imported by both callers at run time. The shared module lives in `contracts` (the source) and the adapter carries a **byte-identical copy**, enforced by a test in the required `offline-checks` job. The module imports nothing, so the same bytes behave the same in both places. This is the one design choice the owner is asked to confirm ([§11](#g13-decisions), decision 1). **Owner disposition (corrections GO):** accepted for the extracted primitives only (blob `adc106963195dde230dae4cfb2d874cfa4d514e4` for both files at `201def8`); it does not close G13, and the list loops, watch-line framing and event application remain duplicated, not unified ([§11](#g13-decisions)). `tools/sync_shared_acquisition.py` verifies the copy without modifying it (the default) or synchronizes it with `--write`; it is developer-only and runs in no product path or CI job; the required CI equality test is unchanged.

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
| PD-3 | Item without UID (missing or null), or outside the namespace | kept if the projection accepts it | the list fails | `item_without_uid`, `two_items_without_uid` |
| PD-4 | Watch HTTP 5xx, 404, 429 | reconnect (bounded) | 5xx and 404 end the stream; 429 Retry-After then resume | existing CA-MS-05 and collector suites |
| PD-5 | `ERROR` event other than 410, 401, 403 | `unavailable` with the code | `invalid_response` | `error_500`, `error_without_code` |
| PD-6 | Event application | F3 decimal order: a regression or a redelivered event ends the segment | opaque RVs: redelivery dropped and counted, ordering anomaly relists | `DesignDifferenceTests` |
| PD-7 | JSON decoding | strict (`canonical.loads`) | Before the corrections GO: `json.loads` with a size bound. Now: `continuity._strict_loads` (stdlib), refusing duplicate keys, NaN / Infinity and lone surrogates; numbers still decode and the projection bounds them ([§12](#g13-corrections)) | `body_not_json`, collector suites, `test_g13_pd7_strict_decoding` |

## <a id="g13-findings"></a>6. Findings and corrections

Each was reproduced on the baseline before any change (rows of `test_g13_acquisition_characterization`, verified against the unchanged sources).

| ID | Finding | Before (baseline) | Disposition | After |
|---|---|---|---|---|
| G13-F1 | A server continue token outside the adapter's request allowlist (a space, a control character, over 8192 characters, a number) raised `RequestRefused` out of `Acquirer.list_all`. In the fixture entry point the process fails; in the agent, `step()` catches only `ValueError`, `KeyError`, `TypeError`, so the exception leaves the agent loop | exception | Defect, corrected: only that refusal, and only for a server token, becomes `invalid_response` for the stream; every other `RequestRefused` still raises | `invalid_response`, other streams continue |
| G13-F2 | The adapter treated any falsy `continue` (`0`, `false`, `[]`, `{}`) as the end of the list, and raised `TypeError` on a list token | `continue: 0` after one page reported **one of five pods as a complete inventory** | Defect, corrected by the shared continue-token rule (the collector's rule) | `invalid_response`, no inventory |
| G13-F3 | The collector raises `TypeError` out of `collect_list` on a list-valued item UID (watch mode ends the reader `reader_failed`) | exception | Recorded as pre-existing and not changed by the first G13 pass; **corrected under the corrections GO** (owner decision 3 authorized) | `invalid` / `item_uid_invalid` ([§12](#g13-corrections)) |
| G13-GPT-001 | Adapter `_event()` returned control words (`"end"`, `"relist"`) and resourceVersions in one value, and `RQ.OPAQUE_RV` accepts both words, so a BOOKMARK or object resourceVersion `end` or `relist` was taken as control flow | `end`: watch silently ended, later events never requested; `relist`: spurious relist and gaps | Defect, corrected (typed `_Applied`) | resumes from that resourceVersion; genuine controls unchanged |
| G13-F5 | App-layer recording reader `_load_response` raises `TypeError` on a list- or object-valued UID in a recording response file (same set membership as F3) | exception | Recorded, not corrected at the corrections GO; **corrected under the final corrections GO** ([§13](#g13-final)) | `uid_invalid`, acquisition `invalid_response` |
| G13-F6 | The watch-recording reader (`app/k8s_watch_recording`, 0.4 to 0.8) raises `TypeError` on a list- or object-valued UID in a list item or event object | exception | Recorded at the final corrections GO; the defect family is **corrected under the final integration-readiness GO** ([§14](#g13-integration-readiness)) | `uid_invalid` / `deleted_object_invalid`; never complete |
| G13-GPT-002 | Adapter `_rv` assumed a BOOKMARK's `metadata` is an object | `AttributeError` out of `A.acquire` | Defect, corrected ([§13](#g13-final)) | `invalid_response` for that stream |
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
| B-PROJ | Recordings hold collector-projected objects; the adapter's projection is a different allowlist | Collector and adapter projections of the 20 items in `examples/k8s-recordings`: none of the 20 compared item projections were identical; all 20 differed (for example the collector keeps the revision annotation, `specDigest` and conditions; the adapter keeps `apiVersion` on owner references, `nodeName` and volume names) | The collector's sanitizing projection inside the adapter (a security-relevant allowlist change), or raw objects leaving the adapter (refused by design) |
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
| `tests/app/test_g13_rv_control_separation.py` (corrections GO) | 14 | G13-GPT-001: control words as resourceVersions on BOOKMARK, ADDED, MODIFIED, DELETED; genuine ERROR 410, HTTP 410, ordering anomaly, 403, 500, malformed line, window deadline |
| `tests/collector/test_g13_malformed_uid.py` (corrections GO) | 10 | G13-F3: list, object, integer, boolean, zero, false; malformed after valid items; `1` vs `True`; missing and null unchanged; float still `body_not_strict_json`; end-to-end run without the value in any file; watch mode first list and relist |
| `tests/app/test_g13_recording_reader_uid.py` (corrections GO) | 2 | G13-F5 pinned as present behaviour |
| `tests/app/test_g13_pd7_strict_decoding.py` (corrections GO) | 5 | PD-7: list pages and watch lines with duplicate keys, NaN / Infinity, lone surrogate; valid inputs and numbers unchanged |
| `tests/contracts/test_sync_shared_acquisition.py` (corrections GO) | 7 | the copy utility: verify does not modify, drift exits 1, `--write` synchronizes, missing files, CRLF refused, not imported by product code |

### 8.2 Collector output compatibility

Five different statements, kept apart:

| What | Statement | Evidence |
|---|---|---|
| Historical recordings | The checked-in recordings (`examples/`) are **unchanged** files | preservation check, [§1](#g13-baseline) |
| Collector-generated deterministic output | Collector list mode on 11 fixed synthetic scenarios is **byte-identical** at `72193a6`, `201def8` and the corrections head | below |
| Replay digests | The six investigation result digests are **equal** | [§8.4](#g13-digests) |
| Timing-dependent watch output | Watch-mode recordings (0.4 to 0.8) are **not** byte-comparable across runs; **no byte equivalence is claimed** for them | collector suites, `verify_bundle`, kind jobs |
| Adapter-generated recordings | **None exist** | [§7](#g13-recordings) |

Collector list mode (recording 0.3, bundle and report) was run at `72193a6` and on the G13 head with the same synthetic `FakeApi`, the same deterministic client clock and 11 scenarios (clean; collection RV change; 410 once with restart; 410 exhausted; 403; 429; 503; duplicate item; body not JSON; page bound; item RV drift). All **147 output files are byte-identical** (listing digest `c42a1aaf3fb8385e74de29d6a67d4f5dfd1b1501b28bb29491bf29d0c8a1489b` on both; recomputed on the corrections head after G13-F3 with the same digest, since none of the 11 scenarios has a malformed UID). Watch-mode recordings (0.4 to 0.8) depend on thread timing, so byte comparison across runs is not meaningful; their compatibility rests on the unchanged collector suites, on replay re-verification (`k8s_watch_recording.verify_bundle`) and on the four collector kind jobs. No normalization was introduced to compare them.

### 8.3 Suites

Local results (Windows, no Docker; PostgreSQL and kind run only in CI), on the G13 head unless stated: see the draft PR description for counts and CI run identifiers, recorded there so that recording them does not change the head under test.

### 8.4 <a id="g13-digests"></a>Replay digests

Recomputed on the G13 head (and again on the corrections head, all six equal) and compared with the baseline values computed the same way on `72193a6` (the CA-MS-05 preservation record):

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

**Corrections GO investigation (2026-12-15).** A bounded set of 12 full `tests/collector` runs, one after another, with nothing else running on the machine except the CPU load where stated. Each run used `python -I -X faulthandler -m unittest discover -v`. The environment was Windows 11 Pro 10.0.26300, Python 3.13.5, OpenSSL 3.2.4 and 14 logical CPUs; the load was 14 busy-loop processes. No timeout, retry, quarantine or assertion was changed.

| Tree | Condition | Runs | Result | Duration |
|---|---|---|---|---|
| corrected head `7d1d145` (212 tests) | isolated | 5 | 4 OK; run 4: 1 failure | 267 to 328 s |
| corrected head | CPU load | 3 | 2 OK; run 7: 1 failure | 294 to 328 s |
| baseline `72193a6` (202 tests) | isolated | 2 | OK | 255 to 267 s |
| baseline | CPU load | 2 | OK | 297 to 307 s |

The intermittent failure **recurred**, both times in `tests/collector/test_pod_log_session.py`, as an assertion failure, not an error:

1. Run 4, `Faults.test_name_reuse_attributes_nothing_to_the_old_pod`: `'name_reused' not found in {'not_collected'}`. The report contains **no log stream at all for the old Pod UID**. That UID is reported `not_collected`, and every stream belongs to the new Pod.
2. Run 7, `Clean.test_proven_log_coverage_is_a_complete_batch_with_a_log_basis` (line 92): some log line has no `observed` time. The converter adds one only when a line has a protocol lower bound (`lower_ns`, `app/k8s_watch_recording.py`). A line written before the first handshake bound correctly carries only its `event` time.

**Classification (provisional): timing sensitivity in the test harness, not a product defect.** These scenarios are driven by `FW.Mutator(steps, interval=0.3, delay=0.2)`, which applies its steps on a wall-clock schedule regardless of the collector's progress. Each failure is the outcome expected when the collector's threads fall behind that schedule:
- in run 4 the old Pod is deleted before its log stream opens, so the name-reuse window never exists;
- in run 7 a line precedes the first handshake bound.

In both cases the product output stayed safe. Nothing was attributed to the old Pod, the missing stream was reported as a gap, and no time was invented.

Neither test file, the fakes, the collector log code nor the converter differs from `72193a6`; G13 changed only `collector/client.py` and `collector/watch.py`. The four baseline runs passed, but four runs are too few to show that the baseline is free of the failure. Unresolved: the earlier observations cannot be identified with these failures. The one recorded in CA-MS-05 §12 was an *error* whose text was never captured. The local run of `760c65b` under concurrent CPU load reported `failures=1` with the failing test not captured; it is consistent with the failures above, but that is not proven. No correction was made (unrelated to G13). Raw logs were kept outside the repository and are summarized here and in the draft PR description.

**Update (final corrections GO).** The mechanism of runs 4 and 7 was captured, and the harness was stabilized on transport milestones ([§13.5](#g13-final)). A 50-run bounded campaign then passed with zero failures (§13.6). The provisional classification above is kept as written.

## <a id="g13-files"></a>9. Changed files

| File | Change |
|---|---|
| `src/cloud_autopsy/contracts/k8s_acquisition.py` | New: the shared primitives (source) |
| `src/cloud_autopsy/worker/adapters/k8s_adapter/k8s_acquisition.py` | New: byte-identical copy for the isolated adapter |
| `src/cloud_autopsy/collector/client.py` | Uses the shared status table, page shape, RV equality, duplicate UID, restart bound, token rule and printable rule; divergences marked |
| `src/cloud_autopsy/collector/watch.py` | Uses the shared watch status table and event envelope |
| `src/cloud_autopsy/worker/adapters/k8s_adapter/continuity.py` | Uses every primitive; G13-F1 and G13-F2 corrections; divergences marked |
| Three test files ([§8.1](#g13-verification)) | New |
| `src/cloud_autopsy/collector/client.py` (corrections GO) | G13-F3: a present non-string UID is `invalid` / `item_uid_invalid` |
| `src/cloud_autopsy/worker/adapters/k8s_adapter/continuity.py` (corrections GO) | G13-GPT-001 typed `_Applied`; PD-7 `_strict_loads` |
| `tools/sync_shared_acquisition.py` (corrections GO) | New developer utility (verify by default, `--write` to synchronize) |
| Five test files, `test_g13_acquisition_characterization.py` (one row: F3), [g13-recording-options.md](g13-recording-options.md) (corrections GO) | New or changed |
| This record, CA-MS-05 README §18 and §19, FEATURE-CATALOG, CURRENT-STATE, MASTER-ROADMAP, TRACEABILITY, PROVIDER-COVERAGE, PROVIDER-INTEGRATION-ARCHITECTURE, product README | Documentation |

Contract profiles 1 to 5, recording versions, observation kinds, the adapter protocol, projections, request and permission allowlists, RBAC manifests, workflows and migrations are unchanged.

## <a id="g13-security"></a>10. Security and residual risks

- The shared module performs no I/O and imports nothing; it reads no credential, environment, cluster configuration file or database. It only decides on values a caller already decoded.
- The adapter's isolation read set, seccomp policy, request allowlist and forbidden segments are unchanged. G13-F1 turns an exception into a typed gap without echoing the token (the gap is a fixed code).
- G13-F2 removes a path by which a malformed `continue` value made a partial list look like a complete inventory, which could later be read as deletions.
- Residual: the physical copy could drift. Mitigated by the byte-identity test in the required `offline-checks` job; the copy has no imports, so it cannot reach anything the source cannot.
- G13-F3 corrected: the collector no longer raises on a malformed UID, and no longer reports a list with a numeric or boolean UID as consistent.
- Residual: G13-F5 (app-layer recording reader raises on a list- or object-valued UID in a hand-made or altered recording file) remains; impact is a failed load, not data exposure.
- G13-GPT-001 corrected: a resourceVersion can no longer end or relist a watch by its spelling.
- PD-7 corrected for the listed ambiguities; the adapter's decoder is still not the canonical profile (it cannot import it).
- Residual: PD-1 to PD-6 remain different between the two sides.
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
5. Authorize, or not, correcting G13-F5 in the app-layer recording reader.

Disposition at the corrections GO: decision 1 accepted for the extracted primitives only; decision 3 authorized and done (G13-F3); PD-7 corrected (§12); PD-1 to PD-6 preserved as caller-specific behaviour, not formally accepted, with implications recorded at their receiving gates in §12; decisions 2, 4 (beyond PD-7) and 5 remain open; decision 2 has a design-only options record.

Remaining gates: G1, G3 to G12 unchanged; G13 open as above. G11 (durable assignments, lease-generation fencing, duplicate-result semantics, restart recovery) before non-loopback agent activation and G12 (distributed concurrency limits, durable accepted scheduling requests) before production scheduling are unchanged.

## <a id="g13-corrections"></a>12. Corrections GO (reviewed head `201def8`)

Synthetic only; every reproduction ran on `72193a6` (a separate worktree) and on `201def8` with identical results, then on the corrected head.

### 12.1 G13-GPT-001: resourceVersion versus control flow (adapter)

`continuity.Acquirer._event` returned `"end"`, `"relist"` or a resourceVersion as one value. `_watch_once` tested that value for the two words before treating it as a resourceVersion. `RQ.OPAQUE_RV` (`[A-Za-z0-9._~-]{1,128}`) accepts both words, so a valid opaque resourceVersion could steer the stream. Reproduced through `A.acquire` on both baselines:

| Input | Before | After |
|---|---|---|
| BOOKMARK rv `end`, then ADDED | stream ended; the next watch was never requested; coverage `full_scan`; no change | resumes from `end`; `event_continuity`; the ADDED is an observed change |
| BOOKMARK rv `relist` | spurious relist; `continuity_gap` and `resource_type_unsupported` gaps | no relist, no gap |
| ADDED rv `end` | change recorded, then the watch ended silently with no gap | change recorded, watch resumes |
| MODIFIED rv `relist` | spurious relist and gaps | no relist |
| genuine ERROR 410, HTTP 410, ordering anomaly, 403, 500, malformed line, window deadline | relist / end as designed | unchanged |

Correction: `_event` returns a frozen `_Applied(control, resource_version)`; control outcomes are only ever produced by the genuine conditions. resourceVersion syntax and opaque semantics are unchanged; no valid resourceVersion is restricted. The characterization harness maps `_Applied` back to the pinned value, and no expected row changed. The 14 tests in `test_g13_rv_control_separation.py`: on `72193a6`, 5 fail and 1 errors (the `_Applied` type test); the 8 genuine-control tests pass on both.

### 12.2 G13-F3: malformed collector item UID

`collect_list` passed any non-null UID to `ListAttempt.first_sighting`, a set membership test.

| UID | Before (both baselines) | After |
|---|---|---|
| list, object | `TypeError: unhashable type` out of `collect_list` (`first_sighting` ← `collect_list`); in watch mode the first list left **no** list or end entry, and a relist was not recorded | `invalid` / `item_uid_invalid`, no items, no collection resourceVersion |
| integer, boolean, `0`, `false` | dropped by the projection; list reported `consistent` (a false completeness claim for that item's identity); `1` and `True` collided as `item_duplicate` | `invalid` / `item_uid_invalid` |
| float | `body_not_strict_json` (canonical decoder) | unchanged |
| missing, null | `consistent`, item kept (PD-3) | unchanged |
| valid; valid duplicate | `consistent`; `item_duplicate` | unchanged |

Watch events were not affected (event projection drops non-string UIDs without hashing). Diagnostics carry the fixed code only; `test_recording_and_report_carry_the_code_and_never_the_value` checks that a planted value appears in no output file. The 147-file deterministic collector output is unchanged ([§8.2](#g13-verification)). The characterization row `test_uid_that_is_not_hashable` now pins the corrected value and keeps the baseline in its docstring. On `72193a6` the new suite gives 13 failures and 4 errors; the unchanged-behaviour cases pass on both.

Beyond the recorded reproduction: **G13-F5**. `app/k8s_recording._load_response` has the same unhashable-UID crash for a list- or object-valued UID in a recording response file. Integer, boolean and null load. It is not corrected (app layer, outside the authorized correction) and is pinned by `test_g13_recording_reader_uid.py`.

### 12.3 PD-7: JSON evidence integrity

Each crafted input was sent through the adapter's real path (`A.acquire` with the fixture transport), encoded as the adapter encodes its result, and decoded by the host (`protocol_v2.decode_result`, which uses the canonical decoder).

| Input | Collector (`canonical.loads`) | Adapter before | Adapter after |
|---|---|---|---|
| Duplicate key in an item (`uid`, `namespace`, `resourceVersion`, `nodeName`) | rejected | **last value projected and published** and accepted by the host (for example `uid-2` instead of `uid-1`; `999` instead of `1000`; `node-2`), except a later wrong namespace, which the namespace check caught | `invalid_response`, nothing published |
| Duplicate page `kind`, page `resourceVersion`, `items` | rejected | last value used | `invalid_response` |
| Duplicate key in a watch line (`type`, object `uid` or `resourceVersion`, BOOKMARK `resourceVersion`, ERROR `code`) | rejected (`invalid_line`) | last value applied (a duplicate ERROR code took the last code) | `invalid_response` for the stream |
| `NaN`, `Infinity`, `-Infinity` | rejected | accepted; dropped by the projection in integer fields, ignored elsewhere | `invalid_response` |
| Escaped lone surrogate | rejected | decoded, then `UnicodeEncodeError` out of `encode`: the whole adapter run failed | `invalid_response` for that request |
| Invalid UTF-8, malformed JSON | rejected | `invalid_response` | unchanged |
| Nesting | rejected over the profile depth | bounded by `RecursionError` → `invalid_response`; deep nesting in an ignored field is accepted | unchanged |
| Unexpected arrays or scalars (`metadata` array, `items` object) | `list_shape_invalid` | `invalid_response` (shared page shape) | unchanged |
| Fractions, oversized integers, booleans in integer fields | floats rejected; integer range bounded | decoded; the projection drops them (`fields_dropped`) | unchanged |
| Oversized page or watch line | `page_too_large` / line bound | `limit_reached` / line bound | unchanged |
| Ambiguous UID or resourceVersion values | collector rules | shared and adapter rules (F2, F3 analogues already typed) | unchanged apart from duplicates |

Correction: `continuity._strict_loads` uses stdlib `json` only, with an `object_pairs_hook` that refuses duplicate keys at any depth, a `parse_constant` that refuses `NaN` and `Infinity`, and a check that the decoded value is encodable as UTF-8 (lone surrogates). It is not the canonical profile, which the isolated adapter cannot import, and it adds no dependency. Size bounds, nesting behaviour and typed errors are unchanged. These inputs are not valid JSON, or not unambiguous JSON (RFC 8259 §4: names SHOULD be unique), so valid inputs do not change. The test cases for valid inputs and numbers pass on `72193a6` and on the corrected head, and the ms05 (169), g13, adapter and parity suites pass unchanged. No protocol or security-boundary change was needed. The job document the adapter reads from the host (`k8s_core_adapter.py`) is produced by the host in canonical form and is out of PD-7 scope.

### 12.4 PD-1 to PD-6: preserved, implications at receiving gates

Preserved as caller-specific behaviour, **not** formally accepted; the four intentional divergences and the ten parity tests are unchanged.

| PD | Implication | Receiving gate |
|---|---|---|
| PD-1 | A 410 on a first page is a restart for the collector and `api_unavailable` for the adapter; the adapter can under-report a recoverable expiry | G13 closure review; G1 (real clusters, where compaction makes 410 common) |
| PD-2 | Collection resourceVersions accepted by one side are refused by the other (space, over 128 characters) | G3 (other Kubernetes versions) and G1 |
| PD-3 | An item without a UID, or outside the namespace, is kept by the collector and fails the adapter's list | G13 closure review; ING-004 recording decision ([options record](g13-recording-options.md)) |
| PD-4 | Watch 5xx, 404 and 429 reconnect in the collector and end (or wait for Retry-After) in the adapter | G9 (watch scheduling) and G10 (Retry-After transport) |
| PD-5 | Non-410/401/403 ERROR events are `unavailable` in the collector and `invalid_response` in the adapter | G13 closure review |
| PD-6 | Decimal order in the collector vs opaque resourceVersions in the adapter | B-RV, owner decision 2 ([options record](g13-recording-options.md)) |

### 12.5 Recording compatibility

Design only: [g13-recording-options.md](g13-recording-options.md). It recommends Option C (historical replay) as a criterion decision for the owner: it is not adopted, and adopting it needs an ING-004 revision. If the criterion is kept as written, Option B is the fallback. The ING-004 criterion is unchanged.

## <a id="g13-final"></a>13. Final corrections GO (reviewed head `95828db`)

Synthetic only. Each reproduction ran on `72193a6` (a separate worktree) and `95828db` with identical results, then on the corrected head. The earlier corrections are accepted in principle within their Tier 1 synthetic scopes; their tests and baseline evidence are unchanged.

### 13.1 G13-F5: malformed UID in the recording reader (0.1 to 0.3), corrected

Reproduced through the public `k8s_recording.convert` on altered copies of `examples/k8s-recordings/rollout-complete` (0.1) and `snapshot-complete` (0.2), and on a collector list-mode recording (0.3):

| UID | Before | After |
|---|---|---|
| list, object | `TypeError: unhashable type` at `_load_response` (`k8s_recording.py:756`), out of `convert` | `uid_invalid`; acquisition `failed` / `invalid_response` |
| integer, boolean, `false` | loaded, then refused by the item conversion: `uid_invalid`, acquisition `invalid_response` | unchanged result, now refused in `_load_response` with the same code |
| `1` and `True` on two items | `item_duplicate` (set collision) | `uid_invalid` |
| null, missing | loaded; refused at conversion (`uid_invalid`); a second missing or null is `item_duplicate` | unchanged (legacy semantics kept) |
| valid; valid duplicate | converted; `item_duplicate` | unchanged |

No completeness is claimed in any case, because the acquisition fails. Diagnostics are fixed codes; a planted value appears in none of them. Bundle hashing, custody and recording verification are untouched. The characterization test that expected `TypeError` is replaced by `tests/app/test_g13_recording_reader_uid.py` (7 tests; on the baseline: 5 failures and 6 errors) and `tests/collector/test_g13_recording_reader_uid.py` (0.3; 2 errors on the baseline).

### 13.2 G13-F6: the same crash in the watch-recording reader (0.4 to 0.8), recorded

Found while assessing F5 across versions. `k8s_watch_recording` keys `state.seen` (`:884`, list items) and the event key (`:640`, event objects) by UID, and `_object` does not check the UID's type. A list- or object-valued UID raises `TypeError` out of `convert`; integer, boolean, null and missing are counted `unconverted: uid_invalid`. Recordings 0.5 to 0.8 read Pods through the same code. This is **not corrected**: the GO authorized `_load_response` only. It is pinned by `WatchRecordingF6` and needs an owner decision.

### 13.3 G13-GPT-002: BOOKMARK metadata (adapter), confirmed and corrected

Reproduced through `A.acquire`, with a Pod watch and an unrelated Deployment watch in the same job:

| BOOKMARK `metadata` | Before | After |
|---|---|---|
| null, array, string, integer, boolean | `AttributeError` out of `A.acquire` (`_rv`, `continuity.py:171`): the whole job was lost, including the valid Deployment stream. The agent's `step()` catches only `ValueError`, `KeyError` and `TypeError` | Pod stream `invalid_response`; no Pod coverage; no change; Deployment coverage kept |
| missing; object without an RV; RV null, integer, with a space, empty, 129 characters | `invalid_response` | unchanged |
| valid opaque RV (`1005`, `Ab.c_~-9`, `end`, `relist`) | resume (`end` and `relist` only since G13-GPT-001) | unchanged |

`_rv` now returns None for any non-object. A bounded review of the adjacent accesses found no further defect:
- `_accept_object` checks the type of `metadata`;
- page `metadata` is checked by the shared `check_list_page` before it is read;
- `relationships` and `adapter.py` read only projected objects;
- the collector already guarded this (`collector/watch.py`).

Tests: `tests/app/test_g13_bookmark_metadata.py` (4 tests; on the baseline: 14 errors, plus 2 failures that are G13-GPT-001).

### 13.4 PD-7: exponent overflow

Two cases are distinct.

- **Literal non-finite constants** (`NaN`, `Infinity`, `-Infinity`) are refused by the adapter's strict decoder (`_strict_loads`, `parse_constant`): the response or watch line is `invalid_response` (the PD-7 correction).
- **Exponent overflow** is valid JSON number syntax, so the stdlib parser accepts it: `1e400` and `-1e400` become ±inf and `1e-400` becomes `0.0`. These values are handled by projection and field checks, as listed below. The canonical decoder refuses every float. Through `A.acquire` and the host's `decode_result`:
- integer fields drop such values (counted in `fields_dropped`);
- the UID, page RV and continue token refuse them (`invalid_response`);
- a BOOKMARK RV refuses them;
- an ERROR code of ±inf is classified "other", giving `invalid_response`;
- `remainingItemCount` is ignored.

No output contains `Infinity`, the host accepted every result, and no coverage, continuity or change was affected. The remaining difference is recorded, not corrected: an integer-valued float ERROR code (`410.0`, `4.1e2`, `403.0`) is classified as that code, giving a relist or `permission_denied`, where the collector refuses the line. Every outcome is a gap with no change and no continuity claim. Equivalence with the canonical decoder is **not** claimed.

A pre-existing observation, not float-specific: a list item whose own `resourceVersion` is not a string is published without it (the field is dropped and counted). Not changed.

Pinned by `NumberOverflowTests` in `test_g13_pd7_strict_decoding.py`.

### 13.5 Pod-log test harness: root cause and stabilization

**Captured causal sequence.** Before any change, I instrumented the unchanged harness on the test side only: wrapped fake-transport calls and timestamped Mutator steps, over 15 iterations of each test under CPU load. No failure occurred in those 15, but the timelines show the fixed wall-clock margins the tests relied on:

| Test | Precondition the test needs | Margin in the unchanged harness (15 loaded iterations) | Failure when it is missed (runs 4 and 7, §8.6) |
|---|---|---|---|
| `Faults.test_name_reuse_attributes_nothing_to_the_old_pod` | The old Pod's log stream is open before the Pod is deleted | The delete (STEP1) follows the first log open by 0.255 to 0.295 s (the open lands about 35 ms after the spawn; the delete 0.3 s after it) | No stream for the old UID; it is reported `not_collected`, so `name_reused` is absent |
| `Clean.test_proven_log_coverage_is_a_complete_batch_with_a_log_basis` | The pods arrive as ADDED watch events, which carry a creation lower bound | The first Pod list precedes the spawn (STEP0) by 0.192 to 0.200 s | Pod A is listed, so it has no `created_lower_ns`; its lines before the first handshake bound carry no observed time |

Product behaviour was correct in both cases. The scenarios run were simply not the ones the tests describe.

**Harness design.**
- **Before:** `Mutator` applied steps every 0.3 s after a 0.2 s delay, regardless of the collector's progress, and an exception in a step vanished with its thread.
- **After (test-only):**
  - `LogCluster` records observable milestones under its condition variable: `watch_open`, `log_requested` and `log_open` (with the UID the name meant).
  - Bounded `await_*` helpers (2 s) raise `HarnessTimeout` with the recent milestones.
  - A `log_gate` (set by default, bounded at 5 s) can hold log requests.
  - `Mutator` keeps a failing step's error, and `run_session` asserts that the scenario ran.
  - The Clean test spawns only after the Pod watch is served. The name-reuse test deletes the old Pod only after its stream opened bound to it.

No assertion was weakened. No sleep, interval or session timeout changed; nothing was retried or quarantined; no product code was touched.

**New negatives** (gate-driven, deterministic):
1. A log stream that never opens stays `not_collected`, with no lines.
2. A stream requested for pod A but served after its name was reused by pod C attributes nothing to A (`name_reused`, `not_collected`).
3. Lines written before any verified lower bound carry only their `event` time.

### 13.6 Bounded reliability campaign

Run on commit `005ca71` (clean tree), Python 3.13.5, Windows 11 10.0.26300, 14 CPUs. Load: 14 busy-loop processes. Command: `python -I -X faulthandler -m unittest discover -v -s tests/collector -t tests/collector`, with `-p test_pod_log_session.py -k <test>` for the focused runs. Every run with its result, duration and failures is in [g13-reliability-campaign.json](g13-reliability-campaign.json).

| Set | Runs | Passed | Failures or errors | Unmet synchronization (`HarnessTimeout`) | Skipped tests | Duration min / median / max |
|---|---|---|---|---|---|---|
| Focused (the two tests), isolated | 20 | 20 | 0 | 0 | 0 | 6.63 / 7.10 / 8.73 s |
| Focused, under load | 20 | 20 | 0 | 0 | 0 | 6.94 / 7.26 / 8.08 s |
| Full collector suite (219 tests), isolated | 5 | 5 | 0 | 0 | 0 | 232.1 / 233.6 / 238.3 s |
| Full collector suite, under load | 5 | 5 | 0 | 0 | 0 | 230.2 / 233.6 / 237.4 s |

There were zero unexplained failures across 50 runs. This is bounded evidence, not proof of absence. The 12-run investigation in §8.6 remains historical evidence. Of the two earlier failures, run 4 (name reuse) and run 7 (log basis), the causal capture in §13.5 explains the mechanism: the precondition was missed. The two earlier uncaptured observations (the *error* recorded in CA-MS-05 §12 and the `failures=1` of the `760c65b` loaded run) remain **unresolved**: no direct evidence of their cause was captured, and they are not attributed to this mechanism.

### 13.7 Architecture decision and criterion revision

- [CA-DEC-009](../../architecture/adr/CA-DEC-009.md): Option C adopted as the architectural direction. This is the next free identifier; CA-DEC-001 to 008 are unchanged and CA-DEC-006 stays Proposed.
- The [criterion revision](g13-criterion-revision.md): the original kept verbatim, replacement criteria R-A to R-F, and the downstream impact.
- The [compatibility matrix](g13-compatibility-matrix.json), checked by `test_g13_compatibility_matrix.py`. It has 39 entries: 6 equivalent within synthetic-input scopes, 6 intentionally different, 17 unsupported, 3 not comparable and 7 unverified.
- The [replay plan](g13-replay-plan.md), a plan only.

G13 stays open and ING-004 stays Partially implemented.

## <a id="g13-integration-readiness"></a>14. Final integration-readiness GO (reviewed head `fbcda6c`)

Synthetic only. The owner accepted the following within their demonstrated Tier 1 engineering scopes:
- G13-F1 to F5, G13-GPT-001 and GPT-002;
- PD-7 strict decoding and the overflow assessment;
- the shared primitives and their synchronization mechanism;
- the pod-log harness stabilization and the 50-run campaign;
- Option C as the selected direction, CA-DEC-009 as Proposed, and criteria R-A to R-F.

None of this is formal security acceptance. The campaign does not prove that timing failures are permanently absent. The earlier unresolved transient observations stay historical evidence (§8.6).

### 14.1 G13-F6: reproduction on `72193a6` and `fbcda6c`

The results were identical on both commits. They came through the public `k8s_recording.convert`:
- for recording 0.4, on hand-built recordings holding collector-projected objects;
- for 0.5 to 0.8, on quiet fake sessions whose Pod or Deployment streams were replaced by deterministic entries (`tests/collector/_g13_identity.py`).

| Path | Malformed UID | Before |
|---|---|---|
| Initial list item, relist item (`_acquisition` and `_acquisition_v6` duplicate check) | list, object | `TypeError` out of `convert` |
| ADDED, MODIFIED and DELETED events, inside or outside the proof (`_change_observations`) | list, object | `TypeError` out of `convert` |
| Deployment revision tracking (`_convert_object`) | null, missing, integer, boolean, a string outside the rule; `1` then `True` | Two such objects shared one entry. The second was `no_new_revision` (watch) or `already_observed` (relist), a redundant change, instead of `uid_invalid` |
| Completeness classification (0.6 to 0.8) after a relist | null, missing, integer, boolean, `1`/`True` | The relisted object was classified `listed_state` (harmless). The relist segment reported clean coverage (`empty`). The malformed value (`7`, `true`) was written to `classified_items` |
| Pod facts for the log derivation (0.5 to 0.8) | integer, boolean, null, missing | The Pod was dropped silently, so the log acquisition was `empty` (clean) although a pod existed |
| Pod facts | a string outside the rule | Reported verbatim in log `gaps` |
| DELETED event | a string outside the rule; `""` | Deletion evidence under that UID; with `""`, an uncaught `EvidenceError` |

Integer, boolean, null and missing UIDs on non-Deployment list items and events were already `uid_invalid` and withheld; they are unchanged.

### 14.2 Correction and identity-path inventory

`k8s_recording.valid_uid(meta)` returns the UID only when it satisfies the existing item rule (`_metadata`: `[A-Za-z0-9-]{1,128}`); otherwise it returns None. It never hashes or converts the value.

| Path | Validates before | After |
|---|---|---|
| `k8s_recording._load_response` (0.1 to 0.3) | duplicate set | Unchanged since G13-F5: `uid_invalid` |
| `k8s_recording._metadata` and every item conversion (pods, replicasets, deployments, events) | evidence | Unchanged: the same rule, now the named `_UID` |
| `k8s_watch_recording` list loop in `_acquisition` (0.4, 0.5) and `_acquisition_v6` (0.6 to 0.8), initial lists and relists | `state.seen` lookup and insert | No key without a valid identity. The item conversion refuses it (`uid_invalid`, or an earlier field code as before) |
| `_change_observations` (ADDED, MODIFIED, DELETED) | `state.seen`; deletion evidence | No key without a valid identity; DELETED gives `deleted_object_invalid`. A withheld change inside the proof keeps the batch `changes_withheld` |
| `_convert_object`, Deployment revision tracking | `state.revisions` read and write | An object without a valid identity never reads or updates it. `_deployments` refuses it with its usual code |
| `_State.learn_replicaset` | `replicasets` map | Unchanged: `_replicasets` validates the item and owner UIDs before keying; failures are ignored |
| `_acquisition_v6` steps and `completeness.classify` | links between steps; classification; `classified_items` | Steps carry the valid UID or None. A step without one is never linked or classified, so it stays withheld and never appears in `classified_items` |
| `_pod_facts` and `_log_acquisition` | pod map; name history; log basis | A Pod without a valid identity is counted, not keyed. Log coverage is not proven (`not_emitted_because: pod_identity_invalid`, `pod_objects_identity_invalid: n`). The key is added only when n > 0, so other reports are unchanged |
| Pod-log stream entries (`pod_logs.check_entries`) | stream identity | Unchanged: a non-string or overlong UID refuses the recording (`recording_stream_invalid`) |
| ConfigMap projections, 0.8 (`_configmap_object`) | ConfigMap state | Unchanged: a non-string or missing UID in a kept projection refuses the recording (`recording_stream_invalid`). The projection's string-bound rule is not changed |

**Effects.**
- Missing and null UIDs keep their codes (`uid_invalid`, `deleted_object_invalid`).
- Valid objects convert as before.
- Recording verification, bundle hashing and custody are untouched.
- The fix does not make malformed values hashable and does not convert them to strings.

**Tests.**
- `tests/collector/test_g13_watch_recording_uid.py` (14 tests). On `72193a6`: 55 subtest failures and 55 errors. On the head: OK. It covers:
  - list, object, integer, boolean, null, missing, out-of-rule string and valid UIDs;
  - initial lists, relists, ADDED, MODIFIED and DELETED, inside and outside the proof;
  - revision tracking and the `1`/`True` collision;
  - completeness classification on 0.5 to 0.8;
  - pod-log association on 0.5, 0.6 and 0.8;
  - ConfigMap projections on 0.8;
  - an assertion that no planted value reaches any report or evidence.
- The F6 characterization test that expected `TypeError` (`WatchRecordingF6`) now asserts `uid_invalid`.
- Recordings 0.1 to 0.3 stay covered by the G13-F5 tests.

### 14.3 G13-F7: outside the UID family, recorded and not corrected

A watch-recording list item with a valid UID and a **list-valued `resourceVersion`** still raises `TypeError` at the same duplicate check. The resourceVersion is the second half of the key, and the item's own resourceVersion is not checked before it.

This is outside the authorized malformed-UID family, so it is pinned by `SeparateFindingF7` and needs an owner decision. Classification: robustness, synthetic and altered files only. The collector writes string resourceVersions only.

### 14.3a Local verification and focused rerun (commit `20f3efa`)

**Local suites (Windows):**

| Suite | Tests | Skipped |
|---|---|---|
| contracts | 326 | 0 |
| app | 424 | 42 (Linux-only isolation tests) |
| collector | 233 | 0 |
| engine | 154 | 0 |
| api | 60 | 0 |
| eval | 19 | 0 |
| product kit | 204 | 6 |
| D12 lock | 10 | 0 |

**Other checks:**
- `validate_docs` and the compatibility-matrix test pass.
- Supply chain: 8 of 8 PASS, layers included.
- Shared copy identical (blob `adc10696…`).
- All six replay digests are equal to `72193a6`.
- The 147 collector output files are byte-identical (`c42a1aaf…`).
- Preservation checks unchanged (migrations, DeepSeek sources, archived evidence, candidate `7796c08`, CA-DEC-001 to 008).

**Focused rerun.** This GO changed no harness, scheduling or collector code: `collector/`, `contracts/`, the pod-log fakes and `test_pod_log_session.py` are identical to `fbcda6c`. The two previously unstable tests were rerun with the campaign script on `20f3efa` (clean tree), each run in a fresh interpreter:

| Condition | Runs | Passed | Unmet synchronization | Duration min / median / max |
|---|---|---|---|---|
| Isolated | 10 | 10 | 0 | 6.68 / 6.81 / 6.92 s |
| Under load (14 busy loops) | 10 | 10 | 0 | 6.91 / 7.05 / 7.23 s |

The 50-run campaign (§13.6) remains the historical evidence. This rerun is bounded and proves nothing permanent.

### 14.4 Replay and architecture dispositions

- Option C remains the selected direction, CA-DEC-009 remains Proposed, and criteria R-A to R-F are kept.
- The replay subsystem is deferred to a separate, dedicated PR after this PR is integrated. Explicitly outstanding:
  - R-B, the deterministic replay harness;
  - the seven `unverified` matrix entries;
  - R-E, the watch-line framing extraction;
  - executable agreement between replay results and matrix classifications;
  - formal G13 acceptance;
  - ING-004 reclassification.
- The [replay plan](g13-replay-plan.md) is the authoritative starting point.
- Integrating this PR does **not** close G13.

### 14.5 Proposed controlled-integration procedure (prepared, not executed)

This follows the CA-MS-05 integration record ([README §18](README.md#integration)). It needs a separate owner GO.

1. Confirm the proposed integration head matches the reviewed PR head, and that the PR run and the manual dispatch on that head succeeded. Confirm that `main` is still `72193a63e234ca58531b98a130ab9bcb7f96c56b`; if it moved, stop and request review.
2. Mark PR #61 ready for review only at the owner's instruction. Required checks and branch protection stay unchanged.
3. Merge with a normal merge commit, as for PR #60: `gh pr merge 61 --merge --match-head-commit <reviewed head>`. No squash, rebase or bypass; the reviewed commits stay addressable. No tag.
4. After the merge, confirm:
   - the merge's tree equals the reviewed head's tree;
   - its parents are `72193a6` and the reviewed head;
   - the push CI on `main` succeeded (its pull-request-only jobs are skipped by design and are not counted as passed);
   - the six replay digests and the 147-file evidence are unchanged on `main`.
5. Record the integration: commit, parents, tree equality, CI run IDs. ING-004 stays Partially implemented and G13 stays open.
6. Start the follow-up work package (§14.6) only under its own GO.

**Integration scope.** The shared acquisition primitives and their synchronized copy; collector rewiring to the shared rules; G13-F1 to F6, GPT-001 and GPT-002 corrections; PD-7 strict decoding; pod-log harness synchronization; CA-DEC-009 (Proposed); the criterion revision, matrix, replay plan and evidence records.

**Not in scope.** The replay subsystem, Option B, R-E, G13 closure, ING-004 reclassification, real-infrastructure work and CA-MS-06.

### 14.6 Follow-up work package (after integration, separate GO)

1. Option C replay implementation (R-B), following the replay plan.
2. R-E watch-line framing extraction into the shared module.
3. R-A to R-F acceptance review against the revised criteria.
4. G13 closure review: an owner decision on G13 and the ING-004 classification.

G13 remains mandatory before real Kubernetes adapter integration. Separately authorized synthetic AWS or Azure engineering is not blocked by the outstanding replay implementation.

## <a id="g13-integration"></a>15. Controlled integration (2026-12-17)

Recorded after the merge; nothing in §1 to §14 is rewritten. The same facts were posted to the merged PR conversation at integration time.

| Item | Value |
|---|---|
| GO | CA-MS-05 G13 — PR #61 Controlled Integration GO (Tier 1 internal synthetic engineering scope only) |
| Approved baseline (`main`) | `72193a63e234ca58531b98a130ab9bcb7f96c56b` |
| Approved head | `53b815c6ba194c3133fbc07820c6016c0ed53cf2` (22 commits ahead, 0 behind) |
| Merge commit | `464624d7bf7cfd31a1992be9c4c19095d475bce3`, standard merge commit made with `gh pr merge 61 --merge --match-head-commit 53b815c…` on 2026-12-17; no squash, rebase, force-push, bypass or administrative override |
| Parents | First `72193a6…`, second `53b815c…` (both verified) |
| Tree | `667ff30adb90ab615eafed979072f86c16cf1f59`, equal to the approved head's tree |
| Branch and tags | `feat/ca-ms-05-g13-shared-acquisition` kept at `53b815c`; no tag created |

**Pre-merge checks.** All passed: PR #61 open, draft, targeting `main`; head and `main` equal to the approved references; tree equal to the recorded tree; PR run 49746109420 and manual dispatch 49746099430 on the exact head, the dispatch with 10/10 jobs and 0 skipped steps; the ruleset's required checks (`offline-checks`, `db-integration`) green; no review findings; working tree clean.

**Post-merge CI.** Push run 49974501708 on `464624d`: success.

| Job | Result |
|---|---|
| `offline-checks` | Success, 0 skipped steps: contracts 326, app 424 (7 skipped tests), collector 233, engine 154, api 60, eval 19, product kit 204, unit 96 (1 skipped test), supply chain 81, browser 54, held-out 37 |
| `db-integration` | Success, PostgreSQL 263 |
| `advisory-evidence` | Success |
| `collector-kind`, `collector-watch-kind`, `collector-logs-kind`, `collector-configmap-kind`, `k8s-adapter-kind`, `incident-eval-smoke`, `product-kit-isolated` | Skipped by design on push (these run on pull requests and dispatches). **Not counted as executed or passed.** For the same tree they ran in dispatch 49746099430 |

**Preservation, re-executed on the integrated `main`.**

| Check | Result |
|---|---|
| Six replay digests | Equal to §8.4: clock-unknown `f9934a8b…`, config-cause `c95ad803…`, configmap-conflict `c9277c48…`, configmap-unavailable `080a1cd3…`, no-symptom `58e15e48…`, symptom-before-change `98229e03…` |
| 147 deterministic collector output files | Byte-identical (listing sha256 `c42a1aaf…`) |
| `examples/` (historical recordings) | Identical to `72193a6` |
| Migrations 0012 to 0014 | Hashes unchanged; no new migration |
| DeepSeek sources; archived evidence (3 runs) | `OK` |
| Candidate `ca/pr-50-7796c08` | `7796c08…`; manifest `d0a29195…` |
| D12 independent-mode lock | 10/10 tests OK |
| Shared-module copy | Identical (blob `adc10696…`) |
| `validate_docs`; supply-chain check | Exit 0 |
| CA-DEC-001 to 008 | Byte-identical to `72193a6`; CA-DEC-006 and CA-DEC-009 Proposed |
| Feature catalog | 160 entries; ING-004 Partially implemented |

Relying on tree identity rather than separate re-execution: T1 to T7, S1 to S2, and the CA-MS-04, CA-MS-05, G11 and G12 obligation text. PR #14 is open and unchanged.

**Integrated scope.** As listed in §14.5 and accepted by the owner: shared acquisition primitives with the canonical-source and byte-identical-copy mechanism and its sync utility; collector and adapter rewiring; G13-F1 to F6, GPT-001 and GPT-002; PD-7 strict-decoding improvements with the recorded numerical differences (not equivalent to the canonical decoder); pod-log harness stabilization; the 50-run campaign and focused reruns (they do not prove permanent absence of timing failures); CA-DEC-009 (Proposed) with Option C as the selected direction; criteria R-A to R-F; the compatibility matrix and replay plan. These are engineering dispositions only: not a formal independent security review, architecture acceptance, risk acceptance, G13 closure or production authorization.

**G13-F7.** Open, pre-existing malformed-input defect: an unhashable item `resourceVersion` can raise `TypeError` during historical recording conversion. Its characterization test pins the defect and is not evidence of correction. Not a blocker for the integrated Tier 1 scope. Mandatory in the dedicated G13 replay follow-up, before acceptance of the replay capability or authorization of externally supplied recording ingestion; the fix must validate `resourceVersion` before identity-keyed hashing, state mutation, duplicate detection and completeness classification.

**Outstanding, tracked.**
1. G13-F7.
2. Option C deterministic historical replay implementation (R-B).
3. Seven unverified compatibility-matrix entries.
4. Executable agreement between replay evidence and matrix classifications; the validator must distinguish synthetic parity evidence from replay of projected historical artifacts.
5. Shared watch-line framing extraction (R-E).
6. R-A to R-F acceptance review.
7. Formal CA-DEC-009 acceptance.
8. G13 closure review.
9. ING-004 classification review.

**Remaining gates.** Formal security acceptance is outstanding; Tier 2 and Tier 3 are not authorized; no production readiness. Real Kubernetes adapter integration stays blocked by G13 and the receiving gates in [CA-MS-05 §17](README.md#closeout); all CA-MS-04 and CA-MS-05 obligations, including G11 and G12, are unchanged. No High or Critical risk is accepted. Separately authorized synthetic AWS or Azure engineering is not blocked by the outstanding replay obligations.
