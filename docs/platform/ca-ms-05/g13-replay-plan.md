# CA-MS-05 G13: Option C replay verification, implementation plan (proposal)

| Item | Value |
|---|---|
| Decision | [CA-DEC-009](../../architecture/adr/CA-DEC-009.md); criteria R-A to R-F in [g13-criterion-revision.md](g13-criterion-revision.md) |
| Status | **Plan only. Not authorized for implementation.** The final corrections GO authorizes the decision and the criteria, not the replay subsystem. Implementing this plan needs a separate owner GO |

## 1. Inputs and their provenance

| Input | Versions | Provenance (R-B) | Use |
|---|---|---|---|
| `examples/k8s-recordings/{rollout-complete, degraded, events-only}` | 0.1 | `projected_historical_object` (synthetic, `synthetic/k8s_recordings.py`) | R-A verification through `k8s_recording.convert`. R-B feeds their list bodies to the adapter's decode, shape and projection path, labelled projected, never as API responses |
| `examples/k8s-recordings/{snapshot-complete, snapshot-skewed}` | 0.2 | `projected_historical_object` (synthetic) | As above. Snapshot instants are `unsupported` (B-LIVE) |
| Collector list-mode recordings on the 11 deterministic `FakeApi` scenarios (147 files, listing digest `c42a1aaf…`) | 0.3 | `projected_historical_object`, produced from a `derived_test_input` | R-A byte check. R-B replays the recorded lists into the adapter and compares outcomes with the divergence rules |
| Collector watch recordings built by `tests/collector/test_watch_recording.write` and the session fakes | 0.4 to 0.8 | `projected_historical_object`, produced from a `derived_test_input` | R-B replays recorded watch entries into the adapter's event application; probes, logs, Events and ConfigMaps are `unsupported` |
| Adapter fixtures (`worker/adapters/k8s_adapter/fixtures.py`, `tools/k8s_fixtures.py`) | n/a | `derived_test_input` | The only API-response-shaped inputs. They are synthetic, so they are labelled derived, never original |
| `examples/bundles/*` (six cases) | n/a | `historical_verification_outside_adapter` | R-A: six replay digests |

## 2. Coverage matrix

[g13-compatibility-matrix.json](g13-compatibility-matrix.json) is the single source. The replay suite updates an entry from `unverified` only when the comparison runs:
- to `equivalent`, with a scope and evidence;
- to `intentionally_different`, with the rule that explains it;
- or to `failed`.

`tests/app/test_g13_compatibility_matrix.py` enforces the rules. A new rule will make the build fail when the matrix claims `equivalent` for a comparison the replay suite reports as different.

**Evidence kinds (owner disposition, 2026-12-16).** The future matrix validator must keep two kinds of evidence apart:
- **Existing synthetic parity evidence.** Today's six `equivalent` entries. Both sides receive the same synthetic `derived_test_input`; nothing archived is replayed.
- **Actual replay of projected historical artifacts.** Entries backed by the replay suite running archived `projected_historical_object` inputs through the adapter path.

Each `equivalent` entry must name its evidence kind. Synthetic parity evidence must never be counted as replay evidence, or move an `unverified` replay entry. This requirement belongs to the follow-up replay PR; it is not implemented under the integration-readiness GO.

## 3. Expected results and comparison

- **Expected results.** For every input, a versioned expected-outcome file holds the canonical JSON of:
  - status;
  - gaps (type and reason);
  - coverage types;
  - resource identities (type, namespace, name, uid, resourceVersion);
  - changes (kind, basis, uid, resourceVersion);
  - counted diagnostics.

  Expected files are written from review, not copied from output; any change to them needs review.
- **Comparison.** Deterministic: the fixture transport with `FakeClock`, then canonical serialization, then byte equality of the outcome documents and a digest per input. A difference is classified, never normalized.
- **Unsupported evidence.** Events, pod logs, ConfigMaps, probe-verified coverage, completeness and incident window, collector-projected fields, snapshot instants and coverage windows are reported as `unsupported` with their blocker and counted in a summary. They never count as passed.

## 4. Tests required

1. `tests/app/test_g13_replay_*`:
   - one test per input group;
   - the expected-outcome comparison;
   - matrix agreement;
   - a negative test showing that an unsupported capability cannot be marked verified;
   - a negative test showing that a reconstructed input labelled `original_api_response` is refused.
2. A test that the R-E framing primitive is shared: the byte-identity test already covers the copy, plus new primitive tests.
3. The existing suites stay unchanged:
   - collector, adapter, parity (10), watch-stream parity, characterization;
   - the six replay digests;
   - the 147-file byte check;
   - the four collector kind jobs and `k8s-adapter-kind`.

## 5. Existing code to reuse

- **Adapter path:** `A.acquire` with `FixtureTransport` and `FakeClock`, `A.encode`, and `protocol_v2.decode_result` (host acceptance).
- **Historical paths:** `k8s_recording.convert`, `k8s_watch_recording` and `verify_bundle`.
- **Harnesses:**
  - the characterization harness (`test_g13_acquisition_characterization`);
  - the watch-stream parity harness;
  - `tools/sync_shared_acquisition.py` for the shared-module copy;
  - `test_watch_recording.write` for 0.4 recordings.

## 6. Remaining architecture work, outside the replay suite

- R-E: extract the watch-line framing rule into the shared module.
- G13-F6 (malformed UIDs in the watch-recording reader) is corrected under the integration-readiness GO ([G13 record §14](g13-shared-acquisition.md#g13-integration-readiness)).
- G13-F7: a list-valued item resourceVersion in a watch-recording list item still crashes duplicate detection. It is recorded and pinned, not corrected; it needs an owner decision.
- PD-1 to PD-6 at their receiving gates.
- Option B: only if a product requirement justifies it.

## 7. Checkpoints

1. **Plan approval.** Owner GO for implementation.
2. **Harness and matrix agreement.** Draft PR with the replay suite. Matrix entries move off `unverified` with evidence. Full CI and manual dispatch.
3. **R-E framing extraction.** Parity unchanged.
4. **Acceptance review.** R-A to R-F evidence against the revised criterion. The owner decides G13 closure and the ING-004 classification.
5. **Controlled integration.** A separate owner GO.
