# Protocol 0.3: focused threat assessment

**Status: PROPOSED, NOT REVIEWED.** This is a design-time assessment by the engineering author. It is not an independent security review, accepts no residual risk, and grants no security or privacy acceptance. Ratings are before controls and use the product risk scale (L, M, H). Every H item needs its control implemented and verified, then an independent security review, before 0.3 handles any real provider data; none is accepted here.

## <a id="boundaries"></a>1. Trust boundaries

| Boundary | Change in 0.3 |
|---|---|
| Adapter child process to host validator | Unchanged mechanism; more fields to validate (events, time sources, actors, effects) |
| **Principal channel** | **New.** Personal identifiers cross from the isolated adapter to the host for digesting |
| Host validator to persistence | New entities; principal values must not cross this boundary |
| Platform key service to host validator | **New.** The host requests tenant-keyed MACs; keys never leave the key service in a later design (KMS, PSEC-007) |
| Persistence to engine and UI | Effects, intervals and actor references become inputs to reasoning and display |

## <a id="threats"></a>2. Threats

| ID | Threat | Rating | Proposed controls | Validation requirements | Receiving gate |
|---|---|---|---|---|---|
| P3-T01 | Malicious or faulty adapter output asserts changes, coverage or edges the evidence does not support | H | Exact field sets; closed vocabularies; trusted profile tables for event, change semantics and coverage; host recomputes intervals and identities | Negative conformance vectors for every closed set; profile-table tests | WP1, WP2 |
| P3-T02 | Forged actor attribution (adapter claims a principal not in the record, or marks `inferred`) | H | `inferred` refused; actor only through channel schemes declared in the manifest; consistency check between outer and embedded records (AWS-GPT-002 pattern); host cannot verify the provider record itself, so attribution stays "provider-recorded as projected by a pinned adapter" | Vectors for undeclared scheme, `inferred`, mismatch; documented limitation | WP3; security review |
| P3-T03 | Fabricated or manipulated timestamps | M | Source inputs only; host derives intervals; skew check flags occurrence after observation; observation bracket bounded by the job window in the host clock | Time vectors including future times, leap seconds, invalid dates, precision tricks | WP1 |
| P3-T04 | Cross-tenant identity substitution (another tenant's resource, account or principal) | H | Scope from the binding only; `event_scope_mismatch`; PEI and references include the tenant; per-tenant keys | Cross-tenant vectors; persistence RLS tests | WP1, WP7 |
| P3-T05 | Event identity collisions (crafted IDs colliding across scopes or schemes) | M | PEI includes tenant, scope and scheme; SHA-256 over canonical bytes; scheme patterns | Vectors with equal IDs in different scopes and schemes | WP1 |
| P3-T06 | Duplicate and conflicting events used to override evidence | M | Order-independent ledger; conflicts quarantined, none authoritative | Property tests over delivery permutations | WP1, WP7 |
| P3-T07 | Unsupported continuity or completeness claims | H | `event_continuity` and `complete` changes only through profile admission; `query_window` never complete; digest validation never proves completeness | Coverage vectors per source | WP2, WP8 |
| P3-T08 | Lifecycle overstatement (request treated as completed transition) | H | `effect` required; profile `change_semantics` table; only transitioned, observed or inferred effects update state | Vectors per AWS operation; engine tests that `requested` never closes a lifecycle | WP2, WP4, CA-MS-09 |
| P3-T09 | Sensitive-data leakage (principals, IPs, user agents, tokens, request bodies) | H | Channel with allowlisted schemes; `native` allowlists; canary-secret tests; fixed-text errors; no raw principal in logs, traces, diagnostics, audit, crash reports; crash dumps off | Canary tests on every output path; log scanners; error-text tests | WP3; privacy review |
| P3-T10 | Malformed identifiers and Unicode (lone surrogates, non-finite numbers, confusables) | M | Canonical profile rejects surrogates and floats; ASCII-only channel and IDs; bounded patterns | Malformed-input vectors (extends AWS-GPT-004; F-UNICODE assessment for other decoders) | WP1 |
| P3-T11 | Oversized evidence exhausting resources | M | Existing output byte limit; per-result caps on events, changes, principals; per-field length limits | Limit vectors at and above each cap | WP1 |
| P3-T12 | Untrusted text and prompt injection through provider strings (operation names, resource names, native text) | M | Provider strings are data only; bounded patterns for API names; no free text projected by default; any later AI use passes the existing AI controls | Rendering tests treat strings as data | WP2; AI review when relevant |
| P3-T13 | Replay manipulation (altered stored evidence or pins changes outcomes) | M | Custody digest per stored result; pinned protocol, profile and projection versions; append-only storage | Replay determinism tests; tamper tests | WP7, WP9 |
| P3-T14 | Key rotation and correlation leakage (references linkable across tenants or versions; key compromise reveals identities by guessing) | H | Per-tenant keys; key version in the reference; no cross-tenant joins; keys in a KMS (later); rotation policy decided by the owner (D-5); dictionary risk stated: anyone with the key and a candidate identifier can confirm a match | Key-handling review; tests that references differ across tenants and versions | WP3; cryptography and privacy review |

## <a id="residual"></a>3. Residual risk position

No residual risk is accepted. The H items (T01, T02, T04, T07, T08, T09, T14) are blocking for any implementation that processes real provider data. T02 has an irreducible part: the host cannot verify that the provider record itself was not altered before projection; that limitation must be stated on every actor display ("provider-recorded, as projected").
