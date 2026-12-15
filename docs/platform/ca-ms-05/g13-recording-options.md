# CA-MS-05 G13: recording compatibility through the adapter, design options (design only)

| Item | Value |
|---|---|
| GO | CA-MS-05 G13 Focused Corrections and Architecture Review GO, section 6 (design only) |
| Scope | The eight blockers of [G13 §7](g13-shared-acquisition.md#g13-recordings): B-PROJ, B-EVENTS, B-LOG, B-CM, B-PROBE, B-RV, B-POLICY, B-LIVE |
| Status | Proposal for the owner. **Nothing here is implemented or adopted.** The request allowlist, forbidden segments, adapter types, RBAC, isolation, projections and protocol versions are unchanged; Events, pod logs, ConfigMaps, probes and raw export stay disabled in the adapter |
| ING-004 | Criterion unchanged; row stays **Partially implemented**. G13 stays **open** |
| Owner disposition (2026-12-15) | **Option C adopted** as the architectural direction ([CA-DEC-009](../../architecture/adr/CA-DEC-009.md)); Option A rejected; Option B retained only as a possible future, separately authorized capability, not implemented. Revised criteria: [g13-criterion-revision.md](g13-criterion-revision.md). This record is kept as written |

## 1. What is being decided

ING-004 asks for "existing kind jobs and recordings 0.1 to 0.8 unchanged and green **through the adapter**". G13 states it as recordings "**produced** through the adapter". Today the collector is the only live producer, and the adapter produces `ca-adapter-protocol/0.2` results, not recordings.

The recording versions fall into two groups that no option can merge:

| Group | Versions | Producer today | What "through the adapter" could mean |
|---|---|---|---|
| Synthetic historical formats | 0.1, 0.2 | `synthetic/k8s_recordings.py` only. A coverage window (0.1) or an API-server snapshot instant (0.2) is a claim no live client can make truthfully (B-LIVE) | Only replay of the checked-in files. **No option can produce them live**, and none should claim to |
| Live capabilities | 0.3 to 0.8 | collector list mode (0.3), watch with consistent-read probes (0.4), pod logs (0.5), completeness and incident window (0.6), without Events (0.7), declared projection ConfigMaps (0.8) | Live production by an adapter, or replay of recorded responses through the adapter's logic |

## 2. Options

### Option A: a restricted recording profile inside the existing adapter

A job-level profile (for example `mode: "recording"`) under which the same adapter adds Events, logs, declared ConfigMaps, probes, decimal resourceVersion comparison and the collector projection, and writes recording files.

**Can the core adapter stay unchanged?** No. Every blocker except B-LIVE needs a change in the adapter's own code or allowlists. The adapter has one request allowlist (`requests.py`, with `log` and `configmaps` in `FORBIDDEN_SEGMENTS`), one type table (`specs.SPECS`), one projection per type and one protocol (0.2). A profile can switch behaviour, but the code, permissions and the isolation read set are shared by every job. A forbidden segment that is "forbidden except in a profile" is no longer a fixed boundary, and the guarantee that the core adapter cannot request logs or ConfigMaps would come from runtime configuration, not code.

### Option B: a separate specialized recording adapter

A second adapter (for example `k8s-recording`) with its own manifest, request allowlist, projection, RBAC and isolation profile, used only to produce recordings. The core adapter stays byte-for-byte unchanged. It would reuse the shared primitives through the same copy mechanism, with a third, test-enforced copy.

**Can the core adapter stay unchanged?** Yes. The new exposure is confined to a separately reviewable component that a deployment can omit.

### Option C: historical replay compatibility, without live legacy reproduction

Do not produce recordings live through any adapter. Instead, feed the recorded API responses and watch lines of the checked-in recordings through the adapter's own acquisition path (decoding, shape checks, continuity, event application, projection) using the existing fixture transport. Then compare the adapter's typed outcome with the recording's declared facts, where they are comparable, and record every difference. The collector stays the only live recording producer.

**Does it need an ING-004 revision?** Yes. C does not produce any recording through the adapter, so it cannot meet the criterion as written. It would need the owner to restate the criterion, for example as "consumable and re-verifiable through the adapter". This record does **not** adopt that revision, and C must not be described as meeting ING-004 or G13 unless the owner revises them.

C also cannot reproduce what a recording holds but the adapter never sees:
- **Projection.** Recordings store collector-projected objects (B-PROJ), so replaying them feeds already-reduced objects into a different projection.
- **Data the adapter does not acquire.** Events, logs and ConfigMaps would be reported as not replayed.
- **Probes.** Probe facts have no adapter equivalent.

## 3. Blockers by option

| Blocker | A: profile in core adapter | B: separate recording adapter | C: historical replay |
|---|---|---|---|
| B-PROJ (projection allowlists differ; none of the 20 compared projections identical) | Core adapter gains a second, collector-equivalent projection: a security-relevant allowlist change in the core component | New adapter carries the collector's sanitizing projection; core projection unchanged | Not removed: replay passes collector-projected objects through the adapter projection; differences are reported, not hidden |
| B-EVENTS (no Events type) | New type in the core adapter, with C1 to C3 evidence and RBAC | New type in the recording adapter only | Events streams reported as not replayed |
| B-LOG (`log` segment forbidden) | Forbidden segment opened in the core adapter (profile-gated) | Opened only in the recording adapter; still a pod-log read permission. **Not recommended** without per-container, bounded, declared targets | Logs not replayed; no access change |
| B-CM (`configmaps` forbidden) | As B-LOG, for ConfigMaps | Limited to declared names, as the collector's 0.8 does; still a new read permission. **Broad ConfigMap access is not proposed** | ConfigMaps not replayed; no access change |
| B-PROBE (consistent-read probes; protocol 0.2 has no probe facts) | Probe mechanism plus new protocol fields: a protocol version change | Writes recordings directly, so no 0.2 change; but recording output leaves an adapter outside the 0.2 validation path, which needs its own host-side verifier | Probe facts are read from the recording and checked with `k8s_watch_recording.verify_bundle`; nothing new is acquired |
| B-RV (decimal RV ordering vs opaque RVs) | Two RV semantics in one component, which reverses the CA-MS-05 opaque-RV decision for the core adapter's code path | Decimal ordering confined to the recording adapter; core stays opaque | Replay uses the adapter's opaque semantics; the recording's declared `k8s-1.37-decimal` comparison is reported as a difference |
| B-POLICY (divergences 1 and 2 give different outcomes) | Collector policy in the core adapter removes its fail-closed behaviour under the profile | Collector policy in the recording adapter only | Outcomes compared and each divergence recorded; no policy changes |
| B-LIVE (0.1 and 0.2 have no live producer) | Not removable | Not removable | Covered only as replay of the checked-in files; no live claim |

## 4. Evaluation

| Criterion | A | B | C |
|---|---|---|---|
| Complexity | High: two behaviours in one component, with every branch on the profile | High: a new adapter, manifest, RBAC, isolation profile, host verifier and kind job | Low to medium: test-side harness over existing fixtures and recordings; no product code change expected |
| Evidence fidelity | Live and new, but a recording made by the profile is a **new** artifact and not proof that the historical recordings are unchanged | As A | Exact for the recorded inputs and the adapter's logic; says nothing about live acquisition beyond what the existing kind jobs show |
| Backward compatibility | Recording formats unchanged only if the profile matches the collector byte for byte; watch output is timing-dependent, so byte equality cannot be shown | As A | Historical recordings are untouched and read-only |
| Security exposure | **Highest**: the core adapter gains log, ConfigMap and Events capability | Medium: confined to an optional component; still new read capabilities | **Lowest**: no new request, permission or segment |
| Data classification | Logs and ConfigMap data in the core adapter's output path; a new classification review for the core adapter | The same data, but in a separate component with its own classification | No new data classes; recordings are already classified synthetic fixtures |
| Permissions / RBAC | Core role widened (pods/log, configmaps, events) for every deployment | New role only where the recording adapter is deployed | Unchanged |
| Sensitive-data risk | Log lines and ConfigMap values can carry secrets; the risk would sit in the default adapter | Same risk, contained to an opt-in component | None added |
| Isolation | Landlock read set unchanged, but network and request scope widened for the core process | New isolation profile to design and review; core unchanged | Unchanged |
| Protocol | 0.2 change for probes, or a second output channel | No 0.2 change; a recording output channel and a host verifier | Unchanged |
| Operational cost | One component, but every operator carries the wider surface | Two components to ship, configure and patch | Test-time cost only |
| Testing | Every existing adapter suite re-run with and without the profile; new kind coverage | New suites and a new kind job; the core suites unchanged | A replay suite over 0.1 to 0.8 plus the existing collector and adapter suites |
| Cross-provider extensibility | Poor: recording semantics leak into a provider-neutral adapter contract | Moderate: a per-provider recording adapter pattern | Good: the replay pattern applies to any provider with recorded fixtures |
| ING-004 / G13 impact | Could meet the wording "produced through the adapter" for 0.3 to 0.8 only, at the cost of the boundaries above; 0.1 and 0.2 stay unmet | As A, for "an adapter" rather than "the adapter" (the owner decides whether a second adapter counts) | Does not meet the criterion as written; **needs an owner revision of ING-004 and G13**; not adopted here |

## 5. Recommendation

**Preferred: Option C, presented to the owner as a criterion decision.** It is the only option that adds no permission, request segment, data class, protocol change or isolation change. It is the only one that can say anything about 0.1 and 0.2, whose content is synthetic by nature. It leaves the historical recordings and the collector untouched.

Its cost is that it does not satisfy ING-004 or G13 as written. Adopting it requires the owner to revise the criterion first. Until then ING-004 stays Partially implemented and G13 stays open.

If the owner keeps the criterion as written, **Option B** is the only path that keeps the core adapter unchanged. It should be scoped by its own GO and security review. It should not include pod-log or ConfigMap reads beyond declared, bounded targets, and neither the core adapter nor this record should be used to justify broad log or ConfigMap access.

**Option A is not recommended.** It moves log, ConfigMap and Events capability, a second projection and a second resourceVersion semantics into the default, provider-facing adapter, and a runtime profile is a weaker boundary than separate code.

No option can truthfully reproduce 0.1 or 0.2 from a live cluster, and none can show byte equality for watch-based recordings (0.4 to 0.8), which depend on timing. Any later record must keep those two statements.

## 6. Owner decisions requested

1. Keep the ING-004 / G13 criterion as written, or revise it, for example toward C. Not revised here.
2. If kept: whether a separate recording adapter (B) counts as "the adapter", and whether to open a GO for it with its own security review.
3. If revised: whether a C replay suite should be added under a later GO (design only here; nothing implemented).
