# CA-MS-01 licensing and distribution decision package (CA-P2-001/D2, proposed)

**Status: PROPOSED. Not legal advice.** This package was prepared without a qualified licensing reviewer or legal counsel, neither of whom is appointed. It structures the decision and lists the questions counsel must answer; it does not answer them. Nothing here changes a licence file, adds licence headers, or changes repository visibility.

**Facts verified on 2026-12-09:**
- the repository is **public**, and every branch, tag and pull-request ref is publicly readable;
- there is **no `LICENSE` file** at the root; third-party licence texts are kept under `supply-chain/licenses/`;
- no third-party code, binary or model is redistributed; every inventory component is `build-and-test` or `ci-only` ([inventory](../../../supply-chain/dependency-inventory.json)); no NOTICE file is required yet;
- all commits so far are authored by the repository owner (author metadata), plus AI-assisted commits carrying a `Co-Authored-By` trailer for an AI system;
- no contributor licence agreement or developer certificate of origin is in use.

## <a id="recommendation"></a>1. Recommendation

1. **Licence model:** proprietary commercial licence for the product core ([CA-OD-002](owner-decisions.md#ca-od-002)), conditional on counsel's review.
2. **Distribution, in order:** (a) self-hosted licence for customer-operated single-tenant deployments; (b) AU4 Labs dedicated managed deployments; (c) multi-tenant SaaS later, under service terms (CA-PAD-014, CA-OD-005).
3. **Optional open components, decided later and separately:** an offline report verifier, the adapter SDK and protocol schema, and developer tooling could be published under a permissive licence (Apache-2.0 or MIT) to support trust and third-party adapters. Not recommended before the core licence is settled.
4. **Repository visibility:** no change now. Whether to make the repository private before commercial work is an owner decision informed by counsel (§4).
5. **Contributions:** until a contribution policy exists, accept no external code contributions; record that intent in a future CONTRIBUTING file once counsel has reviewed it.

## <a id="options"></a>2. Licence options

| Option | Commercial control | Trust and adoption | Copyleft dependency exposure | Notes |
|---|---|---|---|---|
| A. Proprietary core (recommended) | Full | Lower; mitigated by open verifier or SDK | AGPL, SSPL components cannot be shipped; LGPL needs care | Simplest to enforce; requires customer licence agreements |
| B. Open core (permissive edge, proprietary core) | High for the core | Higher | As A for the core | Two licences to manage; clear module split needed |
| C. Source-available (BUSL or custom) | High, time-limited | Medium | As A | Non-standard terms need careful drafting |
| D. Open source with paid service | Low | Highest | Fewer constraints | Weak protection of the core's value |

## <a id="distribution"></a>3. Distribution models

| Model | Licence instrument | Obligations to review |
|---|---|---|
| Self-hosted | End-user licence agreement; licence key with fail-safe expiry (CA-PRQ-COM-001) | Redistribution of every shipped dependency: attribution, NOTICE, source-offer duties for any LGPL component |
| Dedicated managed deployment | Service agreement plus data processing terms | Network-use clauses (AGPL, SSPL) for any component offered as a service |
| Multi-tenant SaaS (future) | Subscription terms | As dedicated, plus multi-tenant data terms |
| Open SDKs or tooling (optional) | Permissive licence on those packages only | Trademark use; separation from the proprietary core |

## <a id="public-history"></a>4. Existing public history and possible privatization

- **Without a licence file**, copyright law reserves all rights by default in most jurisdictions, but GitHub's terms of service give other users certain rights to view and fork public repositories. Counsel should confirm what rights third parties already hold in the code published so far.
- **Making the repository private** later stops future access but does not withdraw copies already cloned or forked, nor public history already served. Any forks of the public repository remain under their owners' control.
- **The public history may already disclose** design documents, the product roadmap and personal author metadata ([CA-MS-00 security review](../ca-ms-00/README.md#security-review)). Privatization should be weighed against commercial and trust considerations, not as a remedy for past disclosure.
- **Recommendation:** no visibility change until counsel advises; if the owner decides to privatize, do it as a separate, explicitly authorized action.

## <a id="third-party"></a>5. Third-party dependency obligations

- Every component's licence is classified mechanically by `supply_chain.py`; only the licensing reviewer can approve one. Reviews today are `pending` or `provisional` (pg8000, scramp, python-dateutil, PostgreSQL image).
- Before the first `runtime-shipped` component: an approved licence review, an exact pin, and a NOTICE file collecting required attributions.
- Copyleft (GPL, AGPL, LGPL, MPL, EUPL, SSPL, BUSL) already requires an approval record before use; under option A, AGPL and SSPL components should be excluded from shipped artifacts entirely.
- Provider SDKs (CA-MS-06 onwards), a PDF renderer (CA-MS-10) and any model weights (CA-MS-17) each need their own licence review.

## <a id="ip"></a>6. Contribution and intellectual-property ownership

- **Ownership:** the code is authored by the repository owner. The charter names AU4 Labs as the "intended future owner". Counsel should advise how and when rights are assigned or licensed to AU4 Labs.
- **AI-assisted code:** many commits are AI-assisted. Counsel should advise on any ownership or registration implications in the relevant jurisdictions, and on provider terms that govern AI-generated output.
- **External contributions:** none accepted so far. Before any, adopt a CLA or DCO approved by counsel.
- **Trademarks:** "Cloud Autopsy" and "AU4 Labs" clearance is not done; counsel should advise before commercial use.

## <a id="legal-questions"></a>7. Matters requiring qualified legal or licensing review

1. Choice of licence model and the core licence text (option A to D).
2. Rights third parties already hold in the public, unlicensed history; effect of any later privatization.
3. Assignment of rights from the repository owner to AU4 Labs.
4. Ownership implications of AI-assisted contributions.
5. Contributor policy: CLA versus DCO.
6. Obligations of each dependency under each distribution model, especially LGPL, MPL and network-use clauses.
7. Customer agreements: self-hosted EULA, dedicated service agreement, data processing terms (CA-PRQ-COM-003).
8. Trademark clearance.
9. Licence terms for any future open SDK or verifier.

## 8. Decision record

- **CA-P2-001/D2:** **Deferred** until qualified licensing and legal review (E-2, 2026-12-09, reviewed head `1e61ee1`). Counsel or reviewer: **unappointed**.
- **CA-OD-002:** approved as the preferred proprietary commercial direction only (2026-12-09).
- Owner approval alone is **not sufficient** for D2. No licence file, header, visibility or contributor policy changes.
