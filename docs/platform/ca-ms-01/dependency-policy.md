# CA-MS-01 tiered dependency and supply-chain policy (CA-FEAT-FND-004 and 005, proposed)

**Status: FRAMEWORK APPROVED by the owner (E-3, with CA-PAD-003 framework only, 2026-12-09); integrated (PR #56, `e98b59e`).** No dependency admission, installation, licensing change or scanner activation is authorized. This policy elaborates [CA-PAD-003](architecture-decisions.md#pad-003) option 3 on top of the existing [CA-P2-001 dependency policy](../../phase2/ca-p2-001/dependency-policy.md), which stays in force. It installs, enables or approves **nothing**: no dependency, scanner or GitHub setting is added at this stage. Mechanical enforcement of the tier boundaries is implementation work for CA-MS-03 (CA-FEAT-FND-007) and CA-MS-04 (CA-FEAT-FND-005, 006).

## <a id="today"></a>1. Baseline enforced today

`tools/supply_chain/supply_chain.py check` (run by `offline-checks` in CI):
- every import is either standard library, first-party, or an inventoried package used only under its `allowed_paths` (pg8000 only under `src/cloud_autopsy/db/`);
- GitHub Actions pinned by full commit SHA; workflows may not use write permissions or `pull_request_target`;
- Python packages pinned `name==version` with `--hash=sha256:` (`requirements-db.txt`);
- licence classification: permissive licences may be `pending` while unshipped; anything else needs an approval record; unknown licences are rejected;
- a reproducible CycloneDX SBOM generated from the inventory and checked for drift;
- a secret-pattern scan of the working tree.

Not in place: advisory or vulnerability scanning (D6), container image scanning, build provenance and signing (D9), per-tier module boundaries beyond `allowed_paths`.

## <a id="tiers"></a>2. Tiers

| Tier | Scope (current or planned paths) | Third-party dependencies allowed | Process isolation |
|---|---|---|---|
| **T0 Contracts and causal engine** | `src/cloud_autopsy/contracts`, `engine` | **None.** Standard library only (D4) | Shared library; must not import any other tier |
| **T1 Platform backend** | `app`, `api`, `db`, `collector`; future control plane, scheduler, queue | Standard library plus the approved database driver (`db/` only); further vetted packages (for example an HTTP server) one at a time by approval | Control-plane and worker processes |
| **T2 Provider adapters** | Future `adapters/<provider>/` | Official provider SDKs and their transitive closure, confined to that adapter's path | One sandboxed process per adapter (CA-PAD-008) |
| **T3 Database and infrastructure** | PostgreSQL image, `kind`, `kubectl`, future infrastructure-as-code, installer | Container images and binaries by digest or checksum | Not imported; run as services or tools |
| **T4 AI gateway** | Future intelligence gateway | Model client libraries; local model runtimes; model weights by digest | Separate process; no database, provider or network access beyond approved routes (CA-PRQ-AI-002) |
| **T5 Reporting renderer** | Future renderer | A digest-pinned headless browser or a PDF library (CA-PAD-012) | Isolated process, no network, no credentials (CA-PRQ-RPT-007) |
| **T6 Remediation executor** | Future, CA-REL-8 | Minimal; provider SDK write clients only | Separate deployment and identity (CA-PAD-011) |
| **T7 Development and CI tools** | `tools/`, `tests/`, `.github/` | Test and build tools; GitHub Actions | `build-and-test` or `ci-only`; never shipped |

## <a id="boundaries"></a>3. Import boundaries

1. T0 imports only the standard library and T0.
2. T1 may import T0; never T2, T4, T5 or T6.
3. T2, T4, T5 and T6 may import T0 contracts only, and communicate with T1 through versioned protocols, not imports.
4. A package allowed in one tier is listed with that tier's `allowed_paths` and is rejected anywhere else.
5. T7 code is never imported by T0 to T6.
6. Enforcement: the existing `allowed_paths` mechanism, extended with per-tier module rules (CA-FEAT-FND-007, CA-MS-03).

## <a id="controls"></a>4. Controls by tier

| Control | T0 | T1 | T2 | T3 | T4 | T5 | T6 | T7 |
|---|---|---|---|---|---|---|---|---|
| Admission approval | n/a | Owner + security reviewer | Owner + security reviewer + licensing reviewer | Owner + security reviewer | Owner + security reviewer + licensing reviewer (weights too) | Owner + security reviewer + licensing reviewer | Owner + **two** reviewers incl. security | Owner (maintainer); security reviewer for anything with network access |
| Exact version pin | n/a | `==` | `==` | Digest | `==`; weights by digest | Digest or `==` | `==` | `==`; Actions by commit SHA |
| Hash verification | n/a | `--hash` | `--hash` | Digest or SHA-256 | `--hash` and digest | Digest | `--hash` | `--hash`; SHA pins |
| SBOM | Inventory | Inventory + built artifact | Inventory + built artifact | Image SBOM | Inventory + model record | Image SBOM | Built artifact | Inventory |
| Licence review | n/a | Required before shipping | Required before use | Required before shipping | Required before use (code and weights) | Required before use | Required before use | Required (may be `pending` while permissive and unshipped) |
| Vulnerability scanning | n/a | Advisory scan in CI (pending D6) | Advisory scan in CI | Image scan | Advisory scan | Image scan | Advisory scan; release blocked on Critical or High | Advisory scan |
| Upgrade cadence | n/a | Monthly, and on any security advisory | Monthly | Quarterly or on security release | Per model release | Per security release | Per security release, two reviewers | Monthly |

## <a id="vulnerabilities"></a>5. Vulnerability handling (proposed)

- Critical or High advisory in a shipped tier: fix or remove before the next release; an exception requires the independent risk acceptance authority (unappointed), so in practice none is possible today.
- Medium or Low: triaged by the upgrade owner within 30 days.
- Advisory evidence is recorded in the inventory notes with the date and source.
- Until D6 is approved, the current dated manual OSV check remains the only evidence, and no `runtime-shipped` component may be admitted.

## <a id="ownership"></a>6. Upgrade ownership

- **Dependency upgrade owner:** the product owner, confirmed by A-1 and D7 on 2026-12-09 ([authority register](authority-register.md#owner-roles)), for every tier. The four inventory entries marked "Unassigned" in `supply-chain/dependency-inventory.json` are not edited by this documentation change; aligning them is a later supply-chain change.
- **Licence approvals:** licensing reviewer only (**unappointed**).
- **Security approvals and advisory triage of Critical or High:** security reviewer only (**unappointed**).

## <a id="effect"></a>7. Effect if approved

Approving this policy framework does not admit any dependency, enable any scanner, or change CI. It sets the rules CA-MS-03 and CA-MS-04 implement, and it becomes enforceable tier by tier as those milestones add the checks.
