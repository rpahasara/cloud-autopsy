# CA-MS-00 Record reconciliation (milestone record)

**Status: COMPLETED (2026-12-09)**, see [§7](#completion). Originally recorded as implemented, pending integration and owner acceptance. Documentation and issue triage only. This record is not an approval, a gate disposition, a security acceptance or a decision on any CA-OD, CA-PAD or CA-DEC item.

| Field | Value |
|---|---|
| Milestone | [CA-MS-00](../../product/MASTER-ROADMAP.md#ca-ms-00), release CA-REL-0 |
| Feature | CA-FEAT-FND-001 |
| Requirements and obligations | CA-OBL-009 (reconcile stale records), CA-PRQ-PRN-006 ([TRACEABILITY](../../product/TRACEABILITY.md)) |
| Authorization | Product owner's CA-MS-00 GO, 2026-12-09. It explicitly authorized the retrospective integration records for PRs #50–#53 inside this one PR |
| Baseline | `main` at `6adfd94d36c2938b187382301ed89c14e4d4f673` |
| Branch | `docs/ca-ms-00-record-reconciliation` |
| Risk addressed | [CA-PRISK-010](../../product/RISK-REGISTER.md) (status records drift from the code) |

**Method.** Each item from [CURRENT-STATE §5](../../product/CURRENT-STATE.md) was re-verified against `main`, GitHub's PR, issue, CI and repository metadata, the preservation tags and the backup bundles before anything was written. Historical records keep their original text: each correction is a **dated addendum or status note** that says what changed and cites the evidence. Living documents (the root README, SECURITY.md and `docs/product`) are updated directly.

## <a id="matrix"></a>1. Reconciliation matrix

| # | Stale or inconsistent record (CURRENT-STATE §5) | Evidence verified (2026-12-09) | Resolution | Where |
|---|---|---|---|---|
| 1 | R2 implementation plan, R2 proposal and D8 record say "draft PR… nothing is merged" or "not implemented"; protocol D14 lists "integrating PR #53" as not authorized | PR #53 merged 2026-12-08T15:02:49Z, merge commit `72dac11` (parents `c134522`, `7d7efb0`); tag `ca/pr-53-7d7efb0`; PR run 48084094962 (8/8 passed) | Dated status addenda in all three records and in protocol §1 and §11.7. Original text kept. The D14 list stays accurate: integration came from a later GO | [R2 plan](../../phase2/ca-p2-007/ca-p2-007c-r2-implementation-plan.md), [R2 proposal](../../phase2/ca-p2-007/ca-p2-007c-r2-proposal.md), [D8](../../phase2/ca-p2-007/ca-p2-007c-d8-draft.md), [protocol](../../phase2/ca-p2-007/ca-p2-007c-protocol.md) |
| 2 | Integration records stop at PR #48 | §2 below | Retrospective records for PRs #50–#53, as authorized; PR #54 recorded in the product revision history | [integration.md](../../phase2/integration.md#retrospective-50-53), [product README](../../product/README.md#revision-history) |
| 3 | integration.md says PR #14 is outside every integration and its tag is unreachable | `890a03d` is an ancestor of `main` since `c134522` (PR #52's branch was built on PR #14's commits); PR #14 is open, a draft, head `890a03d`, last updated 2026-11-11; branch `eval/heldout-authoring-kit` at `890a03d` | Dated reachability addendum. PR #14 and its branch are unchanged | [integration.md](../../phase2/integration.md#pr-14-reachability) |
| 4 | SECURITY.md and the Phase 1 setup audit call the repository private | GitHub API: `visibility: public`; no visibility event in the retained event history (from 2026-11-09); private vulnerability reporting not enabled | SECURITY.md corrected (visibility; no private reporting channel exists yet). Dated addendum to the audit; its original wording kept. Read-only history review in §4 | [SECURITY.md](../../../SECURITY.md), [setup audit](../../reviews/phase1-setup-audit.md) |
| 5 | Phase 2 backlog status (2026-11-11) says CA-P2-007 "Not started" and omits 002e, 004g, 005c and 007a–c | Fourth integration (2026-11-15) landed PRs #43–#47; PRs #51–#53 landed the 007c protocol, kit and R2 | Dated status addendum with the current table. The 2026-11-11 table is kept | [backlog](../../reviews/phase1d/phase2-backlog.md#status-2026-12-09) |
| 6 | 002e, 004g and 005c records say "implemented on a draft branch"; protocol §1 says "no kit has been built" | 002e → PR #43, 005c → PR #44, 004g → PR #45, 007a → PR #46, all integrated 2026-11-15; kit built in PR #52 | Dated status notes in 002e, 004g, 005c and 007a, and an addendum to protocol §1 | The four records; [protocol](../../phase2/ca-p2-007/ca-p2-007c-protocol.md) |
| 7 | The root README describes Events and ConfigMaps as unsupported, and rule profiles up to 2 only | Code on `main`: Event kinds 0.2 onwards, ConfigMap kinds 0.5, rule profiles 1–4 | README rewritten into: internally verified, partially implemented, provisional versions, unsupported, planned architecture, and validation and commercial limitations. Links to the product README and master roadmap | [README](../../../README.md) |
| 8 | Phase 1C routes logs through Loki and forbids `pods/log`; Phase 2 uses `pods/log` get and ConfigMap get, list and watch; the ADRs were never revised | `deploy/kind/rbac-incident.yaml` (`pods/log` get), `rbac-incident-config.yaml` (ConfigMaps by `resourceNames`, get, list and watch); no Loki or Prometheus collector | Dated "as implemented" addendum listing the differences and what authorized each, plus a note in the ADR register. **No ADR amended or accepted** | [Phase 1C collection](../../architecture/phase1c/collection.md#as-implemented-2026-12-09), [ADR register](../../architecture/adr/README.md) |
| 9 | Issues #1–#6 and #8 describe work since provisionally implemented; #7 and #10 accurately open; #9 partial | §3 below | One evidence-backed reconciliation comment per issue. No issue closed, relabelled or edited | GitHub issues #1–#10 |
| 10 | Two held-out plans: the corpus plan's CA-SCENARIO-008 to 010 (legacy kit, prototype-targeted) and the 007c protocol's twelve families | Kit record: the PR #14 kit imports the prototype engine in-process and fails D7 separation, so it must not be used for 007c | Dated legacy notice on the held-out kit README and a note in the corpus plan | [held-out kit](../../evaluation/heldout/README.md), [corpus plan](../../scenarios/corpus-plan.md) |

## <a id="integrations"></a>2. Historical integration verification

The verified facts (merge method, parents, CI runs, preservation tags and their objects, backup bundles with SHA-256, evidence invariants) are recorded in [integration.md: retrospective records](../../phase2/integration.md#retrospective-50-53). In summary:

| PR | Method | `main` after | PR CI | Push CI | Tags present | Bundle verifies |
|---|---|---|---|---|---|---|
| #50 | Fast-forward | `7796c08` | 44127175081, 6/6 | 44136895380, 2 required passed, 4 skipped on push | Yes | Yes (checksum computed 2026-12-09) |
| #51 | Fast-forward | `85f19ff` | 47690740484, 6/6 | 47693685959, 2 passed, 4 skipped | Yes | Yes (checksum computed 2026-12-09) |
| #52 | Merge commit | `c134522` | 47882479076, 7/7 | 47915749066, 2 passed, 5 skipped | Yes | Yes, matches stored checksum |
| #53 | Merge commit | `72dac11` | 48084094962, 8/8 | 48088704560, 2 passed, 6 skipped | Yes | Yes, matches stored checksum |
| #54 | Merge commit | `6adfd94` | 48262184559, 8/8 | 48264742470, 2 passed, 6 skipped | Yes | Yes, matches stored checksum |

The kind, harness-smoke and product-kit jobs run only on pull requests and manual dispatch (`if:` conditions in `spike-ci.yml`), so they are skipped on every push to `main` by design.

**Limitation.** The owner GOs for PRs #50–#53 were given outside the repository. These records verify what happened in Git and GitHub. They do not reproduce or extend the GO texts.

## <a id="issues"></a>3. Issue triage (#1–#10)

Each issue received one comment headed `CA-MS-00 reconciliation (2026-12-09)` and carrying a hidden marker, so a retried run can detect it and not post again. No issue was closed, relabelled or edited. Closure is a separate owner decision.

| Issue | Current status (evidence on `main` at `6adfd94`) | Recommendation |
|---|---|---|
| #1 Baseline Phase 1 planning package | Planning package complete and reviewed internally ([remediation](../../reviews/phase1-remediation.md), [Phase 1D](../../reviews/phase1d/README.md)); superseded at product level by [`docs/product`](../../product/README.md); SRS and charter still Draft | **Candidate for closure by owner decision** as superseded; approval of the charter and SRS continues in CA-MS-01 |
| #2 Evidence schema and provenance | Implemented (provisional): evidence identity, raw and derived separation, contract versions, idempotent ingest ([002a–e](../../phase2/ca-p2-002/ca-p2-002a.md), `contracts/evidence.py`, `db/ingest.py`); CA-DEC-002 Proposed; no specialist schema review | **Keep open** until the architecture review its acceptance evidence requires is recorded (CA-DEC-008 reviewer); the owner may instead close it and track the review in CA-MS-01 |
| #3 Timestamp provenance and alignment | Implemented (provisional): `ca-time-interval/0.2`, clock-domain intervals, observed-bracket ordering (005b), timing-robustness matrix (007b); CA-DEC-003 Proposed | **Keep open** pending review (as #2) |
| #4 Read-only Kubernetes collector | Internally verified for one namespace in disposable `kind` clusters: GET-only allowlisted client, namespace RBAC, real-token 403 tests ([004e–g](../../phase2/ca-p2-004/ca-p2-004e.md), D8); differs from the Phase 1C design ([addendum](../../architecture/phase1c/collection.md#as-implemented-2026-12-09)); no RBAC specialist review; no real-cluster collection | **Keep open** pending the RBAC review in its acceptance evidence; real-cluster collection is CA-MS-05 |
| #5 Deterministic evidence assembler | Implemented (provisional): frozen-input manifests, gap policy, bundle creation, byte-identical replay (`contracts/frozen_input.py`, `app/bundle.py`, 004a) | **Keep open** pending review (as #2) |
| #6 Hypothesis ledger and abstention | Internally verified: supported, contradicted, unresolved and abstained states with typed reasons (`engine/`), exercised by the 007a/b development-set evaluations | **Keep open** pending review; the owner may close it as implemented, with independent validation tracked in CA-MS-02 |
| #7 Constrained synthesis and citation checking | Not started in the product; synthesis hard-disabled (`SYNTHESIS_MODES = ("disabled",)`); planned as CA-P2-008, roadmap CA-MS-17 | **Keep open** (accurately open) |
| #8 Phase 1 evaluation harness | Development harness implemented: 007a and 007b machine-readable score reports with retained failures and threshold versions, archived under `ca/eval-evidence-archive-ca-p2-007-199d5e1`; independent evaluation blocked (D12) | **Candidate for closure by owner decision** for the development harness; independent evaluation remains tracked in CA-MS-02 and CA-MS-33 |
| #9 Build and validate CA-SCENARIO-001 | Partial: the `checkout-api` incident workload, scenarios 0.1 and 0.2 and R2 are built and internally verified on synthetic kind workloads; independent validation not done; T7 capped at 4 of 6 for candidate `7796c08` | **Keep open** until CA-P2-007c independent evaluation (CA-MS-02) |
| #10 Phase 1 security and gate review | Accurately open: no security specialist, Gates D, I and E not passed, CA-RISK-001 to 011 open | **Keep open** (CA-MS-01, CA-MS-02, CA-MS-04) |

## <a id="security-review"></a>4. Public repository security review (read-only)

**Scope.**
- A mirror clone of `origin` taken on 2026-12-09: 150 refs, covering every branch, every tag and every pull-request head ref, including PR #14's.
- 193 commits and 1,362 unique blobs. 15 binary blobs were skipped.
- Commit and tag messages, and author, committer and tagger metadata.
- The current working tree, through the existing `supply_chain.py check` secret-pattern scan.

**Method.**
- A purpose-written scanner over every blob reachable from any ref. It reports locations and pattern classes only; matched values were never printed or stored.
- High-confidence patterns: private-key blocks, AWS access key IDs and secret assignments, GitHub, Slack, Google, OpenAI and Anthropic key shapes, Azure storage keys, JWTs, kubeconfig credential fields, and URLs with embedded credentials.
- Lower-confidence patterns, reviewed by hand with values masked: password, secret, token and API-key assignments, email addresses, and private IPv4 ranges.
- File names associated with sensitive material (`.env`, `id_rsa`, `.pem`, `.key`, `.p12`, `kubeconfig`, `credentials.json`, `.tfstate`, database dumps).

**Results (sanitized):**

| Class | Result |
|---|---|
| High-confidence credential patterns (all classes above) | **No match** in any blob or commit message |
| Sensitive file names | None |
| Secret, password or token assignments | 3 blobs in 2 test files (`tests/api/test_api_hardening.py`, `tests/browser/_fake_devtools.py`): constants named `SECRET` used as **test canaries**. The first is in a test that checks the value is left out of access logs; the second belongs to a fake DevTools harness. Assessed as synthetic test values, not credentials |
| Email addresses | Only `example.com` and `example.invalid` test addresses, and maintainer addresses inside third-party license texts under `supply-chain/licenses/` |
| Private IPv4 ranges | A Docker network CIDR (`172.16.0.0/12`) in CI egress rules, and one test literal; not sensitive |
| Commit and tag metadata | Author and tagger metadata contain the owner's personal email address (one personal-mail domain, plus GitHub noreply addresses). This is personal data that is public by design of Git, not a secret |
| GitHub secret scanning and push protection | Disabled in the repository settings (read through the API; not changed) |

**Recommendations (none performed here; each needs the owner's decision):**
1. Enable GitHub secret scanning and push protection, which are available for public repositories, and private vulnerability reporting, which would give SECURITY.md a real private channel. This is a repository setting change, so it is outside this milestone.
2. Consider committing future work under a GitHub noreply address if the owner does not want the personal address in new public history. Existing history should not be rewritten.
3. Add a maintained history scanner (for example gitleaks) to CI under CA-MS-04, after a dependency and supply-chain review.

**Limitations.** A negative result **does not prove** that no sensitive material was ever committed. The scan is pattern-based and covers only the listed shapes; it cannot recognize arbitrary passwords, proprietary data or personal data in free text. It covers only refs that exist now: deleted branches, force-pushed commits and closed-PR objects that GitHub may still serve by SHA were not enumerable. It did not cover issue, PR or review comment text, CI logs or uploaded artifacts. Binary blobs were not inspected. No credential was revoked, no history was rewritten and no repository setting was changed.

## <a id="invariants"></a>5. Invariants (checked 2026-12-09)

- **No change** to product source, contracts, migrations, deployment manifests, CI workflows, branch protection, repository visibility or licensing files. The diff touches documentation only: Markdown, `SECURITY.md` and the root `README.md`.
- PR #14 and its branch are unchanged at `890a03d`. Candidate `7796c08` and its manifest are unchanged. All 142 archived evidence files are unchanged and their `SHA256SUMS` verify. All 57 tags are unchanged.
- D12 stays locked; T1–T7 and S1–S2 are unchanged; CA-DEC-006 remains Proposed. No CA-OD, CA-PAD or CA-DEC decision is accepted, no evaluator is appointed, and CA-MS-01, CA-MS-02 and CA-MS-03 have not begun.

## <a id="remaining"></a>6. Remaining discrepancies and open decisions

- **Issue closure** (#1 and #8 are closure candidates; #2–#6 depend on reviews that do not exist yet): owner decision.
- **PR #14 closure**: owner decision ([CA-OD-007](../../product/OWNER-DECISIONS.md), [CA-OQ-011](../../product/RISK-REGISTER.md)).
- **Phase 1C design and CA-DEC-001 versus implementation**: documented, not reconciled. Reconciling them needs the architecture and security reviewers named under CA-DEC-008 (CA-MS-01).
- **Vulnerability disclosure channel**: none exists; the repository settings recommended in §4 are owner decisions. CA-PRQ-PSEC-003 requires a channel before any external user.
- **Historical visibility before 2026-11-09**: cannot be verified from available records.
- **The GO texts for PRs #50–#53** are not in the repository; the retrospective records rest on Git and GitHub evidence.
- **CA-MS-00 completion**: this milestone becomes complete only when this PR is integrated and the owner accepts it ([documentation lifecycle](../../product/README.md#documentation-lifecycle)).

## <a id="completion"></a>7. Completion (addendum, 2026-12-09)

- **Integration.** PR #55 was integrated on 2026-12-09T09:35:35Z under the owner's CA-MS-00 controlled-integration GO: normal merge commit `aa974a322ffcf7443008b85172512d93571514d2`, parents `6adfd94` (previous `main`) and `3f9216e` (reviewed head). The merged tree `828a83e` equals the reviewed head's tree.
- **Preservation.** Annotated tags `ca/main-before-integration-6adfd94` and `ca/pr-55-3f9216e`; backup bundle `cloud-autopsy-before-pr55-integration-20261209-150502.bundle` (157 refs), SHA-256 `09084380cdfa263d22dda792b93e3402baf9253f98a914ee228810387843e3ca`, verified.
- **CI.** PR run 48269251597 (8/8 passed); push run 48272337423: `offline-checks` and `db-integration` passed, the six PR-only jobs skipped by design.
- **Post-integration checks.** Issues #1–#10 open with one reconciliation comment each; PR #14 unchanged at `890a03d`; archived evidence, the `7796c08` manifest and the 57 earlier tags unchanged; D12 locked; CA-DEC-006 Proposed; ruleset 27133931 unchanged.
- **Acceptance.** The product owner accepted CA-MS-00 as completed in the CA-MS-01 GO of 2026-12-09, after independently verifying the integration, tree identity and push CI. That acceptance covers this milestone only: it approves no CA-OD, CA-PAD or CA-DEC decision and closes no issue.
