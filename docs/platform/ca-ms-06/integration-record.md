# CA-MS-06 AWS Stage 1: controlled integration record

**Status: INTEGRATED ON `main`, TIER 1 INTERNAL SYNTHETIC ENGINEERING ONLY. CA-MS-06 IS NOT COMPLETE.** PR #63 was integrated on 2026-12-17 under the owner's "CA-MS-06 — AWS Stage 1 Controlled Integration GO". That GO's dispositions are internal engineering acceptance only. They are not formal architecture acceptance, security acceptance, independent verification or production readiness. No AWS or Azure account, sandbox, SDK, network transport, signing, STS call, live credential or customer data was used. This record is documentation only and changes no code, workflow, contract, migration or required check.

## <a id="references"></a>1. References

| Item | Value |
|---|---|
| Repository | `rpahasara/cloud-autopsy` |
| Pull request | #63, `feat/ca-ms-06-aws-synthetic-adapter` → `main` (branch kept) |
| Approved `main` before integration | `6d4b6facbd2fedc7de96d319ca725b0a53e8f603` (PR #62 merge) |
| Approved head | `1aba498e25a4d8abea305186ad5fe0a7bac2ae85` (3 commits ahead of `main`, 0 behind; 40 files) |
| Approved tree | `fe2004e7fb76f58e7d93bd07c9653c0ccbf0dc32` |
| Approved CI | PR run 50054470683 (10 of 10 jobs succeeded; 66 steps skipped by path filters, not counted as passed); full manual dispatch 50054459216 (10 of 10 jobs, 0 skipped steps) |
| Merge command | `gh pr merge 63 --merge --match-head-commit 1aba498e25a4d8abea305186ad5fe0a7bac2ae85`, after `gh pr ready 63`; no squash, rebase, force-push, administrative override or tag |
| Merge commit | `b9292b357e5a003a111a80a65b528c98afc03da0`, merged 2026-12-17T16:10:29Z |
| Parents | first `6d4b6facbd2fedc7de96d319ca725b0a53e8f603`, second `1aba498e25a4d8abea305186ad5fe0a7bac2ae85` |
| Tree | `fe2004e7fb76f58e7d93bd07c9653c0ccbf0dc32`, equal to the approved tree |

## <a id="preintegration"></a>2. Pre-integration checks (all passed before the PR state changed)

1. PR #63 open, draft, base `main`.
2. `main` equal to `6d4b6fa` (checked again with `git ls-remote` immediately before `gh pr ready`).
3. PR head equal to `1aba498` (same).
4. Head tree equal to `fe2004e`.
5. Three commits ahead (`ecfa7ca`, `fce2ddc`, `1aba498`), zero behind.
6. Both approved runs target `1aba498` (events `pull_request` and `workflow_dispatch`).
7. The manual dispatch ran 10 of 10 jobs with 0 skipped workflow steps.
8. The `main protection` ruleset (active) requires `offline-checks` and `db-integration`, blocks deletion and non-fast-forward; both checks passed on the head; GitHub reported the PR `MERGEABLE` and `CLEAN`.
9. No unresolved blocking review finding: the owner's dispositions accept AWS-GPT-001 to 004 and the broker hardening; no review threads or comments were open on the PR.
10. 40 files in scope, matching the reviewed scope.
11. Working tree clean.
12. Preservation checks re-run on the head (see §4).

## <a id="ci"></a>3. Post-merge CI on `b9292b3`

Push run 50097327296 (event `push`, head `b9292b3`): **success**.

| Job | Result | Skipped steps |
|---|---|---|
| offline-checks (required) | Executed, passed: product kit 204, unit 96 (1 skipped test), supply chain 81, contracts 326, engine 154, api 60, app 497 (7 skipped tests), eval 19, collector 233, browser 54, held-out 37 | 0 of 23 |
| db-integration (required) | Executed, passed: 269 PostgreSQL tests | 0 of 13 |
| advisory-evidence | Executed, passed | 0 of 8 |
| incident-eval-smoke, product-kit-isolated, k8s-adapter-kind, collector-kind, collector-watch-kind, collector-logs-kind, collector-configmap-kind | **Skipped by workflow design** (pull-request-only jobs); not counted as passed. They ran and passed on the identical tree in the approved PR run 50054470683 and the full dispatch 50054459216 | — |

## <a id="preservation"></a>4. Preservation

**Verified through tree equality.** The merge tree is `fe2004e`, byte-for-byte the tree of the approved head, on which the approved PR run and full manual dispatch passed. Every check below therefore holds for `main` as it held for the head.

**Independently re-executed on the merged tree** (local checkout of `main` at `b9292b3`, Windows, Python 3.13):

| Check | Result |
|---|---|
| contracts | 326 tests, OK |
| app | 497 tests, OK; 43 skipped (Linux-only tests on Windows) |
| collector | 233 tests, OK |
| engine | 154 tests, OK |
| api | 60 tests, OK |
| eval | 19 tests, OK |
| browser | 54 tests, OK; 1 skipped |
| product kit | 204 tests, OK; 6 skipped |
| unit (prototype) | 96 tests, OK; 1 skipped |
| supply-chain tests and `supply_chain.py check` | 81 tests, OK; check exit 0 |
| held-out | 37 tests, OK; 2 skipped |
| D12 independent-mode lock | 10 tests, OK |
| `validate_docs`, `validate_phase1c`, `validate_phase1d` | exit 0 |
| Shared-acquisition copy sync; AWS fixture regeneration (17 fixtures) | identical, exit 0 |

Skipped tests are listed separately and are not counted as passed. PostgreSQL and kind tests run only in CI.

Preservation script against `6d4b6fa` (the previous `main`):

- Byte-identical: evidence contracts (`src/cloud_autopsy/contracts`), engine and rule profiles, collector, synthetic and API packages, protocol 0.1, registry and identity modules and their vectors, the Kubernetes adapter manifests, the synthetic adapter and isolation module, `examples/` (historical recordings), migrations 0001 to 0014, and `deploy/kind`.
- No new migrations; migrations 0012 to 0014 match their frozen hashes.
- Archived DeepSeek source reports (CA-AIR-001, CA-AIR-003) OK; archived evaluation evidence (runs 43585433667, 43609551789, 43609551810) OK.
- Candidate `7796c08`: tag `ca/pr-50-7796c08` → `7796c08af69be00c264e5a6f945af53eca03d76b`; manifest `d0a291955cac02dfab1987133bd061f87729b9e4289923fb7bad0e0ab7ef354a`.
- The six replay digests are unchanged: clock-unknown `f9934a8b…`, config-cause `c95ad803…`, configmap-conflict `c9277c48…`, configmap-unavailable `080a1cd3…`, no-symptom `58e15e48…`, symptom-before-change `98229e03…`.
- The script's documentation group (`docs/phase2`, `docs/architecture/adr`, `docs/platform/ca-ms-04/reviews`) reports a change only because of the additive CA-DEC-010 file and its one index row. `docs/phase2` and the CA-MS-04 reviews are unchanged, and CA-DEC-001 to CA-DEC-009 are byte-identical.
- The 147 deterministic collector output files are identical to the recorded baseline.

**Status records.** CA-DEC-006, CA-DEC-009 and CA-DEC-010 are Proposed. PR #14, T1 to T7 and S1 to S2 are unchanged: the integrated diff touches only the AWS adapter, its broker and profile, `core/protocol_v2.py`, two new AWS vectors, one test file each under `tests/app` and `tests/integration`, `tools/aws_fixtures.py`, and CA-MS-06 and product documents. G11 and G12 are unchanged. G13 stays open and ING-004 stays Partially implemented. The 160 catalog entries are all present. Existing Kubernetes behaviour is preserved: the new `ProviderProfile` methods default to admitting everything, a test pins that the Kubernetes profile is unaffected, and the kind jobs passed.

## <a id="scope"></a>5. Integrated scope (accepted by the owner within Tier 1 internal synthetic engineering)

- EC2 instance inventory, health (status checks, unknown explicit), relationships (to subnet, VPC and security groups) and observed CloudTrail changes, against recorded synthetic responses only.
- AWS-GPT-001 timestamp parsing and ordering; AWS-GPT-002 CloudTrail outer and embedded record consistency; AWS-GPT-003 provider-specific host validation; AWS-GPT-004 strict decoding.
- The three additive `ProviderProfile` methods `admits_resource`, `admits_change` and `admits_coverage`, accepted on the condition that generic protocol validation and Kubernetes behaviour are preserved (§4).
- `TerminateInstances` reported as `modified`, not `deleted`, within the protocol 0.2 limits. This does not treat an API request as a completed lifecycle transition.
- The synthetic credential broker: exact operation-to-action enforcement; manifest digest, adapter version, account, region and job scope checks; reference expiry at the job authorization lifetime; revocation on re-issue; refusal of resolution against another job, manifest, operation set or permission set.
- The existing PostgreSQL queue, identity and outbox integration, and AWS isolated child-process execution.

## <a id="classifications"></a>6. Feature classifications and counts

Confirmed by the owner and applied in this record's documentation PR:

| Feature | Classification |
|---|---|
| CA-FEAT-ING-002 | Partially implemented: synthetic credential-broker contract and reference behaviour only |
| CA-FEAT-ING-007 | Partially implemented: synthetic EC2 adapter scope only |
| CA-FEAT-ING-008 | Partially implemented: synthetic CloudTrail changes without actor and interval representation |
| CA-FEAT-EVL-008 | Proposed |
| CA-FEAT-PSEC-002 | Proposed |

Recalculated from all 160 catalog rows by script: Internally verified 5, Implemented 6, Partially implemented 14, Blocked 7, Planned 3, Proposed 124, Not started 1, total 160. This equals the owner's expected counts. No AWS coverage cell is sandbox-verified, and CA-MS-06 is not classified complete.

## <a id="limitations"></a>7. Explicit synthetic coverage limitations

- Evidence is V1 (contract and unit tests), V2 (recorded-response replay) and CI PostgreSQL only. No V3 sandbox, V4 evaluation, V5 independent or production evidence exists for any AWS cell.
- CloudTrail changes carry no actor and no time interval; protocol 0.2 cannot represent them.
- Coverage is reported per stream, not per capability (P-2).
- The current AWS `admits_change` restriction validates the operation and projection of a change, **not the semantic change kind itself**. The host does not independently enforce every AWS lifecycle interpretation (for example `RunInstances` → `added`, `TerminateInstances` → `modified`); those interpretations are the adapter's. This is a mandatory consideration for the protocol 0.3 and live-ingestion reviews, not an integration blocker for this synthetic scope.
- No SDK, no outbound transport, no signing, no STS and no live credential exist. The broker is a synthetic reference.

## <a id="remaining"></a>8. Remaining AWS categories

Implemented (synthetic): EC2 instance; VPC, subnet and security group as inventory and relationship targets (no change mapping). Recommended grouping for later stages, each under its own GO and still fixtures-only until sandbox activation:

- **Stage 2:** compute remainder (Auto Scaling groups, launch templates), load balancing (ALB/NLB, target groups, listeners, target health), managed databases (RDS, Aurora, DynamoDB, ElastiCache).
- **Stage 3:** storage metadata (S3, EBS, EFS; data plane never read), serverless (Lambda), containers and managed Kubernetes (EKS, ECS), identity metadata (IAM roles and policies; credential data never read), and the networking remainder (route tables, NAT gateways, peering, security group rules).

## <a id="protocol"></a>9. Outstanding protocol 0.3 design considerations

CA-DEC-010 stays Proposed. The owner approved the provider-neutral 0.3 direction for design purposes and approved assessing P-2 (per-capability coverage) as a separately reviewable section. Protocol 0.3 is not implemented. Mandatory design-review considerations for the protocol work package:

1. Separate provider event identity from resource-level change identity. One provider event may affect several resources, and a uniqueness constraint on the provider event ID must not discard legitimate changes for additional resources.
2. Kubernetes `resourceVersion` must not be assumed to be a globally unique provider event identifier or a causal ordering mechanism.
3. Define provider-specific event identity schemes and explicit unavailable identities.
4. CloudTrail digest-chain validation must not automatically establish completeness of all relevant provider events.
5. Preserve source timestamp precision, interval boundary semantics, clock uncertainty and observation provenance.
6. Distinguish API requests, completed transitions and observed state.
7. Actor references must be tenant-scoped, domain-separated and versioned for key rotation. Keyed digests remain pseudonymous personal data.
8. Review the dedicated principal channel for size limits, allowlisted formats, sensitive-data handling, and prevention of raw identifiers entering logs, traces, crash reports, persistence or diagnostics.
9. Define deduplication and conflicting-evidence semantics independently of acquisition ordering.
10. Coordinate durable event and resource-change persistence with CA-MS-08.
11. Define capability-specific coverage and gaps without weakening existing protocol 0.2 semantics.
12. The host-side check of semantic change kinds (§7).

## <a id="sdk-transport"></a>10. Outstanding SDK and outbound transport prerequisites

**SDK.** botocore is the preferred candidate for a later dependency admission review. **No dependency is admitted.** At admission, the recorded versions, hashes, licences, transitive dependencies and advisory results ([Stage 1 record §8.1](stage1-review-corrections.md)) must be verified independently. The tzdata transitive dependency (version, licence, hash) and complete advisory evidence (the OSV query was incomplete) are outstanding.

**Outbound transport.** Brokered signing egress (Option B) is the preferred direction for further design. Nothing is implemented. The design must ensure that:

- adapters keep no general network access, and credentials never enter the isolated adapter;
- requests are authenticated and bound to the active job, lease, tenant, binding and approved operation;
- parameters are validated against operation-specific schemas;
- arbitrary URLs, endpoints, HTTP headers and signing requests are refused;
- credentials cannot be reused after effective job authorization ends;
- outbound connections enforce the approved endpoint, DNS and TLS policies; metadata-service access and unauthorized redirects are refused;
- request and response sizes are bounded; audit records are secret-safe; retry budgets stay authoritative.

Effective revocation of access through the broker is distinct from immediately invalidating an STS credential that was already issued: an issued STS session stays valid at AWS until its own expiry unless separately revoked (for example by a role session revocation policy). The broker can stop issuing and stop signing at job end; it cannot by itself shorten an issued session.

## <a id="followups"></a>11. Follow-up observations (not fixed under this GO)

- **F-DB-IMPORT (pre-existing).** `tests/integration/test_ca_ms05_db.py` raises `NameError` at import on a machine without the test database, because the class attribute `RetryBudgetDbTests.FAST` (line 401) uses the scheduler module alias before it is imported. CI masks this because the database is present there.
- **F-UNICODE (unassessed).** Whether the repository's other strict JSON decoders share the lone-surrogate and non-finite-number gaps corrected in the AWS adapter (AWS-GPT-004) has not been assessed.

## <a id="gates"></a>12. Outstanding gates and obligations

- G13 stays open: G13-F7, the Option C replay implementation, the seven unverified compatibility-matrix entries, replay-to-matrix verification, R-E framing extraction, the R-A to R-F acceptance review, CA-DEC-009 formal acceptance and G13 closure are outstanding. ING-004 stays Partially implemented, and its classification review is outstanding.
- Real Kubernetes integration stays blocked by its receiving gates. G11 and G12 are unchanged. The outstanding CA-MS-04 and CA-MS-05 obligations are unchanged.
- AWS sandbox activation (with spending controls, CA-OD-006), SDK admission, outbound transport design, live signing and STS, protocol 0.3, AWS Stage 2 and 3, Azure (CA-MS-07) and X-1 to X-6 each need a separate GO.
- No High or Critical residual risk is accepted, and no production readiness is claimed.
