# Proposed charter amendment: Amendment 1 (CA-PAD-001)

**Status: APPROVED by the owner (E-1, 2026-12-09); appended to the charter; integrated 2026-12-09 (PR #56, `e98b59e`).** Originally proposed as the text for appending to the [Phase 1 product charter](../../product-charter.md) if the owner approves [CA-PAD-001](architecture-decisions.md#pad-001). Until then the charter is unchanged, and it remains the governing scope for the existing engine and the CA-P2-007c evaluation. The owner has accepted the universal multi-cloud direction **in principle** only (PR #54 review); that is not approval of this amendment.

When approved, the text below is appended to `docs/product-charter.md` as a dated section. The existing charter text is not edited.

---

## Amendment 1: universal platform scope (proposed, 2026-12-09)

### A1.1 Purpose

The product's long-term objective becomes the universal, evidence-first cloud operations platform described in [PRODUCT-VISION](../../product/PRODUCT-VISION.md). This amendment separates five scopes, so that the long-term vision never reads as a description of the current product or as an authorization.

### A1.2 Scopes

| Scope | What it covers | Authority it carries |
|---|---|---|
| **1. Current implemented capabilities** | The Kubernetes-only, read-only, synthetic-data engine on `main`: evidence contracts (profiles 1 to 5), the PostgreSQL evidence store (migrations 0001 to 0010), the GET-only namespace collector verified in disposable `kind` clusters, deterministic rules (profiles 1 to 4) with honest abstention, replay, and the development-set evaluation harness. Details: [CURRENT-STATE](../../product/CURRENT-STATE.md) | None beyond what has been integrated. "Internally verified" never means independently evaluated, secure or production-ready |
| **2. Authorized internal engineering scope** | Only the milestones the owner has given a GO, within that GO's restrictions. Today: none open beyond CA-MS-01 preparation | Each GO, individually. No standing authorization |
| **3. Minimum commercial release** | CA-REL-4 as defined in [MASTER-ROADMAP](../../product/MASTER-ROADMAP.md): Kubernetes, AWS and Azure; single-tenant deployments; change-centric RCA with reports; independent evaluation (CA-MS-33) passed | A planning target only. Reaching it needs every milestone GO, every gate, and the specialist approvals named in the [authority register](authority-register.md) |
| **4. Ultimate product vision** | Universal multi-cloud and on-premises acquisition, monitoring, investigation, posture, FinOps, reporting and, much later, approval-bound remediation ([PRODUCT-VISION](../../product/PRODUCT-VISION.md)) | Direction only. Not a claim about the product |
| **5. Future capabilities requiring separate authorization** | Every capability outside scope 2, including: any cloud-provider or on-premises acquisition; any real credential or customer data; any AI model route; multi-tenancy; remediation planning or execution; billing; production deployment | None until a milestone GO, the decisions it cites, and the required specialist approvals |

### A1.3 Principles preserved without change

1. **Evidence first.** Every product assertion cites evidence or is labelled unsupported or unresolved.
2. **Honest abstention.** Missing, conflicting or out-of-order evidence produces an explicit gap or abstention, never a guess.
3. **Read-only acquisition.** Acquisition identities hold no write permission. Read-plane components never hold infrastructure write credentials.
4. **Monitoring is separate from remediation authority.** Any future remediation runs in a separate plane with its own identity, approvals bound to a plan digest, and an emergency stop ([CA-PAD-011](architecture-decisions.md#pad-011)). Investigation and monitoring never gain write authority.
5. **AI is never authoritative.** Models propose and explain; deterministic validation decides; models hold no credentials or tools with side effects.
6. **Reproducibility over polish.**

### A1.4 Permanent exclusions

Unless a later explicit owner decision changes them:
- no AI model receives direct, unrestricted infrastructure credentials or arbitrary execution authority;
- no infrastructure change executes without a human approval bound to that exact change or a pre-authorized policy that covers it;
- no claim of independent accuracy, certification, compliance attestation or production readiness without the evidence the [validation strategy](../../product/VALIDATION-STRATEGY.md) requires;
- no collection of customer data beyond the declared acquisition scope.

### A1.5 Runtime permissions are not expanded

This amendment changes **no** runtime permission. Today's limits stay in force until a milestone GO changes them explicitly: one allowlisted namespace in disposable `kind` clusters; GET-only allowlisted reads, plus `pods/log` get and declared ConfigMaps by `resourceNames`; no Secrets, exec, node access or cloud APIs; synthetic data only; synthesis disabled; loopback-only API.

### A1.6 Relation to the Phase 1 charter

- The Phase 1 "Out of scope" list remains binding for the existing engine and its evaluation. Each item moves into scope only through the milestone that delivers it (scope 5 → scope 2).
- The Phase 1 decision gates (engineering, product validation, commercial readiness) remain and are not passed.
- CA-DEC-001 stays the boundary for the engine; platform-scope sources get a successor decision through CA-PAD-008 and 009.
