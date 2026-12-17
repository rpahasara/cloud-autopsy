# Protocol 0.3: staged implementation plan (not authorized)

**Status: PLANNING ONLY.** No work package below is authorized. Each needs its own owner GO, keeps 0.1 and 0.2 unchanged, adds no migration unless its GO says so, and stops on the stated conditions.

| WP | Scope | Depends on | Acceptance criteria | Expected changed modules | Stop conditions |
|---|---|---|---|---|---|
| WP1 | Versioned 0.3 contract decoder and conformance vectors (events, changes, effects, time source inputs, refusals; P-2 if approved) | Owner dispositions D-1, D-3, D-8, D-10; this design reviewed | All vectors in the design pass; 0.1 and 0.2 vectors and digests unchanged; full regression green | New `core/protocol_v3.py`; new vector files under `core/vectors`; new tests | Any change needed to an existing contract module or vector |
| WP2 | Trusted host validation: 0.3 profile interface, `change_semantics` tables, coverage admission | WP1 | Every lifecycle and coverage vector refused or accepted as specified; Kubernetes 0.2 behaviour unchanged | New profile interface; AWS 0.3 profile table | A needed widening of any 0.2 rule |
| WP3 | Actor references and privacy controls: principal channel, canonicalization, keyed references with a test key, no-leak tests | WP1, privacy and security reviews of §7, D-4 to D-7 | Channel vectors pass; canary tests show no raw principal on any output path | Host validator; key-service interface (test implementation only) | Any need for a production key or real principals |
| WP4 | AWS synthetic adapter on 0.3 (fixtures only) | WP1, WP2 (WP3 for actors) | Stage 1 behaviour preserved under 0.3 semantics; `TerminateInstances` `requested`; fixtures regenerate identically | `aws_adapter` package, fixtures tool | Any network, SDK or credential need |
| WP5 | Kubernetes compatibility assessment | WP1 | Written decision whether the adapter stays on 0.2 (D-14); no code unless separately authorized | Documentation | — |
| WP6 | Azure adapter receiving requirements | This design; CA-MS-07 GO | Activity Log mapping confirmed against documentation and synthetic fixtures; re-creation ambiguity design | Documentation | — |
| WP7 | CA-MS-08 persistence | CA-MS-08 GO and receiving review | Physical schema reviewed; idempotent ingestion; conflict tests; RLS tests; purge and replay tests | Migrations under that GO only | Any change to migrations 0001 to 0014 |
| WP8 | Per-capability coverage integration | WP2, D-8 | Coverage vectors; dashboard semantics unchanged until reviewed | Host validator, persistence views | — |
| WP9 | Full regression and controlled integration | WP1 to WP4 as authorized | Existing suites, 147 outputs, six digests, D12, fresh CI and full dispatch | — | Any preservation failure |
| WP10 | Sandbox (V3) and independent verification | Sandbox activation GO; specialist reviews | V3 evidence per source; independent review of the principal channel | — | — |

## <a id="first"></a>Recommended first increment

**Approved (D-13, 2026-12-17)** with the boundaries in [reconciliation §9](reconciliation.md#increment): WP1, bounded WP2 trusted validation, P-2 coverage validation and non-present actor states only. Inferred changes are refused in this increment; WP3 (principals), WP4 (AWS adapter migration), persistence and runtime activation are not authorized.

**WP1 with WP2's lifecycle table, actors limited to non-present availability.** That is: the 0.3 decoder and host validator for events, changes, effects, time source inputs, deduplication within a result and refusals, plus the AWS `change_semantics` table, with conformance vectors. Actor records would accept only `unavailable`, `withheld` and `unknown`, and the principal channel would be required to be empty until WP3 and its privacy review.

Why this is the smallest useful step:
- it removes the lifecycle overstatement risk (`TerminateInstances` becomes `requested`, enforced by the host) and the semantic change-kind limitation recorded at the PR #63 integration;
- it gives AWS and Azure engineering one provider-neutral evidence shape before either expands;
- it processes no personal data, so it does not wait for the privacy review;
- it needs no persistence, migration, SDK, network or real cloud access.
