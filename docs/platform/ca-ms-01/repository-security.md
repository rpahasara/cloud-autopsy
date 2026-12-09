# CA-MS-01 repository security and issue recommendations (proposed)

**Status: ALL NINE APPROVED (G-1 to G-8, 2026-12-09), EXECUTION NOT AUTHORIZED.** The owner approved R-01 to R-09 ([Stage 1 dispositions](dispositions.md#charter-policy)) and directed that the mutations not be performed under the documentation GO. Step-by-step [execution instructions](execution-instructions.md) are prepared for separate authorization. No issue has been closed, no PR modified and no repository setting or author configuration changed.

Settings were read through the GitHub API on 2026-12-09: the repository is public; secret scanning, push protection and private vulnerability reporting are **disabled**.

| ID | Recommendation | Evidence | Risk if not done | Effect and reversibility | Authority |
|---|---|---|---|---|---|
| R-01 | **Close issue #1** as superseded | The Phase 1 planning package is complete and reviewed internally; superseded by `docs/product` (PR #54); charter and SRS approval continue in CA-MS-01 ([triage](../ca-ms-00/README.md#issues)) | None; tracking noise only | Reopenable. Closing approves nothing (each issue body says so) | Owner |
| R-02 | **Close issue #8** as development-harness implementation completed | CA-P2-007a and 007b score reports, archived under `ca/eval-evidence-archive-ca-p2-007-199d5e1`; independent evaluation tracked in CA-MS-02 and CA-MS-33 | None | Reopenable; the closing comment must say independent evaluation is not done | Owner |
| R-03 | **Keep issues #2 to #7, #9 and #10 open** | Review or independent evaluation outstanding for each ([triage](../ca-ms-00/README.md#issues)) | — | No action | Owner |
| R-04 | **Preserve PR #14** unchanged | [CA-OD-007](owner-decisions.md#ca-od-007) | — | No action | Owner |
| R-05 | **Enable GitHub secret scanning** | No high-confidence credential pattern in the history scan, but no continuous detection exists | A future leaked credential goes unnoticed | Repository setting; reversible; read-only alerts | Owner (repository settings, D6); security reviewer to own alert triage when appointed |
| R-06 | **Enable push protection** for secret scanning | As R-05 | A credential could be pushed to a public repository | Repository setting; reversible; blocks pushes containing detected secrets, with a documented bypass flow | Owner (D6) |
| R-07 | **Enable private vulnerability reporting** | SECURITY.md states no private channel exists; CA-PRQ-PSEC-003 requires one before any external user | Reporters must disclose publicly | Repository setting; reversible. SECURITY.md would then be updated by a documentation PR | Owner |
| R-08 | **Use a GitHub noreply author email for future commits** | Author and tagger metadata expose a personal address ([security review](../ca-ms-00/README.md#security-review)) | Continued exposure of the personal address | Local Git configuration on the owner's machines; existing history is **not** rewritten | Owner (personal choice; not changed by this package) |
| R-09 | **Evaluate a maintained secret scanner during CA-MS-04** (for example gitleaks, run offline in CI over the full history) | The current scan is regex-based and working-tree only in CI | Weaker detection than a maintained ruleset | Adds a T7 dependency under the [dependency policy](dependency-policy.md); needs licence and security review | Owner + security reviewer, in CA-MS-04 |

**Suggested order** if approved: R-07, R-05, R-06 first (they add controls and remove none), then R-01 and R-02, then R-08. R-09 belongs to CA-MS-04.

**Not recommended:** rewriting Git history to remove the personal address; it would break every preservation tag, bundle and evidence reference, and cannot remove copies already fetched.
