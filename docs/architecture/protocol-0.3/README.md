# `ca-adapter-protocol/0.3` architecture design package

**Status: PROPOSED DESIGN FOR REVIEW. NOT IMPLEMENTED. [CA-DEC-010](../adr/CA-DEC-010.md) STAYS PROPOSED.** Prepared under the owner's "CA-MS-06 — Documentation Integration and Protocol 0.3 Architecture Design GO" (2026-12-17) on `main` `1b05385` (PR #64 integrated). This package is documentation only. It changes no executable contract, vector, test, migration, workflow, adapter or classification, and it grants no architecture, security or privacy acceptance.

**Update 2027-01-02 (PR #78 integration, AWS Stage 3B-2):** The lifecycle hardening of protocol 0.5 is integrated on `main` at `ebdc29a` ([integration record](aws-stage3b2-s3-implementation.md#integration78)). The owner approved option C in principle as the future recovery design and set six requirements that must be met before a real credential issuer is connected; nothing of it is implemented ([disposition](protocol-0.5-lifecycle-hardening.md#disposition)). The synthetic S3 bucket inventory, adapter `aws-s3` under protocol 0.5, is in a separate draft pull request: not integrated, not activated ([record](aws-stage3b2-s3-implementation.md)).

**Update 2027-01-01, earlier (PR #77 integration, lifecycle hardening):** Protocol 0.5 with its invocation ledger is integrated on `main` at `c6ce559`, synthetic only and not activated ([integration record](protocol-0.5-lifecycle-hardening.md#integration77)). A separate draft pull request adds explicit abandonment, closes interruption windows and bounds what is stored ([record](protocol-0.5-lifecycle-hardening.md)). A lost answer of the credential issuer stops the ledger; recovery would need a wider issuer contract and is [proposed to the owner](protocol-0.5-lifecycle-hardening.md#proposal), not implemented.

**Update 2027-01-01, earlier (PR #76 integration, Stage 3B-1):** The Stage 3B design is integrated on `main` at `bd21978` ([integration record](protocol-0.5-implementation.md#integration76)). Its first increment, the provider-neutral `ca-adapter-protocol/0.5` with registry contract 0.3 and a host-owned invocation ledger, is in a separate draft pull request: synthetic only, not integrated, not activated ([record](protocol-0.5-implementation.md)). No existing module under `src/` is edited. The S3 adapter (3B-2) is not authorized.

**Update 2027-01-01, earlier (PR #74 integration, AWS Stage 3B design):** The exact trusted configuration at 0.3 is integrated on `main` at `8182da0` ([integration record](aws-stage3b-s3-design.md#integration74), which also keeps the failed manual CI run 53109662176 as a failure). The synthetic S3 design is ready for review ([design](aws-stage3b-s3-design.md)). Protocol 0.4 cannot express the owner's S3 identity and generation decisions. The owner approved a separate protocol 0.5 with registry contract 0.3 in principle, and required a host-owned association between each invocation and its captured result ([design, §5](aws-stage3b-s3-design.md#association)). Implementation needs its own GO. Nothing is implemented.

**Update 2027-01-01, earlier (PR #73 integration, 0.3 trusted configuration):** AWS Stage 3A (EBS) is integrated on `main` at `c483cd9`, synthetic only and not activated ([integration record](trusted-configuration-hardening.md#integration73)). The same weakness that EBS-1 corrected at 0.4 is corrected at 0.3 in a separate draft pull request: each trusted 0.3 profile accepts only its exact adapter ID, adapter version, manifest and registry. No wire format or pinned output changes. It is not integrated ([record](trusted-configuration-hardening.md)).

**Update 2027-01-01, earlier (Stage 3A boundary hardening):** Three boundary findings on the EBS draft were reproduced and corrected: exact trusted configuration at the 0.4 host, Availability Zone consistency across resources, and contested attachments ([record](aws-stage3a-ebs-implementation.md#hardening)). Earlier outputs are unchanged. The existing EC2 instance listings cover visible instances only; correcting that before live use is mandatory and is a separate increment, not authorized yet ([plan](aws-managed-instance-coverage-proposal.md)). The draft is still not integrated and not activated.

**Update 2026-12-31 (PR #72 integration, AWS Stage 3A):** The 0.3 partition correction is integrated on `main` at `240f3a2` ([integration record](partition-boundary-hardening.md#integration72), [owner decisions](partition-boundary-hardening.md#decisions72)). Stage 3 is split into 3A (EBS), 3B (S3) and 3C (Lambda). Only 3A is authorized: a synthetic EBS volume inventory under protocol 0.4 is in a separate draft pull request, not integrated and not activated ([record](aws-stage3a-ebs-implementation.md)).

**Update 2026-12-31, earlier (B-1 integration, 0.3 partition boundary):** B-1 is integrated on `main` at `67522ee` ([integration record](partition-boundary-hardening.md#integration71)). The inherited 0.3 partition weakness is corrected in a separate draft pull request: a trusted profile bound to another partition is refused. No wire format or pinned output changes. It is not integrated and not activated ([record](partition-boundary-hardening.md)).

**Update 2026-12-21 (B-1 boundary hardening):** Three 0.4 boundary defects were reproduced and corrected in the draft pull request: an absent reference list read as an observed empty list (F-1), a profile partition not compared with the binding (F-2), and duplicate edges compared by optional names rather than resolved identity (F-3). 0.1 to 0.3 outputs are unchanged. The 0.3 partition residual is recorded for an owner decision ([record](relationship-identity-implementation.md#hardening)). Nothing is integrated or activated.

**Update 2026-12-19 (Stage 2 integration, B-1):** AWS Stage 2 is integrated on `main` at `03926c7` ([integration record](relationship-identity-implementation.md#integration70)). B-1 is implemented as the restricted `ca-adapter-protocol/0.4` relationship-identity increment in a draft pull request. It is not integrated and not activated ([record](relationship-identity-implementation.md)).

**Update 2026-12-18 (WP4-A, Stage 2):** WP4-A is integrated on `main` at `2f2c59d` ([integration record](aws-stage2-implementation.md#wp4a)). The AWS Stage 2 synthetic implementation is in a draft pull request and is not integrated ([record](aws-stage2-implementation.md)). On 2026-12-19, B-2 was corrected by an additive host check, and the B-1 and Stage 3 proposals were added.

**Update 2026-12-18:** the first implementation increment (`restricted-1`) is integrated on `main` at `2289cce`, synthetic only and not activated ([integration record](integration-record.md), [increment record](increment-1.md)). The design documents above are unchanged by it, and no acceptance is recorded.

## <a id="contents"></a>Contents

| Document | Covers |
|---|---|
| [wp4a-implementation.md](wp4a-implementation.md) | WP4-A implementation record: the AWS synthetic adapter's in-process 0.3 output, version selection, coverage, 0.2 byte identity, limitations |
| [aws-stage2-implementation.md](aws-stage2-implementation.md) | AWS Stage 2 synthetic implementation record (integrated at `03926c7`; [integration record](relationship-identity-implementation.md#integration70)), including the WP4-A integration record, provider sources, assumptions and the architectural blockers B-1 and B-2 |
| [relationship-identity-implementation.md](relationship-identity-implementation.md) | B-1 implementation record: `ca-adapter-protocol/0.4` canonical (CAR) relationship targets, scope and tenant isolation, dangling references, the two restored AWS relationships, vectors, global-identity disposition and Stage 3 reconciliation (integrated at `67522ee`); includes the PR #70 integration record |
| [partition-boundary-hardening.md](partition-boundary-hardening.md) | Security correction of the inherited 0.3 partition boundary: affected paths, reproduction, correction, tests, limitations (integrated at `240f3a2`); includes the PR #71 and PR #72 integration records and the owner decisions on 0.2 binding consistency and the collector test |
| [aws-stage3a-ebs-implementation.md](aws-stage3a-ebs-implementation.md) | AWS Stage 3A synthetic implementation record: EBS volumes, ownership evidence, attachments, deferred change mappings, provider sources and assumptions (integrated at `c483cd9`; [integration record](trusted-configuration-hardening.md#integration73)) |
| [trusted-configuration-hardening.md](trusted-configuration-hardening.md) | Exact trusted configuration at the 0.3 boundary for WP4-A and AWS Stage 2: reproduction, correction, tests, limitations (integrated at `8182da0`; [integration record](aws-stage3b-s3-design.md#integration74)); includes the PR #73 integration record |
| [aws-stage3b-s3-design.md](aws-stage3b-s3-design.md) | AWS Stage 3B design: S3 general purpose bucket inventory, protocol 0.4 assessment, identity and generation, ownership, completeness, privacy, exact configuration, required tests, blockers and owner decisions (integrated at `bd21978`; decisions approved; increment 3B-1 integrated at `c6ce559`, increment 3B-2 in a draft pull request); includes the PR #74 integration record |
| [protocol-0.5-implementation.md](protocol-0.5-implementation.md) | Stage 3B-1 implementation record: protocol 0.5, registry contract 0.3, the invocation ledger, tests, mutation checks, review findings, limitations (integrated at `c6ce559`); includes the PR #76 integration record |
| [protocol-0.5-lifecycle-hardening.md](protocol-0.5-lifecycle-hardening.md) | Lifecycle hardening of the invocation ledger: abandonment, interruptions, credential references, profile text, the recovery proposal and the owner's disposition on it (integrated at `ebdc29a`); includes the PR #77 integration record |
| [aws-stage3b2-s3-implementation.md](aws-stage3b2-s3-implementation.md) | AWS Stage 3B-2 synthetic implementation record: S3 bucket inventory, security boundaries, tests, mutation checks, review findings, limitations (draft, not integrated); includes the PR #78 integration record |
| [relationship-identity-proposal.md](relationship-identity-proposal.md) | B-1: relationship target identity, comparing provider-specific validation, canonical resource references and a separately versioned contract; proposed, not implemented |
| [aws-managed-instance-coverage-proposal.md](aws-managed-instance-coverage-proposal.md) | Limitation of the existing EC2 instance listings (hidden AWS-managed instances) and the plan for a separate versioned correction (not authorized, not started) |
| [aws-stage3-proposal.md](aws-stage3-proposal.md) | AWS Stage 3 receiving plan, split into 3A (EBS, integrated, synthetic only), 3B (S3, design and 3B-1 integrated, 3B-2 in a draft pull request) and 3C (Lambda, not authorized) |
| [aws-stage2-proposal.md](aws-stage2-proposal.md) | AWS Stage 2 receiving plan (Auto Scaling groups, ELBv2 load balancers and target groups, RDS DB instances); implemented synthetically under the Stage 2 GO, see the implementation record |
| [integration-record.md](integration-record.md) | Controlled integration of the first increment: merge references, CI, preservation, follow-ups, remaining reviews, WP4-A receiving requirements |
| [wp4a-proposal.md](wp4a-proposal.md) | Proposed WP4-A: AWS synthetic fixtures emit 0.3 (not started) |
| [increment-1.md](increment-1.md) | First implementation increment (`restricted-1`): files, reused contracts, AWS profile, vector matrix, determinism, boundaries |
| [reconciliation.md](reconciliation.md) | **Owner dispositions D-1 to D-14 and resolutions of P3-GPT-001 to 006 (governs where it differs)** |
| [specification.md](specification.md) | The proposed 0.3 contract: envelope, events, resource-level changes, identity model, temporal evidence, actors and the principal channel, lifecycle and host validation, provenance and replay, deduplication, backward compatibility |
| [provider-mapping.md](provider-mapping.md) | AWS CloudTrail, Azure Activity Log, Kubernetes watch, Kubernetes audit (gated) and GCP Audit Logs: documented provider behaviour with sources, and proposed behaviour |
| [p2-coverage.md](p2-coverage.md) | P-2 per-capability coverage, separately approvable |
| [persistence.md](persistence.md) | Conceptual persistence design for CA-MS-08 coordination, with an entity-relationship diagram |
| [threat-assessment.md](threat-assessment.md) | Focused threat assessment and trust boundaries |
| [conformance-vectors.md](conformance-vectors.md) | 40 illustrative positive, negative and ambiguous vectors |
| [traceability.md](traceability.md) | Requirements-to-design matrix and contract reuse decisions |
| [implementation-plan.md](implementation-plan.md) | Ten bounded work packages and the recommended first increment |

## <a id="corrections"></a>Changes to the CA-DEC-010 proposal

The design keeps CA-DEC-010's direction (Option C) and refines it. Where they differ, this package is the proposal for review:

1. **Uniqueness.** CA-DEC-010 proposed a uniqueness constraint on `(tenant, binding, event.source, event.id)`. That would discard legitimate changes for additional resources of one event. Replaced by separate provider event and resource-change identities, with uniqueness on the latter.
2. **Azure event identity.** CA-DEC-010 proposed `operationId` plus `correlationId`. Microsoft documents `eventDataId` as the unique event identifier and `operationId` as shared by all events of one operation. Corrected to `eventDataId`.
3. **Time.** The ad hoc `{not_before, not_after, precision, clock}` shape is replaced by reuse of `ca-time-interval/0.2-provisional` source inputs, with intervals derived by the host.
4. **Actors.** Kinds expanded and `unknown` availability added; no kind asserts a human.
5. **Effects.** `transition_started` and `inferred` added; failed and in-progress operations are events without changes.
6. **Host validation.** A `change_semantics` table in the trusted profile closes the limitation that the AWS `admits_change` checks operation and projection only.

## <a id="decisions"></a>Decisions requiring owner disposition

**Dispositioned on 2026-12-17:** all fourteen are recorded in [reconciliation §1](reconciliation.md#dispositions) (D-7 deferred; the others approved, some with conditions). The recommendations below are kept as the proposal that was reviewed.

| ID | Decision | Recommendation |
|---|---|---|
| D-1 | Keep `change` (added, modified, deleted) qualified by a required `effect`, or replace it for requested effects by a separate `intent` field | Keep `change` plus required `effect`; simpler persistence and the same 0.2 vocabulary |
| D-2 | Azure event identity `eventDataId` (correction of CA-DEC-010) | Accept |
| D-3 | Whether provider clock domains may declare `continuity: declared_continuous` (otherwise every provider-time comparison is unordered) | Allow per source as a recorded, reviewed assumption, same-domain only |
| D-4 | AWS role session names: drop, or keep as a separate keyed reference | Drop by default; they often contain personal identifiers |
| D-5 | Key rotation: keep references linkable across key versions (a within-tenant mapping) or not | Not linkable by default; mapping only under a privacy-reviewed need |
| D-6 | Retention class for actor references (personal data) | A dedicated class no longer than the shortest evidence class that needs it, set with the privacy reviewer |
| D-7 | Whether tenant users may look up events by submitting a principal identifier for digesting | Defer to the privacy review; not in the first increment |
| D-8 | Include P-2 in 0.3 as a required section | Yes, separately approved |
| D-9 | Retain original provider response bytes for custody | No; projected evidence only |
| D-10 | Skew tolerance for occurrence-after-observation flags | Provisional 300 s, flag only, never a rewrite |
| D-11 | Azure re-creation under the same resource ID | Record as ambiguous until CA-MS-07 finds distinguishing evidence |
| D-12 | Azure `Succeeded` as `transitioned` | Only for profile-listed pairs after V3 evidence |
| D-13 | First implementation increment | WP1 with the lifecycle table, actors limited to non-present availability ([plan](implementation-plan.md#first)) |
| D-14 | Kubernetes adapters stay on 0.2 | Yes until WP5 concludes |

## <a id="reviews"></a>Specialist reviews required

| Review | Scope | Status |
|---|---|---|
| Architecture approver (CA-DEC-008) | Whole package; formal disposition of CA-DEC-010 | Not performed |
| Security reviewer | Threat assessment, principal channel, host validation | Not performed |
| Privacy reviewer | Principal references, retention, erasure, rotation, lookup | Not performed |
| Cryptography reviewer | Keyed-reference construction, key management and rotation | Not performed |
| Provider specialists | Facts marked *not verified* in the mapping; V3 sandbox evidence per source | Not performed |
| CA-MS-08 data architecture | Conceptual persistence design | Not performed |
| CA-MS-09 engine reviewer | Use of effects, intervals and conflicts in reasoning | Not performed |
| Independent verification | Later, after implementation | Not applicable yet |

## <a id="unchanged"></a>Unchanged by this package

Protocol 0.1 and 0.2 and all contract profiles; the 160 catalog entries and their classifications; CA-DEC-001 to 009 (CA-DEC-006 and 009 Proposed); G11, G12 and G13 (open); ING-004 Partially implemented; follow-up observations F-DB-IMPORT and F-UNICODE, still tracked separately ([CA-MS-06 integration record](../../platform/ca-ms-06/integration-record.md)).
