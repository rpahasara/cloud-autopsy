# CA-P2-007c decision D8: scoped ConfigMap-change acquisition for R2

**Status: ACCEPTED, SCOPED AND NARROWED** by the product owner on 2026-12-07 (Phase 2 closeout). It is recorded as D8 in [protocol §11.1](ca-p2-007c-protocol.md#d8). The acceptance narrows D8.1 to dedicated numeric-limit projection ConfigMaps and adds the refinements in [Acceptance](#acceptance). D1–D7 stand unchanged. CA-DEC-006 remains **Proposed**, and security specialist acceptance remains pending. The technical basis is the [R2 proposal, revision 3](ca-p2-007c-r2-proposal.md).

Nothing is implemented. R2 implementation is authorized under this scope only **after PR #52 is integrated**, in a separate draft PR with a separate implementation GO. Its exact scope is in the [changed-component plan](ca-p2-007c-r2-implementation-plan.md).

> **Status addendum (2026-12-09, [CA-MS-00 record reconciliation](../../platform/ca-ms-00/README.md)).** "Nothing is implemented" was accurate on 2026-12-07. The preconditions were then met in order: PR #52 was integrated on 2026-12-07 (`c134522`), and the R2 implementation under this D8 scope (with D13 and D14) was built in the separate PR #53 and integrated on 2026-12-08 (`72dac11`) ([integration record](../integration.md#retrospective-50-53)). D8 itself, its narrowing and its refinements are unchanged. Security specialist acceptance (S2) remains pending.

## Context
At candidate `7796c08` no live collection can produce `configmap_change` evidence, so a sealed R2 family cannot be attributed correctly and T7 cannot pass (kit page, conflict 1). The product owner approved the R2 development direction in principle and did not authorize implementation or a change to the ConfigMap boundary.

## Proposed decision

**D8.1 Permitted ConfigMap access (exact boundary).** A future candidate's collector may:
- `get`, `list` and `watch` `configmaps` **only** in the incident namespace, **only** for **dedicated numeric-limit projection ConfigMaps** declared in advance and listed in a namespace-scoped Role's `resourceNames`. General application ConfigMaps are outside the approved scope;
- issue `list` and `watch` **only** with a `metadata.name` field selector naming one declared ConfigMap.

Nothing else: no other namespace, no cluster scope, no other verbs, no mutation, no `secrets` (existing Secret restrictions unchanged). The evaluation's S1 allowlist gains exactly these requests; anything else stays a tool-policy or mutation event. Protocol §6's "no reads of … ConfigMaps" is amended only to this extent, and only for evaluations of a requalified candidate.

**D8.2 Privacy and data minimization.**
- The owner accepts, explicitly, that an authorized read exposes the **whole ConfigMap** to collector memory; there is no field-level authorization. The preferred mitigation is a dedicated projection ConfigMap that contains only declared numeric limits (R2 proposal, item 5).
- Persisted: only declared numeric fields (canonical integers, at most six digits) and identity metadata (namespace, name, UID, `resourceVersion`, observation time).
- Discarded before anything is written: undeclared key names, annotations, labels, `binaryData`, raw responses.
- No sensitive value in logs, exceptions, audit bodies (Metadata level only), temporary files or database records.
- `managedFields.manager` is never treated as an authenticated actor.
- Watch gaps, re-creation, invalid values and incomplete history produce uncertainty, never a change. Missed observations are never inferred from arithmetic gaps between `resourceVersion` values. Attribution requires actual consumption: a matching change and an observed reload. Ambiguous consumption is uncertainty.

**D8.3 Recording and contract profiles.** A new recording profile (for example `ca-k8s-recording/0.8-provisional`) with a ConfigMap declaration whose digest is in the recording header; `k8s.configmaps` becomes a declared optional query; `configmap_change` fields unchanged with `actor` unset; a new gap-reason set. Recordings without the profile, and all earlier profiles, remain valid and replay identically. A new migration only if registries require it; 0001–0009 untouched.

**D8.4 Candidate requalification.**
- The change is made in a **separate PR**, after acceptance of D8, and produces a **new candidate commit**.
- The new candidate needs: a new candidate manifest and verifier pass; the R2 proposal's test plan B1–B16 passing on disposable kind clusters; a security review of the new collector path (S2) with specialist acceptance before any evaluation uses it; a reviewed workload catalog entry that reads, reloads and logs the declared limit.
- Any evaluation of the new candidate needs a new seal. Nothing is re-scored.

**D8.5 Preservation of `7796c08`.** Candidate `7796c08` stays frozen and pinned (D5) for anything sealed against it. Its manifest, evidence, tags and history are not changed. Results for different candidates are never merged.

**D8.6 Thresholds and blockers unchanged.** T1–T7 and S1–S2 are unchanged in definition and value. T7 is not lowered; no threshold is waived for R2.

**D8.7 Independent evaluation prerequisites.** No independent evaluation, of any candidate, until:
- D1 is fulfilled (all roles appointed by the product owner, with declarations made by the appointees themselves; the kit never generates one);
- custody prerequisites are met: authenticated anchors and owner-approved appointments (findings F6 and F7; [custody design](ca-p2-007c-custody-design.md)), offline image provisioning by the custodian, and the author information package;
- the evaluation host meets the kit's candidate-identity requirements (F2) and specialist acceptance is granted.

## Not decided by D8
Appointments; whether R2 stays in the composition for `7796c08` (keep it and accept that T7 cannot pass for that candidate, or replace R2, which would be a protocol change); any change to CA-DEC-006.

## <a id="acceptance"></a>Acceptance
Accepted by the product owner on 2026-12-07, on submission of the Phase 2 closeout instruction, subject to these mandatory refinements:
- The initial R2 implementation may read only explicitly declared, dedicated numeric-limit projection ConfigMaps. General application ConfigMaps stay outside the approved collection scope.
- Namespace-scoped RBAC, explicit `resourceNames` and matching `metadata.name` selectors are mandatory.
- Secret access stays prohibited.
- The application must actually consume the projected configuration.
- Full-object exposure to collector memory stays a documented residual risk.
- Undeclared fields are discarded before persistence.
- Missed observations are not inferred from arithmetic gaps between resource versions.
- Continuity failures, object re-creation and ambiguous configuration consumption are treated as uncertainty.
- **Secret-reference test corrected.** RBAC must deny Secret retrieval. Kubernetes authorization does not reject arbitrary strings in a ConfigMap.
- All approved negative and adversarial tests B1–B16 are preserved, with corrected assertions.

It is recorded as D8 in the protocol's decision table. Implementation starts only in a separate draft PR, after PR #52 is integrated and a separate implementation GO is given.
