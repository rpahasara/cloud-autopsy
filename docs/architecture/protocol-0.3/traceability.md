# Protocol 0.3: requirements-to-design traceability and contract reuse

**Status: PROPOSED DESIGN.** Maps each requirement and review consideration to the design section that addresses it. "Addressed" means designed, not implemented or verified; no feature classification changes.

## <a id="requirements"></a>1. Product requirements and features

| Requirement or feature | Need | Design response | Section |
|---|---|---|---|
| CA-PRQ-PRN-001 | Assertions cite existing evidence | Changes cite events and observations; citations persisted | [spec §4](specification.md#changes), [persistence](persistence.md#entities) |
| CA-PRQ-PRN-004 | Missing, conflicting or out-of-order evidence is explicit | Explicit actor availability; conflicted PEIs; unordered overlaps; typed refusals | [spec §6, §7, §10](specification.md#dedup) |
| CA-PRQ-PRN-005 | Results pin versions; replay reproduces | Protocol, profile, projection and key-version pins; key-free replay | [spec §9](specification.md#provenance) |
| CA-PRQ-PRN-007 | Historical profiles and migrations byte-identical | 0.1, 0.2 and all contract profiles untouched; new algorithm labels only | [spec §12](specification.md#compat) |
| CA-PRQ-ACQ-001 | Operation allowlists; refuse out-of-scope observations | Event sources declared per operation; scope from binding | [spec §2, §5.3](specification.md#identity) |
| CA-PRQ-ACQ-003 | Minimize sensitive fields in the adapter | Principal channel; never-projected field list | [spec §7.4](specification.md#actors), [mapping](provider-mapping.md#aws) |
| CA-PRQ-ACQ-004 | Failures give typed gaps for exactly the affected scope | Per-capability gaps | [P-2](p2-coverage.md#host-rules) |
| CA-PRQ-ACQ-007 | Scheduled scans and event-driven updates | Events and state observations reconciled by effect | [spec §8](specification.md#lifecycle) |
| CA-PRQ-ACQ-008 | MVP categories at C1 to C3 | Temporal and attribution parts of C2, interval parts of C3 | [P-2 §1](p2-coverage.md#problem) |
| CA-PRQ-URM-001 | Canonical identity from bindings | Reused `car:` identity; PEI and RCI built on it | [spec §5](specification.md#identity) |
| CA-PRQ-URM-002 | Re-creation distinguished or ambiguous | Per-incarnation IDs; Azure ambiguity recorded | [spec §5.5](specification.md#identity) |
| CA-PRQ-URM-003 | As-of reconstruction with uncertain boundaries | Intervals with stated precision; validity ranges | [persistence §4](persistence.md#lifecycle) |
| CA-PRQ-URM-004 | Relationship basis recorded | 0.2 edge bases kept; validity not claimed beyond the bracket | [P-2 §4](p2-coverage.md#host-rules) |
| CA-PRQ-MON-002 | Coverage complete, partial, stale or unknown per scope | Capability outcomes | [P-2 §3](p2-coverage.md#outcomes) |
| CA-PRQ-MON-003 | Change alerts over change records, deduplicated | RCI deduplication; effect-aware state | [spec §10](specification.md#dedup) |
| CA-PRQ-INV-007 | Cross-provider chains need ordering proof | Cross-domain comparisons unordered without declared offsets | [spec §6.2](specification.md#time) |
| CA-FEAT-ING-008 | AWS changes with intervals and actors | CloudTrail mapping; intervals; actor references | [mapping §2](provider-mapping.md#aws) |
| CA-FEAT-ING-010 | Azure changes with actors | Activity Log mapping, `eventDataId` identity | [mapping §3](provider-mapping.md#azure) |
| CA-FEAT-ING-012 | GCP changes with actors | Audit Logs mapping | [mapping §6](provider-mapping.md#gcp) |
| CA-FEAT-URM-003 | Snapshots and change records | Conceptual entities | [persistence](persistence.md#entities) |
| CA-FEAT-URM-005 | Historical reconstruction | Validity ranges, unordered boundaries | [persistence §4](persistence.md#lifecycle) |
| CA-FEAT-URM-006 | Cross-provider identity links | Not designed here; `sharedEventID` noted as a possible within-tenant link | [mapping §2](provider-mapping.md#aws) |
| CA-FEAT-INV-002 | AWS and Azure change mechanisms (CA-MS-09) | Engine inputs: `(change, effect)`, intervals, conflicts, actor references; `requested` never closes a lifecycle | [spec §8](specification.md#lifecycle) |

## <a id="considerations"></a>2. Owner's mandatory design-review considerations

| # | Consideration (PR #63 integration GO) | Design response |
|---|---|---|
| 1 | Separate provider event identity from resource-level change identity | PEI and RCI; uniqueness on RCI; no constraint on provider ID alone ([spec §5.2](specification.md#identity)) |
| 2 | resourceVersion not a global event ID or causal order | Object state version only, per type ([spec §5.4](specification.md#identity)) |
| 3 | Provider-specific identity schemes and explicit unavailable identities | `id_scheme` per source; `status: unavailable` ([mapping §7](provider-mapping.md#summary)) |
| 4 | Digest-chain validation is not completeness | Never `changes` `complete` ([P-2 rule 5](p2-coverage.md#host-rules)) |
| 5 | Precision, boundaries, clock uncertainty, observation provenance | Reuse of `ca-time-interval/0.2-provisional` ([spec §6](specification.md#time)) |
| 6 | Requests versus completed transitions versus observed state | `effect` vocabulary ([spec §8.1](specification.md#lifecycle)) |
| 7 | Tenant-scoped, domain-separated, versioned references; pseudonymous personal data | `ca-principal-ref/0.1` ([spec §7.2](specification.md#actors)) |
| 8 | Principal channel limits, formats, handling, no raw identifiers anywhere | Channel rules ([spec §7.4](specification.md#actors)); T09 ([threats](threat-assessment.md#threats)) |
| 9 | Deduplication and conflicts independent of acquisition order | Order-independent rules ([spec §10](specification.md#dedup)) |
| 10 | Coordinate persistence with CA-MS-08 | [persistence](persistence.md#principles) |
| 11 | Capability-specific coverage without weakening 0.2 | [P-2](p2-coverage.md#compat) |
| 12 | Host enforcement of semantic change kinds (the `admits_change` limitation) | `change_semantics` profile table ([spec §8.3](specification.md#lifecycle)) |

## <a id="reuse"></a>3. Existing contracts: reuse or versioned evolution

| Contract or component | Decision | Reason |
|---|---|---|
| `ca-jcs-profile/0.1-provisional` (canonical JSON, digests) | Reuse unchanged | Integers-only and strict decoding already fit; times are carried as raw strings |
| `ca-time-interval/0.2-provisional` (timestamps, precision, clock domains, ordering) | Reuse unchanged | Its source inputs, outward widening, fail-closed continuity and no-tie-breaker rules are exactly what 0.3 needs |
| Clock-domain declarations | Additive registry entries for provider domains | The contract supports unknown-offset domains; provider continuity is an owner decision (D-3) |
| `ca-evidence/0.1-provisional` identity and ledger semantics | Reuse the pattern; new algorithm labels for PEI and RCI | Its identity excludes delivery metadata and its ledger is order-independent; its identity fields are Kubernetes-specific (`cluster_id`, `namespace`), so a provider-neutral label is needed rather than reinterpreting the old one |
| `ca-resource-identity/0.1` (`car:`) and the registry | Reuse unchanged | Resource identities and allowlists already come from trusted bindings |
| `ca-adapter-protocol/0.1` and `/0.2` | Keep unchanged | Exact-version compatibility; historical replay |
| 0.2 `ProviderProfile` and its three restriction methods | Keep unchanged; new 0.3 profile class | Avoids changing accepted 0.2 validation |
| `k8s-1.37-decimal` resourceVersion comparison | Reuse only for watch continuity | Never for event identity or chronology |
| Source registry (`ca-source-registry/0.1-provisional`) | Not reused for cloud sources | Its source kinds and fields are Kubernetes and observability specific; provider sources are declared in the manifest and trusted profile instead |
| Credential broker (synthetic) | Unaffected | 0.3 changes evidence, not credentials |

No parallel abstraction is introduced for canonical JSON, timestamps, resource identity or field allowlisting.
