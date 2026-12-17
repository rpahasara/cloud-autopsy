# P-2: per-capability coverage (separately reviewable section)

**Status: PROPOSED DESIGN, SEPARATELY APPROVABLE.** P-2 can be accepted or rejected without affecting the rest of the 0.3 specification. It changes no 0.2 coverage semantics and no catalog classification.

## <a id="problem"></a>1. Problem

In 0.2, coverage and gaps are per stream (type and sub-scope). One gap excludes coverage of the whole stream, except the `continuity_gap` with `full_scan` pairing. So:

- an inventory scan that succeeded and a health read that failed cannot both be stated: the stream loses its inventory coverage;
- a change-history query that returned valid events cannot be distinguished from one that proved completeness;
- relationship edges derived from a complete inventory say nothing about validity over a time interval.

The current AWS synthetic slice demonstrates **parts** of C1 to C3 for the EC2 instance (inventory, health, relationships and observed CloudTrail changes against fixtures). It does not satisfy the C2 and C3 temporal and attribution requirements: no actors, no occurrence intervals, no completeness of change history, and no relationship validity intervals.

## <a id="model"></a>2. Coverage units

A coverage unit is `(type, sub_scope, capability)`:

| Capability | Meaning | Required operations (declared per type in the manifest `capabilities`) |
|---|---|---|
| `inventory` | Which resources exist, with their attributes, at the observation bracket | The type's list operation(s) |
| `health` | Provider status signals for the listed resources | The type's health operation(s), for example `ec2:DescribeInstanceStatus` |
| `changes` | Provider change events for the stream over the job's time window | The source's event operation |
| `relationships` | Edges derived by the trusted profile from accepted objects at the observation bracket | The operations producing the objects the edges are derived from |

## <a id="outcomes"></a>3. Outcomes

Each coverage item is `{type, sub_scope, capability, outcome, basis}`. Each gap gains `capability` (null means every capability of the stream, which is today's meaning).

| Outcome | Meaning | Allowed bases |
|---|---|---|
| `complete` | Every required operation succeeded for the whole unit and the basis proves completeness | `full_scan`; `event_continuity` for `changes` only when the profile admits it |
| `partial` | Valid evidence, completeness not proven; at least one gap or a basis that cannot prove completeness | `full_scan` with gaps, `query_window` |
| `sampled` | Deliberately incomplete | `sampled` |
| `unknown` | The adapter could not determine the outcome | `none` |
| `unsupported` | The adapter or provider has no means to acquire this capability for this type | `none` |

`query_window` is new: events returned for a bounded provider-time window, with no proof that every relevant event is present (CloudTrail `LookupEvents`, Azure Activity Log). It can never yield `complete`.

## <a id="host-rules"></a>4. Host-side verification rules

1. Every `(type, capability)` in the job's `requested_capabilities` must be declared by the manifest; a coverage item for an unrequested unit refuses the result.
2. `inventory` `complete` needs the 0.2 `full_scan` conditions for the stream.
3. `health` `complete` needs `inventory` `complete` for the same unit and a health observation (or an explicit provider "unknown" status) for **every** accepted resource of the unit. The host can count this itself.
4. `health` may be `partial` or `unknown` while `inventory` is `complete`: an inventory scan may succeed while health acquisition fails.
5. `changes` `complete` needs `event_continuity` admitted by the trusted profile for that source; otherwise at most `partial` with `query_window`. A CloudTrail digest-chain validation, if a trail source is added later, can support log-file integrity but **never** `changes` `complete` on its own.
6. `relationships` `complete` needs `inventory` `complete` for the source type and all edges derived by the profile; it states completeness at the observation bracket only, never validity over an interval.
7. `admits_coverage(type, capability, outcome, basis, mode)` on the 0.3 profile may narrow, never widen, these rules.
8. Result `status: complete` needs `complete` for every requested unit and no gaps; `partial` needs at least one gap or non-complete unit; `failed` as in 0.2.
9. Inferred changes keep the 0.2 precondition, restated per capability: `inventory` `complete` with `full_scan` and a `continuity_gap` gap on `changes` for the same stream.

## <a id="profiles"></a>5. Interaction with provider profiles

- AWS (Stage 1 scope): `inventory` and `relationships` may be `complete` by `full_scan`; `health` `complete` only with every instance's status read; `changes` at most `partial` by `query_window`. `event_continuity` never.
- Kubernetes: `changes` may be `complete` by `event_continuity` only through the existing watch-continuity proof; `health` is `unsupported` until a health signal is designed for each type.
- Azure and GCP: as AWS until a continuity proof exists.

## <a id="compat"></a>6. Backward compatibility

- 0.2 coverage and gaps are unchanged and still validated by the 0.2 validator.
- In 0.3 with P-2 approved, `capability` is a required field on coverage items (no optional meaning to misread); gaps use `capability: null` for the whole stream.
- If P-2 is not approved, 0.3 keeps the 0.2 coverage and gap shapes exactly.
- Persisted 0.2 coverage maps to the four capabilities of its stream only where 0.2 semantics imply them (`full_scan` implies `inventory` complete; nothing else). It is never upgraded.

## <a id="recommendation"></a>7. Recommendation

Include P-2 in 0.3 as a required, separately approved section, and implement it in the same increment as the host validator, because both rewrite the coverage checks in one place. If approval of P-2 is delayed, 0.3 ships without it and P-2 becomes 0.4; the conservative 0.2 behaviour stays meanwhile. No catalog classification changes under this design.
