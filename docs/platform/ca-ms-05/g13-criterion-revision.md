# CA-MS-05 G13: ING-004 and G13 acceptance-criterion revision (Option C)

| Item | Value |
|---|---|
| Decision | [CA-DEC-009](../../architecture/adr/CA-DEC-009.md): historical recording compatibility through replay (Option C). Proposed; architectural direction approved by the owner on 2026-12-15 |
| Authority | CA-MS-05 G13 Final Corrections, Test Reliability and Architecture Decision GO, §3 and §4 |
| Status | **Revision recorded, not implemented.** ING-004 stays **Partially implemented**; G13 stays **open** until the replacement implementation and its evidence are separately accepted. This record does not authorize real Kubernetes integration and is not a security acceptance |

## 1. Original criteria (verbatim, retained)

These are kept unchanged in their historical records: [TRACEABILITY](../../product/TRACEABILITY.md) ING-004, [CA-MS-05 §13 and §16](README.md#gpt-005).

- **ING-004** (TRACEABILITY, acceptance criterion): "Existing kind jobs and recordings 0.1 to 0.8 unchanged and green through the adapter"
- **G13** (CA-MS-05 §13, gate): "ING-004 recordings 0.1 to 0.8 produced through the adapter, and one shared acquisition implementation"
- **CA5-GPT-005 verification required** (CA-MS-05 §16): "Parity suite extended to watch and event application; byte-identical recordings 0.1 to 0.8 from the adapter mode on the existing kind jobs; all six replay digests unchanged; collector tests unchanged and green"

## 2. Why the original criterion was set

ING-004 refactors the Kubernetes collector into the first adapter (CA-PRQ-ACQ-001, CA-PRQ-PRN-007). The criterion was meant to make sure the refactoring lost nothing: everything the collector proved through its kind jobs and recordings should still be proven once acquisition moved to the adapter. When it was written, the adapter was expected to inherit the collector's capabilities, so "through the adapter" was the natural way to express "no regression".

## 3. What is infeasible or incompatible

The evidence is in the [G13 record §7](g13-shared-acquisition.md#g13-recordings) and the [options record](g13-recording-options.md).

| Part of the original | Why it cannot be met as written |
|---|---|
| 0.1 and 0.2 "through the adapter" | Synthetic formats with no live producer: no client can truthfully declare a coverage window or an API-server snapshot instant (B-LIVE) |
| 0.3 to 0.8 "produced through the adapter" | Needs collector-projected objects (B-PROJ), an Events type (B-EVENTS), the forbidden `log` and `configmaps` segments (B-LOG, B-CM), consistent-read probes and protocol facts (B-PROBE), decimal resourceVersion ordering (B-RV) and collector outcome policy (B-POLICY). Each widens a security boundary, changes the protocol or reverses a CA-MS-05 design decision |
| "Byte-identical recordings from the adapter mode" | Watch-based recordings (0.4 to 0.8) depend on timing and are not byte-comparable even between two collector runs |
| "One shared acquisition implementation" | Met for the extracted primitives only. Loops, framing and event application differ partly for transport, projection and policy reasons (§6, R-E) |

## 4. Security implications of Options A and B

- **A** (profile in the default adapter): would put pod-log, ConfigMap and Events reads, a second projection and a second resourceVersion semantics into the default, provider-facing adapter. A runtime profile is a weaker boundary than separate code. **Rejected.**
- **B** (separate recording adapter): confines that exposure to an optional component, but still adds read capabilities, a new isolation profile, a recording output channel and a host-side verifier. **Retained only as a possible future, separately authorized capability; not implemented.**

## 5. Why Option C

C is the only option with no new permission, request segment, data class, protocol change or isolation change. It is the only one that can cover 0.1 and 0.2 honestly. It keeps the collector and the historical recordings untouched, and it turns an unattainable obligation into measurable ones (§6).

## 6. Replacement criteria (ING-004-R and G13-R)

### R-A Historical artifact preservation (mandatory)

1. Every archived recording, 0.1 to 0.8, stays unchanged. The checked-in examples under `examples/` must be byte-identical to `72193a6`. Recordings 0.3 to 0.8 are produced by the collector in the existing kind jobs and must stay green there.
2. Each stays consumable and independently verifiable through its supported historical path:
   - `app/k8s_recording.convert` for 0.1 to 0.3;
   - `app/k8s_watch_recording` with `verify_bundle` for 0.4 to 0.8;
   - bundle hash and custody checks.
3. All six historical investigation replay digests stay identical.
4. No legacy recording producer or verification path is retired.

### R-B Adapter replay compatibility

1. A deterministic replay harness feeds recorded content into the adapter's acquisition path (decode, shape checks, continuity, event application and projection), wherever that content can legitimately exercise it, and compares the result with stated expected outcomes.
2. Every input is labelled with its provenance:

   | Provenance | Meaning |
   |---|---|
   | `original_api_response` | An unmodified API response. Archived recordings never contain these |
   | `projected_historical_object` | An already-projected object from a historical recording |
   | `derived_test_input` | A synthetic fixture built for the test |
   | `adapter_generated_evidence` | Evidence the adapter itself produced |
   | `historical_verification_outside_adapter` | Verification done by the historical paths, without the adapter |

3. Reconstructed inputs are never presented as original API responses.
4. Expected outcomes are fixed in advance and versioned. Differences are classified per R-C, never normalized away.

### R-C Explicit coverage and non-equivalence

1. A machine-verifiable matrix covers every recording version, 0.1 to 0.8, and every applicable evidence capability: [g13-compatibility-matrix.json](g13-compatibility-matrix.json), checked by `tests/app/test_g13_compatibility_matrix.py`.
2. Each entry is classified as one of: equivalent within a stated deterministic scope; intentionally different; unsupported by the adapter; not comparable; unverified; failed.
3. A skipped, unsupported, not comparable or unverified capability never counts as equivalent or verified. `adapter_verified` is true only for evidenced, scoped equivalence.
4. Replaying previously projected historical objects is never claimed to prove live acquisition equivalence.

### R-D Historical collector preservation

The collector stays available for its supported recording capabilities: list mode 0.3; watch 0.4; pod logs 0.5; completeness and incident window 0.6; without Events 0.7; declared ConfigMaps 0.8. Retiring it needs a separate architecture and compatibility decision.

### R-E Shared acquisition implementation

The shared primitives and the physical-copy mechanism are retained. The remaining duplication is assessed item by item below. Every retained duplication must have an architectural justification and a named regression protection. Identical extracted primitives alone do not make the implementation fully shared.

| Duplicated logic | Disposition | Justification | Regression protection |
|---|---|---|---|
| Watch-line framing *decision*: line bound, a final line without a newline, a line over the bound | **Must be eliminated**: extract a pure, policy-free framing rule into `contracts/k8s_acquisition.py` (and the adapter copy) as part of the replay implementation | Identical on both sides and policy-free. The replay harness must frame recorded lines exactly as the adapter does | `test_g13_watch_stream_parity` (truncated last line, line over the bound) plus new primitive tests |
| Watch-line *reading loop* | May remain | Transport-specific: the collector's HTTP client stream versus the adapter's transport abstraction with fixture and agent transports | `test_g13_watch_stream_parity`, collector watch suites, adapter suites |
| Paginated list loop: page counting, restarts, timing stamps | May remain | Divergences 1 to 3 (RV change, page bound, repeated token) are intentional. The collector stamps recording timing facts; the adapter honours Retry-After (divergence 4) | `test_ca_ms05_acquisition_parity` (10 tests, unchanged); characterization (27 list cases) |
| Event application (collector, adapter, and the app-layer recording converter) | May remain | Different semantics by design: decimal ordering versus opaque resourceVersions (PD-6, B-RV). The converter re-derives recorded facts offline; it does not acquire | `DesignDifferenceTests`; replay digests; `verify_bundle`; G13-GPT-001 and GPT-002 tests |
| Projection | May remain | Different allowlists by design: recording schemas versus eleven adapter types (B-PROJ) | adapter projection tests; collector projection tests; matrix entries `projected_objects` |
| JSON decoding | May remain | The isolated adapter cannot import the canonical decoder. `_strict_loads` closes the material gaps (PD-7) | `test_g13_pd7_strict_decoding` |
| resourceVersion syntax | May remain | PD-2: the collector's printable rule (decimal in watch mode) versus the adapter's opaque allowlist | characterization rows `collection_rv_*` |

### R-F Security and receiving gates

1. All existing security obligations stay in force: CA-MS-04 obligations, the isolation and request boundaries, RBAC and S-03.
2. All receiving gates stay in force: G1, G3 to G13, and the G11 and G12 durable-operation obligations.
3. The revision does not authorize real Kubernetes integration.
4. ING-004 stays Partially implemented and G13 stays open until the R-A to R-E implementation and evidence are separately accepted.

## 7. What is kept, replaced and out of scope

| Kept, mandatory | Explicitly replaced | Out of scope of the revised criterion |
|---|---|---|
| Historical recordings unchanged; six replay digests; collector recording capabilities; existing kind jobs green; parity tests; the four divergences; PD-1 to PD-6 at their receiving gates | "recordings 0.1 to 0.8 produced through the adapter" and "byte-identical recordings from the adapter mode" are replaced by R-B and R-C | Live reproduction of legacy formats; Option B; real clusters (G1, G3); production readiness; retiring the collector |

## 8. Downstream impact and traceability

| Item | Impact |
|---|---|
| ING-004 (CA-PRQ-ACQ-001, CA-PRQ-PRN-007) | The criterion text is revised by reference to this record; the original is retained. Classification unchanged: Partially implemented |
| ING-005, ING-006, URM-003 (depend on ING-004) | Their own criteria are unchanged. They still depend on ING-004 as Partially implemented; no dependency is satisfied by this revision |
| G13 | Gate text revised to "R-A to R-F evidence accepted" for closure; stays open |
| Real Kubernetes adapter integration | Still blocked by G13, and by G1, G3 and G4 |
| CA-REL-1 | No release claim changes |
| CA-MS-06 and later | Not started; not affected |
| Feature catalog | ING-004 row note updated; 160 rows; no classification change |

## 9. Next step

The replay implementation is planned separately in [g13-replay-plan.md](g13-replay-plan.md). It needs its own authorization.
