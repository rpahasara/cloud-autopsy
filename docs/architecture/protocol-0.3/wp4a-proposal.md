# Protocol 0.3: proposed WP4-A (AWS synthetic fixtures emit 0.3)

**Status: IMPLEMENTED FOR REVIEW (2026-12-18), see the [WP4-A implementation record](wp4a-implementation.md). Originally PROPOSED, NOT STARTED.** Prepared under the "Architecture Integration and Final Implementation Verification" GO (2026-12-17). It needs its own authorization. It is the first, restricted step of WP4 in the [implementation plan](implementation-plan.md); it builds on the [first increment](increment-1.md).

## <a id="goal"></a>1. Goal

The existing synthetic AWS EC2 adapter gains an opt-in 0.3 output. Its fixture-driven results are accepted by the 0.3 host validator with the AWS 0.3 profile. The 0.2 output and every 0.2 consumer stay exactly as they are.

## <a id="scope"></a>2. Proposed scope

| Item | Proposal |
|---|---|
| Output | A separate 0.3 encoding path beside the 0.2 one (selected by the job's `contract_version`), driven by the existing synthetic fixtures and transport doubles |
| Events | One event per `LookupEvents` entry that passes the existing AWS-GPT-002 consistency checks: `provider_event` from `EventId`; `scope` from the record's `recipientAccountId` and the queried region; `api` from `eventSource`, `eventName` and `errorCode`; occurrence as the raw `EventTime` text; `provenance` from page and position; observation bracket from the fake clock. Failed calls become events with outcome `failed` and no change (0.2 drops them) |
| Changes | Accepted calls produce `requested` effects through the reviewed table, including `TerminateInstances` as deleted/requested (0.2 emits `modified`; the 0.2 mapping stays unchanged). One change per affected instance, so one event can support several changes |
| Actors | Job policy `withhold`; every CloudTrail event reports `withheld`, or `unknown` where the record's identity type is unknown; `userIdentity` is never projected; principal channel empty |
| Identities | Provider event identities and resource-change identities derived by the host; the adapter sends only provider identifiers and source inputs |
| Time | Raw text only; the host derives intervals. No clock continuity is declared for CloudTrail |
| Coverage | P-2 per capability: inventory and relationships complete only by full scan; health complete only when every instance has a status reading; changes at most partial by `query_window` |
| Withholding | The adapter withholds and counts (`refusals`) out-of-scope references and conflicting duplicates, completing the adapter halves of V03 and V05 |
| Activation | None: tests call the adapter in-process and validate with `protocol_v3.decode_result`. No runtime entry point, worker dispatch, agent endpoint or persistence |

## <a id="deps"></a>3. Dependencies

- **WP3 is not required.** With the `withhold` policy and an empty principal channel, no principal value crosses the boundary; the 0.3 validator already refuses anything else.
- The manifest stays the pinned synthetic 0.3 manifest unless the adapter version changes; any manifest change needs a new pinned digest.
- F-P2-TYPE-REFUSAL is independent of WP4-A.

## <a id="checks"></a>4. Acceptance evidence to require

- Every existing AWS fixture scenario run in both versions: 0.2 results byte-identical to today; 0.3 results accepted by the host.
- Negative fixtures for each refusal reason the adapter can trigger.
- Duplicate, conflicting and multi-instance CloudTrail entries checked across delivery permutations (V59 and V60 properties).
- The 147 collector outputs, 6 replay digests, 0.2 vectors and the full CI dispatch unchanged.

## <a id="out"></a>5. Out of scope

WP3 principal processing; present actors; the `project` policy; AWS Stage 2 resource types; botocore or any SDK; credentials or real AWS access; sandbox activation; runtime or worker activation; persistence; Azure; Kubernetes (D-14).
