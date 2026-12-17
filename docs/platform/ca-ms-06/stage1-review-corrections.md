# CA-MS-06 Stage 1: review corrections and architecture direction

**Status: CORRECTIONS ON DRAFT PR #63, NOT INTEGRATED.** This is Tier 1 internal synthetic engineering only. It does not authorize merging PR #63, implementing protocol 0.3, any synthetic Stage 2 expansion, admitting an SDK, any live credential, any sandbox, CA-MS-07 or G13 work. No AWS or Azure account, endpoint, SDK or credential was used.

**Integrated (2026-12-17).** These corrections were integrated with PR #63 (merge `b9292b3`) after the owner's engineering dispositions; see the [integration record](integration-record.md). The status line above describes the state before that merge.

| Item | Value |
|---|---|
| GO | CA-MS-06 — Stage 1 Review Corrections and Architecture Direction GO (2026-12-17) |
| Reviewed references (verified) | `main` `464624d`; PR #62 `858c132` (CI 50004268382); PR #63 `ecfa7ca` (CI 50010450241, full dispatch 50010450535) |
| PR #62 integration | Merge commit `6d4b6facbd2fedc7de96d319ca725b0a53e8f603`, parents `464624d` and `858c132`, tree `3f3290690d350f5bbec4b4cbf4b1995509c93bb7` (equal to the PR head's tree); push run 50046036733 succeeded (see §1) |
| PR #63 baseline update | Normal merge of `main` `6d4b6fa` into the branch (`fce2ddc`); no force-push and no history rewritten. The reviewed commit `ecfa7ca` stays in the history |
| Unchanged | Protocol and registry contract versions; migrations; Kubernetes acquisition; isolation; required checks; G13 open; ING-004 Partially implemented; CA-DEC-006 and CA-DEC-009 Proposed; G11 and G12; all security and receiving gates |

## <a id="pr62"></a>1. Documentation PR #62: controlled integration

**Pre-merge checks**
- The head was exactly `858c132` and its base was `464624d`, which was `main`.
- Both required checks (`offline-checks`, `db-integration`) passed in run 50004268382.
- Exactly six documentation files changed: the CA-MS-05 README, the G13 record, CURRENT-STATE, FEATURE-CATALOG, MASTER-ROADMAP and TRACEABILITY.
- No code, workflow, contract, migration or classification changed. Recomputed from 160 rows, the catalog counts are still 5, 6, 11, 7, 3, 127 and 1.
- The three edited lines only gained text: a word diff shows no removed words, so the historical wording is preserved.

**Merge**
- `gh pr ready 62`, then `gh pr merge 62 --merge --match-head-commit 858c132…`. No squash, no rebase, no tag. The branch was not deleted.

**Post-merge**
- Merge `6d4b6fa` has parents `464624d` and `858c132`. Its tree equals the PR head's tree, and it changes only the six files.
- Push run 50046036733 succeeded. `offline-checks`, `db-integration` and `advisory-evidence` passed with 0 skipped steps. The 7 PR-only jobs were skipped by workflow design and are not counted as passed.

## <a id="gpt-001"></a>2. AWS-GPT-001: timestamp comparison and ordering

**Reproduced on `ecfa7ca`.** `_event` and `_changes` compared timestamps as strings. `Z` (0x5A) sorts after `.` (0x2E) and after digits, so different precisions compared wrongly:

| Case | Reviewed head |
|---|---|
| Event at the window end stated in whole seconds (`…:20Z`, end `…:20.007Z`) | Refused as outside the window (`invalid_response`) |
| Event 100 µs after the end (`…:20.0071Z`) | Window check passed lexically (`'1' < 'Z'`); the run was still refused for another reason |
| One event repeated as `10.5Z` and `10.500Z` | Treated as a conflicting duplicate: change withheld, `invalid_response` |
| Equal instants `10.10Z` and `10.1Z` | Counted as an ordering anomaly |
| Invalid calendar dates (Feb 30, `:60`, `24:00`) | Already refused by `strptime` |

**Correction**
- `specs.parse_timestamp` returns a `Timestamp` carrying the stated instant in microseconds and the width of its last stated digit. No digits are filled in.
- An event is inside the window when the interval its timestamp denotes, `[t, t+unit)`, meets the closed window. Equivalent representations compare equal.
- Deduplication compares parsed instants.
- Ordering is numeric. Equal instants are not anomalies and are tie-broken by event ID. This presentation order is documented as **neither a provider sequence nor a causal order**.
- The synthetic clock (`iso`, fake milliseconds) is unchanged. The window bounds convert exactly (`window_micros`).

**Tests** (class `TimestampTests`, through acquisition and host validation): parsing and calendar refusals (including Feb 29 in a non-leap year, seven fractional digits and offsets), exact window boundaries and the instants just outside them in µs, ms and whole-second precision, equal-instant deduplication against conflict, numeric ordering, and the unchanged fixture behaviour.

## <a id="gpt-002"></a>3. AWS-GPT-002: CloudTrail record consistency and lifecycle claims

**Reproduced on `ecfa7ca`.** An embedded `CloudTrailEvent` whose `eventID`, `eventName`, `eventTime` or `eventSource` contradicted the outer `LookupEvents` fields was **accepted as a change**. So was an outer `ReadOnly: "true"` over an inner `readOnly: false`. The fixture records also lacked `eventSource` and `eventType`.

**Correction: consistency checks, each with a fixed refusal code**

| Relationship | Rule | Code |
|---|---|---|
| Event identity | inner `eventID` equals outer `EventId` | `event_id_mismatch` |
| Event name | inner `eventName` equals outer `EventName` | `event_name_mismatch` |
| Event source | both equal `ec2.amazonaws.com` | `event_source_mismatch` |
| Event time | both parse; the intervals overlap. The outer time may carry milliseconds while the record states whole seconds, which is a legitimate precision difference | `event_time_mismatch` |
| Account and region | record `recipientAccountId` and `awsRegion` equal the job's | `event_account_mismatch`, `event_region_mismatch` |
| Read-only | outer `"true"`/`"false"` equals inner boolean; a mapped mutating call recorded as read-only is contradictory | `event_read_only_invalid`, `event_read_only_mismatch` |
| Error status | `errorCode` is a non-empty string when present; `errorMessage` without `errorCode` is contradictory | `event_error_invalid` |
| Event type | must be a string; anything other than `AwsApiCall` is not a change | `event_type_invalid` |

- Contradictory evidence is refused, and its stream reports `invalid_response` (no coverage). Protocol 0.2 has no diagnostic slot for refusal codes, so the codes are kept in the adapter (`Stream.refusals`) for tests and review.
- Failed calls, read-only calls and other event types are skipped; they are not changes.
- The generator now writes `eventSource`, `eventType` and an `errorMessage` with each `errorCode`, so the fixtures follow supported CloudTrail semantics.
- The new `watch_inconsistent_events` fixture holds one consistent event and seven deliberately malformed ones, each labelled in its description.

**Lifecycle overstatement: confirmed, and corrected within 0.2**

| API call | Evidence it supports | Before | After |
|---|---|---|---|
| `RunInstances` | The instance record exists (`pending`) | `added` | `added` (kept: the resource came into existence; running is not claimed) |
| `TerminateInstances` | `shutting-down` started; completion is not observable from the call | `deleted` | **`modified`**: the unsupported deletion claim is withheld |
| `StartInstances`, `StopInstances` | A transition started | `modified` | `modified` |
| `ModifyInstanceAttribute` | The attribute changed | `modified` | `modified` |

The distinction between a requested and a completed transition (`effect`) is recorded for P-1 ([CA-DEC-010](../../architecture/adr/CA-DEC-010.md)). No protocol version is introduced.

## <a id="gpt-003"></a>4. AWS-GPT-003: host-side coverage and projection validation

**Reproduced on `ecfa7ca`: the host accepted all five of these**
- `complete` with `event_continuity` on instances and no gaps;
- `partial` with an unrelated gap plus `event_continuity`;
- `event_continuity` on subnets;
- `sampled` coverage;
- instance resources that were identifier-only CloudTrail projections reported with the `cloudtrail_lookup_events` operation. Such a change-only projection passed as inventory, because the allowlist requires only the identifier and the event source is a job operation.

**Correction: the smallest provider-specific host change**

1. `core/protocol_v2.py` gains three optional `ProviderProfile` methods: `admits_resource`, `admits_change` and `admits_coverage`. They are called from `validate_result` and `_changes` and can only narrow what the generic checks accept.
   - Their defaults restrict nothing. The Kubernetes profile does not override them, so **Kubernetes validation is unchanged**; a test pins this, and every Kubernetes suite and kind job runs.
   - Protocol version, documents, error codes and historical vectors are unchanged.
2. The AWS profile admits:
   - resources only from their type's listing operation, and only as full inventory projections (`specs.INVENTORY_FIELDS`);
   - changes only as `{InstanceId}` from `cloudtrail_lookup_events`;
   - coverage only as `full_scan`.

**Tests** (class `HostCoverageTests`)
- All five reproductions are refused (`result_invalid`, `result_field_not_allowed`, `change_rejected`).
- Full projections reported with the status or CloudTrail operation are refused, as are incomplete inventory projections and changes carrying inventory fields.
- Normal full-scan coverage is accepted, and the Kubernetes profile keeps the generic behaviour.

This touches the trusted validator but no trust boundary or contract version. It is listed among the integration-review items in §9.

## <a id="gpt-004"></a>5. AWS-GPT-004: strict decoding robustness

**Reproduced on `ecfa7ca`**
- A lone surrogate in a `CloudTrailEvent` string, escaped in the outer body, made `raw.encode("utf-8")` raise an **uncaught `UnicodeEncodeError`**: the adapter crashed.
- An escaped lone surrogate inside the embedded record was silently accepted.
- `1e400` decoded to `inf` and was accepted, because `parse_constant` catches only the literal `NaN`/`Infinity` tokens. No numbers are projected, so this was not material to evidence.

**Correction (AWS adapter only)**
- `transport.strict_loads` accepts bytes or text.
- It refuses, as `BodyInvalid` with a fixed reason and never the value: any key or value holding a lone surrogate (an escaped valid pair stays one character), non-finite numbers from exponent overflow, and nesting deeper than 128.
- Integers beyond the interpreter's digit limit were already refused.
- Underflow (`1e-400` reads as `0.0`) is not refused: no number is projected. This is recorded as not material.
- No equivalence with the canonical platform decoder is claimed.

**Effect on streams**
- A malformed body is an `invalid_response` gap for its own stream only.
- A malformed embedded record refuses that event only, and other events stay.
- A lone surrogate in the outer `LookupEvents` body refuses that page. Inventory streams are unaffected and nothing escapes.

**Tests:** class `DecodingTests`.

## <a id="broker"></a>6. Synthetic credential broker hardening

| Aspect | Reviewed head | Now |
|---|---|---|
| Permissions | Any non-forbidden `ec2:`/`cloudtrail:` `Describe*`/`Lookup*` name was accepted; a manifest substituting `ec2:DescribeVolumes` was granted | Every job operation must be in `specs.READ_OPERATIONS`, and the manifest must grant exactly its one approved action (`broker_permission_mismatch`); forbidden actions are still refused first |
| Manifest | Only job-to-manifest digest equality | The manifest must have the pinned approved digest (`broker_manifest_unapproved`), and the job's adapter id and version must match it |
| Scope | Account from the role ARN only | The job scope must equal the binding's account and region (`broker_scope_mismatch`); the reference records both |
| Lifetime | Reference expiry equalled the STS session, at least 900 s, far beyond a 120 s job | Two lifetimes: `session_seconds` (the STS AssumeRole range 900 to 3600 s a live broker would request) and `authorized_until_ms`, the job runtime plus 30 s and never beyond the session. Resolution stops at the job authorization |
| Repeated issuance | The same deterministic reference was re-issued and silently extended | Every issuance is distinct; re-issuing for a job revokes its earlier references |
| Resolution | Checked tenant, binding, job and adapter | Also checks adapter version, manifest digest, account, region, operations and the actions recomputed from the presented manifest; a different job, manifest or permission set gives `broker_reference_scope_mismatch` |

**STS session versus job authorization.** STS cannot issue a session shorter than 15 minutes, so a live credential would outlive a short job. The broker's reference expiry is the authorization boundary; the remaining session time is not authorization. The live design must therefore:
- hand the adapter no raw credential, or else revoke at job end (for example a session policy with `aws:CurrentTime` or `DateLessThan` set to the job's end, or a role-session revocation policy);
- keep credentials out of evidence and diagnostics.

Recommendation B in §8 keeps credentials out of the adapter altogether.

**Tests:** class `BrokerHardeningTests`, plus the updated `BrokerTests`. Still synthetic only: no live credential, signing, AWS call or STS exchange.

## <a id="classifications"></a>7. Feature classifications (owner-approved, conditional on integration of PR #63)

| Feature | Classification after integration | Scope of the classification |
|---|---|---|
| ING-007 | Partially implemented | Synthetic EC2 slice only |
| ING-008 | Partially implemented | Synthetic CloudTrail changes without actor or interval representation |
| ING-002 | Partially implemented | Internal broker contract and synthetic reference implementation only. Recognizes implemented synthetic behaviour, not live credential issuance |
| EVL-008 | Proposed | — |
| PSEC-002 | Proposed | — |

- Until PR #63 is integrated, the catalog rows keep Proposed and are marked *pending integration of PR #63* ([FEATURE-CATALOG](../../product/FEATURE-CATALOG.md); [TRACEABILITY §10](../../product/TRACEABILITY.md#ca-ms-06-evidence)).
- Recalculated from the 160 rows, the counts after integration would be Internally verified 5, Implemented 6, Partially implemented 14, Blocked 7, Planned 3, Proposed 124 and Not started 1. This equals the owner's expected counts.
- Provider coverage is not upgraded, and no cell is sandbox-verified.

## <a id="botocore"></a>8. Dependency and outbound transport proposals (not admitted, not implemented)

### 8.1 botocore admission proposal

Candidate versions were read from PyPI on 2026-12-17 and must be re-read and re-reviewed at admission.

| Package | Candidate | Licence (PyPI metadata) | Requires | Wheel and sha256 |
|---|---|---|---|---|
| botocore | 1.45.2 (2026-12-16) | Apache-2.0 | Python ≥3.10; `jmespath>=0.7.1,<2.0.0`; `python-dateutil>=2.1,<5`; `urllib3>=1.25.4,<3,!=2.2.0`; `awscrt==0.38.0` only with extra `crt` | `botocore-1.45.2-py3-none-any.whl`, 17,695,482 bytes, `6c9f7b49c613e695b5f1be5616b58f109978acbe3b6d9deba7ca073c02846e76` |
| jmespath | 1.1.0 (2026-01-22) | MIT | Python ≥3.9; none | `jmespath-1.1.0-py3-none-any.whl`, 20,419 bytes, `a5663118de4908c91729bea0acadca56526eb2698e83de10cd116ae0f4e97c64` |
| python-dateutil | 4.0.0 (2026-11-01) | BSD-3-Clause | Python ≥3.11; `tzdata` | `python_dateutil-4.0.0-py3-none-any.whl`, 92,853 bytes, `a5e246f79eb80475e691bf93862cead98decd8a498cf53ba0516fcdc0f50dc1c` |
| urllib3 | 2.8.1 (2026-12-15) | MIT | Python ≥3.10; extras only (`brotli`, `h2`, `socks`, `zstd`) | `urllib3-2.8.1-py3-none-any.whl`, 137,362 bytes, `12e17a1ecf5a4b92c85b50e43c624b039033bf0ffadb98f77cd8e53fa57b0435` |
| tzdata | **not read**: version, licence and hash must be taken at admission (new transitive of python-dateutil 4.0.0) | — | — | — |

**Transitive dependencies and extras**
- `six` is no longer a transitive dependency of python-dateutil 4.0.0.
- None of the `crt`, `brotli`, `h2`, `socks` or `zstd` extras would be admitted.
- python-dateutil 2.9.x is already pinned in the database test environment. Choosing 4.0.0 for adapters would mean two versions in the repository, each confined to its own environment; the alternative is to stay on the 2.9 line allowed by `<5`. This is to be decided at admission.

**Advisories**
- OSV lists no botocore advisory.
- urllib3 advisories published 2026-10-01 (PYSEC-2026-4175, 4176 and 4177, High and Medium) are fixed in 2.8.0, so the candidate must be ≥2.8.0.
- Older urllib3 entries (July and May 2026) show fixes available, but their ranges were not retrieved because OSV paging failed. The repository's own advisory tooling (`tools/supply_chain/advisory*`) must produce the evidence at admission. **This assessment is not advisory clearance.**

**Requirements before any use (CA-PAD-003)**

1. **Hash locking:** a dedicated lock file for the AWS acquisition tier, with every wheel pinned by sha256 (`--require-hashes`) and installed into its own environment. No sdists, no extras.
2. **SBOM:** an entry for each of the five packages, plus the confinement record. The supply-chain check must be extended to know the new tier.
3. **Isolation:** imported only by the AWS acquisition process: the egress component under recommendation B, or the adapter under option A. Never by `core`, `app`, `db`, the collector or the Kubernetes adapter. The layer rules gain an explicit import allowlist for that tier, and every other tier keeps `python-stdlib` only.
4. **Credential discovery off:**
   - credentials come only from the broker, through an explicit credentials object;
   - the session gets no profile; `AWS_CONFIG_FILE` and `AWS_SHARED_CREDENTIALS_FILE` point at empty files and `AWS_EC2_METADATA_DISABLED=true` is set;
   - the controlled environment already strips the rest;
   - instance metadata is additionally unreachable at the network layer;
   - a test asserts the default provider chain is never consulted.
5. **Retries:** SDK retries off (`total_max_attempts=1`), so the platform's bounded retry, Retry-After handling and job budget stay authoritative. Connect and read timeouts are bounded.
6. **Endpoints:**
   - the regional endpoint is computed from the binding and checked against an allowlist (`ec2.<region>.amazonaws.com`, `cloudtrail.<region>.amazonaws.com`, HTTPS only);
   - a `before-send` hook refuses any other host;
   - no `endpoint_url` comes from job or provider data, and no proxies are used.
7. **Secret-safe logging:**
   - botocore loggers are capped at WARNING with no handler;
   - its DEBUG output, which includes the string-to-sign and the signature, is never enabled;
   - adapter stderr stays bounded and value-free;
   - tests scan outputs for key and token patterns.
8. **Updates and vulnerabilities:**
   - monthly review of a version bump, as a reviewed PR with re-hashing and an advisory run;
   - an out-of-band bump within the advisory-response window for High or Critical advisories;
   - a named owner;
   - rollback means pinning back to the previous lock.

### 8.2 Outbound transport architecture

| Concern | A. Network-enabled adapter with enforced endpoint restrictions | B. Brokered signing egress component (**recommended**) | C. Adapter through a forward proxy (CONNECT allowlist) |
|---|---|---|---|
| Credential exposure | STS credentials in the adapter process for the session (≥15 min) | None in the adapter: the egress component holds the per-job credential, signs and sends | Credentials in the adapter |
| Isolation enforcement | Reverses the CA-MS-04 socket denial for adapters; needs per-process egress rules | Adapter stays socket-less (isolation unchanged); only the egress component has network access | Adapter needs sockets to the proxy only; proxy enforces hosts |
| DNS | In the adapter; rebinding risk unless resolved and pinned by the enforcement layer | One audited resolver path; resolve, check against AWS ranges and pin per connection | At the proxy |
| Redirects | SDK behaviour; must be refused by a hook | The component never follows redirects | Proxy can refuse |
| TLS validation | SDK defaults; a CA-bundle override must be blocked | One place: system trust store, hostname verification, minimum TLS 1.2, no override | End to end from the adapter |
| Endpoint allowlist | Hook plus network rules | Computed from the binding and the job's operations; requests are abstract `(service, action, parameters)` checked against the job before signing | Host-level only; cannot check the API action |
| Metadata service | Must be blocked at the network layer | Unreachable from the adapter; blocked for the component | Must be blocked |
| Auditing | Per adapter, inside the process it audits | Per request, outside the adapter: job, operation, action, status, bytes and duration; no parameter values or credentials | Host and bytes only |
| Failure behaviour | SDK errors mapped in the adapter | The component returns typed transport failures (`timeout`, `connection`, HTTP status), which the adapter already maps to gaps; if the component is down, the job fails retryably | Proxy failure becomes a transport failure |
| Cost and risk | Least new code, widest blast radius | A new trusted component that parses requests and holds credentials: it needs its own review, isolation and tests | Middle; credentials still exposed |

**Recommendation: B.** It fits the existing architecture:
- out-of-process adapters behind a versioned protocol (CA-PAD-008);
- per-job broker credentials (CA-PAD-009);
- the socket-denying isolation prototype, which stays as it is.

The SDK would sit in the egress component, the only AWS-tier process with network access. Neither B nor any network path is implemented or activated. B needs its own design review, threat model and GO, and its request contract would be a new internal contract with its own version.

## <a id="findings"></a>9. Remaining limitations, integration blockers and unrelated findings

**Material for PR #63 integration review (not blockers created by this stage, but they need the reviewer's attention)**
1. `core/protocol_v2.py` now has the three optional `ProviderProfile` restriction hooks (AWS-GPT-003). They are additive, the defaults are permissive and Kubernetes is unchanged, but this is the trusted validator: the reviewer should accept the hook approach explicitly.
2. `TerminateInstances` maps to `modified`, never `deleted`. This is a semantic change from the reviewed head.

**Limitations that remain (follow-up work, not integration blockers for a synthetic slice)**
- No actors or intervals (CA-DEC-010).
- Per-stream coverage (P-2).
- No live transport, SDK or sandbox.
- Seven MVP categories not implemented.
- Refusal codes not emitted, because 0.2 has no slot.
- `cluster` scope naming.

**Unrelated findings, recorded separately and not changed**
- `tests/integration/test_ca_ms05_db.py` cannot be imported on a host without the test database. It imports `scheduler as SCH` only when a database is available, but uses `SCH` in a class attribute (`RetryBudgetDbTests.FAST`, line 401), which raises `NameError` instead of letting the tests be skipped. This is a pre-existing test-only defect, also present on `464624d`. It is masked in CI, where the database exists and all of its tests run in `db-integration`. The new AWS database test avoids the same pattern. Not changed here; a candidate follow-up.
- Whether other strict decoders in the repository (Kubernetes adapter, collector) accept lone surrogates was **not assessed**. This correction is bounded to the AWS adapter, and the check is a candidate follow-up.

## <a id="integration"></a>10. Recommended controlled-integration procedure for PR #63

1. Owner authorization naming the exact final head.
2. Confirm the head and base (`main` unchanged since `6d4b6fa`, or re-merge `main` and re-run CI). Confirm that PR CI and a full manual dispatch on that head succeeded with 0 skipped steps in the dispatch.
3. Confirm the diff scope: the AWS adapter package, fixtures and generator, the AWS profile, the broker, the two vectors, the runtime entry table, the `platform_worker` binding hook, the `protocol_v2` restriction hooks, tests and documentation. No migrations, workflows, Kubernetes adapter, isolation or contract versions.
4. Re-run preservation: the six digests, the 147 outputs, D12, the shared copy, migrations, catalog counts and the CA-DEC statuses.
5. `gh pr ready 63`, then `gh pr merge 63 --merge --match-head-commit <head>`.
6. Verify the merge parents and tree, and that the push CI succeeds.
7. In a follow-up documentation PR, apply the conditional classifications (three rows to Partially implemented, counts 5, 6, 14, 7, 3, 124, 1) and record the integration. Do not upgrade any coverage cell to sandbox-verified.
